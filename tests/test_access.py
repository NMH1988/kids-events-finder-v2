"""Tests of the invite code store and the daily step limits (T3.3, src/access.py)."""

import logging
import threading
from datetime import UTC, datetime, timedelta

import pytest

from src import access, config

DAY = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)


def _new_session() -> dict:
    """Return an empty session counter, as the chat keeps it in the session state."""
    return {}


def test_a_new_code_is_stored_only_as_its_hash(caplog):
    """Criterion 1: the file holds the hash, never the code; nothing is logged with the code."""
    caplog.set_level(logging.DEBUG)
    code = access.create_code(now=DAY)
    access.reserve_step(access.hash_code(code), _new_session(), now=DAY)
    text = config.INVITE_CODES_FILE.read_text(encoding="utf-8")
    assert code not in text
    assert access.hash_code(code) in text
    assert code not in caplog.text
    assert access.hash_code(code) not in caplog.text


def test_the_store_keeps_only_hash_day_and_count():
    """Criterion 1: each record holds the creation day, last day of use and its count only."""
    code = access.create_code(now=DAY)
    access.reserve_step(access.hash_code(code), _new_session(), now=DAY)
    records = access._read(config.INVITE_CODES_FILE)
    assert records == {
        access.hash_code(code): {"created": "2026-12-15", "day": "2026-12-15", "count": 1}
    }


def test_codes_are_random_and_long_enough():
    """Two codes differ and carry at least 128 bits (22 URL-safe characters)."""
    first, second = access.create_code(), access.create_code()
    assert first != second
    assert len(first) >= 22
    assert len(access.list_codes()) == 2


def test_a_code_with_outer_spaces_is_the_same_code():
    """A pasted code with a space or a line break around it still matches."""
    code = access.create_code()
    assert access.is_valid(access.hash_code(f"  {code}\n"))


def test_unknown_or_malformed_hashes_are_not_valid():
    """Only the hash of an active code is valid; other strings and types are not."""
    access.create_code()
    assert not access.is_valid(access.hash_code("made-up-code"))
    assert not access.is_valid("abc")
    assert not access.is_valid(None)  # type: ignore[arg-type]


def test_reserve_step_refuses_an_unknown_code_before_counting():
    """An unknown code raises "invalid" and the session's counter stays untouched."""
    session = _new_session()
    with pytest.raises(access.AccessDenied) as caught:
        access.reserve_step(access.hash_code("made-up-code"), session, now=DAY)
    assert caught.value.kind == "invalid"
    assert session == {}


def test_per_code_limit_is_shared_by_every_session(monkeypatch):
    """Criterion 2: the per-code limit counts the steps of all sessions using the code."""
    monkeypatch.setattr(config, "INVITE_DAILY_LIMIT_PER_CODE", 3)
    code_hash = access.hash_code(access.create_code(now=DAY))
    first, second = _new_session(), _new_session()
    access.reserve_step(code_hash, first, now=DAY)
    access.reserve_step(code_hash, second, now=DAY)
    access.reserve_step(code_hash, first, now=DAY)
    with pytest.raises(access.AccessDenied) as caught:
        access.reserve_step(code_hash, second, now=DAY)
    assert caught.value.kind == "code"
    assert second["count"] == 1  # the refused step is not counted


def test_per_session_limit_applies_before_the_code_limit(monkeypatch):
    """Criterion 2: one session stops at its own limit while the code still has steps left."""
    monkeypatch.setattr(config, "INVITE_DAILY_LIMIT_PER_SESSION", 2)
    code_hash = access.hash_code(access.create_code(now=DAY))
    session = _new_session()
    access.reserve_step(code_hash, session, now=DAY)
    access.reserve_step(code_hash, session, now=DAY)
    with pytest.raises(access.AccessDenied) as caught:
        access.reserve_step(code_hash, session, now=DAY)
    assert caught.value.kind == "session"
    assert access.list_codes(now=DAY)[0]["used_today"] == 2  # the refused step is not counted
    access.reserve_step(code_hash, _new_session(), now=DAY)  # another session may still go on


def test_limits_reset_on_the_next_day(monkeypatch):
    """Both counters start again on the next UTC day; only the current day is kept."""
    monkeypatch.setattr(config, "INVITE_DAILY_LIMIT_PER_CODE", 1)
    monkeypatch.setattr(config, "INVITE_DAILY_LIMIT_PER_SESSION", 1)
    code_hash = access.hash_code(access.create_code(now=DAY))
    session = _new_session()
    access.reserve_step(code_hash, session, now=DAY)
    with pytest.raises(access.AccessDenied):
        access.reserve_step(code_hash, session, now=DAY)
    access.reserve_step(code_hash, session, now=DAY + timedelta(days=1))
    assert session == {"day": "2026-12-16", "count": 1}
    assert access.list_codes(now=DAY + timedelta(days=1))[0]["used_today"] == 1


def test_a_revoked_code_is_deleted_and_refused():
    """Revoking by hash prefix deletes the record (retention: while the code is active, 2.7)."""
    code = access.create_code()
    other = access.create_code()
    assert access.revoke(access.hash_code(code)[:12])
    assert not access.is_valid(access.hash_code(code))
    assert access.is_valid(access.hash_code(other))
    assert access.hash_code(code) not in config.INVITE_CODES_FILE.read_text(encoding="utf-8")
    with pytest.raises(access.AccessDenied):
        access.reserve_step(access.hash_code(code), _new_session())


def test_revoke_needs_one_exact_match_of_a_long_enough_prefix():
    """A short prefix, an unknown one or one that is too short to be unique deletes nothing."""
    code = access.create_code()
    prefix = access.hash_code(code)
    assert not access.revoke(prefix[: config.INVITE_REVOKE_MIN_CHARS - 1])
    assert not access.revoke("0" * 12 if not prefix.startswith("0" * 12) else "f" * 12)
    assert access.is_valid(prefix)


def test_list_codes_shows_short_ids_only():
    """The owner's list shows a 12-character id, never the whole hash or the code."""
    code = access.create_code(now=DAY)
    (entry,) = access.list_codes(now=DAY)
    assert entry == {"id": access.hash_code(code)[:12], "created": "2026-12-15", "used_today": 0}


def test_a_broken_file_refuses_every_step_and_is_not_overwritten():
    """An unreadable store fails closed: no model step, and create_code does not replace it."""
    config.INVITE_CODES_FILE.parent.mkdir(parents=True)
    config.INVITE_CODES_FILE.write_text("{not json", encoding="utf-8")
    with pytest.raises(access.AccessDenied) as caught:
        access.reserve_step(access.hash_code("made-up-code"), _new_session())
    assert caught.value.kind == "busy"  # the code may be fine; the file is not
    assert not access.is_valid(access.hash_code("made-up-code"))
    with pytest.raises(access.BrokenStore):
        access.create_code()
    assert config.INVITE_CODES_FILE.read_text(encoding="utf-8") == "{not json"


def test_concurrent_steps_never_go_over_the_code_limit(monkeypatch):
    """Steps from many sessions at once are counted under one lock, so the limit holds exactly."""
    monkeypatch.setattr(config, "INVITE_DAILY_LIMIT_PER_CODE", 5)
    code_hash = access.hash_code(access.create_code(now=DAY))
    allowed: list[int] = []

    def one_session() -> None:
        """Try one step in a session of its own and record whether it was allowed."""
        try:
            access.reserve_step(code_hash, _new_session(), now=DAY)
            allowed.append(1)
        except access.AccessDenied:
            pass

    threads = [threading.Thread(target=one_session) for _ in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(allowed) == 5
    assert access.list_codes(now=DAY)[0]["used_today"] == 5


def test_the_denial_message_names_only_the_reason():
    """AccessDenied's text is its kind, so showing or logging it can never leak a code."""
    assert str(access.AccessDenied("code")) == "code"


def test_access_has_no_streamlit_import():
    """The store is UI-free, so the v2 API can reuse it (owner decision 2026-12-15)."""
    source = (config.ROOT / "src" / "access.py").read_text(encoding="utf-8")
    assert "streamlit" not in source


def test_script_creates_lists_and_revokes_codes(capsys):
    """The owner's script prints a new code once, lists only short ids and revokes by id."""
    from scripts.invite_codes import main

    assert main(["create"]) == 0
    code = capsys.readouterr().out.splitlines()[1]
    assert access.is_valid(access.hash_code(code))
    assert main(["list"]) == 0
    listed = capsys.readouterr().out
    assert code not in listed
    assert access.hash_code(code) not in listed
    short_id = listed.split()[0]
    assert main(["revoke", short_id[:4]]) == 1  # too short: nothing revoked
    assert access.is_valid(access.hash_code(code))
    assert main(["revoke", short_id]) == 0
    assert not access.is_valid(access.hash_code(code))
    main(["list"])
    assert "No active invite codes." in capsys.readouterr().out


def test_session_limit_holds_under_concurrent_steps_of_one_session(monkeypatch):
    """Security review T3.3 round 1: two runs of one session cannot both take its last step."""
    import time

    monkeypatch.setattr(config, "INVITE_DAILY_LIMIT_PER_SESSION", 1)
    code_hash = access.hash_code(access.create_code(now=DAY))
    original_read = access._read

    def slow_read(path):
        """Read the file slowly, so both threads would see the old count without the lock."""
        time.sleep(0.05)
        return original_read(path)

    monkeypatch.setattr(access, "_read", slow_read)
    session, results = _new_session(), []

    def one_step() -> None:
        """Try one step of the shared session and record the outcome."""
        try:
            access.reserve_step(code_hash, session, now=DAY)
            results.append("ok")
        except access.AccessDenied as exc:
            results.append(exc.kind)

    threads = [threading.Thread(target=one_step) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == ["ok", "session"]
    assert session["count"] == 1


def test_a_write_error_refuses_the_step_without_counting_it(monkeypatch):
    """A file error (Windows refusing the swap) refuses the step as "busy" and counts nothing."""
    code_hash = access.hash_code(access.create_code(now=DAY))
    session = _new_session()

    def refuse(*args, **kwargs):
        """Fail like a file another program holds open."""
        raise PermissionError("held open")

    # Its own context, so undoing it never undoes the autouse fixture that moves the store.
    with monkeypatch.context() as patch, pytest.raises(access.AccessDenied) as caught:
        patch.setattr(access.os, "replace", refuse)
        access.reserve_step(code_hash, session, now=DAY)
    assert caught.value.kind == "busy"
    assert session == {}
    assert access.list_codes(now=DAY)[0]["used_today"] == 0
    assert not list(config.INVITE_CODES_FILE.parent.glob("*.tmp"))  # no temporary file left


def _hold_os_lock(path, locked: threading.Event, release: threading.Event) -> None:
    """Hold the OS lock on the store's lock file through a handle of its own, as another process."""
    import os

    with open(path.with_suffix(".lock"), "a+b") as handle:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            locked.set()
            release.wait(10)
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX)
            locked.set()
            release.wait(10)
            fcntl.flock(handle, fcntl.LOCK_UN)


def test_revoke_waits_for_the_os_lock_another_process_holds(tmp_path):
    """Security review T3.3 round 1: the owner's script and the app take turns on the file."""
    store = tmp_path / "store" / "codes.json"
    code = access.create_code(path=store)
    locked, release = threading.Event(), threading.Event()
    holder = threading.Thread(target=_hold_os_lock, args=(store, locked, release))
    holder.start()
    assert locked.wait(10)
    revoked: list[bool] = []
    short_id = access.hash_code(code)[: config.INVITE_ID_CHARS]
    revoker = threading.Thread(target=lambda: revoked.append(access.revoke(short_id, path=store)))
    try:
        revoker.start()
        revoker.join(0.3)
        assert revoker.is_alive()  # it waits while the other handle holds the lock
        assert access.hash_code(code) in store.read_text(encoding="utf-8")
    finally:
        release.set()
        holder.join(10)
        revoker.join(10)
    assert revoked == [True]
    assert not access.is_valid(access.hash_code(code), path=store)


def test_script_reports_an_unreadable_file_without_a_traceback(capsys):
    """The owner sees a fixed hint, never a traceback, when the invite file is broken."""
    from scripts.invite_codes import main

    config.INVITE_CODES_FILE.parent.mkdir(parents=True)
    config.INVITE_CODES_FILE.write_text("{broken", encoding="utf-8")
    assert main(["list"]) == 2
    assert "cannot be read" in capsys.readouterr().out


def test_a_code_with_too_much_text_is_refused_on_the_server():
    """The length limit is checked on the server before hashing (2.9), even around a real code."""
    code = access.create_code()
    assert access.accepted_code_hash(f" {code} ") == access.hash_code(code)
    assert access.accepted_code_hash(code + " " * config.INVITE_CODE_MAX_CHARS) is None
    assert access.accepted_code_hash("   ") is None
    assert access.accepted_code_hash(None) is None


def test_an_unreadable_store_is_busy_for_a_typed_code():
    """Code review T3.3: an unreadable store is "busy", so a good code is not called wrong."""
    code = access.create_code()
    config.INVITE_CODES_FILE.write_text("{not json", encoding="utf-8")
    assert access.code_status(access.hash_code(code)) == "busy"
    with pytest.raises(access.AccessDenied) as caught:
        access.accepted_code_hash(code)
    assert caught.value.kind == "busy"
    assert access.accepted_code_hash("x" * (config.INVITE_CODE_MAX_CHARS + 1)) is None
