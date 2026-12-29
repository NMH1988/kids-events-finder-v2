"""Check that the installed packages are exactly ones the lock names (T6.3, LEGAL 6.4).

CI compares `pip freeze` with the requirements file it installed from: the export of uv.lock for
the app, requirements/ci-tools.txt for the tools. A package that is installed but not listed, or
listed at another version, is a problem; so is any line that cannot be read as an exact
name==version on either side (fail closed). A listed package that is not installed is fine: it
belongs to the other platform. Only the standard library is used, since this runs before the app
is installed.

Run: python -m scripts.check_installed_lock REQUIREMENTS FREEZE
"""

import re
import sys
from pathlib import Path

_NAME = r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?"
_VERSION = r"[A-Za-z0-9][A-Za-z0-9.+!_-]*"
_REQUIREMENT = re.compile(rf"({_NAME})\s*(?:\[[A-Za-z0-9._,\s-]*\])?\s*==\s*({_VERSION})")
_FROZEN = re.compile(rf"({_NAME})==({_VERSION})")
_HASH = re.compile(r"(?<!\S)--hash[=\s]\s*[a-z0-9]+:[0-9a-fA-F]+(?!\S)")
_COMMENT = re.compile(r"(^|\s)#.*$")


def normalise_name(name: str) -> str:
    """Return a package name in its normalised form (PEP 503)."""
    return re.sub(r"[-_.]+", "-", name).lower()


def logical_lines(text: str) -> list[str]:
    """Return the file's lines without comments, backslash continuations joined."""
    lines, pending = [], ""
    for line in text.splitlines():
        comment_only = line.lstrip().startswith("#")
        line = _COMMENT.sub("", line).rstrip()
        if line.endswith("\\") and not comment_only:
            pending += line[:-1] + " "
            continue
        joined = (pending + line).strip()
        pending = ""
        if joined:
            lines.append(joined)
    if pending.strip():
        lines.append(pending.strip())
    return lines


def parse_requirements(text: str) -> tuple[dict[str, set[str]], list[str]]:
    """Return {name: versions} of a requirements file, and the lines that are not exact pins."""
    locked: dict[str, set[str]] = {}
    found = []
    for line in logical_lines(text):
        requirement = _HASH.sub("", line).split(";", 1)[0].strip()
        match = _REQUIREMENT.fullmatch(requirement)
        if match:
            locked.setdefault(normalise_name(match[1]), set()).add(match[2])
        else:
            found.append(f"requirement is not an exact name==version: {line}")
    return locked, found


def parse_freeze(text: str) -> tuple[list[tuple[str, str]], list[str]]:
    """Return the (name, version) pairs of `pip freeze` output, and the lines of another form."""
    installed, found = [], []
    for line in (raw.strip() for raw in text.splitlines()):
        if not line:
            continue
        match = _FROZEN.fullmatch(line)
        if match:
            installed.append((normalise_name(match[1]), match[2]))
        else:
            found.append(f"installed line is not name==version: {line}")
    return installed, found


def problems(requirements: str, freeze: str) -> list[str]:
    """Return why the installed packages do not agree with the lock (empty when they do)."""
    locked, found = parse_requirements(requirements)
    installed, unread = parse_freeze(freeze)
    found += unread
    if not locked:
        found.append("the requirements file names no package")
    if not installed:
        found.append("the freeze output names no package")
    for name, version in installed:
        if name not in locked:
            found.append(f"{name} {version}: installed but not in the lock")
        elif version not in locked[name]:
            wanted = ", ".join(sorted(locked[name]))
            found.append(f"{name} {version}: installed, the lock names {wanted}")
    return found


def main(argv: list[str]) -> int:
    """Compare the two files; print the problems with exit code 1, or the count of packages."""
    if len(argv) != 2:
        print(
            "usage: python -m scripts.check_installed_lock REQUIREMENTS FREEZE",
            file=sys.stderr,
        )
        return 2
    requirements, freeze = (Path(path).read_text(encoding="utf-8") for path in argv)
    found = problems(requirements, freeze)
    if found:
        for line in found:
            print(f"installed lock: {line}", file=sys.stderr)
        return 1
    print(f"{len(parse_freeze(freeze)[0])} installed, all in the lock")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
