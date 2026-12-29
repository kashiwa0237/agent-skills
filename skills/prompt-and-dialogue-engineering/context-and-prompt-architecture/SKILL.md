---
name: context-and-prompt-architecture
description: >-
  生产级上下文工程（Context Engineering）、高缓存命中率系统提示词排版与零崩溃结构化输出自修复规范。涵盖：对抗 Lost-in-the-Middle 的首尾注意力布局、保护 Prefix KV-Cache 的静态前置于动态后置铁律、XML 标签物理隔离指令与不可信文本、边界难例 Few-Shot 设计、先推理后落槌（Reasoning-Before-Verdict）字段顺序设计、以及大模型脏包裹/残缺 JSON 词法级确定性自修复。每当用户编写或调优大模型 System Prompt、设计高可靠信息抽取/分类对话指令、或解决 JSON 结构化输出偶发解析崩溃时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: prompt-and-dialogue-engineering
  version: "1.0.0"
---

# 生产级 Context Engineering、提示词架构与结构化输出自修复

把“把动态时间戳写在 System Prompt 第一行废掉全部 KV-Cache、指令和参考长文混成一锅粥被中段遗忘、JSON 偶发多一个尾逗号直接炸崩下游管线”的作坊式调优，升级为确定性上下文工程架构。

## 一、 高命中、抗遗忘的四段式上下文排版铁律

大模型在长文本上存在显著的 **U 型注意力分布（首段与末段注意力最强，中段召回衰减）**，且现代推理引擎（vLLM / Anthropic / OpenAI / DeepSeek）均按**完全一致的前缀 Token 序列**命中 Prefix Cache（省 50%~90% 输入成本与首字延迟）。因此上下文必须严格按以下从静到动的顺序拼装：

```text
[1. 静态系统角色 + 全局硬约束 + 工具 Schema]   <-- 100% 静态不变，永久驻留 Prefix KV-Cache！
[2. 静态边界难例 Few-Shot 示范 (<examples>)]   <-- 静态或按路由桶固定，继续共享前缀缓存
[3. 动态检索文档 / 历史数据 (<reference_data>)] <-- 放中段，必须用带编号的 XML 标签包裹隔离
[4. 当前用户输入 (<user_input>) + 核心输出契约复申] <-- 紧贴生成起点，吃满尾部最高注意力权重！
```

- ❌ **破缓存大忌**：严禁在 System Prompt 开头插入精确到秒的 `Current time: 2026-12-29 17:28:20` 或随机 `request_id`！若需时间感知，仅注入**日期粒度**或将精确时间戳下沉至末尾用户消息元数据块。

---

## 二、 提升指令遵循率与推理准确率的四大设计模式

1. **XML 强边界与正向可量化约束**：
   - 用 `<instructions>`、`<reference_data>`、`<user_input>` 明确划界；
   - 把模糊否定禁令（“不要写得太啰嗦、不要胡编”）改写为正向可核验标准（“每条结论不超过 35 字，且必须在句末以 `[Doc-ID]` 标注出处；若 `<reference_data>` 未提及，直接输出 `INSUFFICIENT_EVIDENCE`”）。
2. **先推理后拍板（Reasoning-Before-Verdict 字段排序）**：
   - 自回归模型逐 Token 从左向右采样：若 JSON Schema 第一个字段就是 `"verdict": "APPROVE"`，模型被迫在零思考状态下先瞎猜结论，随后在 `"explanation"` 字段里强行替错误结论圆谎！
   - **铁律**：Schema 字段顺序必须把 `"evidence_quotes"` 与 `"step_by_step_check"` 排在最前，把最终分类/打分字段 `"final_decision"` 排在**最后一个键**。
3. **Few-Shot 只放边界难例与合法拒答例**：
   - 删掉凑数的简单样本（浪费 Token 且诱发表面格式模仿偏置）；精心挑选 `2 ~ 3` 个最易混淆的**边界判例（Edge Cases）** + **1 个信息不足拒答判例**。
4. **结构化输出双层容错防崩溃**：
   - 即使开启 JSON Mode，长输出截断或开源微调模型仍可能吐出 ```` ```json ```` 围栏、前置寒暄语、尾随逗号（Trailing Comma）、未转义换行或单引号字典；
   - 先过**零 Token 词法自修复器**（剥离围栏、平衡括号、清理非字符串区尾逗号），仍通不过 Pydantic Schema 校验时，仅将**精简字段级报错信息**回传模型做至多 `1` 次定向修补。

---

## 三、 直接调用提示词架构审计与 JSON 词法自修复脚本

本技能内置零第三方依赖的纯 Python 工具 [scripts/structured_output_repair.py](./scripts/structured_output_repair.py)：
- `lint_prompt_architecture(system_prompt, user_template)`：自动检测开头动态时间戳破缓存隐患、缺少 XML 边界隔离、以及 Schema 结论字段前置反模式
- `extract_and_repair_json(raw_llm_output)`：从夹杂寒暄、Markdown 代码块、尾随逗号、注释及轻度截断未闭合括号的大模型输出中安全还原合法 Python 对象
