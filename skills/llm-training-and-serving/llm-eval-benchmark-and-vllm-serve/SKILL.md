---
name: llm-eval-benchmark-and-vllm-serve
description: >-
  大模型离线无偏评测基准（LLM-as-a-Judge 位置/长度偏置消融）与 vLLM 高并发量化推理部署规划指南。涵盖：双向交换成对盲测（Position-Swap Debiasing）、Bootstrap 配对胜率置信区间与冗长惩罚审计、FP8/AWQ/GGUF 量化选型矩阵、PagedAttention GQA KV-Cache 单 Token 字节精确推导与并发容量规划、以及 Prefix Caching 优化 TTFT/TPOT 压测门禁。每当用户需要评测对比新旧模型/提示词效果、搭建 LLM-as-a-Judge 打分流水线、或用 vLLM 规划显卡量化部署并发容量时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: llm-training-and-serving
  version: "1.0.0"
---

# 大模型无偏离线评测与 vLLM 高并发量化推理部署

杜绝“单向排位让裁判大模型偏袒第一个选项、把废话更长的回复误判为更优、不核 KV-Cache 显存盲目设 `max-model-len=131072` 引发线上并发 OOM”三大评测与上线事故。

## 一、 LLM-as-a-Judge 无偏评测三板斧

1. **强制双向位置交换消偏（Position-Swap Protocol）**：
   - 裁判模型存在显著首尾位置偏置。对每一道评测题 $i$，必须分别以 `(Response_A, Response_B)` 与 `(Response_B, Response_A)` 独立打分两次（`temperature=0`）：
     - 仅当两次均指向同一模型（如第一次判 1 胜且第二次判 2 胜）才记为有效胜出（**Consistent Win**）；
     - 若两次均选第一个位置或均选第二个位置，直接强制归为平局（**Position-Biased Tie**），并记录裁判的 `position_inconsistency_rate`（若 `> 25%` 说明评分 Rubric 过于含糊，需细化拆解扣分点）。
2. **长度冗长偏置审计（Verbosity Penalty）**：
   - 统计胜出样本与落败样本的长度比值 `len(winner) / len(loser)`；评分指令必须显式声明“在事实完整度相同时，精炼直击重点者优先，无信息增量的套话列表应扣分”。
3. **Bootstrap 配对胜率置信区间（拒绝伪涨点）**：
   - 评测集样本量 $N < 300$ 时，单次 `52% vs 48%` 极可能是随机噪声。记每题得分为 $s_i \in \{+1\ (\text{A胜}),\ 0\ (\text{平}),\ -1\ (\text{B胜})\}$，必须执行 `B = 2000` 次有放回 Bootstrap 抽样，仅当 **净胜率 $\Delta W$ 的 95% 置信区间下界 `> 0`** 时才批准新模型/新 Prompt 全量发布。

---

## 二、 量化选型与 vLLM KV-Cache 容量精确规划

### 1. 生产环境量化格式决策表

| 量化方案 | 权重精度 | 适用硬件 | 精度损失与吞吐特征 |
| :--- | :---: | :--- | :--- |
| **FP8 (W8A8)** | 8-bit 浮点 | H100 / H20 / L40S / RTX 4090 (Ada/Hopper) | **生产首选**：原生 Tensor Core 加速，精度近乎无损（`<0.3%`），吞吐较 BF16 提升 1.6~2.0× |
| **AWQ / GPTQ-Marlin** | 4-bit 整型 | A10 / A100 / RTX 3090~4090 | **显存受限首选**：激活感知保护显著权重通道，配合 vLLM Marlin 内核单卡可跑更大尺寸模型 |
| **GGUF (`Q4_K_M` / `Q5_K_M`)** | 4~5 bit | 本地 CPU / Apple M 系列统一内存 | 适合 `llama.cpp` / Ollama 单用户端侧推理，**不建议**用于高并发服务端 Continuous Batching |

### 2. GQA KV-Cache 单 Token 字节公式与并发上限
在 vLLM 中，扣除模型静态权重与约 `1.5~2.5 GiB` CUDA Graph / 激活工作区后，剩余显存全部划为 PagedAttention KV-Cache 块池。**每个上下文 Token 占用的 KV 显存精确公式为**：
$$\text{Bytes}_{\text{KV/token}} = 2 \times L_{\text{layers}} \times H_{\text{kv\_heads}} \times d_{\text{head}} \times B_{\text{kv\_dtype}}$$
- 注：因子 `2` 对应 Key 与 Value 两个张量；采用 GQA（分组查询注意力）的模型此处代入 **`num_key_value_heads`** 而非总注意力头数（例如 32 总头 / 4 KV 头直接节省 **8 倍** KV 显存！）；开启 `--kv-cache-dtype fp8`（$B_{\text{kv\_dtype}}=1$）可在 BF16（$B=2$）基础上再将最大并发上下文容量翻倍。
- **线上启动必配优化**：
  - `--enable-prefix-caching`：当多智能体或多轮对话共享长 System Prompt / 工具 Schema（如 3,000+ Tokens）时，自动复用首段 KV 物理块，**首字延迟（TTFT）直降 60%~85%**；
  - 将 `--max-model-len` 按业务真实 P99 上下文长度收紧（如 `16384` 而非盲目开满 `131072`），防止单条异常超长请求吸干整个 KV 池阻塞其他并发请求。

---

## 三、 直接调用评测消偏与容量计算脚本

本技能附带纯 Python 确定性工具 [scripts/llm_judge_and_kv_calc.py](./scripts/llm_judge_and_kv_calc.py)：
- `evaluate_debiased_pairwise(paired_verdicts, n_bootstrap=2000, seed=42)`：输入正反序双盲判词，自动消融位置偏置并输出净胜率、长度偏置比与 95% Bootstrap 置信区间
- `plan_vllm_kv_capacity(...)`：精确计算模型权重占用、单 Token KV 字节数、可用总 KV Token 池及目标平均上下文长度下的安全并发请求数
