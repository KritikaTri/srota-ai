"""Build and open the Chroma vector index."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from chromadb.config import Settings
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

COLLECTION = "srotaai_records"
_BATCH = 500


def _open(embeddings: Embeddings, persist_dir: str | Path | None, collection: str) -> Chroma:
    return Chroma(
        collection_name=collection,
        embedding_function=embeddings,
        persist_directory=str(persist_dir) if persist_dir else None,  # None = in-memory
        client_settings=Settings(anonymized_telemetry=False),
        collection_metadata={"hnsw:space": "cosine"},
    )


def build_index(docs: Iterable[Document], embeddings: Embeddings, *,
                persist_dir: str | Path | None = None,
                collection: str = COLLECTION) -> Chroma:
    """Create (or rebuild) the index. Safe to re-run: the collection is reset first."""
    store = _open(embeddings, persist_dir, collection)
    store.reset_collection()
    docs = list(docs)
    for i in range(0, len(docs), _BATCH):
        batch = docs[i:i + _BATCH]
        store.add_documents(
            batch,
            ids=[f"{d.metadata['record_id']}:{d.metadata['chunk']}" for d in batch],
        )
    return store


def open_index(embeddings: Embeddings, *, persist_dir: str | Path,
               collection: str = COLLECTION) -> Chroma:
    return _open(embeddings, persist_dir, collection)


def index_size(store: Chroma) -> int:
    return store._collection.count()  # noqa: SLF001 - no public count API
