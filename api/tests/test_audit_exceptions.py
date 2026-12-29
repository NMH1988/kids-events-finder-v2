"""Tests for the reviewed pip-audit exceptions (T6.1, owner decision 2026-12-15)."""

import datetime

from scripts import audit_exceptions as ae

TODAY = datetime.date(2026, 12, 15)


def entry(**changes):
    """Return a valid exception entry with the given fields changed."""
    base = {
        "package": "examplepkg",
        "version": "1.0.0",
        "ids": ["PYSEC-2026-1", "GHSA-aaaa-bbbb-cccc"],
        "reason": "Only in a mode the app does not use.",
        "decided_on": "2026-12-15",
        "review_by": "2027-01-15",
    }
    base.update(changes)
    return base


def installed(version="1.0.0"):
    """Return a version lookup that reports one installed version for every package."""
    return lambda name: version


def test_valid_entry_has_no_problems_and_gives_one_option_per_id():
    """A matching version before its review date is usable; every ID becomes an option."""
    entries = [entry(), entry(package="other", ids=["PYSEC-2026-1", "CVE-2026-9"])]
    assert ae.problems(entries, TODAY, installed()) == []
    assert ae.ignore_options(entries) == [
        "--ignore-vuln=CVE-2026-9",
        "--ignore-vuln=GHSA-aaaa-bbbb-cccc",
        "--ignore-vuln=PYSEC-2026-1",
    ]


def test_other_installed_version_fails():
    """An upgrade or downgrade ends the exception until the owner reviews it again."""
    found = ae.problems([entry()], TODAY, installed("1.0.1"))
    assert found == ["examplepkg: exception is for 1.0.0, installed is 1.0.1"]


def test_package_not_installed_fails():
    """An exception for a package that is gone is stale and fails."""
    assert ae.problems([entry()], TODAY, installed(None))


def test_passed_review_date_fails_and_the_day_itself_does_not():
    """The review date is the last day the exception holds."""
    assert ae.problems([entry(review_by="2026-12-15")], TODAY, installed()) == []
    assert ae.problems([entry(review_by="2026-12-14")], TODAY, installed()) == [
        "examplepkg: review date 2026-12-14 has passed"
    ]


def test_missing_reason_or_ids_fails():
    """Every exception needs its reason, its IDs and its dates."""
    found = ae.problems([entry(reason=""), entry(ids=[])], TODAY, installed())
    assert found == ["examplepkg: missing reason", "examplepkg: missing ids"]


def test_text_that_is_not_an_advisory_id_fails():
    """Only advisory IDs pass, so no other pip-audit option can be smuggled in."""
    found = ae.problems([entry(ids=["PYSEC-2026-1", "x --ignore-vuln"])], TODAY, installed())
    assert found == ["examplepkg: not an advisory ID: x --ignore-vuln"]


def test_committed_file_is_valid_and_names_the_owner_decision():
    """The repository's list loads, every entry is well formed and carries its reason."""
    entries = ae.load()
    assert {e["package"]: e["decided_on"] for e in entries} == {
        "chromadb": "2026-12-15",
        "orjson": "2026-12-15",
        "pillow": "2026-12-29",
    }
    for e in entries:
        assert all(ae.ADVISORY_ID.match(i) for i in e["ids"])
        assert datetime.date.fromisoformat(e["review_by"]) > TODAY
        assert len(e["reason"]) > 80


def test_an_id_with_a_trailing_newline_or_space_fails():
    """An ID must be exactly an advisory ID; a trailing newline or space would slip into CI."""
    for bad in ["PYSEC-2026-1\n", "GHSA-aaaa-bbbb-cccc ", " CVE-2026-9"]:
        assert ae.problems([entry(ids=[bad])], TODAY, installed()), repr(bad)


def test_a_review_date_far_after_the_decision_fails():
    """No exception may stay open for more than MAX_REVIEW_DAYS after the owner decided it."""
    assert ae.problems([entry(review_by="2099-01-01")], TODAY, installed())
    assert ae.problems([entry(review_by="2027-03-17")], TODAY, installed()) == []


def test_an_empty_list_prints_nothing(monkeypatch, capsys):
    """With no exceptions, nothing is printed, so CI passes no empty argument to pip-audit."""
    monkeypatch.setattr(ae, "load", lambda: [])
    assert ae.main() == 0
    assert capsys.readouterr().out == ""


def test_a_decision_date_in_the_future_fails():
    """A future decided_on cannot stretch the review window past MAX_REVIEW_DAYS from today."""
    late = entry(decided_on="2099-01-01", review_by="2099-03-01")
    assert any("future" in line for line in ae.problems([late], TODAY, installed()))
