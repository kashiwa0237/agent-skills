"""Static linter and token-budget auditor for MCP / Function-Calling JSON tool definitions."""

from __future__ import annotations

import json
import re
from typing import Dict, List, Sequence

NAME_PATTERN = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+){1,4}$")
LIST_LIKE_VERBS = ("list", "search", "query", "find", "fetch", "logs", "history")
PAGINATION_KEYS = {"limit", "page_size", "max_results", "top_k", "cursor", "offset", "page"}


def _max_schema_depth(node: object, current: int = 0) -> int:
    if not isinstance(node, dict):
        return current
    depths = [current]
    props = node.get("properties")
    if isinstance(props, dict):
        for child in props.values():
            depths.append(_max_schema_depth(child, current + 1))
    items = node.get("items")
    if isinstance(items, dict):
        depths.append(_max_schema_depth(items, current + 1))
    return max(depths)


def _uses_polymorphic_unions(node: object) -> bool:
    if isinstance(node, dict):
        if any(k in node for k in ("anyOf", "oneOf", "allOf")):
            return True
        return any(_uses_polymorphic_unions(v) for v in node.values())
    if isinstance(node, list):
        return any(_uses_polymorphic_unions(x) for x in node)
    return False


def estimate_approx_tokens(text: str) -> int:
    """Fast heuristic token estimator (~3.6 chars per token for compact JSON + English/CJK mix)."""
    cjk_chars = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    other_chars = len(text) - cjk_chars
    return int(round(cjk_chars * 0.7 + other_chars / 3.8))


def audit_tool_schemas(tools: Sequence[Dict[str, object]], max_tokens_per_tool: int = 260) -> Dict[str, object]:
    """Audit MCP or OpenAI-compatible tool definitions for naming, nesting, pagination, and token bloat."""
    issues: List[Dict[str, str]] = []
    per_tool_stats: List[Dict[str, object]] = []
    seen_names = set()
    total_tokens = 0

    if len(tools) > 20:
        issues.append(
            {
                "tool": "__GLOBAL__",
                "severity": "WARN",
                "issue": f"Tool count ({len(tools)}) exceeds recommended 15-20 ceiling; consider domain routing or composite workflow tools.",
            }
        )

    for raw in tools:
        fn = raw.get("function", raw) if isinstance(raw, dict) else {}
        name = str(fn.get("name", ""))
        desc = str(fn.get("description", "")).strip()
        schema = fn.get("inputSchema") or fn.get("parameters") or {}

        serialized = json.dumps({"name": name, "description": desc, "schema": schema}, ensure_ascii=False)
        tok_est = estimate_approx_tokens(serialized)
        total_tokens += tok_est

        if name in seen_names:
            issues.append({"tool": name, "severity": "CRITICAL", "issue": "Duplicate tool name across registry."})
        seen_names.add(name)

        if not NAME_PATTERN.match(name):
            issues.append(
                {
                    "tool": name,
                    "severity": "WARN",
                    "issue": "Tool name should follow namespaced snake_case (<service>_<verb>_<resource>).",
                }
            )

        if len(desc) < 20:
            issues.append(
                {
                    "tool": name,
                    "severity": "HIGH",
                    "issue": "Tool description is missing or too terse to disambiguate invocation triggers.",
                }
            )

        depth = _max_schema_depth(schema)
        if depth > 3:
            issues.append(
                {
                    "tool": name,
                    "severity": "HIGH",
                    "issue": f"Input schema nesting depth ({depth}) > 3; flatten parameters to reduce malformed calls.",
                }
            )

        if _uses_polymorphic_unions(schema):
            issues.append(
                {
                    "tool": name,
                    "severity": "WARN",
                    "issue": "Polymorphic union (anyOf/oneOf/allOf) detected; prefer explicit flat optional fields or enum discriminator.",
                }
            )

        props = schema.get("properties", {}) if isinstance(schema, dict) else {}
        prop_names = {str(k).lower() for k in props.keys()} if isinstance(props, dict) else set()
        if any(v in name.lower() for v in LIST_LIKE_VERBS) and not (prop_names & PAGINATION_KEYS):
            issues.append(
                {
                    "tool": name,
                    "severity": "HIGH",
                    "issue": "List/search/query tool lacks pagination/cap parameter (e.g., `limit`, `cursor`, `offset`).",
                }
            )

        if tok_est > max_tokens_per_tool:
            issues.append(
                {
                    "tool": name,
                    "severity": "WARN",
                    "issue": f"Schema footprint (~{tok_est} tokens) exceeds {max_tokens_per_tool}-token lean target.",
                }
            )

        per_tool_stats.append({"tool": name, "approx_tokens": tok_est, "max_depth": depth})

    critical_or_high = sum(1 for x in issues if x["severity"] in {"CRITICAL", "HIGH"})
    return {
        "tool_count": len(tools),
        "total_schema_tokens_est": total_tokens,
        "audit_pass": critical_or_high == 0,
        "per_tool": per_tool_stats,
        "issues": issues,
    }


if __name__ == "__main__":
    good_tool = {
        "name": "warehouse_query_orders",
        "description": "Query filtered customer order summaries by date range with bounded pagination.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start_date": {"type": "string", "description": "ISO date YYYY-MM-DD"},
                "limit": {"type": "integer", "description": "Max rows (1-100), default 20"},
                "offset": {"type": "integer", "description": "Pagination row offset"},
            },
            "required": ["start_date"],
        },
    }
    bad_tool = {
        "name": "searchLogs",
        "description": "Search logs",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filter": {
                    "type": "object",
                    "properties": {
                        "nested": {
                            "type": "object",
                            "properties": {"deep": {"type": "object", "properties": {"leaf": {"type": "string"}}}},
                        }
                    },
                }
            },
        },
    }

    assert audit_tool_schemas([good_tool])["audit_pass"] is True
    bad_rep = audit_tool_schemas([bad_tool])
    assert bad_rep["audit_pass"] is False and len(bad_rep["issues"]) >= 3
    print("Self-test passed: MCP tool schema token & resilience auditor verified.")
