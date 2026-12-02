"""The serve exit source's last-open memory is bounded (SPE-41347 follow-up).

``_LiveCurveSource`` remembers the newest non-complete snapshot per mint
so a graduated position can close at its last pre-graduation reserves.
It stored one entry per mint ever quoted and never pruned: over a long
serve the mint universe grows without bound and this map grows with it.
It is now bounded like the price source's own maps -- least-recently-
stored eviction at the serve observation capacity. A mint whose entry
was evicted has no last open reserves, which the exit rules already
treat as no quote, never as a price.
"""

from __future__ import annotations

from pumpgrok.datafeed.feed_loop import _MAX_OBSERVATIONS, _LiveCurveSource
from pumpgrok.execution.paper_adapter.models import CurveSnapshot


class _FakePrices:
    """Hands back one open snapshot per mint, as the live source would."""

    async def curve(self, mint: str) -> CurveSnapshot:
        return CurveSnapshot(
            mint=mint,
            s_lamports=42_000_000_000,
            t_units=766_428_571,  # pragma: allowlist secret
            complete=False,
            source="rpc",
            ts=1_795_219_200.0,
        )


async def test_last_open_memory_is_bounded() -> None:
    source = _LiveCurveSource(_FakePrices())  # type: ignore[arg-type]
    mints = [f"m{i}" for i in range(_MAX_OBSERVATIONS + 44)]
    for mint in mints:
        snapshot = await source.curve(mint)
        assert snapshot is not None
    assert len(source._last_open) == _MAX_OBSERVATIONS
    for mint in mints[:44]:
        assert source.last_open_reserves(mint) is None
    for mint in mints[-_MAX_OBSERVATIONS:]:
        assert source.last_open_reserves(mint) == (42_000_000_000, 766_428_571)


async def test_completed_snapshot_is_not_remembered() -> None:
    class _CompletePrices:
        async def curve(self, mint: str) -> CurveSnapshot:
            return CurveSnapshot(
                mint=mint,
                s_lamports=42_000_000_000,
                t_units=766_428_571,  # pragma: allowlist secret
                complete=True,
                source="rpc",
                ts=1_795_219_200.0,
            )

    source = _LiveCurveSource(_CompletePrices())  # type: ignore[arg-type]
    await source.curve("m1")
    assert source.last_open_reserves("m1") is None


def test_capacity_constant_is_positive() -> None:
    assert isinstance(_MAX_OBSERVATIONS, int) and _MAX_OBSERVATIONS > 0
