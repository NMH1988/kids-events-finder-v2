"""langgraph-sdk stays on its last orjson release, without meteorjson (T2.4)."""

import importlib
import re
import sys
import tokenize
import tomllib
import unicodedata
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = ROOT / "pyproject.toml"
SDK_PIN = "langgraph-sdk==0.4.15"
PIN_COMMENT_WORDS = ("transitive", "langgraph", "orjson", "meteorjson", "temporary", "T2.4")
SHIM_FILES = {"sitecustomize.py", "usercustomize.py"}
SKIPPED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "env",
    ".claude",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".streamlit",
    ".caddy",
    "chroma",
    "data",
}
LANGGRAPH_MODULES = ["langgraph.graph", "langgraph.runtime", "src.agent.graph"]


def requirement_name(requirement: str) -> str:
    """Return the normalised package name at the start of a requirement string."""
    match = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", requirement)
    return re.sub(r"[-_.]+", "-", match[1]).lower() if match else ""


def repo_entries() -> list[Path]:
    """Return every file and folder of the repository in one walk, pruning envs, caches and data."""
    entries = []
    for folder, dirnames, filenames in ROOT.walk():
        dirnames[:] = [
            name
            for name in dirnames
            if name not in SKIPPED_DIRS and not (folder / name / "pyvenv.cfg").exists()
        ]
        entries += [folder / name for name in dirnames + filenames]
    return entries


def source_text(path: Path) -> str:
    """Return a Python file's text as Python decodes it (coding cookie, NFKC), in lower case."""
    try:
        with tokenize.open(path) as handle:
            text = handle.read()
    except SyntaxError, UnicodeDecodeError, LookupError:
        text = path.read_text(encoding="utf-8", errors="replace")
    return unicodedata.normalize("NFKC", text).lower()


def declared_requirements() -> list[str]:
    """Return every requirement in pyproject.toml: project, optional, dependency groups, build."""
    toml = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    project = toml["project"]
    groups = [
        *project.get("optional-dependencies", {}).values(),
        *toml.get("dependency-groups", {}).values(),
        toml.get("build-system", {}).get("requires", []),
    ]
    named = [req for group in groups for req in group if isinstance(req, str)]
    return list(project["dependencies"]) + named


def test_langgraph_sdk_is_pinned_to_the_orjson_release():
    """pyproject.toml pins langgraph-sdk 0.4.15 with a comment naming T2.4 and its end date."""
    dependencies = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]["dependencies"]
    assert SDK_PIN in dependencies
    lines = PYPROJECT.read_text(encoding="utf-8").splitlines()
    pin_line = next(i for i, line in enumerate(lines) if SDK_PIN in line)
    comment = lines[pin_line - 1].strip()
    assert comment.startswith("#")
    for words in (*PIN_COMMENT_WORDS, "2027-05-31"):
        assert words.lower() in comment.lower()


def test_installed_langgraph_sdk_needs_orjson_not_meteorjson():
    """The installed langgraph-sdk is the pinned version and requires orjson, not meteorjson."""
    assert metadata.version("langgraph-sdk") == SDK_PIN.split("==")[1]
    names = {requirement_name(req) for req in metadata.requires("langgraph-sdk") or []}
    assert "orjson" in names
    assert "meteorjson" not in names


def test_no_meteorjson_distribution_or_declared_dependency():
    """No meteorjson package (meteorjson-orjson included) is declared or installed."""
    assert not [r for r in declared_requirements() if requirement_name(r).startswith("meteorjson")]
    installed = {
        requirement_name(dist.metadata.get("Name", "")) for dist in metadata.distributions()
    }
    assert not [name for name in installed if name.startswith("meteorjson")]


def test_meteorjson_is_never_loaded():
    """Importing langgraph and our graph loads the orjson package and no meteorjson module."""
    for name in LANGGRAPH_MODULES:
        importlib.import_module(name)
    assert not [name for name in sys.modules if name.split(".")[0] == "meteorjson"]
    orjson = sys.modules.get("orjson")
    assert orjson is not None
    assert "meteorjson" not in (orjson.__file__ or "").lower()
    assert metadata.packages_distributions().get("orjson") == ["orjson"]


def test_no_meteorjson_import_or_shim():
    """No Python file names meteorjson, and no shim, stub or .pth file maps JSON modules."""
    entries = repo_entries()
    this_file = Path(__file__).resolve()
    for path in entries:
        if path.suffix == ".py" and path.is_file() and path.resolve() != this_file:
            assert "meteorjson" not in source_text(path), path.relative_to(ROOT)
    assert not [p for p in entries if p.name in SHIM_FILES or p.suffix == ".pth"]
    assert not [p for p in entries if p.name.lower().startswith("meteorjson")]
