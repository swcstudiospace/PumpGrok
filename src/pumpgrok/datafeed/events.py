"""Shared datafeed event types. Frozen models, integer money only, extra forbid.

Also defines read-only curve observations consumed by the event bridge.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field

from pumpgrok.replay.clock import parse_ts_utc


class CurveTick(BaseModel):
    """One integer bonding-curve tick. No float money; ratios stay Decimal elsewhere."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    mint: str = Field(min_length=1)
    ts_utc: str = Field(min_length=1)
    virtual_sol_reserves_lamports: int = Field(strict=True, ge=0)
    virtual_token_reserves_units: int = Field(strict=True, ge=0)
    real_sol_reserves_lamports: int = Field(strict=True, ge=0)
    real_token_reserves_units: int = Field(strict=True, ge=0)
    total_supply_units: int = Field(strict=True, ge=0)
    complete: bool
    curve_source: str = "replay"


class GapEvent(BaseModel):
    """A feed gap: no frames arrived for an interval. First-class bus event."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    mint: str | None = None
    ts_utc: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    from_ts_utc: str = Field(min_length=1)
    to_ts_utc: str = Field(min_length=1)
    curve_source: str = "replay"


class TokenCreated(BaseModel):
    """A new token was created on the curve (free PumpPortal frame)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    mint: str = Field(min_length=1)
    ts_utc: str = Field(min_length=1)
    curve_source: str = "pumpportal"


class Migrated(BaseModel):
    """A token migrated off the curve."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    mint: str = Field(min_length=1)
    ts_utc: str = Field(min_length=1)
    curve_source: str = "pumpportal"


class TradeSeen(BaseModel):
    """A trade was seen via logsSubscribe on a bonding-curve account."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    mint: str = Field(min_length=1)
    ts_utc: str = Field(min_length=1)
    signature: str = Field(min_length=1)
    sol_amount_lamports: int = Field(strict=True, ge=0)
    token_amount_units: int = Field(strict=True, ge=0)
    curve_source: str = "pumpportal"


class MarkMade(BaseModel):
    """A mark was recorded for a held mint."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    mint: str = Field(min_length=1)
    ts_utc: str = Field(min_length=1)
    price_lamports: int = Field(strict=True, ge=0)
    curve_source: str = "replay"


DatafeedEvent = CurveTick | GapEvent | TokenCreated | Migrated | TradeSeen | MarkMade


def _validate_evidence(
    *,
    name: str | None,
    metadata_uri: str | None,
    created_ts_utc: str | None,
    unique_buyers: int | None,
) -> None:
    """Validate an observation's optional metadata evidence, when present."""
    for label, value in (
        ("name", name),
        ("metadata_uri", metadata_uri),
        ("created_ts_utc", created_ts_utc),
    ):
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise ValueError(f"{label} must be a nonempty string when present")
    if created_ts_utc is not None:
        try:
            created = datetime.fromisoformat(created_ts_utc)
            if created.utcoffset() != timedelta(0):
                raise ValueError("created_ts_utc must use UTC")
            parse_ts_utc(created_ts_utc)
        except (ValueError, OverflowError, OSError) as exc:
            raise ValueError("created_ts_utc must be a valid UTC timestamp") from exc
    if unique_buyers is not None and (type(unique_buyers) is not int or unique_buyers < 0):
        raise ValueError("unique_buyers must be a nonnegative integer when present")


@dataclass(frozen=True)
class CurveObservation:
    mint: str
    ts_utc: str
    s_lamports: int
    t_units: int
    complete: bool
    source: str
    # Metadata evidence the producing feed had observed for this mint (the
    # MetadataBook snapshot): the create frame's name and metadata URI, the
    # creation instant the desk observed, and the distinct-buyer count from
    # the trade stream. All optional — an observation with no evidence in
    # hand records exactly the tick it always did.
    name: str | None = None
    metadata_uri: str | None = None
    created_ts_utc: str | None = None
    unique_buyers: int | None = None

    def validate(self) -> float:
        """Validate without coercion and return the UTC observation time."""
        if not isinstance(self.mint, str) or not self.mint.strip():
            raise ValueError("mint must be a nonempty string")
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("source must be a nonempty string")
        if not isinstance(self.ts_utc, str):
            raise ValueError("timestamp must be a UTC string")
        try:
            stamp = datetime.fromisoformat(self.ts_utc)
            if stamp.utcoffset() != timedelta(0):
                raise ValueError("timestamp must use UTC")
            epoch = parse_ts_utc(self.ts_utc)
        except (ValueError, OverflowError, OSError) as exc:
            raise ValueError("timestamp must be a valid UTC timestamp") from exc
        if type(self.s_lamports) is not int or self.s_lamports <= 0:
            raise ValueError("SOL reserves must be a positive integer")
        if type(self.t_units) is not int or self.t_units <= 0:
            raise ValueError("token reserves must be a positive integer")
        if type(self.complete) is not bool:
            raise ValueError("complete must be a boolean")
        _validate_evidence(
            name=self.name,
            metadata_uri=self.metadata_uri,
            created_ts_utc=self.created_ts_utc,
            unique_buyers=self.unique_buyers,
        )
        return epoch

    def replay_tick(self) -> dict[str, str | int | bool]:
        """Map base-unit observation fields to the existing replay tick format.

        The metadata evidence rides along only when the observation carries
        it, so an evidence-less observation's tick is byte-identical to the
        shape recorded before the evidence existed.
        """
        tick: dict[str, str | int | bool] = {
            "kind": "tick",
            "mint": self.mint,
            "ts_utc": self.ts_utc,
            "S": self.s_lamports,
            "T": self.t_units,
            "complete": self.complete,
            "source": self.source,
        }
        if self.name is not None:
            tick["name"] = self.name
        if self.metadata_uri is not None:
            tick["metadata_uri"] = self.metadata_uri
        if self.created_ts_utc is not None:
            tick["created_ts_utc"] = self.created_ts_utc
        if self.unique_buyers is not None:
            tick["unique_buyers"] = self.unique_buyers
        return tick
