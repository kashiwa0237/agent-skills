"""Walk-forward time-series validation, MASE/WAPE evaluation, and robust Hampel-MAD + CUSUM anomaly detection."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd


def walk_forward_splits(
    n_samples: int,
    horizon: int,
    n_splits: int = 5,
    min_train_size: int = 30,
    gap: int = 0,
    sliding_window: Optional[int] = None,
) -> List[Tuple[np.ndarray, np.ndarray]]:
    """Generate expanding or sliding walk-forward train/test index pairs with optional embargo gap."""
    total_eval_needed = horizon * n_splits
    if n_samples < min_train_size + gap + horizon:
        raise ValueError("Insufficient series length for walk-forward split configuration.")

    max_splits = (n_samples - min_train_size - gap) // horizon
    actual_splits = min(n_splits, max_splits)
    first_test_start = n_samples - actual_splits * horizon

    splits: List[Tuple[np.ndarray, np.ndarray]] = []
    for i in range(actual_splits):
        test_start = first_test_start + i * horizon
        test_end = test_start + horizon
        train_end = test_start - gap
        train_start = max(0, train_end - sliding_window) if sliding_window else 0
        splits.append((np.arange(train_start, train_end), np.arange(test_start, test_end)))
    return splits


def evaluate_forecast_metrics(
    y_train: np.ndarray,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    season_length: int = 7,
) -> Dict[str, float | bool]:
    """Compute MAE, RMSE, WAPE, and scale-free MASE benchmarked against in-sample seasonal naive error."""
    y_tr = np.asarray(y_train, dtype=float)
    y_te = np.asarray(y_true, dtype=float)
    y_hat = np.asarray(y_pred, dtype=float)

    errors = y_te - y_hat
    mae = float(np.mean(np.abs(errors)))
    rmse = float(np.sqrt(np.mean(errors ** 2)))
    denom_wape = float(np.sum(np.abs(y_te)))
    wape = mae * len(y_te) / denom_wape if denom_wape > 1e-12 else np.nan

    eff_s = season_length if len(y_tr) > season_length else 1
    naive_diffs = np.abs(y_tr[eff_s:] - y_tr[:-eff_s])
    scale = float(np.mean(naive_diffs))
    mase = mae / scale if scale > 1e-12 else np.nan

    return {
        "mae": round(mae, 6),
        "rmse": round(rmse, 6),
        "wape": None if np.isnan(wape) else round(float(wape), 6),
        "mase": None if np.isnan(mase) else round(float(mase), 6),
        "beats_seasonal_naive": bool(not np.isnan(mase) and mase < 1.0),
    }


def detect_seasonal_mad_anomalies(
    series: pd.Series | np.ndarray,
    season_length: int = 7,
    window: int = 21,
    z_thresh: float = 3.5,
) -> pd.DataFrame:
    """Remove periodic slot median and detect spikes/drops via rolling Hampel Median Absolute Deviation."""
    s = pd.Series(series, dtype=float).reset_index(drop=True)
    if season_length > 1 and len(s) >= season_length * 2:
        slot_ids = np.arange(len(s)) % season_length
        seasonal_base = s.groupby(slot_ids).transform("median")
    else:
        seasonal_base = pd.Series(0.0, index=s.index)

    residual = s - seasonal_base
    min_p = max(5, window // 3)
    roll_med = residual.rolling(window=window, center=True, min_periods=min_p).median()
    abs_dev = (residual - roll_med).abs()
    roll_mad = abs_dev.rolling(window=window, center=True, min_periods=min_p).median()

    robust_sigma = 1.4826 * roll_mad
    fallback_sigma = float(1.4826 * (residual - residual.median()).abs().median()) or 1.0
    robust_sigma = robust_sigma.replace(0.0, np.nan).fillna(fallback_sigma)

    robust_z = (residual - roll_med) / np.maximum(robust_sigma, 1e-9)
    return pd.DataFrame(
        {
            "value": s,
            "seasonal_baseline": seasonal_base,
            "residual": residual,
            "robust_z": np.round(robust_z, 4),
            "is_anomaly": robust_z.abs() >= z_thresh,
            "direction": np.where(robust_z >= z_thresh, "SPIKE", np.where(robust_z <= -z_thresh, "DROP", "NORMAL")),
        }
    )


def detect_cusum_changepoints(
    series: pd.Series | np.ndarray,
    baseline_len: int = 30,
    drift_k: float = 0.5,
    threshold_h: float = 4.5,
) -> List[Dict[str, object]]:
    """Two-sided standardized Page's CUSUM for persistent mean shift detection with post-alarm reset."""
    arr = np.asarray(series, dtype=float)
    ref = arr[: min(len(arr), max(10, baseline_len))]
    mu0 = float(np.median(ref))
    sigma0 = float(1.4826 * np.median(np.abs(ref - mu0)))
    if sigma0 < 1e-9:
        sigma0 = float(np.std(ref, ddof=1)) or 1.0

    z = (arr - mu0) / sigma0
    s_pos = 0.0
    s_neg = 0.0
    alarms: List[Dict[str, object]] = []

    for idx, val in enumerate(z):
        s_pos = max(0.0, s_pos + val - drift_k)
        s_neg = max(0.0, s_neg - val - drift_k)
        if s_pos >= threshold_h:
            alarms.append({"index": idx, "shift_type": "UPWARD_SHIFT", "cusum_stat": round(s_pos, 4)})
            s_pos, s_neg = 0.0, 0.0
            mu0 = float(arr[idx])
        elif s_neg >= threshold_h:
            alarms.append({"index": idx, "shift_type": "DOWNWARD_SHIFT", "cusum_stat": round(s_neg, 4)})
            s_pos, s_neg = 0.0, 0.0
            mu0 = float(arr[idx])

    return alarms


if __name__ == "__main__":
    rng = np.random.default_rng(7)
    t = np.arange(140)
    seasonal = 15.0 * np.sin(2 * np.pi * (t % 7) / 7.0)
    y = 100.0 + seasonal + rng.normal(0, 1.5, size=len(t))
    y[85] += 28.0

    splits = walk_forward_splits(len(y), horizon=7, n_splits=3, min_train_size=50, gap=1)
    assert len(splits) == 3 and splits[0][0][-1] + 2 == splits[0][1][0]

    tr_idx, te_idx = splits[-1]
    good_pred = y[te_idx] + rng.normal(0, 1.0, size=len(te_idx))
    metrics = evaluate_forecast_metrics(y[tr_idx], y[te_idx], good_pred, season_length=7)
    assert metrics["beats_seasonal_naive"] is True

    anom = detect_seasonal_mad_anomalies(y, season_length=7)
    assert bool(anom.loc[85, "is_anomaly"]) is True and anom.loc[85, "direction"] == "SPIKE"

    step_series = np.concatenate([rng.normal(50, 1.0, 60), rng.normal(56, 1.0, 40)])
    cps = detect_cusum_changepoints(step_series, baseline_len=40)
    assert any(58 <= cp["index"] <= 68 and cp["shift_type"] == "UPWARD_SHIFT" for cp in cps)
    print("Self-test passed: walk-forward splits, MASE, Hampel-MAD spike, and CUSUM step verified.")
