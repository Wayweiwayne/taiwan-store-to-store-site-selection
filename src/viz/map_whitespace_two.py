# -*- coding: utf-8 -*-
"""兩類白地對照雙面板:人均服務不足(林口型)vs 絕對覆蓋不足(金門型)。

刻意把兩種缺口分流呈現(避免離島在單一分數上壓過新市鎮):
  左 A. ws_percapita —— 附近有店但每人分到少 → 高人口新市鎮(林口/龜山)。
  右 B. ws_absolute  —— 附近幾乎沒蝦皮店 → 離島/鄉間(金門)。
兩面板共用單色相柔階(左珊瑚、右藍綠),分數越高越深。主島聚焦、離島 inset。
"""
from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, to_hex

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from config import PROCESSED, ROOT  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from style import apply_style, north_arrow, scale_bar, LAND_NA, INK  # noqa: E402

OUT = ROOT / "progress_reports" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
BBOX = (119.9, 21.85, 122.05, 25.35)

# 單色相柔階(低對比):A 珊瑚、B 藍綠
CMAP_A = LinearSegmentedColormap.from_list("coral_seq", ["#f3ede9", "#e4acac", "#c85a5a"])
CMAP_B = LinearSegmentedColormap.from_list("teal_seq", ["#eef2f2", "#9dc3c9", "#3f7f8a"])

ISLANDS = [
    ("澎湖", (119.50, 23.18, 119.72, 23.80)),
    ("金門", (118.15, 24.36, 118.55, 24.62)),
    ("馬祖", (119.88, 25.93, 120.55, 26.39)),
]


def load() -> gpd.GeoDataFrame:
    g = gpd.read_file(PROCESSED / "village_master.gpkg", layer="village_master")
    g["VILLCODE"] = g["VILLCODE"].astype(str)
    a = pd.read_csv(PROCESSED / "accessibility.csv", dtype={"VILLCODE": str})
    a = a.drop(columns=["population"])
    return g.merge(a, on="VILLCODE", how="left")


def color_col(g: gpd.GeoDataFrame, score: str, cmap) -> np.ndarray:
    """分數百分位映射到柔階;無分數者填暖灰。"""
    v = g[score]
    pct = v.rank(pct=True)
    cols = np.array([LAND_NA] * len(g), dtype=object)
    mask = v.notna().to_numpy()
    rgba = cmap(pct[mask].to_numpy())
    hexes = [to_hex(x) for x in rgba]
    idx = np.flatnonzero(mask)
    for k, j in enumerate(idx):
        cols[j] = hexes[k]
    return cols


def draw_panel(ax, g, score, cmap, title, sub):
    g = g.copy()
    g["_c"] = color_col(g, score, cmap)
    g.plot(ax=ax, color=g["_c"], edgecolor="white", linewidth=0.06)
    ax.set_xlim(BBOX[0], BBOX[2]); ax.set_ylim(BBOX[1], BBOX[3])
    ax.set_aspect(1 / np.cos(np.radians(23.6)))
    ax.set_axis_off()
    ax.set_title(title, fontsize=14, pad=10)
    ax.text(0.5, 0.965, sub, transform=ax.transAxes, ha="center", va="top",
            fontsize=9.5, color=INK)
    north_arrow(ax)
    scale_bar(ax, BBOX[0] + 0.12, BBOX[1] + 0.10, 50)


def label_tops(ax, g, score, n, box_ec):
    """把 Top-N 村里標籤沿右緣垂直分散,以引線指回位置,避免群聚重疊。"""
    top = g[g[score].notna()].nlargest(n, score).reset_index(drop=True)
    lx = BBOX[0] + 1.55                      # 標籤欄 x(右側留白帶)
    ys = np.linspace(BBOX[3] - 0.35, BBOX[3] - 0.35 - 0.28 * (n - 1), n)
    for k, r in top.iterrows():
        p = r.geometry.representative_point()
        ax.annotate(f"{r['TOWNNAME']}{r['VILLNAME']}\n(人口 {int(r['population']):,})",
                    xy=(p.x, p.y), xytext=(lx, ys[k]), fontsize=7.8, color=INK,
                    va="center", ha="left", zorder=9,
                    bbox=dict(boxstyle="round,pad=0.22", fc="white", ec=box_ec,
                              lw=0.8, alpha=0.94),
                    arrowprops=dict(arrowstyle="-", color=box_ec, lw=0.7,
                                    connectionstyle="arc3,rad=0.15"))


def color_bar(fig, ax, cmap, label):
    cax = ax.inset_axes([0.62, 0.06, 0.30, 0.022])
    grad = np.linspace(0, 1, 256).reshape(1, -1)
    cax.imshow(grad, aspect="auto", cmap=cmap)
    cax.set_xticks([0, 255]); cax.set_xticklabels(["低", "高"], fontsize=8.5)
    cax.set_yticks([])
    cax.tick_params(length=0)
    cax.set_title(label, fontsize=8.5, pad=3, color=INK)


def islands_row(fig, g, x, y, score, cmap):
    for i, (name, (x0, y0, x1, y1)) in enumerate(ISLANDS):
        ax = fig.add_axes([x + i * 0.048, y, 0.044, 0.065])
        s = g.cx[x0:x1, y0:y1].copy()
        s["_c"] = color_col(s, score, cmap)
        s.plot(ax=ax, color=s["_c"], edgecolor="white", linewidth=0.1)
        ax.set_xlim(x0, x1); ax.set_ylim(y0, y1)
        ax.set_aspect(1 / np.cos(np.radians((y0 + y1) / 2)))
        ax.set_xticks([]); ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_edgecolor("#bcbcbc"); sp.set_linewidth(0.7)
        ax.set_title(name, fontsize=7.5, pad=1.5, color=INK)


def main():
    apply_style()
    g = load()
    fig, axes = plt.subplots(1, 2, figsize=(13, 9.2))

    draw_panel(axes[0], g, "ws_percapita", CMAP_A,
               "A. 人均服務不足白地",
               "附近有店、但每人分到的蝦皮服務少 → 高人口新市鎮")
    label_tops(axes[0], g, "ws_percapita", 4, "#c85a5a")
    color_bar(fig, axes[0], CMAP_A, "人均缺口分數")

    draw_panel(axes[1], g, "ws_absolute", CMAP_B,
               "B. 絕對覆蓋不足白地",
               "附近幾乎沒有蝦皮店 → 離島 / 鄉間")
    color_bar(fig, axes[1], CMAP_B, "絕對缺口分數")

    islands_row(fig, g, 0.055, 0.115, "ws_percapita", CMAP_A)
    islands_row(fig, g, 0.545, 0.115, "ws_absolute", CMAP_B)
    axes[1].text(0.30, 0.055, "金門全島蝦皮 0 家\n(競爭 CVS 已在)",
                 transform=axes[1].transAxes, ha="center", va="bottom",
                 fontsize=8.5, color="#3f7f8a", fontweight="bold")

    fig.suptitle("兩類白地對照:人均服務不足 vs 絕對覆蓋不足",
                 fontsize=17, fontweight="bold", y=0.99)
    fig.text(0.5, 0.035,
             "E2SFCA 之「可及性低」為人均概念;兩鏡頭刻意分流——A 抓有店但服務跟不上人口的新市鎮(林口/龜山),"
             "B 抓真的沒店的離島鄉間(金門)",
             ha="center", fontsize=9.5, color=INK)
    fig.subplots_adjust(left=0.02, right=0.98, top=0.90, bottom=0.075, wspace=0.02)
    out = OUT / "whitespace_two_lens.png"
    fig.savefig(out, dpi=200)
    print(f"[written] {out}")


if __name__ == "__main__":
    main()
