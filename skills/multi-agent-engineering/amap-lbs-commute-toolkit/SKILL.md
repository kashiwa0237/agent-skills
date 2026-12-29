---
name: amap-lbs-commute-toolkit
description: >-
  高德地图 Web 服务 LBS 防限流客户端与多模态空间通勤核算工具包。涵盖：个人开发者 3 QPS 速率限制节流与 CUQPS 自动退避重试、空值字段返回空列表 [] 的安全清洗、直辖市逆地理 city=[] 自动回退 province、Haversine 地球球面直线距离预筛（大幅降低 API 调用消耗）、以及步行/骑行(v4 data.paths)/公交地铁/驾车打车四维路径规划聚合与移动端窄屏浓缩。每当用户要在 Python 或 Agent 中接入高德定位、POI 周边检索或计算多交通方式通勤时间时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: multi-agent-engineering
  version: "1.0.0"
---

# 高德地图 LBS 防限流与四维通勤核算工具包

封装高德地图 Web 服务在生产环境中最常踩的 5 个真实接口暗坑，可直接作为 AI Agent 的确定性空间计算工具。

## 一、 高德 Web 服务 5 个必避实测暗坑

1. **个人免费 Key `3 QPS` 限流**：并发调用极易触发 `CUQPS_HAS_EXCEEDED_THE_LIMIT` 报错；客户端内部必须强制节流（相邻请求间隔 `>= 0.35s`）并在命中 `CUQPS` 时自动退避重试。
2. **空字段返回空列表 `[]`**：高德 JSON 接口在字段为空时经常返回 `[]` 而非 `""` 或 `null`，直接 `.strip()` 会抛 `AttributeError`，必须通过统一 `_clean_str()` 清洗。
3. **直辖市逆地理编码 `city` 为空**：北京、上海、天津、重庆的 `addressComponent.city` 返回 `[]`，必须回退取 `province`。
4. **骑行路径接口版本差异**：步行/驾车/公交在 `/v3/direction/...`（路径位于 `route.paths`），而骑行在 `/v4/direction/bicycling`（路径位于 `data.paths`）。
5. **先球面粗排、再精算路径**：有大量候选地点时，先用零 API 消耗的 `haversine_distance_m()` 按直线距离取 Top-K，再对 Top-K 调用路径规划，可将高德配额消耗降低 80% 以上。

## 二、 直接调用附带脚本

附带纯净客户端 [scripts/amap_client.py](./scripts/amap_client.py)（需安装 `httpx`，密钥通过参数传入，零硬编码）：
- `AmapClient(api_key).reverse_geocode(coords)`：逆地理动态识别城市与详细地址
- `AmapClient(api_key).compare_commute_modes(origin, dest, city)`：一键核算步行/骑行/公交/驾车四维耗时
- `haversine_distance_m(coords_a, coords_b)`：零配额消耗的地球球面距离计算
