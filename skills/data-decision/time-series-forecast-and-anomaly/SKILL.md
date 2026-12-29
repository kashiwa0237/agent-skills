---
name: time-series-forecast-and-anomaly
description: >-
  工业级时间序列滚动回测（Walk-Forward Validation）、无量纲基准评估（MASE/WAPE）与抗污染稳健异常/变点检测工作流。覆盖：严禁随机 K-Fold 穿越的带隔离期（Embargo Gap）滚动切分、击败 Seasonal Naive 朴素季节基准门禁、零膨胀序列弃用 MAPE 改用 MASE/WAPE 准则、周期残差 Hampel-MAD 滑动抗离群异常检测与双向页式 CUSUM 均值变点定位。每当用户做销量/流量/财务时序预测、设计历史回测框架或监控业务核心指标异动拐点时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: data-decision
  version: "1.0.0"
---

# 时间序列无泄漏滚动回测、MASE 基准评估与稳健异常检测

终结“用 `train_test_split(shuffle=True)` 评估时序模型、零值序列算 MAPE 炸出无穷大、用均值±3σ 被极端峰值自己撑宽阈值漏报异常”三大时序分析通病。

## 一、 四大时序工程铁律

1. **严禁随机打乱与跨边界滚动特征**：
   - 时序验证必须采用 **Expanding / Sliding Walk-Forward** 多折前向滚动，且训练集末尾与验证集起点之间必须预留 `embargo_gap`（当滚动特征依赖未来窗口或标签存在延迟回传时）；
   - 所有滚动统计特征（`rolling_mean`、`ewm`）与归一化缩放器必须**严格在每个截断折的训练历史内计算**，禁止先对全表 `df['y'].rolling(...)` 或 `StandardScaler().fit(full_df)` 再切分。
2. **Seasonal Naive 季节朴素基准强制对标**：
   - 任何树模型（LightGBM）或深度时序模型上线前，必须同步输出同折 **Seasonal Naive**（$\hat{y}_{t} = y_{t - S}$，如日度序列取上周同期 $S=7$）的误差；拿不到超越朴素基准的收益绝不上复杂模型。
3. **废止裸 MAPE，强制采用 `MASE` 与 `WAPE`**：
   - ❌ **MAPE 致命缺陷**：当真实值 $y_t = 0$ 时直接除零崩溃；且对相同绝对误差的高估与低估惩罚严重不对称（导致模型系统性偏向低估预测）。
   - ✅ **黄金指标双报**：
     - **MASE（平均绝对标度误差）**：用训练期季节朴素一阶差分平均绝对误差做分母无量纲化：
       $$\text{MASE} = \frac{\frac{1}{H}\sum_{t=T+1}^{T+H} |y_t - \hat{y}_t|}{\frac{1}{T - S}\sum_{t=S+1}^{T} |y_t - y_{t-S}|}$$
       **判据**：`MASE < 1.0` 明确证明优于季节朴素基准；`MASE >= 1.0` 说明模型在制造负增益。
     - **WAPE（加权绝对百分比误差）**：$\sum |y_t - \hat{y}_t| / \sum |y_t|$，完美兼容局部零值且与业务总量口径一致。
4. **周期残差 + Hampel MAD 抗污染异常检测**：
   - 业务指标自带强周内/日内周期，直接对原序列报异常会把每个周末波谷误报为事故；必须先剥离季节基线得到残差 $r_t$，再用局部滑动中位数 $M_t$ 与中位数绝对偏差 $\text{MAD}_t = \text{median}(|r - M_t|)$ 构造抗污染鲁棒 Z 分数（正态一致性常数 $1.4826$）：
     $$z_{\text{robust}, t} = \frac{r_t - M_t}{1.4826 \cdot \text{MAD}_t + \epsilon}$$
   - 检测持续小幅阶跃漂移（单点未破 $3.5\sigma$ 但均值永久下台阶）时，叠加**双向 Page's CUSUM 累积和变点检测**。

---

## 二、 直接调用确定性回测与异动诊断脚本

本技能提供零重依赖的纯 NumPy/Pandas 引擎 [scripts/ts_backtest_and_anomaly.py](./scripts/ts_backtest_and_anomaly.py)：
- `walk_forward_splits(n_samples, horizon, n_splits=5, min_train_size=30, gap=0, sliding_window=None)`：生成零穿越滚动回测索引
- `evaluate_forecast_metrics(y_train, y_true, y_pred, season_length=7)`：同步核算 `MAE`、`RMSE`、`WAPE` 与 `MASE`（含相对 Seasonal Naive 胜出判定）
- `detect_seasonal_mad_anomalies(series, season_length=7, window=21, z_thresh=3.5)`：剥离周期中位数后的 Hampel-MAD 尖峰/跌落检测
- `detect_cusum_changepoints(series, drift_k=0.5, threshold_h=4.0)`：双向标准化 Page's CUSUM 均值阶跃拐点定位
