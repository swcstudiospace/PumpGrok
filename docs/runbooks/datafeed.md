 # Datafeed runbook (v4)

 Read the datafeed health from the doctor and the health file; never adjust the clock.

 ```bash
 uv run pumpgrok doctor
 ```

 Source states (`live`, `stale`, `resyncing`, `disconnected`) appear as `source <name> status=<state>`. A name the runtime does not recognise reports `status=unknown` as a warning line. A source that has never framed is not stale; resync holds until the next good frame. State ownership lives in `src/pumpgrok/events/sources.py`; staleness windows live in the owning feed-health file, never restated here.

 Data age is also exposed as the `pumpgrok_data_age_seconds{source}` gauge, one series per source name. The `events` section of `var/health.json` carries `depth`, `sources` and `dlq` (see `src/pumpgrok/supervisor/health.py` for the body shape).

 ```bash
 uv run pumpgrok run --mode paper --once --replay tests/fixtures/replay/smoke
 ```

 Stale-source alerts fire from `docs/observability/alerts.yaml` (`pumpgrok_data_age_seconds > 300`).

 Failed handler attempts are handed to the dead-letter queue. List the sidecar DLQ rows read-only:

 ```bash
 uv run pumpgrok events dlq list
 ```

 With the sidecar disabled the verb refuses (`refused: events disabled`) and exits 0; nothing is listed. The `replay` and `purge` verbs take a DLQ row name (see `uv run pumpgrok events dlq replay --help`); both operate on the row name only, never on payload contents.
