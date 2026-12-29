"""Check that the installed packages are exactly ones the lock names (T6.3, LEGAL 6.4).

CI compares `pip freeze` with the requirements file it installed from: the export of uv.lock for
the app, requirements/ci-tools.txt for the tools. A package that is installed but not listed, or
listed at another version, is a problem; so is any line that cannot be read as an exact
name==version with SHA-256 hashes (fail closed). A listed package that is not installed is fine:
it belongs to the other platform.

pip must never read a list differently from this script, so only printable ASCII, tabs and LF or
CRLF line ends are accepted, no encoding declaration (pip would decode the file with it), no
`${VARIABLE}` (pip expands it) and no option but --hash. CI checks a list before pip installs it.
Only the standard library is used, since this runs before the app is installed.

Run: python -m scripts.check_installed_lock REQUIREMENTS [FREEZE]
"""

import re
import sys
from pathlib import Path

_NAME = r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?"
_VERSION = r"[A-Za-z0-9][A-Za-z0-9.+!_-]*"
# Stricter in a list pip installs from: pip reads `name==1.0.zip`, or a wheel-like name, as a local
# archive when such a file is in the working directory. So no epoch, local version or suffix.
_PIN = r"[0-9]+(?:\.[0-9]+)*(?:(?:a|b|rc)[0-9]+)?(?:\.post[0-9]+)?(?:\.dev[0-9]+)?"
_REQUIREMENT = re.compile(rf"({_NAME})\s*(?:\[[A-Za-z0-9._,\s-]*\])?\s*==\s*({_PIN})")
_FROZEN = re.compile(rf"({_NAME})==({_VERSION})")
_HASH = re.compile(r"--hash=sha256:[0-9a-fA-F]{64}")
# pip's own patterns (pip/_internal/req/req_file.py): comments and encoding declarations.
_COMMENT = re.compile(r"(^|\s+)#.*$")
_ENCODING = re.compile(rb"coding[:=]\s*([-\w.]+)")
USAGE = "usage: python -m scripts.check_installed_lock REQUIREMENTS [FREEZE]"


def normalise_name(name: str) -> str:
    """Return a package name in its normalised form (PEP 503)."""
    return re.sub(r"[-_.]+", "-", name).lower()


def refusals(data: bytes) -> list[str]:
    """Return why a file's bytes could be read in two ways (empty when they cannot)."""
    found = []
    rest = data.replace(b"\r\n", b"\n")
    if any(byte > 0x7E or (byte < 0x20 and byte not in b"\n\t") for byte in rest):
        found.append("a byte that is not printable ASCII, tab, LF or CRLF")
    if any(_ENCODING.search(line) for line in data.split(b"\n")[:2]):
        found.append("an encoding declaration in the first two lines")
    return found


def logical_lines(text: str) -> list[str]:
    """Return the file's lines as pip reads them: continuations joined, then comments removed."""
    joined, pending = [], []
    for line in text.splitlines():
        comment = _COMMENT.match(line)
        if line.endswith("\\") and not comment:
            pending.append(line.strip("\\"))
            continue
        pending.append(" " + line if comment else line)
        joined.append("".join(pending))
        pending = []
    if pending:
        joined.append("".join(pending))
    return [line for line in (_COMMENT.sub("", raw).strip() for raw in joined) if line]


def parse_requirements(text: str) -> tuple[dict[str, set[str]], list[str]]:
    """Return {name: versions} of a requirements file, and what is wrong with its lines."""
    locked: dict[str, set[str]] = {}
    found = []
    for line in logical_lines(text):
        words = line.split()
        hashes = [word for word in words if _HASH.fullmatch(word)]
        rest = [word for word in words if not _HASH.fullmatch(word)]
        requirement = " ".join(rest).split(";", 1)[0].strip()
        match = _REQUIREMENT.fullmatch(requirement)
        if not match or "$" in line or any(word.startswith("-") for word in rest):
            found.append(f"requirement is not an exact name==version with hashes: {line}")
            continue
        if not hashes:
            found.append(f"requirement has no SHA-256 hash: {line}")
        locked.setdefault(normalise_name(match[1]), set()).add(match[2])
    if not locked:
        found.append("the requirements file names no package")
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
    """Check the list, and with a freeze file what is installed; print problems with exit 1."""
    if len(argv) not in (1, 2):
        print(USAGE, file=sys.stderr)
        return 2
    contents = [Path(path).read_bytes() for path in argv]
    found = [
        f"{path}: {why}"
        for path, data in zip(argv, contents, strict=True)
        for why in refusals(data)
    ]
    if not found:
        texts = [data.decode("ascii") for data in contents]
        found = problems(*texts) if len(texts) == 2 else parse_requirements(texts[0])[1]
    if found:
        for line in found:
            print(f"installed lock: {line}", file=sys.stderr)
        return 1
    if len(argv) == 2:
        print(f"{len(parse_freeze(texts[1])[0])} installed, all in the lock")
    else:
        print(f"{len(logical_lines(texts[0]))} requirements, all exact and hashed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
