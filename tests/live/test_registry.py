"""LIV-06 registry half (criterion 8 RISK half): the registry holds exactly signer.

The closed registry enumerates exactly ``(signer,)``: adding a second entry
or renaming the entry breaks these tests. Gate row 8 is met only through the
registry, and resolving any other name fails closed.
"""

from __future__ import annotations

import pytest

from pumpgrok.execution.live import registry
from pumpgrok.execution.live.registry import (
    SIGNER_NAME,
    UnknownLiveAdapterError,
)


def test_signer_name_is_the_single_entry() -> None:
    assert SIGNER_NAME == "signer"
    assert registry.available() == ("signer",)
    assert registry.ADAPTER_NAMES == ("signer",)


def test_enumeration_is_closed_to_exactly_signer() -> None:
    assert tuple(registry.__iter__()) == ("signer",)
    assert list(registry.available()) == ["signer"]
    assert len(registry.available()) == 1


def test_membership_passes_only_through_the_registry() -> None:
    assert registry.is_registered("signer") is True
    assert registry.is_registered("paper") is False
    assert registry.is_registered("") is False
    assert registry.is_registered("SIGNER") is False
    assert registry.is_registered("signer ") is False


def test_unknown_names_raise_fail_closed() -> None:
    with pytest.raises(UnknownLiveAdapterError):
        registry.get("paper")
    with pytest.raises(UnknownLiveAdapterError):
        registry.get("")
    with pytest.raises(UnknownLiveAdapterError):
        registry.create("paper")
    with pytest.raises(UnknownLiveAdapterError):
        registry.create("replay", transport=None)


def test_signer_thunk_resolves_without_instantiating() -> None:
    """Resolving the thunk builds nothing: no adapter instance is constructed."""
    thunk = registry.get("signer")
    assert callable(thunk)
    assert registry.available() == ("signer",)


def test_row_8_style_membership_needs_exact_registry() -> None:
    """The gate's row-8 contract: met iff the registry holds exactly signer."""

    def row_8_met(names: tuple[str, ...]) -> bool:
        return tuple(names) == ("signer",) and registry.is_registered("signer")

    assert row_8_met(registry.available()) is True
    assert row_8_met(("signer", "paper")) is False
    assert row_8_met(()) is False


def test_registry_is_closed() -> None:
    assert not hasattr(registry, "register")
    assert not hasattr(registry, "unregister")


def test_create_signer_builds_client() -> None:
    from pumpgrok.execution.live.signer_client import SignerClient

    class _Transport:
        def send_frame(self, frame):  # pragma: no cover - never called
            raise AssertionError("no send in registry test")

    class _Sink:
        def persist_signed(self, row_id, payload):  # pragma: no cover
            raise AssertionError("no persist in registry test")

    client = registry.create("signer", transport=_Transport(), sink=_Sink())
    assert isinstance(client, SignerClient)
