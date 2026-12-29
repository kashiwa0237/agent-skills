---
name: statistical-scoring-and-maut
description: >-
  面向 AI Agent 决策层的应用统计数据清洗与多属性量化排序工具包。包含：跨平台量纲统一与贝叶斯收缩平滑评分（防止小样本刷分虚高）、基于基准价截尾区间的离群异常报价清洗与中位数稳健估计、以及 MAUT 多属性效用排序（对数时间贴现效用 + 金钱节省效用 + 场景动态权重 + 口碑不确定性试错加成）。每当用户需要在 Agent 推荐/比价/决策系统中做去噪清洗、科学口碑打分或多目标综合排序时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: data-decision
  version: "1.0.0"
---

# Agent 决策层统计清洗、贝叶斯口碑平滑与 MAUT 效用排序

把“让 LLM 凭感觉拍脑袋排序”升级为可解释、可复现、抗脏数据的确定性统计决策引擎。

## 一、 三大核心统计方法

### 1. 跨平台贝叶斯收缩平滑（防小样本刷分）
- **统一量纲**：将各平台评分统一折算到 10 分制（如千分制推荐值 ÷ 100）。
- **加权原始均值**：按各平台评价人数 $v_i$ 计算总样本量 $v = \sum v_i$ 与样本加权均分 $R$。
- **贝叶斯收缩公式**（默认先验基线 $C = 7.3$，平滑阈值 $m = 500$）：
  $$WR = \frac{v}{v + m} \cdot R + \frac{m}{v + m} \cdot C$$
- 样本量极小时向先验均值 $C$ 强收缩；样本量极大时几乎完全保留真实均分 $R$。

### 2. 基准价区间截尾 + 中位数稳健估价（防异常低价脏数据）
- 抓取外部电商/服务报价列表后，以官方定价/行业基准价 $P_0$ 构建合法区间 $[0.22 P_0,\ 1.60 P_0]$。
- 剔除落在区间外的极端异常值（如引流低价、盗版残卷、溢价乱报），对有效样本取 **中位数（Median）** 而非均值，抵抗长尾离群干扰。

### 3. MAUT 多属性效用排序（时间 × 成本 × 风险偏好）
- **对数时间贴现效用**（刻画边际等待痛苦递减，$h$ 为等待小时数）：
  $$U_{\text{time}}(h) = \frac{100}{1 + 0.35 \ln(1 + 2h)}$$
- **金钱节省效用**（0 元记 100 分，随占基准价比例线性递减并截断在 $[5, 100]$）：
  $$U_{\text{cost}}(p) = \text{clip}\left(100 - 55 \cdot \frac{p}{P_0},\ 5,\ 100\right)$$
- **动态权重与风险试错加成**：根据用户偏好动态切换 $(w_{\text{time}}, w_{\text{cost}})$；当目标贝叶斯分低于阈值或样本不足（踩雷风险高）时，自动为免费/零沉没成本渠道增加 `trial_bonus`。

## 二、 直接调用附带脚本

本技能已封装零第三方依赖的纯 Python 实现 [scripts/scoring_engine.py](./scripts/scoring_engine.py)，提供以下确定性函数：
- `compute_bayesian_rating(platforms, prior_m=500, prior_c=7.3)`
- `clean_outlier_prices(raw_prices, base_price, low_ratio=0.22, high_ratio=1.60)`
- `time_utility_score(hours)` / `cost_utility_score(cost, reference_price)`
- `rank_options_maut(options, reference_price, preference="综合均衡", bayesian_score=7.5, sample_votes=500)`
