# MySQL 8.0 四层分析数仓与防错位质量审计 SQL 模板

## 目录
1. [Layer 1 & 2：Raw 原表与 Staging 索引保护表 DDL](#1-layer-1--2raw-原表与-staging-索引保护表-ddl)
2. [审计模板 A：实验串组、漏斗倒挂与窗口函数去重甄别](#2-审计模板-a实验串组漏斗倒挂与窗口函数去重甄别)
3. [审计模板 B：两层 CTE + CROSS JOIN 众数端点扫描（防 MySQL 8 求值错位）](#3-审计模板-b两层-cte--cross-join-众数端点扫描防-mysql-8-求值错位)
4. [Layer 3 & 4：1e-9 容差冷启动特征工程与 DENSE_RANK 业务视图](#4-layer-3--41e-9-容差冷启动特征工程与-dense_rank-业务视图)

---

## 1. Layer 1 & 2：Raw 原表与 Staging 索引保护表 DDL

```sql
CREATE DATABASE IF NOT EXISTS analytics_wh DEFAULT CHARACTER SET utf8mb4;
USE analytics_wh;

-- Layer 1: Raw 原表（保留导入原始面貌，连续特征强制使用 IEEE 754 DOUBLE）
CREATE TABLE IF NOT EXISTS raw_events (
    f0 DOUBLE NOT NULL,
    f1 DOUBLE NOT NULL,
    f2 DOUBLE NOT NULL,
    treatment  TINYINT NOT NULL,
    exposure   TINYINT NOT NULL,
    visit      TINYINT NOT NULL,
    conversion TINYINT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Layer 2: Staging 工作表（补充自增代理主键与高频分组联合 B+ 树索引）
DROP TABLE IF EXISTS stg_events;
CREATE TABLE stg_events LIKE raw_events;

ALTER TABLE stg_events
    ADD COLUMN user_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY FIRST,
    ADD INDEX idx_treat_exp   (treatment, exposure),
    ADD INDEX idx_treat_visit (treatment, visit),
    ADD INDEX idx_treat_conv  (treatment, conversion);

INSERT INTO stg_events (f0, f1, f2, treatment, exposure, visit, conversion)
SELECT f0, f1, f2, treatment, exposure, visit, conversion
FROM raw_events;
```

> **客户端 `Error 2068` 高速导数补充**：当 Workbench 客户端拦截 `LOAD DATA LOCAL INFILE` 时，使用 Python `pymysql.connect(host="127.0.0.1", user="root", database="analytics_wh", local_infile=True, ...)`（凭据通过 `getpass.getpass()` 运行时安全读取）执行 `LOAD DATA LOCAL INFILE '...' INTO TABLE raw_events FIELDS TERMINATED BY ',' LINES TERMINATED BY '\n' IGNORE 1 LINES;`。

---

## 2. 审计模板 A：实验串组、漏斗倒挂与窗口函数去重甄别

```sql
-- 1) 物理隔离与漏斗单调性零容忍核查（健康基准：两项违规均必须 = 0）
SELECT
    SUM(CASE WHEN treatment = 0 AND exposure = 1 THEN 1 ELSE 0 END) AS control_contamination_rows,
    SUM(CASE WHEN conversion = 1 AND visit = 0   THEN 1 ELSE 0 END) AS funnel_inversion_rows,
    SUM(CASE WHEN treatment NOT IN (0, 1) OR exposure NOT IN (0, 1)
               OR visit NOT IN (0, 1) OR conversion NOT IN (0, 1) THEN 1 ELSE 0 END) AS invalid_binary_rows
FROM stg_events;

-- 2) 特征撞车与全列重复双口径甄别（偏斜 A/B 实验中只打标审计，严禁 DELETE 硬删！）
WITH dup_scan AS (
    SELECT
        user_id,
        ROW_NUMBER() OVER (PARTITION BY f0, f1, f2 ORDER BY user_id) AS feat_dup_rn,
        ROW_NUMBER() OVER (PARTITION BY f0, f1, f2, treatment, exposure, visit, conversion
                           ORDER BY user_id) AS exact_dup_rn
    FROM stg_events
)
SELECT
    COUNT(*) AS total_rows,
    SUM(CASE WHEN feat_dup_rn  > 1 THEN 1 ELSE 0 END) AS extra_feature_dup_rows,
    SUM(CASE WHEN exact_dup_rn > 1 THEN 1 ELSE 0 END) AS extra_exact_dup_rows
FROM dup_scan;
```

---

## 3. 审计模板 B：两层 CTE + CROSS JOIN 众数端点扫描（防 MySQL 8 求值错位）

- ❌ **错误反模式**：在 `SELECT col, COUNT(*) AS freq, COUNT(*) * 100.0 / (SELECT COUNT(*) FROM stg_events) ... GROUP BY col ORDER BY freq DESC LIMIT 1` 的多个 `UNION ALL` 分支中，MySQL 8.0 优化器可能发生聚合上下文错位导致百分比恒输出 `0.00`。
- ✅ **正确规范模板**：先在独立 CTE 求总行数与各列 Top-1 众数频次，最外层再 `CROSS JOIN total_cnt` 做除法：

```sql
WITH total_cnt AS (
    SELECT COUNT(*) AS n_total FROM stg_events
),
base_stats AS (
    SELECT 'f0' AS feature, MIN(f0) AS min_v, MAX(f0) AS max_v, AVG(f0) AS mean_v, STDDEV_SAMP(f0) AS sd_v FROM stg_events
    UNION ALL
    SELECT 'f1', MIN(f1), MAX(f1), AVG(f1), STDDEV_SAMP(f1) FROM stg_events
    UNION ALL
    SELECT 'f2', MIN(f2), MAX(f2), AVG(f2), STDDEV_SAMP(f2) FROM stg_events
),
top_modes AS (
    (SELECT 'f0' AS feature, f0 AS mode_val, COUNT(*) AS mode_rows FROM stg_events GROUP BY f0 ORDER BY mode_rows DESC LIMIT 1)
    UNION ALL
    (SELECT 'f1', f1, COUNT(*) AS mode_rows FROM stg_events GROUP BY f1 ORDER BY mode_rows DESC LIMIT 1)
    UNION ALL
    (SELECT 'f2', f2, COUNT(*) AS mode_rows FROM stg_events GROUP BY f2 ORDER BY mode_rows DESC LIMIT 1)
)
SELECT
    b.feature,
    ROUND(b.min_v, 6)  AS min_val,
    ROUND(b.max_v, 6)  AS max_val,
    ROUND(b.mean_v, 6) AS mean_val,
    ROUND(b.sd_v, 6)   AS sd_val,
    ROUND(m.mode_val, 6) AS top1_mode,
    m.mode_rows,
    ROUND(m.mode_rows * 100.0 / t.n_total, 2) AS mode_share_pct,
    CASE
        WHEN ABS(m.mode_val - b.min_v) <= 1e-9 THEN 'Min_Endpoint_Baseline'
        WHEN ABS(m.mode_val - b.max_v) <= 1e-9 THEN 'Max_Endpoint_Baseline (Neg-Encoded)'
        ELSE 'Interior_Mode'
    END AS baseline_type
FROM base_stats b
JOIN top_modes m USING (feature)
CROSS JOIN total_cnt t;
```

---

## 4. Layer 3 & 4：1e-9 容差冷启动特征工程与 DENSE_RANK 业务视图

```sql
-- Layer 3: 固化标准化列与零泄漏冷启动活跃信号计数表
DROP TABLE IF EXISTS feat_events;
CREATE TABLE feat_events AS
WITH stats AS (
    SELECT
        MIN(f0) AS min_f0, AVG(f0) AS avg_f0, STDDEV_SAMP(f0) AS sd_f0,
        MAX(f1) AS max_f1, AVG(f1) AS avg_f1, STDDEV_SAMP(f1) AS sd_f1, -- 假设 f1 为右端点基线
        MIN(f2) AS min_f2, AVG(f2) AS avg_f2, STDDEV_SAMP(f2) AS sd_f2
    FROM stg_events
)
SELECT
    s.user_id,
    s.f0, s.f1, s.f2,
    -- 防除零 Z-Score 标准化
    (s.f0 - st.avg_f0) / NULLIF(st.sd_f0, 0) AS z_f0,
    (s.f1 - st.avg_f1) / NULLIF(st.sd_f1, 0) AS z_f1,
    (s.f2 - st.avg_f2) / NULLIF(st.sd_f2, 0) AS z_f2,
    -- 1e-9 容差判定各维度是否偏离冷启动默认端点（严禁引用分流后结果列！）
    (CASE WHEN ABS(s.f0 - st.min_f0) > 1e-9 THEN 1 ELSE 0 END +
     CASE WHEN ABS(s.f1 - st.max_f1) > 1e-9 THEN 1 ELSE 0 END +
     CASE WHEN ABS(s.f2 - st.min_f2) > 1e-9 THEN 1 ELSE 0 END) AS active_signal_count,
    s.treatment, s.exposure, s.visit, s.conversion
FROM stg_events s
CROSS JOIN stats st;

ALTER TABLE feat_events ADD PRIMARY KEY (user_id), ADD INDEX idx_active_treat (active_signal_count, treatment);

-- Layer 4: 各活跃层级 A/B 净增益排名业务视图
CREATE OR REPLACE VIEW vw_activity_uplift_rank AS
WITH tier_agg AS (
    SELECT
        active_signal_count,
        COUNT(*) AS n_users,
        AVG(CASE WHEN treatment = 1 THEN exposure END) * 100.0 AS treated_exposure_pct,
        AVG(CASE WHEN treatment = 0 THEN visit END)    * 100.0 AS ctrl_visit_pct,
        AVG(CASE WHEN treatment = 1 THEN visit END)    * 100.0 AS treat_visit_pct
    FROM feat_events
    GROUP BY active_signal_count
)
SELECT
    active_signal_count,
    n_users,
    ROUND(treated_exposure_pct, 2) AS treated_exposure_pct,
    ROUND(ctrl_visit_pct, 2)       AS ctrl_visit_pct,
    ROUND(treat_visit_pct, 2)      AS treat_visit_pct,
    ROUND(treat_visit_pct - ctrl_visit_pct, 3) AS visit_itt_lift_pp,
    DENSE_RANK() OVER (ORDER BY (treat_visit_pct - ctrl_visit_pct) DESC) AS lift_rank
FROM tier_agg;
```
