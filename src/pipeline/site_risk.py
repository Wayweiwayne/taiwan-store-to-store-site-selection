# -*- coding: utf-8 -*-
"""選點清單的「歷來有沒有人試過」風險欄。

§1d 發現 MCLP 前 30 點的村里歇業率中位是 0.000,但那不是「在當地被驗證過可行」,
而是 **30 點中有 16 點的村里根本沒有任何超商登記史,分母是 0**。
把「無資料」讀成「低風險」是這份清單最容易被誤用的地方,所以這裡把它變成一個欄位。

村里界太小、且門市集水區會跨界,只看村里內的登記史會低估周邊既有的商業活動。故給兩層:

  村里內   n_ever_vill  = 現營四大超商 + 歷來已歇業稅籍超商(點對面接村里)
  3 km 內  n_ever_3km   = 同樣兩份點資料,以選點座標畫 3 km 圓(TWD97 平面)

3 km 約當都市地區 10 分鐘車程、鄉村地區 5 分鐘,與 E2SFCA 的集水區同量級。
兩層都為 0 才是真正的「連超商都沒去過」。

風險分級(evidence 欄):
  已驗證   周邊有現營超商,且 3 km 圈的歇業率 ≤ 全體中位  → 商業活動存在且留得住
  高汰換   3 km 內有現營超商,但歇業率 > 全體中位      → 有人氣但收店也多,店型/成本要先算清楚
  僅歷史   兩層都只有歇業紀錄、無現營店                → 市場曾否決過,落地前須查明原因
  無紀錄   兩層都完全沒有任何超商登記史                → 缺乏在地商業可行性佐證,必須實勘

⚠ 已歇業檔無歇業日期,故「歷來」是歷年累積、無法切期別,也無法辨識搬遷。
   在營稅籍檔的 TGOS 定位尚未完成,現營側暫以本專案自抓的四大超商代替
   (連鎖以外的獨立商行因此不計入,見 P1_VALIDATION §1a 的效標純度討論)。
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd

from config import PROCESSED
from validate_taxreg import load_tgos_results

TWD97 = "EPSG:3826"
RADIUS_M = 3_000
LISTS = {"MCLP": ("mclp_sites.csv", "rank"),
         "加密": ("densify_sites.csv", "order")}


def _pts(df: pd.DataFrame) -> gpd.GeoDataFrame:
    d = df[df["lon"].notna() & df["lat"].notna()]
    return gpd.GeoDataFrame(d[[]], geometry=gpd.points_from_xy(d["lon"], d["lat"]),
                            crs="EPSG:4326").to_crs(TWD97)


def _within(sites: gpd.GeoDataFrame, pts: gpd.GeoDataFrame, name: str) -> pd.Series:
    """每個選點 3 km 圓內的點數。"""
    buf = sites.copy()
    buf["geometry"] = buf.geometry.buffer(RADIUS_M)
    j = gpd.sjoin(pts, buf[["geometry"]], how="inner", predicate="within")
    return (j.groupby("index_right").size()
             .reindex(sites.index).fillna(0).astype(int).rename(name))


def main() -> None:
    vill = pd.read_csv(PROCESSED / "whitespace_closure.csv",
                       dtype={"VILLCODE": str})
    med_all = vill["closure_rate"].median()

    now_pts = _pts(pd.read_csv(PROCESSED / "cvs_all.csv"))
    closed_pts = _pts(load_tgos_results("closed"))

    out = []
    for label, (fname, order_col) in LISTS.items():
        s = pd.read_csv(PROCESSED / fname, dtype={"VILLCODE": str})
        g = gpd.GeoDataFrame(s, geometry=gpd.points_from_xy(s["lon"], s["lat"]),
                             crs="EPSG:4326").to_crs(TWD97).reset_index(drop=True)
        g = (g.join(_within(g, now_pts, "n_now_3km"))
              .join(_within(g, closed_pts, "n_closed_3km")))
        g["list"] = label
        g["order"] = g[order_col]
        g = g.merge(vill[["VILLCODE", "COUNTYNAME", "TOWNNAME", "VILLNAME",
                          "n_cvs_now", "n_closed", "n_ever", "closure_rate"]],
                    on="VILLCODE", how="left")
        out.append(g)

    d = pd.concat(out, ignore_index=True)
    d = d.rename(columns={"n_cvs_now": "n_now_vill", "n_closed": "n_closed_vill",
                          "n_ever": "n_ever_vill", "closure_rate": "closure_rate_vill"})
    d["n_ever_3km"] = d["n_now_3km"] + d["n_closed_3km"]
    d["closure_rate_3km"] = np.where(d["n_ever_3km"] > 0,
                                     d["n_closed_3km"] / d["n_ever_3km"], np.nan)
    # 選點座標是村里的人口加權重心,與村里內既有門市可能相距超過 3 km(山地、
    # 狹長村里)。故兩層都查:任一層有紀錄就不算「無紀錄」,以免高估風險。
    ever = d["n_ever_3km"] + d["n_ever_vill"]
    now = d["n_now_3km"] + d["n_now_vill"]
    d["evidence"] = np.select(
        [ever == 0, now == 0, d["closure_rate_3km"] > med_all],
        ["無紀錄:須實勘", "僅歷史:須查退出原因", "高汰換:須先算店型成本"],
        default="已驗證:周邊有現營且留得住")

    cols = ["list", "order", "VILLCODE", "COUNTYNAME", "TOWNNAME", "VILLNAME",
            "population", "n_now_vill", "n_closed_vill", "n_ever_vill",
            "closure_rate_vill", "n_now_3km", "n_closed_3km", "n_ever_3km",
            "closure_rate_3km", "evidence"]
    d = d[cols].sort_values(["list", "order"])
    d.to_csv(PROCESSED / "site_risk.csv", index=False, encoding="utf-8-sig")

    print(f"全體村里歇業率中位 {med_all:.3f}(evidence 的高汰換門檻)\n")
    for label in LISTS:
        for n, sub in (("全部", d[d["list"] == label]),
                       ("前 30", d[d["list"] == label].head(30))):
            if label == "MCLP" and n == "前 30":
                continue
            z_v = (sub["n_ever_vill"] == 0).mean()
            z_3 = (sub["n_ever_3km"] == 0).mean()
            print(f"[{label} {n} n={len(sub)}] 村里內零登記史 {z_v:.1%}"
                  f" → 放大到 3 km 仍為零 {z_3:.1%}"
                  f";3 km 歇業率中位 {sub['closure_rate_3km'].median():.3f}")
            print("   " + sub["evidence"].value_counts().to_string().replace("\n", "\n   "))
    print("\n=== MCLP 30 點逐點 ===")
    m = d[d["list"] == "MCLP"]
    print(m[["order", "COUNTYNAME", "TOWNNAME", "VILLNAME", "n_now_vill",
             "n_ever_vill", "n_now_3km", "n_closed_3km", "closure_rate_3km",
             "evidence"]]
          .to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print(f"\n[written] {PROCESSED / 'site_risk.csv'}")


if __name__ == "__main__":
    main()
