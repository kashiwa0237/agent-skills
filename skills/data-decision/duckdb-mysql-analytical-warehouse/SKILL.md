---
name: duckdb-mysql-analytical-warehouse
description: >-
  千万级大表核外（Out-of-Core）流式体检、确定性自加权分层随机抽样与 MySQL 8.0 四层分析数仓（Raw → Staging → Feature → View）工程指南。覆盖：防内存溢出的 DuckDB 哈希分层抽样与标准误无偏核验、MySQL Error 2068 本地导数绕行、UNION ALL + LIMIT 1 标量子查询错位修复、A/B 偏斜分流下重复行“只标不删”防偏铁律、以及匿名脱敏特征的端点众数冷启动信号挖掘。每当用户处理百万/千万级 CSV/Parquet 抽样、搭建 SQL 数据清洗数仓或对匿名连续特征做探索与衍生时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: data-decision
  version: "1.0.0"
---

# 千万级核外分层抽样与 MySQL 8.0 四层分析数仓工程

将“大表直接读崩内存、随意截断产生有偏样本、粗暴 `DELETE` 破坏实验分流”的低质量清洗，升级为可复现、统计无偏、零数据泄漏的企业级数仓流水线。

## 一、 优先级防坑总表（按破坏力排序）

| 优先级 | 环节 | 严重度 | 核心工程与统计红线 |
| :---: | :--- | :---: | :--- |
| 1 | 大表读取与抽样 | **CRITICAL** | 严禁 `pd.read_csv()` 硬吞大表或 `HEAD / LIMIT N` 截断抽样；必须用 DuckDB 流式扫描 + 唯一行号哈希分层抽样 |
| 2 | 实验数据去重 | **CRITICAL** | 在不对称分流（如 85:15）实验中，严禁物理 `DELETE` 全列重复的冷启动行，否则定向误删大组新客制造事后选择偏误 |
| 3 | 浮点列类型定义 | **HIGH** | 连续特征在 MySQL 中一律定义为 IEEE 754 `DOUBLE`，严禁用单精度 `FLOAT`（仅 7 位有效数字，截断后端点判等失效） |
| 4 | MySQL 8 众数聚合 | **HIGH** | 严禁在 `UNION ALL` 的 `GROUP BY ... LIMIT 1` 分支内嵌 `(SELECT COUNT(*))`，必须拆为两层 CTE 再 `CROSS JOIN` |
| 5 | 特征防泄漏与分箱 | **HIGH** | 衍生特征严禁引用分流后结果列（`exposure/visit/conversion`）；零膨胀特征慎用 `NTILE(10)` 盲目等频切桶 |

---

## 二、 标准四步执行工作流

### Step 1：DuckDB 核外流式全量体检与确定性自加权分层抽样
面对百万/千万级 `.csv.gz` 原始文件，先在不驻留内存的前提下摸清全量基线并抽出等比例自加权（Self-Weighting）无偏样本：
1. **流式状态空间审计**：核查总行数、缺失值以及核心二元/分类状态列的全部联合组合（如排查 `treatment=0 AND exposure=1` 串组污染或 `visit=0 AND conversion=1` 漏斗倒挂是否为 `0`）。
2. **五步确定性联合分层抽样**：
   - ❌ **错误写法**：`ORDER BY hash(f0, f1)`（全冷启动用户的特征值完全相同，哈希值撞车无法随机打散！）或简单随机抛硬币（稀有正例层如 `0.29%` 转化率会产生剧烈人数漂移）。
   - ✅ **正确写法**：先用 `ROW_NUMBER() OVER () AS _rn` 赋唯一物理行号 → 按核心状态列 `PARTITION BY` 建独立抽样层 → 层内按 `ORDER BY hash(_rn, seed)` 均匀洗牌编号 → 每层统一截取前 `ROUND(_layer_cnt * rate)` 行。由于各层抽样率均为常数 $f$，样本自动具备自加权无偏性，且分层状态变量的抽样方差严格降为 **0**。
3. **强制无偏性交差核验**：抽样落盘后，必须对比全量母体与样本在全部目标列及代表性连续特征上的均值差，要求连续特征偏差落在 **$1.96 \times \text{SE}$** 理论随机抽样标准误以内。
   - 直接调用本技能脚本完成全流程体检、抽样与 SE 核验：[scripts/duckdb_stratified_sampler.py](./scripts/duckdb_stratified_sampler.py)。

### Step 2：MySQL 8.0 高速装载与四层数仓隔离
严格按 `Raw（原表底片）→ Staging（代理主键+复合索引+审计）→ Feature（标准化+衍生特征）→ View（业务聚合视图）` 四层推进（完整建表与查询模板见 [references/mysql8-warehouse-templates.md](./references/mysql8-warehouse-templates.md)）：
- **绕行 Workbench `Error 2068`**：新版 MySQL Workbench 默认在客户端侧拒绝 `LOAD DATA LOCAL INFILE`。保持服务端 `SET GLOBAL local_infile = 1` 后，改用 Python `pymysql.connect(..., local_infile=True)` 流式灌入 `raw` 表（70 万行约 4 秒），再在 SQL 内用 `CREATE TABLE staging LIKE raw` + `ALTER TABLE ADD user_id AUTO_INCREMENT PRIMARY KEY FIRST` 构建工作表。
- **审计打标代替物理硬删**：用 `ROW_NUMBER() OVER (PARTITION BY <全部列> ORDER BY user_id)` 检出重复行时，若数据源自无显式 ID 的用户行为快照，重复行往往代表“所有维度均处于零行为默认值且未转化的独立纯新客”。在 85:15 偏斜实验中实验组撞车新客远多于对照组，必须在视图或特征层标记 `is_exact_dup` 备查，**绝不物理硬删**。

### Step 3：破译匿名脱敏特征的“端点众数冷启动密码”
当面对脱敏仿射变换后的连续特征（如 `f0..f11`）时，不要直接当黑盒扔进模型，按以下三步做分布破译：
1. **扫描全局极值与 Top-1 众数占比**：统计每列的 `MIN`、`MAX`、`AVG`、`STDDEV_SAMP`、众数 `mode_val` 及其全表占比 `mode_pct`。
2. **识别冷启动端点与双生配对**：
   - 若某列众数严格等于 `MIN`（正向编码）或 `MAX`（负向脱敏编码）且占比极高（如 25%–99%），该端点即为**“历史零行为默认底值（冷启动基线）”**；
   - 若两列的众数出现行数连个位数都完全相等，说明二者是同一业务事件衍生的“频次 + 近度/时间衰减”双生特征。
3. **容差 `1e-9` 构造活跃信号计数（`active_signal_count`）**：
   - 用 `ABS(col - baseline_endpoint) > 1e-9` 判定该维度是否脱离冷启动（既防 IEEE 754 末位 `1e-16` 浮点微差漏判，又不误伤窄幅真实特征），累加非默认维度数得到零泄漏的高区分度综合活跃度得分。
   - 计算 Z-Score 时务必使用 `(col - avg_col) / NULLIF(sd_col, 0)` 防除零崩溃。

### Step 4：规避零膨胀特征的 `NTILE(10)` 同值跨桶伪影
当某特征有 70%+ 样本挤在同一冷启动默认值上时，直接 `NTILE(10) OVER (ORDER BY col)` 会把完全相同的默认值强行劈进前 7~8 个分位桶，制造“前 7 桶指标完全平躺”的伪影。**规范做法**：先按是否等于端点基线拆出 `0_Inactive_Baseline` 独立桶，仅对脱离基线的活跃子集执行分位数切桶，或改用多维 `active_signal_count` 业务金字塔分层（如低活底座 / 中活成长 / 高活塔尖）。

---

## 三、 附带资源索引

- **可执行核外抽样与无偏验证脚本**：[scripts/duckdb_stratified_sampler.py](./scripts/duckdb_stratified_sampler.py)
- **MySQL 8.0 四层数仓与防错位审计 SQL 模板**：[references/mysql8-warehouse-templates.md](./references/mysql8-warehouse-templates.md)
