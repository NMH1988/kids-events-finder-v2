"""The licence allowlist check (LEGAL 6.4, T6.1): planted GPL, unknown and pending entries."""

import json
import re
import tomllib
from pathlib import Path

import pytest

from scripts import check_licences as cl


def pkg(name: str, licence: str, source: str = "License-Expression", eco: str = "python"):
    """Return a package with the given declared licence."""
    return cl.Package(eco, name, "1.0.0", licence, source)


EMPTY = {"decisions": [], "pending": []}


@pytest.mark.parametrize(
    "licence", ["MIT", "BSD-3-Clause", "Apache-2.0", "ISC", "MPL-2.0", "MIT OR Apache-2.0"]
)
def test_allowed_licences_pass(licence):
    """6.4's licences and an OR of them pass without a decision."""
    assert cl.evaluate([pkg("a", licence)], EMPTY)[0].status == "ok"


@pytest.mark.parametrize(
    "licence",
    [
        "GPL-3.0-only",
        "AGPL-3.0-or-later",
        "LGPL-2.1-or-later",
        "CC-BY-4.0",
        "BlueOak-1.0.0",
        "MIT OR GPL-3.0-only",
        "Apache-2.0 AND MIT",
        "(MIT)",
        "Apache-2.0 WITH LLVM-exception",
        "SEE LICENSE IN LICENSE.txt",
    ],
)
def test_licences_off_the_list_fail(licence):
    """A planted GPL, LGPL, CC-BY, BlueOak, AND expression or odd text fails."""
    result = cl.evaluate([pkg("a", licence)], EMPTY)[0]
    assert result.status == "fail"


def test_unknown_and_classifier_only_licences_fail():
    """A package with no licence, or only a classifier, fails until the owner decides."""
    results = cl.evaluate([pkg("none", "", "none"), pkg("cls", "MIT License", "classifier")], EMPTY)
    assert [r.status for r in results] == ["fail", "fail"]


def test_npm_unknown_licence_fails():
    """An npm package that declares no licence fails."""
    packages = cl.npm_packages({"Unknown": [{"name": "left-pad", "versions": ["1.3.0"]}]})
    assert cl.evaluate(packages, EMPTY)[0].status == "fail"


def test_a_recorded_decision_holds_for_that_version_and_text_only():
    """The owner's decision passes the exact version and licence text, nothing else."""
    decisions = {
        "decisions": [
            {
                "ecosystem": "python",
                "package": "a",
                "version": "1.0.0",
                "licence": "Apache-2.0 AND MIT",
                "decision": "allowed",
                "decided_on": "2026-12-15",
            }
        ],
        "pending": [],
    }
    same = pkg("a", "Apache-2.0 AND MIT")
    newer = cl.Package("python", "a", "2.0.0", "Apache-2.0 AND MIT", "License-Expression")
    changed = pkg("a", "Apache-2.0 AND GPL-3.0-only")
    statuses = [r.status for r in cl.evaluate([same, newer, changed], decisions)]
    assert statuses == ["decided", "fail", "fail"]


def test_a_package_named_for_a_ticket_is_reported_as_pending_without_failing(monkeypatch):
    """A package a ticket is still deciding is reported every run and does not fail the check."""
    monkeypatch.setattr(cl, "PENDING_ALLOWED", {"python:numpy": "T9.1"})
    decisions = {
        "decisions": [],
        "pending": [{"ecosystem": "python", "package": "numpy", "ticket": "T9.1"}],
    }
    results = cl.evaluate([pkg("numpy", "BSD-3-Clause AND 0BSD", "License-Expression")], decisions)
    assert [(r.status, r.reason) for r in results] == [("pending", "open in T9.1")]


def test_t22_packages_are_decided_and_nothing_is_pending():
    """T2.2's three packages are owner decisions for their versions; the pending list is empty."""
    decisions = cl.load_decisions()
    assert decisions["pending"] == [] and cl.PENDING_ALLOWED == {}
    numpy = "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0"
    installed = [
        cl.Package("python", "numpy", "2.5.5", numpy, "License-Expression"),
        cl.Package("python", "pillow", "13.0.0", "MIT-CMU", "License-Expression"),
        cl.Package(
            "python", "regex", "2026.12.10", "Apache-2.0 AND CNRI-Python", "License-Expression"
        ),
    ]
    assert [r.status for r in cl.evaluate(installed, decisions)] == ["decided"] * 3


def test_a_new_package_on_the_pending_list_fails():
    """No other package can be parked on the pending list."""
    decisions = {
        "decisions": [],
        "pending": [{"ecosystem": "npm", "package": "x", "ticket": "T2.2"}],
    }
    results = cl.evaluate([pkg("x", "GPL-3.0-only", eco="npm")], decisions)
    assert [r.status for r in results] == ["fail", "fail"]
    assert results[0].reason == "not allowed on the pending list"


def test_a_pending_entry_with_the_wrong_ticket_fails():
    """A pending entry must name the ticket that decides it."""
    decisions = {
        "decisions": [],
        "pending": [{"ecosystem": "python", "package": "numpy", "ticket": "T9.9"}],
    }
    assert cl.evaluate([], decisions)[0].status == "fail"


def test_free_text_names_are_normalised_through_the_reviewed_list():
    """A plain 'MIT License' in the License field counts as MIT; unknown text stays as it is."""
    assert cl.normalise("MIT License") == "MIT"
    assert cl.normalise("Apache License, Version 2.0") == "Apache-2.0"
    assert cl.normalise("Some Custom Licence") == "Some Custom Licence"


def test_main_fails_on_a_planted_gpl_npm_package(tmp_path, monkeypatch, capsys):
    """The command fails and names the package when the npm report holds a GPL package."""
    report = tmp_path / "npm.json"
    report.write_text(json.dumps({"GPL-3.0": [{"name": "bad", "versions": ["1.0.0"]}]}))
    monkeypatch.setattr(cl, "python_packages", lambda: [])
    assert cl.main(["--npm-json", str(report)]) == 1
    assert "npm:bad 1.0.0" in capsys.readouterr().out


def test_the_decisions_file_records_each_decision_completely():
    """Every recorded decision names its package, version, licence, decision, date and reason."""
    for decision in cl.load_decisions()["decisions"]:
        assert set(decision) >= {
            "ecosystem",
            "package",
            "version",
            "licence",
            "decision",
            "decided_on",
            "reason",
        }


def test_pinned_python_packages_with_a_decision_use_a_decided_version():
    """A pin in pyproject.toml of a package with a decision names a decided version (T6.1)."""
    root = Path(__file__).resolve().parents[2]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    requirements = [*project["dependencies"], *project["optional-dependencies"]["dev"]]
    pins = {}
    for requirement in requirements:
        match = re.fullmatch(r"([A-Za-z0-9._-]+)==([^\s;]+)", requirement.strip())
        if match:
            pins[re.sub(r"[-_.]+", "-", match[1]).lower()] = match[2]
    decisions = json.loads((root / "data" / "licence_decisions.json").read_text(encoding="utf-8"))
    decided: dict[str, set[str]] = {}
    for entry in decisions["decisions"]:
        if entry["ecosystem"] == "python":
            name = re.sub(r"[-_.]+", "-", entry["package"]).lower()
            decided.setdefault(name, set()).add(entry["version"])
    assert "chromadb" in pins  # the pattern above still reads the pins
    wrong = {
        name: pins[name] for name in pins.keys() & decided.keys() if pins[name] not in decided[name]
    }
    assert wrong == {}


def test_npm_json_without_a_file_is_a_usage_error(capsys):
    """--npm-json as the last argument reports the usage instead of crashing."""
    assert cl.main(["--npm-json"]) == 2
    assert "usage" in capsys.readouterr().err
