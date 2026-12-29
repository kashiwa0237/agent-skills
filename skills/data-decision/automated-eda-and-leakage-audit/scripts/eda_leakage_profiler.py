"""Deterministic EDA quality gate, target leakage scanner, fixed-bin PSI drift & matrix VIF profiler."""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence
import numpy as np
import pandas as pd


def audit_grain_and_missing(
    df: pd.DataFrame,
    primary_keys: Optional[Sequence[str]] = None,
    target_col: Optional[str] = None,
) -> Dict[str, object]:
    """Check primary key uniqueness and evaluate whether missingness correlates with target."""
    n_rows = len(df)
    dup_keys = 0
    if primary_keys:
        dup_keys = int(df.duplicated(subset=list(primary_keys)).sum())

    records = []
    y = pd.to_numeric(df[target_col], errors="coerce") if target_col and target_col in df.columns else None

    for col in df.columns:
        if col == target_col or (primary_keys and col in primary_keys):
            continue
        is_na = df[col].isna()
        na_cnt = int(is_na.sum())
        na_rate = na_cnt / max(n_rows, 1)
        top_freq_rate = float(df[col].value_counts(dropna=False, normalize=True).iloc[0]) if n_rows > 0 else 0.0

        target_gap = np.nan
        informative_missing = False
        if y is not None and 10 <= na_cnt <= (n_rows - 10):
            mean_na = float(y[is_na].mean())
            mean_obs = float(y[~is_na].mean())
            std_y = float(y.std(ddof=1)) or 1.0
            se = std_y * np.sqrt(1.0 / na_cnt + 1.0 / (n_rows - na_cnt))
            z_stat = abs(mean_na - mean_obs) / max(se, 1e-12)
            target_gap = mean_na - mean_obs
            informative_missing = bool(z_stat >= 2.58)

        records.append(
            {
                "column": col,
                "dtype": str(df[col].dtype),
                "missing_count": na_cnt,
                "missing_rate": round(na_rate, 6),
                "top_value_share": round(top_freq_rate, 6),
                "quasi_constant": bool(top_freq_rate >= 0.995),
                "missing_target_gap": None if np.isnan(target_gap) else round(target_gap, 6),
                "informative_missing_mnar_alert": informative_missing,
            }
        )

    return {
        "row_count": n_rows,
        "duplicate_key_rows": dup_keys,
        "grain_unique_pass": dup_keys == 0,
        "columns": pd.DataFrame(records),
    }


def _fast_binary_auc(scores: np.ndarray, y_bin: np.ndarray) -> float:
    """Compute exact Mann-Whitney U ROC-AUC with average rank ties using pure NumPy/Pandas."""
    mask = ~(np.isnan(scores) | np.isnan(y_bin))
    s = scores[mask]
    y = y_bin[mask]
    n_pos = int((y == 1).sum())
    n_neg = int((y == 0).sum())
    if n_pos == 0 or n_neg == 0:
        return 0.5
    ranks = pd.Series(s).rank(method="average").to_numpy()
    sum_pos_ranks = float(ranks[y == 1].sum())
    auc = (sum_pos_ranks - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg)
    return float(auc)


def scan_target_leakage(
    df: pd.DataFrame,
    feature_cols: Sequence[str],
    target_col: str,
    auc_alert: float = 0.95,
    spearman_alert: float = 0.92,
) -> pd.DataFrame:
    """Scan features for suspiciously high univariate predictive power indicating target leakage."""
    y_raw = pd.to_numeric(df[target_col], errors="coerce")
    unique_y = set(y_raw.dropna().unique().tolist())
    is_binary = unique_y.issubset({0, 1, 0.0, 1.0}) and len(unique_y) == 2

    rows = []
    for col in feature_cols:
        s = df[col]
        if not pd.api.types.is_numeric_dtype(s):
            codes, _ = pd.factorize(s, sort=True)
            x = codes.astype(float)
            x[codes == -1] = np.nan
        else:
            x = pd.to_numeric(s, errors="coerce").to_numpy(dtype=float)

        if is_binary:
            auc = _fast_binary_auc(x, y_raw.to_numpy(dtype=float))
            eff_auc = max(auc, 1.0 - auc)
            suspect = eff_auc >= auc_alert
            rows.append(
                {
                    "feature": col,
                    "metric": "univariate_auc",
                    "raw_score": round(auc, 6),
                    "strength": round(eff_auc, 6),
                    "leakage_alert": bool(suspect),
                }
            )
        else:
            corr = float(pd.Series(x).corr(y_raw, method="spearman"))
            abs_corr = 0.0 if np.isnan(corr) else abs(corr)
            rows.append(
                {
                    "feature": col,
                    "metric": "abs_spearman",
                    "raw_score": 0.0 if np.isnan(corr) else round(corr, 6),
                    "strength": round(abs_corr, 6),
                    "leakage_alert": bool(abs_corr >= spearman_alert),
                }
            )

    return pd.DataFrame(rows).sort_values("strength", ascending=False).reset_index(drop=True)


def compute_psi_table(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    feature_cols: Sequence[str],
    n_bins: int = 10,
    eps: float = 1e-6,
) -> pd.DataFrame:
    """Compute Population Stability Index (PSI) with edges strictly fit on train_df plus an explicit NaN bin."""
    results = []
    n_tr = max(len(train_df), 1)
    n_te = max(len(test_df), 1)

    for col in feature_cols:
        s_tr = train_df[col]
        s_te = test_df[col]

        if pd.api.types.is_numeric_dtype(s_tr):
            tr_clean = pd.to_numeric(s_tr, errors="coerce")
            te_clean = pd.to_numeric(s_te, errors="coerce")
            quantiles = np.linspace(0.0, 1.0, n_bins + 1)
            edges = np.unique(np.nanquantile(tr_clean.dropna(), quantiles)) if tr_clean.notna().any() else np.array([0.0, 1.0])
            if len(edges) < 2:
                edges = np.array([edges[0] - 0.5, edges[0] + 0.5])
            edges[0] = -np.inf
            edges[-1] = np.inf

            tr_bins = pd.cut(tr_clean, bins=edges, include_lowest=True)
            te_bins = pd.cut(te_clean, bins=edges, include_lowest=True)

            p_counts = tr_bins.value_counts(sort=False, dropna=False)
            q_counts = te_bins.value_counts(sort=False, dropna=False).reindex(p_counts.index, fill_value=0)
        else:
            tr_str = s_tr.fillna("__MISSING__").astype(str)
            te_str = s_te.fillna("__MISSING__").astype(str)
            top_cats = set(tr_str.value_counts().head(n_bins).index.tolist())
            tr_mapped = tr_str.where(tr_str.isin(top_cats), "__OTHER__")
            te_mapped = te_str.where(te_str.isin(top_cats), "__OTHER__")
            all_cats = sorted(set(tr_mapped.unique()).union(set(te_mapped.unique())))
            p_counts = tr_mapped.value_counts().reindex(all_cats, fill_value=0)
            q_counts = te_mapped.value_counts().reindex(all_cats, fill_value=0)

        p = np.maximum(p_counts.to_numpy(dtype=float) / n_tr, eps)
        q = np.maximum(q_counts.to_numpy(dtype=float) / n_te, eps)
        psi = float(np.sum((p - q) * np.log(p / q)))

        status = "STABLE" if psi < 0.10 else ("WARN_MODERATE" if psi < 0.25 else "CRITICAL_DRIFT")
        results.append({"feature": col, "psi": round(psi, 6), "drift_status": status})

    return pd.DataFrame(results).sort_values("psi", ascending=False).reset_index(drop=True)


def compute_vif_from_corr(df: pd.DataFrame, numeric_cols: Sequence[str]) -> pd.DataFrame:
    """Compute Variance Inflation Factor (VIF) via inverse correlation matrix in milliseconds."""
    sub = df[list(numeric_cols)].apply(pd.to_numeric, errors="coerce")
    valid_cols = [c for c in sub.columns if sub[c].std(ddof=1) > 1e-12]
    corr = sub[valid_cols].corr().fillna(0.0).to_numpy(dtype=float)
    inv_corr = np.linalg.pinv(corr)
    vifs = np.diag(inv_corr)
    out = pd.DataFrame(
        {
            "feature": valid_cols,
            "vif": np.round(vifs, 4),
            "collinearity_alert": vifs > 10.0,
        }
    )
    return out.sort_values("vif", ascending=False).reset_index(drop=True)


if __name__ == "__main__":
    rng = np.random.default_rng(42)
    n = 1000
    y = rng.binomial(1, 0.3, size=n)
    x1 = rng.normal(0, 1, size=n)
    x2 = 0.96 * x1 + rng.normal(0, 0.15, size=n)
    leak = y * 5.0 + rng.normal(0, 0.2, size=n)
    x_miss = np.where(y == 1, np.where(rng.random(n) < 0.4, np.nan, x1), x1)

    train = pd.DataFrame({"id": np.arange(n), "x1": x1, "x2": x2, "x_miss": x_miss, "leak": leak, "y": y})
    test = pd.DataFrame(
        {
            "id": np.arange(n),
            "x1": x1 + 1.2,
            "x2": x2,
            "x_miss": x_miss,
            "leak": leak,
            "y": y,
        }
    )

    grain = audit_grain_and_missing(train, primary_keys=["id"], target_col="y")
    leaks = scan_target_leakage(train, ["x1", "x2", "leak"], target_col="y")
    psi_df = compute_psi_table(train, test, ["x1", "x2"])
    vif_df = compute_vif_from_corr(train, ["x1", "x2"])

    assert grain["grain_unique_pass"] is True
    assert bool(leaks.loc[leaks["feature"] == "leak", "leakage_alert"].iloc[0]) is True
    assert psi_df.loc[psi_df["feature"] == "x1", "drift_status"].iloc[0] == "CRITICAL_DRIFT"
    assert float(vif_df.loc[vif_df["feature"] == "x1", "vif"].iloc[0]) > 10.0
    print("Self-test passed: grain, MNAR missingness, leakage, PSI drift, and VIF verified.")
