"""核外（Out-of-Core）DuckDB 大表流式质量审计、确定性多维联合分层抽样与标准误无偏校验器。"""

import argparse
import shutil
from pathlib import Path
from typing import Any, Dict, List, Sequence

import duckdb
import pandas as pd


def run_stratified_sample_and_audit(
    raw_path: str,
    sample_path: str,
    strata_cols: Sequence[str] = ("treatment", "exposure", "visit", "conversion"),
    check_num_cols: Sequence[str] = ("f0", "f2", "f9"),
    sample_rate: float = 0.05,
    seed: int = 42,
) -> Dict[str, Any]:
    """在不全量读入内存的前提下对大表做状态审计、确定性分层抽样，并校验连续特征无偏性（|Z| < 1.96）。"""
    raw_posix = Path(raw_path).resolve().as_posix()
    out_file = Path(sample_path).resolve()
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_posix = out_file.as_posix()
    tmp_dir = (out_file.parent / "_duckdb_spill_tmp").resolve()
    tmp_dir.mkdir(parents=True, exist_ok=True)

    strata_expr = ", ".join(strata_cols)
    src_reader = f"read_parquet('{raw_posix}')" if raw_posix.lower().endswith(".parquet") else f"read_csv_auto('{raw_posix}')"
    smp_reader = f"read_csv_auto('{out_posix}')"
    con = duckdb.connect()
    con.execute(f"SET temp_directory = '{tmp_dir.as_posix()}';")

    try:
        # 1. 全量联合分层状态空间分布扫描
        strata_df = con.execute(
            f"""
            SELECT {strata_expr},
                   COUNT(*) AS stratum_rows,
                   COUNT(*) * 100.0 / SUM(COUNT(*)) OVER () AS pct_share
            FROM {src_reader}
            GROUP BY {strata_expr}
            ORDER BY {strata_expr}
            """
        ).df()

        # 2. 唯一物理行号 + 层内确定性哈希洗牌抽取自加权样本
        con.execute(
            f"""
            COPY (
                WITH numbered AS (
                    SELECT ROW_NUMBER() OVER () AS _rn, *
                    FROM {src_reader}
                ),
                stratified AS (
                    SELECT *,
                           COUNT(*) OVER (PARTITION BY {strata_expr}) AS _layer_cnt,
                           ROW_NUMBER() OVER (
                               PARTITION BY {strata_expr}
                               ORDER BY hash(_rn, {int(seed)})
                           ) AS _layer_rn
                    FROM numbered
                )
                SELECT * EXCLUDE (_rn, _layer_cnt, _layer_rn)
                FROM stratified
                WHERE _layer_rn <= GREATEST(1, CAST(ROUND(_layer_cnt * {float(sample_rate)}) AS BIGINT))
            ) TO '{out_posix}' (HEADER, DELIMITER ',');
            """
        )

        # 3. 总体 vs 样本无偏性标准误（SE）核验
        all_check_cols: List[str] = list(strata_cols) + list(check_num_cols)
        pop_aggs = ", ".join(
            [f"AVG({c}) AS mean_{c}, STDDEV_SAMP({c}) AS sd_{c}" for c in all_check_cols]
        )
        smp_aggs = ", ".join([f"AVG({c}) AS mean_{c}" for c in all_check_cols])

        pop_row = con.execute(f"SELECT COUNT(*) AS n, {pop_aggs} FROM {src_reader}").df().iloc[0]
        smp_row = con.execute(f"SELECT COUNT(*) AS n, {smp_aggs} FROM {smp_reader}").df().iloc[0]

        n_pop, n_smp = int(pop_row["n"]), int(smp_row["n"])
        fpc = max(0.0, 1.0 - (n_smp / max(1, n_pop))) ** 0.5  # 有限总体校正因子

        audit_rows = []
        for col in all_check_cols:
            mu_pop = float(pop_row[f"mean_{col}"])
            sd_pop = float(pop_row[f"sd_{col}"] or 0.0)
            mu_smp = float(smp_row[f"mean_{col}"])
            diff = abs(mu_smp - mu_pop)
            theo_se = fpc * sd_pop / (max(1, n_smp) ** 0.5) if sd_pop > 0 else 0.0
            z_ratio = (diff / theo_se) if theo_se > 0 else 0.0
            is_stratum = col in strata_cols
            audit_rows.append(
                {
                    "column": col,
                    "role": "stratum" if is_stratum else "covariate",
                    "pop_mean": round(mu_pop, 6),
                    "sample_mean": round(mu_smp, 6),
                    "abs_diff": round(diff, 6),
                    "se_multiple": round(z_ratio, 3),
                    "unbiased_pass": (diff < 1e-3) if is_stratum else (z_ratio < 1.96),
                }
            )
        audit_df = pd.DataFrame(audit_rows)
    finally:
        con.close()
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)

    return {
        "population_rows": n_pop,
        "sample_rows": n_smp,
        "strata_distribution": strata_df,
        "unbiasedness_audit": audit_df,
        "all_passed": bool(audit_df["unbiased_pass"].all()),
    }



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="DuckDB Out-of-Core Stratified Sampler & Unbiasedness Auditor")
    parser.add_argument("--input", required=True, help="Path to raw CSV / CSV.GZ / Parquet file")
    parser.add_argument("--output", required=True, help="Output sampled CSV path")
    parser.add_argument("--strata", nargs="+", default=["treatment", "exposure", "visit", "conversion"])
    parser.add_argument("--covariates", nargs="+", default=["f0", "f2", "f9"])
    parser.add_argument("--rate", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    res = run_stratified_sample_and_audit(
        raw_path=args.input,
        sample_path=args.output,
        strata_cols=args.strata,
        check_num_cols=args.covariates,
        sample_rate=args.rate,
        seed=args.seed,
    )
    print(f"Population: {res['population_rows']:,} -> Sample: {res['sample_rows']:,} | All Passed: {res['all_passed']}")
    print(res["unbiasedness_audit"].to_string(index=False))
