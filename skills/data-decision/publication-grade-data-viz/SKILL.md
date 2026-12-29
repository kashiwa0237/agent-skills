---
name: publication-grade-data-viz
description: >-
  《经济学人》/ Nature 出版级 Python (Matplotlib) 商业与科研数据可视化设计系统。提供：Okabe-Ito 色盲安全低饱和学术色板、去顶右框线（Despine）与底层虚线网格规范、“左对齐结论型主标题 + 方法论副标题 + 底部样本量与统计口径溯源脚注”三段式叙事版式、因果与实验分析五大标准图式（Love Plot、含 HC3 误差棒偏差对比图、SHAP 蜂群图、Qini 曲线、双轴帕累托甜点图）以及防文本/图例重叠的 300-DPI 导出检查清单。每当用户要求绘制或美化用于 GitHub 开源 README、学术论文、高管汇报或简历作品集的高清统计图表时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: data-decision
  version: "1.0.0"
---

# 出版级（The Economist / Nature 风）Python 数据可视化规范

彻底告别 Matplotlib 默认“四周死黑框 + 刺眼高饱和红绿蓝 + 居中流水账标题 + 标注框撞图例”的廉价脚本感。

## 一、 出版级图表五大视觉铁律

1. **三段式信息层级（Three-Tier Editorial Hierarchy）**：
   - **主标题（左对齐粗体 `12pt`，深炭黑 `#0F172A`）**：直接写**核心量化结论**（如 `"Naive Exposure Comparison Overstates True LATE by +32%"`），绝不写 `"Bar Chart of Visit Rate"` 这种废话标题！
   - **副标题（左对齐常规 `9.2pt`，岩灰 `#475569`）**：紧跟主标题下方，交代子群指标、模型上下文或关键对比口径。
   - **底部溯源脚注（左下角 `8.5pt`，冷灰 `#64748B`）**：统一注明数据源、样本量 $N$、置信区间口径（如 `HC3 robust 95% CIs`）或计算公式定义。
2. **色盲友好低饱和语义色板（Semantic Palette）**：
   - **基准/对照组（Control / Baseline）**：永远退居冷灰 `#64748B` 或虚线，把视觉焦点让给核心发现；
   - **主结构与冠军模型**：深海军蓝 `#1B365D` / 科技蓝 `#2E6F9E`；
   - **正向因果净增益（Unbiased Lift / LATE）**：青绿 `#2A9D8F`；
   - **有偏误高估 / 负增益睡狗警示 / 关键转折对比**：珊瑚红 `#D1495B`；
   - **次级高亮（流量节省 / 共享表征对照）**：琥珀金 `#E09F3E`。
3. **极简呼吸感坐标系（Clean Despine & Behind-Data Grid）**：
   - 强制隐藏顶部与右侧脊线（`spines["top/right"].set_visible(False)`），左/下轴线柔化为 `#94A3B8`（线宽 `0.85`）；
   - 开启 `ax.set_axisbelow(True)` 将浅灰虚线网格（`#E2E8F0`）垫在柱体/曲线最底层，绝不让网格线切碎数据图形；图例默认去边框（`frameon=False`）或使用半透明细边白底避让数据区。
4. **防标注与图例碰撞检查（Zero-Overlap Discipline）**：
   - 双轴曲线（如左轴捕获率上升、右轴 ROI 倍数下降）在中间交叉时，引线文本框 `xytext` 与 `legend(bbox_to_anchor=...)` 必须错位排布在不同象限空白区（例如文本框放中上空白区 `(33%, 62%)`，图例压在右下空白区 `(0.99, 0.27)`）；
   - 柱顶标注数值时，提前将 `ylim` 上界拓宽 **15%–22%**，严禁数字顶破画布或撞上副标题；含负值柱（如 `-0.26 pp` 睡狗桶）时标注自动翻至柱底下方并显式加画 `y=0` 实基准线。
5. **高分辨率无裁切导出**：
   - 一律使用 `fig.savefig(path, dpi=300, bbox_inches="tight", facecolor="white")`，确保左对齐长副标题与底部负坐标脚注完整保留、零白边裁切。

---

## 二、 因果与商业分析五大标准图式选型表

| 业务表达目标 | 标准出版图式 | 必备视觉锚点 |
| :--- | :--- | :--- |
| 实验前多维协变量均衡证明 | **Love Plot（水平棒棒糖森林图）** | `x=0` 实竖线 + `±0.05` 红色虚线警戒界 + 界内 `#E6F4F1` 浅绿安全底色带 |
| 不依从选择偏误纠偏对比 | **三口径误差棒柱状图（ITT / 2SLS / Naive）** | ITT 与 LATE 必带 `95% CI` 工字误差棒；Naive 涂珊瑚红并标注 `(+X% Bias)` |
| 累积增量排序模型对决 | **Qini 累积增量曲线** | 必画 `(0,0)→(100%, Total)` 灰色点状随机投放对角线；图例括号内附四位 Qini 系数 |
| 个体增益分桶与反感客群识别 | **十分位观测净增益柱状图** | 大盘 ATE 水平虚线；头部桶青绿、腰部灰蓝、负增益桶翻红并拉引线框点明自然率 |
| 预算砍减与收益留存拍板 | **双纵轴帕累托 ROI 甜点曲线** | 左轴捕获率（蓝实线）+ 右轴相对 ROI 倍数（红虚线）+ `90%` 参考线与甜点箭头框 |

---

## 三、 开箱即用样式模块

直接复制或导入本技能附带的独立主题脚本 [scripts/editorial_plot_style.py](./scripts/editorial_plot_style.py)：
- `apply_editorial_style()`：一键注入全局 `rcParams`（字体、300 DPI、去顶右框、柔和网格）；
- `style_axis(ax, grid_axis="y")`：单子图网格置底与轴脊线精细美化；
- `set_editorial_header(ax, title, subtitle)`：标准双层左对齐结论标题与副标题；
- `add_source_footer(fig, text)`：标准左下角数据与统计口径溯源脚注。
