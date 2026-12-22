//! Checks the activity side-effect log written during the restart test.
//!
//! Format, one entry per line:
//! - `start step=N attempt=A pid=P` (activity began)
//! - `done step=N attempt=A pid=P` (activity finished its work)
//! - `KILL pid=P` (written by run-restart-test.sh right after `kill -9` of worker P returns)
//!
//! Rules checked:
//! 1. There is exactly one `KILL` line, and at least one step was `done` before it (otherwise
//!    the kill came too early to prove anything).
//! 2. Every step finished (`done`) before the kill has exactly one `start` line in the whole
//!    log: it was not executed again after the restart.
//! 3. At least one step was finished after the kill, by a pid other than the killed one: the
//!    fresh worker really did pick up the remaining work.
//! 4. Every step 1..=N has at least one `done` line.
//!
//! A step that was in flight at the kill may legitimately have two `start` lines (the server
//! retries the interrupted attempt). That is reported, not failed.

use std::collections::{BTreeMap, BTreeSet};

/// One parsed log line.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Entry {
    /// Activity began.
    Start { step: u32, attempt: u32, pid: u32 },
    /// Activity finished.
    Done { step: u32, attempt: u32, pid: u32 },
    /// Worker `pid` was killed.
    Kill { pid: u32 },
}

fn field(parts: &[&str], key: &str) -> Option<u32> {
    parts
        .iter()
        .find_map(|p| p.strip_prefix(key)?.strip_prefix('=')?.parse().ok())
}

/// Parses the log. Blank lines are skipped; any other unparseable line is an error.
pub fn parse(text: &str) -> Result<Vec<Entry>, String> {
    let mut out = Vec::new();
    for (i, line) in text.lines().enumerate() {
        let line = line.trim();
        if line.is_empty() {
            continue;
        }
        let parts: Vec<&str> = line.split_whitespace().collect();
        let bad = || format!("line {}: cannot parse {line:?}", i + 1);
        let entry = match parts[0] {
            "start" | "done" => {
                let step = field(&parts, "step").ok_or_else(bad)?;
                let attempt = field(&parts, "attempt").ok_or_else(bad)?;
                let pid = field(&parts, "pid").ok_or_else(bad)?;
                if parts[0] == "start" {
                    Entry::Start { step, attempt, pid }
                } else {
                    Entry::Done { step, attempt, pid }
                }
            }
            "KILL" => Entry::Kill {
                pid: field(&parts, "pid").ok_or_else(bad)?,
            },
            _ => return Err(bad()),
        };
        out.push(entry);
    }
    Ok(out)
}

/// Result of a passing check, for the report.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Report {
    /// Steps finished before the kill (must not have run again).
    pub done_before_kill: BTreeSet<u32>,
    /// Steps finished after the kill, by the fresh worker.
    pub done_after_kill: BTreeSet<u32>,
    /// Steps that had more than one `start` line (in flight at the kill, retried).
    pub retried_in_flight: BTreeSet<u32>,
    /// The killed worker's pid.
    pub killed_pid: u32,
}

/// Applies the rules in the module docs. `Err` carries every problem found.
pub fn check(entries: &[Entry], steps: u32) -> Result<Report, Vec<String>> {
    let mut problems = Vec::new();
    let kills: Vec<(usize, u32)> = entries
        .iter()
        .enumerate()
        .filter_map(|(i, e)| match e {
            Entry::Kill { pid } => Some((i, *pid)),
            _ => None,
        })
        .collect();
    let (kill_idx, killed_pid) = match kills.as_slice() {
        [one] => *one,
        [] => return Err(vec!["no KILL line in the progress log".to_owned()]),
        _ => return Err(vec![format!("{} KILL lines, expected 1", kills.len())]),
    };

    let mut starts: BTreeMap<u32, u32> = BTreeMap::new();
    let mut done_before = BTreeSet::new();
    let mut done_after = BTreeSet::new();
    let mut after_pids = BTreeSet::new();
    for (i, e) in entries.iter().enumerate() {
        match e {
            Entry::Start { step, .. } => *starts.entry(*step).or_default() += 1,
            Entry::Done { step, pid, .. } => {
                if i < kill_idx {
                    done_before.insert(*step);
                } else {
                    done_after.insert(*step);
                    after_pids.insert(*pid);
                }
            }
            Entry::Kill { .. } => {}
        }
    }

    if done_before.is_empty() {
        problems.push(
            "no step finished before the kill: kill came too early to prove resume".to_owned(),
        );
    }
    for step in &done_before {
        let n = starts.get(step).copied().unwrap_or(0);
        if n != 1 {
            problems.push(format!(
                "step {step} finished before the kill but was started {n} times (re-executed)"
            ));
        }
        if done_after.contains(step) {
            problems.push(format!(
                "step {step} finished both before and after the kill"
            ));
        }
    }
    if done_after.is_empty() {
        problems
            .push("no step finished after the kill: kill came too late to prove resume".to_owned());
    }
    if after_pids.contains(&killed_pid) {
        problems.push(format!(
            "killed pid {killed_pid} still logged progress after the kill"
        ));
    }
    for step in 1..=steps {
        if !done_before.contains(&step) && !done_after.contains(&step) {
            problems.push(format!("step {step} never finished"));
        }
    }
    let retried: BTreeSet<u32> = starts
        .iter()
        .filter(|(s, n)| **n > 1 && !done_before.contains(s))
        .map(|(s, _)| *s)
        .collect();

    if problems.is_empty() {
        Ok(Report {
            done_before_kill: done_before,
            done_after_kill: done_after,
            retried_in_flight: retried,
            killed_pid,
        })
    } else {
        Err(problems)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const GOOD: &str = "\
start step=1 attempt=1 pid=100
done step=1 attempt=1 pid=100
start step=2 attempt=1 pid=100
done step=2 attempt=1 pid=100
start step=3 attempt=1 pid=100
KILL pid=100
start step=3 attempt=2 pid=200
done step=3 attempt=2 pid=200
start step=4 attempt=1 pid=200
done step=4 attempt=1 pid=200
start step=5 attempt=1 pid=200
done step=5 attempt=1 pid=200
";

    #[test]
    fn good_log_passes() {
        let r = check(&parse(GOOD).unwrap(), 5).unwrap();
        assert_eq!(r.done_before_kill, [1, 2].into());
        assert_eq!(r.done_after_kill, [3, 4, 5].into());
        assert_eq!(r.retried_in_flight, [3].into());
        assert_eq!(r.killed_pid, 100);
    }

    #[test]
    fn rerun_of_finished_step_fails() {
        let log = GOOD.replace(
            "start step=3 attempt=2 pid=200",
            "start step=1 attempt=1 pid=200\ndone step=1 attempt=1 pid=200\nstart step=3 attempt=2 pid=200",
        );
        let p = check(&parse(&log).unwrap(), 5).unwrap_err();
        assert!(
            p.iter()
                .any(|m| m.contains("step 1 finished before the kill but was started 2 times")),
            "{p:?}"
        );
    }

    #[test]
    fn early_kill_fails() {
        let log = "KILL pid=100\nstart step=1 attempt=1 pid=200\ndone step=1 attempt=1 pid=200\n";
        let p = check(&parse(log).unwrap(), 1).unwrap_err();
        assert!(p.iter().any(|m| m.contains("too early")), "{p:?}");
    }

    #[test]
    fn late_kill_fails() {
        let log = "start step=1 attempt=1 pid=100\ndone step=1 attempt=1 pid=100\nKILL pid=100\n";
        let p = check(&parse(log).unwrap(), 1).unwrap_err();
        assert!(p.iter().any(|m| m.contains("too late")), "{p:?}");
    }

    #[test]
    fn missing_step_and_missing_kill_fail() {
        let log = GOOD.replace("done step=5 attempt=1 pid=200\n", "");
        assert!(check(&parse(&log).unwrap(), 5).is_err());
        let log = GOOD.replace("KILL pid=100\n", "");
        assert!(check(&parse(&log).unwrap(), 5).is_err());
    }

    #[test]
    fn garbage_line_is_an_error() {
        assert!(parse("hello\n").is_err());
    }
}
