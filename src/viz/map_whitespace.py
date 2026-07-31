# -*- coding: utf-8 -*-
"""核心成果圖:白地識別 bivariate choropleth。

雙變數:需求(demand_score,橫軸)× 蝦皮可及性(A_shopee_drive,縱軸)。
高需求 × 低可及 = 白地優先(角落最顯眼)。配色採柔和 3×3(呼應美國普查
雙變數圖的柔版,協調不突兀)。主島聚焦。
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
from style import apply_style, north_arrow, scale_bar, LAND_NA, INK  # noqa: E402

OUT = ROOT / "progress_reports" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
BBOX = (119.9, 21.85, 122.05, 25.35)

# 柔和 3×3 bivariate 色盤,索引 [access_row][demand_col]
# row: 可及性 低→高(上到下)  col: 需求 低→高(左到右)
BI = [
    ["#e8e8e8", "#e4acac", "#c85a5a"],   # 可及低:灰 → 粉 → 柔紅(← 高需求低可及=白地)
    ["#b0d5df", "#ad9ea5", "#985356"],   # 可及中
    ["#64acbe", "#627f8c", "#574249"],   # 可及高:柔藍 → 藍灰 → 深
]


ISLANDS = [
    ("澎湖", (119.50, 23.18, 119.72, 23.80), (0.045, 0.30, 0.14, 0.16)),
    ("金門", (118.15, 24.36, 118.55, 24.62), (0.045, 0.48, 0.14, 0.13)),
    ("馬祖", (119.88, 25.93, 120.55, 26.39), (0.045, 0.63, 0.14, 0.14)),
]


def load():
    g = gpd.read_file(PROCESSED / "village_master.gpkg", layer="village_master")
    g["VILLCODE"] = g["VILLCODE"].astype(str)
    a = pd.read_csv(PROCESSED / "accessibility.csv", dtype={"VILLCODE": str})
    return g.merge(a, on="VILLCODE", how="left")


def island_insets(fig, g):
    for name, (x0, y0, x1, y1), pos in ISLANDS:
        ax = fig.add_axes(pos)
        sub = g.cx[x0:x1, y0:y1]
        sub.plot(ax=ax, color=sub["color"], edgecolor="white", linewidth=0.15)
        ax.set_xlim(x0, x1); ax.set_ylim(y0, y1)
        ax.set_aspect(1 / np.cos(np.radians((y0 + y1) / 2)))
        ax.set_xticks([]); ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_edgecolor("#bcbcbc"); sp.set_linewidth(0.8)
        ax.set_title(name, fontsize=9, pad=2, color=INK)


def assign_colors(g: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    elig = (g["in_analysis_area"].fillna(False)
            & g["include_in_demand"].fillna(False)
            & g["demand_score"].notna())
    sub = g[elig]
    d = pd.qcut(sub["demand_score"].rank(method="first"), 3, labels=[0, 1, 2]).astype(int)
    s = pd.qcut(sub["A_shopee_drive"].rank(method="first"), 3, labels=[0, 1, 2]).astype(int)
    g["color"] = LAND_NA
    g.loc[sub.index, "color"] = [BI[si][di] for si, di in zip(s, d)]
    return g


def bivariate_legend(fig, pos=(0.14, 0.14, 0.14, 0.20)):
    ax = fig.add_axes(pos)
    for si in range(3):
        for di in range(3):
            ax.add_patch(plt.Rectangle((di, 2 - si), 1, 1, color=BI[si][di]))
    ax.set_xlim(0, 3); ax.set_ylim(0, 3); ax.set_aspect("equal")
    ax.set_xticks([]); ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.annotate("需求 →", xy=(1.5, -0.35), ha="center", va="top",
                fontsize=9.5, color=INK, annotation_clip=False)
    ax.annotate("蝦皮可及性 →", xy=(-0.35, 1.5), ha="right", va="center",
                rotation=90, fontsize=9.5, color=INK, annotation_clip=False)
    ax.annotate("白地", xy=(2.5, 0.5), ha="center", va="center",
                fontsize=8.5, color="white", fontweight="bold")


def main():
    apply_style()
    g = assign_colors(load())

    fig, ax = plt.subplots(figsize=(8.4, 10.2))
    g.plot(ax=ax, color=g["color"], edgecolor="white", linewidth=0.08)
    ax.set_xlim(BBOX[0], BBOX[2]); ax.set_ylim(BBOX[1], BBOX[3])
    ax.set_aspect(1 / np.cos(np.radians(23.6)))
    ax.set_axis_off()
    north_arrow(ax)
    scale_bar(ax, BBOX[0] + 0.15, BBOX[1] + 0.12, 50)

    ax.set_title("白地識別:高需求 × 低蝦皮可及\n（村里・開車可及性）",
                 fontsize=16, pad=14)
    bivariate_legend(fig, pos=(0.72, 0.13, 0.14, 0.20))
    island_insets(fig, g)
    fig.text(0.5, 0.05,
             "柔紅=需求高但蝦皮可及低(拓點優先) · 深色=兩者皆高(已覆蓋) · 灰=需求低",
             ha="center", fontsize=9, color=INK)
    fig.subplots_adjust(left=0.18, right=0.98, top=0.92, bottom=0.07)
    out = OUT / "whitespace_bivariate.png"
    fig.savefig(out, dpi=200)
    print(f"[written] {out}")


if __name__ == "__main__":
    main()
