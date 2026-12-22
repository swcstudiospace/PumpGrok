//! Replay tests: no Temporal server, no downloads.
//!
//! These build workflow histories by hand, shaped like what the server records, and replay them
//! against the real workflow code with the SDK's `WorkflowReplayer`. Replay is the mechanism a
//! fresh worker uses to resume after the old one died: it re-runs the workflow code and feeds
//! it recorded results instead of executing activities again. If replay of a history fails, a
//! restarted worker could not have resumed that workflow.
//!
//! The histories are synthetic: they show the workflow code is deterministic against the
//! history shape we expect, not that a real server produces exactly this shape. A history saved
//! by `run-restart-test.sh` from a real server should be replayed too (see README).

use std::time::Duration;
use temporal_rust_restart::{
    STEP_ACTIVITY_TYPE, TASK_QUEUE, WORKFLOW_TYPE,
    model::{SpikeInput, SpikeOutput, StepOutput, expected_total, step_activity_id, step_value},
    workflow::RestartSpikeWorkflow,
};
use temporalio_client::WorkflowHistory;
use temporalio_common::protos::{
    coresdk::AsJsonPayloadExt,
    temporal::api::{
        common::v1::{ActivityType, Payloads, WorkflowType},
        enums::v1::{EventType, TaskQueueKind, TimeoutType},
        history::v1::{
            ActivityTaskCompletedEventAttributes, ActivityTaskScheduledEventAttributes,
            ActivityTaskStartedEventAttributes, History, HistoryEvent, TimerFiredEventAttributes,
            TimerStartedEventAttributes, WorkflowExecutionCompletedEventAttributes,
            WorkflowExecutionStartedEventAttributes, WorkflowTaskCompletedEventAttributes,
            WorkflowTaskScheduledEventAttributes, WorkflowTaskStartedEventAttributes,
            WorkflowTaskTimedOutEventAttributes, history_event::Attributes,
        },
        sdk::v1::WorkflowTaskCompletedMetadata,
        taskqueue::v1::TaskQueue,
    },
};
use temporalio_sdk::workflow_replayer::{
    WorkflowReplayError, WorkflowReplayFailure, WorkflowReplayer, WorkflowReplayerOptions,
};

/// Tiny history builder: assigns event ids and tracks the last workflow-task ids.
struct Builder {
    events: Vec<HistoryEvent>,
    wft_scheduled: i64,
    wft_started: i64,
    wft_completed: i64,
}

impl Builder {
    fn new(input: &SpikeInput) -> Self {
        let mut b = Builder {
            events: Vec::new(),
            wft_scheduled: 0,
            wft_started: 0,
            wft_completed: 0,
        };
        b.push(
            EventType::WorkflowExecutionStarted,
            Attributes::WorkflowExecutionStartedEventAttributes(
                WorkflowExecutionStartedEventAttributes {
                    workflow_type: Some(WorkflowType {
                        name: WORKFLOW_TYPE.to_owned(),
                    }),
                    task_queue: Some(TaskQueue {
                        name: TASK_QUEUE.to_owned(),
                        kind: TaskQueueKind::Normal as i32,
                        normal_name: String::new(),
                    }),
                    input: Some(Payloads {
                        payloads: vec![input.as_json_payload().unwrap()],
                    }),
                    workflow_task_timeout: Some(Duration::from_secs(10).try_into().unwrap()),
                    original_execution_run_id: "00000000-0000-4000-8000-000000000273".to_owned(),
                    workflow_id: "replay-test".to_owned(),
                    attempt: 1,
                    ..Default::default()
                },
            ),
        );
        b
    }

    fn push(&mut self, et: EventType, attrs: Attributes) -> i64 {
        let id = self.events.len() as i64 + 1;
        self.events.push(HistoryEvent {
            event_id: id,
            event_type: et as i32,
            event_time: Some(std::time::SystemTime::now().into()),
            attributes: Some(attrs),
            ..Default::default()
        });
        id
    }

    fn wft_scheduled(&mut self) {
        self.wft_scheduled = self.push(
            EventType::WorkflowTaskScheduled,
            Attributes::WorkflowTaskScheduledEventAttributes(
                WorkflowTaskScheduledEventAttributes::default(),
            ),
        );
    }

    fn wft_started(&mut self) {
        self.wft_started = self.push(
            EventType::WorkflowTaskStarted,
            Attributes::WorkflowTaskStartedEventAttributes(WorkflowTaskStartedEventAttributes {
                scheduled_event_id: self.wft_scheduled,
                ..Default::default()
            }),
        );
    }

    fn wft_completed(&mut self) {
        // A live 1.4 worker records Core's "legacy" internal flags on its first completed
        // workflow task (IdAndTypeDeterminismChecks = 1, UpsertSearchAttributeOnPatch = 2,
        // MoveTerminalCommands = 3, NexusOperationDeterminismChecks = 4). Without flag 1 in
        // history, Core skips the activity id/type checks during replay to stay compatible
        // with old histories, so we record it the way a real worker would.
        let sdk_metadata = (self.wft_completed == 0).then(|| WorkflowTaskCompletedMetadata {
            core_used_flags: vec![1, 2, 3, 4],
            ..Default::default()
        });
        self.wft_completed = self.push(
            EventType::WorkflowTaskCompleted,
            Attributes::WorkflowTaskCompletedEventAttributes(
                WorkflowTaskCompletedEventAttributes {
                    scheduled_event_id: self.wft_scheduled,
                    started_event_id: self.wft_started,
                    sdk_metadata,
                    ..Default::default()
                },
            ),
        );
    }

    fn full_wft(&mut self) {
        self.wft_scheduled();
        self.wft_started();
        self.wft_completed();
    }

    /// The dead worker's sticky queue never answers: the scheduled task times out and the
    /// server schedules a new one on the normal queue. This is what history looks like when a
    /// worker is killed while a workflow task is pending.
    fn wft_sticky_timeout(&mut self) {
        self.wft_scheduled();
        self.push(
            EventType::WorkflowTaskTimedOut,
            Attributes::WorkflowTaskTimedOutEventAttributes(WorkflowTaskTimedOutEventAttributes {
                scheduled_event_id: self.wft_scheduled,
                started_event_id: 0,
                timeout_type: TimeoutType::ScheduleToStart as i32,
            }),
        );
    }

    fn activity(&mut self, step: u32, type_name: &str, attempt: i32, pid: u32) -> StepOutput {
        let sched = self.push(
            EventType::ActivityTaskScheduled,
            Attributes::ActivityTaskScheduledEventAttributes(
                ActivityTaskScheduledEventAttributes {
                    activity_id: step_activity_id(step),
                    activity_type: Some(ActivityType {
                        name: type_name.to_owned(),
                    }),
                    task_queue: Some(TaskQueue {
                        name: TASK_QUEUE.to_owned(),
                        kind: TaskQueueKind::Normal as i32,
                        normal_name: String::new(),
                    }),
                    workflow_task_completed_event_id: self.wft_completed,
                    ..Default::default()
                },
            ),
        );
        let started = self.push(
            EventType::ActivityTaskStarted,
            Attributes::ActivityTaskStartedEventAttributes(ActivityTaskStartedEventAttributes {
                scheduled_event_id: sched,
                attempt,
                ..Default::default()
            }),
        );
        let out = StepOutput {
            step,
            value: step_value(step),
            worker_pid: pid,
            attempt: attempt as u32,
        };
        self.push(
            EventType::ActivityTaskCompleted,
            Attributes::ActivityTaskCompletedEventAttributes(
                ActivityTaskCompletedEventAttributes {
                    scheduled_event_id: sched,
                    started_event_id: started,
                    result: Some(Payloads {
                        payloads: vec![out.as_json_payload().unwrap()],
                    }),
                    ..Default::default()
                },
            ),
        );
        out
    }

    fn timer(&mut self, timer_id: u32, ms: u64) {
        let started = self.push(
            EventType::TimerStarted,
            Attributes::TimerStartedEventAttributes(TimerStartedEventAttributes {
                timer_id: timer_id.to_string(),
                start_to_fire_timeout: Some(Duration::from_millis(ms).try_into().unwrap()),
                workflow_task_completed_event_id: self.wft_completed,
            }),
        );
        self.push(
            EventType::TimerFired,
            Attributes::TimerFiredEventAttributes(TimerFiredEventAttributes {
                timer_id: timer_id.to_string(),
                started_event_id: started,
            }),
        );
    }

    fn completed(&mut self, result: &SpikeOutput) {
        self.push(
            EventType::WorkflowExecutionCompleted,
            Attributes::WorkflowExecutionCompletedEventAttributes(
                WorkflowExecutionCompletedEventAttributes {
                    result: Some(Payloads {
                        payloads: vec![result.as_json_payload().unwrap()],
                    }),
                    workflow_task_completed_event_id: self.wft_completed,
                    ..Default::default()
                },
            ),
        );
    }

    fn into_history(self) -> WorkflowHistory {
        History {
            events: self.events,
        }
        .into()
    }
}

/// Options for shaping a synthetic history.
#[derive(Default)]
struct Shape {
    /// After this step's activity completes, insert a sticky workflow-task timeout and pretend
    /// the next step's activity attempt was retried on a new worker (attempt 2, new pid).
    kill_after_step: Option<u32>,
    /// Record this step's activity under a different type name (negative control).
    wrong_type_at: Option<u32>,
    /// Record only this many steps, then complete (negative control).
    record_steps: Option<u32>,
}

fn build(input: &SpikeInput, shape: &Shape) -> WorkflowHistory {
    let mut b = Builder::new(input);
    b.full_wft();
    let recorded = shape.record_steps.unwrap_or(input.steps);
    let mut outputs = Vec::new();
    let mut timer_seq = 0;
    let mut pid = 100;
    let mut next_attempt = 1;
    for step in 1..=recorded {
        let type_name = if shape.wrong_type_at == Some(step) {
            "some_other_activity"
        } else {
            STEP_ACTIVITY_TYPE
        };
        outputs.push(b.activity(step, type_name, next_attempt, pid));
        next_attempt = 1;
        if shape.kill_after_step == Some(step) {
            // Worker 100 dies here. Its sticky queue times out, worker 200 takes over, and the
            // next activity (in flight at the kill) is retried as attempt 2.
            b.wft_sticky_timeout();
            pid = 200;
            next_attempt = 2;
        }
        b.full_wft();
        if step < recorded && input.timer_ms > 0 {
            timer_seq += 1;
            b.timer(timer_seq, input.timer_ms);
            b.full_wft();
        }
    }
    let total = outputs.iter().map(|o| o.value).sum();
    b.completed(&SpikeOutput {
        total,
        steps: outputs,
    });
    b.into_history()
}

async fn replay(history: WorkflowHistory) -> Result<(), WorkflowReplayError> {
    let replayer = WorkflowReplayer::new(
        WorkflowReplayerOptions::new()
            .register_workflow::<RestartSpikeWorkflow>()
            .expect("register workflow")
            .build(),
    )?;
    replayer.replay_workflow(history).await
}

fn input() -> SpikeInput {
    SpikeInput {
        steps: 5,
        step_sleep_ms: 3_000,
        timer_ms: 2_000,
    }
}

#[tokio::test]
async fn clean_history_replays() {
    replay(build(&input(), &Shape::default()))
        .await
        .expect("clean 5-step history must replay");
}

#[tokio::test]
async fn history_with_worker_restart_replays() {
    // Same workflow, but history shows a worker dying after step 2 and a new worker finishing.
    replay(build(
        &input(),
        &Shape {
            kill_after_step: Some(2),
            ..Default::default()
        },
    ))
    .await
    .expect("history with a mid-run worker restart must replay");
}

#[tokio::test]
async fn history_without_timers_replays() {
    let input = SpikeInput {
        timer_ms: 0,
        ..input()
    };
    replay(build(
        &input,
        &Shape {
            kill_after_step: Some(3),
            ..Default::default()
        },
    ))
    .await
    .expect("timer-free history must replay");
}

#[tokio::test]
async fn wrong_activity_type_is_nondeterministic() {
    let err = replay(build(
        &input(),
        &Shape {
            wrong_type_at: Some(3),
            ..Default::default()
        },
    ))
    .await
    .expect_err("a history recording a different activity must not replay");
    assert!(
        matches!(
            err,
            WorkflowReplayError::Replay(WorkflowReplayFailure::Nondeterminism { .. })
        ),
        "expected nondeterminism, got {err:?}"
    );
}

#[tokio::test]
async fn missing_step_does_not_replay() {
    // History says the workflow completed after 4 steps, but the code (input steps = 5) wants a
    // fifth activity. A worker must refuse such a history rather than silently diverge.
    let err = replay(build(
        &input(),
        &Shape {
            record_steps: Some(4),
            ..Default::default()
        },
    ))
    .await
    .expect_err("a history with a missing step must not replay");
    eprintln!("missing-step replay error (expected): {err}");
}

#[tokio::test]
async fn wrong_activity_id_is_nondeterministic() {
    // Same activity type, but the history's step 2 was recorded under a different activity id.
    let mut events = match build(&input(), &Shape::default()).into_events().await {
        Ok(e) => e,
        Err(e) => panic!("collect events: {e}"),
    };
    let mut changed = false;
    for ev in &mut events {
        if let Some(Attributes::ActivityTaskScheduledEventAttributes(a)) = ev.attributes.as_mut()
            && a.activity_id == step_activity_id(2)
        {
            a.activity_id = "step-two".to_owned();
            changed = true;
        }
    }
    assert!(changed);
    let err = replay(History { events }.into())
        .await
        .expect_err("a history with a different activity id must not replay");
    assert!(
        matches!(
            err,
            WorkflowReplayError::Replay(WorkflowReplayFailure::Nondeterminism { .. })
        ),
        "expected nondeterminism, got {err:?}"
    );
}

#[tokio::test]
async fn history_survives_json_round_trip() {
    // `restart-starter history` saves history as JSON and `restart-starter replay` reads it
    // back; check that path with the restart-shaped synthetic history.
    let events = build(
        &input(),
        &Shape {
            kill_after_step: Some(2),
            ..Default::default()
        },
    )
    .into_events()
    .await
    .expect("collect events");
    let json = serde_json::to_vec_pretty(&History { events }).expect("to json");
    let history = WorkflowHistory::from_json(&json).expect("from json");
    replay(history)
        .await
        .expect("JSON round-tripped history must replay");
}

#[test]
fn synthetic_result_matches_expected_total() {
    let sum: u64 = (1..=input().steps).map(step_value).sum();
    assert_eq!(sum, expected_total(input().steps));
}
