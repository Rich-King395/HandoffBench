"""Host-side JSON persistence for the experiment environment lifecycle.

Callers hold the external device lock.  A successful write means both the
replacement file and its directory entry were fsynced; a failed write must
never be followed by a device mutation.  This module never touches a device.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
from typing import Any

MAX_JOURNAL_BYTES = 16 * 1024 * 1024


class JournalError(RuntimeError):
    pass


def _reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise JournalError(f"Duplicate journal key: {key}")
        result[key] = value
    return result


def _reject_constant(value):
    raise JournalError(f"Non-finite JSON constant in journal: {value}")


def read_json(path: str | Path, *, missing_ok: bool = False) -> dict[str, Any] | None:
    """Read one strict JSON object; corruption is never interpreted as clean."""
    path = Path(path)
    if path.is_symlink():
        raise JournalError("Journal/evidence must be a regular file, not a symbolic link")
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_JOURNAL_BYTES + 1)
    except FileNotFoundError:
        if missing_ok:
            return None
        raise JournalError(f"Journal/evidence does not exist: {path}") from None
    except OSError as exc:
        raise JournalError(f"Cannot read journal/evidence {path}: {exc}") from exc
    if len(raw) > MAX_JOURNAL_BYTES:
        raise JournalError("Journal/evidence exceeds the supported size")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_reject_duplicate_keys,
                           parse_constant=_reject_constant)
    except (ValueError, UnicodeError) as exc:
        raise JournalError(f"Invalid JSON in journal/evidence {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise JournalError("Journal/evidence must contain a JSON object")
    return value


def _sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _ensure_parent(path: Path) -> None:
    missing = []
    current = path
    while not current.exists():
        missing.append(current)
        current = current.parent
    path.mkdir(parents=True, exist_ok=True)
    # Persist newly-created directory entries as well as the final JSON file.
    for directory in reversed(missing):
        _sync_directory(directory.parent)


def atomic_write_json(path: str | Path, value: dict[str, Any]) -> None:
    """Atomically replace a host record and durably synchronize its directory."""
    if not isinstance(value, dict):
        raise JournalError("Journal/evidence must contain a JSON object")
    try:
        payload = (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True,
                              allow_nan=False) + "\n").encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise JournalError(f"Journal/evidence is not strict JSON: {exc}") from exc
    if len(payload) > MAX_JOURNAL_BYTES:
        raise JournalError("Journal/evidence exceeds the supported size")
    path = Path(path)
    if path.is_symlink():
        raise JournalError("Refusing to replace a symbolic journal/evidence file")
    temporary = None
    fd = None
    try:
        _ensure_parent(path.parent)
        fd, filename = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
        temporary = Path(filename)
        with os.fdopen(fd, "wb") as stream:
            fd = None
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        # The external device lock supplies serialization. Check again before
        # replacement so a pre-existing linked receipt is never overwritten.
        if path.is_symlink():
            raise JournalError("Journal/evidence became a symbolic link before replacement")
        os.replace(temporary, path)
        temporary = None
        _sync_directory(path.parent)
    except OSError as exc:
        raise JournalError(f"Could not durably write journal/evidence {path}: {exc}") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass


class DurableJournal:
    """Minimal persistence facade; lifecycle schema belongs to the manager."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def read(self, *, missing_ok: bool = True) -> dict[str, Any] | None:
        return read_json(self.path, missing_ok=missing_ok)

    def write(self, value: dict[str, Any]) -> None:
        atomic_write_json(self.path, value)
