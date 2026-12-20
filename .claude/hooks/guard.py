"""PreToolUse hook: refuse never-open paths, key dumps, PR checkouts and off-list fetches (T1.7).

Claude Code runs this file with `python -I -S` before every Read, Edit, Write, MultiEdit,
NotebookEdit, Grep, Glob, Bash, PowerShell and WebFetch call in this repository, for the main
session and for every agent. It reads the call as JSON on stdin and exits 2 to refuse it (the
reason on stderr) or 0 to let it run. Standard library only. For the file tools the deny rules in
`.claude/settings.json` and this hook are the block (it adds sibling checkouts, path forms and
searches). The shell of `code-reviewer`, `legal-reviewer` and `security-reviewer` is a block by
allowlist (T1.14): a command runs only when it matches an entry of `shell_allowlist.json`, beside
this file; for the main session and every other agent the shell check is only a tripwire. The
legal reviewer's WebFetch has its URL allowlist. The call is judged in a child process: one that
is not judged within `JUDGE_TIMEOUT` seconds is refused, so no input can hold the hook past
Claude Code's own timeout.
"""

from __future__ import annotations

import json
import os
import posixpath
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

REFUSED = 2
ALLOWED = 0
JUDGE_FLAG = "--judge"  # the child process that judges the call
JUDGE_TIMEOUT = 5  # seconds; Claude Code's own timeout for the hook is 10
PROBE_DEADLINE = 2  # seconds the probe loop may take before a pattern is refused

FILE_TOOLS = {
    "Read": "file_path",
    "Edit": "file_path",
    "Write": "file_path",
    "MultiEdit": "file_path",
}
NOTEBOOK_TOOLS = {"NotebookEdit": "notebook_path"}
SEARCH_TOOLS = {"Grep", "Glob"}
SHELL_TOOLS = {"Bash", "PowerShell"}
STORED_DATA = ("feedback", "eval_runs", "memory")
# Where git, the GitHub CLI and SSH keep tokens and keys (T1.14, owner decision Q2), lower case.
TOKEN_STORE_NAMES = frozenset(
    {
        ".git-credentials",
        ".netrc",
        "_netrc",
        ".ssh",
        "github cli",
        ".claude.json",
        ".credentials.json",
    }
)
TOKEN_STORE_LABEL = "a git, GitHub CLI or SSH credential store"
GIT_CONFIG_LABEL = "git's own configuration, where a remote URL may hold a token"

# The legal reviewer's allowlist (`.claude/agents/legal-reviewer.md`, "Network"), exact hosts.
LEGAL_REVIEWER = "legal-reviewer"
LEGAL_HOSTS = frozenset(
    {
        "eur-lex.europa.eu",
        "edpb.europa.eu",
        "www.gesetze-im-internet.de",
        "creativecommons.org",
        "opendatacommons.org",
        "www.openstreetmap.org",
        "open-meteo.com",
        "developer.ticketmaster.com",
        "transitous.org",
        "openrouter.ai",
        "pypi.org",
    }
)
EUR_LEX_PATH = re.compile(r"/legal-content/(EN|DE)/TXT/")
EUR_LEX_QUERY = re.compile(r"uri=CELEX:[0-9A-Z()]+")
PYPI_PATH = re.compile(r"/pypi/[A-Za-z0-9._-]+/json")
# git with its options, for the tripwire that still judges the main session's and the other
# agents' shell commands.
_GIT = (
    r"(?<![a-z0-9_.-])git(?:\.exe)?(?:\s+-c\s+\S+|\s+-(?!c(?:\s|$))[a-z]+"
    r"|\s+--(?:git-dir|work-tree|namespace|config-env|attr-source)\s+\S+"
    r"|\s+--(?!(?:git-dir|work-tree|namespace|config-env|attr-source)(?:\s|$))\S+)*\s+"
)
# Limits on a search pattern and a shell command, so translating and matching stays fast.
PATTERN_LIMITS = {"length": 200, "*": 8, "**": 3, "{": 4, ",": 8, "/": 12}
SHELL_LIMIT = 16000
DATA_HEAD_LIMIT = 4000

# Names of never-open paths inside a shell command, a Grep glob or a Glob pattern.
_EDGE = r"(?<![a-z0-9_.-])"
NAMED_PATHS = [
    (re.compile(r"secrets\.toml"), ".streamlit/secrets.toml"),
    (
        re.compile(_EDGE + r"\.streamlit(?![a-z0-9_.-])(?!/config\.toml(?![a-z0-9_.-]))"),
        "the .streamlit folder",
    ),
    (re.compile(_EDGE + r"\.env(?![a-z0-9_-])(?!\.example(?![a-z0-9_.-]))"), ".env"),
    (re.compile(_EDGE + r"data/(feedback|eval_runs|memory)(?![a-z0-9_-])"), "stored data"),
    (re.compile(_EDGE + r"chroma/"), "chroma/"),
    (re.compile(r"/chroma(?![a-z0-9_.-])"), "chroma/"),
    (re.compile(_EDGE + r"\.git-credentials"), TOKEN_STORE_LABEL),
    (re.compile(_EDGE + r"[._]netrc(?![a-z0-9_.-])"), TOKEN_STORE_LABEL),
    (re.compile(_EDGE + r"\.ssh(?![a-z0-9_.-])"), TOKEN_STORE_LABEL),
    (re.compile(r"\.config/(?:gh(?![a-z0-9_.-])|git/credentials)"), TOKEN_STORE_LABEL),
    (re.compile(_EDGE + r"github cli(?![a-z0-9_.-])"), TOKEN_STORE_LABEL),
    (re.compile(_EDGE + r"\.git/(?:config|modules)"), GIT_CONFIG_LABEL),
    (re.compile(_EDGE + r"\.(?:claude|credentials)\.json"), TOKEN_STORE_LABEL),
    (re.compile(_EDGE + r"\.claude/settings\.local\.json"), TOKEN_STORE_LABEL),
]
GLOB_EXTRA = [
    (re.compile(_EDGE + r"chroma(?![a-z0-9_-])"), "chroma/"),
    (re.compile(_EDGE + r"\.git/"), GIT_CONFIG_LABEL),
]
PARENT = re.compile(r"(^|/)\.\.(/|$)")
DRIVE_RELATIVE = re.compile(r"\s*[A-Za-z]:(?![/\\])")
SHORT_NAME = re.compile(r"~\d")
GLOB_CHARS = re.compile(r"[*?\[\]{}]")
_START = r"(?:^|[;&|(`\n]|\$\()\s*"
_END = r"\s*(?:$|[;&|)>`\n])"
# A bare "chroma" counts only as an argument of a command that lists or reads files.
SHELL_CHROMA = [
    (
        re.compile(
            _START + r"(?:ls|dir|du|cat|type|find|tree|gci|get-childitem|get-content|gc|tar|zip|cp"
            r"|copy|mv|move|rm|sqlite3|head|tail|less|more|strings|xxd|od)\b[^;&|\n]*\s['\"]?"
            r"chroma(?![a-z0-9_.-])"
        ),
        "chroma/",
    )
]
KEY_DUMPS = [
    (re.compile(_START + r"set" + _END), "printing the environment"),
    (
        re.compile(_START + r"env(?:\s+-\S+(?:\s+[a-z_][a-z0-9_]*(?![=a-z0-9_]))?)*" + _END),
        "printing the environment",
    ),
    (re.compile(_START + r"export(?:\s+-p)?" + _END), "printing the environment"),
    (
        re.compile(_START + r"(?:declare|typeset)\s+-[a-z]*[px][a-z]*" + _END),
        "printing the environment",
    ),
    (re.compile(r"/proc/[^/\s]+/environ"), "printing the environment"),
    (re.compile(_START + r"printenv\b"), "printing the environment"),
    (
        re.compile(
            r"\b(?:get-childitem|gci|dir|ls|get-item|gi|get-itemproperty|gp|get-content|gc|cat"
            r"|type)\s+(?:-(?:literal)?path\s+)?['\"]?env:"
        ),
        "printing the environment",
    ),
    (re.compile(r"getenvironmentvariables"), "printing the environment"),
    (
        re.compile(
            r"(?:\$env:|\$\{?|getenvironmentvariable\(\s*['\"])[a-z0-9_]*(?:key|token|secret|password)"
        ),
        "reading a key from the environment",
    ),
    (re.compile(r"\bgh(?:\.exe)?\s+auth\s+(?:token|status)\b"), "printing a token"),
    (re.compile(r"--show-token\b"), "printing a token"),
]
PR_CHECKOUTS = [
    (
        re.compile(r"\bgh(?:\.exe)?\s+(?:pr(?:\s+-\S+(?:\s+[^-\s]\S*)?)*\s+checkout|co)\b"),
        "checking out a PR",
    ),
    (re.compile(r"\bpull/[^\s:]+:"), "checking out a PR"),
]
# Rules judged one command segment at a time (split at ; & | and newlines): every pattern of a
# rule must occur in the same segment, and the cheap pattern comes first so the costly one runs
# only on a segment that already has the cheap one.
SEGMENT_RULES = [
    (
        (
            re.compile(r"\bcredential\b"),
            re.compile(
                _GIT + r"credential\b|(?<![a-z0-9_.-])(?:git-credential|gh(?:\.exe)?\s+auth)"
            ),
        ),
        "printing a token",
    ),
    (
        (re.compile(r"(?<![a-z0-9_.-])git_config_(?:count|parameters|key_\d+|value_\d+)\b"),),
        "a git setting that runs a program",
    ),
    (
        (
            re.compile(r"fetch_head|\bpull/"),
            re.compile(
                _GIT + r"(?:checkout|switch|worktree\s+add|reset|merge|rebase|cherry-pick|pull"
                r"|branch|tag|restore|read-tree)\b"
            ),
        ),
        "checking out a PR",
    ),
    (
        (
            re.compile(r"(?<![a-z0-9_.-])git(?:\.exe)?\b"),
            re.compile(r"\s(?:config\b|-c\s|--config-env\b)"),
            re.compile(
                r"core\.(?:fsmonitor|hookspath|sshcommand|pager|editor|askpass)|alias\.|filter\."
                r"|credential\.helper|diff\.[^\s=]*\.textconv|include\.path|includeif\."
            ),
        ),
        "a git setting that runs a program",
    ),
]
# sed or perl followed, in the same segment, by an in-place flag.
IN_PLACE_EDIT = re.compile(r"(?<![a-z0-9_.-])(?:sed|perl)(?:\.exe)?(?![a-z0-9_.-])")
IN_PLACE_FLAG = re.compile(r"\s(?:-[a-z]*i|--in-place\b)")
# Text sent on stdin through a quoted heredoc to a command that only stores it (a PR comment,
# a PR or issue body, a commit message) is data, not a command: only its first line is judged.
_WORD = r"(?:[^\s<>;&|`$()'\"#\\]|'[^'\n]*'|\"[^\"\n`$\\]*\")"
_DQ_PATH = r"\"(?:[^\"\n`$\\]|\\(?![\\\"`$\n]))*\""
DATA_SINK = re.compile(
    r"(?:cd[ \t]+(?:'[^'\n]*'|" + _DQ_PATH + r"|[A-Za-z0-9._/~:-]+)[ \t]*&&[ \t]*)?"
    r"(?:gh[ \t]+(?:pr|issue)[ \t]+(?:comment|create|edit)|git[ \t]+commit)"
    r"(?:[ \t]+" + _WORD + r"+)*?"
    r"[ \t]+(?:--body-file|-F|--file)[ =]-[ \t]*<<(-?)'([A-Za-z0-9_]+)'[ \t]*",
)
# git check-ignore only reports whether a path is ignored; it never reads the file.
_PATH_WORD = r"[A-Za-z0-9._/~][A-Za-z0-9._/~-]*"
_PLAIN_PATH = r"(?:" + _PATH_WORD + r"|'" + _PATH_WORD + r"'|\"" + _PATH_WORD + r"\")"
CHECK_IGNORE = re.compile(
    r"git[ \t]+check-ignore(?:[ \t]+-{1,2}[a-z][a-z-]*)*(?:[ \t]+" + _PLAIN_PATH + r")+"
)
# Characters a shell may drop or keep where Python's split and strip see something else.
ODD_CHARACTERS = re.compile(r"[^\S \t\n]|[\x00-\x08\x0e-\x1f\x7f]")
_PATH_ERRORS = (OSError, ValueError)
# A shell command that names the settings, this hook or git's command hooks and could change them.
GUARD_FILES = re.compile(r"\.claude/(?:settings[^/\s'\"]*\.json|hooks)|\.git/(?:hooks|config)\b")
WRITES = re.compile(
    r"(?<![-=])>"
    r"|" + _START + r"(?:tee|cp|copy|mv|move|rm|del|erase|ren|rename|truncate|ln|mklink|chmod"
    r"|attrib|icacls|set-content|sc|out-file|add-content|ac|new-item|ni|remove-item|ri|move-item"
    r"|mi|copy-item|cpi|rename-item|rni|clear-content|clc|python|python3|py|node|powershell|pwsh"
    r"|bash|sh|cmd)\b"
    r"|" + _GIT + r"(?:checkout|restore|reset|rm|mv|apply|am|stash|switch|merge|pull|rebase)\b"
)
# git settings that make a later git command run a program.
INTERPRETER_NAMES = frozenset(
    f"{name}{suffix}"
    for name in ("python", "python3", "py", "pythonw")
    for suffix in ("", ".exe", ".bat", ".cmd", ".ps1", ".sh", ".com")
)


def _is_absolute(text: str) -> bool:
    """Tell whether a slash-separated path is absolute (POSIX root or a drive letter)."""
    return text.startswith("/") or re.match(r"[A-Za-z]:(/|$)", text) is not None


def path_problem(raw: str) -> str | None:
    """Refuse path forms the resolver cannot judge safely, before anything touches the disk."""
    text = raw.strip().replace("\\", "/")
    if DRIVE_RELATIVE.match(text):
        return "a drive-relative path"
    if text.startswith(("//?/", "//./")):
        if not re.match(r"//[?.]/[A-Za-z]:/", text):
            return "a device path"
    elif text.startswith(("//", "/??/")):
        return "a network or device path"
    if any(SHORT_NAME.search(part) for part in text.split("/")):
        return "a short (8.3) file name"
    return None


def canonical(raw: str, cwd: str, home: str) -> list[str]:
    """Return a path's lower-case components, made absolute against cwd and resolved."""
    text = raw.strip()
    if text == "~" or text.startswith(("~/", "~\\")):
        text = home + text[1:]
    text = text.replace("\\", "/")
    for prefix in ("//?/", "//./"):
        if text.startswith(prefix):
            text = text[len(prefix) :]
    drive = re.match(r"[A-Za-z]:", cwd.replace("\\", "/"))
    if drive and text.startswith("/") and not text.startswith("//"):
        # On Windows a rooted path ("\\x", "/c/x") is on the cwd's drive or names a drive.
        letter = re.match(r"/([A-Za-z])(?:/|$)", text)
        text = f"{letter.group(1)}:{text[2:]}" if letter else drive.group(0) + text
    if not _is_absolute(text):
        text = cwd.replace("\\", "/").rstrip("/") + "/" + text
    if os.path.isabs(text):
        try:
            text = os.path.realpath(text).replace("\\", "/")
        except _PATH_ERRORS:
            pass
        for prefix in ("//?/", "//./"):
            if text.startswith(prefix):
                text = text[len(prefix) :]
    text = posixpath.normpath(text)
    parts = []
    for part in text.split("/"):
        if not part:
            continue
        if not (not parts and re.fullmatch(r"[A-Za-z]:", part)):
            part = part.split(":")[0]  # an NTFS stream name ("secrets.toml::$DATA")
        part = part.rstrip(" .") or part  # Windows drops trailing dots and spaces
        parts.append(part.lower())
    return parts


def never_open(parts: list[str], home_parts: list[str]) -> str | None:
    """Name the never-open path a resolved path is or lies in, or None."""
    for i, part in enumerate(parts):
        following = parts[i + 1] if i + 1 < len(parts) else None
        if part == ".streamlit" and following == "secrets.toml":
            return ".streamlit/secrets.toml"
        if part == ".streamlit" and following and following != "config.toml":
            return "the .streamlit folder"
        if part == ".env" or (part.startswith(".env.") and part != ".env.example"):
            return ".env"
        if part == "chroma":
            return "chroma/"
        if part == "data" and following in STORED_DATA:
            return f"data/{following}/"
        if part in TOKEN_STORE_NAMES:
            return TOKEN_STORE_LABEL
        if part == ".config" and (
            following == "gh" or (following == "git" and parts[i + 2 : i + 3] == ["credentials"])
        ):
            return TOKEN_STORE_LABEL
        if (
            part == ".git"
            and following
            and (following.startswith("config") or following == "modules")
        ):
            return GIT_CONFIG_LABEL
        if part == ".claude" and following == "settings.local.json":
            return TOKEN_STORE_LABEL
    home_streamlit = [*home_parts, ".streamlit"]
    if parts[: len(home_streamlit)] == home_streamlit:
        return "~/.streamlit/"
    return None


def guard_file(parts: list[str]) -> bool:
    """Tell whether a path is the settings, this hook, git's own files or a python to shadow."""
    if parts and (parts[-1] in INTERPRETER_NAMES or parts[-1] == ".git"):
        return True
    for i, part in enumerate(parts[:-1]):
        following = parts[i + 1]
        if part == ".git":
            return True
        if part == ".claude" and (
            following == "hooks"
            or (following.startswith("settings") and following.endswith(".json"))
        ):
            return True
    return False


def _named(text: str, rules: list[tuple[re.Pattern[str], str]]) -> str | None:
    """Return the label of the first rule whose pattern occurs in the text, or None."""
    for pattern, label in rules:
        if pattern.search(text):
            return label
    return None


def _clean(text: str) -> str:
    """Drop the characters a shell drops (CR, controls) and make other blanks plain spaces."""
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", text.replace("\r", ""))
    return re.sub(r"[^\S\n\t]", " ", text)


def _fold(text: str) -> str:
    """Lower-case a command or pattern, drop odd characters and turn backslashes into slashes."""
    return _clean(text).lower().replace("\\", "/")


def check_file(raw: str, cwd: str, home: str, writes: bool = False) -> str | None:
    """Refuse a file tool on a never-open path, and a write to the settings or this hook."""
    problem = path_problem(raw)
    if problem:
        return problem
    parts = canonical(raw, cwd, home)
    hit = never_open(parts, canonical(home, cwd, home))
    if hit:
        return f"never-open path ({hit})"
    if writes and guard_file(parts):
        return "a change to the Claude Code settings, the guard hook or git's own files"
    return None


def check_search(tool_input: dict, tool: str, cwd: str, home: str, project: str) -> str | None:
    """Refuse a Grep or Glob that reaches a never-open path or leaves the project folder."""
    raw = str(tool_input.get("path") or cwd)
    problem = path_problem(raw)
    if problem:
        return problem
    parts = canonical(raw, cwd, home)
    hit = never_open(parts, canonical(home, cwd, home))
    if hit:
        return f"never-open path ({hit})"
    if ".streamlit" in parts and parts[-2:] != [".streamlit", "config.toml"]:
        return "never-open path (the .streamlit folder)"
    if ".git" in parts:
        return f"never-open path ({GIT_CONFIG_LABEL})"
    project_parts = canonical(project, cwd, home)
    if parts[: len(project_parts)] != project_parts:
        return "a search outside the project folder"
    pattern = tool_input.get("glob" if tool == "Grep" else "pattern") or ""
    folded = _fold(str(pattern)).strip()
    if not folded:
        return None
    label = _named(folded, NAMED_PATHS) or _named(folded, GLOB_EXTRA)
    if label:
        return f"never-open path ({label})"
    if PARENT.search(folded):
        return "a search outside the project folder"
    if _is_absolute(folded) or folded.startswith("~"):
        problem = path_problem(folded)
        if problem:
            return problem
        fixed = GLOB_CHARS.split(folded, maxsplit=1)[0]
        directory = fixed if fixed.endswith("/") else fixed.rsplit("/", 1)[0] + "/"
        absolute = canonical(directory, cwd, home)
        if len(absolute) < len(project_parts) or absolute[: len(project_parts)] != project_parts:
            return "a search outside the project folder"
        relative = "/".join([*absolute[len(project_parts) :], folded[len(directory) :]])
    elif tool == "Grep" and "/" not in folded:
        return pattern_problem(folded, basename_only=True)
    else:
        relative = "/".join([*parts[len(project_parts) :], folded])
    return pattern_problem(posixpath.normpath("/" + relative).lstrip("/"))


# Paths a search pattern is tried against; a wildcard may match a leading dot.
_STORED = ("data/feedback", "data/eval_runs", "data/memory", "chroma", "chroma/x")
_EXTENSIONS = ("", ".json", ".jsonl", ".csv", ".sqlite3", ".bin", ".pickle", ".parquet", ".txt")
PROBES = (
    ".streamlit",
    ".streamlit/secrets.toml",
    ".streamlit/x",
    ".env",
    ".env.local",
    ".env.x",
    ".git/config",
    ".ssh/x",
    ".netrc",
    "_netrc",
    ".git-credentials",
    ".config/gh/hosts.yml",
    "data/feedback/feedback.jsonl",
    "data/memory/preferences.json",
    "chroma/chroma.sqlite3",
    *_STORED,
    *(f"{folder}/x{ext}" for folder in _STORED for ext in _EXTENSIONS),
)
# Names ripgrep tries a glob without a slash against, at any depth.
BASENAMES = frozenset(
    [probe.rsplit("/", 1)[-1] for probe in PROBES] + ["data", "feedback", "eval_runs", "memory"]
)


def _glob_source(pattern: str) -> str | None:
    """Translate a glob into regex source whose wildcards also match a leading dot, or None."""
    out, i = [], 0
    while i < len(pattern):
        char = pattern[i]
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
            continue
        if pattern.startswith("**", i):
            out.append(".*")
            i += 2
            continue
        if char == "*":
            out.append("[^/]*")
        elif char == "?":
            out.append("[^/]")
        elif char == "[":
            end = pattern.find("]", i + 2)
            if end < 0:
                return None
            body = pattern[i + 1 : end]
            body = "^" + body[1:] if body.startswith("!") else body
            out.append("[" + body.replace("\\", "\\\\") + "]")
            i = end + 1
            continue
        elif char == "{":
            end, depth, options, start = i + 1, 1, [], i + 1
            while end < len(pattern) and depth:
                if pattern[end] == "{":
                    depth += 1
                elif pattern[end] == "}":
                    depth -= 1
                elif pattern[end] == "," and depth == 1:
                    options.append(pattern[start:end])
                    start = end + 1
                end += 1
            if depth:
                return None
            options.append(pattern[start : end - 1])
            sources = [_glob_source(option) for option in dict.fromkeys(options)]
            if any(source is None for source in sources):
                return None
            out.append("(?:" + "|".join(sources) + ")")
            i = end
            continue
        else:
            out.append(re.escape(char))
        i += 1
    return "".join(out)


def pattern_problem(folded: str, basename_only: bool = False) -> str | None:
    """Refuse a Grep glob or Glob pattern that matches a never-open path or uses short names."""
    if (
        len(folded) > PATTERN_LIMITS["length"]
        or folded.count("*") > PATTERN_LIMITS["*"]
        or folded.count("{") > PATTERN_LIMITS["{"]
        or folded.count(",") > PATTERN_LIMITS[","]
        or folded.count("**") > PATTERN_LIMITS["**"]
        or folded.count("/") > PATTERN_LIMITS["/"]
    ):
        return "a pattern too long or complex for the guard to judge"
    if any(SHORT_NAME.search(segment) for segment in folded.split("/")):
        return "a short (8.3) file name"
    source = _glob_source(folded)
    try:
        regex = re.compile(source) if source is not None else None
    except re.error:
        regex = None
    if regex is None:
        return "a pattern that could reach a never-open path"
    if basename_only:
        candidates = list(BASENAMES)
    else:
        fixed = GLOB_CHARS.split(folded, maxsplit=1)[0]
        base = fixed.rsplit("/", 1)[0] + "/" if "/" in fixed else ""
        depth = folded.count("/") + 2
        leads = [prefix + "x/" * level for prefix in ("", base) for level in range(depth)]
        candidates = [lead + probe for probe in PROBES for lead in leads]
    started = time.monotonic()
    for candidate in candidates:
        if regex.fullmatch(candidate):
            return "a pattern that could reach a never-open path"
        if time.monotonic() - started > PROBE_DEADLINE:
            return "a pattern too long or complex for the guard to judge"
    return None


def shell_to_check(command: str) -> str:
    """Return what the shell rules judge: the command, or only the first line of a data heredoc."""
    if ODD_CHARACTERS.search(command):
        return command
    plain = command.strip()
    if "\n" not in plain and len(plain) <= DATA_HEAD_LIMIT and CHECK_IGNORE.fullmatch(plain):
        return ""
    lines = command.split("\n")
    if len(lines[0]) > DATA_HEAD_LIMIT:
        return command
    head = DATA_SINK.fullmatch(lines[0].strip(" \t"))
    if not head:
        return command
    strip_tabs, delimiter = head.group(1) == "-", head.group(2)
    for index, line in enumerate(lines[1:], start=1):
        if (line.lstrip("\t") if strip_tabs else line) == delimiter:
            rest = lines[index + 1 :]
            return lines[0] if not any(part.strip() for part in rest) else command
    return command


def check_shell(command: str) -> str | None:
    """Refuse a shell command that names a never-open path, dumps keys or checks out a PR."""
    folded = _fold(shell_to_check(command))
    segments = re.split(r"[;&|\n]", folded)
    if GUARD_FILES.search(folded) and (
        WRITES.search(folded) or any(_edits_in_place(part) for part in segments)
    ):
        return "a change to the Claude Code settings, the guard hook or git's own files"
    for patterns, label in SEGMENT_RULES:
        if label != "checking out a PR" and any(_all_in(patterns, part) for part in segments):
            return label
    label = _named(folded, NAMED_PATHS) or _named(folded, SHELL_CHROMA)
    if label:
        return f"never-open path ({label})"
    found = _named(folded, KEY_DUMPS) or _named(folded, PR_CHECKOUTS)
    if found:
        return found
    for patterns, label in SEGMENT_RULES:
        if label == "checking out a PR" and any(_all_in(patterns, part) for part in segments):
            return label
    return None


def _edits_in_place(segment: str) -> bool:
    """Tell whether a segment runs sed or perl with an in-place flag after it."""
    found = IN_PLACE_EDIT.search(segment)
    return bool(found and IN_PLACE_FLAG.search(segment, found.end()))


def _all_in(patterns: tuple[re.Pattern[str], ...], text: str) -> bool:
    """Tell whether every pattern occurs in the text."""
    return all(pattern.search(text) for pattern in patterns)


def check_legal_fetch(url: str) -> str | None:
    """Refuse a legal-reviewer WebFetch that is not a plain https page on its allowlist."""
    if not url or any(c.isspace() or ord(c) < 32 for c in url):
        return "a URL off the legal reviewer's allowlist"
    try:
        parts = urlsplit(url)
    except ValueError:
        return "a URL off the legal reviewer's allowlist"
    if parts.scheme != "https" or parts.netloc not in LEGAL_HOSTS or parts.fragment or "#" in url:
        return "a URL off the legal reviewer's allowlist"
    if parts.netloc == "pypi.org" and not PYPI_PATH.fullmatch(parts.path):
        return "a URL off the legal reviewer's allowlist"
    if parts.query or "?" in url:
        celex = (
            parts.netloc == "eur-lex.europa.eu"
            and EUR_LEX_PATH.fullmatch(parts.path)
            and EUR_LEX_QUERY.fullmatch(parts.query)
        )
        if not celex:
            return "a URL off the legal reviewer's allowlist"
    return None


# ---- the reviewers' shell: a positive command allowlist (T1.14) ---------------------------------
# The three reviewers run a command only when its words match an entry of `shell_allowlist.json`
# (kept beside this file, so the Edit deny rules protect it). The lexer and the matcher below are
# plain loops over the characters and the words: no regex runs over the command itself.

REVIEWERS = ("code-reviewer", "legal-reviewer", "security-reviewer")
ALLOWLIST_FILE = "shell_allowlist.json"
REVIEWER_COMMAND_LIMIT = 2000
POST_BODY_LIMIT = 8000
POST_HEADER_LIMIT = 200
PATTERN_WORD_LIMIT = 200
PLAIN_CHARACTERS = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._/:@=,+%^-"
)
TOKEN_CHARACTERS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_-")
# A key prefix counts only when this many token characters follow it (owner decision Q6).
KEY_PREFIXES = ("sk-or-", "sk-ant-", "ghp_", "gho_", "ghs_", "ghu_", "ghr_", "github_pat_")
KEY_TAIL = 20
COMMIT_NAMES = frozenset({"HEAD", "FETCH_HEAD", "main", "origin/main"})
COMMIT_HEX = re.compile(r"[0-9a-f]{7,40}")
DIGITS = re.compile(r"[0-9]{1,9}")
SAFE_PATH = re.compile(r"[A-Za-z0-9._/-]+")
PULL_REF = re.compile(r"pull/[0-9]{1,9}/head")
TEST_PATH = re.compile(r"(?:tests|api/tests)(?:/[A-Za-z0-9._-]+)*")
FIELD_LIST = re.compile(r"[A-Za-z]+(?:,[A-Za-z]+)*")
POST_HEADER = re.compile(r"gh pr comment ([0-9]{1,9}) --body-file - <<'([A-Z]+)_EOF_([0-9a-f]{8})'")
DATE_FORMATS = frozenset({"iso", "iso-strict", "short", "relative", "local"})
GREP_FILTER_FLAGS = frozenset({"-n", "-i", "-E", "-F", "-c", "-v", "-w"})
REDIRECT_TAILS = (" 2>&1", " 2>/dev/null")
Word = tuple[str, str]  # the joined text of a word, and one "q" (quoted) or "p" (plain) per letter


def _allowlist() -> dict:
    """Read the allowlist data file that lies beside this hook."""
    path = Path(__file__).resolve().with_name(ALLOWLIST_FILE)
    return json.loads(path.read_text(encoding="utf-8"))


def _lex(command: str) -> list[Word | None] | None:
    """Split one line into words and pipes (None), or None for anything it cannot read."""
    tokens: list[Word | None] = []
    text: list[str] = []
    mask: list[str] = []
    open_word = False
    index, size = 0, len(command)
    while index < size:
        char = command[index]
        if char == "'":
            end = command.find("'", index + 1)
            if end < 0:
                return None
            inner = command[index + 1 : end]
            if any(ord(c) < 32 or c == "\x7f" or (c.isspace() and c != " ") for c in inner):
                return None
            text.append(inner)
            mask.append("q" * len(inner) or "q")  # an empty '' still marks the word as quoted
            open_word = True
            index = end + 1
            continue
        if char in PLAIN_CHARACTERS:
            text.append(char)
            mask.append("p")
            open_word = True
        elif char in " \t" or char == "|":
            if open_word:
                tokens.append(("".join(text), "".join(mask)))
                text, mask, open_word = [], [], False
            if char == "|":
                tokens.append(None)
        else:
            return None
        index += 1
    if open_word:
        tokens.append(("".join(text), "".join(mask)))
    return tokens


def _plain(word: Word) -> bool:
    """Tell whether no part of a word was quoted."""
    return "q" not in word[1]


def _in_project(cwd: str, home: str, project: str) -> bool:
    """Tell whether the call's working folder is the project folder."""
    return canonical(cwd, cwd, home) == canonical(project, cwd, home)


def _path_ok(text: str, ctx: dict, any_path: bool = False) -> bool:
    """Tell whether text is a relative path of safe letters that is not a never-open path."""
    if not text or text.startswith(("-", "/")) or not SAFE_PATH.fullmatch(text):
        return False
    if any(part == ".." for part in text.split("/")):
        return False
    if any_path:
        return True
    return check_file(text, ctx["cwd"], ctx["home"]) is None


def _commit_ok(text: str) -> bool:
    """Tell whether text is 7 to 40 hex characters, HEAD, FETCH_HEAD, main or origin/main."""
    return text in COMMIT_NAMES or COMMIT_HEX.fullmatch(text) is not None


def _revspec_ok(text: str) -> bool:
    """Tell whether text is a commit or two commits joined by `..` or `...`."""
    for separator in ("...", ".."):
        if separator in text:
            left, _, right = text.partition(separator)
            return _commit_ok(left) and _commit_ok(right)
    return _commit_ok(text)


def _operand_ok(kind: str, word: Word, ctx: dict) -> bool:
    """Judge one operand of a command against the safe pattern its entry names."""
    text = word[0]
    if kind == "digits":
        return DIGITS.fullmatch(text) is not None
    if kind == "commit":
        return _commit_ok(text)
    if kind == "revspec":
        return _revspec_ok(text)
    if kind == "showspec":
        commit, colon, path = text.partition(":")
        return _commit_ok(commit) and (not colon or _path_ok(path, ctx))
    if kind == "path":
        return _path_ok(text, ctx)
    if kind == "path_any":
        return _path_ok(text, ctx, any_path=True)
    if kind == "pullref":
        return PULL_REF.fullmatch(text) is not None
    if kind == "testpath":
        parts = text.split("/")
        return TEST_PATH.fullmatch(text) is not None and ".." not in parts and "." not in parts
    if kind == "pattern":
        return 0 < len(text) <= PATTERN_WORD_LIMIT and not text.startswith("-")
    return False


def _value_ok(kind: str, word: Word, ctx: dict) -> bool:
    """Judge the value of an option against the pattern its entry names."""
    text, mask = word
    if kind == "digits":
        return DIGITS.fullmatch(text) is not None
    if kind == "quoted":
        return bool(text) and set(mask) == {"q"}
    if kind == "date":
        return text in DATE_FORMATS and _plain(word)
    if kind == "pattern":
        return _operand_ok("pattern", word, ctx)
    if kind == "branch":
        return SAFE_PATH.fullmatch(text) is not None and not text.startswith("-")
    if kind == "fields":
        return FIELD_LIST.fullmatch(text) is not None and _plain(word)
    if kind == "jq":
        return bool(text) and set(mask) == {"q"} and text == ctx["jq"]
    return False


def _option_words(rest: list[Word], index: int, options: dict, ctx: dict) -> int:
    """Return how many words the option at rest[index] uses, or 0 if the entry lacks it."""
    text, _ = rest[index]
    word = rest[index]
    if text in options and _plain(word):
        if text.endswith("="):
            return 0  # a bare `--name=` would take the next word as its value
        kind = options[text]
        if kind is None:
            return 1
        if index + 1 < len(rest) and _value_ok(kind, rest[index + 1], ctx):
            return 2
        return 0
    for name, kind in options.items():
        if name.endswith("=") and text.startswith(name) and _plain((name, word[1][: len(name)])):
            value = (text[len(name) :], word[1][len(name) :])
            return 1 if kind and _value_ok(kind, value, ctx) else 0
    return 0


def _match_entry(words: list[Word], entry: dict, ctx: dict) -> bool:
    """Tell whether the words are one command of the entry: its fixed words, options, operands."""
    fixed = entry["words"]
    if len(words) < len(fixed):
        return False
    for position, expected in enumerate(fixed):
        if words[position][0] != expected or not _plain(words[position]):
            return False
    if entry["project_cwd"] and not ctx["in_project"]:
        return False
    rest = words[len(fixed) :]
    positional: list[Word] = []
    after_separator: list[Word] = []
    separated = False
    index = 0
    while index < len(rest):
        word = rest[index]
        if separated:
            after_separator.append(word)
        elif word[0] == "--" and _plain(word):
            separated = True
        elif word[0].startswith("-"):
            used = _option_words(rest, index, entry["options"], ctx)
            if not used:
                return False
            index += used
            continue
        else:
            positional.append(word)
        index += 1
    cursor = 0
    for kind, low, high in entry["args"]:
        count = 0
        while count < high and cursor < len(positional):
            if not _operand_ok(kind, positional[cursor], ctx):
                break
            cursor += 1
            count += 1
        if count < low:
            return False
    if cursor != len(positional):
        return False
    if after_separator:
        kind = entry["after_dd"]
        if not kind or len(after_separator) > 16:
            return False
        if not all(_operand_ok(kind, word, ctx) for word in after_separator):
            return False
    return True


def _filter_ok(words: list[Word]) -> bool:
    """Tell whether the words after a pipe are one read-only filter with no file operand."""
    if not words or not _plain(words[0]):
        return False
    name = words[0][0]
    if name in ("head", "tail"):
        return (
            len(words) == 3
            and words[1] == ("-n", "pp")
            and DIGITS.fullmatch(words[2][0]) is not None
        )
    if name == "wc":
        return words == [("wc", "pp"), ("-l", "pp")]
    if name == "grep":
        index = 1
        while index < len(words) and words[index][0] in GREP_FILTER_FLAGS and _plain(words[index]):
            index += 1
        if len(words) != index + 1:
            return False
        text, mask = words[index]
        return (
            0 < len(text) <= PATTERN_WORD_LIMIT and set(mask) == {"q"} and not text.startswith("-")
        )
    return False


def holds_key(body: str) -> bool:
    """Tell whether a text holds a known key prefix followed by at least 20 token characters."""
    low = body.lower()
    for prefix in KEY_PREFIXES:
        start = low.find(prefix)
        while start >= 0:
            tail = low[start + len(prefix) : start + len(prefix) + KEY_TAIL]
            if len(tail) == KEY_TAIL and all(char in TOKEN_CHARACTERS for char in tail):
                return True
            start = low.find(prefix, start + 1)
    return False


def _check_multiline(command: str, agent: str, ctx: dict, data: dict, refused: str) -> str | None:
    """Judge the only two multi-line forms: the exact posting heredoc and the pinned listing."""
    if agent == LEGAL_REVIEWER and command.strip() == data["listing"].strip():
        return None if ctx["in_project"] else refused
    if any(c != "\n" and (ord(c) < 32 or c == "\x7f") and c != "\t" for c in command):
        return refused  # a control character could hide the closing line from this check
    lines = command.split("\n")
    if len(lines[0]) > POST_HEADER_LIMIT:
        return refused
    header = POST_HEADER.fullmatch(lines[0])
    if not header or header.group(2) != data["heredoc_prefix"][agent]:
        return refused
    delimiter = f"{header.group(2)}_EOF_{header.group(3)}"
    for index in range(1, len(lines)):
        if lines[index] == delimiter:
            if any(lines[index + 1 :]):
                return refused  # nothing may follow the closing line
            body = "\n".join(lines[1:index])
            if len(body) > POST_BODY_LIMIT:
                return "a posted comment over 8,000 characters (post it in parts)"
            if holds_key(body):
                return (
                    "a posted comment that holds a key prefix with token characters after it "
                    "(T1.14); write the prefix without the characters that follow it"
                )
            return None
    return refused  # no closing line


def check_reviewer_shell(command: str, agent: str, cwd: str, home: str, project: str) -> str | None:
    """Let a reviewer's command run only when it matches an entry of that agent's allowlist."""
    refused = f"a command that is not on the {agent}'s command allowlist (T1.14)"
    data = _allowlist()
    ctx = {
        "cwd": cwd,
        "home": home,
        "in_project": _in_project(cwd, home, project),
        "jq": data["jq"].get(agent, ""),
    }
    if "\n" in command:
        return _check_multiline(command, agent, ctx, data, refused)
    if len(command) > REVIEWER_COMMAND_LIMIT:
        return "a command too long for the guard to judge"
    for tail in REDIRECT_TAILS:
        if command.endswith(tail):
            command = command[: -len(tail)]
            break
    tokens = _lex(command)
    if not tokens:
        return refused
    pipes = [index for index, token in enumerate(tokens) if token is None]
    if len(pipes) > 1:
        return refused
    split = pipes[0] if pipes else len(tokens)
    left = [token for token in tokens[:split] if token is not None]
    right = [token for token in tokens[split + 1 :] if token is not None]
    if not left or (pipes and not right):
        return refused
    entries = [entry for entry in data["commands"] if agent in entry["agents"]]
    if not any(_match_entry(left, entry, ctx) for entry in entries):
        return refused
    if pipes and not _filter_ok(right):
        return refused
    return None


def check(event: dict, project: str, home: str) -> str | None:
    """Return why a PreToolUse call is refused, or None to let it run."""
    tool = event.get("tool_name") or ""
    tool_input = event.get("tool_input") or {}
    cwd = str(event.get("cwd") or project)
    if not isinstance(tool_input, dict):
        return "a call this hook cannot read"
    if tool in FILE_TOOLS or tool in NOTEBOOK_TOOLS:
        field = FILE_TOOLS.get(tool) or NOTEBOOK_TOOLS[tool]
        return check_file(str(tool_input.get(field) or ""), cwd, home, writes=tool != "Read")
    if tool in SEARCH_TOOLS:
        return check_search(tool_input, tool, cwd, home, project)
    if tool in SHELL_TOOLS:
        command = str(tool_input.get("command") or "")
        agent = event.get("agent_type")
        if agent in REVIEWERS:  # T1.14: a reviewer's shell is a positive list, not a tripwire
            if tool != "Bash":
                return f"PowerShell, which is not on the {agent}'s command allowlist (T1.14)"
            return check_reviewer_shell(command, agent, cwd, home, project)
        if len(shell_to_check(command)) > SHELL_LIMIT:
            return "a command too long for the guard to judge"
        return check_shell(command)
    if tool == "WebFetch" and event.get("agent_type") == LEGAL_REVIEWER:
        return check_legal_fetch(str(tool_input.get("url") or ""))
    return None


def project_dir() -> str:
    """Return the project folder Claude Code started in, or the checkout this file lives in."""
    return os.environ.get("CLAUDE_PROJECT_DIR") or str(Path(__file__).resolve().parents[2])


def judge(payload: bytes) -> str | None:
    """Judge one call from its JSON payload: the reason to refuse it, or None to allow it."""
    try:
        event = json.loads(payload.decode("utf-8"))
        return check(event, project_dir(), str(Path.home()))
    except Exception:  # fail closed: a call the hook cannot judge does not run
        return "a call this hook cannot read"


def judge_in_child(payload: bytes) -> str | None:
    """Judge the call in a child process, refusing it if the child is not done in time."""
    command = [sys.executable, "-I", "-S", str(Path(__file__).resolve()), JUDGE_FLAG]
    try:
        child = subprocess.run(
            command, input=payload, capture_output=True, timeout=JUDGE_TIMEOUT, check=False
        )
    except subprocess.TimeoutExpired:  # run() kills the child before raising
        return "a call too slow for the guard to judge"
    except OSError:
        return "a call this hook cannot read"
    reason = child.stdout.decode("utf-8", "replace").strip()
    if child.returncode == ALLOWED and not reason:
        return None
    if child.returncode == REFUSED and reason:
        return reason
    return "a call this hook cannot read"


def main(argv: list[str]) -> int:
    """Read one PreToolUse call from stdin and exit 2 to refuse it, 0 to allow it."""
    try:
        payload = sys.stdin.buffer.read()
        if argv == [JUDGE_FLAG]:  # the child: print the reason only, the parent reports it
            reason = judge(payload)
            if reason:
                sys.stdout.write(reason)
            return REFUSED if reason else ALLOWED
        reason = judge_in_child(payload)
    except Exception:  # fail closed: a call the hook cannot judge does not run
        reason = "a call this hook cannot read"
    if reason:
        print(f"Refused by the T1.7 guard: {reason}. See docs/tickets/T1.7.md.", file=sys.stderr)
        return REFUSED
    return ALLOWED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
