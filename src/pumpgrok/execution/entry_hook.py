"""Injected entry policy: BUY curve reads are bound to one source object.

The adapter asks the policy before and after every awaited BUY read. A replaced
source, a class outside the supported set, a refused snapshot or a read error all
deny the entry. Sells and flatten never consult the policy, so protective exits
stay available. The policy never signs, never sends and never moves funds.

Replay provenance is granted only by a :class:`VerifiedReplay` token minted by
``verify_replay``. Live provenance is granted only by the live composition in
``paper_factory`` (``live=True``), which binds the exact ``LivePriceSource`` by
identity; under OD-04 (approved by human:Ove, 2026-12-01, paper entries only)
such a policy admits live RPC reads through the paper-entry gate. A bound
policy built with neither grant still checks source identity, but its curve
reads carry no admitted provenance and every BUY is refused.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from pumpgrok.datafeed.graduation import entry_refused
from pumpgrok.risk.entry_checks import EntryChecks, MintFacts
from pumpgrok.tools.onchain.curve_layout import CurveProvenance, paper_entry_price_allowed

if TYPE_CHECKING:
    from pumpgrok.execution.paper_adapter.models import CurveSnapshot
    from pumpgrok.execution.paper_factory import VerifiedReplay


class EntryRefusedError(ValueError):
    """A buy was refused by the entry gate; sells never raise this."""

    code = "entry_refused"


class EntryHook:
    """Stateless entry gate consulted before a buy fill."""

    def check_place(
        self,
        *,
        side: str,
        curve_source: str,
        complete: bool = False,
        entry_checks: EntryChecks | None = None,
        mint_facts: MintFacts | None = None,
    ) -> None:
        """Raise EntryRefusedError for a gated buy; pass through otherwise.

        When ``entry_checks`` and ``mint_facts`` are supplied, the Phase 17
        fail-closed entry checks run after the allowlist and graduation
        refusals and before any order reaches the adapter. With them
        absent the pre-existing hook behaviour is unchanged.
        """
        if side != "buy":
            return
        provenance = (
            CurveProvenance.VERIFIED_REPLAY
            if curve_source in ("fixture", "replay")
            else CurveProvenance.LIVE_RPC
            if curve_source == "rpc"
            else CurveProvenance.UNKNOWN
        )
        canonical_source = "fixture" if curve_source == "replay" else curve_source
        if not paper_entry_price_allowed(curve_source=canonical_source, provenance=provenance):
            raise EntryRefusedError(f"entry refused: source {curve_source!r} is not allowed")
        if entry_refused(complete=complete):
            raise EntryRefusedError("entry refused: curve is complete")
        if entry_checks is not None and mint_facts is not None:
            refusal = entry_checks.check(mint_facts)
            if refusal is not None:
                raise EntryRefusedError(f"entry refused: {refusal}")


__all__ = [
    "BoundEntryPolicy",
    "EntryDenied",
    "EntryPolicy",
    "bound_live_source",
    "bound_replay_source",
    "entry_provenance",
]


class EntryDenied(Exception):
    """An entry read was refused; ``detail`` is the operator-facing reason."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class EntryPolicy(Protocol):
    """Typed entry authority the adapter consults around each BUY read."""

    def check_source(self, source: object | None) -> str | None:
        """Refusal detail when ``source`` is not the bound, supported object; None admits."""

    def check_snapshot(self, snapshot: CurveSnapshot) -> str | None:
        """Refusal detail for an entry snapshot; None admits it."""


class BoundEntryPolicy:
    """Entry policy bound to one source object and the exact classes it may be.

    Membership is by exact type, so a subclass of a supported class is refused.
    Construction fails closed when the bound object is not itself supported.

    Provenance is per instance: only a policy built with ``replay`` (the
    ``VerifiedReplay`` token whose ``curves`` is this source) admits snapshots as
    verified replay, and only a policy built with ``live`` (by the paper
    factory's live composition, for the exact ``LivePriceSource``) admits
    snapshots as live RPC under the OD-04 paper-entry gate. A policy built
    with neither grant admits nothing.
    """

    __slots__ = ("_bound", "_provenance", "_supported")

    def __init__(
        self,
        source: object,
        *,
        supported: tuple[type, ...],
        replay: VerifiedReplay | None = None,
        live: bool = False,
    ) -> None:
        if not supported:
            raise ValueError("entry policy needs at least one supported source class")
        self._supported = frozenset(supported)
        if type(source) not in self._supported:
            raise ValueError(f"unsupported entry source {type(source).__qualname__}")
        if replay is not None and live:
            raise ValueError("entry policy takes a replay token or the live grant, not both")
        if replay is None:
            self._provenance = CurveProvenance.LIVE_RPC if live else CurveProvenance.UNKNOWN
        else:
            # Lazy: the factory imports this module at load time.
            from pumpgrok.execution.paper_factory import VerifiedReplay  # noqa: PLC0415

            if not isinstance(replay, VerifiedReplay) or replay.curves is not source:
                raise ValueError("entry policy replay token does not bind this source")
            self._provenance = CurveProvenance.VERIFIED_REPLAY
        self._bound = source

    @property
    def source(self) -> object:
        """The one source object this policy admits reads from."""
        return self._bound

    @property
    def provenance(self) -> CurveProvenance:
        """VERIFIED_REPLAY from a verify_replay token; LIVE_RPC from the live grant."""
        return self._provenance

    def check_source(self, source: object | None) -> str | None:
        if source is not self._bound:
            return "entry source replaced or absent"
        if type(source) not in self._supported:
            return f"unsupported entry source {type(source).__qualname__}"
        return None

    def check_snapshot(self, snapshot: CurveSnapshot) -> str | None:
        if not paper_entry_price_allowed(curve_source=snapshot.source, provenance=self._provenance):
            return f"curve layout {snapshot.source} reads are ASSUMED"
        return None


def bound_replay_source(policy: EntryPolicy | None) -> object | None:
    """The replay curve source a verified policy is bound to; None otherwise."""
    if (
        isinstance(policy, BoundEntryPolicy)
        and policy.provenance is CurveProvenance.VERIFIED_REPLAY
    ):
        return policy.source
    return None


def bound_live_source(policy: EntryPolicy | None) -> object | None:
    """The live curve source a live-granted policy is bound to; None otherwise."""
    if isinstance(policy, BoundEntryPolicy) and policy.provenance is CurveProvenance.LIVE_RPC:
        return policy.source
    return None


def entry_provenance(policy: EntryPolicy | None, snapshot: CurveSnapshot) -> CurveProvenance:
    """Provenance of a BUY snapshot, from how its read was bound.

    A verified policy admitted this read through its source identity checks
    (:meth:`BoundEntryPolicy.check_source` before and after the await), so the
    read is verified replay. A live-granted policy bound to the exact live
    source likewise establishes LIVE_RPC for its rpc reads. Otherwise nothing
    establishes provenance: an rpc label on an unbound read is UNKNOWN (a
    label alone grants no authority), a fixture label is an unverified
    fixture, and anything else is unknown.
    """
    if bound_replay_source(policy) is not None:
        return CurveProvenance.VERIFIED_REPLAY
    if bound_live_source(policy) is not None and snapshot.source == "rpc":
        return CurveProvenance.LIVE_RPC
    if snapshot.source == "fixture":
        return CurveProvenance.UNVERIFIED_FIXTURE
    return CurveProvenance.UNKNOWN
