"""Strategy framework package (STR-01..06).

Legacy screening, three baselines and paper flow strategies. No LLM
client is reachable from this package (STR-05: the runtime is the only
entry point and it never imports the Grok gateway).
"""

from __future__ import annotations

from pumpgrok.strategies.base import (
    Intent,
    Side,
    Strategy,
    StrategyContext,
    TapePoint,
    TickSnapshot,
    source_digest,
    version_id,
)

__all__ = [
    "Intent",
    "Side",
    "Strategy",
    "StrategyContext",
    "TapePoint",
    "TickSnapshot",
    "source_digest",
    "version_id",
]
