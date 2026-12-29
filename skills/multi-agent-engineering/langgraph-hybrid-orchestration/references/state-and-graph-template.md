# LangGraph 混合编排核心模板

## 1. 并发归约 State Schema

```python
import operator
from typing import Annotated, Any, Dict, List, TypedDict

class HybridAgentState(TypedDict, total=False):
    user_query: str
    intent: str                      # "fast_path" | "heavy_path"
    retry_count: int
    needs_retry: bool
    worker_a_out: Dict[str, Any]
    worker_b_out: Dict[str, Any]
    final_answer: str
    # 并发安全归约列表：所有并行节点返回的条目自动追加而非覆盖
    execution_logs: Annotated[List[str], operator.add]
    token_records: Annotated[List[Dict[str, int]], operator.add]
```

## 2. 入口分流 + 中转 Fan-out + 条件回环编排

```python
from langgraph.graph import END, START, StateGraph

def build_graph():
    g = StateGraph(HybridAgentState)
    g.add_node("resolver", resolver_node)
    g.add_node("fast_worker", fast_worker_node)
    g.add_node("dispatch", lambda state: {})  # 中转节点：安全触发多路并行
    g.add_node("worker_a", worker_a_node)
    g.add_node("worker_b", worker_b_node)
    g.add_node("auditor", auditor_node)
    g.add_node("advisor", advisor_node)

    g.add_edge(START, "resolver")
    g.add_conditional_edges(
        "resolver",
        lambda s: "fast" if s.get("intent") == "fast_path" else "heavy",
        {"fast": "fast_worker", "heavy": "dispatch"},
    )
    g.add_edge("fast_worker", END)

    for w in ("worker_a", "worker_b"):
        g.add_edge("dispatch", w)
        g.add_edge(w, "auditor")

    g.add_conditional_edges(
        "auditor",
        lambda s: "retry" if s.get("needs_retry") else "done",
        {"retry": "worker_a", "done": "advisor"},
    )
    g.add_edge("advisor", END)
    return g.compile()
```

## 3. 精确 Token 提取与 JSONL 落盘

```python
import json
from datetime import datetime
from pathlib import Path

def extract_usage(ai_response) -> dict:
    usage = getattr(ai_response, "usage_metadata", None) or {}
    return {
        "input_tokens": int(usage.get("input_tokens", 0)),
        "output_tokens": int(usage.get("output_tokens", 0)),
    }

def append_run_log(log_path: Path, query: str, state: dict, duration_sec: float) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    recs = state.get("token_records") or []
    p_tok = sum(r.get("input_tokens", 0) for r in recs)
    c_tok = sum(r.get("output_tokens", 0) for r in recs)
    entry = {
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "query": query,
        "duration_sec": round(duration_sec, 2),
        "llm_calls": len(recs),
        "total_tokens": p_tok + c_tok,
    }
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
```
