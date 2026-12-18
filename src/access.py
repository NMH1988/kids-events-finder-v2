"""Invite codes and daily step limits that protect the model spend (T3.3, LEGAL_COMPLIANCE 2.9).

The chat runs a model step (a new question or a decision in the approval panel) only for a
browser session that entered a valid invite code, and only while both daily limits allow it: one
per code (`config.INVITE_DAILY_LIMIT_PER_CODE`, shared by every session that uses the code) and
one per session (`config.INVITE_DAILY_LIMIT_PER_SESSION`). A code is stored only as its SHA-256
hash, with the day it was created and the step count of the last day it was used (UTC; replaced
on the code's next step of a later day); the code itself is shown once, to the owner who creates
it, and is never stored or logged. Codes are random (`config.INVITE_CODE_BYTES`), so a plain hash
cannot be reversed by guessing. A code's record is kept while the code is active and deleted when
the owner revokes it (2.7). Every read and write holds a lock file as well as a thread lock, so
the owner's script and the app (or several processes later) never undo each other's changes. The
module has no Streamlit import, so the v2 API can reuse it.
"""

import hashlib
import json
import logging
import os
import re
import secrets
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from src import config

if os.name == "nt":
    import msvcrt
else:
    import fcntl

logger = logging.getLogger(__name__)

# Serialises the threads of one process; the lock file below serialises processes.
_LOCK = threading.Lock()
_HASH = re.compile(r"[0-9a-f]{64}")


class AccessDenied(Exception):
    """Raised when a model step may not run; `kind` is "invalid", "code", "session" or "busy"."""

    def __init__(self, kind: str) -> None:
        """Keep the reason; the message is only the reason, never a code or a hash."""
        super().__init__(kind)
        self.kind = kind


class BrokenStore(Exception):
    """Raised when the invite file exists but cannot be read, so it is never overwritten."""


def hash_code(code: str) -> str:
    """Return the SHA-256 hash (hex) of a code as the parent typed it, without outer spaces."""
    return hashlib.sha256(code.strip().encode("utf-8")).hexdigest()


def _path(path: Path | None) -> Path:
    """Return the given file, or the configured one (read at call time, so tests can move it)."""
    return path or config.INVITE_CODES_FILE


def _today(now: datetime | None) -> str:
    """Return the current day (UTC) as YYYY-MM-DD; the daily limits reset at midnight UTC."""
    return (now or datetime.now(UTC)).date().isoformat()


@contextmanager
def _locked(path: Path) -> Iterator[None]:
    """Hold the thread lock and an OS lock on `<file>.lock` (freed by the OS if a process dies)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK, open(path.with_suffix(".lock"), "a+b") as handle:
        if os.name == "nt":
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)  # retries for about 10 seconds
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            # Bounded like LK_LOCK on Windows, so a stalled holder ends as "busy", not a hang.
            for _ in range(config.INVITE_LOCK_ATTEMPTS):
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    time.sleep(config.INVITE_LOCK_WAIT_SECONDS)
            else:
                raise TimeoutError("invite store lock")
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)


def _read(path: Path) -> dict[str, dict]:
    """Return the records by hash; a missing file is empty, an unreadable one raises BrokenStore."""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BrokenStore from exc
    if not isinstance(data, dict):
        raise BrokenStore
    return {
        key: value
        for key, value in data.items()
        if _HASH.fullmatch(key) and isinstance(value, dict)
    }


def _write(path: Path, records: dict[str, dict]) -> None:
    """Replace the file through a temporary file of its own, flushed to disk first."""
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".codes-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            json.dump(records, file, indent=1, sort_keys=True)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _used_today(record: dict, today: str) -> int:
    """Return the steps a record used today; a count from an earlier day counts as zero."""
    count = record.get("count")
    if record.get("day") != today or not isinstance(count, int) or count < 0:
        return 0
    return count


def create_code(path: Path | None = None, now: datetime | None = None) -> str:
    """Create a new code, store only its hash, and return the code (shown once to the owner)."""
    path = _path(path)
    code = secrets.token_urlsafe(config.INVITE_CODE_BYTES)
    with _locked(path):
        records = _read(path)
        records[hash_code(code)] = {"created": _today(now), "day": _today(now), "count": 0}
        _write(path, records)
    return code


def code_status(code_hash: str, path: Path | None = None) -> str:
    """Return "active", "unknown" or "busy" (the store could not be read) for a hash."""
    if not isinstance(code_hash, str) or not _HASH.fullmatch(code_hash):
        return "unknown"
    path = _path(path)
    try:
        with _locked(path):
            return "active" if code_hash in _read(path) else "unknown"
    except (BrokenStore, OSError) as exc:
        logger.warning("invite_store_unreadable", extra={"type": type(exc).__name__})
        return "busy"


def is_valid(code_hash: str, path: Path | None = None) -> bool:
    """Return True when this hash belongs to an active code; an unreadable file means no."""
    return code_status(code_hash, path) == "active"


def accepted_code_hash(typed: str | None, path: Path | None = None) -> str | None:
    """Return the hash of a typed code if it is active; the length is checked before hashing.

    Raises AccessDenied("busy") when the store cannot be read, so the parent is not told that a
    good code is wrong. Kept here, not in the view, so the v2 API applies the same rule (2.9).
    """
    typed = typed or ""
    if not typed.strip() or len(typed) > config.INVITE_CODE_MAX_CHARS:
        return None
    code_hash = hash_code(typed)
    status = code_status(code_hash, path)
    if status == "busy":
        raise AccessDenied("busy")
    return code_hash if status == "active" else None


def list_codes(path: Path | None = None, now: datetime | None = None) -> list[dict]:
    """Return each active code's short id (hash prefix), creation day and steps used today."""
    path, today = _path(path), _today(now)
    with _locked(path):
        records = _read(path)
    return [
        {
            "id": key[: config.INVITE_ID_CHARS],
            "created": record.get("created"),
            "used_today": _used_today(record, today),
        }
        for key, record in sorted(records.items())
    ]


def revoke(prefix: str, path: Path | None = None) -> bool:
    """Delete the one code whose hash starts with this prefix; return False if none or several."""
    prefix = prefix.strip().lower()
    if len(prefix) < config.INVITE_REVOKE_MIN_CHARS:
        return False
    path = _path(path)
    with _locked(path):
        records = _read(path)
        matches = [key for key in records if key.startswith(prefix)]
        if len(matches) != 1:
            return False
        del records[matches[0]]
        _write(path, records)
    return True


def reserve_step(
    code_hash: str, session_counts: dict, path: Path | None = None, now: datetime | None = None
) -> None:
    """Count one step for this code and session (a dict kept in session memory), or refuse it."""
    today = _today(now)
    if not isinstance(code_hash, str) or not _HASH.fullmatch(code_hash):
        raise AccessDenied("invalid")
    path = _path(path)
    try:
        with _locked(path):
            # Both counters are read and updated under the lock, so two runs of one session at
            # once cannot both take the last step (security review T3.3, round 1).
            records = _read(path)
            record = records.get(code_hash)
            if record is None:
                raise AccessDenied("invalid")
            session_used = _used_today(session_counts, today)
            if session_used >= config.INVITE_DAILY_LIMIT_PER_SESSION:
                logger.info("invite_limit_reached", extra={"kind": "session"})
                raise AccessDenied("session")
            code_used = _used_today(record, today)
            if code_used >= config.INVITE_DAILY_LIMIT_PER_CODE:
                logger.info("invite_limit_reached", extra={"kind": "code"})
                raise AccessDenied("code")
            record.update(day=today, count=code_used + 1)
            _write(path, records)
            session_counts.update(day=today, count=session_used + 1)
    except BrokenStore:
        # Refused without dropping the session's code: the code may be fine, the file is not.
        logger.warning("invite_store_unreadable", extra={"type": "BrokenStore"})
        raise AccessDenied("busy") from None
    except OSError as exc:
        # The step is refused and not counted; the parent sees a fixed "try again" message.
        logger.warning("invite_store_busy", extra={"type": type(exc).__name__})
        raise AccessDenied("busy") from None
