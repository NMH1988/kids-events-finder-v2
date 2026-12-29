"""CI installs exactly the lock and its own hashed tools (T6.3, criteria 2-4 and 7-9).

The workflow files are read offline. Each check is a function on the workflow's text that returns
the problems it finds, so the negative cases show that it catches a bad workflow.
"""

import re
import shlex
from pathlib import Path, PurePosixPath

import pytest
import yaml

from scripts import check_installed_lock as cil

ROOT = Path(__file__).resolve().parents[1]
GITHUB = ROOT / ".github"
CI = (GITHUB / "workflows" / "ci.yml").read_text(encoding="utf-8")
TOOLS = "$RUNNER_TEMP/tools"
TOOLS_LIST = "requirements/ci-tools.txt"
APP_LIST = "$RUNNER_TEMP/app-requirements.txt"
HASHED_FLAGS = ["--require-hashes", "--no-deps", "--only-binary", ":all:", "-r"]
PROJECT_INSTALL = ["--no-deps", "--no-build-isolation", "-e", "."]


def commands(workflow: str) -> list[list[str]]:
    """Return every command of the workflow's run steps as a list of words, in order."""
    found: list[list[str]] = []
    for job in yaml.safe_load(workflow)["jobs"].values():
        for step in job["steps"]:
            script = step.get("run", "").replace("\\\n", " ")
            for line in script.splitlines():
                found += split_line(line)
    return found


def split_line(line: str) -> list[list[str]]:
    """Split one shell line at its operators, looking into `$(...)` too."""
    lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    found: list[list[str]] = [[]]
    for word in lexer:
        if word and set(word) <= set(";&|()"):
            found.append([])
            continue
        for inner in re.findall(r"(?:\$\(|`)([^)`]*)", word):
            found += split_line(inner)
        found[-1].append(word)
    return [command for command in found if command]


def without_redirect(words: list[str]) -> list[str]:
    """Return the words before the first redirection."""
    for position, word in enumerate(words):
        if set(word) <= set("<>") and word:
            return words[:position]
    return words


def uses(command: list[str], *names: str) -> int | None:
    """Return the position of the first word that runs one of the programs, else None."""
    for position, word in enumerate(command):
        if PurePosixPath(word).name in names:
            return position
    return None


def uv_problems(workflow: str) -> list[str]:
    """Return every uv call that is not an offline, frozen `uv export`."""
    found = []
    for command in commands(workflow):
        position = uses(command, "uv", "uvx")
        if position is None:
            continue
        arguments = command[position + 1 :]
        if not (
            PurePosixPath(command[position]).name == "uv"
            and arguments[:1] == ["export"]
            and {"--frozen", "--offline"} <= set(arguments)
        ):
            found.append(" ".join(command))
    return found


def pip_calls(workflow: str) -> list[tuple[list[str], list[str]]]:
    """Return (command, words after pip) of every pip call."""
    found = []
    for command in commands(workflow):
        position = uses(command, "pip", "pip3", "pip3.14", "pipx")
        if position is not None:
            found.append((command, without_redirect(command[position + 1 :])))
    return found


def is_hashed_install(arguments: list[str]) -> bool:
    """Return True for an install from a locked list with hashes, wheels only, and nothing else."""
    return (
        arguments[:1] == ["install"]
        and arguments[1:-1] == HASHED_FLAGS
        and arguments[-1] in (TOOLS_LIST, APP_LIST)
    )


def install_problems(workflow: str) -> list[str]:
    """Return every pip call that could bring in something the lock does not name."""
    found = []
    for command, arguments in pip_calls(workflow):
        if arguments in (["check"], ["freeze", "--all"], ["freeze", "--exclude-editable"]):
            continue
        if is_hashed_install(arguments) or arguments == ["install", *PROJECT_INSTALL]:
            continue
        found.append(" ".join(command))
    return found


def position_of(workflow: str, wanted: list[str]) -> int | None:
    """Return the index of the command that starts with these words (redirects aside)."""
    for index, command in enumerate(commands(workflow)):
        if without_redirect(command) == wanted:
            return index
    return None


def order_problems(workflow: str) -> list[str]:
    """Return the required commands that are missing or out of order."""
    python, tools = ["python", "-m"], [f"{TOOLS}/bin/python", "-m"]
    hashed = ["pip", "install", *HASHED_FLAGS]
    compare = [*python, "scripts.check_installed_lock"]
    chains = {
        "tools": [
            [*python, "venv", TOOLS],
            [*tools, *hashed, TOOLS_LIST],
            [*tools, "pip", "freeze", "--all"],
            [*compare, TOOLS_LIST, "$RUNNER_TEMP/tools-freeze.txt"],
            [*python, *hashed, APP_LIST],
        ],
        "app": [
            [f"{TOOLS}/bin/uv", "export", "--frozen", "--offline", "--no-emit-project"]
            + ["--extra", "dev", "--output-file", APP_LIST],
            [*python, *hashed, APP_LIST],
            [*python, "pip", "install", *PROJECT_INSTALL],
            [*python, "pip", "check"],
            [*python, "pip", "freeze", "--exclude-editable"],
            [*compare, APP_LIST, "$RUNNER_TEMP/app-freeze.txt"],
        ],
    }
    found = []
    for name, chain in chains.items():
        last = -1
        for wanted in chain:
            index = position_of(workflow, wanted)
            if index is None or index < last:
                found.append(f"{name}: missing or out of order: {' '.join(wanted)}")
            else:
                last = index
    return found


def licence_problems(workflow: str) -> list[str]:
    """Return the environments whose licences the workflow does not check."""
    runners = {
        command[0]
        for command in commands(workflow)
        if command[1:3] == ["-m", "scripts.check_licences"]
    }
    return sorted({"python", f"{TOOLS}/bin/python"} - runners)


def test_the_only_uv_command_is_a_frozen_offline_export():
    """CI never resolves against PyPI."""
    assert uv_problems(CI) == []
    assert any(uses(command, "uv") is not None for command in commands(CI))


def test_every_pip_install_is_hashed_or_the_project_itself():
    """Nothing is installed without a locked version and hash."""
    assert install_problems(CI) == []
    assert sum(is_hashed_install(arguments) for _, arguments in pip_calls(CI)) == 2


def test_both_environments_are_installed_checked_and_compared_in_order():
    """Tools first; each install is followed by its freeze comparison."""
    assert order_problems(CI) == []


def test_the_licence_check_runs_for_both_environments():
    """The app's packages and the tools' are both judged."""
    assert licence_problems(CI) == []


def test_pip_audit_runs_from_the_tools_environment_on_the_app_freeze():
    """pip-audit is the hashed one, and reads what CI installed."""
    runs = [c for c in commands(CI) if uses(c, "pip-audit") is not None]
    assert len(runs) == 1
    assert runs[0][:3] == [f"{TOOLS}/bin/pip-audit", "-r", "$RUNNER_TEMP/app-freeze.txt"]


def workflow_with(script: str) -> str:
    """Return a one-step workflow that runs the script."""
    return yaml.safe_dump({"jobs": {"j": {"steps": [{"run": script}]}}})


@pytest.mark.parametrize(
    "script",
    [
        "uv lock",
        "uv sync --frozen",
        "uv pip compile requirements/ci-tools.in",
        "uv add leftpad",
        "uv run pytest",
        "uvx ruff",
        "uv export --frozen",
        "uv export --offline",
        "python -m uv lock",
        'out="$(uv lock)"',
        "true && uv lock",
    ],
)
def test_a_bad_uv_call_is_found(script):
    """Anything but the frozen offline export is a problem."""
    assert uv_problems(workflow_with(script))


@pytest.mark.parametrize(
    "script",
    [
        "pip install foo",
        "python -m pip install foo",
        'python -m pip install -e ".[dev]"',
        '"$RUNNER_TEMP/audit/bin/pip" install --quiet "pip-audit==2.10.1"',
        f"python -m pip install --require-hashes --no-deps -r {TOOLS_LIST}",
        f"python -m pip install --require-hashes --no-deps --only-binary :all: -r {TOOLS_LIST} foo",
        "python -m pip install --require-hashes --no-deps --only-binary :all: -r other.txt",
        "python -m pip install --no-deps -e .",
        "echo ok; pip download foo",
        "pipx install foo",
    ],
)
def test_a_bad_install_is_found(script):
    """An install without the lock's version and hash is a problem."""
    assert install_problems(workflow_with(script))


def test_a_missing_or_late_step_is_found():
    """A dropped comparison and a tools environment made after the app install are found."""
    assert order_problems(CI.replace("python -m pip check", "true"))
    assert order_problems(CI.replace("python -m scripts.check_installed_lock", "true"))
    late = 'python -m venv "$RUNNER_TEMP/tools"'
    assert order_problems(CI.replace(late, "true") + f"      - run: {late}\n")
    assert licence_problems(CI.replace("python -m scripts.check_licences", "true"))


def test_the_pip_cache_is_keyed_on_the_lock():
    """actions/setup-python's cache follows uv.lock."""
    steps = [s for job in yaml.safe_load(CI)["jobs"].values() for s in job["steps"]]
    setup = [s for s in steps if s.get("uses", "").startswith("actions/setup-python@")]
    assert setup
    assert all(s["with"]["cache-dependency-path"] == "uv.lock" for s in setup)


def workflow_files() -> list[Path]:
    """Return every workflow file."""
    found = sorted((GITHUB / "workflows").glob("*.y*ml"))
    assert found
    return found


def triggers(workflow: str) -> set[str]:
    """Return the events that start a workflow (YAML reads the key `on` as True)."""
    data = yaml.safe_load(workflow)
    events = data.get("on", data.get(True))
    return {events} if isinstance(events, str) else set(events)


def test_no_workflow_can_be_started_by_hand_to_relock():
    """There is no workflow_dispatch job: re-locking is local."""
    assert all("workflow_dispatch" not in triggers(p.read_text("utf-8")) for p in workflow_files())
    assert "workflow_dispatch" in triggers("on: [push, workflow_dispatch]")


def test_the_tools_have_one_pinned_list_and_one_uv_version():
    """uv's version is named in requirements/ci-tools.in and its output, not in the workflows."""
    assert not (GITHUB / "pip-audit-requirements.txt").exists()
    assert "pip-audit-requirements" not in CI
    source = (ROOT / "requirements" / "ci-tools.in").read_text(encoding="utf-8")
    pins = re.findall(r"^uv==(\S+)\s*$", source, re.MULTILINE)
    assert len(pins) == 1
    locked, _ = cil.parse_requirements((ROOT / TOOLS_LIST).read_text(encoding="utf-8"))
    assert locked["uv"] == {pins[0]}
    for path in workflow_files():
        text = path.read_text(encoding="utf-8")
        assert pins[0] not in text and not re.search(r"uv==|UV_VERSION", text)


def python_updates(config: str) -> list[str]:
    """Return the Python ecosystems a Dependabot file turns version updates on for."""
    updates = yaml.safe_load(config).get("updates", [])
    return [u["package-ecosystem"] for u in updates if u["package-ecosystem"] in ("pip", "uv")]


def test_dependabot_makes_no_python_version_updates():
    """No pip or uv entry while there is a dependabot.yml (Q3)."""
    path = GITHUB / "dependabot.yml"
    if path.exists():
        assert python_updates(path.read_text(encoding="utf-8")) == []
    assert python_updates("updates:\n  - package-ecosystem: uv\n") == ["uv"]


@pytest.mark.parametrize("name", ["CLAUDE.md", "README.md"])
def test_the_docs_name_the_lock_commands(name):
    """Install from the lock and re-lock are written down; the floating install is gone."""
    text = (ROOT / name).read_text(encoding="utf-8")
    for command in ("--require-hashes", "uv export --frozen", "uv lock"):
        assert command in text, command
    assert 'pip install -e ".[dev]"' not in text
