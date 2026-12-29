"""Check that every installed package is there for a reason (T6.3, LEGAL 6.4).

The lock comparison (scripts/check_installed_lock.py) passes a package that someone wrote into
the lock by hand. Here every package installed in a site-packages directory must be a root or be
required, directly or not, by a root: the Requires-Dist lines of the installed metadata are
followed with their markers and extras. An orphan, or a group of orphans that only require each
other, fails.

Run this with the OTHER environment's interpreter, so no `.pth` start-up code of the environment
under check runs inside its own check. Markers are judged for the running interpreter, which is
the same Python and system in CI. Needs `packaging`.

The limit: a new package's start-up code could already have run in earlier steps, with the rights
to change what this check reads. So it finds a mistake or a quiet package, not one that fights
back; the owner's reading of the lock diff stays the last control.

Run: python -m scripts.check_installed_reasons --path DIR [--path DIR]
     (--root "name[extra]" | --roots-file FILE) [--allow name]
"""

import argparse
import sys
from importlib import metadata
from pathlib import Path

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name


def installed(paths: list[str]) -> tuple[dict[str, metadata.Distribution], list[str]]:
    """Return {name: distribution} of the directories, and what is wrong with them."""
    found: list[str] = []
    directories: list[str] = []
    for path in paths:
        if not path or not Path(path).is_dir():
            found.append(f"not a directory: {path!r}")
        elif str(Path(path).resolve()) not in directories:
            directories.append(str(Path(path).resolve()))
    packages: dict[str, metadata.Distribution] = {}
    for dist in metadata.distributions(path=directories):
        name = dist.metadata["Name"]
        if not name:
            found.append("a distribution without a name")
        elif canonicalize_name(name) in packages:
            found.append(f"{canonicalize_name(name)}: installed twice")
        else:
            packages[canonicalize_name(name)] = dist
    if not packages:
        found.append("no packages found")
    return packages, found


def applies(requirement: Requirement, extras: frozenset[str]) -> bool:
    """Return True when a requirement's marker holds here, with no extra or one of these."""
    if requirement.marker is None:
        return True
    return any(requirement.marker.evaluate({"extra": extra}) for extra in extras | {""})


def reached(
    packages: dict[str, metadata.Distribution], roots: list[Requirement]
) -> tuple[set[str], list[str]]:
    """Walk (name, extras) from the roots; return the names reached and the problems met."""
    names: set[str] = set()
    found = []
    seen: set[tuple[str, frozenset[str]]] = set()
    todo = []
    for root in roots:
        name = canonicalize_name(root.name)
        if name not in packages:
            found.append(f"{name}: a root that is not installed")
        todo.append((name, frozenset(canonicalize_name(e) for e in root.extras)))
    while todo:
        name, extras = todo.pop()
        if (name, extras) in seen or name not in packages:
            continue
        seen.add((name, extras))
        names.add(name)
        for line in packages[name].requires or []:
            try:
                requirement = Requirement(line)
            except InvalidRequirement:
                found.append(f"{name}: unreadable requirement: {line}")
                continue
            if applies(requirement, extras):
                wanted = frozenset(canonicalize_name(e) for e in requirement.extras)
                todo.append((canonicalize_name(requirement.name), wanted))
    return names, found


def read_roots(lines: list[str]) -> tuple[list[Requirement], list[str]]:
    """Return the root requirements of the lines that hold here, and the unreadable ones."""
    roots, found = [], []
    for line in (raw.split("#", 1)[0].strip() for raw in lines):
        if not line:
            continue
        try:
            requirement = Requirement(line)
        except InvalidRequirement:
            found.append(f"unreadable requirement: {line}")
            continue
        if applies(requirement, frozenset()):
            roots.append(requirement)
    if not roots:
        found.append("no root named")
    return roots, found


def problems(paths: list[str], root_lines: list[str], allow: list[str]) -> list[str]:
    """Return why the roots do not explain every installed package (empty when they do)."""
    packages, found = installed(paths)
    roots, unread = read_roots(root_lines)
    names, met = reached(packages, roots)
    found += unread + met
    allowed = {canonicalize_name(name) for name in allow}
    for name in sorted(packages.keys() - names - allowed):
        found.append(f"{name} {packages[name].version}: installed but nothing requires it")
    return found


def main(argv: list[str]) -> int:
    """Print the problems with exit code 1, or the count of packages; 2 on wrong usage."""
    parser = argparse.ArgumentParser(prog="python -m scripts.check_installed_reasons")
    parser.add_argument("--path", action="append", required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--root", action="append")
    source.add_argument("--roots-file")
    parser.add_argument("--allow", action="append", default=[])
    try:
        options = parser.parse_args(argv)
    except SystemExit as stop:
        return int(stop.code or 0)
    lines = options.root
    if options.roots_file:
        lines = Path(options.roots_file).read_text(encoding="utf-8").splitlines()
    found = problems(options.path, lines, options.allow)
    if found:
        for line in found:
            print(f"installed reasons: {line}", file=sys.stderr)
        return 1
    print(f"{len(installed(options.path)[0])} installed, each one required")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
