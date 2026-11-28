 # Recorder runbook (v4)

 Seal a recorded dataset from a replay source. The source is `--replay <dir>` when given, else the bundled smoke fixture; the sealed output passes `load_dataset` unchanged.

 ```bash
 uv run pumpgrok run --mode paper --record my-dataset --replay tests/fixtures/replay/smoke
 ```

 The sealed directory lands in the working directory (`./my-dataset/`); remove it when done. Replay determinism vocabulary (seeded drain, golden hash) lives in the replay-and-backtest skill, never restated here. Replay the fixture with a one-shot paper pass:

 ```bash
 uv run pumpgrok run --mode paper --once --replay tests/fixtures/replay/smoke
 ```

 A bare `--duration` (without `--record`) is refused as not-implemented and exits 5. The live `--record NAME --duration S` path needs an RPC endpoint and wall-clock time, so it is not an offline step and is not run from here.
