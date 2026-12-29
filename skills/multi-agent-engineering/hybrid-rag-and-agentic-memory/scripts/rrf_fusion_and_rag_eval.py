"""Weighted Reciprocal Rank Fusion (RRF), half-life decayed agentic memory scorer, and RAG Recall/MRR/NDCG evaluator."""

from __future__ import annotations

import math
from typing import Dict, List, Mapping, Optional, Sequence


def weighted_rrf_fusion(
    ranked_lists: Mapping[str, Sequence[str]],
    weights: Optional[Mapping[str, float]] = None,
    k: int = 60,
    top_n: int = 10,
) -> List[Dict[str, object]]:
    """Fuse multiple ranked document ID lists (e.g., dense + bm25) via weighted Reciprocal Rank Fusion."""
    scores: Dict[str, float] = {}
    provenance: Dict[str, Dict[str, int]] = {}

    for source, doc_ids in ranked_lists.items():
        w = float(weights.get(source, 1.0)) if weights else 1.0
        for rank_idx, doc_id in enumerate(doc_ids, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + w / (k + rank_idx)
            provenance.setdefault(doc_id, {})[source] = rank_idx

    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:top_n]
    return [
        {
            "doc_id": doc_id,
            "rrf_score": round(score, 6),
            "source_ranks": provenance[doc_id],
        }
        for doc_id, score in ordered
    ]


def score_memories_with_time_decay(
    memories: Sequence[Dict[str, object]],
    half_life_days: float = 30.0,
    top_n: int = 5,
) -> List[Dict[str, object]]:
    """
    Re-rank episodic agent memories combining semantic similarity, importance, and exponential age decay.
    Expects each dict to contain `id`, `similarity` (0..1), `age_days` (>=0), and optional `importance` (0..1).
    """
    decay_lambda = math.log(2.0) / max(half_life_days, 1e-6)
    scored = []
    for mem in memories:
        if mem.get("superseded", False):
            continue
        sim = float(mem["similarity"])
        age = max(0.0, float(mem.get("age_days", 0.0)))
        imp = float(mem.get("importance", 0.5))
        recency_factor = math.exp(-decay_lambda * age)
        composite = sim * (0.75 + 0.25 * imp) * (0.35 + 0.65 * recency_factor)
        scored.append(
            {
                "id": mem["id"],
                "composite_score": round(composite, 6),
                "recency_factor": round(recency_factor, 4),
                "similarity": sim,
            }
        )
    scored.sort(key=lambda x: -float(x["composite_score"]))
    return scored[:top_n]


def evaluate_retrieval_metrics(
    queries_ranked_docs: Sequence[Sequence[str]],
    queries_gold_docs: Sequence[Sequence[str] | Mapping[str, float]],
    k: int = 5,
) -> Dict[str, float]:
    """Compute offline RAG retrieval Recall@K, MRR@K, and NDCG@K across a benchmark query suite."""
    if len(queries_ranked_docs) != len(queries_gold_docs) or not queries_ranked_docs:
        raise ValueError("Predicted and gold query lists must be non-empty and aligned in length.")

    recalls, mrrs, ndcgs = [], [], []
    for preds, gold in zip(queries_ranked_docs, queries_gold_docs):
        if isinstance(gold, Mapping):
            rel_map = {str(d): float(g) for d, g in gold.items() if float(g) > 0}
        else:
            rel_map = {str(d): 1.0 for d in gold}

        if not rel_map:
            continue

        top_preds = list(dict.fromkeys(str(d) for d in preds))[:k]

        hits = sum(1 for d in top_preds if d in rel_map)
        recalls.append(hits / len(rel_map))

        rr = 0.0
        for idx, d in enumerate(top_preds, start=1):
            if d in rel_map:
                rr = 1.0 / idx
                break
        mrrs.append(rr)

        dcg = 0.0
        for idx, d in enumerate(top_preds, start=1):
            gain = rel_map.get(d, 0.0)
            if gain > 0:
                dcg += (2.0 ** gain - 1.0) / math.log2(idx + 1.0)

        ideal_gains = sorted(rel_map.values(), reverse=True)[:k]
        idcg = sum((2.0 ** g - 1.0) / math.log2(idx + 1.0) for idx, g in enumerate(ideal_gains, start=1))
        ndcgs.append(dcg / idcg if idcg > 0 else 0.0)

    n = max(len(recalls), 1)
    return {
        f"recall@{k}": round(sum(recalls) / n, 4),
        f"mrr@{k}": round(sum(mrrs) / n, 4),
        f"ndcg@{k}": round(sum(ndcgs) / n, 4),
        "evaluated_queries": len(recalls),
    }


if __name__ == "__main__":
    fused = weighted_rrf_fusion(
        {"dense": ["doc_dense_only", "doc_a", "doc_c"], "bm25": ["doc_bm25_only", "doc_a", "doc_d"]},
        weights={"dense": 1.0, "bm25": 1.0},
        k=60,
    )
    assert fused[0]["doc_id"] == "doc_a"

    mems = [
        {"id": "old_fact", "similarity": 0.88, "age_days": 120, "importance": 0.5},
        {"id": "fresh_fact", "similarity": 0.85, "age_days": 1, "importance": 0.8},
        {"id": "obsolete", "similarity": 0.99, "age_days": 0, "superseded": True},
    ]
    ranked_mem = score_memories_with_time_decay(mems, half_life_days=30)
    assert ranked_mem[0]["id"] == "fresh_fact" and all(m["id"] != "obsolete" for m in ranked_mem)

    metrics = evaluate_retrieval_metrics(
        [["doc_a", "doc_b", "doc_c"], ["doc_z", "doc_y"]],
        [["doc_b"], ["doc_y"]],
        k=3,
    )
    assert metrics["recall@3"] == 1.0 and metrics["mrr@3"] == 0.5
    print("Self-test passed: weighted RRF fusion, decayed memory scoring, and RAG Recall/MRR/NDCG verified.")
