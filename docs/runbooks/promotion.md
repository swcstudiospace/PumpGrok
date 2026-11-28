 # Promotion runbook (v4)

 Strategy stages come from the promotion surface and are reported read-only by the doctor. Stages move `BACKTEST` to `PAPER` to `LIVE_ELIGIBLE` on recorded evidence and never skip. `LIVE` is derived from `LIVE_ELIGIBLE` plus the arm record and is never stored. A stage change needs a `human:` or `gate:` writer; a non-writer caller raises instead of writing.

 ```bash
 uv run pumpgrok doctor
 ```

 Stages appear as `stage <strategy> stage=<stage>` (`stages none` when no row exists). Demote a strategy one stage with the promotion verb:

 ```bash
 uv run pumpgrok promotion demote --strategy momentum_breakout --by human:operator
 ```

 An unknown strategy id is refused (`promotion demote refused: unknown strategy ...`, exit 0) and nothing is written. The `promotion` section of `var/health.json` carries `stages` and `recent` (see `src/pumpgrok/supervisor/health.py`). Per-strategy counters (`pumpgrok_strategy_p_total`, `pumpgrok_strategy_l_total`) and the stage gauge (`pumpgrok_strategy_stage`, `strategy`/`stage` labels only) emit in event mode only (see `src/pumpgrok/supervisor/metrics_events.py`).
