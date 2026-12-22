//! Checks a workflow history fetched from the server after the restart test.
//!
//! What "completed steps were not re-executed" means in history terms: for every step, the
//! workflow scheduled the step's activity exactly once and that activity completed exactly
//! once. If the restarted worker had re-run the workflow from scratch as a new execution,
//! or had re-scheduled finished steps, there would be extra `ActivityTaskScheduled` events.
//! An activity attempt that was in flight when the worker died is retried by the server
//! under the same scheduled event; that shows up as `attempt > 1` on its started event,
//! not as a second scheduled event.

use crate::model::step_activity_id;
use std::collections::BTreeMap;
use temporalio_common::protos::temporal::api::{
    enums::v1::EventType,
    history::v1::{HistoryEvent, history_event::Attributes},
};

/// Per-step counts taken from history.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct StepHistory {
    /// `ActivityTaskScheduled` events for this step's activity id.
    pub scheduled: u32,
    /// `ActivityTaskCompleted` events for this step.
    pub completed: u32,
    /// Attempt number on the `ActivityTaskStarted` event (the server writes only the last).
    pub last_attempt: u32,
}

/// Summary of a history.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct HistorySummary {
    /// Keyed by activity id (`step-1`, `step-2`, ...).
    pub steps: BTreeMap<String, StepHistory>,
    /// Number of `TimerFired` events.
    pub timers_fired: u32,
    /// Number of `WorkflowTaskTimedOut` events (expected >= 1 after a worker is killed,
    /// because the dead worker's sticky task queue stops answering).
    pub workflow_task_timeouts: u32,
    /// Number of `WorkflowTaskFailed` events (should be 0; non-zero hints at nondeterminism).
    pub workflow_task_failures: u32,
    /// Whether the history ends with `WorkflowExecutionCompleted`.
    pub completed: bool,
    /// Total number of events.
    pub events: usize,
}

/// Builds a [`HistorySummary`] from raw history events.
pub fn summarize(events: &[HistoryEvent]) -> HistorySummary {
    let mut summary = HistorySummary {
        events: events.len(),
        ..Default::default()
    };
    // Map scheduled event id -> activity id, so started/completed events can be attributed.
    let mut sched_to_id: BTreeMap<i64, String> = BTreeMap::new();
    for ev in events {
        match ev.attributes.as_ref() {
            Some(Attributes::ActivityTaskScheduledEventAttributes(a)) => {
                sched_to_id.insert(ev.event_id, a.activity_id.clone());
                summary
                    .steps
                    .entry(a.activity_id.clone())
                    .or_default()
                    .scheduled += 1;
            }
            Some(Attributes::ActivityTaskStartedEventAttributes(a)) => {
                if let Some(id) = sched_to_id.get(&a.scheduled_event_id) {
                    let s = summary.steps.entry(id.clone()).or_default();
                    s.last_attempt = s.last_attempt.max(a.attempt.max(0) as u32);
                }
            }
            Some(Attributes::ActivityTaskCompletedEventAttributes(a)) => {
                if let Some(id) = sched_to_id.get(&a.scheduled_event_id) {
                    summary.steps.entry(id.clone()).or_default().completed += 1;
                }
            }
            _ => {}
        }
        match ev.event_type() {
            EventType::TimerFired => summary.timers_fired += 1,
            EventType::WorkflowTaskTimedOut => summary.workflow_task_timeouts += 1,
            EventType::WorkflowTaskFailed => summary.workflow_task_failures += 1,
            _ => {}
        }
    }
    summary.completed = events
        .last()
        .is_some_and(|e| e.event_type() == EventType::WorkflowExecutionCompleted);
    summary
}

/// Checks a summary for a run with `steps` steps and `timer_ms` between steps.
/// Returns human-readable problems; empty means the history passes.
pub fn check(summary: &HistorySummary, steps: u32, timer_ms: u64) -> Vec<String> {
    let mut problems = Vec::new();
    if !summary.completed {
        problems.push("history does not end with WorkflowExecutionCompleted".to_owned());
    }
    for step in 1..=steps {
        let id = step_activity_id(step);
        match summary.steps.get(&id) {
            None => problems.push(format!("{id}: never scheduled")),
            Some(s) => {
                if s.scheduled != 1 {
                    problems.push(format!(
                        "{id}: scheduled {} times, expected exactly 1",
                        s.scheduled
                    ));
                }
                if s.completed != 1 {
                    problems.push(format!(
                        "{id}: completed {} times, expected exactly 1",
                        s.completed
                    ));
                }
            }
        }
    }
    let extra: Vec<&String> = summary
        .steps
        .keys()
        .filter(|k| !(1..=steps).any(|s| step_activity_id(s) == **k))
        .collect();
    if !extra.is_empty() {
        problems.push(format!("unexpected activity ids in history: {extra:?}"));
    }
    let want_timers = if timer_ms > 0 {
        steps.saturating_sub(1)
    } else {
        0
    };
    if summary.timers_fired != want_timers {
        problems.push(format!(
            "{} timers fired, expected {want_timers}",
            summary.timers_fired
        ));
    }
    if summary.workflow_task_failures != 0 {
        problems.push(format!(
            "{} workflow task failures (possible nondeterminism)",
            summary.workflow_task_failures
        ));
    }
    problems
}

#[cfg(test)]
mod tests {
    use super::*;
    use temporalio_common::protos::temporal::api::history::v1::{
        ActivityTaskCompletedEventAttributes, ActivityTaskScheduledEventAttributes,
        ActivityTaskStartedEventAttributes, TimerFiredEventAttributes,
        WorkflowExecutionCompletedEventAttributes,
    };

    fn ev(id: i64, et: EventType, attrs: Option<Attributes>) -> HistoryEvent {
        HistoryEvent {
            event_id: id,
            event_type: et as i32,
            attributes: attrs,
            ..Default::default()
        }
    }

    /// Hand-built minimal history: n steps, each scheduled/started/completed once, timers
    /// between. (Workflow-task events are omitted; the checker ignores them.)
    fn history(n: u32, retry_step: Option<u32>, double_schedule: Option<u32>) -> Vec<HistoryEvent> {
        let mut out = Vec::new();
        let mut id = 0i64;
        let mut next = || {
            id += 1;
            id
        };
        for step in 1..=n {
            let times = if double_schedule == Some(step) { 2 } else { 1 };
            for _ in 0..times {
                let sid = next();
                out.push(ev(
                    sid,
                    EventType::ActivityTaskScheduled,
                    Some(Attributes::ActivityTaskScheduledEventAttributes(
                        ActivityTaskScheduledEventAttributes {
                            activity_id: step_activity_id(step),
                            ..Default::default()
                        },
                    )),
                ));
                let st = next();
                out.push(ev(
                    st,
                    EventType::ActivityTaskStarted,
                    Some(Attributes::ActivityTaskStartedEventAttributes(
                        ActivityTaskStartedEventAttributes {
                            scheduled_event_id: sid,
                            attempt: if retry_step == Some(step) { 2 } else { 1 },
                            ..Default::default()
                        },
                    )),
                ));
                out.push(ev(
                    next(),
                    EventType::ActivityTaskCompleted,
                    Some(Attributes::ActivityTaskCompletedEventAttributes(
                        ActivityTaskCompletedEventAttributes {
                            scheduled_event_id: sid,
                            started_event_id: st,
                            ..Default::default()
                        },
                    )),
                ));
            }
            if step < n {
                out.push(ev(
                    next(),
                    EventType::TimerFired,
                    Some(Attributes::TimerFiredEventAttributes(
                        TimerFiredEventAttributes::default(),
                    )),
                ));
            }
        }
        out.push(ev(
            next(),
            EventType::WorkflowExecutionCompleted,
            Some(Attributes::WorkflowExecutionCompletedEventAttributes(
                WorkflowExecutionCompletedEventAttributes::default(),
            )),
        ));
        out
    }

    #[test]
    fn clean_history_passes() {
        let s = summarize(&history(5, None, None));
        assert!(s.completed);
        assert_eq!(s.timers_fired, 4);
        assert!(check(&s, 5, 2000).is_empty(), "{:?}", check(&s, 5, 2000));
    }

    #[test]
    fn retried_in_flight_step_still_passes() {
        let s = summarize(&history(5, Some(3), None));
        assert_eq!(s.steps["step-3"].last_attempt, 2);
        assert!(check(&s, 5, 2000).is_empty());
    }

    #[test]
    fn rescheduled_step_fails() {
        let s = summarize(&history(5, None, Some(2)));
        let p = check(&s, 5, 2000);
        assert!(
            p.iter().any(|m| m.contains("step-2: scheduled 2 times")),
            "{p:?}"
        );
    }

    #[test]
    fn incomplete_history_fails() {
        let mut h = history(5, None, None);
        h.pop();
        let p = check(&summarize(&h), 5, 2000);
        assert!(
            p.iter().any(|m| m.contains("WorkflowExecutionCompleted")),
            "{p:?}"
        );
    }

    #[test]
    fn wrong_step_count_fails() {
        let s = summarize(&history(4, None, None));
        assert!(!check(&s, 5, 2000).is_empty());
    }
}
