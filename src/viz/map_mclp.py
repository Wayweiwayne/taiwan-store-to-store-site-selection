# -*- coding: utf-8 -*-
"""MCLP 選點成果圖:30 個新取貨點 + 邊際覆蓋曲線。

左:全台底圖,未涵蓋村里以柔灰標出,MCLP 選出的 30 點以珊瑚星示,
   星大小 ∝ 該點覆蓋未服務人口;離島(金門/澎湖/馬祖)另作 inset。
右:貪婪邊際覆蓋曲線(p vs 覆蓋未服務人口占比),標注 p=30。
沿用和諧低對比風格。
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
from style import apply_style, north_arrow, scale_bar, CORAL, INK, LAND_NA  # noqa: E402

OUT = ROOT / "progress_reports" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
BBOX = (119.9, 21.85, 122.05, 25.35)
UNDER = "#c9b7a8"        # 未涵蓋村里底(柔褐灰)
SERVE_MIN = 10.0

ISLANDS = [
    ("澎湖", (119.45, 23.18, 119.75, 23.80), (0.045, 0.34, 0.15, 0.17)),
    ("金門", (118.15, 24.36, 118.55, 24.62), (0.045, 0.55, 0.15, 0.13)),
    ("馬祖", (119.88, 25.93, 120.55, 26.39), (0.045, 0.70, 0.15, 0.14)),
]


def star_size(pop: np.ndarray) -> np.ndarray:
    return 40 + 560 * (pop / pop.max())


def load():
    g = gpd.read_file(PROCESSED / "village_master.gpkg", layer="village_master")
    g["VILLCODE"] = g["VILLCODE"].astype(str)
    a = pd.read_csv(PROCESSED / "accessibility.csv", dtype={"VILLCODE": str})
    a = a.drop(columns=["population"])
    g = g.merge(a, on="VILLCODE", how="left")
    under = (g["in_analysis_area"].fillna(False)
             & g["include_in_demand"].fillna(False)
             & (g["shopee_nearest_min"] > SERVE_MIN))
    g["_under"] = under
    pts = g.geometry.representative_point()
    g["_plon"] = pts.x.values
    g["_plat"] = pts.y.values
    sites = pd.read_csv(PROCESSED / "mclp_sites.csv", dtype={"VILLCODE": str})
    curve = pd.read_csv(PROCESSED / "mclp_curve.csv")
    return g, sites, curve


def draw_map(ax, g, sites):
    g.plot(ax=ax, color=LAND_NA, edgecolor="white", linewidth=0.05)
    u = g[g["_under"]]
    ax.scatter(u["_plon"], u["_plat"], s=7, c=UNDER, alpha=0.55, linewidths=0,
               zorder=4, label="未涵蓋村里")
    ax.scatter(sites.lon, sites.lat, s=star_size(sites.cover_pop_self.to_numpy()),
               c=CORAL, marker="*", edgecolors="white", linewidths=0.6, zorder=6,
               label="MCLP 選點")
    ax.set_xlim(BBOX[0], BBOX[2]); ax.set_ylim(BBOX[1], BBOX[3])
    ax.set_aspect(1 / np.cos(np.radians(23.6)))
    ax.set_axis_off()
    north_arrow(ax, x=0.9, y=0.95)
    scale_bar(ax, BBOX[0] + 0.15, BBOX[1] + 0.12, 50)
    ax.legend(loc="lower right", fontsize=9, frameon=True, framealpha=0.9,
              edgecolor="#dddddd", markerscale=1.0)
    ax.set_title("MCLP 選點:30 個新蝦皮取貨點(覆蓋現未服務人口)",
                 fontsize=14, pad=10)


def island_insets(fig, g, sites):
    for name, (x0, y0, x1, y1), pos in ISLANDS:
        ax = fig.add_axes(pos)
        sub = g.cx[x0:x1, y0:y1]
        sub.plot(ax=ax, color=LAND_NA, edgecolor="white", linewidth=0.12)
        su = sub[sub["_under"]]
        ax.scatter(su["_plon"], su["_plat"], s=6, c=UNDER, alpha=0.6,
                   linewidths=0, zorder=4)
        si = sites[(sites.lon.between(x0, x1)) & (sites.lat.between(y0, y1))]
        if len(si):
            ax.scatter(si.lon, si.lat, s=star_size(sites.cover_pop_self.to_numpy())
                       [si.index], c=CORAL, marker="*", edgecolors="white",
                       linewidths=0.5, zorder=6)
        ax.set_xlim(x0, x1); ax.set_ylim(y0, y1)
        ax.set_aspect(1 / np.cos(np.radians((y0 + y1) / 2)))
        ax.set_xticks([]); ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_edgecolor("#bcbcbc"); sp.set_linewidth(0.8)
        ax.set_title(f"{name} ({len(si)})", fontsize=9, pad=2, color=INK)


def draw_curve(ax, curve):
    p, frac = curve["p"].to_numpy(), curve["covered_frac"].to_numpy() * 100
    ax.plot(p, frac, color=CORAL, lw=2.4, zorder=3)
    ax.fill_between(p, 0, frac, color=CORAL, alpha=0.12, zorder=1)
    ax.axvline(30, color=INK, lw=1.0, ls="--", alpha=0.6)
    y30 = frac[np.searchsorted(p, 30)]
    ax.scatter([30], [y30], s=60, c=CORAL, edgecolors="white", zorder=4)
    ax.annotate(f"p=30 → {y30:.0f}%", xy=(30, y30), xytext=(33, y30 - 9),
                fontsize=10, color=INK,
                arrowprops=dict(arrowstyle="-", color=INK, lw=0.8))
    ax.set_xlabel("新設取貨點數 p", fontsize=11)
    ax.set_ylabel("覆蓋現未服務人口 (%)", fontsize=11)
    ax.set_xlim(0, 60); ax.set_ylim(0, 80)
    ax.grid(True, color="#e6e6e6", lw=0.7)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)
    ax.set_title("邊際覆蓋:報酬遞減", fontsize=13, pad=8)


def main():
    apply_style()
    g, sites, curve = load()
    fig = plt.figure(figsize=(13.5, 9.6))
    ax_map = fig.add_axes([0.02, 0.05, 0.52, 0.87])
    ax_cur = fig.add_axes([0.63, 0.30, 0.33, 0.42])

    draw_map(ax_map, g, sites)
    island_insets(fig, g, sites)
    draw_curve(ax_cur, curve)

    n_under = int(g["_under"].sum())
    fig.text(0.63, 0.20,
             f"未涵蓋村里 {n_under}(最近蝦皮 > {SERVE_MIN:.0f} 分車程)\n"
             f"星大小 = 該點 {10:.0f} 分車程內覆蓋之未服務人口(越大越多)\n"
             "貪婪解 ＝ CBC 精確最佳解(p=30,55%)",
             fontsize=10, color=INK, va="top")
    fig.text(0.63, 0.09,
             "重點:前 30 點即覆蓋逾半未服務人口,\n離島(金門)與農業縣鄉間為最高單點覆蓋。",
             fontsize=10.5, color=CORAL, va="top", fontweight="bold")
    out = OUT / "mclp_sites.png"
    fig.savefig(out, dpi=200)
    print(f"[written] {out}")


if __name__ == "__main__":
    main()
