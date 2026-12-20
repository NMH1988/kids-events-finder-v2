"""Turn the owner's reviewed vulnerability exceptions into pip-audit options (T6.1).

data/audit_exceptions.json lists, per package version, the advisory IDs that pip-audit may skip,
with the reason and a review date. This prints one --ignore-vuln=<ID> per line for CI, and fails
instead when an exception names a version that is not the installed one, or its review date has
passed or lies more than MAX_REVIEW_DAYS after the decision, so a skipped advisory is looked at
again when the package changes or time runs out. Nothing is printed when the list is empty.

Run: python -m scripts.audit_exceptions
"""

import datetime
import json
import re
import sys
from importlib import metadata
from pathlib import Path

from src import config

EXCEPTIONS_FILE = config.ROOT / "data" / "audit_exceptions.json"
ADVISORY_ID = re.compile(r"(PYSEC|GHSA|CVE)-[0-9A-Za-z-]+")
# A review date may lie at most this many days after the decision, so no exception is open-ended.
MAX_REVIEW_DAYS = 92
REQUIRED_FIELDS = ("package", "version", "ids", "reason", "decided_on", "review_by")


def load(path: Path = EXCEPTIONS_FILE) -> list[dict]:
    """Return the exception entries from the JSON file."""
    return json.loads(path.read_text(encoding="utf-8"))["exceptions"]


def installed_version(package: str) -> str | None:
    """Return the installed version of a package, or None when it is not installed."""
    try:
        return metadata.version(package)
    except metadata.PackageNotFoundError:
        return None


def problems(entries: list[dict], today: datetime.date, version_of=installed_version) -> list[str]:
    """Return why the exceptions cannot be used as they stand (empty when they can)."""
    found = []
    for entry in entries:
        missing = [field for field in REQUIRED_FIELDS if not entry.get(field)]
        if missing:
            found.append(f"{entry.get('package', '?')}: missing {', '.join(missing)}")
            continue
        name = entry["package"]
        bad_ids = [i for i in entry["ids"] if not ADVISORY_ID.fullmatch(i)]
        if bad_ids:
            found.append(f"{name}: not an advisory ID: {', '.join(bad_ids)}")
        installed = version_of(name)
        if installed != entry["version"]:
            found.append(f"{name}: exception is for {entry['version']}, installed is {installed}")
        review_by = datetime.date.fromisoformat(entry["review_by"])
        decided_on = datetime.date.fromisoformat(entry["decided_on"])
        if review_by < today:
            found.append(f"{name}: review date {entry['review_by']} has passed")
        if decided_on > today:
            # A future decision date would move the 92-day window as far out as it names.
            found.append(f"{name}: decision date {entry['decided_on']} lies in the future")
        if (review_by - decided_on).days > MAX_REVIEW_DAYS:
            found.append(f"{name}: review date over {MAX_REVIEW_DAYS} days after the decision")
    return found


def ignore_options(entries: list[dict]) -> list[str]:
    """Return one pip-audit --ignore-vuln option per advisory ID, without duplicates."""
    ids = sorted({advisory for entry in entries for advisory in entry["ids"]})
    return [f"--ignore-vuln={advisory}" for advisory in ids]


def main() -> int:
    """Print the options, or the problems on stderr with exit code 1."""
    entries = load()
    found = problems(entries, datetime.date.today())
    if found:
        for line in found:
            print(f"audit exceptions: {line}", file=sys.stderr)
        return 1
    options = ignore_options(entries)
    if options:
        # An empty list prints nothing: an empty line would become an empty pip-audit argument.
        print("\n".join(options))
    return 0


if __name__ == "__main__":
    sys.exit(main())
