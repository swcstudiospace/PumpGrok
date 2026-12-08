"""Per-mint metadata the live feeds have genuinely observed, for recorded ticks.

A recorded curve tick is judged later by the replay candidate filter, which
needs the token's metadata evidence (name, a metadata pointer, creation
time) and its buyer evidence (distinct observed buyers). Live, that evidence
exists but is scattered: the portal create frame carries the name and the
metadata URI, the desk's clock gives the creation instant it observed, and
the logs trade stream carries each buy's user. None of it reached the
recorder, so live-recorded ticks carried only reserves and every replayed
candidate died at the filter's metadata gate.

This book is where the two feeds deposit what they observed, and where the
observation path reads the snapshot a tick records. It invents nothing: a
field the feeds never observed stays absent, the first create frame wins
(a repeated creation never rewrites the record), and the buyer count is
exactly the set of distinct users seen on buy trades for the mint — the
same trade facts the desk publishes as market events. Entries are bounded
with oldest-first eviction, mirroring the launch monitor's remembered set,
so a long serve cannot grow the book without limit.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field

#: Ceiling on remembered mints; the oldest entry is evicted past it. The
#: watch set admits far fewer mints at once, so eviction only bites on a
#: long serve's churn, never on a mint still being watched.
MAX_REMEMBERED = 20_000


@dataclass(frozen=True, slots=True)
class TickEvidence:
    """One mint's observed evidence, in the shape a recorded tick carries.

    Every field is ``None`` when the feeds never observed it. In particular
    ``unique_buyers`` is ``None`` only when the mint has no entry at all;
    a watched mint whose observed trades are all sells honestly records 0.
    """

    name: str | None = None
    metadata_uri: str | None = None
    created_ts_utc: str | None = None
    unique_buyers: int | None = None


@dataclass(slots=True)
class _MintEntry:
    """One mint's observed evidence: creation facts plus its buyer set."""

    name: str | None = None
    metadata_uri: str | None = None
    created_ts_utc: str | None = None
    buyers: set[str] = field(default_factory=set)


class MetadataBook:
    """Creation facts and buyer evidence for the mints the feeds observed."""

    def __init__(self, *, capacity: int = MAX_REMEMBERED) -> None:
        self._entries: OrderedDict[str, _MintEntry] = OrderedDict()
        self._capacity = capacity

    def _entry(self, mint: str) -> _MintEntry:
        entry = self._entries.get(mint)
        if entry is None:
            entry = _MintEntry()
            self._entries[mint] = entry
            while len(self._entries) > self._capacity:
                self._entries.popitem(last=False)
        else:
            self._entries.move_to_end(mint)
        return entry

    def note_created(
        self,
        mint: str,
        *,
        name: str | None,
        metadata_uri: str | None,
        created_ts_utc: str,
    ) -> None:
        """Record a creation the portal feed admitted. The first create wins.

        A mint whose trades were observed before its create frame was
        handled keeps its buyer set; only the creation facts are filled in,
        and only when no create was recorded for it before.
        """
        entry = self._entry(mint)
        if entry.created_ts_utc is None:
            entry.name = name
            entry.metadata_uri = metadata_uri
            entry.created_ts_utc = created_ts_utc

    def note_buy(self, mint: str, user: str) -> None:
        """Record one observed buy: the user joins the mint's buyer set."""
        self._entry(mint).buyers.add(user)

    def evidence(self, mint: str) -> TickEvidence:
        """The evidence snapshot for one mint, as observed so far."""
        entry = self._entries.get(mint)
        if entry is None:
            return TickEvidence()
        return TickEvidence(
            name=entry.name,
            metadata_uri=entry.metadata_uri,
            created_ts_utc=entry.created_ts_utc,
            unique_buyers=len(entry.buyers),
        )
