# -*- coding: utf-8 -*-
"""白地成因:一個村里現在沒有取貨點,是「沒人試過」還是「試過但收掉了」?

前面的白地分析只看得到**現況**——某村里今天有幾家店。但現況有兩種來歷:
從來沒有業者進去開過,或是開過而且已經退出。兩者對拓點的意涵完全相反,
第一種是尚未被檢定的機會,第二種是已經被市場否決過一次的地點。

財政部把稅籍登記拆成「營業中」與「停業以外之非營業中」兩個檔,
後者就是歷來已歇業的營業人,故這個區分是可以直接量出來的。

  現況供給   本專案自抓的四大超商 14,077 家 + 蝦皮店到店 3,493 家(點對面接村里)
  歷史退出   稅籍已歇業超商 22,437 家(TGOS 定位後點對面接村里)

⚠ 歇業檔沒有歇業日期,只有設立日期,故「歷史退出」是**歷年累積**、不能切期別;
   也無法辨別搬遷(同品牌隔一條街重開會同時計入歇業與在營)。
   結論因此只談「這個地點曾被試過」,不談汰換速度。

輸出 data/processed/whitespace_closure.csv 與 whitespace_closure_stats.csv。
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy import stats

from config import PROCESSED


def village_geom() -> gpd.GeoDataFrame:
    g = gpd.read_file(PROCESSED / "village_master.gpkg", layer="village_master")
    g["VILLCODE"] = g["VILLCODE"].astype(str)
    return g[["VILLCODE", "COUNTYNAME", "TOWNNAME", "VILLNAME",
              "population", "geometry"]]


def count_points(g: gpd.GeoDataFrame, csv: str, name: str) -> pd.Series:
    """把門市點對面接到村里,回傳每村里家數。"""
    d = pd.read_csv(PROCESSED / csv)
    d = d[d["lon"].notna() & d["lat"].notna()]
    pts = gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d["lon"], d["lat"]),
                           crs="EPSG:4326").to_crs(g.crs)
    j = gpd.sjoin(pts, g[["VILLCODE", "geometry"]], how="inner", predicate="within")
    j = j[~j.index.duplicated(keep="first")]
    return j.groupby("VILLCODE").size().rename(name)


def main() -> None:
    g = village_geom()
    acc = pd.read_csv(PROCESSED / "accessibility.csv", dtype={"VILLCODE": str})
    clo = pd.read_csv(PROCESSED / "taxreg_village_validation.csv",
                      dtype={"VILLCODE": str})[["VILLCODE", "n_closed"]]

    v = (g.drop(columns="geometry")
          .merge(acc[["VILLCODE", "demand_score", "include_in_demand",
                      "in_analysis_area", "market_type", "ws_absolute",
                      "ws_percapita", "shopee_n_15min"]], on="VILLCODE", how="left")
          .merge(clo, on="VILLCODE", how="left")
          .join(count_points(g, "cvs_all.csv", "n_cvs_now"), on="VILLCODE")
          .join(count_points(g, "shopee_stores.csv", "n_shopee_now"), on="VILLCODE"))
    for c in ("n_closed", "n_cvs_now", "n_shopee_now"):
        v[c] = v[c].fillna(0)

    v = v[v["include_in_demand"].fillna(False) & (v["population"] > 0)].copy()
    v["ever_closed"] = v["n_closed"] > 0
    v["no_cvs_now"] = v["n_cvs_now"] == 0
    # 白地成因四分:現況有無店 × 歷史有無退出
    v["origin"] = np.where(
        v["no_cvs_now"],
        np.where(v["ever_closed"], "空白·試過但退出", "空白·從未有過"),
        np.where(v["ever_closed"], "有店·有過汰換", "有店·未見退出"))

    n = len(v)
    print(f"納入分析村里 {n:,} 個(納入需求 ∧ 人口>0)\n")
    tab = (v.groupby("origin")
             .agg(村里數=("VILLCODE", "size"), 人口=("population", "sum"),
                  需求中位=("demand_score", "median"),
                  蝦皮店數=("n_shopee_now", "sum"))
             .sort_values("村里數", ascending=False))
    tab["村里佔比"] = tab["村里數"] / n
    print(tab.to_string(float_format=lambda x: f"{x:,.3f}"))

    blank = v[v["no_cvs_now"]]
    tried = blank["ever_closed"]
    print(f"\n=== 現在完全沒有超商的 {len(blank):,} 個村里 ===")
    print(f"  曾有超商歇業(試過但退出):{tried.sum():,} "
          f"({tried.mean():.1%},人口 {blank.loc[tried, 'population'].sum():,.0f})")
    print(f"  從未有過任何登記(沒人試過):{(~tried).sum():,} "
          f"({1 - tried.mean():.1%},人口 {blank.loc[~tried, 'population'].sum():,.0f})")

    # 兩種空白的需求分數是否有系統差異?若「試過但退出」的需求並不低,
    # 就不能把它當成「需求不足所以沒人開」——那是被別的因素否決的地點。
    a = blank.loc[tried, "demand_score"].to_numpy()
    b = blank.loc[~tried, "demand_score"].to_numpy()
    u, pu = stats.mannwhitneyu(a, b, alternative="two-sided")
    print(f"  需求中位:試過但退出 {np.median(a):.3f} vs 沒人試過 {np.median(b):.3f}"
          f"  Mann–Whitney U p={pu:.3g}")

    rows = [{"metric": "blank_villages", "value": float(len(blank))},
            {"metric": "blank_tried_and_exited", "value": float(tried.sum())},
            {"metric": "blank_never_tried", "value": float((~tried).sum())},
            {"metric": "blank_tried_share", "value": float(tried.mean())},
            {"metric": "demand_median_tried", "value": float(np.median(a))},
            {"metric": "demand_median_never", "value": float(np.median(b))},
            {"metric": "mannwhitney_p", "value": float(pu)}]

    # 「曾有歇業」在店多的地方幾乎必然成立,單看比例會誤導。改看歇業率:
    # 歷來登記過的店裡有多少已經收掉,才是可以跨地區比較的量。
    v["n_ever"] = v["n_closed"] + v["n_cvs_now"]
    v["closure_rate"] = np.where(v["n_ever"] > 0, v["n_closed"] / v["n_ever"], np.nan)
    med_all = v["closure_rate"].median()
    print(f"\n全體村里歇業率中位 {med_all:.3f}")

    # 兩張白地清單各自的成因組成:兩類白地若成因結構不同,處方也不該一樣。
    print("\n=== 白地清單與選點清單的歇業歷史(對照全體中位)===")
    tops = [("ws_absolute", "B 絕對覆蓋不足 Top200",
             v.nlargest(200, "ws_absolute")),
            ("ws_percapita", "A 人均服務不足 Top200",
             v.nlargest(200, "ws_percapita"))]
    for f, label in [("mclp_sites.csv", "MCLP 30 點"),
                     ("densify_sites.csv", "加密前 50 點")]:
        s = pd.read_csv(PROCESSED / f, dtype={"VILLCODE": str})
        s = s.head(50) if "densify" in f else s
        tops.append((f.split(".")[0], label,
                     v[v["VILLCODE"].isin(set(s["VILLCODE"]))]))
    for key, label, top in tops:
        cr = top["closure_rate"].median()
        print(f"  {label:18s} n={len(top):3d}  現無超商 {top['no_cvs_now'].mean():5.1%}"
              f"  曾有歇業 {top['ever_closed'].mean():5.1%}"
              f"  歇業率中位 {cr:.3f}")
        rows += [{"metric": f"{key}_no_cvs_share", "value": float(top["no_cvs_now"].mean())},
                 {"metric": f"{key}_ever_closed_share", "value": float(top["ever_closed"].mean())},
                 {"metric": f"{key}_closure_rate_median", "value": float(cr)}]
    rows.append({"metric": "closure_rate_median_all", "value": float(med_all)})

    print("\n=== 市場型態 × 成因 ===")
    ct = pd.crosstab(v["market_type"], v["origin"])
    print(ct.to_string())

    v[["VILLCODE", "COUNTYNAME", "TOWNNAME", "VILLNAME", "population",
       "demand_score", "market_type", "ws_absolute", "ws_percapita",
       "n_cvs_now", "n_shopee_now", "n_closed", "n_ever", "closure_rate",
       "ever_closed", "origin"]].to_csv(
        PROCESSED / "whitespace_closure.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(rows).to_csv(PROCESSED / "whitespace_closure_stats.csv",
                              index=False, encoding="utf-8-sig")
    print(f"\n[written] {PROCESSED / 'whitespace_closure.csv'}")
    print(f"[written] {PROCESSED / 'whitespace_closure_stats.csv'}")


if __name__ == "__main__":
    main()
