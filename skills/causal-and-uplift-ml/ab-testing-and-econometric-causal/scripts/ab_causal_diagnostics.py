"""工业级 A/B 实验门禁（SRM / SMD）、2SLS 工具变量 LATE（精确结构残差稳健标准误）、CUPED 省流与交互项 HTE 引擎。"""

from typing import Any, Dict, List, Sequence

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from statsmodels.stats.proportion import proportions_ztest


def check_srm(
    df: pd.DataFrame,
    treat_col: str = "treatment",
    expected_treat_share: float = 0.85,
    alpha_alert: float = 0.001,
) -> Dict[str, Any]:
    """执行样本比例不匹配（SRM）卡方拟合优度检验。"""
    n_total = len(df)
    n_treat = int((df[treat_col] == 1).sum())
    n_ctrl = n_total - n_treat
    exp_ctrl = n_total * (1.0 - expected_treat_share)
    exp_treat = n_total * expected_treat_share
    chi2_stat, p_val = stats.chisquare(f_obs=[n_ctrl, n_treat], f_exp=[exp_ctrl, exp_treat])
    return {
        "n_total": n_total,
        "n_control": n_ctrl,
        "n_treated": n_treat,
        "observed_treat_share": round(n_treat / max(1, n_total), 6),
        "chi2": round(float(chi2_stat), 6),
        "p_value": round(float(p_val), 6),
        "srm_passed": bool(p_val >= alpha_alert),
    }


def compute_smd_table(
    df: pd.DataFrame,
    covariates: Sequence[str],
    treat_col: str = "treatment",
    strict_bound: float = 0.05,
) -> pd.DataFrame:
    """计算实验前协变量的标准化均值差（SMD），规避超大样本下 Welch t 检验 p 值过度敏感陷阱。"""
    t1 = df[df[treat_col] == 1]
    t0 = df[df[treat_col] == 0]
    rows: List[Dict[str, Any]] = []
    for col in covariates:
        m1, s1 = float(t1[col].mean()), float(t1[col].std(ddof=1))
        m0, s0 = float(t0[col].mean()), float(t0[col].std(ddof=1))
        pooled_sd = np.sqrt((s1 ** 2 + s0 ** 2) / 2.0)
        smd = (m1 - m0) / pooled_sd if pooled_sd > 0 else 0.0
        _, p_t = stats.ttest_ind(t1[col], t0[col], equal_var=False)
        rows.append(
            {
                "covariate": col,
                "control_mean": round(m0, 6),
                "treated_mean": round(m1, 6),
                "smd": round(float(smd), 6),
                "abs_smd": round(abs(float(smd)), 6),
                "welch_p_ref_only": float(p_t),
                "balanced_pass": abs(float(smd)) < strict_bound,
            }
        )
    return pd.DataFrame(rows).sort_values("abs_smd", ascending=False).reset_index(drop=True)


def estimate_itt_and_2sls_late(
    df: pd.DataFrame,
    outcome_cols: Sequence[str],
    treat_col: str = "treatment",
    exposure_col: str = "exposure",
) -> pd.DataFrame:
    """同时估计无偏 ITT（含 Bonferroni 校正）、2SLS 工具变量修正 LATE（精确真实结构残差稳健标准误）与有偏直接曝光差。"""
    n = len(df)
    t_vec = df[treat_col].to_numpy(dtype=float)
    d_vec = df[exposure_col].to_numpy(dtype=float)

    # 第一阶段工具变量相关性检验：D ~ 1 + T (HC3 稳健 F 统计量)
    fs_fit = sm.OLS(d_vec, sm.add_constant(t_vec)).fit(cov_type="HC3")
    compliance_rate = float(fs_fit.params[1])
    first_stage_f = float(fs_fit.tvalues[1] ** 2)

    z_iv = np.column_stack([np.ones(n), t_vec])
    x_endog = np.column_stack([np.ones(n), d_vec])
    gamma_hat = np.linalg.lstsq(z_iv, x_endog, rcond=None)[0]
    x_hat = z_iv @ gamma_hat
    bread = np.linalg.inv(x_hat.T @ x_hat)

    m_tests = max(1, len(outcome_cols))
    results: List[Dict[str, Any]] = []
    for col in outcome_cols:
        y = df[col].to_numpy(dtype=float)
        y_t1, y_t0 = y[t_vec == 1], y[t_vec == 0]
        p_t1, p_t0 = float(y_t1.mean()), float(y_t0.mean())
        itt = p_t1 - p_t0

        # HC3 稳健 ITT 标准误与两比例 Z 检验 + Bonferroni 校正
        itt_ols = sm.OLS(y, z_iv).fit(cov_type="HC3")
        se_itt = float(itt_ols.bse[1])
        z_stat, p_raw = proportions_ztest(
            count=[int(y_t1.sum()), int(y_t0.sum())],
            nobs=[len(y_t1), len(y_t0)],
        )

        # 2SLS 第二阶段估计 + 真实内生变量结构残差夹心稳健标准误
        beta_2sls = np.linalg.lstsq(x_hat, y, rcond=None)[0]
        late = float(beta_2sls[1])
        structural_resid = y - (x_endog @ beta_2sls)  # 关键：必须用真实 x_endog 而非投影 x_hat！
        meat = (x_hat * (structural_resid ** 2)[:, None]).T @ x_hat
        se_late = float(np.sqrt((bread @ meat @ bread)[1, 1]))

        # 有偏直接曝光对比（用于量化选择性偏误虚高幅度）
        naive_diff = float(y[d_vec == 1].mean() - y[d_vec == 0].mean())
        overstate_pct = ((naive_diff - late) / abs(late) * 100.0) if abs(late) > 1e-12 else 0.0

        results.append(
            {
                "outcome": col,
                "control_rate_pct": round(p_t0 * 100, 4),
                "treated_rate_pct": round(p_t1 * 100, 4),
                "itt_pp": round(itt * 100, 4),
                "itt_ci95_low_pp": round((itt - 1.96 * se_itt) * 100, 4),
                "itt_ci95_high_pp": round((itt + 1.96 * se_itt) * 100, 4),
                "z_stat": round(float(z_stat), 3),
                "p_bonferroni": min(1.0, float(p_raw) * m_tests),
                "compliance_rate_pct": round(compliance_rate * 100, 4),
                "first_stage_robust_F": round(first_stage_f, 1),
                "late_2sls_pp": round(late * 100, 4),
                "late_ci95_low_pp": round((late - 1.96 * se_late) * 100, 4),
                "late_ci95_high_pp": round((late + 1.96 * se_late) * 100, 4),
                "naive_exposure_diff_pp": round(naive_diff * 100, 4),
                "naive_bias_overstate_pct": round(overstate_pct, 2),
            }
        )
    return pd.DataFrame(results)


def estimate_cuped_ols(
    df: pd.DataFrame,
    outcome_col: str,
    covariates: Sequence[str],
    treat_col: str = "treatment",
) -> Dict[str, Any]:
    """执行中心化协变量回归调整（CUPED 等价形式，HC3 稳健标准误）并核算平方级等效节省流量比例。"""
    y = df[outcome_col].to_numpy(dtype=float)
    t = df[treat_col].to_numpy(dtype=float)
    x_raw = df[list(covariates)].to_numpy(dtype=float)
    x_centered = x_raw - x_raw.mean(axis=0, keepdims=True)

    m_naive = sm.OLS(y, sm.add_constant(t)).fit(cov_type="HC3")
    design_adj = np.column_stack([np.ones(len(df)), t, x_centered])
    m_adj = sm.OLS(y, design_adj).fit(cov_type="HC3")

    se_naive = float(m_naive.bse[1])
    se_adj = float(m_adj.bse[1])
    se_red = 1.0 - (se_adj / se_naive)
    traffic_saved = 1.0 - ((se_adj / se_naive) ** 2)

    return {
        "outcome": outcome_col,
        "ate_naive_pp": round(float(m_naive.params[1]) * 100, 4),
        "se_naive_pp": round(se_naive * 100, 6),
        "ate_cuped_pp": round(float(m_adj.params[1]) * 100, 4),
        "se_cuped_pp": round(se_adj * 100, 6),
        "se_reduction_pct": round(se_red * 100, 2),
        "equivalent_traffic_saved_pct": round(traffic_saved * 100, 2),
        "r_squared": round(float(m_adj.rsquared), 4),
    }


def test_hte_interactions(
    df: pd.DataFrame,
    outcome_col: str,
    all_covariates: Sequence[str],
    interact_covariates: Sequence[str],
    treat_col: str = "treatment",
) -> pd.DataFrame:
    """对标准化协变量拟合 T × Z 交叉项回归（HC3 稳健标准误），检验异质性处理效应（HTE）。"""
    y = df[outcome_col].to_numpy(dtype=float)
    t = df[treat_col].to_numpy(dtype=float)

    z_df = pd.DataFrame(index=df.index)
    for col in all_covariates:
        sd = float(df[col].std(ddof=1))
        z_df[col] = (df[col] - float(df[col].mean())) / (sd if sd > 0 else 1.0)

    cols_design = ["const", treat_col] + list(all_covariates)
    mat_list = [np.ones(len(df)), t, z_df.to_numpy(dtype=float)]

    inter_names: List[str] = []
    for col in interact_covariates:
        iname = f"treat_x_{col}"
        inter_names.append(iname)
        cols_design.append(iname)
        mat_list.append(t * z_df[col].to_numpy(dtype=float))

    x_mat = np.column_stack(mat_list)
    fit = sm.OLS(y, x_mat).fit(cov_type="HC3")

    rows: List[Dict[str, Any]] = []
    for iname in inter_names:
        idx = cols_design.index(iname)
        rows.append(
            {
                "outcome": outcome_col,
                "interaction_term": iname,
                "extra_lift_per_1sd_pp": round(float(fit.params[idx]) * 100, 4),
                "robust_se_pp": round(float(fit.bse[idx]) * 100, 4),
                "t_stat": round(float(fit.tvalues[idx]), 3),
                "p_value": float(fit.pvalues[idx]),
            }
        )
    return pd.DataFrame(rows)
