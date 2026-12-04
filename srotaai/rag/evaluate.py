"""Retrieval evaluation.

Queries are generated from the data, not hand-labelled: for each (drug, event)
pair that the existing NER found together in at least ``min_support`` records,
the query is "Are there reports of <event> with <drug>?" and the relevant
records are those that contain both. That is a useful regression check and a
fair comparison between embedding models, but it is NOT human-labelled ground
truth, and the NER that defines relevance is also what the index metadata
comes from. A random-retrieval baseline is reported alongside every run.
"""
from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass, asdict

from langchain_core.documents import Document

KS = (1, 3, 5)


@dataclass
class EvalQuery:
    query: str
    relevant: frozenset[int]


def build_eval_set(docs: list[Document], *, min_support: int = 3, max_queries: int = 100) -> list[EvalQuery]:
    support: dict[tuple[str, str], set[int]] = defaultdict(set)
    for d in docs:
        drugs = [x for x in d.metadata.get("drugs", "").split(",") if x]
        events = [x for x in d.metadata.get("events", "").split(",") if x]
        for drug in drugs:
            for event in events:
                support[(drug, event)].add(d.metadata["record_id"])
    pairs = sorted((p for p, ids in support.items() if len(ids) >= min_support),
                   key=lambda p: (-len(support[p]), p))
    return [EvalQuery(f"Are there reports of {event} with {drug}?", frozenset(support[(drug, event)]))
            for drug, event in pairs[:max_queries]]


def _unique_ids(docs: list[Document]) -> list[int]:
    seen: list[int] = []
    for d in docs:
        rid = d.metadata["record_id"]
        if rid not in seen:
            seen.append(rid)
    return seen


def _score(ranked_per_query: list[list[int]], queries: list[EvalQuery]) -> dict[str, float]:
    n = len(queries)
    out = {f"hit@{k}": 0.0 for k in KS}
    mrr = 0.0
    for ranked, q in zip(ranked_per_query, queries):
        for k in KS:
            out[f"hit@{k}"] += any(r in q.relevant for r in ranked[:k])
        for pos, r in enumerate(ranked, start=1):
            if r in q.relevant:
                mrr += 1.0 / pos
                break
    res = {key: round(v / n, 3) for key, v in out.items()}
    res["mrr@10"] = round(mrr / n, 3)
    return res


def evaluate_retrieval(store, docs: list[Document], queries: list[EvalQuery], *, seed: int = 42) -> dict:
    if not queries:
        raise ValueError("no evaluation queries could be built from this database")
    ranked = [_unique_ids(store.similarity_search(q.query, k=20))[:10] for q in queries]
    all_ids = sorted({d.metadata["record_id"] for d in docs})
    rng = random.Random(seed)
    rand = [rng.sample(all_ids, min(10, len(all_ids))) for _ in queries]
    return {
        "queries": len(queries),
        "records": len(all_ids),
        "retrieval": _score(ranked, queries),
        "random_baseline": _score(rand, queries),
        "note": "synthetic queries; relevance = NER drug/event co-occurrence, not human labels",
    }
