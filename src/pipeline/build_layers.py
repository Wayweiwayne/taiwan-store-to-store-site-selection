"""將 Week-1 raw 通路圖層整併/晉升為 processed 契約檔。

Week-1 分別產出 raw/cvs_seven.csv、raw/cvs_family.csv、raw/shopee_points.csv;
Week-2 介面契約要求:
  - data/processed/cvs_711_family.csv  (7-11 + 全家合併,chain 詞彙統一)
  - data/processed/shopee_stores.csv   (蝦皮門市)
本腳本一鍵由 raw 重建這兩個契約檔,不手改 processed。
"""
from __future__ import annotations

import pandas as pd

from config import PROCESSED, RAW
from geocode_ok import TOWN_RE

# brand 原值 → 契約 chain 詞彙(與未來 cvs_all 一致)
CHAIN_MAP = {
    "7-11": "seven_eleven",
    "seven": "seven_eleven",
    "familymart": "family_mart",
    "family": "family_mart",
}


def build_cvs_711_family() -> pd.DataFrame:
    frames = []
    for f in ("cvs_seven", "cvs_family"):
        d = pd.read_csv(RAW / f"{f}.csv", dtype={"store_id": str})
        d["chain"] = d["brand"].str.lower().map(CHAIN_MAP).fillna(d["brand"])
        frames.append(d)
    m = pd.concat(frames, ignore_index=True)
    m["town"] = m["town"].replace("", pd.NA).fillna(
        m["address"].str.extract(TOWN_RE)["town"])  # 全家來源未帶鄉鎮市區
    m["geocode_source"] = "week1"
    cols = ["chain", "store_id", "name", "phone", "address",
            "city", "town", "lon", "lat", "geocode_source"]
    return m[cols]


def build_cvs_all() -> pd.DataFrame:
    """全國四大超商。須先跑 `geocode_ok.py`、`cvs_hilife.py --merge` 產出各自的 processed 檔。

    store_id 只在各通路內唯一,跨通路會撞號 → 一律以 (chain, store_id) 為鍵。
    """
    frames = [pd.read_csv(PROCESSED / "cvs_711_family.csv", dtype={"store_id": str})]
    cols = frames[0].columns
    for f in ("okmart_stores.csv", "hilife_stores.csv"):
        p = PROCESSED / f
        if p.exists():
            frames.append(pd.read_csv(p, dtype={"store_id": str})[cols])
        else:
            print(f"[warn] 缺 {f},cvs_all 將不含該通路")
    return pd.concat(frames, ignore_index=True).drop_duplicates(
        subset=["chain", "store_id"])


def build_shopee_stores() -> pd.DataFrame:
    d = pd.read_csv(RAW / "shopee_points.csv", dtype={"store_id": str, "station_id": str})
    return d


if __name__ == "__main__":
    cvs = build_cvs_711_family()
    out1 = PROCESSED / "cvs_711_family.csv"
    cvs.to_csv(out1, index=False, encoding="utf-8-sig")
    print(f"cvs_711_family: {len(cvs)} 家 "
          f"({cvs['chain'].value_counts().to_dict()}) → {out1}")

    if (PROCESSED / "okmart_stores.csv").exists():
        allc = build_cvs_all()
        out3 = PROCESSED / "cvs_all.csv"
        allc.to_csv(out3, index=False, encoding="utf-8-sig")
        print(f"cvs_all: {len(allc)} 家 "
              f"({allc['chain'].value_counts().to_dict()}) → {out3}")

    shp = build_shopee_stores()
    out2 = PROCESSED / "shopee_stores.csv"
    shp.to_csv(out2, index=False, encoding="utf-8-sig")
    print(f"shopee_stores: {len(shp)} 家 "
          f"(智取 {int(shp['is_zhiqu'].sum())}/一般 {int((shp['is_zhiqu']==0).sum())}) → {out2}")
