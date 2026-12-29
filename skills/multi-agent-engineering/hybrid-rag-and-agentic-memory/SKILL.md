---
name: hybrid-rag-and-agentic-memory
description: >-
  高召回混合检索增强生成（Dense + BM25 RRF 融合 + Rerank）与抗幻觉三层 Agent 记忆架构工程指南。涵盖：结构感知上下文切片（Contextual Breadcrumb Chunking）、双路混合检索 RRF 倒数秩融合、Cross-Encoder 重排相关性熔断门禁、强制引用溯源拒答契约、带时间指数衰减与冲突合并（ADD/SUPERSEDE）的长期记忆治理、以及检索层 Recall@K / MRR / NDCG@K 离线评测。每当用户搭建企业知识库 RAG、解决纯向量检索漏召回专有名词/型号、或为智能体设计跨会话长期记忆系统时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: multi-agent-engineering
  version: "1.0.0"
---

# 混合检索增强（Hybrid RAG）与抗冲突 Agent 分层记忆架构

攻克“固定字数暴力切片劈断表格代码块、纯向量 Embedding 搜不到精确报错码与型号、硬塞低分无关片段诱导模型胡编、长期记忆新旧事实相互打架”四大知识与记忆难题。

## 一、 高精度 Hybrid RAG 四步标准流水线

```text
[1. 面包屑结构化切片] ──► [2. Dense 语义 + BM25 词法双路并发召回 Top-50]
                                            │
[4. 引用锚定生成 / 低分拒答门禁] ◄── [3. RRF 倒数秩融合 + Reranker 精排 Top-6]
```

### 1. 结构感知切片与面包屑上下文注入（Contextual Chunking）
- **边界保护**：按 Markdown 标题层级、空行段落、代码块围栏（```` ``` ````）与完整表格切分，**绝不把表头与数据行劈成两半**。
- **前置面包屑锚点**：切片入库做 Embedding 与 BM25 索引前，在正文顶部前置拼入文档元信息头：`[文档: 支付网关规范 v2.4 | 章节: 3.2 退款幂等错误码]`，彻底解决子片段内“它/该接口/上述阈值”指代丢失问题。

### 2. 双路召回与 RRF 倒数秩融合（免调参跨模态对齐）
稠密向量（Dense）擅长同义语义泛化，但对精确 SKU 编号、异常栈码、人名缩写极易漂移；必须并行跑一路 **BM25 稀疏词法检索**，并用 **Reciprocal Rank Fusion（RRF）** 合并不受量纲差异干扰：
$$\text{Score}_{\text{RRF}}(d) = \sum_{m \in \{\text{dense}, \text{bm25}\}} \frac{w_m}{k + \text{rank}_m(d)}, \qquad k = 60$$
- 无需对余弦相似度 `[0.65, 0.88]` 与 BM25 无上界得分 `[3.2, 24.7]` 做脆弱的 Min-Max 归一化，双路同时靠前的文档自动获得非线性共振提权。

### 3. Cross-Encoder 精排与最低相关性熔断
- 从 RRF 候选前 `30~50` 条用 Cross-Encoder Reranker（如 `bge-reranker-v2-m3`）重算交互相关性，仅截取 **`Top 5 ~ 8`** 送入 LLM；
- **空召回熔断红线**：若 Top-1 精排得分低于相关性下限阈值 $\tau_{\text{min}}$，直接走“知识库暂无依据”拒答或触发 Query Rewrite 二次改写检索，**严禁把 Top-5 无关噪声塞进 Prompt 逼模型强行脑补**。

---

## 二、 Agent 三层记忆治理（防膨胀与防事实冲突）

| 记忆层级 | 生命周期与存储载体 | 检索与写入防冲突准则 |
| :--- | :--- | :--- |
| **短期工作记忆** | 当前会话上下文窗口 | 保留最近原始交互与已激活工具摘要，超水位触发锚点折叠 |
| **情景记忆（Episodic）** | 跨会话历史事件（向量 + 时间戳 JSONL） | 相关性乘以**时间指数衰减因子**：$S_{\text{mem}} = S_{\text{sim}} \cdot \exp(-\lambda \cdot \Delta t_{\text{days}})$ |
| **语义事实记忆（Semantic）** | 用户偏好、环境契约（结构化 KV / 实体槽位） | 写入前先检索同类旧槽位，显式执行 `ADD / SUPERSEDE（覆盖旧事实并归档） / NOOP`，严禁追加两条互斥偏好 |

---

## 三、 直接调用 RRF 融合、衰减记忆与 RAG 离线评测脚本

在改切片大小或换 Embedding 模型前，必须先跑离线检索基准（**Recall@K、MRR、NDCG@K**），切忌凭肉眼试两条 Query 拍脑袋上线。直接调用内置纯 Python 引擎 [scripts/rrf_fusion_and_rag_eval.py](./scripts/rrf_fusion_and_rag_eval.py)：
- `weighted_rrf_fusion(ranked_lists, weights=None, k=60, top_n=10)`：多路召回加权 RRF 融合排序
- `score_memories_with_time_decay(memories, half_life_days=30.0)`：融合语义相似度、重要度与半衰期指数衰减的情景记忆重排
- `evaluate_retrieval_metrics(queries_ranked_docs, queries_gold_docs, k=5)`：精确计算 `Recall@K`、`MRR@K` 与分级/二元 `NDCG@K`
