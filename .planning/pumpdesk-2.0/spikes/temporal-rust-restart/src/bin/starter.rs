//! Starter and checker for the restart spike.
//!
//! Subcommands (all flags optional unless noted):
//!
//!   start      --workflow-id ID --steps N --step-sleep-ms MS --timer-ms MS
//!              Start the workflow with a fixed id and exit (prints the run id).
//!   result     --workflow-id ID --steps N --timeout-secs S
//!              Wait for the workflow result, print it as JSON, check the total.
//!   run        (start + result in one process; flags of both)
//!   history    --workflow-id ID --steps N --timer-ms MS --out FILE
//!              Fetch history, save it as JSON to FILE, check each step was scheduled
//!              once and completed once.
//!   check-log  --log FILE --steps N
//!              Check the activity progress log around the KILL marker (no server needed).
//!   replay     --history FILE
//!              Replay a saved history against this build's workflow code (no server needed).
//!
//! Server subcommands use Temporal's standard client config (env vars such as
//! TEMPORAL_ADDRESS / TEMPORAL_NAMESPACE, or a profile); default localhost:7233, "default".

use std::{process::ExitCode, time::Duration};
use temporal_rust_restart::{
    DEFAULT_WORKFLOW_ID, TASK_QUEUE,
    cli::Args,
    history_check,
    model::{SpikeInput, SpikeOutput, verify_output},
    progress_log,
    workflow::RestartSpikeWorkflow,
};
use temporalio_client::{
    Client, ClientOptions, Connection, WorkflowFetchHistoryOptions, WorkflowGetResultOptions,
    WorkflowHistory, WorkflowStartOptions, envconfig::LoadClientConfigProfileOptions,
};
use temporalio_common::protos::temporal::api::history::v1::History;
use temporalio_sdk::workflow_replayer::{WorkflowReplayer, WorkflowReplayerOptions};

type BoxError = Box<dyn std::error::Error>;

#[tokio::main]
async fn main() -> ExitCode {
    let args = match Args::parse(std::env::args().skip(1)) {
        Ok(a) => a,
        Err(e) => return fail(&e),
    };
    let outcome = match args.command.as_deref() {
        Some("start") => start(&args).await,
        Some("result") => result(&args).await,
        Some("run") => match start(&args).await {
            Ok(()) => result(&args).await,
            Err(e) => Err(e),
        },
        Some("history") => history(&args).await,
        Some("check-log") => check_log(&args),
        Some("replay") => replay(&args).await,
        _ => Err("usage: restart-starter <start|result|run|history|check-log|replay> [--flag value]...\n\
                  see the comment at the top of src/bin/starter.rs"
            .into()),
    };
    match outcome {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => fail(&e.to_string()),
    }
}

fn fail(msg: &str) -> ExitCode {
    eprintln!("restart-starter: {msg}");
    ExitCode::FAILURE
}

async fn connect() -> Result<Client, BoxError> {
    let (conn_opts, client_opts) =
        ClientOptions::load_from_config(LoadClientConfigProfileOptions::default())?;
    let connection = Connection::connect(conn_opts).await?;
    Ok(Client::new(connection, client_opts)?)
}

fn input_from(args: &Args) -> Result<SpikeInput, BoxError> {
    let d = SpikeInput::default();
    let input = SpikeInput {
        steps: args.num_or("steps", d.steps)?,
        step_sleep_ms: args.num_or("step-sleep-ms", d.step_sleep_ms)?,
        timer_ms: args.num_or("timer-ms", d.timer_ms)?,
    };
    if input.steps == 0 {
        return Err("--steps must be at least 1".into());
    }
    Ok(input)
}

async fn start(args: &Args) -> Result<(), BoxError> {
    let input = input_from(args)?;
    let workflow_id = args.str_or("workflow-id", DEFAULT_WORKFLOW_ID);
    let client = connect().await?;
    // Default id policies: starting fails if a run with this id is still open, and a new run
    // is allowed once the previous one has closed.
    let handle = client
        .start_workflow(
            RestartSpikeWorkflow::run,
            input.clone(),
            WorkflowStartOptions::new(TASK_QUEUE, workflow_id.clone()).build(),
        )
        .await?;
    println!(
        "started workflow_id={workflow_id} run_id={} input={}",
        handle.run_id().unwrap_or("?"),
        serde_json::to_string(&input)?
    );
    Ok(())
}

async fn result(args: &Args) -> Result<(), BoxError> {
    let input = input_from(args)?;
    let workflow_id = args.str_or("workflow-id", DEFAULT_WORKFLOW_ID);
    let timeout = Duration::from_secs(args.num_or("timeout-secs", 180u64)?);
    let client = connect().await?;
    let handle = client.get_workflow_handle::<RestartSpikeWorkflow>(workflow_id.clone());
    let output: SpikeOutput = tokio::time::timeout(
        timeout,
        handle.get_result(WorkflowGetResultOptions::default()),
    )
    .await
    .map_err(|_| format!("no result for {workflow_id} within {timeout:?}"))??;
    println!("result {}", serde_json::to_string(&output)?);
    verify_output(input.steps, &output)?;
    let pids: std::collections::BTreeSet<u32> = output.steps.iter().map(|s| s.worker_pid).collect();
    println!(
        "result OK: total={} over {} steps, run by worker pids {pids:?}",
        output.total,
        output.steps.len()
    );
    Ok(())
}

async fn history(args: &Args) -> Result<(), BoxError> {
    let input = input_from(args)?;
    let workflow_id = args.str_or("workflow-id", DEFAULT_WORKFLOW_ID);
    let out = args.required("out")?;
    let client = connect().await?;
    let handle = client.get_workflow_handle::<RestartSpikeWorkflow>(workflow_id);
    let events = handle
        .fetch_history(WorkflowFetchHistoryOptions::default())
        .into_events()
        .await?;
    let json = serde_json::to_vec_pretty(&History {
        events: events.clone(),
    })?;
    std::fs::write(&out, json)?;
    let summary = history_check::summarize(&events);
    println!("history saved to {out} ({} events)", summary.events);
    for (id, s) in &summary.steps {
        println!(
            "  {id}: scheduled={} completed={} last_attempt={}",
            s.scheduled, s.completed, s.last_attempt
        );
    }
    println!(
        "  timers_fired={} workflow_task_timeouts={} workflow_task_failures={} completed={}",
        summary.timers_fired,
        summary.workflow_task_timeouts,
        summary.workflow_task_failures,
        summary.completed
    );
    let problems = history_check::check(&summary, input.steps, input.timer_ms);
    if problems.is_empty() {
        println!("history OK: every step scheduled once and completed once");
        Ok(())
    } else {
        Err(format!("history check failed:\n  {}", problems.join("\n  ")).into())
    }
}

fn check_log(args: &Args) -> Result<(), BoxError> {
    let path = args.required("log")?;
    let steps = input_from(args)?.steps;
    let text = std::fs::read_to_string(&path)?;
    let entries = progress_log::parse(&text)?;
    match progress_log::check(&entries, steps) {
        Ok(r) => {
            println!(
                "progress log OK: killed pid {}; done before kill {:?} (each started once); \
                 done after kill {:?}; in-flight step(s) retried {:?}",
                r.killed_pid, r.done_before_kill, r.done_after_kill, r.retried_in_flight
            );
            Ok(())
        }
        Err(p) => Err(format!("progress log check failed:\n  {}", p.join("\n  ")).into()),
    }
}

async fn replay(args: &Args) -> Result<(), BoxError> {
    let path = args.required("history")?;
    let bytes = std::fs::read(&path)?;
    let history = WorkflowHistory::from_json(&bytes)?;
    let replayer = WorkflowReplayer::new(
        WorkflowReplayerOptions::new()
            .register_workflow::<RestartSpikeWorkflow>()?
            .build(),
    )?;
    replayer.replay_workflow(history).await?;
    println!("replay OK: {path} is deterministic against this build's workflow code");
    Ok(())
}
