# -*- coding: utf-8 -*-
"""重點白地放大圖:林口 / 龜山重劃區。

放大最強白地(南勢里 pop 36k 等),疊蝦皮 vs 競爭門市點,凸顯
「競爭取貨網已密、蝦皮店到店幾近缺席」的拓點機會。沿用白地圖 bivariate 配色。
"""
from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from config import PROCESSED, ROOT  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from style import apply_style, north_arrow, scale_bar, CORAL, INK  # noqa: E402
from map_whitespace import assign_colors  # noqa: E402

OUT = ROOT / "progress_reports" / "figures"
BBOX = (121.28, 24.93, 121.47, 25.14)   # 林口 + 龜山
CVS_DOT = "#5b8aa6"   # 競爭門市(柔藍,和諧)
TOP_N = 6


def main():
    apply_style()
    g = gpd.read_file(PROCESSED / "village_master.gpkg", layer="village_master")
    g["VILLCODE"] = g["VILLCODE"].astype(str)
    a = pd.read_csv(PROCESSED / "accessibility.csv", dtype={"VILLCODE": str})
    a = a.drop(columns=["population"])  # gpkg 已有 population,避免欄名衝突
    g = g.merge(a, on="VILLCODE", how="left")
    g = assign_colors(g)
    sub = g.cx[BBOX[0]:BBOX[2], BBOX[1]:BBOX[3]]

    shopee = pd.read_csv(PROCESSED / "shopee_stores.csv").dropna(subset=["lon", "lat"])
    cvs = pd.read_csv(PROCESSED / "cvs_all.csv").dropna(subset=["lon", "lat"])
    # 圖說用的鄉鎮店數:以鄉鎮界內點計數,不可用 town 欄位(來源不一定齊全)
    ratio = {}
    for cty, tw in (("新北市", "林口區"), ("桃園市", "龜山區")):
        poly = g[(g.COUNTYNAME == cty) & (g.TOWNNAME == tw)].union_all()
        ratio[tw] = tuple(
            int(gpd.GeoSeries(gpd.points_from_xy(d.lon, d.lat), crs=4326).within(poly).sum())
            for d in (shopee, cvs))

    def clip(df):
        return df[(df.lon.between(BBOX[0], BBOX[2])) & (df.lat.between(BBOX[1], BBOX[3]))]
    shopee, cvs = clip(shopee), clip(cvs)

    fig, ax = plt.subplots(figsize=(9.5, 10))
    sub.plot(ax=ax, color=sub["color"], edgecolor="white", linewidth=0.5)
    # 鄉鎮界 + 標名
    towns = sub.dissolve(by="TOWNNAME")
    towns.boundary.plot(ax=ax, color="#8a8a8a", linewidth=1.1)
    for name, row in towns.iterrows():
        p = row.geometry.representative_point()
        ax.text(p.x, p.y, name, fontsize=13, color="#3a3a3a", fontweight="bold",
                ha="center", va="center", alpha=0.55, zorder=6)

    # 門市點:競爭(柔藍,多)vs 蝦皮(珊瑚,少)
    ax.scatter(cvs.lon, cvs.lat, s=26, c=CVS_DOT, alpha=0.75, linewidths=0,
               zorder=7, label=f"競爭取貨(7-11/全家/OK) {len(cvs)}")
    ax.scatter(shopee.lon, shopee.lat, s=52, c=CORAL, edgecolors="white",
               linewidths=0.6, zorder=8, marker="*",
               label=f"蝦皮店到店 {len(shopee)}")

    # 標註前 N 白地村里
    top = sub[sub["market_type"].notna()].nlargest(TOP_N, "ws_percapita")
    for _, r in top.iterrows():
        p = r.geometry.representative_point()
        ax.annotate(f"{r['VILLNAME']}\n(人口 {int(r['population']):,})",
                    xy=(p.x, p.y), fontsize=8.5, color=INK, ha="center",
                    va="center", zorder=9,
                    bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#c85a5a",
                              lw=0.9, alpha=0.9))

    ax.set_xlim(BBOX[0], BBOX[2]); ax.set_ylim(BBOX[1], BBOX[3])
    ax.set_aspect(1 / np.cos(np.radians(25.05)))
    ax.set_axis_off()
    north_arrow(ax)
    scale_bar(ax, BBOX[0] + 0.012, BBOX[1] + 0.012, 2)
    ax.legend(loc="lower right", fontsize=9, frameon=True, framealpha=0.9,
              edgecolor="#dddddd")
    ax.set_title("重點白地:林口 / 龜山重劃區\n高需求新市鎮,蝦皮店到店密度落後競爭取貨網",
                 fontsize=15, pad=12)
    lk, gs = ratio["林口區"], ratio["龜山區"]
    fig.text(0.5, 0.015,
             f"蝦皮店數僅競爭網 2 成(林口 {lk[0]}:{lk[1]}、龜山 {gs[0]}:{gs[1]}),"
             "人均可及低於全台中位——競爭落後型缺口",
             ha="center", fontsize=9, color=INK)
    fig.subplots_adjust(left=0.03, right=0.97, top=0.90, bottom=0.045)
    out = OUT / "whitespace_zoom_linkou.png"
    fig.savefig(out, dpi=200)
    print(f"[written] {out}  蝦皮={len(shopee)} 競爭={len(cvs)}")


if __name__ == "__main__":
    main()
