# -*- coding: utf-8 -*-
"""需求變數相關網絡(corrr network_plot 風格)+ 相關矩陣熱圖。

節點=變數,連線=Spearman 相關(粗細∝|r|、柔紅正/柔藍負)。
Spearman 對偏態穩健,免轉換。配色沿用白地圖的和諧柔紅/柔藍。
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from config import PROCESSED, ROOT  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from style import apply_style, INK  # noqa: E402

OUT = ROOT / "progress_reports" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

POS = "#c85a5a"   # 正相關(柔紅)
NEG = "#64acbe"   # 負相關(柔藍)
DIVERGING = LinearSegmentedColormap.from_list("soft_div", [NEG, "#f2f0ee", POS])

LABELS = {
    "young_pop": "年輕人口\n(20–39)",
    "households": "家戶數",
    "income_median": "所得中位數",
    "pop_density": "人口密度",
    "A_shopee_drive": "蝦皮\n可及性",
    "A_cvs_drive": "競爭\n可及性",
}


def load_matrix() -> pd.DataFrame:
    g = pd.read_csv(PROCESSED / "village_master.csv", dtype={"VILLCODE": str})
    a = pd.read_csv(PROCESSED / "accessibility.csv", dtype={"VILLCODE": str})
    df = g.merge(a[["VILLCODE", "A_shopee_drive", "A_cvs_drive",
                    "in_analysis_area", "include_in_demand"]], on="VILLCODE", how="left")
    df = df[df["in_analysis_area"].fillna(False) & df["include_in_demand"].fillna(False)]
    cols = list(LABELS)
    return df[cols].apply(pd.to_numeric, errors="coerce").corr(method="spearman")


def draw_network(ax, corr: pd.DataFrame):
    G = nx.Graph()
    G.add_nodes_from(corr.columns)
    for i, a in enumerate(corr.columns):
        for b in corr.columns[i + 1:]:
            r = corr.loc[a, b]
            if abs(r) >= 0.12:
                G.add_edge(a, b, r=r, w=abs(r))
    pos = nx.spring_layout(G, weight="w", seed=7, k=1.5, iterations=200)

    for a, b, d in G.edges(data=True):
        r = d["r"]
        ax.plot([pos[a][0], pos[b][0]], [pos[a][1], pos[b][1]],
                color=(POS if r > 0 else NEG), lw=1 + abs(r) * 9,
                alpha=0.35 + abs(r) * 0.5, solid_capstyle="round", zorder=1)
        mx, my = (pos[a][0] + pos[b][0]) / 2, (pos[a][1] + pos[b][1]) / 2
        ax.text(mx, my, f"{r:.2f}", fontsize=7.5, color=INK, ha="center",
                va="center", zorder=3,
                bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.7))
    for n, (x, y) in pos.items():
        ax.scatter([x], [y], s=2200, c="#eef2f4", edgecolors="#9bb3bd",
                   linewidths=1.3, zorder=2)
        ax.text(x, y, LABELS[n], fontsize=9.5, ha="center", va="center",
                color=INK, zorder=4, linespacing=0.9)
    ax.set_title("需求變數相關網絡", fontsize=14, pad=8)
    ax.set_axis_off()
    ax.margins(0.18)


def draw_heatmap(ax, corr: pd.DataFrame):
    im = ax.imshow(corr.values, cmap=DIVERGING, vmin=-1, vmax=1)
    labs = [LABELS[c].replace("\n", "") for c in corr.columns]
    ax.set_xticks(range(len(labs))); ax.set_yticks(range(len(labs)))
    ax.set_xticklabels(labs, rotation=35, ha="right", fontsize=8.5)
    ax.set_yticklabels(labs, fontsize=8.5)
    for i in range(len(labs)):
        for j in range(len(labs)):
            v = corr.values[i, j]
            ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=8,
                    color="white" if abs(v) > 0.55 else INK)
    ax.set_title("相關矩陣(Spearman)", fontsize=14, pad=8)
    cb = ax.figure.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cb.outline.set_visible(False)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.tick_params(length=0)


def main():
    apply_style()
    corr = load_matrix()
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 6.6))
    draw_network(axes[0], corr)
    draw_heatmap(axes[1], corr)
    fig.text(0.5, 0.02,
             "柔紅=正相關 · 柔藍=負相關 · 連線越粗代表相關越強(|r| 0.12 以上才畫);樣本=分析區內納入需求村里",
             ha="center", fontsize=9, color=INK)
    fig.subplots_adjust(left=0.03, right=0.97, top=0.92, bottom=0.10, wspace=0.28)
    out = OUT / "demand_correlation.png"
    fig.savefig(out, dpi=200)
    print(f"[written] {out}")
    print(corr.round(2).to_string())


if __name__ == "__main__":
    main()
