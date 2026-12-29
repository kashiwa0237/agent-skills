# TRL 与 Unsloth 生产级微调/对齐代码配方

## 1. QLoRA SFT 标准配置（Completion-Only Loss + 全线性层挂载）

```python
from datasets import load_dataset
from unsloth import FastLanguageModel
from trl import SFTConfig, SFTTrainer

model, tokenizer = FastLanguageModel.from_pretrained(
    model_name="Qwen/Qwen2.5-7B-Instruct",
    max_seq_length=4096,
    load_in_4bit=True,
)

model = FastLanguageModel.get_peft_model(
    model,
    r=32,
    lora_alpha=64,
    lora_dropout=0,
    target_modules=[
        "q_proj", "k_proj", "v_proj", "o_proj",
        "gate_proj", "up_proj", "down_proj",
    ],
    use_gradient_checkpointing="unsloth",
    random_state=42,
)

sft_args = SFTConfig(
    output_dir="./outputs/sft-lora",
    per_device_train_batch_size=2,
    gradient_accumulation_steps=8,
    num_train_epochs=2,
    learning_rate=1.5e-4,
    lr_scheduler_type="cosine",
    warmup_ratio=0.03,
    bf16=True,
    optim="paged_adamw_8bit",
    completion_only_loss=True,
    packing=False,
    logging_steps=10,
    save_strategy="epoch",
)

dataset = load_dataset("json", data_files="train_sft_clean.jsonl", split="train")
trainer = SFTTrainer(
    model=model,
    processing_class=tokenizer,
    train_dataset=dataset,
    args=sft_args,
)
trainer.train()
```

---

## 2. DPO 偏好对齐防崩塌配置（低学习率 + NLL 锚定）

```python
from trl import DPOConfig, DPOTrainer

# 基于已完成 1 Epoch 格式校准的 SFT LoRA 模型继续训练；ref_model=None 时自动复用未挂 LoRA 的冻结基座，零额外权重显存！
dpo_args = DPOConfig(
    output_dir="./outputs/dpo-aligned",
    beta=0.15,
    rpo_alpha=0.1,  # 掺入轻量 Chosen NLL 防止 chosen/rejected 概率同步坍塌
    per_device_train_batch_size=1,
    gradient_accumulation_steps=16,
    num_train_epochs=1,
    learning_rate=2e-6,  # 比 SFT 低约两个半数量级至一个数量级
    lr_scheduler_type="cosine",
    warmup_ratio=0.1,
    max_length=4096,
    max_prompt_length=2048,
    bf16=True,
    optim="paged_adamw_8bit",
    logging_steps=10,
)

trainer = DPOTrainer(
    model=model,
    ref_model=None,
    args=dpo_args,
    train_dataset=dpo_dataset,
    processing_class=tokenizer,
)
trainer.train()
```

---

## 3. GRPO 确定性规则奖励配方（适合严格 JSON / 代码 / 数学）

```python
import json
from trl import GRPOConfig, GRPOTrainer

def strict_json_schema_reward(completions, **kwargs) -> list[float]:
    rewards = []
    for comp in completions:
        text = comp[0]["content"] if isinstance(comp, list) else str(comp)
        try:
            obj = json.loads(text)
            has_keys = all(k in obj for k in ("reasoning", "decision", "confidence"))
            rewards.append(1.0 if has_keys else 0.3)
        except Exception:
            rewards.append(0.0)
    return rewards

grpo_args = GRPOConfig(
    output_dir="./outputs/grpo-structured",
    learning_rate=5e-6,
    num_generations=6,  # 每个 Prompt 组内采样 G=6 条轨迹算相对优势，无需 Critic 模型
    per_device_train_batch_size=6,
    gradient_accumulation_steps=4,
    max_completion_length=1024,
    bf16=True,
)
```
