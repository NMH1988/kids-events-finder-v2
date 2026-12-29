"""Check every Python and npm dependency's declared licence against an allowlist (LEGAL 6.4, T6.1).

Allowed: the licences 6.4 lists, plus the owner's recorded decisions in
data/licence_decisions.json (per package and version). Everything else fails, including LGPL,
CC-BY, BlueOak, a licence named only by a classifier, an AND expression and an unknown licence.
Packages a ticket is still deciding may sit on a pending list, reported on every run without
failing, but only those named in PENDING_ALLOWED with their ticket (none since T2.2 decided numpy,
pillow and regex on 2026-12-15). A metadata check sees only what packages declare: parts
bundled inside a wheel stay with T2.3's offline listing.

Run: python -m scripts.check_licences [--npm-json FILE]
(FILE is the output of `pnpm licenses list --json`; without it only Python is checked.)
"""

import json
import re
import sys
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from src import config

DECISIONS_FILE = config.DATA_DIR / "licence_decisions.json"
PROJECT_NAME = config.PACKAGE_NAME
# The licences rule 6.4 allows, as SPDX identifiers (MPL-2.0: unmodified use only).
ALLOWED = frozenset(
    {
        "MIT",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "Apache-2.0",
        "ISC",
        "PSF-2.0",
        "Python-2.0",
        "MPL-2.0",
    }
)
# The only packages that may sit on the pending list, with the ticket that decides them; empty
# since T2.2's decisions (2026-12-15), so a pending entry fails until a new ticket is named here.
PENDING_ALLOWED: dict[str, str] = {}
# Free-text "License:" values that name one allowed licence without doubt (reviewed list).
ALIASES = {
    "mit": "MIT",
    "mit license": "MIT",
    "the mit license": "MIT",
    "apache 2.0": "Apache-2.0",
    "apache2.0": "Apache-2.0",
    "apache-2.0": "Apache-2.0",
    "apache license 2.0": "Apache-2.0",
    "apache license, version 2.0": "Apache-2.0",
    "apache license version 2.0": "Apache-2.0",
    "apache software license 2.0": "Apache-2.0",
    "bsd-2-clause": "BSD-2-Clause",
    "bsd-3-clause": "BSD-3-Clause",
    "isc": "ISC",
    "isc license": "ISC",
    "psf-2.0": "PSF-2.0",
    "mpl-2.0": "MPL-2.0",
}
_SPDX_ID = re.compile(r"^[A-Za-z0-9.+-]+$")


@dataclass(frozen=True)
class Package:
    """One installed package and the licence it declares."""

    ecosystem: str
    name: str
    version: str
    licence: str
    source: str

    @property
    def key(self) -> str:
        """Return the package's key in the decisions file, such as python:numpy."""
        return f"{self.ecosystem}:{self.name.lower()}"


@dataclass(frozen=True)
class Result:
    """The check's outcome for one package."""

    package: Package
    status: str
    reason: str


def normalise(licence: str) -> str:
    """Return a free-text licence as its SPDX identifier when the alias list knows it."""
    text = " ".join(licence.split())
    return ALIASES.get(text.lower(), text)


def is_allowed_expression(expression: str) -> bool:
    """Return True for one allowed ID or an OR of allowed IDs; anything else needs a decision."""
    parts = [part.strip() for part in re.split(r"\s+OR\s+", expression.strip())]
    return all(_SPDX_ID.match(part) and part in ALLOWED for part in parts) and bool(parts)


def python_packages() -> list[Package]:
    """Return every installed Python distribution except this project, with its licence."""
    packages = []
    for dist in metadata.distributions():
        meta = dist.metadata
        name = meta["Name"]
        if name is None or name.lower() == PROJECT_NAME:
            continue
        expression = (meta.get("License-Expression") or "").strip()
        free_text = (meta.get("License") or "").strip()
        classifiers = [
            c.split("::")[-1].strip()
            for c in (meta.get_all("Classifier") or [])
            if c.startswith("License ::")
        ]
        if expression:
            licence, source = expression, "License-Expression"
        elif free_text and "\n" not in free_text and len(free_text) <= 80:
            licence, source = normalise(free_text), "License"
        elif classifiers:
            licence, source = "; ".join(classifiers), "classifier"
        else:
            licence, source = "", "none"
        packages.append(Package("python", name, dist.version, licence, source))
    return sorted(packages, key=lambda p: p.key)


def npm_packages(report: dict) -> list[Package]:
    """Return the packages of a `pnpm licenses list --json` report."""
    packages = []
    for licence, entries in report.items():
        for entry in entries:
            for version in entry.get("versions", []):
                declared = "" if licence in ("Unknown", "UNKNOWN") else licence
                packages.append(Package("npm", entry["name"], version, declared, "package.json"))
    return sorted(packages, key=lambda p: (p.key, p.version))


def load_decisions(path: Path = DECISIONS_FILE) -> dict:
    """Return the owner's recorded decisions and the pending list."""
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate(packages: list[Package], decisions: dict) -> list[Result]:
    """Judge every package: allowed, decided by the owner, pending, or failed."""
    decided = {
        (d["ecosystem"], d["package"].lower(), d["version"]): d
        for d in decisions.get("decisions", [])
    }
    pending = {f"{p['ecosystem']}:{p['package'].lower()}": p for p in decisions.get("pending", [])}
    results = []
    for key, entry in pending.items():
        if PENDING_ALLOWED.get(key) != entry.get("ticket"):
            fake = Package(entry["ecosystem"], entry["package"], "-", "", "pending list")
            results.append(Result(fake, "fail", "not allowed on the pending list"))
    for package in packages:
        decision = decided.get((package.ecosystem, package.name.lower(), package.version))
        if package.source in ("License-Expression", "License", "package.json") and (
            is_allowed_expression(package.licence)
        ):
            results.append(Result(package, "ok", package.licence))
        elif decision and decision.get("licence") == package.licence:
            results.append(
                Result(package, "decided", f"{decision['decision']} on {decision['decided_on']}")
            )
        elif package.key in pending and PENDING_ALLOWED.get(package.key):
            results.append(Result(package, "pending", f"open in {PENDING_ALLOWED[package.key]}"))
        else:
            shown = package.licence or "unknown"
            results.append(Result(package, "fail", f"{shown} ({package.source})"))
    return results


def main(argv: list[str]) -> int:
    """Check the installed Python packages and, if given, the npm report; print the outcome."""
    packages = python_packages()
    if "--npm-json" in argv:
        position = argv.index("--npm-json") + 1
        if position >= len(argv):
            print("usage: python -m scripts.check_licences [--npm-json FILE]", file=sys.stderr)
            return 2
        report_file = Path(argv[position])
        packages += npm_packages(json.loads(report_file.read_text(encoding="utf-8")))
    results = evaluate(packages, load_decisions())
    for result in results:
        if result.status != "ok":
            p = result.package
            print(f"{result.status.upper():8} {p.ecosystem}:{p.name} {p.version} - {result.reason}")
    failed = sum(r.status == "fail" for r in results)
    print(f"{len(results)} checked, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
