"""VRAM budget estimator for LLM full/LoRA/QLoRA/DPO training and SFT/DPO JSONL dataset hygiene auditor."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set


def estimate_training_vram_gb(
    params_billion: float,
    mode: str = "qlora_4bit",
    stage: str = "sft",
    seq_len: int = 4096,
    micro_batch_size: int = 2,
    lora_rank: int = 32,
    hidden_size: int = 4096,
    num_layers: int = 32,
    paged_adamw_8bit: bool = True,
    gradient_checkpointing: bool = True,
) -> Dict[str, float | str]:
    """Estimate single-GPU peak VRAM (GiB) across weights, gradients, optimizer states, and activations."""
    mode = mode.lower()
    stage = stage.lower()
    total_params = params_billion * 1e9

    if mode == "full_bf16":
        weight_bytes = total_params * 2.0
        trainable_params = total_params
    elif mode == "lora_bf16":
        weight_bytes = total_params * 2.0
        trainable_params = float(num_layers * 7 * (2 * hidden_size * lora_rank))
    elif mode == "qlora_4bit":
        weight_bytes = total_params * 0.56
        trainable_params = float(num_layers * 7 * (2 * hidden_size * lora_rank))
    else:
        raise ValueError(f"Unsupported mode: {mode}")

    # Full-parameter DPO without PEFT requires a frozen reference model unless precomputed/adapter-swapped
    ref_weight_bytes = weight_bytes if (stage == "dpo" and mode == "full_bf16") else 0.0

    grad_bytes = trainable_params * (2.0 if mode != "full_bf16" else 2.0)
    opt_bytes_per_param = 2.0 if paged_adamw_8bit else 12.0
    optim_bytes = trainable_params * opt_bytes_per_param

    act_factor = 2.0 if gradient_checkpointing else 10.0
    activation_bytes = micro_batch_size * seq_len * hidden_size * num_layers * act_factor * 2.0
    if stage == "dpo":
        activation_bytes *= 1.6  # Chosen + rejected forward passes

    cuda_overhead_gb = 1.4
    gib = 1024.0 ** 3
    w_gb = (weight_bytes + ref_weight_bytes) / gib
    go_gb = (grad_bytes + optim_bytes) / gib
    act_gb = activation_bytes / gib
    total_gb = w_gb + go_gb + act_gb + cuda_overhead_gb

    recommended_gpu = (
        "24GB (RTX 4090 / L4)"
        if total_gb <= 21.5
        else ("48GB (L40S / A6000)" if total_gb <= 44.0 else ("80GB (A100 / H100)" if total_gb <= 75.0 else "Multi-GPU FSDP / ZeRO-3"))
    )

    return {
        "mode": mode,
        "stage": stage,
        "weights_gib": round(w_gb, 2),
        "grad_and_optim_gib": round(go_gb, 2),
        "activations_gib": round(act_gb, 2),
        "estimated_peak_gib": round(total_gb, 2),
        "trainable_ratio_pct": round(100.0 * trainable_params / total_params, 4),
        "recommended_hardware": recommended_gpu,
    }


def _char_ngrams(text: str, n: int = 13) -> Set[str]:
    norm = " ".join(text.lower().split())
    if len(norm) < n:
        return {norm} if norm else set()
    return {norm[i : i + n] for i in range(len(norm) - n + 1)}


def audit_sft_dpo_records(
    records: Iterable[Dict[str, object]],
    dataset_type: str = "sft",
    eval_prompts: Optional[Sequence[str]] = None,
) -> Dict[str, object]:
    """Audit SFT (`messages`) or DPO (`prompt`/`chosen`/`rejected`) records for silent training killers."""
    eval_ngram_pool: Set[str] = set()
    if eval_prompts:
        for ep in eval_prompts:
            eval_ngram_pool.update(_char_ngrams(ep, n=13))

    seen_hashes: Set[str] = set()
    total = 0
    exact_dups = 0
    empty_targets = 0
    role_errors = 0
    identical_pairs = 0
    length_bias_alerts = 0
    eval_contaminated = 0
    char_lengths: List[int] = []

    for rec in records:
        total += 1
        canonical = json.dumps(rec, sort_keys=True, ensure_ascii=False)
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if digest in seen_hashes:
            exact_dups += 1
        seen_hashes.add(digest)

        if dataset_type == "sft":
            msgs = rec.get("messages", [])
            if not isinstance(msgs, list) or len(msgs) < 2:
                role_errors += 1
                continue
            last_msg = msgs[-1]
            if not isinstance(last_msg, dict) or last_msg.get("role") != "assistant":
                role_errors += 1
            assistant_texts = [str(m.get("content", "")).strip() for m in msgs if isinstance(m, dict) and m.get("role") == "assistant"]
            user_texts = " ".join(str(m.get("content", "")) for m in msgs if isinstance(m, dict) and m.get("role") == "user")
            if not assistant_texts or any(len(t) == 0 for t in assistant_texts):
                empty_targets += 1
            char_lengths.append(sum(len(t) for t in assistant_texts))
            if eval_ngram_pool and (_char_ngrams(user_texts, n=13) & eval_ngram_pool):
                eval_contaminated += 1

        elif dataset_type == "dpo":
            prompt = str(rec.get("prompt", "")).strip()
            chosen = str(rec.get("chosen", "")).strip()
            rejected = str(rec.get("rejected", "")).strip()
            if not prompt or not chosen or not rejected:
                empty_targets += 1
            if chosen == rejected and chosen:
                identical_pairs += 1
            if len(chosen) > 2.5 * max(len(rejected), 20):
                length_bias_alerts += 1
            char_lengths.append(len(chosen))
            if eval_ngram_pool and (_char_ngrams(prompt, n=13) & eval_ngram_pool):
                eval_contaminated += 1
        else:
            raise ValueError(f"Unsupported dataset_type: {dataset_type}")

    char_lengths_sorted = sorted(char_lengths)
    p50 = char_lengths_sorted[len(char_lengths_sorted) // 2] if char_lengths_sorted else 0
    p95 = char_lengths_sorted[int(len(char_lengths_sorted) * 0.95)] if char_lengths_sorted else 0

    clean_pass = (
        total > 0
        and empty_targets == 0
        and role_errors == 0
        and identical_pairs == 0
        and eval_contaminated == 0
    )

    return {
        "dataset_type": dataset_type,
        "total_records": total,
        "exact_duplicates": exact_dups,
        "empty_target_records": empty_targets,
        "role_sequence_errors": role_errors,
        "dpo_identical_chosen_rejected": identical_pairs,
        "dpo_verbosity_bias_pairs": length_bias_alerts,
        "eval_benchmark_contaminated": eval_contaminated,
        "target_char_len_p50": p50,
        "target_char_len_p95": p95,
        "hygiene_gate_pass": clean_pass,
    }


def audit_jsonl_file(path: str | Path, dataset_type: str = "sft", eval_prompts: Optional[Sequence[str]] = None) -> Dict[str, object]:
    p = Path(path)
    with p.open("r", encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    return audit_sft_dpo_records(rows, dataset_type=dataset_type, eval_prompts=eval_prompts)


if __name__ == "__main__":
    vram_7b = estimate_training_vram_gb(7.6, mode="qlora_4bit", stage="sft", seq_len=4096, micro_batch_size=2)
    assert vram_7b["estimated_peak_gib"] < 21.5

    sft_sample = [
        {"messages": [{"role": "user", "content": "Explain SQL window functions clearly."}, {"role": "assistant", "content": "Window functions compute aggregates across related rows."}]},
        {"messages": [{"role": "user", "content": "Benchmark leaked prompt about quantum entanglement routing"}, {"role": "assistant", "content": ""}]},
    ]
    report = audit_sft_dpo_records(sft_sample, dataset_type="sft", eval_prompts=["Benchmark leaked prompt about quantum entanglement routing"])
    assert report["empty_target_records"] == 1 and report["eval_benchmark_contaminated"] == 1 and report["hygiene_gate_pass"] is False

    dpo_sample = [
        {"prompt": "Summarize risk", "chosen": "Concise factual summary.", "rejected": "Concise factual summary."}
    ]
    dpo_rep = audit_sft_dpo_records(dpo_sample, dataset_type="dpo")
    assert dpo_rep["dpo_identical_chosen_rejected"] == 1 and dpo_rep["hygiene_gate_pass"] is False
    print("Self-test passed: VRAM budget estimator and SFT/DPO dataset hygiene checks verified.")
