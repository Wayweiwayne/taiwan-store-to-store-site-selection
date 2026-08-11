"""蝦皮店到店(SPX)取貨點抓取 —— 分析的「目標通路」圖層。

端點於 2026-07-24 由 spx.tw/service-point 前端 XHR 逆向取得:
    GET /api/service-point/point/around/list?latitude=&longitude=&radius=&selected_radius=
公開、無需 auth/cookie。回傳「半徑內最近 100 筆」門市(硬上限)。

因單次上限 100,採**自適應四叉樹(adaptive quadtree)**掃全台:
每格以「格中心 + 到角落距離為半徑」查詢,圓涵蓋整格;
若回傳達 100(取盡上限)則將格切四份遞迴細分,否則該格已蒐集完整。
全域以門市 id 去重,保證完整且只在密集都會細分。
不帶任何 support_* 服務過濾 → 取得所有型態(一般店 + 智取店)的完整母體。
"""
from __future__ import annotations

import sys
from pathlib import Path

import json
import math
import time

import pandas as pd
import requests

# 本檔在 src/collect/ 下執行,共用設定與 TGOS 位址工具仍住在 src/pipeline/。
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from config import (
    CRAWL_DELAY,
    INTERIM,
    RAW,
    REQUEST_TIMEOUT,
    SHOPEE_AROUND_LIST,
    SHOPEE_PAGE_CAP,
    USER_AGENT,
)

# 掃描範圍(含離島)。矩形涵蓋台灣本島 + 澎湖 + 金門 + 馬祖;
# 海面/中國一側的空格會回傳 0 筆而自然剪枝,成本低。
SEED_BOXES = [
    # (lon_min, lat_min, lon_max, lat_max)
    (119.3, 21.85, 122.05, 25.35),  # 本島 + 澎湖 + 蘭嶼/綠島
    (118.10, 24.30, 118.55, 24.60),  # 金門
    (119.85, 25.90, 120.55, 26.40),  # 馬祖(連江)
]

MAX_DEPTH = 13          # 遞迴深度上限(防呆;正常都會區約 6–8 層收斂)
MIN_SPAN_DEG = 0.0004   # 約 40–45 公尺,小於此不再細分(防無限遞迴)

_session = requests.Session()
_session.headers.update({"User-Agent": USER_AGENT, "accept": "application/json"})


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def query(lat: float, lon: float, radius_m: int, retries: int = 3) -> list[dict]:
    """呼叫 around/list,回傳門市 list(失敗重試)。"""
    params = {
        "latitude": f"{lat:.7f}",
        "longitude": f"{lon:.7f}",
        "radius": int(radius_m),
        "selected_radius": int(radius_m),
    }
    for attempt in range(retries):
        try:
            r = _session.get(SHOPEE_AROUND_LIST, params=params, timeout=REQUEST_TIMEOUT)
            r.raise_for_status()
            j = r.json()
            if j.get("retcode") != 0:
                raise ValueError(f"retcode={j.get('retcode')} msg={j.get('message')}")
            return (j.get("data") or {}).get("list") or []
        except Exception as e:  # noqa: BLE001
            if attempt == retries - 1:
                print(f"  ! 查詢失敗 ({lat:.4f},{lon:.4f}) r={radius_m}: {e}")
                return []
            time.sleep(1.5 * (attempt + 1))
    return []


def crawl() -> dict[int, dict]:
    """四叉樹掃全台,回傳 {store_id: raw_record}。"""
    stores: dict[int, dict] = {}
    stack: list[tuple[float, float, float, float, int]] = [
        (lo, la, hi_lo, hi_la, 0) for (lo, la, hi_lo, hi_la) in SEED_BOXES
    ]
    calls = 0
    while stack:
        lon_min, lat_min, lon_max, lat_max, depth = stack.pop()
        clat = (lat_min + lat_max) / 2
        clon = (lon_min + lon_max) / 2
        # 半徑 = 中心到角落(圓涵蓋整格)
        radius = _haversine_m(clat, clon, lat_max, lon_max)

        lst = query(clat, clon, math.ceil(radius))
        calls += 1
        for s in lst:
            sid = s.get("id")
            if sid is not None:
                stores[sid] = s

        span = max(lon_max - lon_min, lat_max - lat_min)
        # 達上限且仍可細分 → 切四份;否則此格已取盡
        if len(lst) >= SHOPEE_PAGE_CAP and depth < MAX_DEPTH and span > MIN_SPAN_DEG:
            mlon = (lon_min + lon_max) / 2
            mlat = (lat_min + lat_max) / 2
            stack.extend([
                (lon_min, lat_min, mlon, mlat, depth + 1),
                (mlon, lat_min, lon_max, mlat, depth + 1),
                (lon_min, mlat, mlon, lat_max, depth + 1),
                (mlon, mlat, lon_max, lat_max, depth + 1),
            ])

        if calls % 25 == 0:
            print(f"  ...已查詢 {calls} 格,累計去重門市 {len(stores)},待處理格 {len(stack)}")
        time.sleep(CRAWL_DELAY)

    print(f"完成掃描:共 {calls} 次查詢,去重後 {len(stores)} 家門市。")
    return stores


def to_frame(stores: dict[int, dict]) -> pd.DataFrame:
    rows = []
    for s in stores.values():
        ad = {}
        try:
            ad = json.loads(s.get("address_data") or "{}")
        except (TypeError, ValueError):
            pass
        alias = str(s.get("alias") or "")
        rows.append({
            "store_id": s.get("id"),
            "station_id": s.get("station_id"),
            "name": alias,
            "is_zhiqu": int("智取" in alias),          # 智取店 vs 一般店
            "sp_point_type": s.get("sp_point_type"),
            "is_spx_point": s.get("is_spx_point"),
            "address": s.get("address"),
            "city": ad.get("city"),
            "district": ad.get("district"),
            "uptown": ad.get("uptown"),
            "phone": s.get("phone"),
            "point_status": s.get("point_status"),
            "is_opening": s.get("is_opening"),
            "lon": s.get("longitude"),
            "lat": s.get("latitude"),
        })
    df = pd.DataFrame(rows).sort_values("store_id").reset_index(drop=True)
    return df


def report(df: pd.DataFrame) -> None:
    print(f"\n門市總數:{len(df)}")
    print(f"智取店:{int(df['is_zhiqu'].sum())} | 一般店:{int((df['is_zhiqu'] == 0).sum())}")
    print("縣市分佈(前 10):")
    print(df["city"].value_counts().head(10).to_string())
    bad = df[(df["lat"].isna()) | (df["lon"].isna())
             | (df["lat"] < 21) | (df["lat"] > 27)
             | (df["lon"] < 118) | (df["lon"] > 123)]
    print(f"座標異常筆數:{len(bad)}")


if __name__ == "__main__":
    stores = crawl()
    # 保留原始 JSON 供追溯/重算
    (INTERIM / "shopee_raw.json").write_text(
        json.dumps(list(stores.values()), ensure_ascii=False), encoding="utf-8"
    )
    df = to_frame(stores)
    report(df)
    out = RAW / "shopee_points.csv"
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"\n完成 → {out}")
