"""Deterministic multi-turn dialogue state ledger, obsolete tool-payload pruner, and anchored context compressor."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from typing import Dict, List, Optional, Sequence


def _approx_tokens(text: str) -> int:
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    other = len(text) - cjk
    return max(1, int(round(cjk * 0.7 + other / 3.8)))


@dataclass
class DialogueStateLedger:
    """Track confirmed slots, explicitly rejected options, and prioritized blocking questions across turns."""

    confirmed_facts: Dict[str, object] = field(default_factory=dict)
    rejected_options: List[str] = field(default_factory=list)
    active_constraints: List[str] = field(default_factory=list)
    required_slots: Dict[str, str] = field(default_factory=dict)  # slot_name -> question_with_recommended_default

    def update_slot(self, key: str, value: object) -> None:
        self.confirmed_facts[key] = value

    def record_rejection(self, option_name: str) -> None:
        norm = option_name.strip()
        if norm and norm not in self.rejected_options:
            self.rejected_options.append(norm)

    def add_constraint(self, constraint: str) -> None:
        norm = constraint.strip()
        if norm and norm not in self.active_constraints:
            self.active_constraints.append(norm)

    def next_clarifying_questions(self, max_questions: int = 3) -> List[str]:
        """Return at most `max_questions` unresolved blocking slot prompts to prevent interrogation fatigue."""
        missing = [q for slot, q in self.required_slots.items() if slot not in self.confirmed_facts]
        return missing[: max(1, max_questions)]

    def to_anchor_block(self) -> str:
        payload = {
            "confirmed_facts": self.confirmed_facts,
            "do_not_repropose_rejected": self.rejected_options,
            "active_constraints": self.active_constraints,
        }
        return "<dialogue_state_ledger>\n" + json.dumps(payload, ensure_ascii=False, indent=2) + "\n</dialogue_state_ledger>"


def compress_dialogue_messages(
    messages: Sequence[Dict[str, object]],
    token_budget: int = 6000,
    recent_messages_keep: int = 6,
    tool_prune_char_threshold: int = 800,
    ledger: Optional[DialogueStateLedger] = None,
) -> Dict[str, object]:
    """
    Compress multi-turn chat history while preserving:
      1. Leading system prompt(s) and initial user goal anchor
      2. Structured DialogueStateLedger block
      3. Pruned placeholders for stale giant tool payloads
      4. Verbatim recent N messages
    """
    if not messages:
        return {"messages": [], "estimated_tokens": 0, "dropped_middle_count": 0, "pruned_tool_outputs": 0}

    cloned = [dict(m) for m in messages]
    n = len(cloned)
    cutoff_recent = max(0, n - recent_messages_keep)

    # Step 1: Prune bulky tool outputs older than the verbatim recent window
    pruned_tools = 0
    for idx in range(cutoff_recent):
        role = str(cloned[idx].get("role", ""))
        content = str(cloned[idx].get("content", ""))
        if role == "tool" and len(content) > tool_prune_char_threshold:
            preview = content[:160].replace("\n", " ")
            cloned[idx]["content"] = (
                f"[Archived tool payload ({len(content)} chars) from turn #{idx}: {preview}...]"
            )
            pruned_tools += 1

    def _msg_tokens(m: Dict[str, object]) -> int:
        return _approx_tokens(str(m.get("content", ""))) + 6

    # Separate pinned head (system messages + first user contract turn)
    head: List[Dict[str, object]] = []
    idx = 0
    while idx < n and str(cloned[idx].get("role")) == "system":
        head.append(cloned[idx])
        idx += 1
    if idx < cutoff_recent and str(cloned[idx].get("role")) == "user":
        head.append(cloned[idx])
        idx += 1

    middle = cloned[idx:cutoff_recent]
    tail = cloned[cutoff_recent:]

    ledger_msg: List[Dict[str, object]] = []
    if ledger is not None:
        ledger_msg = [{"role": "system", "content": ledger.to_anchor_block()}]

    fixed_tokens = sum(_msg_tokens(m) for m in head + ledger_msg + tail)
    remaining_budget = max(0, token_budget - fixed_tokens)

    kept_middle_rev: List[Dict[str, object]] = []
    used_mid = 0
    for m in reversed(middle):
        cost = _msg_tokens(m)
        if used_mid + cost <= remaining_budget:
            kept_middle_rev.append(m)
            used_mid += cost
        else:
            break

    kept_middle = list(reversed(kept_middle_rev))
    dropped_count = len(middle) - len(kept_middle)

    final_messages = head + ledger_msg + kept_middle + tail
    total_est = sum(_msg_tokens(m) for m in final_messages)
    return {
        "messages": final_messages,
        "estimated_tokens": total_est,
        "dropped_middle_count": dropped_count,
        "pruned_tool_outputs": pruned_tools,
    }


if __name__ == "__main__":
    ledger = DialogueStateLedger(
        required_slots={
            "deploy_target": "Where will this deploy? (Recommended: Docker on Linux)",
            "latency_sla": "Target P99 latency? (Recommended: < 500ms)",
            "budget_cap": "Monthly GPU budget ceiling? (Recommended: <= $300)",
            "extra_slot": "Optional telemetry sink?",
        }
    )
    ledger.update_slot("deploy_target", "Ubuntu 24.04 on-prem")
    ledger.record_rejection("Serverless AWS Lambda")
    qs = ledger.next_clarifying_questions(max_questions=2)
    assert len(qs) == 2 and "P99 latency" in qs[0]

    history = [
        {"role": "system", "content": "Follow strict engineering constraints."},
        {"role": "user", "content": "Build an inference gateway under $300/month."},
        {"role": "tool", "content": "X" * 4000},
        {"role": "assistant", "content": "Summarized benchmark table."},
        {"role": "user", "content": "Middle turn detail 1 " * 80},
        {"role": "assistant", "content": "Middle turn reply 1 " * 80},
        {"role": "user", "content": "Latest question: show final config."},
        {"role": "assistant", "content": "Here is the final config."},
    ]
    res = compress_dialogue_messages(history, token_budget=450, recent_messages_keep=2, ledger=ledger)
    assert res["pruned_tool_outputs"] == 1
    assert res["dropped_middle_count"] >= 2
    assert any("Serverless AWS Lambda" in str(m["content"]) for m in res["messages"])
    assert res["messages"][1]["content"] == "Build an inference gateway under $300/month."
    print("Self-test passed: progressive slot ledger, tool payload pruning, and anchored window compression verified.")
