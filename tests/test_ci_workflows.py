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
CHECKS = {
    "scripts.check_installed_lock",
    "scripts.check_installed_reasons",
    "scripts.check_licences",
    "scripts.audit_exceptions",
}
ENV_NAME = r"(?:PIP_\w*|UV_\w*|PYTHONPATH|PYTHONSTARTUP|BASH_ENV|ENV|PATH)"
# A variable assigned (also into GITHUB_ENV) or exported by a script; `${NAME}` only reads it.
ENV_SET = re.compile(
    rf"(?<![\w${{.-]){ENV_NAME}(?=\+?=|<<)"
    rf"|\b(?:export|declare|typeset)\s+(?:-\w+\s+)*{ENV_NAME}\b"
)
# What lets a step go on, or skip a command, although one failed.
SOFT_OPERATORS = {"||", "&&", "|", "|&", "&"}
# A step is sensitive when its script names one of these anywhere, also inside quotes.
SENSITIVE = re.compile(
    r"(?<![\w-])(?:pip[0-9.]*|pipx|uvx?|pip-audit|ensurepip)(?![\w-])|scripts\.(?:check|audit)_"
)
# All a sensitive step may run: these programs, and the four assignments of site directories.
ALLOWED_PROGRAMS = {
    "python",
    f"{TOOLS}/bin/python",
    f"{TOOLS}/bin/uv",
    f"{TOOLS}/bin/pip-audit",
    "pnpm",
    "mapfile",
}
SITE_ASSIGNMENT = re.compile(r"(?:app|tools)_(?:purelib|platlib)=\$\(.*\)", re.DOTALL)


def commands(workflow: str) -> list[list[str]]:
    """Return every command of the workflow's run steps as a list of words, in order."""
    found: list[list[str]] = []
    for job in yaml.safe_load(workflow)["jobs"].values():
        for step in job.get("steps", []):
            found += script_commands(step.get("run", ""))
    return found


def script_lines(script: str) -> list[str]:
    """Return a script's lines, backslash continuations joined."""
    return script.replace("\\\n", " ").splitlines()


def script_commands(script: str) -> list[list[str]]:
    """Return every command of one script."""
    return [command for line in script_lines(script) for command in split_line(line)]


def words_of(line: str) -> list[str]:
    """Return one shell line's words and operators."""
    lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    return list(lexer)


def substitutions(word: str) -> list[str]:
    """Return what a word runs inside `$(...)` or backticks."""
    found = re.findall(r"`([^`]*)`", word)
    for start in (match.end() for match in re.finditer(r"\$\(", word)):
        depth, end = 1, start
        while end < len(word) and depth:
            depth += {"(": 1, ")": -1}.get(word[end], 0)
            end += 1
        found.append(word[start:] if depth else word[start : end - 1])
    return found


def split_line(line: str) -> list[list[str]]:
    """Split one shell line at its operators, looking into `$(...)` too."""
    found: list[list[str]] = [[]]
    for word in words_of(line):
        if word and set(word) <= set(";&|()"):
            found.append([])
            continue
        for inner in substitutions(word):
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
        if any(re.fullmatch(r"-[A-Za-z]*muvx?", word) for word in command):
            found.append(" ".join(command))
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
        # `--allow pip` names a package to the reasons check; it does not run pip.
        if position is None:
            continue
        reasons = "scripts.check_installed_reasons" in command
        if not (reasons and command[position - 1] == "--allow"):
            found.append((command, without_redirect(command[position + 1 :])))
    return found


def is_hashed_install(arguments: list[str]) -> bool:
    """Return True for an install from a locked list with hashes, wheels only, and nothing else."""
    return (
        arguments[:1] == ["install"]
        and arguments[1:-1] == HASHED_FLAGS
        and arguments[-1] in (TOOLS_LIST, APP_LIST)
    )


def odd_spelling(command: list[str]) -> bool:
    """Return True for `-mpip`, or pip run as a module of anything but `python`."""
    if any(re.fullmatch(r"-[A-Za-z]*mpip.*", word) for word in command):
        return True
    position = uses(command, "pip")
    if not position or command[position - 1] != "-m":
        return False
    return "python" not in [PurePosixPath(word).name for word in command[:position]]


def install_problems(workflow: str) -> list[str]:
    """Return every pip call that could bring in something the lock does not name."""
    found = [" ".join(command) for command in commands(workflow) if odd_spelling(command)]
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
    reasons = "scripts.check_installed_reasons"
    app_paths = ["--path", "$app_purelib", "--path", "$app_platlib"]
    tools_paths = ["--path", "$tools_purelib", "--path", "$tools_platlib"]
    chains = {
        "tools": [
            [*python, "venv", TOOLS],
            [*compare, TOOLS_LIST],
            [*tools, *hashed, TOOLS_LIST],
            [*tools, "pip", "freeze", "--all"],
            [*compare, TOOLS_LIST, "$RUNNER_TEMP/tools-freeze.txt"],
            [*python, *hashed, APP_LIST],
        ],
        "app": [
            [f"{TOOLS}/bin/uv", "export", "--frozen", "--offline", "--no-emit-project"]
            + ["--extra", "dev", "--output-file", APP_LIST],
            [*compare, APP_LIST],
            [*python, *hashed, APP_LIST],
            [*python, "pip", "install", *PROJECT_INSTALL],
            [*python, "pip", "check"],
            [*python, "pip", "freeze", "--exclude-editable"],
            [*compare, APP_LIST, "$RUNNER_TEMP/app-freeze.txt"],
            [*tools, reasons, *app_paths, "--root", "kids-events-finder[dev]", "--allow", "pip"],
            [*python, reasons, *tools_paths, "--roots-file", "requirements/ci-tools.in"],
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


def is_sensitive(command: list[str]) -> bool:
    """Return True for a command that installs, compares, checks licences or audits."""
    programs = ("pip", "pip3", "pip3.14", "pipx", "uv", "uvx", "pip-audit")
    return (
        uses(command, *programs) is not None or bool(CHECKS & set(command)) or odd_spelling(command)
    )


def is_sensitive_script(script: str) -> bool:
    """Return True for a script that names an installer, a check or the audit."""
    return any(SENSITIVE.search(" ".join(words_of(line))) for line in script_lines(script)) or any(
        is_sensitive(command) for command in script_commands(script)
    )


def is_allowed(command: list[str]) -> bool:
    """Return True for a command a sensitive step may run."""
    if len(command) == 1 and SITE_ASSIGNMENT.fullmatch(command[0]):
        return True
    return command[0] in ALLOWED_PROGRAMS


def softening(script: str) -> list[str]:
    """Return what a sensitive script runs beyond the allow list, or could hide a failure with."""
    found = []
    for line in script_lines(script):
        words = words_of(line)
        found += sorted(SOFT_OPERATORS & set(words))
        found += [word for word in words if word.startswith(("<(", ">("))]
        found += [" ".join(c) for c in split_line(line) if not is_allowed(c)]
        for word in words:
            inner = [c for part in substitutions(word) for c in split_line(part)]
            found += [f"$({' '.join(c)})" for c in inner if is_sensitive(c)]
    return found


def softened(workflow: str) -> list[str]:
    """Return every softened form on a sensitive step or its job."""
    data = yaml.safe_load(workflow)
    found = []
    for name, job in data["jobs"].items():
        for step in job.get("steps", []):
            script = step.get("run", "")
            if not is_sensitive_script(script):
                continue
            keys = sorted(set(step) - {"name", "run"})
            keys += [f"job {k}" for k in ("continue-on-error", "if") if k in job]
            where = f"{name}, {step.get('name', script.strip())}"
            found += [f"{where}: {problem}" for problem in keys + softening(script)]
    return found


def refused_keys(workflow: str) -> list[str]:
    """Return the keys no workflow may use: they move, re-shell or filter away the checks."""
    data = yaml.safe_load(workflow)
    events = data.get("on", data.get(True))
    found = []
    if isinstance(events, dict):
        for event, options in events.items():
            found += [
                f"on.{event}.{key}"
                for key in ("paths", "paths-ignore", "branches-ignore")
                if key in (options or {})
            ]
    mappings = [data]
    for job in data["jobs"].values():
        mappings += [job, *job.get("steps", [])]
    for mapping in mappings:
        found += [key for key in ("defaults", "working-directory") if key in mapping]
    return found


def environment_problems(workflow: str) -> list[str]:
    """Return every variable the workflow sets that changes how pip, uv or Python behave."""
    data = yaml.safe_load(workflow)
    mappings, scripts = [data], []
    for job in data["jobs"].values():
        steps = job.get("steps", [])
        mappings += [job, *steps]
        scripts += [step.get("run", "") for step in steps]
    found = []
    for env in (mapping["env"] for mapping in mappings if "env" in mapping):
        if not isinstance(env, dict):
            found.append(f"env: {env}")
            continue
        found += [f"env: {key}" for key in env if re.fullmatch(ENV_NAME, str(key))]
    for script in scripts:
        found += [f"run: {match[0]}" for match in ENV_SET.finditer(script)]
    return found


def config_files(root: Path) -> list[str]:
    """Return the pip and uv settings files at the repository root."""
    return [name for name in ("uv.toml", "pip.conf", "pip.ini") if (root / name).exists()]


@pytest.mark.parametrize(
    "check", [uv_problems, install_problems, softened, environment_problems, refused_keys]
)
def test_every_workflow_passes_every_rule(check):
    """The uv, pip, softening, variable and key rules hold in each workflow file."""
    for path in workflow_files():
        assert check(path.read_text(encoding="utf-8")) == [], path.name


def test_no_pip_or_uv_settings_file(tmp_path):
    """No uv.toml, pip.conf or pip.ini changes what the commands in CI do."""
    assert config_files(ROOT) == []
    for name in ("uv.toml", "pip.conf", "pip.ini"):
        (tmp_path / name).write_text("", encoding="utf-8")
    assert config_files(tmp_path) == ["uv.toml", "pip.conf", "pip.ini"]


@pytest.mark.parametrize(
    "script",
    [
        "python -m pip check || echo ignored",
        "python -m pip check; true",
        "python -m pip check\ntrue",
        "set +e\npython -m pip check",
        "set +o errexit\npython -m scripts.check_licences",
        "python -m scripts.check_licences | tee out.txt",
        "python -m scripts.check_installed_reasons --path x --root y &",
        "python -m scripts.check_installed_lock a b && echo ok",
        "if python -m pip check; then echo ok; fi",
        "! pip-audit -r x",
        'echo "$(python -m scripts.audit_exceptions)"',
        "pip-audit -r x; exit 0",
        "exit\npython -m pip check",
        "for x in; do python -m pip check; done",
        "check() {\npython -m pip check\n}",
        'bash -c "pip install foo"',
        "mapfile -t X < <(python -m pip check)",
        "app_purelib=x bash -c 'python -m pip check'",
    ],
)
def test_a_softened_command_is_found(script):
    """A failure that would not stop the step is a problem."""
    assert softened(workflow_with(script))


@pytest.mark.parametrize(
    "extra",
    [{"continue-on-error": True}, {"if": "always()"}, {"shell": "bash {0}"}, {"env": {"A": "b"}}],
)
def test_a_sensitive_step_has_only_a_name_and_a_script(extra):
    """Any other key on the step is a problem."""
    step = {"run": "python -m pip check"}
    assert softened(yaml.safe_dump({"jobs": {"j": {"steps": [step | extra]}}}))


@pytest.mark.parametrize("extra", [{"continue-on-error": True}, {"if": "always()"}])
def test_a_job_that_may_be_skipped_or_fail_is_found(extra):
    """The same holds for the job of a sensitive step."""
    job = {"steps": [{"run": "python -m pip check"}]} | extra
    assert softened(yaml.safe_dump({"jobs": {"j": job}}))


@pytest.mark.parametrize(
    "workflow",
    [
        "on: {push: {paths: [a]}}\njobs: {}",
        "on: {pull_request: {paths-ignore: [docs/**]}}\njobs: {}",
        "on: {push: {branches-ignore: [x]}}\njobs: {}",
        "defaults: {run: {shell: 'bash {0}'}}\njobs: {}",
        "jobs: {j: {defaults: {run: {shell: sh}}, steps: []}}",
        "jobs: {j: {steps: [{run: echo, working-directory: x}]}}",
    ],
)
def test_a_refused_key_is_found(workflow):
    """Filtered triggers, default shells and moved working directories are problems."""
    assert refused_keys(workflow)


@pytest.mark.parametrize("name", ["BASH_ENV", "ENV", "PATH"])
def test_a_shell_variable_is_found(name):
    """Variables that change what a shell runs are problems."""
    workflow = {"env": {name: "x"}, "jobs": {}}
    assert environment_problems(yaml.safe_dump(workflow))
    assert environment_problems(workflow_with(f"export {name}=x"))


def test_a_step_that_checks_nothing_may_use_a_pipe():
    """The rules are for the steps that install or check."""
    assert softened(workflow_with('echo "x  f" | sha512sum -c -')) == []


@pytest.mark.parametrize(
    "script",
    [
        "export PIP_INDEX_URL=https://example.invalid",
        "export UV_OFFLINE",
        "PYTHONPATH=. python x.py",
        "PYTHONSTARTUP=x.py python",
        'echo "PIP_NO_DEPS=0" >> "$GITHUB_ENV"',
        'echo "UV_INDEX<<EOF" >> "$GITHUB_ENV"',
    ],
)
def test_a_variable_set_in_a_script_is_found(script):
    """pip, uv and Python variables set by a script are problems."""
    assert environment_problems(workflow_with(script))


@pytest.mark.parametrize("level", ["workflow", "job", "step"])
def test_a_variable_set_in_env_is_found(level):
    """The same variables under `env` at any level are problems."""
    step: dict = {"run": "echo"}
    job: dict = {"steps": [step]}
    data: dict = {"jobs": {"j": job}}
    {"workflow": data, "job": job, "step": step}[level]["env"] = {"PIP_EXTRA_INDEX_URL": "x"}
    assert environment_problems(yaml.safe_dump(data))


def test_the_site_directories_are_asked_without_running_their_start_up_code():
    """Each path comes from its own interpreter with -I -S."""
    for env, python in (("app", "python"), ("tools", '"$RUNNER_TEMP/tools/bin/python"')):
        for lib in ("purelib", "platlib"):
            line = (
                f'{env}_{lib}="$({python} -I -S -c '
                f'\'import sysconfig; print(sysconfig.get_path("{lib}"))\')"'
            )
            assert line in CI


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


def test_pip_audit_runs_from_the_tools_environment_on_both_freezes():
    """The hashed pip-audit reads what CI installed: the app first, then the tools."""
    runs = [c for c in commands(CI) if uses(c, "pip-audit") is not None]
    options = ["--no-deps", "--disable-pip", "--progress-spinner", "off"]
    audit = [f"{TOOLS}/bin/pip-audit", "-r"]
    assert runs == [
        [*audit, "$RUNNER_TEMP/app-freeze.txt", *options, "${IGNORE[@]}"],
        # The exceptions are about app packages: none is given for the tools.
        [*audit, "$RUNNER_TEMP/tools-freeze.txt", *options],
    ]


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
        "python -muv lock",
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
        "python -mpip install foo",
        "python -Impip check",
        "python3 -m pip check",
        f"python3 -m pip install --require-hashes --no-deps --only-binary :all: -r {TOOLS_LIST}",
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
    for list_only in (TOOLS_LIST, f'"{APP_LIST}"'):
        line = f"python -m scripts.check_installed_lock {list_only}\n"
        assert line in CI
        assert order_problems(CI.replace(line, "true\n"))
    assert order_problems(CI.replace("scripts.check_installed_reasons", "scripts.other"))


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
