"""uv.lock covers both platforms, agrees with pyproject.toml and has licence decisions (T6.3).

Criteria 1, 2 and 5, read offline from the files: nothing here resolves or installs.
"""

import copy
import json
import re
import tomllib
from pathlib import Path

import pytest
from packaging.markers import Marker
from packaging.requirements import Requirement
from packaging.tags import compatible_tags, cpython_tags
from packaging.utils import canonicalize_name, parse_wheel_filename

from scripts import check_installed_lock as cil

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = {"registry": "https://pypi.org/simple"}
MANYLINUX = [f"manylinux_2_{minor}_x86_64" for minor in range(5, 40)] + [
    "manylinux1_x86_64",
    "manylinux2010_x86_64",
    "manylinux2014_x86_64",
]
PLATFORMS = {"linux": MANYLINUX, "windows": ["win_amd64"]}
ENVIRONMENTS = {
    "linux": {"sys_platform": "linux", "platform_system": "Linux", "os_name": "posix"}
    | {"platform_machine": "x86_64"},
    "windows": {"sys_platform": "win32", "platform_system": "Windows", "os_name": "nt"}
    | {"platform_machine": "AMD64"},
}
PYTHON = {
    "python_version": "3.14",
    "python_full_version": "3.14.0",
    "implementation_name": "cpython",
    "platform_python_implementation": "CPython",
    "extra": "",
}
UV_ENVIRONMENTS = {
    "sys_platform == 'linux' and platform_machine == 'x86_64' and python_full_version < '3.15'",
    "sys_platform == 'win32' and platform_machine == 'AMD64' and python_full_version < '3.15'",
}


def read_toml(path: Path) -> dict:
    """Return a TOML file's content."""
    with path.open("rb") as handle:
        return tomllib.load(handle)


LOCK = read_toml(ROOT / "uv.lock")
PROJECT = read_toml(ROOT / "pyproject.toml")
PACKAGES = {p["name"]: p for p in LOCK["package"]}
ROOT_PACKAGE = PACKAGES[PROJECT["project"]["name"]]
REGISTRY_PACKAGES = {n: p for n, p in PACKAGES.items() if n != ROOT_PACKAGE["name"]}


def supported_tags(platform: str) -> set:
    """Return the wheel tags CPython 3.14 accepts on a platform, not on this computer."""
    plats = PLATFORMS[platform]
    return set(cpython_tags((3, 14), ["cp314"], plats)) | set(
        compatible_tags((3, 14), "cp314", plats)
    )


def fits(filename: str, platform: str) -> bool:
    """Return True when a wheel installs with CPython 3.14 on the platform."""
    return bool(parse_wheel_filename(filename)[3] & supported_tags(platform))


def edges(package: dict, extras: set[str]) -> list[dict]:
    """Return a package's dependency edges, with those of the extras asked for."""
    found = list(package.get("dependencies", []))
    for extra in extras:
        found += package.get("optional-dependencies", {}).get(extra, [])
    return found


def reachable(platform: str) -> set[str]:
    """Return the packages the lock installs on a platform, following each edge's marker."""
    environment = ENVIRONMENTS[platform] | PYTHON
    seen: set[tuple[str, frozenset]] = set()
    todo = [(ROOT_PACKAGE["name"], frozenset({"dev"}))]
    while todo:
        name, extras = todo.pop()
        if (name, extras) in seen:
            continue
        seen.add((name, extras))
        for edge in edges(PACKAGES[name], extras):
            if "marker" not in edge or Marker(edge["marker"]).evaluate(environment):
                todo.append((edge["name"], frozenset(edge.get("extra", []))))
    return {name for name, _ in seen} - {ROOT_PACKAGE["name"]}


def edges_into(target: str) -> list[dict]:
    """Return every dependency edge of the lock that points at a package."""
    found = []
    for package in LOCK["package"]:
        found += edges(package, set(package.get("optional-dependencies", {})))
    return [edge for edge in found if edge["name"] == target]


def test_every_package_is_named_once_and_reached():
    """Each name has one entry, and each registry package is installed on some platform."""
    assert len(PACKAGES) == len(LOCK["package"])
    assert reachable("linux") | reachable("windows") == set(REGISTRY_PACKAGES)


def test_every_package_comes_from_pypi_with_a_version_and_hashes():
    """Version, PyPI source and a SHA-256 hash on every wheel."""
    for name, package in REGISTRY_PACKAGES.items():
        assert package["version"], name
        assert package["source"] == REGISTRY, name
        assert package["wheels"], name
        for wheel in package["wheels"]:
            assert re.fullmatch(r"sha256:[0-9a-f]{64}", wheel["hash"]), name


def test_every_file_is_downloaded_from_pypis_file_host():
    """Each wheel and sdist URL points at files.pythonhosted.org over HTTPS."""
    for name, package in REGISTRY_PACKAGES.items():
        files = package["wheels"] + ([package["sdist"]] if "sdist" in package else [])
        for file in files:
            assert file["url"].startswith("https://files.pythonhosted.org/"), name


def test_new_releases_wait_three_days_before_they_are_locked():
    """pyproject asks uv for the waiting time, and the lock was resolved with it."""
    assert PROJECT["tool"]["uv"]["exclude-newer"] == "3 days"
    assert LOCK["options"]["exclude-newer-span"] == "P3D"


# (sys_platform, platform_machine, python_full_version, whether the lock is for it)
SAMPLES = [
    ("linux", "x86_64", "3.14.0", True),
    ("win32", "AMD64", "3.14.0", True),
    ("linux", "x86_64", "3.15.0", False),
    ("win32", "AMD64", "3.15.0", False),
    ("darwin", "x86_64", "3.14.0", False),
    ("darwin", "arm64", "3.14.0", False),
    ("linux", "aarch64", "3.14.0", False),
    ("win32", "ARM64", "3.14.0", False),
]


def covered(markers: list[str]) -> list[bool]:
    """Return for each sample environment whether one of the markers holds there."""
    return [
        any(
            Marker(marker).evaluate(
                PYTHON
                | {"sys_platform": system, "platform_machine": machine}
                | {"python_full_version": version, "python_version": version[:4]}
            )
            for marker in markers
        )
        for system, machine, version, _ in SAMPLES
    ]


def test_the_lock_was_resolved_for_pyprojects_python_and_platforms():
    """A change of requires-python or of [tool.uv] without a re-lock fails."""
    assert LOCK["requires-python"] == PROJECT["project"]["requires-python"]
    settings = PROJECT["tool"]["uv"]
    expected = [wanted for *_, wanted in SAMPLES]
    for key, marked in (
        ("environments", "supported-markers"),
        ("required-environments", "required-markers"),
    ):
        assert covered(settings[key]) == covered(LOCK[marked]) == expected, key


def test_setuptools_has_a_recorded_licence_decision():
    """setuptools declares MIT but bundles an LGPL part, so its version needs the decision."""
    version = PACKAGES["setuptools"]["version"]
    assert any(
        entry["ecosystem"] == "python"
        and canonicalize_name(entry["package"]) == "setuptools"
        and entry["version"] == version
        for entry in decisions_file()["decisions"]
    )


@pytest.mark.parametrize("platform", ["linux", "windows"])
def test_every_package_of_a_platform_has_a_wheel_for_it(platform):
    """No install on either platform builds from source."""
    missing = [
        name
        for name in sorted(reachable(platform))
        if not any(fits(w["url"].rsplit("/", 1)[1], platform) for w in PACKAGES[name]["wheels"])
    ]
    assert missing == []


def test_the_wheel_tag_check_tells_the_platforms_apart():
    """A wheel of another platform, Python or C library does not count."""
    assert fits("a-1-py3-none-any.whl", "linux") and fits("a-1-py2.py3-none-any.whl", "windows")
    assert fits("a-1-cp39-abi3-win_amd64.whl", "windows")
    assert fits("a-1-cp314-cp314-manylinux_2_28_x86_64.whl", "linux")
    assert not fits("a-1-cp314-cp314-win_amd64.whl", "linux")
    assert not fits("a-1-cp314-cp314-musllinux_1_2_x86_64.whl", "linux")
    assert not fits("a-1-cp314-cp314t-win_amd64.whl", "windows")
    assert not fits("a-1-cp313-cp313-win_amd64.whl", "windows")
    assert not fits("a-1-cp314-cp314-manylinux_2_28_aarch64.whl", "linux")


@pytest.mark.parametrize("name,only", [("uvloop", "linux"), ("colorama", "windows")])
def test_one_platform_packages_are_locked_with_their_markers(name, only):
    """uvloop is pulled in on Linux only and colorama on Windows only, by their edge markers."""
    other = "windows" if only == "linux" else "linux"
    assert name in reachable(only) and name not in reachable(other)
    incoming = edges_into(name)
    assert incoming
    for edge in incoming:
        assert not Marker(edge["marker"]).evaluate(ENVIRONMENTS[other] | PYTHON)
    assert any(Marker(e["marker"]).evaluate(ENVIRONMENTS[only] | PYTHON) for e in incoming)


def test_uv_settings_limit_the_platforms_and_forbid_builds_and_downloads():
    """[tool.uv] names both platforms below 3.15, builds nothing and fetches no Python."""
    settings = PROJECT["tool"]["uv"]
    assert set(settings["environments"]) == UV_ENVIRONMENTS
    assert set(settings["required-environments"]) == UV_ENVIRONMENTS
    assert settings["no-build"] is True
    assert settings["python-downloads"] == "never"


def test_uv_has_no_other_setting_and_the_lock_no_other_option():
    """A new [tool.uv] key or lock option (an index, an override) needs a look."""
    assert set(PROJECT["tool"]["uv"]) == {
        "environments",
        "required-environments",
        "no-build",
        "python-downloads",
        "exclude-newer",
    }
    assert set(LOCK["options"]) == {"exclude-newer", "exclude-newer-span"}


def test_the_lock_has_no_pip_and_only_colorama_for_windows_alone():
    """pip is the runner's own; CI on Linux never installs a Windows-only entry."""
    assert "pip" not in PACKAGES
    assert reachable("windows") - reachable("linux") == {"colorama"}


def test_every_ci_tool_is_installed_on_linux():
    """No line of requirements/ci-tools.txt is skipped by CI's marker."""
    text = (ROOT / "requirements" / "ci-tools.txt").read_text(encoding="utf-8")
    lines = cil.logical_lines(text)
    assert lines
    for line in lines:
        requirement = Requirement(line.split("--hash=")[0].strip())
        assert requirement.marker is None or requirement.marker.evaluate(
            ENVIRONMENTS["linux"] | PYTHON
        ), line


def requirement_key(requirement: Requirement, extra: str | None) -> tuple:
    """Return one direct dependency as a comparable tuple."""
    return (
        canonicalize_name(requirement.name),
        extra,
        str(requirement.specifier),
        tuple(sorted(requirement.extras)),
        str(requirement.marker or ""),
    )


def mismatches(pyproject: dict, lock: dict) -> list[str]:
    """Return where the lock's record and versions differ from pyproject.toml's dependencies."""
    project = pyproject["project"]
    declared = [(Requirement(r), None) for r in project["dependencies"]]
    for extra, requirements in project.get("optional-dependencies", {}).items():
        declared += [(Requirement(r), extra) for r in requirements]
    packages = {p["name"]: p for p in lock["package"]}
    recorded = set()
    for entry in packages[project["name"]]["metadata"]["requires-dist"]:
        marker = entry.get("marker", "")
        match = re.fullmatch(r"extra == '([^']+)'", marker)
        recorded.add(
            (
                canonicalize_name(entry["name"]),
                match[1] if match else None,
                entry.get("specifier", ""),
                tuple(sorted(entry.get("extras", []))),
                "" if match else marker,
            )
        )
    wanted = {requirement_key(r, extra) for r, extra in declared}
    found = [f"only in pyproject.toml: {key}" for key in sorted(wanted - recorded, key=str)]
    found += [f"only in the lock: {key}" for key in sorted(recorded - wanted, key=str)]
    for requirement, _ in declared:
        name = canonicalize_name(requirement.name)
        version = packages.get(name, {}).get("version")
        if str(requirement.specifier) != f"=={version}":
            found.append(f"{name}: declared {requirement.specifier}, locked {version}")
    return found


def test_the_lock_agrees_with_pyproject():
    """Every direct dependency, runtime and dev, is locked at its == version."""
    assert mismatches(PROJECT, LOCK) == []


@pytest.mark.parametrize(
    "old,new",
    [
        ('"requests==2.34.2"', '"requests==2.34.1"'),
        ('"requests==2.34.2",', '"requests==2.34.2",\n    "leftpad==1.0",'),
        ('"requests==2.34.2",', ""),
        ('"pytest==9.1.1",', ""),
    ],
)
def test_a_pyproject_changed_without_the_lock_fails(tmp_path, old, new):
    """A changed, added or dropped dependency in a copy of pyproject.toml is found."""
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert old in text
    changed = tmp_path / "pyproject.toml"
    changed.write_text(text.replace(old, new), encoding="utf-8")
    assert mismatches(read_toml(changed), LOCK)


def lock_versions(lock: dict) -> dict[str, set[str]]:
    """Return {name: versions} of the lock's registry packages."""
    found: dict[str, set[str]] = {}
    for package in lock["package"]:
        if "registry" in package["source"]:
            found.setdefault(canonicalize_name(package["name"]), set()).add(package["version"])
    return found


def undecided(locked: dict[str, set[str]], decisions: dict) -> list[str]:
    """Return the locked versions of decided Python packages that have no decision."""
    decided: dict[str, set[str]] = {}
    for entry in decisions["decisions"]:
        if entry["ecosystem"] == "python":
            decided.setdefault(canonicalize_name(entry["package"]), set()).add(entry["version"])
    return sorted(
        f"{name} {version}"
        for name in locked.keys() & decided.keys()
        for version in locked[name] - decided[name]
    )


def decisions_file() -> dict:
    """Return the owner's licence decisions."""
    return json.loads((ROOT / "data" / "licence_decisions.json").read_text(encoding="utf-8"))


def ci_tools_versions() -> dict[str, set[str]]:
    """Return {name: versions} of requirements/ci-tools.txt."""
    text = (ROOT / "requirements" / "ci-tools.txt").read_text(encoding="utf-8")
    locked, found = cil.parse_requirements(text)
    assert found == [] and locked
    return locked


def test_decided_packages_are_locked_at_a_decided_version():
    """A version change of a decided package needs its decision, in the app and in the tools."""
    assert "numpy" in lock_versions(LOCK)
    assert undecided(lock_versions(LOCK), decisions_file()) == []
    assert undecided(ci_tools_versions(), decisions_file()) == []


def test_a_decided_package_moved_to_another_version_fails():
    """A copy of the lock with numpy at another version has no decision."""
    changed = copy.deepcopy(LOCK)
    for package in changed["package"]:
        if package["name"] == "numpy":
            package["version"] = "9.9.9"
    assert undecided(lock_versions(changed), decisions_file()) == ["numpy 9.9.9"]
    tools = ci_tools_versions() | {"pip-audit": {"9.9.9"}}
    assert undecided(tools, decisions_file()) == ["pip-audit 9.9.9"]
