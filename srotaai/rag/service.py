"""High-level entry point used by the CLI and the web API."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from langchain_core.language_models import BaseChatModel

from .chain import build_chain, get_llm
from .documents import load_documents
from .embeddings import get_embeddings
from .index import build_index, index_size, open_index

ROOT = Path(__file__).resolve().parent.parent.parent


def default_index_dir() -> Path:
    return Path(os.getenv("SROTAAI_RAG_DIR", str(ROOT / "data" / "rag_index")))


class RagService:
    def __init__(self, db_path: str | Path, *, provider: str | None = None,
                 persist_dir: str | Path | None = None, llm: BaseChatModel | None = None,
                 k: int = 5):
        self.db_path = Path(db_path)
        self.persist_dir = Path(persist_dir) if persist_dir else default_index_dir()
        self.embeddings = get_embeddings(provider)
        self.llm = llm if llm is not None else get_llm()
        self.k = k
        self._store = None

    def reindex(self) -> int:
        docs = load_documents(self.db_path)
        self._store = build_index(docs, self.embeddings, persist_dir=self.persist_dir)
        return index_size(self._store)

    @property
    def store(self):
        if self._store is None:
            store = open_index(self.embeddings, persist_dir=self.persist_dir)
            if index_size(store) == 0:
                self.reindex()
            else:
                self._store = store
        return self._store

    def ask(self, question: str, k: int | None = None) -> dict[str, Any]:
        question = (question or "").strip()
        if not question:
            raise ValueError("question must not be empty")
        retriever = self.store.as_retriever(search_kwargs={"k": k or self.k})
        out = build_chain(retriever, self.llm).invoke(question)
        seen: set[int] = set()
        sources = []
        for d in out["docs"]:
            rid = d.metadata["record_id"]
            if rid in seen:
                continue
            seen.add(rid)
            sources.append({
                "record_id": rid,
                "source": d.metadata.get("source"),
                "url": d.metadata.get("url") or None,
                "posted_at": d.metadata.get("posted_at") or None,
                "drugs": [x for x in d.metadata.get("drugs", "").split(",") if x],
                "events": [x for x in d.metadata.get("events", "").split(",") if x],
                "snippet": d.page_content[:300],
            })
        return {
            "question": question,
            "answer": out["answer"],
            "mode": "llm" if self.llm is not None else "extractive",
            "sources": sources,
        }
