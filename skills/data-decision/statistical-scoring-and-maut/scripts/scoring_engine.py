"""通用统计清洗、跨平台贝叶斯口碑平滑与 MAUT 多属性效用排序引擎（零第三方依赖）。"""

import math
import statistics
from typing import Any, Dict, List, Tuple


def compute_bayesian_rating(
    platforms: List[Dict[str, Any]],
    prior_m: int = 500,
    prior_c: float = 7.3,
) -> Dict[str, Any]:
    """计算跨平台贝叶斯加权平滑评分：WR = (v/(v+m))*R + (m/(v+m))*C。"""
    total_votes = 0
    weighted_sum = 0.0
    for p in platforms:
        score = float(p.get("score_10") or 0.0)
        votes = int(p.get("votes") or 0)
        if score > 0 and votes > 0:
            total_votes += votes
            weighted_sum += score * votes
        elif score > 0:
            total_votes += 50
            weighted_sum += score * 50

    if total_votes == 0:
        return {"raw_avg_10": 0.0, "bayesian_score_10": prior_c, "total_sample_votes": 0}

    raw_r = weighted_sum / total_votes
    wr = (total_votes / (total_votes + prior_m)) * raw_r + (prior_m / (total_votes + prior_m)) * prior_c
    return {
        "raw_avg_10": round(raw_r, 2),
        "bayesian_score_10": round(wr, 2),
        "total_sample_votes": total_votes,
    }


def clean_outlier_prices(
    raw_prices: List[float],
    base_price: float,
    low_ratio: float = 0.22,
    high_ratio: float = 1.60,
    fallback_discount: float = 0.58,
) -> Dict[str, Any]:
    """按基准价截尾区间剔除异常报价，并输出中位数稳健估计价。"""
    ref = base_price if base_price > 0 else 50.0
    lower, upper = round(ref * low_ratio, 2), round(ref * high_ratio, 2)
    valid = [p for p in raw_prices if lower <= p <= upper]
    outliers = [p for p in raw_prices if p < lower or p > upper]
    est_price = round(statistics.median(valid), 2) if valid else round(ref * fallback_discount, 2)
    return {
        "estimated_price": est_price,
        "valid_prices": valid,
        "filtered_outliers": outliers,
        "bounds": (lower, upper),
    }


def time_utility_score(hours: float) -> float:
    """对数时间贴现效用函数：将等待小时数映射为 0~100 分时间满意度。"""
    return round(100.0 / (1.0 + 0.35 * math.log(1.0 + max(0.0, float(hours)) * 2.0)), 1)


def cost_utility_score(cost: float, reference_price: float) -> float:
    """金钱节省效用函数：0 元记 100 分，随占基准价比例线性递减。"""
    ratio = max(0.0, float(cost)) / max(20.0, float(reference_price))
    return round(max(5.0, min(100.0, 100.0 - 55.0 * ratio)), 1)


def rank_options_maut(
    options: List[Dict[str, Any]],
    reference_price: float,
    preference: str = "综合均衡",
    bayesian_score: float = 7.5,
    sample_votes: int = 500,
) -> List[Dict[str, Any]]:
    """按 MAUT 多属性效用模型对候选方案综合打分并降序排列。

    每个 option 字典需包含：
    - name: 方案名称
    - cost: 预计金钱成本（元）
    - hours: 预计等待/获取耗时（小时）
    - is_zero_risk (可选): 是否属于免费/低沉没成本试错渠道
    - is_ownership (可选): 是否属于买断/全新持有渠道
    """
    weight_map: Dict[str, Tuple[float, float]] = {
        "最快到手": (0.75, 0.25),
        "省钱优先": (0.25, 0.75),
        "买新书收藏": (0.40, 0.60),
        "综合均衡": (0.50, 0.50),
    }
    w_time, w_cost = weight_map.get(preference, (0.50, 0.50))
    trial_bonus = 6.0 if (sample_votes < 200 or bayesian_score < 7.0) else 0.0

    scored: List[Dict[str, Any]] = []
    for opt in options:
        u_t = time_utility_score(float(opt.get("hours", 0.0)))
        u_c = cost_utility_score(float(opt.get("cost", 0.0)), reference_price)
        bonus = 0.0
        if opt.get("is_zero_risk"):
            bonus += trial_bonus
            if preference == "买新书收藏":
                bonus -= 10.0
        if opt.get("is_ownership") and preference == "买新书收藏":
            bonus += 10.0

        total = round(max(0.0, min(100.0, w_time * u_t + w_cost * u_c + bonus)), 1)
        scored.append({**opt, "utility_score": total})

    scored.sort(key=lambda x: x["utility_score"], reverse=True)
    return scored
