"""PreToolUse hook: refuse never-open paths, key dumps, PR checkouts and off-list fetches (T1.7).

Claude Code runs this file with `python -I -S` before every Read, Edit, Write, MultiEdit,
NotebookEdit, Grep, Glob, Bash, PowerShell and WebFetch call in this repository, for the main
session and for every agent. It reads the call as JSON on stdin and exits 2 to refuse it (the
reason on stderr) or 0 to let it run. Standard library only. For the file tools the deny rules in
`.claude/settings.json` and this hook are the block (it adds sibling checkouts, path forms and
searches); for the shell this hook is only a tripwire, and for the legal reviewer it adds the URL
allowlist. The call is judged in a child process: one that is not judged within `JUDGE_TIMEOUT`
seconds is refused, so no input can hold the hook past Claude Code's own timeout.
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
# Shell commands that reach the network other than through git and gh's PR commands: the legal
# reviewer may not run them, so its allowlist cannot be bypassed through the shell.
_GIT = (
    r"(?<![a-z0-9_.-])git(?:\.exe)?(?:\s+-c\s+\S+|\s+-(?!c(?:\s|$))[a-z]+"
    r"|\s+--(?:git-dir|work-tree|namespace|config-env|attr-source)\s+\S+"
    r"|\s+--(?!(?:git-dir|work-tree|namespace|config-env|attr-source)(?:\s|$))\S+)*\s+"
)
_NET_WORDS = (
    r"curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod|start-bitstransfer|certutil|bitsadmin"
    r"|nc|ncat|netcat|telnet|ssh|scp|sftp|ftp|rsync|socat|nslookup|dig"
)
_INTERPRETERS = r"python3?|py|deno|perl|ruby|php|powershell|pwsh|cmd|bash|sh|zsh|dash|ksh"
LEGAL_SHELL_NETWORK = re.compile(
    r"(?<![a-z0-9_.-])(?:" + _NET_WORDS + r")(?:\.exe)?(?![a-z0-9_.-])"
    r"|(?<![a-z0-9_.-])(?:" + _INTERPRETERS + r")(?:\.exe)?(?:\s+-\S+)*?"
    r"\s+(?:-[a-z]*[ce]|--eval\b|/c\b|-command\b|-encodedcommand\b)"
    r"|(?<![a-z0-9_.-])node(?:\.exe)?(?:\s+-\S+)*?\s+(?:-[a-z]*[cep]|--eval\b|--print\b)"
    r"|(?<![a-z0-9_.-])(?:gh|git)_[a-z0-9_]+|(?<![a-z0-9_.-])(?:https?|all|no)_proxy\b"
    r"|(?<![a-z0-9_./-])(?:home|xdg_config_home|userprofile)(?![a-z0-9_./-])"
    r"|" + _GIT + r"(?:push|pull|remote|clone|ls-remote|submodule|config|archive\s+--remote)\b"
    r"|" + _GIT + r"fetch\b(?!(?:\s+-q|\s+--quiet)*\s+origin\s+pull/\d+/head(?:\s+-q|\s+--quiet)*"
    r"(?:(?:\s+\d>|\s*>)&?\s*[a-z0-9/_.-]+){0,3}\s*(?:$|[;&|)\n]))"
    r"|(?<![a-z0-9_.-])git(?:\.exe)?\s+-[^;&|\n]*?\sfetch\b"
    r"|-m\s+(?:http\.server|pip|webbrowser|ensurepip|urllib|smtplib|ftplib)\b"
    r"|(?<![a-z0-9_.-])(?:eval|source|trap|xdg-open|explorer|start-process|send-email)(?![a-z0-9_.-])"
    r"|/dev/(?:stdin|tcp|udp)\b"
)
# "git -C <folder>" is allowed; "git -c <setting>" can point git at another host.
GIT_SETTING = re.compile(
    r"(?<![A-Za-z0-9_.-])(?i:git(?:\.exe)?)(?:\s+-C\s+\S+|\s+-(?![Cc](?:\s|$))\S+)*?"
    r"\s+(?:-c(?:\s|$)|--config-env\b)"
)
# Limits on a search pattern and a shell command, so translating and matching stays fast.
PATTERN_LIMITS = {"length": 200, "*": 8, "**": 3, "{": 4, ",": 8, "/": 12}
SHELL_LIMIT = 16000
LEGAL_SHELL_LIMIT = 2000
DATA_HEAD_LIMIT = 4000
# The only gh commands the legal reviewer runs (its rules): reading and commenting on a PR or issue.
LEGAL_GH = re.compile(r"gh\s+(?:pr|issue)\s+(?:view|diff|checks|list|comment)\b")
LEGAL_GH_OFF_REPO = re.compile(r"\s(?:-r\S*|--repo\b)|https?://")
# An interpreter reading its script from stdin ("python -" or a heredoc).
STDIN_SCRIPT = re.compile(
    r"(?<![a-z0-9_.-])(?:" + _INTERPRETERS + r"|node)(?:\.exe)?(?:\s+-\S+)*?\s+(?:-(?:\s|$)|<<)"
)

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
]
GLOB_EXTRA = [(re.compile(_EDGE + r"chroma(?![a-z0-9_-])"), "chroma/")]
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


def licence_listing(project: str) -> str | None:
    """Return the legal reviewer's licence-listing command as its agent file writes it."""
    try:
        text = Path(project, ".claude", "agents", "legal-reviewer.md").read_text(encoding="utf-8")
        start = text.index(".venv/Scripts/python.exe -I -B - <<'PY'")
        return text[start : text.index("\nPY\n", start) + 3]
    except _PATH_ERRORS:
        return None


def _blank_argument(match: re.Match[str]) -> str:
    """Turn a quoted argument with a blank or operator into one word; unquote anything else."""
    quoted = match.group(0)
    inner = quoted[1:-1]
    if quoted.startswith('"') and re.search(r"[`$]", inner):
        return inner  # bash runs `$(...)`, backticks and variables inside double quotes
    return "_" if re.search(r"[\s|;&<>()`$]", inner) else inner


def check_legal_shell(command: str, project: str) -> str | None:
    """Refuse a legal-reviewer shell command that could reach the network."""
    refused = "a network command the legal reviewer may not run"
    raw = _clean(shell_to_check(command))
    if len(raw) > LEGAL_SHELL_LIMIT:
        return "a command too long for the guard to judge"
    if "\n" in raw.strip() and _clean(command).strip() != licence_listing(project):
        return refused  # only its licence listing may span lines
    if re.search(r"\\['\"]", raw):
        return refused  # an escaped quote changes which quotes pair up
    if re.search(r"[$`]|\{[^}]*(?:,|\.\.)", raw):
        return refused  # a variable, $'...', a command substitution, {a,b} or {a..b} spell any name
    for spelling in (raw.replace("\\", "/"), raw.replace("\\", "")):
        unquoted = re.sub(
            r"[\"']", "", re.sub(r"'[^'\n]*'|\"[^\"\n]*\"", _blank_argument, spelling)
        )
        if GIT_SETTING.search(unquoted):
            return refused
    judged = raw.lower()
    for variant in (judged.replace("\\", "/"), judged.replace("\\", "")):
        refused_here = _legal_network(variant, command, project)
        if refused_here:
            return refused_here
    return None


def _legal_network(judged: str, command: str, project: str) -> str | None:
    """Refuse one spelling of a legal-reviewer command that could reach the network."""
    refused = "a network command the legal reviewer may not run"
    # A quoted string with a blank or shell operator inside is an argument, not a command.
    bare = re.sub(r"'[^'\n]*'|\"[^\"\n]*\"", _blank_argument, judged)
    bare = re.sub(r"[\"']", "", bare)
    if LEGAL_SHELL_NETWORK.search(bare):
        return refused
    listing = _clean(command).strip() == licence_listing(project)
    if ">" in re.sub(r"\d?>\s*/dev/null(?![^\s;&|)])|\d>&\d", "", bare) and not listing:
        return refused  # it writes no files: a planted config file could redirect git
    for match in re.finditer(r"(?<![a-z0-9_.-])gh(?:\.exe)?\b[^;&|\n]*", bare):
        if not LEGAL_GH.match(match.group(0)) or LEGAL_GH_OFF_REPO.search(match.group(0)):
            return refused
    if STDIN_SCRIPT.search(bare) and not listing:
        return refused
    return None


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
        if len(shell_to_check(command)) > SHELL_LIMIT:
            return "a command too long for the guard to judge"
        if event.get("agent_type") == LEGAL_REVIEWER:
            refused = check_legal_shell(command, project)
            if refused:
                return refused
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
