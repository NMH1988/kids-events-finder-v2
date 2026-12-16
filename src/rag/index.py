"""Builds and opens the embedded Chroma index of the knowledge base.

Chroma runs embedded in the app's process only (never as a server), and vectors always come from
the embeddings client passed in (OpenRouter, or a fake in tests), never from Chroma's own
embedding functions. The index directory counts as code: chromadb 1.5.9 builds an embedding
function from a collection's stored configuration on some calls, so an index that names one is
refused (T2.6).
"""

import logging
from pathlib import Path
from typing import Any

import chromadb
from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings

from src import config
from src.knowledge import Place, load_places

logger = logging.getLogger(__name__)

_MODEL_KEY = "embedding_model"
# The markers chromadb stores when a collection has no embedding function of its own.
_NO_EMBEDDING_FUNCTION = (None, {"type": "legacy"}, {"type": "unknown"})


def _client(persist_dir: Path) -> chromadb.ClientAPI:
    """Return the embedded Chroma client for a directory, with telemetry off."""
    persist_dir.mkdir(parents=True, exist_ok=True)
    # Named explicitly, so an environment variable or .env file that names another API cannot
    # turn the client into an HTTP client of a Chroma server (T2.6).
    settings = chromadb.Settings(
        anonymized_telemetry=False, chroma_api_impl="chromadb.api.rust.RustBindingsAPI"
    )
    return chromadb.PersistentClient(path=str(persist_dir), settings=settings)


def stored_embedding_functions(stored: Any) -> list[Any]:
    """Return every embedding function a stored collection configuration or schema names."""
    found = []
    if isinstance(stored, dict):
        for key, value in stored.items():
            if "embedding_function" in str(key) and value not in _NO_EMBEDDING_FUNCTION:
                found.append(value)
            else:
                found += stored_embedding_functions(value)
    elif isinstance(stored, list):
        for value in stored:
            found += stored_embedding_functions(value)
    return found


def build_index(
    embeddings: Embeddings,
    places: tuple[Place, ...] | None = None,
    persist_dir: Path = config.CHROMA_DIR,
    model_name: str = config.EMBEDDING_MODEL,
) -> int:
    """Embed every place and write a fresh collection; return the number of documents."""
    places = places if places is not None else load_places()
    client = _client(persist_dir)
    if config.CHROMA_COLLECTION in [c.name for c in client.list_collections()]:
        client.delete_collection(config.CHROMA_COLLECTION)
    client.create_collection(
        config.CHROMA_COLLECTION,
        embedding_function=None,
        metadata={_MODEL_KEY: model_name, "hnsw:space": "cosine"},
    )
    store = Chroma(
        collection_name=config.CHROMA_COLLECTION, embedding_function=embeddings, client=client
    )
    docs = [p.to_document() for p in places]
    store.add_documents(docs, ids=[d.id for d in docs])
    return len(docs)


def open_index(embeddings: Embeddings, persist_dir: Path = config.CHROMA_DIR) -> Chroma | None:
    """Open the existing index; None when it is not built or names an embedding function."""
    if not persist_dir.exists():
        return None
    client = _client(persist_dir)
    if config.CHROMA_COLLECTION not in [c.name for c in client.list_collections()]:
        return None
    store = Chroma(
        collection_name=config.CHROMA_COLLECTION, embedding_function=embeddings, client=client
    )
    # Check the raw stored JSON of the very collection the store uses (no gap for a writer in
    # between); nothing has been built from it so far.
    model = store._collection.get_model()
    if stored_embedding_functions([model.configuration_json, model.serialized_schema]):
        logger.warning("chroma_index_refused")
        return None
    return store
