"""全家 FamilyMart 門市爬蟲 — 官方 api.map.com.tw(即時來源)。

依縣市查詢,回傳 JSONP(showStoreList(...)),px/py 即經緯度。
"""
from __future__ import annotations

import sys
from pathlib import Path

import json
import time

import pandas as pd
import requests

# 本檔在 src/collect/ 下執行,共用設定與 TGOS 位址工具仍住在 src/pipeline/。
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from config import CRAWL_DELAY, RAW, REQUEST_TIMEOUT, USER_AGENT
from retry import with_retry

ENDPOINT = "https://api.map.com.tw/net/familyShop.aspx"
KEY = "6F30E8BF706D653965BDE302661D1241F8BE9EBC"
HEADERS = {"User-Agent": USER_AGENT, "Referer": "https://www.family.com.tw/marketing/inquiry.aspx"}

CITIES = [
    "台北市", "基隆市", "新北市", "桃園市", "新竹市", "新竹縣", "苗栗縣",
    "台中市", "彰化縣", "南投縣", "雲林縣", "嘉義市", "嘉義縣", "台南市",
    "高雄市", "屏東縣", "宜蘭縣", "花蓮縣", "台東縣", "澎湖縣", "金門縣", "連江縣",
]


def get_city_stores(session: requests.Session, city: str) -> list[dict]:
    params = {
        "searchType": "ShopList", "type": "", "city": city,
        "area": "", "road": "", "fun": "showStoreList", "key": KEY,
    }
    r = session.get(ENDPOINT, params=params, headers=HEADERS, timeout=REQUEST_TIMEOUT)
    t = r.text.strip().replace("showStoreList(", "")
    if t.endswith(")"):
        t = t[:-1]
    data = json.loads(t)
    rows = []
    for s in data:
        rows.append({
            "brand": "familymart",
            "store_id": str(s.get("pkey", "")).strip(),
            "name": s.get("NAME", "").strip(),
            "phone": s.get("TEL", "").strip(),
            "address": s.get("addr", "").strip(),
            "city": city,
            "town": "",
            "lon": s.get("px"),
            "lat": s.get("py"),
        })
    return rows


def crawl() -> pd.DataFrame:
    session = requests.Session()
    all_rows: list[dict] = []
    for city in CITIES:
        rows = with_retry(lambda: get_city_stores(session, city), label=city)
        all_rows.extend(rows)
        print(f"  {city}: {len(rows)} 家(累計 {len(all_rows)})")
        time.sleep(CRAWL_DELAY)
    return pd.DataFrame(all_rows).drop_duplicates(subset=["store_id"])


if __name__ == "__main__":
    df = crawl()
    out = RAW / "cvs_family.csv"
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"\n完成:{len(df)} 家全家 → {out}")
    print(df[["store_id", "name", "city", "lon", "lat"]].head())
