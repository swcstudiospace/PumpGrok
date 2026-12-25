"""Monotonic per-frame nonce window with a persisted high-water mark (LIV-08).

The desk numbers frames with strictly increasing nonces. The signer accepts a
nonce only when it is newer than every nonce it has ever accepted and not
farther ahead than the window allows:

- reused or stale nonces (``nonce <= high_water``) are refused,
- nonces beyond ``high_water + window`` are refused,
- the high-water mark is fsynced on every accept, so a restart never reopens
  the window.

A missing state file starts at zero; an unreadable or corrupt state file
fails closed instead of resetting the window.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

from pumpgrok.core.errors import CorruptState, PumpgrokError

#: Default look-ahead: how far past the high-water mark a nonce may reach.
DEFAULT_WINDOW: Final[int] = 1024


class NonceRejected(PumpgrokError):
    """A frame nonce lost the window check; the frame is refused."""

    code = "nonce_rejected"


class NonceWindow:
    """Monotonic nonce gate backed by one fsynced high-water file."""

    def __init__(self, state_path: Path, *, window: int = DEFAULT_WINDOW) -> None:
        if window <= 0:
            raise ValueError(f"nonce window must be positive, got {window}")
        self._state_path = state_path
        self._window = window
        self._high_water = self._load()

    @property
    def high_water(self) -> int:
        """Newest accepted nonce; restarts reload this value from disk."""
        return self._high_water

    @property
    def window(self) -> int:
        """Configured look-ahead past the high-water mark."""
        return self._window

    def accept(self, nonce: int) -> int:
        """Accept one nonce, persist the new mark, and return the nonce.

        Raises :class:`NonceRejected` for reused, stale, negative, or
        out-of-window nonces without moving the mark.
        """
        if nonce < 0:
            raise NonceRejected(f"nonce {nonce} is negative", nonce=nonce)
        if nonce <= self._high_water:
            raise NonceRejected(
                f"nonce {nonce} is not newer than high-water {self._high_water}",
                nonce=nonce,
                high_water=self._high_water,
            )
        if nonce > self._high_water + self._window:
            raise NonceRejected(
                f"nonce {nonce} is past high-water {self._high_water} + window {self._window}",
                nonce=nonce,
                high_water=self._high_water,
                window=self._window,
            )
        self._high_water = nonce
        self._persist(nonce)
        return nonce

    def _load(self) -> int:
        try:
            text = self._state_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return 0
        except OSError as exc:
            raise CorruptState(f"cannot read nonce state: {exc}") from exc
        try:
            value = int(text.strip())
        except ValueError as exc:
            raise CorruptState(f"nonce state is not an integer: {text.strip()!r}") from exc
        if value < 0:
            raise CorruptState(f"nonce state is negative: {value}")
        return value

    def _persist(self, nonce: int) -> None:
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._state_path.with_name(self._state_path.name + ".tmp")
        with open(tmp_path, "w", encoding="utf-8") as handle:
            handle.write(str(nonce))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, self._state_path)
        dir_fd = os.open(self._state_path.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
