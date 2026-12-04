"""CLI:  python -m srotaai.rag {index|ask|eval} [--db PATH] [--provider hashing|local|openai]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .documents import load_documents
from .evaluate import build_eval_set, evaluate_retrieval
from .index import build_index
from .service import ROOT, RagService, default_index_dir
from .embeddings import get_embeddings


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m srotaai.rag")
    p.add_argument("command", choices=["index", "ask", "eval"])
    p.add_argument("question", nargs="?", help="question text (ask)")
    p.add_argument("--db", default=str(ROOT / "srotaai.db"))
    p.add_argument("--provider", default=None)
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    db = Path(a.db)
    if not db.exists():
        print(f"database not found: {db} (run ./run.sh once, or pass --db srotaai_seed.db)", file=sys.stderr)
        return 2

    if a.command == "index":
        n = RagService(db, provider=a.provider).reindex()
        print(f"indexed {n} chunks into {default_index_dir()}")
    elif a.command == "ask":
        if not a.question:
            p.error("ask needs a question")
        res = RagService(db, provider=a.provider, k=a.k).ask(a.question)
        if a.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"[{res['mode']}] {res['answer']}\n\nSources:")
            for s in res["sources"]:
                print(f"  [{s['record_id']}] {s['source']}  drugs={s['drugs']} events={s['events']}")
    else:
        docs = load_documents(db)
        store = build_index(docs, get_embeddings(a.provider))  # in-memory, leaves the saved index alone
        res = evaluate_retrieval(store, docs, build_eval_set(docs))
        if a.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"{res['queries']} queries over {res['records']} records ({res['note']})")
            print(f"{'':16}{'hit@1':>8}{'hit@3':>8}{'hit@5':>8}{'mrr@10':>8}")
            for name in ("retrieval", "random_baseline"):
                r = res[name]
                print(f"{name:16}{r['hit@1']:>8}{r['hit@3']:>8}{r['hit@5']:>8}{r['mrr@10']:>8}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
