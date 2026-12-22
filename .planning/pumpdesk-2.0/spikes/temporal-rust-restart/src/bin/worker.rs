//! Worker: polls the spike task queue and runs the workflow and its activity.
//!
//! Connection settings come from Temporal's standard client config (environment variables such
//! as TEMPORAL_ADDRESS / TEMPORAL_NAMESPACE, or a config profile); with nothing set it uses
//! localhost:7233 and namespace "default".
//!
//! Set SPIKE_PROGRESS_LOG to a file path to have the activity append progress lines there.

use temporal_rust_restart::{
    TASK_QUEUE,
    workflow::{RestartSpikeWorkflow, SpikeActivities},
};
use temporalio_client::{
    Client, ClientOptions, Connection, envconfig::LoadClientConfigProfileOptions,
};
use temporalio_sdk::{Runtime, Worker, WorkerOptions};

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let runtime = Runtime::from_current_tokio(Default::default())?;
    let (conn_opts, client_opts) =
        ClientOptions::load_from_config(LoadClientConfigProfileOptions::default())?;
    let connection = Connection::connect(conn_opts).await?;
    let client = Client::new(connection, client_opts)?;

    let worker_options = WorkerOptions::new(TASK_QUEUE)
        .register_workflow::<RestartSpikeWorkflow>()?
        .register_activities(SpikeActivities)
        .build();

    let mut worker = Worker::new(&runtime, client, worker_options)?;
    println!(
        "restart-worker pid={} polling task queue {TASK_QUEUE}",
        std::process::id()
    );
    worker.run().await?;
    Ok(())
}
