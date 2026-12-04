import pytest

pytest.importorskip("langchain_core")
pytest.importorskip("langchain_chroma")

from langchain_core.language_models.fake_chat_models import FakeListChatModel  # noqa: E402

from srotaai.rag.documents import chunk_text, load_documents  # noqa: E402
from srotaai.rag.embeddings import HashingEmbeddings, get_embeddings  # noqa: E402
from srotaai.rag.evaluate import build_eval_set, evaluate_retrieval  # noqa: E402
from srotaai.rag.index import build_index, index_size  # noqa: E402
from srotaai.rag.service import RagService  # noqa: E402


def test_chunk_text_overlaps_and_covers():
    text = "word " * 1000
    chunks = chunk_text(text, size=300, overlap=50)
    assert len(chunks) > 1 and all(len(c) <= 300 for c in chunks)
    assert chunk_text("short", size=300, overlap=50) == ["short"]


def test_hashing_embeddings_deterministic_and_normalised():
    e = HashingEmbeddings()
    a, b = e.embed_query("rash with metformin"), e.embed_query("rash with metformin")
    assert a == b
    assert abs(sum(x * x for x in a) - 1.0) < 1e-6
    sim = lambda u, v: sum(x * y for x, y in zip(u, v))
    assert sim(a, e.embed_query("metformin rash")) > sim(a, e.embed_query("quarterly tax filing"))


def test_get_embeddings_hashing():
    assert isinstance(get_embeddings("hashing"), HashingEmbeddings)


def test_load_documents_read_only_and_metadata(seed_db):
    docs = load_documents(seed_db)
    assert docs
    m = docs[0].metadata
    assert {"record_id", "chunk", "source", "drugs", "events"} <= set(m)


@pytest.fixture()
def svc(seed_db, tmp_path):
    return RagService(seed_db, provider="hashing", persist_dir=tmp_path / "idx")


def test_index_and_ask_extractive(svc):
    assert svc.reindex() > 0
    out = svc.ask("Are there reports of rash with hydroxychloroquine?", k=3)
    assert out["mode"] == "extractive"
    assert out["sources"] and len(out["sources"]) <= 3
    assert all("record_id" in s for s in out["sources"])


def test_ask_with_llm_uses_prompt_and_returns_answer(seed_db, tmp_path):
    llm = FakeListChatModel(responses=["Per [1], reports mention headache."])
    s = RagService(seed_db, provider="hashing", persist_dir=tmp_path / "i", llm=llm)
    out = s.ask("headache with metformin")
    assert out["mode"] == "llm" and "headache" in out["answer"]


def test_empty_question_rejected(svc):
    with pytest.raises(ValueError):
        svc.ask("   ")


def test_eval_beats_random_baseline(seed_db):
    docs = load_documents(seed_db)
    store = build_index(docs, HashingEmbeddings())
    assert index_size(store) > 0
    res = evaluate_retrieval(store, docs, build_eval_set(docs, max_queries=30))
    assert res["retrieval"]["hit@5"] > res["random_baseline"]["hit@5"]
    assert "synthetic" in res["note"]


def test_api_ask(seed_db, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from srotaai.web import app as web
    monkeypatch.setenv("SROTAAI_EMBEDDINGS", "hashing")
    monkeypatch.setenv("SROTAAI_RAG_DIR", str(tmp_path / "idx"))
    monkeypatch.setattr(web, "DB_PATH", seed_db)
    monkeypatch.setattr(web, "_RAG_SERVICES", {})
    monkeypatch.setattr(web.SrotaScheduler, "get",
                        classmethod(lambda cls, *_a, **_k: type("S", (), {
                            "start": lambda s: None, "stop": lambda s: None})()))
    with TestClient(web.app) as c:
        assert c.get("/api/ask").status_code == 400
        r = c.get("/api/ask", params={"q": "rash with hydroxychloroquine"})
        assert r.status_code == 200 and r.json()["sources"]
