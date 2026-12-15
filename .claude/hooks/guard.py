"""PreToolUse hook: refuse never-open paths, key dumps, PR checkouts and off-list fetches (T1.7).

Claude Code runs this file with `python -I -S` before every Read, Edit, Write, MultiEdit,
NotebookEdit, Grep, Glob, Bash, PowerShell and WebFetch call in this repository, for the main
session and for every agent. It reads the call as JSON on stdin and exits 2 to refuse it (the
reason on stderr) or 0 to let it run. Standard library only. For the file tools the deny rules in
`.claude/settings.json` and this hook are the block (it adds sibling checkouts, path forms and
searches); for the shell this hook is only a tripwire, and for the legal reviewer it adds the URL
allowlist.
"""

from __future__ import annotations

import json
import os
import posixpath
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

REFUSED = 2
ALLOWED = 0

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
_GIT = r"\bgit(?:\s+-[a-z]\s+\S+|\s+--\S+)*\s+"
LEGAL_SHELL_NETWORK = re.compile(
    r"(?:^|[;&|(`\n]|\$\()\s*(?:[^\s;&|]*/)?(?:curl|wget|iwr|irm|invoke-webrequest"
    r"|invoke-restmethod|start-bitstransfer|certutil|bitsadmin|nc|ncat|netcat|telnet|ssh|scp|sftp"
    r"|ftp|rsync|socat|nslookup|dig)(?:\.exe)?\b"
    r"|(?:^|[;&|(`\n]|\$\()\s*(?:[^\s;&|]*/)?(?:python3?|py|node|deno|perl|ruby|php|powershell"
    r"|pwsh|cmd)(?:\.exe)?(?:\s+-[^\s]+)*\s+[-/](?:c|e|command|encodedcommand|ec)\b"
    r"|\bgh\s+(?:gist|api|release|repo|secret|variable|workflow|run|browse)\b"
    r"|\bgh\b[^;&|\n]*\s(?:-r|--repo)(?:[\s=]|$)"
    r"|" + _GIT + r"(?:push|pull|remote|clone|ls-remote|submodule|archive\s+--remote)\b"
    r"|" + _GIT + r"fetch\b(?!\s+origin\s+pull/\d+/head\s*(?:$|[;&|)\n]))"
    r"|-m\s+http\.server"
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
    (re.compile(r"\bgh\s+auth\s+(?:token|status)\b"), "printing a token"),
    (re.compile(r"--show-token\b"), "printing a token"),
    (re.compile(r"\bgit\s+credential\b"), "printing a token"),
]
PR_CHECKOUTS = [
    (re.compile(r"\bgh\s+(?:pr\s+checkout|co)\b"), "checking out a PR"),
    (re.compile(r"\bpull/[^\s:]+:"), "checking out a PR"),
    (
        re.compile(
            _GIT + r"(?:checkout|switch|worktree\s+add|reset|merge|rebase|cherry-pick|pull|branch"
            r"|tag|restore|read-tree)\b[^;&|\n]*(?:fetch_head|\bpull/)"
        ),
        "checking out a PR",
    ),
]
# Text sent on stdin through a quoted heredoc to a command that only stores it (a PR comment,
# a PR or issue body, a commit message) is data, not a command: only its first line is judged.
_WORD = r"(?:[^\s<>;&|`$()'\"#\\]|'[^'\n]*'|\"[^\"\n`$\\]*\")"
DATA_SINK = re.compile(
    r"(?:cd\s+(?:'[^'\n]*'|\"[^\"\n`$\\]*\"|[A-Za-z0-9._/~:-]+)\s*&&\s*)?"
    r"(?:gh\s+(?:pr|issue)\s+(?:comment|create|edit)|git\s+commit)"
    r"(?:\s+" + _WORD + r"+)*?"
    r"\s+(?:--body-file|-F|--file)[ =]-\s*<<(-?)'([A-Za-z0-9_]+)'\s*",
)
# git check-ignore only reports whether a path is ignored; it never reads the file.
CHECK_IGNORE = re.compile(
    r"git[ \t]+check-ignore(?:[ \t]+-{1,2}[a-z-]+)*(?:[ \t]+[A-Za-z0-9._/~-]+)+"
)
_PATH_ERRORS = (OSError, ValueError)
# A shell command that names the settings or this hook and could change them.
GUARD_FILES = re.compile(r"\.claude/(?:settings[^/\s'\"]*\.json|hooks)")
WRITES = re.compile(
    r"(?<![-=])>|\b(?:sed|perl)\b[^;&|\n]*\s-[a-z]*i"
    r"|" + _START + r"(?:tee|cp|copy|mv|move|rm|del|erase|ren|rename|truncate|ln|mklink|chmod"
    r"|attrib|icacls|set-content|sc|out-file|add-content|ac|new-item|ni|remove-item|ri|move-item"
    r"|mi|copy-item|cpi|rename-item|rni|clear-content|clc|python|python3|py|node|powershell|pwsh"
    r"|bash|sh|cmd)\b"
    r"|" + _GIT + r"(?:checkout|restore|reset|rm|mv|apply|am|stash|switch|merge|pull|rebase)\b"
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
    """Tell whether a resolved path is Claude Code's settings or this hook, in any checkout."""
    for i, part in enumerate(parts[:-1]):
        following = parts[i + 1]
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


def _fold(text: str) -> str:
    """Lower-case a command or pattern and turn backslashes into slashes."""
    return text.lower().replace("\\", "/")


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
        return "a change to the Claude Code settings or the guard hook"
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
    folded = _fold(str(pattern))
    label = _named(folded, NAMED_PATHS) or _named(folded, GLOB_EXTRA)
    if label:
        return f"never-open path ({label})"
    if PARENT.search(folded):
        return "a search outside the project folder"
    prefix = ""
    if _is_absolute(folded) or folded.startswith("~"):
        problem = path_problem(folded)
        if problem:
            return problem
        fixed = GLOB_CHARS.split(folded, maxsplit=1)[0]
        directory = fixed if fixed.endswith("/") else fixed.rsplit("/", 1)[0] + "/"
        absolute = canonical(directory, cwd, home)
        if len(absolute) < len(project_parts) or absolute[: len(project_parts)] != project_parts:
            return "a search outside the project folder"
        if folded.startswith("~"):
            folded = _fold(home) + folded[1:]
        root = folded.split("/", 1)[0]
        prefix = (root + "/" if root else "/") + "/".join(project_parts[1 if root else 0 :]) + "/"
    basename_only = tool == "Grep" and "/" not in folded
    if parts[-1:] == ["data"] and not basename_only:
        folded = "data/" + folded
    return pattern_problem(folded, prefix, basename_only)


# Paths a search pattern is tried against; a wildcard may match a leading dot.
PROBES = (
    ".streamlit/secrets.toml",
    ".streamlit/x",
    ".env",
    ".env.local",
    "data/feedback/x",
    "data/eval_runs/x",
    "data/memory/x",
    "chroma/x",
)
KEY_NAMES = ("secrets.toml", ".env", ".env.local")


def _glob_regex(pattern: str) -> re.Pattern[str] | None:
    """Translate a glob into a regex whose wildcards also match a leading dot, or None."""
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
            end = pattern.find("}", i)
            if end < 0:
                return None
            options = pattern[i + 1 : end].split(",")
            out.append("(?:" + "|".join(re.escape(o) for o in options) + ")")
            i = end + 1
            continue
        else:
            out.append(re.escape(char))
        i += 1
    try:
        return re.compile("".join(out))
    except re.error:
        return None


def pattern_problem(folded: str, prefix: str = "", basename_only: bool = False) -> str | None:
    """Refuse a Grep glob or Glob pattern that matches a never-open path or uses short names."""
    if any(SHORT_NAME.search(segment) for segment in folded.split("/")):
        return "a short (8.3) file name"
    regex = _glob_regex(folded)
    if regex is None:
        return "a pattern that could reach a never-open path"
    if basename_only:
        candidates = [*KEY_NAMES, "x"]
    else:
        nested = [lead + probe for probe in PROBES for lead in ("", "x/", "x/y/")]
        candidates = [prefix + path for path in nested]
    if any(regex.fullmatch(candidate) for candidate in candidates):
        return "a pattern that could reach a never-open path"
    return None


def shell_to_check(command: str) -> str:
    """Return what the shell rules judge: the command, or only the first line of a data heredoc."""
    if "\n" not in command.strip() and CHECK_IGNORE.fullmatch(command.strip()):
        return ""
    lines = command.split("\n")
    head = DATA_SINK.fullmatch(lines[0].strip())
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
    if GUARD_FILES.search(folded) and WRITES.search(folded):
        return "a change to the Claude Code settings or the guard hook"
    label = _named(folded, NAMED_PATHS) or _named(folded, SHELL_CHROMA)
    if label:
        return f"never-open path ({label})"
    return _named(folded, KEY_DUMPS) or _named(folded, PR_CHECKOUTS)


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
        bare = re.sub(r"[\"'\\]", "", shell_to_check(command).lower())
        if event.get("agent_type") == LEGAL_REVIEWER and LEGAL_SHELL_NETWORK.search(bare):
            return "a network command the legal reviewer may not run"
        return check_shell(command)
    if tool == "WebFetch" and event.get("agent_type") == LEGAL_REVIEWER:
        return check_legal_fetch(str(tool_input.get("url") or ""))
    return None


def project_dir() -> str:
    """Return the project folder Claude Code started in, or the checkout this file lives in."""
    return os.environ.get("CLAUDE_PROJECT_DIR") or str(Path(__file__).resolve().parents[2])


def main() -> int:
    """Read one PreToolUse call from stdin and exit 2 to refuse it, 0 to allow it."""
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        reason = check(event, project_dir(), str(Path.home()))
    except Exception:  # fail closed: a call the hook cannot judge does not run
        reason = "a call this hook cannot read"
    if reason:
        print(f"Refused by the T1.7 guard: {reason}. See docs/tickets/T1.7.md.", file=sys.stderr)
        return REFUSED
    return ALLOWED


if __name__ == "__main__":
    sys.exit(main())
