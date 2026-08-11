# -*- coding: utf-8 -*-
"""OK mart 門市地址清單爬取。

OK 官網門市查詢 `convenient_shopSearch_Result.aspx` 為公開 GET 端點,
以 city 參數回傳該縣市所有門市(名稱+地址+店號)。**站上僅有地址,
無經緯度**(地圖以 Google Maps 地址查詢字串呈現),故此腳本只取地址,
座標留待後續 geocode。逐縣市查詢,以店號去重。
"""
from __future__ import annotations

import sys
from pathlib import Path

import re
import time

import pandas as pd
import requests

# 本檔在 src/collect/ 下執行,共用設定與 TGOS 位址工具仍住在 src/pipeline/。
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from config import RAW, USER_AGENT, REQUEST_TIMEOUT, CRAWL_DELAY
from retry import with_retry

RESULT_URL = "https://www.okmart.com.tw/convenient_shopSearch_Result.aspx"

CITIES = [
    "基隆市", "台北市", "新北市", "桃園市", "新竹市", "新竹縣", "苗栗縣",
    "台中市", "南投縣", "彰化縣", "雲林縣", "嘉義市", "嘉義縣", "台南市",
    "高雄市", "屏東縣", "宜蘭縣", "花蓮縣", "台東縣", "澎湖縣", "金門縣", "連江縣",
]

HEADERS = {
    "User-Agent": USER_AGENT,
    "Referer": "https://www.okmart.com.tw/convenient_shopSearch",
    "X-Requested-With": "XMLHttpRequest",
}

# <h2>name</h2><span>address</span> ... showshop('id','addr')
ROW_RE = re.compile(
    r"<h2>(?P<name>.*?)</h2>\s*<span>(?P<addr>.*?)</span>.*?showshop\('(?P<id>[^']+)'",
    re.S,
)


def fetch_city(city: str) -> list[dict]:
    r = requests.get(
        RESULT_URL,
        params={"city": city, "zipcode": "", "key": "", "service": "", "service2": ""},
        headers=HEADERS, timeout=REQUEST_TIMEOUT, verify=True,
    )
    r.raise_for_status()
    rows = []
    for m in ROW_RE.finditer(r.text):
        rows.append({
            "store_id": m.group("id").strip(),
            "name": re.sub(r"\s+", "", m.group("name")),
            "address": re.sub(r"\s+", "", m.group("addr")),
            "city": city,
        })
    return rows


def crawl() -> pd.DataFrame:
    all_rows: dict[str, dict] = {}
    for c in CITIES:
        # 重試後仍失敗就整支中斷,不再跳過該縣市:少掉一個縣市的清單,在每週快照的
        # 差異比對裡會被讀成那一縣市的店集體退場,比整支失敗難察覺得多。
        rows = with_retry(lambda: fetch_city(c), label=c)
        for r in rows:
            all_rows[r["store_id"]] = r  # 以店號去重
        print(f"  [{c}] {len(rows)} 家 (累計去重 {len(all_rows)})")
        time.sleep(CRAWL_DELAY)
    df = pd.DataFrame(all_rows.values())
    df["brand"] = "ok_mart"
    return df[["brand", "store_id", "name", "address", "city"]]


if __name__ == "__main__":
    df = crawl()
    out = RAW / "okmart_addr.csv"
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"\nOK mart: {len(df)} 家 → {out}")
