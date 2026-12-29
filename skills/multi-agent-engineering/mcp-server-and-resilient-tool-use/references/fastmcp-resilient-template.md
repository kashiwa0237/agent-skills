# FastMCP 生产级自愈工具与防溢出标准模板

```python
from __future__ import annotations

import json
import logging
import sys
from typing import Literal
from mcp.server.fastmcp import FastMCP
from pydantic import Field

# 红线：stdio 模式下日志必须强制输出到 sys.stderr，严禁污染 stdout JSON-RPC 管道
logging.basicConfig(
    stream=sys.stderr,
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("analytics-mcp")

mcp = FastMCP("analytics_ops")

MAX_RESPONSE_CHARS = 12_000
VALID_REGIONS = {"cn-east", "cn-north", "ap-southeast", "us-west"}


def _bounded_json_response(items: list[dict], total: int, offset: int, limit: int) -> str:
    """响应体积断路器：超长自动收紧条数并附加下一步分页导航提示。"""
    sliced = list(items)
    while len(sliced) > 1:
        payload = {
            "items": sliced,
            "returned_count": len(sliced),
            "total_count": total,
            "has_more": (offset + len(sliced)) < total,
            "next_offset": (offset + len(sliced)) if (offset + len(sliced)) < total else None,
        }
        text = json.dumps(payload, ensure_ascii=False)
        if len(text) <= MAX_RESPONSE_CHARS:
            return text
        sliced = sliced[: max(1, len(sliced) // 2)]

    payload = {
        "items": sliced,
        "returned_count": len(sliced),
        "total_count": total,
        "truncated_by_char_budget": True,
        "next_offset": offset + len(sliced),
        "hint": "Single items are large; advance next_offset or narrow field filters.",
    }
    return json.dumps(payload, ensure_ascii=False)


@mcp.tool()
def analytics_list_incidents(
    region: str = Field(description="Region code, e.g. 'cn-east' or 'us-west'"),
    severity: Literal["P0", "P1", "P2"] = Field(default="P1", description="Incident severity filter"),
    limit: int = Field(default=20, ge=1, le=100, description="Page size (1-100)"),
    offset: int = Field(default=0, ge=0, description="Zero-based pagination offset"),
) -> str:
    """List operational incidents by region and severity with bounded pagination."""
    if region not in VALID_REGIONS:
        # 可行动自愈报错：明确告知合法集合，免除 Agent 盲目试错
        valid_str = ", ".join(sorted(VALID_REGIONS))
        return json.dumps(
            {
                "ok": False,
                "error_code": "INVALID_REGION",
                "message": f"Unknown region '{region}'.",
                "recovery_action": f"Retry with one of the supported regions: [{valid_str}].",
            },
            ensure_ascii=False,
        )

    mock_rows = [{"id": f"INC-{i}", "region": region, "severity": severity} for i in range(1, 65)]
    page = mock_rows[offset : offset + limit]
    return _bounded_json_response(page, total=len(mock_rows), offset=offset, limit=limit)


if __name__ == "__main__":
    mcp.run(transport="stdio")
```
