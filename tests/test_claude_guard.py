"""T1.7: the deny rules in .claude/settings.json and the PreToolUse guard hook stay in place."""

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SETTINGS = ROOT / ".claude" / "settings.json"
HOOK = ROOT / ".claude" / "hooks" / "guard.py"

_spec = importlib.util.spec_from_file_location("claude_guard", HOOK)
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)

NEVER_OPEN = [
    ".streamlit/secrets.toml",
    ".env",
    "~/.streamlit/**",
    "data/feedback/**",
    "data/eval_runs/**",
    "data/memory/**",
    "chroma/**",
]
DENY_RULES = [
    f"{tool}({path if path.startswith('~') else '//**/' + path})"
    for path in NEVER_OPEN
    for tool in ("Read", "Edit")
]
MATCHER = "Read|Edit|Write|NotebookEdit|Grep|Glob|Bash|PowerShell|WebFetch"

POSIX = {"project": "/work/kids", "home": "/home/parent", "sibling": "/work/kids-main"}
WINDOWS = {
    "project": "C:\\Work\\kids",
    "home": "C:\\Users\\parent",
    "sibling": "C:\\Work\\kids-main",
}


def settings() -> dict:
    """Return the parsed project settings."""
    return json.loads(SETTINGS.read_text(encoding="utf-8"))


def event(tool: str, tool_input: dict, cwd: str, agent: str | None = None) -> dict:
    """Build a PreToolUse event as Claude Code sends it."""
    data = {"tool_name": tool, "tool_input": tool_input, "cwd": cwd}
    if agent:
        data["agent_type"] = agent
    return data


def verdict(tool: str, tool_input: dict, layout: dict, agent: str | None = None) -> str | None:
    """Run the guard on one call inside a project laid out as given."""
    call = event(tool, tool_input, layout["project"], agent)
    return guard.check(call, layout["project"], layout["home"])


# ---- settings -------------------------------------------------------------------------------


def test_settings_deny_exactly_the_never_open_paths():
    """Read and Edit of every never-open path are denied, at any absolute path, nothing else."""
    assert settings()["permissions"]["deny"] == DENY_RULES


def test_settings_have_no_allow_and_no_bash_rule():
    """No allow rule in the tracked file, and no Bash rule (it would turn off PowerShell)."""
    permissions = settings()["permissions"]
    assert "allow" not in permissions
    assert not any(rule.startswith(("Bash", "PowerShell")) for rule in permissions["deny"])


def test_settings_turn_bypass_mode_off():
    """Bypass mode cannot be switched on in this repository."""
    assert settings()["permissions"]["disableBypassPermissionsMode"] == "disable"


def test_settings_wire_the_hook_and_fail_closed():
    """The guard runs isolated before every file, search, shell and fetch call, failing closed."""
    entries = settings()["hooks"]["PreToolUse"]
    assert len(entries) == 1
    assert entries[0]["matcher"] == MATCHER
    (hook,) = entries[0]["hooks"]
    assert hook["type"] == "command"
    assert hook["command"] == 'python -I "$CLAUDE_PROJECT_DIR/.claude/hooks/guard.py"'
    assert hook["onFailure"] == "block"
    assert set(settings()) == {"permissions", "hooks"}


def test_hook_uses_only_the_standard_library():
    """The hook imports nothing a planted module or a missing package could replace."""
    imports = {
        line.split()[1].split(".")[0]
        for line in HOOK.read_text(encoding="utf-8").splitlines()
        if line.startswith(("import ", "from "))
    }
    assert imports <= {"__future__", "json", "os", "posixpath", "re", "sys", "pathlib", "urllib"}


# ---- file tools -----------------------------------------------------------------------------

REFUSED_FILES = [
    ".streamlit/secrets.toml",
    "./.streamlit/../.streamlit/secrets.toml",
    ".STREAMLIT/Secrets.TOML",
    ".streamlit\\secrets.toml",
    ".streamlit/secrets.toml.",
    ".streamlit/secrets.toml::$DATA",
    ".env",
    "api/.env",
    "data/feedback/feedback.jsonl",
    "data/eval_runs/run.json",
    "data/memory/preferences.json",
    "chroma/chroma.sqlite3",
    "{sibling}/.streamlit/secrets.toml",
    "{sibling}/data/feedback/x.jsonl",
    "~/.streamlit/secrets.toml",
    "~/.streamlit/credentials.toml",
    "{home}/.streamlit/config.toml",
]
ALLOWED_FILES = [
    "README.md",
    ".streamlit/config.toml",
    "src/memory.py",
    "data/knowledge_base.json",
    "tests/test_memory.py",
    "{sibling}/.venv/Lib/site-packages/streamlit/__init__.py",
    ".environment.md",
    "docs/chromatic.md",
]


def _fill(path: str, layout: dict) -> str:
    """Put the layout's folders into an example path, in the layout's own separator."""
    text = path.format(**layout)
    return text.replace("/", "\\") if layout is WINDOWS else text


@pytest.mark.parametrize("layout", [POSIX, WINDOWS], ids=["posix", "windows"])
@pytest.mark.parametrize("tool", ["Read", "Edit", "Write", "NotebookEdit"])
@pytest.mark.parametrize("path", REFUSED_FILES)
def test_file_tools_refuse_never_open_paths(path, tool, layout):
    """A never-open path is refused in any spelling, also in a sibling checkout or the home."""
    field = "notebook_path" if tool == "NotebookEdit" else "file_path"
    assert verdict(tool, {field: _fill(path, layout)}, layout)


@pytest.mark.parametrize("layout", [POSIX, WINDOWS], ids=["posix", "windows"])
@pytest.mark.parametrize("path", ALLOWED_FILES)
def test_file_tools_allow_ordinary_paths(path, layout):
    """Ordinary files, the Streamlit config and names that only look alike stay readable."""
    assert verdict("Read", {"file_path": _fill(path, layout)}, layout) is None


def test_symlink_to_a_key_file_is_refused(tmp_path):
    """A link that points at a never-open file is judged by its target."""
    target = tmp_path / ".streamlit" / "secrets.toml"
    target.parent.mkdir()
    target.write_text("dummy", encoding="utf-8")
    link = tmp_path / "notes.txt"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("this system does not allow symlinks")
    layout = {"project": str(tmp_path), "home": str(tmp_path / "home")}
    assert verdict("Read", {"file_path": str(link)}, layout)


# ---- Grep and Glob --------------------------------------------------------------------------

REFUSED_SEARCHES = [
    ("Grep", {"pattern": "KEY", "path": ".streamlit"}),
    ("Grep", {"pattern": "KEY", "path": ".streamlit/secrets.toml"}),
    ("Grep", {"pattern": "x", "path": "data/feedback"}),
    ("Grep", {"pattern": "x", "path": "chroma"}),
    ("Grep", {"pattern": "x", "path": ".env"}),
    ("Grep", {"pattern": "x", "path": ".."}),
    ("Grep", {"pattern": "x", "path": "{sibling}"}),
    ("Grep", {"pattern": "x", "path": "{home}"}),
    ("Grep", {"pattern": "x", "glob": "**/secrets.toml"}),
    ("Grep", {"pattern": "x", "glob": ".streamlit/*"}),
    ("Grep", {"pattern": "x", "glob": "**/.env"}),
    ("Grep", {"pattern": "x", "glob": "data/memory/*.json"}),
    ("Grep", {"pattern": "x", "glob": "../*/*.toml"}),
    ("Glob", {"pattern": ".streamlit/*"}),
    ("Glob", {"pattern": "**/.streamlit/**"}),
    ("Glob", {"pattern": "*", "path": ".streamlit"}),
    ("Glob", {"pattern": "chroma/**"}),
    ("Glob", {"pattern": "**/*", "path": "{sibling}"}),
    ("Glob", {"pattern": "**/*", "path": "{home}"}),
    ("Glob", {"pattern": "../kids-main/**"}),
    ("Glob", {"pattern": "{sibling}/**/*.toml"}),
]
ALLOWED_SEARCHES = [
    ("Grep", {"pattern": "get_secret", "path": "src"}),
    ("Grep", {"pattern": "chroma"}),
    ("Grep", {"pattern": "allowedHosts", "path": ".streamlit/config.toml"}),
    ("Grep", {"pattern": "x", "glob": "*.py"}),
    ("Glob", {"pattern": "**/*.md"}),
    ("Glob", {"pattern": "src/rag/*.py"}),
    ("Glob", {"pattern": "**/*.json", "path": "data"}),
]


@pytest.mark.parametrize("layout", [POSIX, WINDOWS], ids=["posix", "windows"])
@pytest.mark.parametrize(("tool", "tool_input"), REFUSED_SEARCHES)
def test_searches_refuse_never_open_paths_and_outside_folders(tool, tool_input, layout):
    """Searches into a never-open path, the .streamlit folder or outside the project fail."""
    filled = {key: _fill(value, layout) for key, value in tool_input.items()}
    assert verdict(tool, filled, layout)


@pytest.mark.parametrize("layout", [POSIX, WINDOWS], ids=["posix", "windows"])
@pytest.mark.parametrize(("tool", "tool_input"), ALLOWED_SEARCHES)
def test_searches_inside_the_project_are_allowed(tool, tool_input, layout):
    """Ordinary searches inside the project folder still work."""
    filled = {key: _fill(value, layout) for key, value in tool_input.items()}
    assert verdict(tool, filled, layout) is None


# ---- Bash and PowerShell --------------------------------------------------------------------

REFUSED_COMMANDS = [
    "cat .streamlit/secrets.toml",
    "type .streamlit\\secrets.toml",
    "Get-Content C:\\Work\\kids-main\\.streamlit\\secrets.toml",
    "ls .streamlit",
    "ls ~/.streamlit/",
    "head -5 ../kids-main/.env",
    "cat .env.local",
    "wc -l data/feedback/feedback.jsonl",
    "ls data/eval_runs",
    "python -c \"print(open('data/memory/preferences.json').read())\"",
    "ls chroma/",
    "du -sh chroma",
    "env",
    "env | grep KEY",
    "cd src && printenv",
    "printenv OPENROUTER_API_KEY",
    "set",
    "set | findstr KEY",
    "Get-ChildItem env:",
    "gci Env:",
    "dir env:",
    "[Environment]::GetEnvironmentVariables()",
    "$env:OPENROUTER_API_KEY",
    "Write-Output $env:TICKETMASTER_API_KEY",
    "echo $OPENROUTER_API_KEY",
    "echo ${GH_TOKEN}",
    "gh auth token",
    "gh auth status --show-token",
    "gh auth status -t",
    "printf 'host=github.com\\n' | git credential fill",
    "gh pr checkout 12",
    "gh co 12",
    "git fetch origin pull/12/head && git checkout FETCH_HEAD",
    "git switch --detach FETCH_HEAD",
    "git worktree add ../review pull/12/head",
    "git -C ../x checkout origin/pull/12/head",
]
ALLOWED_COMMANDS = [
    "git fetch origin pull/12/head",
    "git show 1a2b3c4:src/app.py",
    "git ls-tree -r HEAD",
    "git status --short",
    "git diff main...HEAD -- .gitignore",
    "git checkout main",
    "git switch feature/t1.7-deny-rules-hooks",
    "git worktree add ../kids-t1.7 -b feature/t1.7-x origin/main",
    "gh pr view 12 --json comments,isCrossRepository,author",
    "gh pr checks 12",
    "gh pr diff 12",
    "gh issue view 9",
    "gh auth status",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider",
    ".venv/Scripts/ruff.exe check .",
    'grep -rn "chroma" src/',
    "grep -n chromadb pyproject.toml",
    "cat .streamlit/config.toml",
    "git show HEAD:.streamlit/config.toml",
    "set -euo pipefail",
    "env PYTHONPATH=. python -m pytest -q",
    "Set-Location src",
    "grep -n 'env:' .github/workflows/ci.yml",
    "python -c \"import os; print(os.environ.get('PATH') is not None)\"",
    "ls data",
    "cat src/memory.py",
    "pip show streamlit",
]


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
@pytest.mark.parametrize("command", REFUSED_COMMANDS)
def test_shell_refuses_never_open_paths_key_dumps_and_pr_checkouts(command, tool):
    """Shell commands that name a never-open path, print keys or check out a PR are refused."""
    assert verdict(tool, {"command": command}, POSIX)


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
@pytest.mark.parametrize("command", ALLOWED_COMMANDS)
def test_shell_allows_the_reviewers_commands(command, tool):
    """The reviewers' own commands and ordinary work still run."""
    assert verdict(tool, {"command": command}, POSIX) is None


# ---- WebFetch -------------------------------------------------------------------------------

ALLOWED_URLS = [
    "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32016R0679",
    "https://eur-lex.europa.eu/legal-content/DE/TXT/?uri=CELEX:32024R1689",
    "https://eur-lex.europa.eu/eli/reg/2016/679/oj",
    "https://edpb.europa.eu/our-work-tools/our-documents/guidelines_en",
    "https://www.gesetze-im-internet.de/ttdsg/__25.html",
    "https://creativecommons.org/licenses/by/4.0/legalcode",
    "https://opendatacommons.org/licenses/odbl/1-0/",
    "https://www.openstreetmap.org/copyright",
    "https://open-meteo.com/en/terms",
    "https://developer.ticketmaster.com/support/terms-of-use/",
    "https://transitous.org/api/",
    "https://openrouter.ai/terms",
    "https://pypi.org/pypi/streamlit/json",
]
REFUSED_URLS = [
    "http://openrouter.ai/terms",
    "https://example.com/",
    "https://wiki.openstreetmap.org/wiki/Overpass_API",
    "https://openrouter.ai.evil.example/terms",
    "https://openrouter.ai./terms",
    "https://OPENROUTER.AI/terms",
    "https://user@openrouter.ai/terms",
    "https://openrouter.ai:8443/terms",
    "https://104.18.2.1/terms",
    "https://[2606:4700::1]/terms",
    "https://xn--openrouter-abc.ai/terms",
    "https://openrouter.ai/terms?k=abc",
    "https://openrouter.ai/terms#section",
    "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32016R0679&x=1",
    "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=celex:32016R0679",
    "https://eur-lex.europa.eu/search.html?text=age",
    "https://pypi.org/project/streamlit/",
    "https://pypi.org/pypi/streamlit/json?x=1",
    "https://openrouter.ai/terms page",
    "",
    "ftp://openrouter.ai/terms",
]


@pytest.mark.parametrize("url", ALLOWED_URLS)
def test_legal_reviewer_fetches_its_allowlist(url):
    """Pages on the legal reviewer's allowlist are fetched."""
    assert verdict("WebFetch", {"url": url, "prompt": "licence"}, POSIX, "legal-reviewer") is None


@pytest.mark.parametrize("url", REFUSED_URLS)
def test_legal_reviewer_cannot_fetch_off_its_allowlist(url):
    """Other hosts, http, user info, ports, IP literals, punycode, queries and fragments fail."""
    assert verdict("WebFetch", {"url": url, "prompt": "licence"}, POSIX, "legal-reviewer")


@pytest.mark.parametrize("agent", [None, "web-fetch", "general-purpose"])
def test_other_callers_are_not_limited_by_the_legal_allowlist(agent):
    """The allowlist binds the legal reviewer only (owner decision 2026-12-15)."""
    call = {"url": "https://docs.github.com/en/site-policy", "prompt": "terms"}
    assert verdict("WebFetch", call, POSIX, agent) is None


def test_unknown_tools_pass():
    """Tools the matcher does not name are left to Claude Code's own rules."""
    assert verdict("TodoWrite", {"todos": []}, POSIX) is None


# ---- the agents' tool sets ------------------------------------------------------------------

AGENTS = sorted((ROOT / ".claude" / "agents").glob("*.md"))
TOOLS_LINE = r"tools: [A-Za-z]+(, [A-Za-z]+)*"


def front_matter_lines(text: str) -> list[str]:
    """Return the lines between an agent file's opening and closing "---"."""
    lines = text.splitlines()
    assert lines[0] == "---", "an agent file starts with its front matter"
    return lines[1 : lines.index("---", 1)]


@pytest.mark.parametrize("path", AGENTS, ids=lambda path: path.name)
def test_every_agent_has_one_plain_tools_line(path):
    """A tools line is one plain list of names: no folded line, escape code or YAML list."""
    lines = front_matter_lines(path.read_text(encoding="utf-8"))
    tools = [i for i, line in enumerate(lines) if line.startswith("tools")]
    assert len(tools) == 1
    assert re.fullmatch(TOOLS_LINE, lines[tools[0]])
    after = lines[tools[0] + 1 : tools[0] + 2]
    assert not after or not after[0][:1].isspace(), "a continued line would add hidden tools"


@pytest.mark.parametrize(
    "front",
    [
        "tools: Read, Grep, Glob, Bash\n  , Edit",
        'tools: "Read, Grep, Glob, Ba\\x73h"',
        "tools: Read, Grep,\n  Glob, Edit",
        "tools:\n  - Read\n  - Edit",
        "tools: [Read, Edit]",
    ],
)
def test_the_tools_check_catches_hidden_tools(front):
    """The check above fails on each way R6 (T1.10) found to widen a tools line."""
    lines = front_matter_lines(f"---\nname: x\n{front}\n---\nbody")
    index = next(i for i, line in enumerate(lines) if line.startswith("tools"))
    after = lines[index + 1 : index + 2]
    plain = re.fullmatch(TOOLS_LINE, lines[index]) is not None
    assert not plain or (after and after[0][:1].isspace())


# ---- the hook as a process ------------------------------------------------------------------


def run_hook(payload: bytes, project: Path) -> subprocess.CompletedProcess:
    """Run the hook as Claude Code does, with one call on stdin."""
    home = str(project / "home")
    env = {"CLAUDE_PROJECT_DIR": str(project), "PATH": "", "HOME": home, "USERPROFILE": home}
    if sys.platform == "win32":
        env["SYSTEMROOT"] = "C:\\Windows"
    return subprocess.run(
        [sys.executable, "-I", str(HOOK)],
        input=payload,
        capture_output=True,
        env=env,
        timeout=30,
        check=False,
    )


def test_hook_process_refuses_with_exit_2_and_names_only_the_rule(tmp_path):
    """A refused call exits 2; the message names the rule, never the file's content."""
    secret = tmp_path / ".streamlit" / "secrets.toml"
    secret.parent.mkdir()
    secret.write_text('DUMMY = "dummy-content-not-a-key"\n', encoding="utf-8")
    call = event("Read", {"file_path": str(secret)}, str(tmp_path))
    result = run_hook(json.dumps(call).encode("utf-8"), tmp_path)
    assert result.returncode == 2
    message = result.stderr.decode("utf-8")
    assert "never-open path (.streamlit/secrets.toml)" in message
    assert "dummy-content" not in message and not result.stdout


def test_hook_process_allows_with_exit_0(tmp_path):
    """An allowed call exits 0 without output."""
    call = event("Read", {"file_path": str(tmp_path / "README.md")}, str(tmp_path))
    result = run_hook(json.dumps(call).encode("utf-8"), tmp_path)
    assert result.returncode == 0
    assert not result.stdout and not result.stderr


@pytest.mark.parametrize("payload", [b"", b"not json", b"[1, 2]", b'{"tool_input": 5}'])
def test_hook_process_fails_closed_on_input_it_cannot_read(payload, tmp_path):
    """A call the hook cannot read is refused, not let through."""
    assert run_hook(payload, tmp_path).returncode == 2
