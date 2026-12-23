//! Inputs, outputs and the pure maths behind the expected result.

use serde::{Deserialize, Serialize};

/// Input to the workflow.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct SpikeInput {
    /// Number of steps (one activity each). Must be at least 1.
    pub steps: u32,
    /// How long each activity sleeps, in milliseconds, to leave room for a mid-run kill.
    pub step_sleep_ms: u64,
    /// Durable timer between steps, in milliseconds (0 = no timer).
    pub timer_ms: u64,
}

impl Default for SpikeInput {
    fn default() -> Self {
        Self {
            steps: 5,
            step_sleep_ms: 3_000,
            timer_ms: 2_000,
        }
    }
}

/// Input to one step activity.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct StepInput {
    /// 1-based step number.
    pub step: u32,
    /// How long the activity sleeps before returning.
    pub sleep_ms: u64,
}

/// Output of one step activity; recorded in workflow history as the activity result.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct StepOutput {
    /// 1-based step number.
    pub step: u32,
    /// Deterministic value for this step (see [`step_value`]).
    pub value: u64,
    /// Process id of the worker that ran this activity attempt.
    pub worker_pid: u32,
    /// Activity attempt number as reported by Temporal (1 = first try).
    pub attempt: u32,
}

/// Output of the workflow.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct SpikeOutput {
    /// Sum of all step values; must equal [`expected_total`] for the input's step count.
    pub total: u64,
    /// Every step's recorded output, in order.
    pub steps: Vec<StepOutput>,
}

/// The value step `n` contributes: n squared. Deterministic, so the total is checkable.
pub fn step_value(step: u32) -> u64 {
    u64::from(step) * u64::from(step)
}

/// Expected workflow total for `steps` steps: 1² + 2² + ... + n² = n(n+1)(2n+1)/6.
pub fn expected_total(steps: u32) -> u64 {
    let n = u64::from(steps);
    n * (n + 1) * (2 * n + 1) / 6
}

/// Activity id used for step `n`, so history and logs line up by name.
pub fn step_activity_id(step: u32) -> String {
    format!("step-{step}")
}

/// Checks a workflow output against the input it was started with.
pub fn verify_output(input_steps: u32, output: &SpikeOutput) -> Result<(), String> {
    let expected = expected_total(input_steps);
    if output.total != expected {
        return Err(format!(
            "total is {}, expected {expected} for {input_steps} steps",
            output.total
        ));
    }
    if output.steps.len() != input_steps as usize {
        return Err(format!(
            "output has {} step results, expected {input_steps}",
            output.steps.len()
        ));
    }
    for (i, s) in output.steps.iter().enumerate() {
        let want = i as u32 + 1;
        if s.step != want || s.value != step_value(want) {
            return Err(format!(
                "step result #{want} is step {} value {}, expected step {want} value {}",
                s.step,
                s.value,
                step_value(want)
            ));
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn expected_total_matches_sum() {
        for n in 0..50u32 {
            let sum: u64 = (1..=n).map(step_value).sum();
            assert_eq!(expected_total(n), sum, "n = {n}");
        }
        assert_eq!(expected_total(5), 55);
    }

    fn out(steps: u32) -> SpikeOutput {
        SpikeOutput {
            total: expected_total(steps),
            steps: (1..=steps)
                .map(|s| StepOutput {
                    step: s,
                    value: step_value(s),
                    worker_pid: 1,
                    attempt: 1,
                })
                .collect(),
        }
    }

    #[test]
    fn verify_output_accepts_good_and_rejects_bad() {
        assert!(verify_output(5, &out(5)).is_ok());
        let mut bad = out(5);
        bad.total += 1;
        assert!(verify_output(5, &bad).is_err());
        let mut missing = out(5);
        missing.steps.pop();
        assert!(verify_output(5, &missing).is_err());
        let mut swapped = out(5);
        swapped.steps.swap(0, 1);
        assert!(verify_output(5, &swapped).is_err());
    }

    #[test]
    fn json_round_trip() {
        let o = out(3);
        let s = serde_json::to_string(&o).unwrap();
        assert_eq!(serde_json::from_str::<SpikeOutput>(&s).unwrap(), o);
    }
}
