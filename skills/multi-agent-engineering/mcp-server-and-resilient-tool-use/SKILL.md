---
name: mcp-server-and-resilient-tool-use
description: >-
  生产级 Model Context Protocol (MCP) Server 架构与自愈型 Agent 工具（Tool-Use）工程设计规范。涵盖：工作流复合工具 vs 原子 API 粒度权衡、命名空间前缀与低 Token 扁平 JSON Schema 压缩、列表/日志查询强制分页与体积断路器、引导 Agent 自我修正的可行动错误提示（Actionable Error Guidance）、stdio 零 stdout 污染铁律及 10 题端到端验收闭环。每当用户开发 MCP Server、为 Agent 封装 Function Calling 工具集、或排查工具调用死循环与上下文撑爆问题时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: multi-agent-engineering
  version: "1.0.0"
---

# 生产级 MCP Server 构建与自愈型 Agent 工具设计规范

把“把传统 REST API 一比一硬搬给大模型、一次返回 80KB JSON 撑爆上下文、甩出冷冰冰 `Error 400` 逼得 Agent 死循环瞎试”的脆弱工具层，重构为以 Agent 认知为中心的自愈工具系统。

## 一、 面向 Agent 认知的五大工具设计红线

1. **工作流聚合优于碎片化 REST 镜像**：
   - 不要把需要连续串行调用 4 次才能办成一件事的底层接口原样暴露（白白消耗 4 轮推理延迟与重复上下文税）；围绕高频业务意图封装**复合工作流工具**（如 `issue_triage_and_assign`），仅保留必要的底层只读查询作兜底。
2. **命名空间前缀与扁平 Schema（单工具 `< 250 Tokens`）**：
   - 统一采用 `<domain>_<verb>_<resource>` 蛇形命名（如 `warehouse_query_metrics`、`feishu_send_card`），防止多 MCP Server 并发挂载时工具重名冲突；
   - **拍平嵌套结构**：避免三层以上嵌套对象与复杂 `anyOf / oneOf` 联合类型；用 `Literal["day", "week", "month"]` 强枚举收窄模型猜参空间。
3. **强制分页与响应体积断路器（Output Circuit Breaker）**：
   - 任何列表、搜索、SQL 查询或日志读取工具，必须内置 `limit`（默认 `20`，硬上限 `100`）与 `cursor / offset`；
   - 响应序列化前检查字符/字节长度（建议单次返回硬上限 `12,000` 字符）：超限时自动截断并在末尾附带确定性导航元数据 `{"truncated": true, "returned_count": 20, "total_count": 340, "next_offset": 20, "hint": "Narrow filter or advance next_offset"}`。
4. **可行动自愈错误（Actionable Self-Healing Errors）**：
   - ❌ **低劣报错**：`{"error": "Invalid department_id: 99"}`（Agent 只能继续盲猜 98、100）。
   - ✅ **自愈报错**：捕获异常后返回结构化文本——指明失败字段、合法格式示例、以及**下一步应先调用哪个前置查询工具获取合法值**（如 `"department_id '99' not found. Call org_list_departments first to retrieve valid IDs."`）。
5. **传输层安全与幂等护栏**：
   - **stdio 零污染铁律**：基于 `stdio` 通信的 MCP Server **绝对禁止**在业务代码或第三方库中使用 `print()` 向 `stdout` 输出任何日志（会直接撕裂 JSON-RPC 帧导致断连），所有日志一律定向至 `sys.stderr`；
   - 高风险变更/删除工具必须提供 `dry_run: bool = False` 预览开关或 `idempotency_key` 防重放。

---

## 二、 四阶段标准化交付流水线

1. **接口规划与 Schema 预算审计**：梳理核心用户场景，控制单个 MCP Server 暴露工具总数在 **`5 ~ 15` 个**以内（工具过多会显著拉低模型路由准确率），并用脚本审计 Schema Token 开销。
2. **强类型实现（Python `FastMCP` / TypeScript `@modelcontextprotocol/server`）**：利用 Pydantic `Field(description=...)` 写清参数量纲（如 ISO-8601 时区、货币单位分/元）。
3. **协议与沙箱自检**：验证 `stderr` 日志隔离、超时取消保护、路径穿越拦截（`Path.resolve()` 校验根目录前缀）及分页截断。
4. **10 题真实盲测验收**：编写 10 道覆盖“正常多步串联、模糊查询分页、非法参数自愈纠错、越权拦截”的端到端测试任务验证 Agent 一次调通率。

---

## 三、 附带资源索引

- **工具集 JSON Schema Token 膨胀与分页合规静态审计器**：[scripts/mcp_schema_auditor.py](./scripts/mcp_schema_auditor.py)
- **FastMCP 自愈报错、体积断路器与 stdio 安全标准模板**：[references/fastmcp-resilient-template.md](./references/fastmcp-resilient-template.md)
