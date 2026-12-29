"""出版级（The Economist / Nature 风格）Matplotlib 零耦合配色、三段式标题与坐标轴美化工具模块。"""

from typing import Dict, Optional

import matplotlib as mpl
import matplotlib.pyplot as plt

PALETTE: Dict[str, str] = {
    "navy": "#1B365D",        # 核心结构 / 第一主模型
    "blue": "#2E6F9E",        # 主指标曲线 / ITT / X-Learner
    "teal": "#2A9D8F",        # 正向无偏因果增益 / 2SLS LATE
    "coral": "#D1495B",       # 偏差警示 / 负增益睡狗 / 深度学习高亮对比
    "amber": "#E09F3E",       # 次级高亮（等效省流量 / 对照架构）
    "purple": "#7A5C91",      # 辅助模型线
    "cyan": "#4EA8DE",        # 辅助对照线
    "slate": "#64748B",       # 对照组 / 随机基线 / 脚注灰
    "charcoal": "#0F172A",    # 主标题与轴标题深炭黑
    "muted": "#475569",       # 副标题与刻度岩灰
    "grid": "#E2E8F0",        # 底层柔和网格线
    "spine": "#94A3B8",       # 左/下细轴线
    "safe_fill": "#E6F4F1",   # Love Plot 安全平衡区底色
    "callout_bg": "#FFFBEB",  # 甜点位注释框暖白底色
}


def apply_editorial_style() -> None:
    """注入全局出版级 Matplotlib rcParams（300 DPI、去顶右框线、无衬线清晰排版）。"""
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica", "Microsoft YaHei"],
            "axes.unicode_minus": False,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "savefig.dpi": 300,
            "axes.edgecolor": PALETTE["spine"],
            "axes.linewidth": 0.85,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.titlesize": 12.0,
            "axes.titleweight": "bold",
            "axes.titlecolor": PALETTE["charcoal"],
            "axes.labelsize": 10.5,
            "axes.labelcolor": PALETTE["charcoal"],
            "xtick.color": PALETTE["muted"],
            "ytick.color": PALETTE["muted"],
            "xtick.labelsize": 9.5,
            "ytick.labelsize": 9.5,
            "grid.color": PALETTE["grid"],
            "grid.linestyle": "--",
            "grid.linewidth": 0.75,
            "grid.alpha": 0.85,
            "legend.frameon": False,
            "legend.fontsize": 9.2,
        }
    )


def style_axis(ax: mpl.axes.Axes, grid_axis: str = "y") -> None:
    """隐藏顶/右框线并将柔和虚线网格置于数据图层最下方。"""
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(PALETTE["spine"])
    ax.spines["bottom"].set_color(PALETTE["spine"])
    ax.set_axisbelow(True)
    if grid_axis in ("x", "y", "both"):
        ax.grid(True, axis=grid_axis, color=PALETTE["grid"], linestyle="--", linewidth=0.75)
    else:
        ax.grid(False)


def set_editorial_header(
    ax: mpl.axes.Axes,
    title: str,
    subtitle: Optional[str] = None,
    title_y: float = 1.09,
    subtitle_y: float = 1.025,
) -> None:
    """在子图左上方渲染“粗体结论型主标题 + 灰色方法论副标题”双层版式。"""
    if subtitle:
        ax.text(
            0.0,
            title_y,
            title,
            transform=ax.transAxes,
            ha="left",
            va="bottom",
            fontsize=12.0,
            fontweight="bold",
            color=PALETTE["charcoal"],
        )
        ax.text(
            0.0,
            subtitle_y,
            subtitle,
            transform=ax.transAxes,
            ha="left",
            va="bottom",
            fontsize=9.2,
            color=PALETTE["muted"],
        )
    else:
        ax.set_title(
            title,
            loc="left",
            fontsize=12.0,
            fontweight="bold",
            color=PALETTE["charcoal"],
            pad=12,
        )


def add_source_footer(fig: mpl.figure.Figure, text: str, y_pos: float = -0.02) -> None:
    """在画布左下角添加数据来源、样本量与统计口径溯源脚注（配合 bbox_inches='tight' 导出）。"""
    fig.text(0.01, y_pos, text, ha="left", va="top", fontsize=8.5, color=PALETTE["slate"])
