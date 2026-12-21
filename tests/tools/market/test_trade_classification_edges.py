"""market.trades edges: malformed RPC shapes are not trades, and RPC failures are stale.

parse_trade_tx must return None, never raise, for a transaction it cannot classify. A failed
or malformed RPC read in fetch_trades raises DataStale, so a buy/sell ratio is never built on
a partial set of trades.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import Any

import pytest

from pumpgrok.core.errors import DataStale
from pumpgrok.tools.market.trades import Trade, fetch_trades, parse_trade_tx
from pumpgrok.tools.onchain.rpc import RpcError

MINT = "M" * 44
TRADER = "T" * 44
POOL = "P" * 44


def _balance(index: object, amount: object, *, mint: str = MINT) -> dict[str, Any]:
    return {"accountIndex": index, "mint": mint, "uiTokenAmount": {"amount": amount}}


def _tx(**meta_overrides: Any) -> dict[str, Any]:
    """A buy without owner data: the fee payer pays 10 lamports, gains 1_000 tokens."""
    meta: dict[str, Any] = {
        "err": None,
        "preBalances": [100, 0],
        "postBalances": [90, 0],
        "preTokenBalances": [_balance(2, "5000")],
        "postTokenBalances": [_balance(1, "1000"), _balance(2, "4000")],
    }
    meta.update(meta_overrides)
    return {
        "blockTime": 1_000,
        "meta": meta,
        "transaction": {"message": {"accountKeys": [TRADER, {"pubkey": POOL}]}},
    }


# --------------------------------------------------------------------------- parse_trade_tx


def test_plain_string_and_object_account_keys_both_parse() -> None:
    trade = parse_trade_tx(MINT, "sig", None, _tx())
    assert trade == Trade(
        ts=1_000, side="buy", wallet=TRADER, sol_lamports=10, token_units=1_000, signature="sig"
    )


@pytest.mark.parametrize(
    "tx",
    [
        "not a dict",
        {"meta": "not a dict"},
        {**_tx(), "meta": {**_tx()["meta"], "err": {"InstructionError": [0, "Custom"]}}},
        {**_tx(), "transaction": "not a dict"},
        {**_tx(), "transaction": {"message": {"accountKeys": [{"pubkey": 5}, 7]}}},
        _tx(preBalances="not a list"),
        _tx(preBalances=[], postBalances=[]),
        _tx(preBalances=["x"], postBalances=[90]),
        _tx(preBalances=[100], postBalances=[100]),
    ],
    ids=[
        "tx-not-dict",
        "meta-not-dict",
        "failed-tx",
        "transaction-not-dict",
        "no-usable-keys",
        "balances-not-list",
        "balances-empty",
        "balance-not-int",
        "no-sol-movement",
    ],
)
def test_unclassifiable_transactions_are_not_trades(tx: object) -> None:
    assert parse_trade_tx(MINT, "sig", 1, tx) is None


def test_a_trade_without_any_time_is_dropped() -> None:
    tx = _tx()
    del tx["blockTime"]
    assert parse_trade_tx(MINT, "sig", None, tx) is None
    fallback = parse_trade_tx(MINT, "sig", 42, tx)
    assert fallback is not None and fallback.ts == 42


def test_malformed_token_balance_entries_are_skipped() -> None:
    tx = _tx(
        preTokenBalances="not a list",
        postTokenBalances=[
            "not a dict",
            _balance(3, "999", mint="X" * 44),  # another mint
            _balance("1", "999"),  # index is not an int
            _balance(4, "not-a-number"),
            {"accountIndex": 5, "mint": MINT, "uiTokenAmount": "not a dict"},
            _balance(1, "250"),
        ],
    )
    trade = parse_trade_tx(MINT, "sig", 1, tx)
    assert trade is not None
    assert trade.token_units == 250


def test_price_of_a_zero_token_movement_is_zero() -> None:
    trade = Trade(ts=1, side="buy", wallet=TRADER, sol_lamports=10, token_units=0)
    assert trade.price_sol_per_token() == Decimal(0)


# --------------------------------------------------------------------------- fetch_trades


class _Rpc:
    """Scripted RPC: one signatures answer, then a transaction answer per signature."""

    def __init__(self, signatures: object, transactions: dict[str, object]) -> None:
        self._signatures = signatures
        self._transactions = transactions
        self.calls: list[str] = []

    async def call(self, method: str, params: list[Any]) -> object:
        self.calls.append(method)
        if method == "getSignaturesForAddress":
            if isinstance(self._signatures, Exception):
                raise self._signatures
            return self._signatures
        answer = self._transactions[params[0]]
        if isinstance(answer, BaseException):
            raise answer
        return answer


def _fetch(rpc: _Rpc, **kwargs: Any) -> list[Trade]:
    return asyncio.run(fetch_trades(MINT, rpc, **kwargs))  # type: ignore[arg-type]


def test_fetch_skips_bad_signature_entries_and_filters_by_time() -> None:
    rpc = _Rpc(
        [
            "not a dict",
            {"signature": 7},
            {"signature": "old", "blockTime": 5},
            {"signature": "untimed"},
            {"signature": "new", "blockTime": 50},
        ],
        {"new": _tx()},
    )
    trades = _fetch(rpc, since_ts=10)
    assert [trade.signature for trade in trades] == ["new"]
    assert rpc.calls == ["getSignaturesForAddress", "getTransaction"]


def test_fetch_signatures_failure_is_stale() -> None:
    with pytest.raises(DataStale, match="signatures failed"):
        _fetch(_Rpc(RpcError("down"), {}))


def test_fetch_malformed_signatures_are_stale() -> None:
    with pytest.raises(DataStale, match="signatures malformed"):
        _fetch(_Rpc({"not": "a list"}, {}))


def test_one_failed_transaction_read_makes_the_whole_fetch_stale() -> None:
    rpc = _Rpc(
        [{"signature": "ok", "blockTime": 1}, {"signature": "bad", "blockTime": 2}],
        {"ok": _tx(), "bad": RpcError("down")},
    )
    with pytest.raises(DataStale, match="transaction failed"):
        _fetch(rpc)
