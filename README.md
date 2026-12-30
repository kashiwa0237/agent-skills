# Agent Skills

| Skill 名称 | 主要功能 |
| :--- | :--- |
| **[project-feasibility-gate](./skills/product-planning/project-feasibility-gate/SKILL.md)** | 新项目动工前执行竞品调研、难度/可行性/必要性前置把关，避免重复造轮子与高成本踩坑 |
| **[firefox-mv3-amo-ship](./skills/browser-extensions/firefox-mv3-amo-ship/SKILL.md)** | 规避 Firefox Manifest V3 独有暗坑与合规红线，助力 AMO 官方商店一次过审 |
| **[offline-wasm-ocr-web](./skills/browser-extensions/offline-wasm-ocr-web/SKILL.md)** | 解决离线 WebAssembly OCR 在网页场景中的防盗链、深色封面漏检、中文空格与高内存占用问题 |
| **[cjk-ime-safe-overlay-ui](./skills/frontend-ux/cjk-ime-safe-overlay-ui/SKILL.md)** | 保护中文拼音输入法不被打断，实现 Shadow DOM 零侵入高亮与简繁双向等长匹配标注 |
| **[safe-release-and-github-ship](./skills/release-and-ops/safe-release-and-github-ship/SKILL.md)** | 开发/发布双目录隔离、词法级安全去注释、开源前隐私路径审计与终端安全推送 GitHub |
| **[agent-local-to-cloud-ship](./skills/release-and-ops/agent-local-to-cloud-ship/SKILL.md)** | AI Agent 从 Notebook 本地验证到模块化拆分、零密钥打包、Ubuntu systemd 7×24 上线及 PowerShell-GitHub 双向同步 |
| **[langgraph-hybrid-orchestration](./skills/multi-agent-engineering/langgraph-hybrid-orchestration/SKILL.md)** | LangGraph 低成本混合多智能体编排：入口快慢分流、并发 Fan-out/Fan-in、条件回环与 Token 成本监控 |
| **[feishu-websocket-bot-ship](./skills/multi-agent-engineering/feishu-websocket-bot-ship/SKILL.md)** | 飞书 WebSocket 零公网端口长连接机器人开发、Card Schema 2.0 卡片渲染与 Ubuntu systemd 7×24 云端守护部署 |
| **[amap-lbs-commute-toolkit](./skills/multi-agent-engineering/amap-lbs-commute-toolkit/SKILL.md)** | 高德地图 LBS 3 QPS 限流重试客户端、直辖市逆地理兼容、球面距离预筛与四维通勤耗时核算 |
| **[mcp-server-and-resilient-tool-use](./skills/multi-agent-engineering/mcp-server-and-resilient-tool-use/SKILL.md)** | 生产级 MCP Server 构建：工作流复合工具粒度权衡、扁平低 Token Schema、响应体积断路器与可行动自愈错误 |
| **[hybrid-rag-and-agentic-memory](./skills/multi-agent-engineering/hybrid-rag-and-agentic-memory/SKILL.md)** | 混合检索增强（Dense + BM25 RRF 融合 + Rerank 熔断）、抗冲突三层时间衰减 Agent 记忆与 Recall/MRR/NDCG 评测 |
| **[bilibili-video-spoiler-pipeline](./skills/multi-agent-engineering/bilibili-video-spoiler-pipeline/SKILL.md)** | B 站长视频零成本三路搜片、官方字幕探针、多分 P 均匀采样、免费云端 ASR 兜底与多季 Map-Reduce 脱水引擎 |
| **[statistical-scoring-and-maut](./skills/data-decision/statistical-scoring-and-maut/SKILL.md)** | 面向 Agent 决策层的跨平台贝叶斯口碑平滑、基准价区间截尾去噪与 MAUT 多属性效用量化排序 |
| **[duckdb-mysql-analytical-warehouse](./skills/data-decision/duckdb-mysql-analytical-warehouse/SKILL.md)** | 千万级大表 DuckDB 核外确定性分层抽样、MySQL 8.0 四层数仓防错位审计与匿名特征冷启动信号挖掘 |
| **[publication-grade-data-viz](./skills/data-decision/publication-grade-data-viz/SKILL.md)** | 《经济学人》/ Nature 级 Matplotlib 色盲友好学术配色、三段式结论版式与五大因果商业标准图式规范 |
| **[automated-eda-and-leakage-audit](./skills/data-decision/automated-eda-and-leakage-audit/SKILL.md)** | 建模前自动化探索性数据分析（EDA）：主键膨胀核查、MNAR 缺失信号检验、单特征目标穿越雷达、固定切箱 PSI 漂移与矩阵 VIF |
| **[time-series-forecast-and-anomaly](./skills/data-decision/time-series-forecast-and-anomaly/SKILL.md)** | 时序带隔离期 Walk-Forward 滚动回测、Seasonal Naive 基准 MASE/WAPE 评估、周期残差 Hampel-MAD 与双向 CUSUM 变点检测 |
| **[ab-testing-and-econometric-causal](./skills/causal-and-uplift-ml/ab-testing-and-econometric-causal/SKILL.md)** | A/B 实验随机性三重门禁（SRM/SMD/AUC）、曝光不依从 2SLS 工具变量修正、CUPED 省流与交互项 HTE 检验 |
| **[uplift-modeling-and-counterfactual-dl](./skills/causal-and-uplift-ml/uplift-modeling-and-counterfactual-dl/SKILL.md)** | 偏斜分流 RF X-Learner、极低转化率 PyTorch DragonNet 反事实网络、睡狗人群剔除与相对 ROI 预算模拟 |
| **[llm-sft-lora-and-dpo-alignment](./skills/llm-training-and-serving/llm-sft-lora-and-dpo-alignment/SKILL.md)** | 大模型 QLoRA/SFT 微调与 DPO/GRPO 偏好对齐：四维 VRAM 显存精确预算、Completion-Only 掩码防复读与脏样本反污染审计 |
| **[llm-eval-benchmark-and-vllm-serve](./skills/llm-training-and-serving/llm-eval-benchmark-and-vllm-serve/SKILL.md)** | LLM-as-a-Judge 双向交换位置消偏与 Bootstrap 置信区间评测、FP8/AWQ 量化选型及 vLLM GQA KV-Cache 并发容量规划 |
| **[context-and-prompt-architecture](./skills/prompt-and-dialogue-engineering/context-and-prompt-architecture/SKILL.md)** | 生产级 Context Engineering：Prefix KV-Cache 静态前缀保护、首尾注意力排版、先推理后落槌 Schema 与词法级 JSON 自修复 |
| **[multi-turn-dialogue-and-anti-drift](./skills/prompt-and-dialogue-engineering/multi-turn-dialogue-and-anti-drift/SKILL.md)** | 多轮对话防遗忘三层上下文压缩、信息增益驱动渐进式槽位追问、反谄媚（Anti-Sycophancy）立场核验与间接注入沙箱护栏 |
