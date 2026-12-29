---
name: ab-testing-and-econometric-causal
description: >-
  工业级 A/B 随机对照实验诊断与计量经济学因果回归推断工作流。覆盖：实验有效性三重门禁（SRM 卡方检验、解决大样本 p 值失效的 SMD 协变量平衡标准、倾向得分交叉验证 AUC）、单边/双边曝光不依从偏差的 2SLS 工具变量修正（ITT vs. LATE 真实结构残差稳健标准误）、CUPED 中心化协变量回归方差缩减与等效省流量平方换算、Bonferroni 多指标校正与标准化交互项异质性处理效应（HTE）检验。每当用户分析线上 A/B 实验、排查分流/曝光选择偏差、计算广告/发券真实净增量或做实验省流评估时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: causal-and-uplift-ml
  version: "1.0.0"
---

# A/B 实验门禁、2SLS 工具变量不依从修正与 CUPED 回归推断

杜绝“不验 SRM 直接算均值差、大样本迷信 $t$ 检验查平衡、把实际曝光人群直接对比未曝光人群、手写两步 OLS 算错 2SLS 标准误”四大常见因果事故。

## 一、 四步强制因果推断流水线（严格按序解锁）

```text
[1. 随机性三重门禁] ──(任一不达标即熔断排障)──► [2. ITT 与 2SLS LATE 不依从纠偏]
                                                        │
[4. 标准化交互项 HTE 检验] ◄── [3. CUPED 中心化协变量回归 + HC3 稳健标准误省流核算]
```

---

## 二、 核心统计基准与避坑铁律

### 1. 实验随机性三重门禁（Pre-Experiment Guardrails）
在读取任何业务指标涨跌之前，必须先验通过以下三关：
1. **SRM（样本比例不匹配）卡方拟合优度检验**：
   - 对照理论设计分流比（如 `15% : 85%` 或 `50% : 50%`）执行 $\chi^2 = \sum (O_k - E_k)^2 / E_k$。
   - **判断基准**：若 $p < 0.001$，判定存在分流哈希碰撞、客户端拦截或事后删样丢包，**立即熔断分析**。
2. **协变量平衡检验（强制用 `|SMD|`，严禁在大样本下用 $t$ 检验 $p$ 值判失衡！）**：
   - ❌ **致命误区**：在 $N = 700,000$ 样本下，$t \approx \text{SMD} \times \sqrt{n_T n_C / (n_T + n_C)}$ 的样本量放大因子近 300 倍，哪怕完全无害的微小随机波动（`SMD = 0.04`）也会算出 $p < 10^{-40}$ 引发假警报。
   - ✅ **黄金基准**：计算合并标准差归一化均值差 $\text{SMD}_j = (\bar{X}_{j,T=1} - \bar{X}_{j,T=0}) / \sqrt{(s_{j,1}^2 + s_{j,0}^2)/2}$。要求全部实验前协变量 **`|SMD| < 0.05`（严格学术级）** 或 **`< 0.10`（工业常规级）**，并绘制 Love Plot。
3. **多变量倾向得分分类器审计（Propensity ROC-AUC）**：
   - 用 5 折交叉验证训练分类器预测 $P(T=1 \mid X_{\text{pre}})$。**判断基准**：折外 `ROC-AUC` 必须贴近 **`0.50 ± 0.02`**，排除单变量掩盖下的高维交叉失衡。

### 2. 触达/曝光不依从修正：ITT vs. 2SLS 工具变量 LATE
当实验组分配权限（`treatment` $T$）与实际触达/核销/曝光（`exposure` $D$）不一致（如竞价广告 96%+ 实验组用户未赢下曝光，且系统专挑高意向老客加价抢曝光）时：
- ❌ **严禁直接对比实际曝光者**（$E[Y \mid D=1] - E[Y \mid D=0]$）：会把高活人群的天然底子当成策略功劳（实证常高估 **30%–65%+**）。
- ✅ **双无偏口径并报**：
  1. **意向治疗效应（ITT）**：全实验组减全对照组 $\bar{Y}_{T=1} - \bar{Y}_{T=0}$（评估策略开关对大盘的整体稀释后净拉动）；多核心指标并看时执行 **Bonferroni 校正**（$p_{\text{adj}} = \min(1,\ m \cdot p)$）。
  2. **局部平均处理效应（LATE / CACE，2SLS 工具变量法）**：以随机分组 $T$ 作为实际触达 $D$ 的外生工具变量：
     - **弱工具变量门禁**：第一阶段回归 $D \sim 1 + T$ 的异方差稳健 **$F$ 统计量必须 $> 10$**（Stock-Yogo 生死线）。在单边不依从（对照组 $D \equiv 0$）下，$\hat{\tau}_{\text{LATE}} = \text{ITT} / P(D=1 \mid T=1)$。
     - **2SLS 标准误代码红线**：手写两步矩阵投影 $\hat{X} = Z(Z'Z)^{-1}Z'X$ 与 $\hat{\beta}_{\text{2SLS}} = (\hat{X}'\hat{X})^{-1}\hat{X}'y$ 时，**计算残差必须代入真实内生变量 $X=[1, D]$**（即 $e_i = y_i - X_i \hat{\beta}_{\text{2SLS}}$），再构造异方差稳健夹心方差阵 $(\hat{X}'\hat{X})^{-1}(\hat{X}'\text{diag}(e_i^2)\hat{X})(\hat{X}'\hat{X})^{-1}$！**严禁直接读取第二步普通 OLS 对投影值 $\hat{X}$ 回归自带的标准误**。

### 3. CUPED 协变量回归方差缩减与等效省流量平方公式
在二元或连续结果回归中纳入**中心化后**的实验前协变量：$Y_i = \alpha + \tau_{\text{CUPED}} T_i + \sum_j \beta_j (X_{ij} - \bar{X}_j) + \epsilon_i$。
- **强制开启 `HC3` 稳健标准误**：二元 0/1 结果的方差 $p(1-p)$ 随人群基线剧烈变化（强异方差），OLS 必须指定 `cov_type="HC3"`。
- **等效节省流量换算公式**（因标准误与 $\sqrt{N}$ 成反比，省流比例呈**平方级放大**）：
  $$\text{SE Reduction} = 1 - \frac{\text{SE}_{\text{CUPED}}}{\text{SE}_{\text{naive}}}, \qquad \text{Equivalent Traffic Saved} = 1 - \left(\frac{\text{SE}_{\text{CUPED}}}{\text{SE}_{\text{naive}}}\right)^2$$

### 4. 标准化交互项异质性检验（通往个体级 Uplift 的统计准入证）
对实验前特征做 Z-Score 标准化 $\tilde{X}_j$ 后，拟合 $Y_i = \alpha + \tau T_i + \beta' \tilde{X}_i + \gamma' (T_i \times \tilde{X}_i) + \epsilon_i$（`HC3` 标准误）。仅当交叉项系数 $\hat{\gamma}_j$（每 $+1\ \text{SD}$ 特征带来的额外处理效应）统计显著时，才证明人群存在显著异质性处理效应（HTE），立项推进下游个体级 Uplift 增益建模。

---

## 三、 直接调用确定性计量诊断脚本

本技能已封装包含 SRM、SMD、精确结构残差稳健标准误 2SLS、CUPED 省流核算与 HTE 交互回归的完整引擎 [scripts/ab_causal_diagnostics.py](./scripts/ab_causal_diagnostics.py)，可直接导入调用：
- `check_srm(df, treat_col="treatment", expected_treat_share=0.85)`
- `compute_smd_table(df, covariates, treat_col="treatment")`
- `estimate_itt_and_2sls_late(df, outcome_cols, treat_col="treatment", exposure_col="exposure")`
- `estimate_cuped_ols(df, outcome_col, covariates, treat_col="treatment")`
- `test_hte_interactions(df, outcome_col, all_covariates, interact_covariates, treat_col="treatment")`
