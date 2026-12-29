"""零第三方 Uplift 库依赖的 Qini 系数评估、十分位睡狗人群（Sleeping Dogs）诊断与帕累托预算相对 ROI 模拟器。"""

from typing import Any, Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd


def compute_qini_curve_and_score(
    y_true: np.ndarray,
    uplift_pred: np.ndarray,
    treatment: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray, float]:
    """计算标准累计增量 Qini 曲线与归一化 Qini AUC 系数（兼容任意偏斜分流比）。"""
    y = np.asarray(y_true, dtype=float)
    u = np.asarray(uplift_pred, dtype=float)
    t = np.asarray(treatment, dtype=int)

    order = np.argsort(-u, kind="mergesort")
    y_ord, t_ord = y[order], t[order]

    cum_n_t = np.cumsum(t_ord == 1).astype(float)
    cum_n_c = np.cumsum(t_ord == 0).astype(float)
    cum_y_t = np.cumsum(y_ord * (t_ord == 1))
    cum_y_c = np.cumsum(y_ord * (t_ord == 0))

    scale = np.divide(cum_n_t, cum_n_c, out=np.zeros_like(cum_n_t), where=cum_n_c > 0)
    qini_vals = np.concatenate([[0.0], cum_y_t - cum_y_c * scale])
    pop_frac = np.linspace(0.0, 1.0, len(qini_vals))

    # 随机盲投基准线与理想最优上界曲线面积归一化
    random_vals = pop_frac * qini_vals[-1]
    actual_area = float(np.trapezoid(qini_vals - random_vals, pop_frac))

    # Perfect / Oracle Qini 归一化基准（与 scikit-uplift 标准对齐）
    perfect_score = y * t - y * (1 - t)
    p_order = np.argsort(-perfect_score, kind="mergesort")
    py, pt = y[p_order], t[p_order]
    p_nt = np.cumsum(pt == 1).astype(float)
    p_nc = np.cumsum(pt == 0).astype(float)
    p_yt = np.cumsum(py * (pt == 1))
    p_yc = np.cumsum(py * (pt == 0))
    p_scale = np.divide(p_nt, p_nc, out=np.zeros_like(p_nt), where=p_nc > 0)
    p_vals = np.concatenate([[0.0], p_yt - p_yc * p_scale])
    perfect_area = float(np.trapezoid(p_vals - (pop_frac * p_vals[-1]), pop_frac))

    qini_coef = (actual_area / perfect_area) if abs(perfect_area) > 1e-12 else 0.0
    return pop_frac, qini_vals, round(qini_coef, 6)


def diagnose_uplift_deciles(
    y_true: np.ndarray,
    uplift_pred: np.ndarray,
    treatment: np.ndarray,
    n_bins: int = 10,
) -> pd.DataFrame:
    """按预测增益从高到低切分十分位桶，计算每桶实测净增益并自动标记尾部睡狗反感人群（Sleeping Dogs）。"""
    df = pd.DataFrame(
        {
            "y": np.asarray(y_true, dtype=float),
            "u": np.asarray(uplift_pred, dtype=float),
            "t": np.asarray(treatment, dtype=int),
        }
    ).sort_values("u", ascending=False, kind="mergesort").reset_index(drop=True)

    df["decile"] = pd.qcut(df.index, q=n_bins, labels=list(range(1, n_bins + 1))).astype(int)
    rows: List[Dict[str, Any]] = []
    for dec, grp in df.groupby("decile", sort=True):
        g1 = grp[grp["t"] == 1]["y"]
        g0 = grp[grp["t"] == 0]["y"]
        r1 = float(g1.mean()) if len(g1) else 0.0
        r0 = float(g0.mean()) if len(g0) else 0.0
        lift = r1 - r0
        if lift > 0.005:
            quadrant = "Persuadables (High Lift)"
        elif lift < -0.0005 and r0 > float(df[df["t"] == 0]["y"].mean()):
            quadrant = "Sleeping_Dogs (High Organic, Negative Lift!)"
        elif lift < 0:
            quadrant = "Negative_Lift_Suppress"
        else:
            quadrant = "Neutral / Lost_Causes"
        rows.append(
            {
                "decile": int(dec),
                "n_users": len(grp),
                "pred_uplift_mean_pp": round(float(grp["u"].mean()) * 100, 4),
                "control_rate_pct": round(r0 * 100, 4),
                "treated_rate_pct": round(r1 * 100, 4),
                "observed_lift_pp": round(lift * 100, 4),
                "segment_diagnosis": quadrant,
            }
        )
    return pd.DataFrame(rows)


def simulate_budget_roi_curve(
    y_true: np.ndarray,
    uplift_pred: np.ndarray,
    treatment: np.ndarray,
    budget_pcts: Sequence[int] = (5, 10, 15, 20, 25, 30, 40, 50, 70, 100),
) -> pd.DataFrame:
    """在无单价假设下按 Top-K% 定向比例模拟净增量捕获率与等成本相对 ROI 放大倍数（ATE_k / ATE_100）。"""
    df = pd.DataFrame(
        {
            "y": np.asarray(y_true, dtype=float),
            "u": np.asarray(uplift_pred, dtype=float),
            "t": np.asarray(treatment, dtype=int),
        }
    ).sort_values("u", ascending=False, kind="mergesort").reset_index(drop=True)

    n_total = len(df)
    ate_all = float(df[df["t"] == 1]["y"].mean() - df[df["t"] == 0]["y"].mean())
    total_inc = n_total * ate_all

    rows: List[Dict[str, Any]] = []
    for k in budget_pcts:
        n_sub = max(1, int(round(n_total * (k / 100.0))))
        sub = df.iloc[:n_sub]
        r1 = float(sub[sub["t"] == 1]["y"].mean())
        r0 = float(sub[sub["t"] == 0]["y"].mean())
        ate_sub = r1 - r0
        est_inc = n_sub * ate_sub
        capture_pct = (est_inc / total_inc * 100.0) if abs(total_inc) > 1e-12 else 0.0
        roi_mult = (ate_sub / ate_all) if abs(ate_all) > 1e-12 else 0.0
        rows.append(
            {
                "target_top_k_pct": k,
                "budget_saved_pct": 100 - k,
                "targeted_users": n_sub,
                "sub_cohort_lift_pp": round(ate_sub * 100, 4),
                "expected_incremental_gains": round(est_inc, 1),
                "total_incremental_capture_pct": round(capture_pct, 2),
                "relative_roi_multiplier_x": round(roi_mult, 2),
            }
        )
    return pd.DataFrame(rows)
