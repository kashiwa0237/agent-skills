"""高德地图 Web 服务 LBS 防限流客户端与四维通勤核算模块。"""

import math
import time
from typing import Any, Dict, List
import httpx


def _clean_str(val: Any, default: str = "") -> str:
    """兼容高德 API 空字段返回 [] 或 None 的字符串清洗。"""
    if isinstance(val, list):
        return str(val[0]).strip() if val else default
    if val is None:
        return default
    return str(val).strip()


def haversine_distance_m(coords_a: str, coords_b: str) -> int:
    """计算两个 '经度,纬度' 坐标之间的地球球面直线距离（单位：米）。"""
    try:
        lon1, lat1 = [math.radians(float(x)) for x in coords_a.split(",")[:2]]
        lon2, lat2 = [math.radians(float(x)) for x in coords_b.split(",")[:2]]
        dlon, dlat = lon2 - lon1, lat2 - lat1
        a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
        return int(2 * 6371000 * math.asin(math.sqrt(a)))
    except Exception:
        return 999999


class AmapClient:
    """内置 <= 2.8 QPS 速率限制与 CUQPS 自动退避重试的高德 LBS 客户端。"""

    def __init__(self, api_key: str):
        self.api_key = api_key.strip()
        self._last_call_ts = 0.0

    def _get(self, url: str, params: Dict[str, Any]) -> Dict[str, Any]:
        query = {"key": self.api_key, **params}
        for _ in range(3):
            elapsed = time.time() - self._last_call_ts
            if elapsed < 0.35:
                time.sleep(0.35 - elapsed)
            self._last_call_ts = time.time()
            try:
                with httpx.Client(timeout=8.0) as client:
                    data = client.get(url, params=query).json()
                if "CUQPS" in str(data.get("info", "")):
                    time.sleep(0.6)
                    continue
                return data
            except Exception:
                time.sleep(0.4)
        return {}

    def reverse_geocode(self, coords: str) -> Dict[str, str]:
        """根据经纬度逆地理识别省、市（兼容直辖市）、区与详细地址。"""
        data = self._get("https://restapi.amap.com/v3/geocode/regeo", {"location": coords, "extensions": "base"})
        regeo = data.get("regeocode") or {}
        comp = regeo.get("addressComponent") or {}
        province = _clean_str(comp.get("province"))
        city = _clean_str(comp.get("city")) or province
        return {
            "coords": coords,
            "province": province,
            "city": city,
            "district": _clean_str(comp.get("district")),
            "address": _clean_str(regeo.get("formatted_address")),
        }

    def compare_commute_modes(self, origin: str, destination: str, city: str) -> Dict[str, Any]:
        """核算步行、骑行（v4）、公交地铁、驾车打车四维通勤耗时与绿色出行最短耗时。"""
        modes: Dict[str, str] = {}
        green_mins: List[int] = []

        w = self._get("https://restapi.amap.com/v3/direction/walking", {"origin": origin, "destination": destination})
        if w.get("status") == "1" and (w.get("route") or {}).get("paths"):
            p = w["route"]["paths"][0]
            mins = max(1, round(int(p.get("duration", 0)) / 60))
            modes["walking"] = f"步行约 {mins} 分钟 ({round(int(p.get('distance', 0)) / 1000, 1)} km)"
            green_mins.append(mins)

        b = self._get("https://restapi.amap.com/v4/direction/bicycling", {"origin": origin, "destination": destination})
        if b.get("errcode") == 0 and (b.get("data") or {}).get("paths"):
            p = b["data"]["paths"][0]
            mins = max(1, round(int(p.get("duration", 0)) / 60))
            modes["bicycling"] = f"骑行约 {mins} 分钟 ({round(int(p.get('distance', 0)) / 1000, 1)} km)"
            green_mins.append(mins)

        t = self._get(
            "https://restapi.amap.com/v3/direction/transit/integrated",
            {"origin": origin, "destination": destination, "city": city, "strategy": 0},
        )
        if t.get("status") == "1" and (t.get("route") or {}).get("transits"):
            tr = t["route"]["transits"][0]
            mins = max(1, round(int(tr.get("duration", 0)) / 60))
            modes["transit"] = f"公共交通约 {mins} 分钟"
            green_mins.append(mins)

        d = self._get("https://restapi.amap.com/v3/direction/driving", {"origin": origin, "destination": destination})
        if d.get("status") == "1" and (d.get("route") or {}).get("paths"):
            p = d["route"]["paths"][0]
            mins = max(1, round(int(p.get("duration", 0)) / 60))
            taxi = _clean_str((d.get("route") or {}).get("taxi_cost"))
            modes["driving"] = f"驾车约 {mins} 分钟" + (f"（打车约 ¥{round(float(taxi))}）" if taxi else "")

        return {
            "modes": modes,
            "green_commute_minutes": min(green_mins) if green_mins else 30,
        }
