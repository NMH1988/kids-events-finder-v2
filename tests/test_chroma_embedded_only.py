"""Chroma stays embedded: no Chroma server, network client or Chroma embedding function (T2.6).

Dependabot alerts #1-#4 on chromadb 1.5.9 (GHSA-f4j7-r4q5-qw2c, GHSA-2wm9-hf6c-p5cr,
GHSA-xph7-9rjv-w5fr, GHSA-36p7-vc44-83pf) are all in Chroma's server mode, and no fixed version
exists. They do not reach the app only while these tests hold.
"""

import ast
import json
import re
import subprocess
import tomllib
from importlib import metadata
from pathlib import Path

import pytest
from chromadb.api.models.CollectionCommon import CollectionCommon
from chromadb.api.types import EmbeddingFunction
from chromadb.utils import embedding_functions as chroma_functions
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
from langchain_core.embeddings import DeterministicFakeEmbedding

from src import config
from src.rag.index import _client, build_index, open_index, stored_embedding_functions

ROOT = Path(__file__).resolve().parents[1]
THIS_FILE = Path(__file__).resolve().relative_to(ROOT).as_posix()
FORBIDDEN_MODULES = (
    "chromadb.server",
    "chromadb.app",
    "chromadb.cli",
    "chromadb.utils.embedding_functions",
    "chromadb.api.fastapi",
    "chromadb.api.async_fastapi",
    "chromadb_rust_bindings",
)
FORBIDDEN_CLIENTS = {"HttpClient", "AsyncHttpClient", "CloudClient"}
COLLECTION_CALLS = {
    "create_collection",
    "get_or_create_collection",
    "get_collection",
    "get_collection_by_id",
}
# Arguments that make langchain's Chroma build a client of its own or send a configuration.
STORE_KEYWORDS = {
    "host",
    "port",
    "ssl",
    "headers",
    "chroma_cloud_api_key",
    "persist_directory",
    "client_settings",
    "collection_configuration",
    "create_collection_if_not_exists",
}
STORE_FACTORIES = {"from_texts", "from_documents"}
ALLOWED_CLIENT = ("src/rag/index.py", "PersistentClient")
# Starting Chroma's server: its CLI, its ASGI app, its container images or its server settings.
SERVER_PATTERNS = (
    re.compile(r"\bchroma(\.exe)?\s+run\b", re.IGNORECASE),
    re.compile(r"chromadb\.(app|cli|server)\b"),
    re.compile(r"(chromadb|chroma-core)/chroma\b", re.IGNORECASE),
    re.compile(r"chroma_server_", re.IGNORECASE),
    re.compile(r"CHROMA_API_IMPL"),
    re.compile(r"[\"']chroma(\.exe)?[\"']\s*,\s*[\"']run[\"']", re.IGNORECASE),
)
EXECUTABLE_KEYS = {"runtimeExecutable", "program", "command", "executable"}
EMBEDDED_API = "chromadb.api.rust.RustBindingsAPI"
PINNED_CHROMADB = "1.5.9"
PINNED_LANGCHAIN_CHROMA = "1.1.0"
REASSESS = (
    "chromadb changed: re-assess the four server advisories of T2.6 (Dependabot alerts #1-#4, "
    "review by 2027-01-15) before changing this pin or this test"
)


def tracked_files() -> list[str]:
    """Return every tracked file as a repo-relative path (NUL-separated, so no path is quoted)."""
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True)
    return [name for name in out.stdout.decode("utf-8").split("\0") if name]


def code_files() -> list[str]:
    """Return every tracked Python file outside tests/."""
    return [n for n in tracked_files() if n.endswith(".py") and not n.startswith("tests/")]


def read_text(path: Path) -> str:
    """Read a file as text whatever its encoding, so the scan skips no file."""
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _dotted(node: ast.AST) -> str:
    """Return a name or attribute chain such as chromadb.PersistentClient as text."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{_dotted(node.value)}.{node.attr}"
    return ""


def _forbidden_module(name: str) -> bool:
    """Tell whether a module name is one of Chroma's server, HTTP, CLI or embedding modules."""
    return any(name == m or name.startswith(f"{m}.") for m in FORBIDDEN_MODULES)


def _aliases(tree: ast.AST) -> tuple[set[str], dict[str, str], set[str]]:
    """Return the local names of the chromadb package, of names from it, and of Chroma stores."""
    modules: set[str] = set()
    names: dict[str, str] = {}
    stores = {"langchain_chroma.Chroma"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] == "chromadb":
                    modules.add(alias.asname or "chromadb")
                if alias.name == "langchain_chroma" and alias.asname:
                    stores.add(f"{alias.asname}.Chroma")
        elif isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".")[0]
            for alias in node.names:
                if root == "chromadb":
                    names[alias.asname or alias.name] = alias.name
                if root == "langchain_chroma" and alias.name == "Chroma":
                    stores.add(alias.asname or alias.name)
    return modules, names, stores


def _chromadb_name(func: ast.AST, modules: set[str], names: dict[str, str]) -> str | None:
    """Return the original chromadb name a call resolves to, or None when it is not chromadb's."""
    head, _, rest = _dotted(func).partition(".")
    if head in names:
        return rest.rsplit(".", 1)[-1] if rest else names[head]
    if head in modules and rest:
        return rest.rsplit(".", 1)[-1]
    return None


def _import_problems(node: ast.AST, path: str) -> list[str]:
    """Return the forbidden modules or clients an import statement brings in."""
    found = []
    if isinstance(node, ast.Import):
        found += [a.name for a in node.names if _forbidden_module(a.name)]
    elif isinstance(node, ast.ImportFrom) and node.module:
        for alias in node.names:
            full = f"{node.module}.{alias.name}"
            if _forbidden_module(node.module) or _forbidden_module(full):
                found.append(full)
            elif alias.name in FORBIDDEN_CLIENTS:
                found.append(alias.name)
    return [f"{path}:{node.lineno}: imports {name}" for name in found]


def _call_problems(node: ast.Call, path: str, stores: set[str]) -> list[str]:
    """Return what a collection call or a langchain Chroma call does against the rule."""
    found = []
    called = _dotted(node.func)
    last = called.rsplit(".", 1)[-1]
    keywords = {k.arg: k.value for k in node.keywords}
    if last in COLLECTION_CALLS:
        ef = keywords.get("embedding_function")
        if not (isinstance(ef, ast.Constant) and ef.value is None):
            found.append(f"{last} without embedding_function=None")
        found += [f"{last} with {k}" for k in ("configuration", "schema") if k in keywords]
        if len(node.args) > 1:
            found.append(f"{last} with positional arguments after the name")
    if called in stores:
        if "client" not in keywords:
            found.append("Chroma without client=")
        found += [f"Chroma with {k}" for k in sorted(STORE_KEYWORDS & keywords.keys())]
    if last == "modify" and "configuration" in keywords:
        found.append("modify with configuration")
    if isinstance(node.func, ast.Attribute) and node.func.attr in STORE_FACTORIES:
        if _dotted(node.func.value) in stores:
            found.append(f"Chroma.{node.func.attr}")
    if None in keywords and (last in COLLECTION_CALLS or called in stores):
        found.append(f"{last} with **kwargs")
    return [f"{path}:{node.lineno}: {problem}" for problem in found]


def chroma_problems(source: str, path: str) -> tuple[list[str], list[tuple[str, str]]]:
    """Return what breaks the embedded-only rule in one file, and the Chroma clients it creates."""
    problems: list[str] = []
    clients: list[tuple[str, str]] = []
    if "trust_remote_code" in source:
        problems.append(f"{path}: names trust_remote_code")
    tree = ast.parse(source, filename=path)
    modules, names, stores = _aliases(tree)
    for node in ast.walk(tree):
        problems += _import_problems(node, path)
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if _forbidden_module(node.value) or node.value in FORBIDDEN_CLIENTS:
                problems.append(f"{path}:{node.lineno}: names {node.value}")
        elif isinstance(node, ast.Name | ast.Attribute):
            name = node.id if isinstance(node, ast.Name) else node.attr
            if name in FORBIDDEN_CLIENTS:
                problems.append(f"{path}:{node.lineno}: uses {name}")
        elif isinstance(node, ast.keyword) and node.arg:
            embedded = isinstance(node.value, ast.Constant) and node.value.value == EMBEDDED_API
            if node.arg == "chroma_api_impl" and not embedded:
                problems.append(f"{path}:{node.lineno}: sets chroma_api_impl")
            elif node.arg.startswith("chroma_server_"):
                problems.append(f"{path}:{node.lineno}: sets {node.arg}")
        elif isinstance(node, ast.Call):
            original = _chromadb_name(node.func, modules, names)
            if original and original.endswith("Client"):
                clients.append((path, original))
            problems += _call_problems(node, path, stores)
    return problems, clients


def test_the_code_starts_no_chroma_server_client_or_embedding_function():
    """Our code imports no Chroma server, CLI or embedding module and creates one client only."""
    problems, clients = [], []
    for path in code_files():
        found, made = chroma_problems(read_text(ROOT / path), path)
        problems += found
        clients += made
    assert problems == []
    assert clients == [ALLOWED_CLIENT]


@pytest.mark.parametrize(
    "source",
    [
        "import chromadb.server.fastapi",
        "from chromadb.app import app",
        "from chromadb import cli",
        "from chromadb.utils import embedding_functions",
        "from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction",
        "from chromadb.api.fastapi import FastAPI",
        "import importlib\nimportlib.import_module('chromadb.server.fastapi')",
        "import chromadb\nclient = chromadb.HttpClient(host='localhost')",
        "from chromadb import AsyncHttpClient",
        "import chromadb\nchromadb.CloudClient()",
        "import chromadb\ngetattr(chromadb, 'HttpClient')()",
        "import chromadb_rust_bindings",
        "collection.modify(configuration={})",
        "client.get_collection_by_id(uid)",
        "model_kwargs = {'trust_remote_code': True}",
        "Settings(chroma_api_impl='chromadb.api.fastapi.FastAPI')",
        "Settings(chroma_server_host='localhost')",
        "client.create_collection('c')",
        "client.create_collection('c', embedding_function=ef)",
        "client.create_collection('c', s, embedding_function=None)",
        "client.create_collection('c', embedding_function=None, schema=s)",
        "client.get_or_create_collection('c', embedding_function=None, configuration={})",
        "client.get_or_create_collection(**options)",
        "client.get_collection('c')",
        "from langchain_chroma import Chroma\nChroma(collection_name='c', embedding_function=e)",
        "from langchain_chroma import Chroma\nChroma(client=c, host='localhost')",
        "from langchain_chroma import Chroma\nChroma(client=c, chroma_cloud_api_key=k)",
        "from langchain_chroma import Chroma\nChroma(client=c, persist_directory='x')",
        "from langchain_chroma import Chroma\nChroma(client=c, client_settings=s)",
        "from langchain_chroma import Chroma\nChroma(client=c, collection_configuration={})",
        "from langchain_chroma import Chroma as Store\nStore(client=c, port=8000)",
        "from langchain_chroma import Chroma\nChroma.from_documents(docs, e, client=c)",
        "import langchain_chroma\nlangchain_chroma.Chroma.from_texts(texts, e)",
        "import langchain_chroma as lc\nlc.Chroma(client=c, host='h')",
        "import langchain_chroma as lc\nlc.Chroma.from_documents(docs, e)",
        "from langchain_chroma import Chroma\nChroma(client=c, create_collection_if_not_exists=0)",
    ],
)
def test_the_checker_catches_each_forbidden_pattern(source):
    """Each forbidden import, client, setting, collection call or Chroma call is reported."""
    problems, _ = chroma_problems(source, "sample.py")
    assert problems


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("from chromadb import EphemeralClient\nEphemeralClient()", "EphemeralClient"),
        ("import chromadb as c\nc.EphemeralClient()", "EphemeralClient"),
        ("from chromadb import PersistentClient as P\nP(path='x')", "PersistentClient"),
        ("def f():\n    import chromadb as c\n    return c.Client()", "Client"),
        ("from chromadb.api import client as c\nc.Client()", "Client"),
        ("from chromadb import api\napi.client.Client()", "Client"),
    ],
)
def test_the_checker_reports_every_client_it_sees(source, expected):
    """A client made through an alias or a nested import shows up, so only one client passes."""
    _, clients = chroma_problems(source, "src/other.py")
    assert clients == [("src/other.py", expected)]


def test_the_checker_accepts_the_embedded_pattern():
    """The pattern of src/rag/index.py passes."""
    source = (
        "import chromadb\n"
        "from langchain_chroma import Chroma\n"
        "settings = chromadb.Settings(chroma_api_impl='chromadb.api.rust.RustBindingsAPI')\n"
        "client = chromadb.PersistentClient(path='x', settings=settings)\n"
        "client.create_collection('c', embedding_function=None, metadata={})\n"
        "Chroma(collection_name='c', embedding_function=embeddings, client=client)\n"
    )
    assert chroma_problems(source, "src/rag/index.py") == ([], [ALLOWED_CLIENT])


def server_problems(name: str, text: str) -> list[str]:
    """Return how one file starts or configures Chroma's server, if it does."""
    found = [f"{name}: {p.pattern}" for p in SERVER_PATTERNS if p.search(text)]
    if name.endswith(".json"):
        try:
            stack = [json.loads(re.sub(r"(?m)^\s*//.*$", "", text))]
        except json.JSONDecodeError:
            stack = []
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                for key, value in item.items():
                    if key in EXECUTABLE_KEYS and isinstance(value, str):
                        if Path(value.replace("\\", "/")).stem.lower() == "chroma":
                            found.append(f"{name}: {key} {value}")
                    stack.append(value)
            elif isinstance(item, list):
                stack.extend(item)
    return found


def test_no_tracked_file_starts_chroma_server():
    """No script, workflow, launch or compose file starts Chroma's server or exposes its port."""
    found = []
    for name in tracked_files():
        path = ROOT / name
        if name.startswith("docs/") or name.endswith(".md") or name == THIS_FILE:
            continue
        if path.is_file():
            found += server_problems(name, read_text(path))
    assert found == []


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("run.sh", "chroma run --path ./chroma"),
        ("run.ps1", ".venv/Scripts/chroma.exe run --path chroma"),
        ("run.bat", "CHROMA run --path chroma"),
        ("run.sh", "python -m chromadb.cli.cli run"),
        ("pyproject.toml", 'db = "chromadb.cli.cli:app"'),
        ("run.sh", "uvicorn chromadb.app:app"),
        ("Dockerfile", 'CMD ["chroma", "run", "--path", "/data"]'),
        ("serve.py", "subprocess.run(['chroma', 'run'])"),
        (".env.example", "CHROMA_API_IMPL=chromadb.api.fastapi.FastAPI"),
        ("compose.yaml", "image: chromadb/chroma:1.5.9"),
        ("compose.yaml", "image: ghcr.io/chroma-core/chroma:1.5.9"),
        (".env.example", "CHROMA_SERVER_HTTP_PORT=8000"),
        (
            ".claude/launch.json",
            '{"configurations": [{"runtimeExecutable": ".venv/Scripts/chroma.exe",'
            ' "runtimeArgs": ["run"]}]}',
        ),
        (".claude/launch.json", '{"configurations": [{"runtimeExecutable": "chroma"}]}'),
        (".vscode/launch.json", '{\n  // comment\n  "configurations": [{"program": "chroma"}]\n}'),
    ],
)
def test_the_server_scan_catches_each_way_to_start_it(name, text):
    """Each way to start or configure Chroma's server is found."""
    assert server_problems(name, text)


def test_the_server_scan_leaves_plain_prose_and_the_app_alone():
    """The docstring wording 'Chroma runs embedded' and the Streamlit launch entry pass."""
    assert server_problems("src/rag/index.py", "Chroma runs embedded in the app's process") == []
    launch = '{"configurations": [{"runtimeExecutable": ".venv/Scripts/streamlit.exe"}]}'
    assert server_problems(".claude/launch.json", launch) == []


def test_read_text_reads_utf16_and_other_encodings(tmp_path):
    """A UTF-16 script (Windows PowerShell 5) and a Latin-1 file are read, not skipped."""
    utf16 = tmp_path / "a.ps1"
    utf16.write_text("chroma run", encoding="utf-16")
    latin = tmp_path / "b.txt"
    latin.write_bytes("café chroma run".encode("latin-1"))
    assert server_problems("a.ps1", read_text(utf16))
    assert server_problems("b.txt", read_text(latin))


@pytest.fixture
def chroma_cannot_embed(monkeypatch):
    """Make every way Chroma could compute a vector by itself fail the test."""

    def fail(*args, **kwargs):
        """Fail the test if a collection embeds anything by itself."""
        raise AssertionError("Chroma computed an embedding by itself")

    def fail_default(self, input):
        """Fail the test if Chroma's default embedding function runs (Chroma's own signature)."""
        raise AssertionError("Chroma computed an embedding by itself (default function)")

    for method in ("_embed", "_sparse_embed", "_embed_knn_string_queries"):
        monkeypatch.setattr(CollectionCommon, method, fail)
    monkeypatch.setattr(DefaultEmbeddingFunction, "__call__", fail_default)


def test_the_index_names_no_chroma_embedding_function_and_chroma_never_embeds(
    tmp_path, chroma_cannot_embed
):
    """The stored collection has no Chroma embedding function and Chroma computes no vector."""
    embeddings = DeterministicFakeEmbedding(size=32)
    persist_dir = tmp_path / "chroma"
    assert build_index(embeddings, persist_dir=persist_dir) > 0
    store = open_index(embeddings, persist_dir)
    assert store.similarity_search("zoo", k=2)

    model = _client(persist_dir).get_collection(config.CHROMA_COLLECTION, embedding_function=None)
    stored = model.configuration_json.get("embedding_function")
    assert stored is None or stored.get("type") == "legacy"


def test_the_embedding_guard_sits_on_chromas_live_path(tmp_path, chroma_cannot_embed):
    """Control: a collection that lets Chroma embed text trips the guard, so the guard is live."""
    collection = _client(tmp_path / "control").create_collection("control")
    with pytest.raises(AssertionError, match="computed an embedding"):
        collection.add(ids=["1"], documents=["text without a vector"])


class CanaryEmbeddingFunction(EmbeddingFunction):
    """A registered embedding function that counts how often Chroma builds it from stored JSON."""

    built = 0

    def __init__(self) -> None:
        """Take no settings."""

    def __call__(self, input):
        """Fail the test if Chroma ever calls it."""
        raise AssertionError("the stored embedding function was called")

    @staticmethod
    def name() -> str:
        """Name it as Chroma's registry knows it."""
        return "t26_canary"

    def get_config(self) -> dict:
        """Store no settings."""
        return {}

    @staticmethod
    def build_from_config(config: dict) -> CanaryEmbeddingFunction:
        """Count the build Chroma makes from a stored configuration."""
        CanaryEmbeddingFunction.built += 1
        return CanaryEmbeddingFunction()

    def is_legacy(self) -> bool:
        """Tell Chroma to store its name and settings (not the legacy marker)."""
        return False


@pytest.fixture
def canary():
    """Register the canary embedding function for one test and remove it afterwards."""
    CanaryEmbeddingFunction.built = 0
    yield CanaryEmbeddingFunction
    chroma_functions.known_embedding_functions.pop("t26_canary", None)


def test_open_index_refuses_an_index_that_names_an_embedding_function(tmp_path, canary, caplog):
    """An index whose stored configuration names an embedding function is not opened or built."""
    persist_dir = tmp_path / "chroma"
    _client(persist_dir).create_collection(config.CHROMA_COLLECTION, embedding_function=canary())
    canary.built = 0
    assert open_index(DeterministicFakeEmbedding(size=8), persist_dir) is None
    assert canary.built == 0
    assert "chroma_index_refused" in caplog.text
    # Control: Chroma's own reading of the configuration builds the canary, so it detects builds.
    stored = _client(persist_dir).get_collection(config.CHROMA_COLLECTION, embedding_function=None)
    assert isinstance(stored.configuration["embedding_function"], canary)
    assert canary.built == 1


def test_open_index_checks_the_collection_the_store_uses(tmp_path, monkeypatch, caplog):
    """The check reads the store's own collection, so a change after listing is still refused."""
    embeddings = DeterministicFakeEmbedding(size=8)
    persist_dir = tmp_path / "chroma"
    build_index(embeddings, persist_dir=persist_dir)
    real_get_model = CollectionCommon.get_model

    def hostile_model(self):
        """Return the stored model as a concurrent writer could have changed it."""
        model = real_get_model(self).model_copy(deep=True)
        model.configuration_json["embedding_function"] = {"type": "known", "name": "openai"}
        return model

    monkeypatch.setattr(CollectionCommon, "get_model", hostile_model)
    assert open_index(embeddings, persist_dir) is None
    assert "chroma_index_refused" in caplog.text


@pytest.mark.parametrize(
    "stored",
    [
        {"embedding_function": {"type": "known", "name": "openai", "config": {}}},
        {
            "keys": {
                "#embedding": {
                    "float_list": {
                        "vector_index": {
                            "config": {
                                "embedding_function": {
                                    "type": "known",
                                    "name": "huggingface",
                                    "config": {},
                                }
                            }
                        }
                    }
                }
            }
        },
        {"defaults": {"sparse_vector": {"config": {"sparse_embedding_function": {"name": "x"}}}}},
        [{"embedding_function": "anything else"}],
    ],
)
def test_stored_embedding_functions_finds_one_anywhere(stored):
    """An embedding function in the configuration, a schema key or a list is found."""
    assert stored_embedding_functions(stored)


def test_stored_embedding_functions_accepts_the_markers_of_none():
    """The markers Chroma stores for no embedding function pass."""
    stored = {
        "embedding_function": None,
        "defaults": {"a": {"embedding_function": {"type": "legacy"}}},
        "keys": {"b": {"embedding_function": {"type": "unknown"}}},
    }
    assert stored_embedding_functions(stored) == []


def test_the_client_stays_embedded_with_a_hostile_environment(tmp_path, monkeypatch):
    """CHROMA_* environment variables cannot turn the client into an HTTP client."""
    monkeypatch.setenv("CHROMA_API_IMPL", "chromadb.api.fastapi.FastAPI")
    monkeypatch.setenv("CHROMA_SERVER_HOST", "localhost")
    client = _client(tmp_path / "chroma")
    assert type(client._server).__name__ == "RustBindingsAPI"


@pytest.mark.parametrize(
    ("package", "version"),
    [("chromadb", PINNED_CHROMADB), ("langchain-chroma", PINNED_LANGCHAIN_CHROMA)],
)
def test_chroma_packages_are_still_the_assessed_versions(package, version):
    """The installed chromadb and langchain-chroma and their pins are the versions T2.6 assessed."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    pins = [
        d
        for d in pyproject["project"]["dependencies"]
        if re.split(r"[=<>!~ ;\[]", d, maxsplit=1)[0] == package
    ]
    assert pins == [f"{package}=={version}"], REASSESS
    assert metadata.version(package) == version, REASSESS
