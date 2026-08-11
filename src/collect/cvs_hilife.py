# -*- coding: utf-8 -*-
"""萊爾富 Hi-Life 門市爬蟲 — 官方 www.hilife.com.tw 內部 API。

站台是 Angular SPA,門市查詢走 POST /webapi/api/ShopServices/GetShopServices,
需先向 /webapi/api/AntiForgery/GetAntiForgeryToken 取 X-XSRF-TOKEN cookie 再回填 header。
空條件即回傳全台全部門市(單次,無分頁)。

⚠ 此 API **不含座標**,只有地址 → 與 OK mart 同樣走 TGOS 批次地址比對:
     python cvs_hilife.py            爬門市 → data/raw/cvs_hilife.csv
     python cvs_hilife.py --tgos     產 TGOS 上傳檔
     python cvs_hilife.py --merge    回收座標 → data/processed/hilife_stores.csv
"""
from __future__ import annotations

from pathlib import Path
import sys

import numpy as np
import pandas as pd
import requests

# 本檔在 src/collect/ 下執行,共用設定與 TGOS 位址工具仍住在 src/pipeline/。
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from config import INTERIM, PROCESSED, RAW, REQUEST_TIMEOUT
from geocode_ok import TOWN_RE, _read_result, clean_addr, to_wgs84

BASE = "https://www.hilife.com.tw/webapi/api"
TOKEN_URL = f"{BASE}/AntiForgery/GetAntiForgeryToken"
SHOP_URL = f"{BASE}/ShopServices/GetShopServices"

OUT_RAW = RAW / "cvs_hilife.csv"
UPLOAD = INTERIM / "hilife_tgos_upload.csv"
# 各通路的 TGOS id 都自 1 起算,結果檔混放會靜默撞號 → 每個通路一個資料夾
TGOS_DIR = RAW / "hilife_tgos"
OUT = PROCESSED / "hilife_stores.csv"

# 郵遞區號前綴(「100台北市中正區…」),TGOS 門牌庫不收,留著會查無此址
ZIP_PREFIX = r"^\d{3,6}"


def crawl() -> pd.DataFrame:
    # 刻意**不**帶瀏覽器 UA:站台 WAF 會比對 UA 與 TLS 指紋,冒充 Chrome 一律 403,
    # 反而 requests 預設 UA 直接放行。誠實表明身分同時也是對站方比較好的做法。
    s = requests.Session()
    s.get(TOKEN_URL, timeout=REQUEST_TIMEOUT)
    tok = s.cookies.get("X-XSRF-TOKEN")
    if not tok:
        raise SystemExit("未取得 X-XSRF-TOKEN,API 可能已改版。")
    body = {"City_Id": "", "Town_Id": "", "Shop_Id": "", "Services": [], "Shop_Name": ""}
    r = s.post(SHOP_URL, json=body, headers={"X-XSRF-TOKEN": tok},
               timeout=REQUEST_TIMEOUT)
    d = r.json()
    if d.get("StatusCode") != 0:
        raise SystemExit(f"API 回傳異常:{d.get('Message')}")
    e = pd.DataFrame(d["Entries"])
    if len(e) != d["TotalItems"]:                 # 若哪天加了分頁,這裡會先炸掉
        raise SystemExit(f"筆數不符:{len(e)} / {d['TotalItems']},API 可能已分頁。")
    addr = e["shop_adr"].str.strip().str.replace(ZIP_PREFIX, "", regex=True)
    return pd.DataFrame({
        "brand": "hilife",
        "store_id": e["shop_id"].astype(str).str.strip(),
        "name": e["shop_name"].str.strip(),
        "phone": e["shop_tel"].fillna("").str.strip(),
        "address": addr,
        "city": addr.str[:3],
        "town": addr.str.extract(TOWN_RE)["town"],
    }).drop_duplicates(subset="store_id")


def prepare_tgos_upload() -> None:
    """產 TGOS 上傳檔;已定位的 store_id 會被略過(配合每日 1 萬筆上限)。

    id 一律依 cvs_hilife.csv 的完整順序編號,**不可只對待送子集重編**——
    已回收的結果檔是用舊 id 寫的,重編會讓座標靜默接到別家店上。
    """
    d = pd.read_csv(OUT_RAW, dtype={"store_id": str}).reset_index(drop=True)
    d.insert(0, "id", range(1, len(d) + 1))
    d[["id", "store_id", "name", "address", "city"]].to_csv(
        INTERIM / "hilife_tgos_idmap.csv", index=False, encoding="utf-8-sig")

    done = set(load_tgos_results()["store_id"])
    pend = d[~d["store_id"].isin(done)]
    up = pd.DataFrame({"id": pend["id"],
                       "Address": pend["address"].map(clean_addr),
                       "Response_Address": "", "Response_X": "", "Response_Y": ""})
    up.to_csv(UPLOAD, index=False, encoding="utf-8-sig")
    print(f"[written] {UPLOAD} ({len(up):,} 筆,已定位 {len(done):,} 筆已略過)")
    print(f"→ 上傳 https://www.tgos.tw/TGOS/Addr/addrCompare,結果存 {TGOS_DIR}")


def load_tgos_results() -> pd.DataFrame:
    """回收 TGOS 結果並回接 store_id;超過每日配額的批次會回傳無座標的錯誤列,須剔除。"""
    files = sorted(TGOS_DIR.glob("*.csv")) if TGOS_DIR.exists() else []
    idmap = INTERIM / "hilife_tgos_idmap.csv"
    if not files or not idmap.exists():
        return pd.DataFrame(columns=["store_id", "lon", "lat", "score"])
    res = pd.concat([_read_result(p, i) for i, p in enumerate(files)], ignore_index=True)
    res = res[~res["Response_Address"].fillna("").str.contains("超過比對筆數限制")]
    res = (res.sort_values(["id", "score"], ascending=[True, False])
              .drop_duplicates(subset="id", keep="first"))
    x = pd.to_numeric(res["Response_X"], errors="coerce")
    y = pd.to_numeric(res["Response_Y"], errors="coerce")
    res = res[x.notna() & y.notna()].copy()
    res["lon"], res["lat"] = to_wgs84(x[res.index], y[res.index])
    idm = pd.read_csv(idmap, dtype={"store_id": str}, encoding="utf-8-sig")
    return idm.merge(res[["id", "lon", "lat", "score"]], on="id", how="inner")


def merge() -> pd.DataFrame:
    d = pd.read_csv(OUT_RAW, dtype={"store_id": str})
    g = load_tgos_results()[["store_id", "lon", "lat", "score"]]
    df = d.merge(g, on="store_id", how="left")
    ok = df["lon"].notna() & df["lat"].notna()
    print(f"比對成功 {int(ok.sum())}/{len(df)} ({ok.mean():.1%})")
    df = df[ok].copy()
    inbox = df["lon"].between(118, 122.5) & df["lat"].between(21.5, 26.5)
    if not inbox.all():
        print(f"[warn] {int((~inbox).sum())} 筆座標落在台灣範圍外,已剔除")
        df = df[inbox]
    df["chain"] = "hi_life"
    df["geocode_source"] = "tgos" + np.where(df["score"] == 2, "_exact", "_fuzzy")
    return df[["chain", "store_id", "name", "phone", "address",
               "city", "town", "lon", "lat", "geocode_source"]]


if __name__ == "__main__":
    if "--tgos" in sys.argv:
        prepare_tgos_upload()
    elif "--merge" in sys.argv:
        out = merge()
        out.to_csv(OUT, index=False, encoding="utf-8-sig")
        print(f"[written] {OUT} ({len(out)} 家)")
    else:
        df = crawl()
        df.to_csv(OUT_RAW, index=False, encoding="utf-8-sig")
        print(f"完成:{len(df)} 家萊爾富 → {OUT_RAW}")
        print(df["city"].value_counts().head(8).to_string())
