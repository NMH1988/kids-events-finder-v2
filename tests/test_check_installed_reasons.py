"""Every installed package must be required by another, starting from the roots (T6.3)."""

import sys
from pathlib import Path

import pytest

from scripts import check_installed_reasons as cir

OTHER = "linux" if sys.platform == "win32" else "win32"


def install(site: Path, name: str, *requires: str, version: str = "1.0") -> None:
    """Write a fake installed distribution with its Requires-Dist lines."""
    info = site / f"{name.replace('-', '_')}-{version}.dist-info"
    info.mkdir(parents=True)
    lines = ["Metadata-Version: 2.4", f"Name: {name}", f"Version: {version}"]
    lines += [f"Requires-Dist: {requirement}" for requirement in requires]
    (info / "METADATA").write_text("\n".join(lines) + "\n", encoding="utf-8")


def found_in(site: Path, *roots: str, allow: tuple[str, ...] = ()) -> list[str]:
    """Return the problems of a fake site-packages directory."""
    return cir.problems([str(site)], list(roots), list(allow))


def test_a_chain_from_the_root_passes(tmp_path):
    """Direct and transitive requirements explain a package, however the name is spelled."""
    install(tmp_path, "app", "Lib_One>=1")
    install(tmp_path, "lib-one", "lib.two")
    install(tmp_path, "lib-two")
    assert found_in(tmp_path, "app") == []


def test_an_orphan_fails(tmp_path):
    """A package that nothing requires is named."""
    install(tmp_path, "app")
    install(tmp_path, "leftpad")
    assert found_in(tmp_path, "app") == ["leftpad 1.0: installed but nothing requires it"]
    assert found_in(tmp_path, "app", allow=("Leftpad",)) == []


def test_an_extra_only_dependency_needs_the_extra(tmp_path):
    """A requirement behind an extra counts only when a root or a dependency asks for it."""
    install(tmp_path, "app", "tester; extra == 'dev'", "server[fast]")
    install(tmp_path, "tester")
    install(tmp_path, "server", "loop; extra == 'fast'", "tls; extra == 'secure'")
    install(tmp_path, "loop")
    assert found_in(tmp_path, "app[dev]") == []
    assert found_in(tmp_path, "app") == ["tester 1.0: installed but nothing requires it"]
    install(tmp_path, "tls")
    assert found_in(tmp_path, "app[dev]") == ["tls 1.0: installed but nothing requires it"]


def test_a_requirement_for_another_platform_does_not_explain_a_package(tmp_path):
    """A marker that does not hold here requires nothing."""
    install(
        tmp_path, "app", f"other; sys_platform == '{OTHER}'", f"here; sys_platform != '{OTHER}'"
    )
    install(tmp_path, "other")
    install(tmp_path, "here")
    assert found_in(tmp_path, "app") == ["other 1.0: installed but nothing requires it"]


def test_a_cycle_of_orphans_fails(tmp_path):
    """Two packages that only require each other are both orphans."""
    install(tmp_path, "app")
    install(tmp_path, "ping", "pong")
    install(tmp_path, "pong", "ping")
    assert [line.split()[0] for line in found_in(tmp_path, "app")] == ["ping", "pong"]
    assert found_in(tmp_path, "app", "ping") == []


def test_a_missing_root_and_no_root_fail(tmp_path):
    """A root that is not installed, or no root at all, is a problem."""
    install(tmp_path, "app")
    assert "gone: a root that is not installed" in found_in(tmp_path, "app", "gone")
    assert "no root named" in found_in(tmp_path, "# only a comment")


def test_unreadable_requirements_fail(tmp_path):
    """A line that cannot be parsed is a problem, in the metadata and in the roots."""
    install(tmp_path, "app", "not a requirement !!")
    assert any("app: unreadable requirement" in p for p in found_in(tmp_path, "app"))
    assert any(p.startswith("unreadable") for p in found_in(tmp_path, "app", "-e ."))


def test_no_packages_or_a_wrong_directory_fail(tmp_path):
    """An empty or missing directory must not pass; an empty path is not the current one."""
    assert "no packages found" in found_in(tmp_path, "app")
    for path in (str(tmp_path / "gone"), ""):
        assert any("not a directory" in p for p in cir.problems([path], ["app"], []))


def test_one_package_twice_fails_and_one_directory_twice_does_not(tmp_path):
    """Two versions side by side are a problem; purelib and platlib may be the same."""
    install(tmp_path, "app")
    assert cir.problems([str(tmp_path), str(tmp_path)], ["app"], []) == []
    install(tmp_path, "app", version="2.0")
    assert "app: installed twice" in found_in(tmp_path, "app")


def test_main_reads_the_roots_and_returns_the_exit_code(tmp_path, capsys):
    """0 with the count, 1 with the problems, 2 on wrong usage."""
    site = tmp_path / "site"
    install(site, "app", "lib")
    install(site, "lib")
    roots = tmp_path / "roots.in"
    roots.write_text("# tools\napp==1.0\n", encoding="utf-8")
    assert cir.main(["--path", str(site), "--roots-file", str(roots)]) == 0
    assert "2 installed, each one required" in capsys.readouterr().out
    assert cir.main(["--path", str(site), "--root", "lib"]) == 1
    assert "app 1.0" in capsys.readouterr().err


@pytest.mark.parametrize(
    "argv",
    [[], ["--root", "a"], ["--path", "."], ["--path", ".", "--root", "a", "--roots-file", "b"]],
)
def test_wrong_usage_is_exit_2(argv, capsys):
    """A missing or doubled source of roots is a usage error."""
    assert cir.main(argv) == 2
    assert "usage" in capsys.readouterr().err
