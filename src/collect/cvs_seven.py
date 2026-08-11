"""7-11 門市爬蟲 — 官方 emap API(即時來源,取代過期的 GitHub 資料集)。

流程:areacode.js 取縣市代碼 → GetTown 取各鄉鎮 → SearchStore 取門市。
座標格式:X/Y 為 WGS84 經緯度 ×1e6(121577218 → 121.577218)。
"""
from __future__ import annotations

import sys
from pathlib import Path

import re
import time
import xml.etree.ElementTree as ET

import pandas as pd
import requests

# 本檔在 src/collect/ 下執行,共用設定與 TGOS 位址工具仍住在 src/pipeline/。
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from config import CRAWL_DELAY, RAW, REQUEST_TIMEOUT, USER_AGENT
from retry import with_retry

BASE = "https://emap.pcsc.com.tw"
SDK = f"{BASE}/EMapSDK.aspx"
AREACODE_JS = f"{BASE}/lib/areacode.js"
HEADERS = {
    "User-Agent": USER_AGENT,
    "Referer": f"{BASE}/emap.aspx",
    "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
}


def get_cities(session: requests.Session) -> list[tuple[str, str]]:
    """回傳 [(city_name, city_code), ...],跳過空白的 '00'。"""
    r = session.get(AREACODE_JS, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)
    r.encoding = "utf-8"  # areacode.js 為 UTF-8 編碼
    pat = re.compile(r"new AreaNode\('([^']*)',\s*new bu\([^)]*\),\s*'(\d\d)'\)")
    out = []
    for name, code in pat.findall(r.text):
        if code != "00" and name.strip():
            out.append((name.strip(), code))
    return out


def _post(session: requests.Session, body: str) -> ET.Element:
    r = session.post(SDK, data=body.encode("utf-8"), headers=HEADERS, timeout=REQUEST_TIMEOUT)
    r.encoding = "utf-8"
    return ET.fromstring(r.text)


def get_towns(session: requests.Session, city_code: str) -> list[str]:
    root = _post(session, f"commandid=GetTown&cityid={city_code}&leftMenuChecked=")
    return [e.text.strip() for e in root.iter("TownName") if e.text]


def get_stores(session: requests.Session, city_name: str, town: str) -> list[dict]:
    root = _post(session, f"commandid=SearchStore&city={city_name}&town={town}")
    rows = []
    for geo in root.iter("GeoPosition"):
        def g(tag):
            el = geo.find(tag)
            return el.text.strip() if el is not None and el.text else ""

        x, y = g("X"), g("Y")
        rows.append({
            "brand": "7-11",
            "store_id": g("POIID"),
            "name": g("POIName"),
            "phone": g("Telno"),
            "address": g("Address"),
            "city": city_name,
            "town": town,
            "lon": float(x) / 1e6 if x else None,
            "lat": float(y) / 1e6 if y else None,
        })
    return rows


def crawl() -> pd.DataFrame:
    session = requests.Session()
    cities = get_cities(session)
    print(f"縣市數:{len(cities)}")
    all_rows: list[dict] = []
    for city_name, city_code in cities:
        towns = with_retry(lambda: get_towns(session, city_code), label=city_name)
        time.sleep(CRAWL_DELAY)
        for town in towns:
            rows = with_retry(lambda: get_stores(session, city_name, town),
                              label=f"{city_name}{town}")
            all_rows.extend(rows)
            time.sleep(CRAWL_DELAY)
        print(f"  {city_name}: {len([r for r in all_rows if r['city']==city_name])} 家(累計 {len(all_rows)})")
    df = pd.DataFrame(all_rows).drop_duplicates(subset=["store_id"])
    return df


if __name__ == "__main__":
    df = crawl()
    out = RAW / "cvs_seven.csv"
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"\n完成:{len(df)} 家 7-11 → {out}")
    print(df[["store_id", "name", "city", "town", "lon", "lat"]].head())
