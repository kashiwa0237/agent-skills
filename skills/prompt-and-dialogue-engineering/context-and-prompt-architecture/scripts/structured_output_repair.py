"""Prompt prefix-cache & boundary linter plus deterministic lexer-based LLM JSON extractor and syntax repairer."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List

DYNAMIC_PREFIX_PATTERNS = [
    re.compile(r"\d{4}-\d{2}-\d{2}[T\s]\d{2}:\d{2}:\d{2}"),
    re.compile(r"\{(?:current_timestamp|now_iso|request_id|uuid|session_id)\}", re.IGNORECASE),
]
VERDICT_KEYS = ("verdict", "decision", "label", "is_valid", "approved", "score", "category")
REASON_KEYS = ("reason", "reasoning", "thought", "analysis", "evidence", "steps", "rationale")


def lint_prompt_architecture(system_prompt: str, user_template: str = "") -> Dict[str, object]:
    """Static check for KV-cache busting prefixes, missing XML data boundaries, and verdict-before-reasoning order."""
    warnings: List[str] = []
    head_slice = system_prompt[:350]
    for pat in DYNAMIC_PREFIX_PATTERNS:
        if pat.search(head_slice):
            warnings.append(
                "CACHE_BUSTER_AT_HEAD: Dynamic second-level timestamp or request UUID found near top of system prompt; move to tail metadata to preserve Prefix KV-Cache."
            )
            break

    combined = f"{system_prompt}\n{user_template}"
    has_xml_delimiters = bool(re.search(r"<(reference_data|context|user_input|examples|documents)>", combined, re.IGNORECASE))
    if not has_xml_delimiters:
        warnings.append(
            "WEAK_BOUNDARY_ISOLATION: No explicit XML tags (e.g., <reference_data>, <user_input>) detected to isolate untrusted data from instructions."
        )

    lower_comb = combined.lower()
    verdict_positions = [lower_comb.find(f'"{k}"') for k in VERDICT_KEYS if lower_comb.find(f'"{k}"') != -1]
    reason_positions = [lower_comb.find(f'"{k}"') for k in REASON_KEYS if lower_comb.find(f'"{k}"') != -1]
    if verdict_positions and reason_positions and min(verdict_positions) < min(reason_positions):
        warnings.append(
            "VERDICT_BEFORE_REASONING: Output schema places decision/label key before reasoning/evidence key, degrading autoregressive accuracy."
        )

    return {
        "architecture_clean": len(warnings) == 0,
        "warning_count": len(warnings),
        "warnings": warnings,
    }


def _strip_comments_and_fix_strings(src: str) -> str:
    """State-machine pass: strip JS-style // comments outside strings, escape raw newlines inside strings."""
    out: List[str] = []
    in_str = False
    quote_char = '"'
    i = 0
    n = len(src)

    while i < n:
        ch = src[i]
        if in_str:
            if ch == "\\" and i + 1 < n:
                out.append(ch)
                out.append(src[i + 1])
                i += 2
                continue
            if ch == quote_char:
                in_str = False
                out.append('"')
                i += 1
                continue
            if ch == "\n":
                out.append("\\n")
                i += 1
                continue
            if ch == "\r":
                i += 1
                continue
            if ch == '"' and quote_char == "'":
                out.append('\\"')
                i += 1
                continue
            out.append(ch)
            i += 1
        else:
            if ch in ('"', "'"):
                in_str = True
                quote_char = ch
                out.append('"')
                i += 1
                continue
            if ch == "/" and i + 1 < n and src[i + 1] == "/":
                while i < n and src[i] != "\n":
                    i += 1
                continue
            out.append(ch)
            i += 1

    if in_str:
        out.append('"')
    return "".join(out)


def _remove_trailing_commas_and_close_brackets(src: str) -> str:
    """Remove trailing commas before } or ] outside strings and close any truncated open containers."""
    cleaned: List[str] = []
    stack: List[str] = []
    in_str = False
    i = 0
    n = len(src)

    while i < n:
        ch = src[i]
        if in_str:
            cleaned.append(ch)
            if ch == "\\" and i + 1 < n:
                cleaned.append(src[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue

        if ch == '"':
            in_str = True
            cleaned.append(ch)
        elif ch in ("{", "["):
            stack.append("}" if ch == "{" else "]")
            cleaned.append(ch)
        elif ch in ("}", "]"):
            # Pop trailing comma + whitespace right before closing brace/bracket
            while cleaned and cleaned[-1] in (" ", "\t", "\n", "\r"):
                cleaned.pop()
            if cleaned and cleaned[-1] == ",":
                cleaned.pop()
            if stack and stack[-1] == ch:
                stack.pop()
            cleaned.append(ch)
        else:
            cleaned.append(ch)
        i += 1

    while cleaned and cleaned[-1] in (" ", "\t", "\n", "\r", ","):
        cleaned.pop()
    while stack:
        cleaned.append(stack.pop())
    return "".join(cleaned)


def extract_and_repair_json(raw_text: str) -> Any:
    """Deterministically extract and repair malformed JSON from verbose/fenced/truncated LLM completions."""
    text = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence_match:
        candidate = fence_match.group(1).strip()
    else:
        first_obj = text.find("{")
        first_arr = text.find("[")
        starts = [idx for idx in (first_obj, first_arr) if idx != -1]
        if not starts:
            raise ValueError("No JSON object or array start delimiter found in LLM output.")
        candidate = text[min(starts) :]

    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        pass

    # Trim trailing prose after final closing delimiter if present
    last_close = max(candidate.rfind("}"), candidate.rfind("]"))
    core = candidate[: last_close + 1] if last_close != -1 else candidate

    normalized = _strip_comments_and_fix_strings(core)
    normalized = re.sub(r"\bTrue\b", "true", normalized)
    normalized = re.sub(r"\bFalse\b", "false", normalized)
    normalized = re.sub(r"\bNone\b", "null", normalized)
    repaired = _remove_trailing_commas_and_close_brackets(normalized)
    return json.loads(repaired)


if __name__ == "__main__":
    bad_sys = 'Current time: 2026-12-29 17:28:20\nReturn {"verdict": "PASS", "reasoning": "..."}'
    lint_bad = lint_prompt_architecture(bad_sys)
    assert lint_bad["warning_count"] == 3

    good_sys = 'You are an auditor.\nReturn {"reasoning": "...", "verdict": "PASS"}'
    good_usr = "<reference_data>{docs}</reference_data>\n<user_input>{q}</user_input>"
    assert lint_prompt_architecture(good_sys, good_usr)["architecture_clean"] is True

    dirty_llm = """Sure! Here is the extracted payload:
    ```json
    {
      'reasoning': 'Checked http://example.com//v1 endpoint
and confirmed metric threshold', // inline note
      "approved": True,
      "tags": ["risk", "audit",],
    ```"""
    parsed = extract_and_repair_json(dirty_llm)
    assert parsed["approved"] is True and parsed["tags"] == ["risk", "audit"] and "//v1" in parsed["reasoning"]
    print("Self-test passed: prompt architecture linter and lexer JSON repair verified.")
