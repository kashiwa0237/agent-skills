---
name: llm-sft-lora-and-dpo-alignment
description: >-
  大模型参数高效微调（LoRA/QLoRA SFT）与后训练偏好对齐（DPO/SimPO/GRPO）防崩塌工程指南。涵盖：开训前精确显存（VRAM）四维预算核算、SFT 数据集去重与评测集反污染审计、Completion-Only Loss 掩码与 Chat Template EOS 闭合防无限复读、全线性层 LoRA 秩与学习率配置、以及 DPO 对数概率同步坍塌抑制与可验证规则奖励 GRPO 选型。每当用户准备微调开源大模型（Qwen/Llama/DeepSeek 等）、排查微调 OOM/复读/遗忘或设计 DPO/GRPO 偏好对齐流水线时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: llm-training-and-serving
  version: "1.0.0"
---

# 大模型高效微调（SFT/QLoRA）与偏好对齐（DPO/GRPO）工程指南

拒绝“盲目设 batch_size 开训直接 OOM、把 User Prompt 一起算进交叉熵 Loss、漏配 EOS 导致模型无限复读、DPO 学习率照抄 SFT 训崩基座”四大后训练事故。

## 一、 微调与对齐路线选型决策树

1. **先问是否真需改权重**：领域知识缺失优先上 **Hybrid RAG**；输出格式不稳优先上 **Structured Output + Few-Shot**；仅当需要内化特定风格腔调、蒸馏高阶推理链到小尺寸模型（如 7B/14B）、或固化私域指令契约时启动微调。
2. **三阶段对齐分工**：
   - **SFT（监督微调）**：教会模型领域指令遵循与目标模板格式（通常 `1~3 Epochs`，过多必过拟合灾难性遗忘）。
   - **DPO / SimPO（离线成对偏好对齐）**：修正主观文风、安全拒答边界与细微偏好；**严禁跳过分布对齐直接拿异分布偏好对硬刷 Base 模型**（须先经轻量 SFT 或使用模型自身采样构造 On-Policy 正负对）。
   - **GRPO（组相对策略优化）**：针对**有确定性自动验证器**的任务（数学求解、代码单测通过、严格 JSON/XML Schema 遵从），无需 Critic 价值网络即可省下一半 RL 显存实现推理跃升。

---

## 二、 五条核心训练红线与数学预算

### 1. 开训前四维显存（VRAM）精确预估
单卡训练峰值显存由四部分叠加（设基座参数量 $P$，可训练参数量 $P_{\text{train}}$）：
$$\text{VRAM}_{\text{total}} \approx M_{\text{weights}} + M_{\text{grad}} + M_{\text{optim}} + M_{\text{activations}} + M_{\text{cuda\_ctx}}$$
- **模型权重 $M_{\text{weights}}$**：BF16 全量为 $2P$ 字节；QLoRA NF4 4-bit（含双重量化开销）约为 $0.55P$ 字节。
- **梯度 + 优化器状态**：LoRA 仅针对 $P_{\text{train}}$（通常占总参数 `0.5%~2%`），32-bit AdamW 占 $(2 + 8) P_{\text{train}}$ 字节，8-bit Paged AdamW 降至 $(2 + 2) P_{\text{train}}$ 字节。
- **长序列激活显存救命三件套**：序列长度 $> 2048$ 时激活值随序列增长剧烈膨胀，必须同时开启 **FlashAttention-2 + Gradient Checkpointing（重计算省 60%+ 激活显存） + 梯度累积（`micro_batch_size=1~2`）**。
- 开训前直接运行 [scripts/vram_and_dataset_auditor.py](./scripts/vram_and_dataset_auditor.py) 核算硬件可行性。

### 2. SFT 数据掩码与模板闭合铁律
- **强制 `completion_only_loss`**：将 `system` 与 `user` 轮次的所有 Token `labels` 设为 `-100`，仅对 `assistant` 回复（及推理 `<think>` 块）计算 Loss，防止模型死记硬背用户千奇百怪的提问措辞。
- **EOS 闭合防复读**：严禁将 `pad_token` 直接设为 `eos_token` 后又在 Collator 中把所有等于 `pad_token_id` 的位置全部抹成 `-100`——这会导致句末真正的 `<|im_end|>` / `<eos>` 被屏蔽学不到停止信号，微调后必现无限复读！必须使用独立 `<pad>` 或仅屏蔽最后一个 EOS 之后的填充段。
- **Packing 防跨样本注意力串味**：开启 `packing=True` 拼接短样本提速时，必须配合 FlashAttention varlen `position_ids` 重置，避免后一条指令偷看前一条样本上文。

### 3. LoRA 模块挂载与超参黄金区间
- **全线性层挂载**：实证表明同时挂载 Attention 与 MLP 全部 7 个投影层（`q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj`）显著优于仅挂 `q_proj, v_proj`，在 QLoRA 下几乎逼近全量微调效果。
- **超参基准**：常用 `r = 16 ~ 64`，`lora_alpha = r` 或 `2r`，`lora_dropout = 0`（配合 Unsloth 内核加速）或 `0.05`，SFT 学习率 `1e-4 ~ 2e-4`（Cosine 衰减，`warmup_ratio=0.03`）。

### 4. DPO 防概率坍塌守则
- **学习率降一阶**：DPO 学习率必须压低至 **`5e-7 ~ 5e-6`**（比 SFT 低 20~50 倍），温度系数 $\beta \in [0.1, 0.3]$。
- **盯紧 `rewards/margins` 与 `logps/chosen`**：健康训练下 Margin 稳步上升且 `logps/chosen` 保持平稳；若 `chosen` 与 `rejected` 对数似然同步暴跌，说明模型正通过输出乱码规避惩罚，需掺入微量 SFT NLL 辅助损失（如 `rpo_alpha=0.1`）并清洗 `chosen == rejected` 或长度严重失衡的脏偏好对。

---

## 三、 附带脚本与配置配方

- **显存预算核算与 SFT/DPO JSONL 数据集排雷脚本**：[scripts/vram_and_dataset_auditor.py](./scripts/vram_and_dataset_auditor.py)
- **TRL / Unsloth 生产级 SFT、DPO 与 GRPO 训练配置模板**：[references/trl-unsloth-recipes.md](./references/trl-unsloth-recipes.md)
