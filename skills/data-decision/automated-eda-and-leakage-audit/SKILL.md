---
name: automated-eda-and-leakage-audit
description: >-
  建模前自动化探索性数据分析（EDA）、数据质量体检、特征穿越/目标泄漏取证与 PSI 分布漂移审计引擎。涵盖：主键粒度与重复记录核查、缺失机制（MCAR/MAR/MNAR）目标关联检验、单特征异常高 AUC/互信息目标泄漏（Target Leakage）雷达、训练/测试/线上分箱 PSI 与 KS 漂移门禁、以及高维多重共线性 VIF 与零方差长尾类别诊断。每当用户拿到新数据集做探索性分析、排查模型线上线下指标倒挂、检查特征穿越泄漏或监控数据分布漂移时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: data-decision
  version: "1.0.0"
---

# 自动化探索性数据分析（EDA）、目标泄漏取证与 PSI 漂移审计

把“上来就 `df.describe()` 画直方图、盲目用均值填缺失、带着未来穿越特征跑出虚假 0.99 AUC”的粗放流程，升级为建模前强制解锁的五重数据取证门禁。

## 一、 建模前五重强制门禁（按事故严重度排序）

| 关卡 | 审计项 | 阻断阈值 / 判据 | 典型致命事故与处置规范 |
| :---: | :--- | :--- | :--- |
| 1 | **粒度与主键唯一性** | 主键重复率 `> 0%` | 多对多 `JOIN` 发生笛卡尔积膨胀，导致样本权重失真与验证集同实体跨折泄漏 |
| 2 | **目标泄漏（Target Leakage）** | 单特征 `|AUC - 0.5| > 0.45` 或相关系数 `> 0.92` | 混入事后状态列（如退款时间、完单金额、未来窗口聚合）；必须追查特征时间戳是否严格早于观测切点 $t_0$ |
| 3 | **缺失机制判别（MAR/MNAR）** | `is_null` 指示列与目标转化率差异显著（$p < 0.01$） | 缺失本身携带强业务信号（如未填收入者违约率更高）；**严禁直接均值填充抹杀信号**，必须保留 `_is_missing` 二元特征 |
| 4 | **跨期/跨集分布漂移（PSI）** | `PSI >= 0.25`（严重漂移） / `0.10~0.25`（中度预警） | 训练集与测试集/线上特征发生时间漂移或口径变更；高漂移特征需做时间平滑、重校准或剔除 |
| 5 | **多重共线性与退化列** | 线性模型 `VIF > 10`；单值占比 `> 99.5%` | 强共线性导致回归系数正负号反转、标准误爆炸；准常量列与超高基数 ID 列直接剔除或改用 Target Encoding（折内防漏） |

---

## 二、 核心统计检验与计算准则

### 1. 群体稳定性指标（PSI）防除零分箱公式
以基准集（Train / Baseline）的等频分位点（如 10 分箱，并将 `NaN` 单列为独立箱 `Missing_Bin`）固定切点边界，映射目标集（Test / Online）落箱占比：
$$\text{PSI} = \sum_{b=1}^{B} \left(p_b - q_b\right) \ln\left(\frac{\max(p_b, \epsilon)}{\max(q_b, \epsilon)}\right), \quad \epsilon = 10^{-6}$$
- **红线**：切箱边界**只能用基准集 `fit`**，再对目标集 `transform`；严禁对两个数据集各自独立跑 `qcut`（否则分布整体平移也会算出 `PSI = 0` 的假象！）。

### 2. 单变量目标泄漏快速扫描（无模型假设）
对所有候选数值与编码特征，逐列计算对目标变量 $Y$ 的**单特征秩次 ROC-AUC**（连续目标则计算 Spearman 秩相关 $|\rho_s|$）：
- 若单特征独立 `AUC >= 0.95`（或 `< 0.05` 反向强预测），自动标记为 **`SUSPECT_LEAKAGE`**，要求人工核验其数据落库时间（Event Time vs. Ingestion Time）。

### 3. 方差膨胀因子（VIF）矩阵速算
无需循环跑 $p$ 次 OLS 回归，直接对标准化相关系数矩阵 $R$ 求逆（或伪逆 $R^+$），其主对角线元素即为各特征精确 VIF：
$$\text{VIF}_j = \left(R^{-1}\right)_{jj}$$
- 树模型（LightGBM/XGBoost）对共线性预测稳健，但做 **SHAP 归因或计量回归解释**时，必须先将 `VIF > 10` 的冗余派生特征聚类合并。

---

## 三、 直接调用确定性审计脚本

本技能内置轻量级 Python 诊断引擎 [scripts/eda_leakage_profiler.py](./scripts/eda_leakage_profiler.py)（仅依赖 `numpy` 与 `pandas`），提供以下确定性接口：
- `audit_grain_and_missing(df, primary_keys, target_col=None)`：主键膨胀核查与缺失指示信号检验
- `scan_target_leakage(df, feature_cols, target_col, auc_alert=0.95)`：单特征秩次 AUC / Spearman 穿越雷达
- `compute_psi_table(train_df, test_df, feature_cols, n_bins=10)`：固定基准切点 + 独立缺失箱的精确 PSI 漂移报表
- `compute_vif_from_corr(df, numeric_cols)`：基于相关阵求逆的毫秒级 VIF 共线性诊断
