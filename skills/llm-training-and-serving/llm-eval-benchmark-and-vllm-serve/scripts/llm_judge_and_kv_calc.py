"""Position-debiased pairwise LLM-as-a-Judge bootstrap evaluator and vLLM PagedAttention KV-Cache capacity planner."""

from __future__ import annotations

from typing import Dict, Sequence
import numpy as np


def evaluate_debiased_pairwise(
    paired_verdicts: Sequence[Dict[str, object]],
    n_bootstrap: int = 2000,
    seed: int = 42,
) -> Dict[str, object]:
    """
    Aggregate position-swapped pairwise judgments.

    Each item in `paired_verdicts` expects:
      - `ab_winner`: verdict when Candidate A is placed in Slot 1 and Baseline B in Slot 2 ("slot1", "slot2", or "tie")
      - `ba_winner`: verdict when Baseline B is placed in Slot 1 and Candidate A in Slot 2 ("slot1", "slot2", or "tie")
      - optional `len_a`, `len_b`: character/token lengths to diagnose verbosity bias.
    """
    if not paired_verdicts:
        raise ValueError("paired_verdicts cannot be empty.")

    scores = []
    pos_inconsistent = 0
    a_wins, b_wins, ties = 0, 0, 0
    winner_len_ratios = []

    for item in paired_verdicts:
        ab = str(item["ab_winner"]).lower()
        ba = str(item["ba_winner"]).lower()
        len_a = float(item.get("len_a", 0) or 0)
        len_b = float(item.get("len_b", 0) or 0)

        if ab == "slot1" and ba == "slot2":
            scores.append(1.0)
            a_wins += 1
            if len_a > 0 and len_b > 0:
                winner_len_ratios.append(len_a / len_b)
        elif ab == "slot2" and ba == "slot1":
            scores.append(-1.0)
            b_wins += 1
            if len_a > 0 and len_b > 0:
                winner_len_ratios.append(len_b / len_a)
        else:
            scores.append(0.0)
            ties += 1
            if (ab == "slot1" and ba == "slot1") or (ab == "slot2" and ba == "slot2"):
                pos_inconsistent += 1

    arr = np.asarray(scores, dtype=float)
    n = len(arr)
    rng = np.random.default_rng(seed)
    boot_idx = rng.integers(0, n, size=(n_bootstrap, n))
    boot_means = arr[boot_idx].mean(axis=1)
    ci_low, ci_high = np.quantile(boot_means, [0.025, 0.975])

    net_margin = float(arr.mean())
    win_rate_excl_ties = a_wins / max(a_wins + b_wins, 1)
    median_len_ratio = float(np.median(winner_len_ratios)) if winner_len_ratios else 1.0

    return {
        "n_questions": n,
        "candidate_a_wins": a_wins,
        "baseline_b_wins": b_wins,
        "ties_including_debiased": ties,
        "position_bias_flip_rate": round(pos_inconsistent / n, 4),
        "win_rate_excl_ties": round(win_rate_excl_ties, 4),
        "net_win_margin": round(net_margin, 4),
        "net_margin_95ci": [round(float(ci_low), 4), round(float(ci_high), 4)],
        "statistically_significant_upgrade": bool(ci_low > 0.0),
        "winner_to_loser_median_len_ratio": round(median_len_ratio, 3),
        "verbosity_bias_warning": bool(median_len_ratio >= 1.35),
    }


def plan_vllm_kv_capacity(
    params_billion: float,
    num_layers: int,
    num_kv_heads: int,
    head_dim: int,
    gpu_vram_gib: float = 24.0,
    tensor_parallel_size: int = 1,
    gpu_memory_utilization: float = 0.90,
    weight_quant: str = "fp8",
    kv_cache_dtype: str = "bf16",
    avg_context_tokens: int = 4096,
    shared_prefix_tokens: int = 0,
) -> Dict[str, object]:
    """Calculate exact KV-cache byte cost per token and steady-state concurrent request capacity for vLLM."""
    w_bytes_map = {"bf16": 2.0, "fp16": 2.0, "fp8": 1.05, "awq_int4": 0.58, "gptq_int4": 0.58}
    kv_bytes_map = {"bf16": 2.0, "fp16": 2.0, "fp8": 1.0}

    if weight_quant not in w_bytes_map:
        raise ValueError(f"Unsupported weight_quant: {weight_quant}")
    if kv_cache_dtype not in kv_bytes_map:
        raise ValueError(f"Unsupported kv_cache_dtype: {kv_cache_dtype}")

    gib = 1024.0 ** 3
    total_allocatable_gib = gpu_vram_gib * tensor_parallel_size * gpu_memory_utilization
    weights_gib = (params_billion * 1e9 * w_bytes_map[weight_quant]) / gib
    runtime_workspace_gib = 1.8 * tensor_parallel_size
    available_kv_gib = total_allocatable_gib - weights_gib - runtime_workspace_gib

    kv_bytes_per_token = 2.0 * num_layers * num_kv_heads * head_dim * kv_bytes_map[kv_cache_dtype]
    if available_kv_gib <= 0.2:
        return {
            "feasible": False,
            "reason": "Insufficient GPU memory after loading model weights and CUDA graph workspace.",
            "weights_gib": round(weights_gib, 2),
            "total_allocatable_gib": round(total_allocatable_gib, 2),
        }

    max_kv_tokens = int((available_kv_gib * gib) // kv_bytes_per_token)
    unique_tokens_per_req = max(256, avg_context_tokens - shared_prefix_tokens)
    pool_after_prefix = max(0, max_kv_tokens - shared_prefix_tokens)
    est_concurrency = int(pool_after_prefix // unique_tokens_per_req)

    return {
        "feasible": True,
        "weights_gib": round(weights_gib, 2),
        "available_kv_pool_gib": round(available_kv_gib, 2),
        "kv_kib_per_token": round(kv_bytes_per_token / 1024.0, 3),
        "max_total_kv_tokens": max_kv_tokens,
        "estimated_safe_concurrency": est_concurrency,
        "prefix_cache_gain_ratio": round(avg_context_tokens / unique_tokens_per_req, 2),
    }


if __name__ == "__main__":
    verdicts = [{"ab_winner": "slot1", "ba_winner": "slot2", "len_a": 310, "len_b": 300} for _ in range(36)]
    verdicts += [{"ab_winner": "slot1", "ba_winner": "slot1", "len_a": 400, "len_b": 290} for _ in range(10)]
    verdicts += [{"ab_winner": "slot2", "ba_winner": "slot1", "len_a": 280, "len_b": 305} for _ in range(14)]
    eval_res = evaluate_debiased_pairwise(verdicts)
    assert eval_res["candidate_a_wins"] == 36 and eval_res["ties_including_debiased"] == 10
    assert eval_res["statistically_significant_upgrade"] is True

    # Qwen2.5-7B style GQA: 28 layers, 4 KV heads, 128 head_dim on 24GB GPU with FP8
    cap = plan_vllm_kv_capacity(
        params_billion=7.6,
        num_layers=28,
        num_kv_heads=4,
        head_dim=128,
        gpu_vram_gib=24.0,
        weight_quant="fp8",
        kv_cache_dtype="bf16",
        avg_context_tokens=4096,
        shared_prefix_tokens=2048,
    )
    assert cap["feasible"] is True and cap["estimated_safe_concurrency"] > 40
    print("Self-test passed: position-debiased judge bootstrap and vLLM KV capacity verified.")
