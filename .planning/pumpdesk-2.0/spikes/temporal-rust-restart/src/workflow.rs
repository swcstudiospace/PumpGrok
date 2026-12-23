//! The workflow and its activity.
//!
//! The workflow runs `steps` activities in order, with an optional durable timer between them,
//! and returns the sum of their values. Every activity result is recorded in the workflow's
//! history by the Temporal server. When a worker dies, a new worker replays that history:
//! the workflow code runs again from the top, but each `execute_activity` call whose result is
//! already in history resolves immediately from history instead of running the activity again.
//! That is the property the restart test checks.
#![allow(unreachable_pub)]

use crate::{
    PROGRESS_LOG_ENV, STEP_ACTIVITY_TYPE,
    model::{SpikeInput, SpikeOutput, StepInput, StepOutput, step_activity_id, step_value},
};
use std::{io::Write, time::Duration};
use temporalio_macros::{activities, workflow, workflow_methods};
use temporalio_sdk::{
    ActivityOptions, WorkflowContext, WorkflowResult,
    activities::{ActivityContext, ActivityError},
};

/// Per-attempt limit for a step activity. If the worker running it is killed, the server
/// retries the activity on another worker after this timeout.
pub const STEP_START_TO_CLOSE: Duration = Duration::from_secs(10);

/// The spike workflow. Registered under the type name [`crate::WORKFLOW_TYPE`].
#[workflow]
#[derive(Default)]
pub struct RestartSpikeWorkflow;

#[workflow_methods]
impl RestartSpikeWorkflow {
    #[run(name = "RestartSpikeWorkflow")]
    pub async fn run(
        ctx: &mut WorkflowContext<Self>,
        input: SpikeInput,
    ) -> WorkflowResult<SpikeOutput> {
        let mut steps = Vec::with_capacity(input.steps as usize);
        for step in 1..=input.steps {
            let out = ctx
                .execute_activity(
                    SpikeActivities::run_step,
                    StepInput {
                        step,
                        sleep_ms: input.step_sleep_ms,
                    },
                    ActivityOptions::with_start_to_close_timeout(STEP_START_TO_CLOSE)
                        .activity_id(step_activity_id(step))
                        .build(),
                )
                .await?;
            steps.push(out);
            if step < input.steps && input.timer_ms > 0 {
                // Durable timer: recorded in history, survives worker restarts.
                ctx.timer(Duration::from_millis(input.timer_ms)).await;
            }
        }
        let total = steps.iter().map(|s| s.value).sum();
        Ok(SpikeOutput { total, steps })
    }
}

/// Activities for the spike. The activity is the only place with side effects.
pub struct SpikeActivities;

#[activities]
impl SpikeActivities {
    /// One step: log "start", sleep, log "done", return the step's deterministic value.
    ///
    /// The log lines are the side effect the test inspects: a step that finished before the
    /// kill must have exactly one "start" line in the whole log.
    #[activity(name = STEP_ACTIVITY_TYPE)]
    pub async fn run_step(
        ctx: ActivityContext,
        input: StepInput,
    ) -> Result<StepOutput, ActivityError> {
        let attempt = ctx.info().attempt;
        let pid = std::process::id();
        append_progress(&format!(
            "start step={} attempt={attempt} pid={pid}",
            input.step
        ))?;
        tokio::time::sleep(Duration::from_millis(input.sleep_ms)).await;
        append_progress(&format!(
            "done step={} attempt={attempt} pid={pid}",
            input.step
        ))?;
        Ok(StepOutput {
            step: input.step,
            value: step_value(input.step),
            worker_pid: pid,
            attempt,
        })
    }
}

/// Appends one line to the progress log named by [`PROGRESS_LOG_ENV`], if set.
/// Each line is written with a single `write_all` on an `O_APPEND` file, so lines from
/// different processes do not interleave.
fn append_progress(line: &str) -> std::io::Result<()> {
    let Ok(path) = std::env::var(PROGRESS_LOG_ENV) else {
        return Ok(());
    };
    let mut f = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(path)?;
    f.write_all(format!("{line}\n").as_bytes())?;
    f.sync_data()
}
