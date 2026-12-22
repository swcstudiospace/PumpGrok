//! PumpDesk 2.0 spike (issue #273): a Temporal workflow written with the Rust SDK that
//! resumes correctly after its worker is killed with SIGKILL and a fresh worker is started.
//!
//! Layout:
//! - [`model`]: workflow and activity inputs/outputs, plus the pure "expected result" maths.
//! - [`workflow`]: the workflow (`RestartSpikeWorkflow`) and its activity (`SpikeActivities`).
//! - [`history_check`]: checks a fetched workflow history: each step's activity was scheduled
//!   once and completed once, and the workflow completed.
//! - [`progress_log`]: checks the side-effect log the activity writes, around the kill marker
//!   the test script writes, to prove that steps finished before the kill were not re-run.
//! - [`cli`]: tiny hand-rolled flag parsing for the two binaries.

pub mod cli;
pub mod history_check;
pub mod model;
pub mod progress_log;
pub mod workflow;

/// Task queue the worker polls and the starter targets.
pub const TASK_QUEUE: &str = "pumpdesk-spike-restart";

/// Default fixed workflow id used by the starter and the restart test script.
pub const DEFAULT_WORKFLOW_ID: &str = "pumpdesk-spike-restart";

/// Workflow type name as recorded in history (set explicitly so renaming the Rust struct
/// cannot silently break replay of old histories).
pub const WORKFLOW_TYPE: &str = "RestartSpikeWorkflow";

/// Activity type name as recorded in history.
pub const STEP_ACTIVITY_TYPE: &str = "pumpdesk_spike_step";

/// Environment variable naming the file the activity appends progress lines to.
pub const PROGRESS_LOG_ENV: &str = "SPIKE_PROGRESS_LOG";
