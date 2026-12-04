"""Turn ingested records into LangChain Documents ready for embedding."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Iterator

from langchain_core.documents import Document

CHUNK_CHARS = 1200
CHUNK_OVERLAP = 150


def chunk_text(text: str, size: int = CHUNK_CHARS, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split on paragraph boundaries where possible, with a small overlap."""
    text = text.strip()
    if len(text) <= size:
        return [text] if text else []
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = text.rfind("\n", start + size // 2, end)
            if cut == -1:
                cut = text.rfind(". ", start + size // 2, end)
            if cut != -1:
                end = cut + 1
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return [c for c in chunks if c]


def _entities(raw: str | None) -> tuple[list[str], list[str]]:
    """Distinct (drugs, events) from the NER output stored on a record."""
    drugs: list[str] = []
    events: list[str] = []
    try:
        ents = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return drugs, events
    for e in ents:
        name = (e.get("normalized") or e.get("text") or "").strip().lower()
        if not name:
            continue
        if e.get("type") == "DRUG" and name not in drugs:
            drugs.append(name)
        elif e.get("type") in {"SYMPTOM", "ADR_EVENT"} and name not in events:
            events.append(name)
    return drugs, events


def _rows(db_path: Path) -> Iterator[sqlite3.Row]:
    # Read-only: indexing must never be able to modify the record store.
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        yield from conn.execute(
            """SELECT r.id, r.url, r.posted_at, r.text_redacted, r.entities_json,
                      COALESCE(s.connector, 'unknown') AS connector
                 FROM records r LEFT JOIN sources s ON s.id = r.source_id
                ORDER BY r.id"""
        )
    finally:
        conn.close()


def load_documents(db_path: str | Path, *, min_chars: int = 40) -> list[Document]:
    """One Document per chunk of each record's PII-redacted text.

    Metadata values are scalars (Chroma requirement). ``drugs`` and ``events``
    are comma-joined; ``record_id`` links every answer back to its source row.
    """
    docs: list[Document] = []
    for row in _rows(Path(db_path)):
        text = (row["text_redacted"] or "").strip()
        if len(text) < min_chars:
            continue
        drugs, events = _entities(row["entities_json"])
        pieces = chunk_text(text)
        for i, piece in enumerate(pieces):
            docs.append(Document(
                page_content=piece,
                metadata={
                    "record_id": int(row["id"]),
                    "chunk": i,
                    "source": row["connector"],
                    "url": row["url"] or "",
                    "posted_at": row["posted_at"] or "",
                    "drugs": ",".join(drugs),
                    "events": ",".join(events),
                },
            ))
    return docs
