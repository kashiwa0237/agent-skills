---
name: langgraph-hybrid-orchestration
description: >-
  构建低成本、低延迟、抗幻觉的 LangGraph 多智能体混合编排架构。涵盖：入口条件意图分流（重任务/轻任务解耦）、四路并发 Fan-out/Fan-in（配合中转 dispatch 节点避坑）、确定性工具 0-Token 采集、空间/数据质检条件回环、Annotated 并发日志与精确 Token 账单归约（JSONL AgentOps）、max_tokens 熔断与超短超时防阻塞。每当用户要搭建 LangGraph 多智能体系统、优化 Agent 耗时与 Token 成本、或设计并发与条件回环工作流时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: multi-agent-engineering
  version: "1.0.0"
---

# LangGraph 低成本混合多智能体编排指南

用“确定性代码承担采集与计算 + LLM 仅承担语义路由与极简拍板”的混合架构，兼顾响应速度、低 Token 成本与零数据幻觉。

## 一、 核心架构原则（4 条红线）

1. **LLM 极简介入原则**：凡是接口查询、正则/统计清洗、排序打分、已有文本截断，一律用 **0 Token 确定性节点** 完成；仅在「入口意图/槽位识别」与「终审行动建议拍板」调用 LLM，并强制设置 `max_tokens` 输出上限（如 140~300）。
2. **入口快慢分流原则**：在 `resolver` 节点先做意图识别，轻量查询（如查作者、查 FAQ、查缓存）直接经条件边走单节点直达 `END`，跳过地图、检索、比价等重链路。
3. **条件边 + 并行 Fan-out 避坑**：不要把条件边直接指向多个并行节点；先由条件边指向一个空转中转节点（`dispatch_node` 返回 `{}`），再从该节点拉出多条普通边实现稳定并发（Fan-out），并在汇聚质检节点（Fan-in）自动同步。
4. **并发状态归约防覆盖**：多路并行节点共同写入的日志列表与 Token 计量列表，必须在 `State` 中使用 `Annotated[List[...], operator.add]` 声明归约器，禁止普通 `List` 覆盖写。

## 二、 延迟与稳定性工程规范

- **超时与重试熔断**：LLM 客户端配置 `timeout=20, max_retries=1`（避免接口偶发抖动时默认 60s×3 次导致长达 3 分钟假死）。
- **外部采集缓存**：高频且变动慢的数据（如口碑评分、元数据）用本地 SQLite 按 TTL（如 7 天）缓存，重复查询毫秒级返回。
- **有界条件回环**：质检不通过触发补搜（如扩大搜索半径）时，必须在 `State` 中维护 `retry_count`，严格限制回环次数（`retry_count < 1`），防止死循环。
- **AgentOps 精确计量**：从每次 LLM 响应的 `usage_metadata` 提取真实 `input_tokens` / `output_tokens`，追加写入 `logs/agent_runs.jsonl`，便于后续 Pandas 复盘耗时与成本。
- **Jupyter 调试防缓存坑**：修改 `state.py` Schema 后，在 Notebook 中必须按依赖顺序执行 `importlib.reload`（`state` → `nodes` → `graph`），否则 LangGraph 会按旧 Schema 静默丢弃新增字段。

## 三、 参考代码模板

需要查看可复用的 `State` 归约声明、中转并发 `StateGraph` 编排与 JSONL Token 日志记录实现时，读取 [references/state-and-graph-template.md](./references/state-and-graph-template.md)。
