---
name: uplift-modeling-and-counterfactual-dl
description: >-
  个体级因果增益建模（Uplift / CATE）、PyTorch 深度反事实神经网络与精细化人群预算 ROI 决策指南。覆盖：防概率校准崩塌铁律（严禁 SMOTE 与结果平衡权重）、85:15 偏斜分流下的倾向加权 X-Learner 选型、0.29% 极端稀疏转化下的共享表征 TARNet / DragonNet（1:1 组间逆倾向梯度平衡 + 独立早停验证集监控）、Qini 系数与十分位睡狗反感人群（Sleeping Dogs）剔除、以及无单价假设下的等成本相对 ROI 帕累托预算优化。每当用户构建智能发券/广告定向投放/用户促活留存增益模型或做预算 ROI 测算时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: causal-and-uplift-ml
  version: "1.0.0"
---

# 因果增益建模（Meta-Learners vs. Deep Counterfactuals）与预算 ROI 决策

从传统“谁转化率高就给谁发券/投广告（浪费在自然转化铁粉上）”跃迁到“谁因策略干预产生的**净增量** $\tau(x) = P(Y=1 \mid X=x, T=1) - P(Y=1 \mid X=x, T=0)$ 最大就投给谁”。

## 一、 算法架构条件选型路由树（Conditional Routing）

```text
目标指标与实验分流形态是什么？
├── 1. 必建商业基准靶子 ──► 叶节点平滑随机森林响应模型（Response Baseline，配 TreeSHAP 校验特征方向）
├── 2. 中高频结果（基线率 ≥ 2%）+ 不对称分流（如 85:15 小对照组）
│      ├── ❌ 避开 T-Learner（小对照组独立建树方差爆炸）与 S-Learner（分组列 T 被随机特征子空间淹没）
│      └── ✅ 首选 RF X-Learner（按倾向得分 g(x)=0.85 高权重采信由大实验组模型背书的残差分支 τ_0）
└── 3. 极低转化率（基线率 < 0.5%，小对照组正例枯竭）
       └── ✅ 首选 PyTorch DragonNet / TARNet（全样本合力训练共享表征主干 Φ(X) + 1:1 组间平衡损失 + 倾向正则头）
```

---

## 二、 增益建模五大生死护栏（CRITICAL Guardrails）

### 1. 严禁对结果标签 $Y$ 使用 SMOTE 或 `class_weight="balanced"`
- **底层数学原因**：增益预测依赖两个条件概率直接相减 $\hat{P}_1(x) - \hat{P}_0(x)$。若对 0.3% 稀疏正例施加 `balanced` 权重（正例放大 300+ 倍），后验输出会被非线性扭曲至 $w_1 p / (w_1 p + w_0(1-p))$——真实增益仅 `+0.2 pp`（`0.2% → 0.4%`）的低潜人群会被伪造出 `+17 pp` 假增益，而真实增益 `+10 pp`（`10% → 20%`）的核心人群反被挤压在 98% 饱和区（仅 `+1.4 pp`），**人群增益排序彻底颠倒**！
- **正确校准姿势**：保持原始无偏正负比，通过限制树深（`max_depth=10~12`）与增大最小叶节点样本数（`min_samples_leaf=80~100`）平滑叶节点频率；评估时必须同时汇报 **`PR-AUC`（相对基线倍数）**、**`Brier Score`** 及**预测概率均值与真实转化率的校准偏差**（勿被极不平衡下虚高的 `ROC-AUC > 0.95` 误导）。

### 2. X-Learner 倾向权重方向切勿写反
在 85% 实验组 / 15% 对照组下，最终融合公式为 $\hat{\tau}_X(x) = g(x)\hat{\tau}_0(x) + (1 - g(x))\hat{\tau}_1(x)$，其中 $g(x) = P(T=1 \mid X=x) \approx 0.85$ **乘在对照组二阶段模型 $\hat{\tau}_0(x)$ 上**！因为 $\hat{\tau}_0$ 拟合的反事实残差 $\tilde{D}^0 = \hat{\mu}_1(X^0) - Y^0$ 是由 **85% 大实验组高精度模型 $\hat{\mu}_1$** 插补出来的低方差信号；且二阶段必须改用**连续回归器**（如 `RandomForestRegressor(max_depth=10, min_samples_leaf=80)`）滤除单次 0/1 伯努利噪声。

### 3. 深度学习三数据集物理隔离与「早停验证集」机制
训练 TARNet / DragonNet 时，严禁看着留出测试集（Holdout Test Set）调轮次或选权重：
- 必须从 70% 训练集中再按 `(treatment, outcome)` 联合分层切出 **15% 作为独立早停验证集（Early Stopping Validation Set）**；
- `StandardScaler` 仅在 85% 训练子集上 `fit_transform`，对早停验证集和测试集仅做 `transform`；
- 每轮 Epoch 结束后在早停验证集上开启 `model.eval()` + `torch.no_grad()` 计算事实路由损失，结合 `ReduceLROnPlateau` 折半步长；连续 `patience=4` 轮不创新低即早停，并**回滚至历史最低验证损失轮次的深拷贝权重**。

### 4. PyTorch 反事实网络：用“按分组 $T$ 平衡”代替“按结果 $Y$ 平衡”
在 85:15 偏斜实验中，若直接对批次求平均损失，共享主干 $\Phi(X)$ 85% 的梯度会被实验组垄断。正确做法是乘以**组间逆倾向权重** $w_g(T_i) = 0.5 / P(T = T_i)$（实验组乘 `0.5/0.85`，对照组乘 `0.5/0.15`）：既令左右双头对共享主干的梯度话语权严格达到 **1 : 1**，又因为每个头内部只乘了常数因子，**完全不扭曲各自头内的条件概率校准**！DragonNet 额外叠加 $\alpha \cdot \text{BCE}(T_i, \hat{g}(\Phi(X_i)))$（推荐 $\alpha = 0.20$）实施倾向充足性目标正则化。

### 5. 十分位睡狗人群（Sleeping Dogs）剔除与无单价等成本相对 ROI 核算
- **十分位实测验真**：按预测增益降序切 10 个等频桶，计算每桶真实的 $\bar{Y}_{T=1} - \bar{Y}_{T=0}$。重点甄别尾部桶是否出现**“对照组自然转化极高、实验组反跌（净增益 `< 0`）”的高意向反感人群**，列入免打扰禁投白名单（传统响应模型会误将其排在前列重金轰炸）。
- **无单价场景严禁编造客单价/CPM**：当公开或脱敏数据无真实单价 $v$ 与单客成本 $c$ 时，采用等单客触达成本下的**单位预算相对 ROI 放大倍数**：
  $$\text{Relative ROI Multiplier}(k\%) = \frac{\text{ROI}_{k\%}}{\text{ROI}_{100\%}} = \frac{(v/c)\cdot \text{ATE}_{k\%}}{(v/c)\cdot \text{ATE}_{100\%}} = \frac{\text{ATE}_{k\%}}{\text{ATE}_{100\%}} = \frac{\text{Incremental Capture Share }(k\%)}{k\%}$$
  未知常数 $v/c$ 完美代数约分，结合捕获率曲线锁定帕累托黄金预算甜点（如 Top 30% 省 70% 预算捕获 90% 净增量，实现 3.00x ROI）。

---

## 三、 附带资源索引

- **X-Learner、PyTorch TARNet/DragonNet 完整代码模板与 `sklift` 避坑说明**：[references/xlearner-and-dragonnet-patterns.md](./references/xlearner-and-dragonnet-patterns.md)
- **无第三方 Uplift 库依赖的 Qini 系数、十分位诊断与帕累托 ROI 模拟脚本**：[scripts/uplift_qini_roi_eval.py](./scripts/uplift_qini_roi_eval.py)
