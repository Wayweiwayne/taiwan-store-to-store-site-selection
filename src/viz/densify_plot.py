# -*- coding: utf-8 -*-
"""加密試算成果圖:人均缺口填補曲線 + 補點鄉鎮分布(雙面板)。

左:補點數 vs (a) 人均缺口消除%、(b) 達中位高優先人口占比——兩線分歧凸顯
   「削減缺口整體」快、但把擁擠新市鎮「完全拉到中位」慢。
右:補點最多的鄉鎮(新市鎮叢集:北投/龜山/后里/林口/汐止…)。
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from config import PROCESSED, ROOT  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from style import apply_style, INK  # noqa: E402

OUT = ROOT / "progress_reports" / "figures"
CORAL, TEAL = "#c85a5a", "#3f7f8a"
TOPN = 10


def panel_curve(ax, curve):
    n = curve["n_new"].to_numpy()
    closed = curve["closed_frac"].to_numpy() * 100
    reach = curve["reach_pop_frac"].to_numpy() * 100
    ax.plot(n, closed, color=CORAL, lw=2.4, label="人均缺口消除")
    ax.fill_between(n, 0, closed, color=CORAL, alpha=0.10)
    ax.plot(n, reach, color=TEAL, lw=2.4, label="達中位高優先人口占比")
    for xv in (50, 120):
        ax.axvline(xv, color="#999", lw=0.8, ls="--")
        ax.text(xv, 4, f"+{xv}", fontsize=8.5, color="#666", ha="center")
    ax.set_xlabel("新增取貨點數", fontsize=11)
    ax.set_ylabel("百分比 (%)", fontsize=11)
    ax.set_xlim(0, curve["n_new"].max()); ax.set_ylim(0, 100)
    ax.grid(True, color="#ececec", lw=0.7)
    ax.legend(loc="lower right", fontsize=9.5, frameon=False)
    ax.set_title("人均缺口填補:兩種達標定義", fontsize=13, pad=8)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)


def panel_towns(ax, sites):
    grp = (sites.groupby(["COUNTYNAME", "TOWNNAME"]).size()
           .sort_values(ascending=False).head(TOPN)[::-1])
    labels = [f"{c}{t}" for c, t in grp.index]
    y = np.arange(len(labels))
    ax.barh(y, grp.values, color=CORAL, alpha=0.9)
    for yi, v in enumerate(grp.values):
        ax.text(v + 0.1, yi, str(int(v)), va="center", fontsize=9, color=INK)
    ax.set_yticks(y); ax.set_yticklabels(labels, fontsize=10)
    ax.set_xlabel("建議補點數", fontsize=11)
    ax.set_xlim(0, grp.values.max() + 2)
    ax.set_title(f"補點鄉鎮分布 Top {TOPN}", fontsize=13, pad=8)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)


def main():
    apply_style()
    curve = pd.read_csv(PROCESSED / "densify_curve.csv")
    sites = pd.read_csv(PROCESSED / "densify_sites.csv", dtype={"VILLCODE": str})
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 6.0))
    panel_curve(axes[0], curve)
    panel_towns(axes[1], sites)
    fig.suptitle("加密試算:林口型「有店但人均不足」白地補點需求",
                 fontsize=16, fontweight="bold", y=0.98)
    fig.text(0.5, 0.02,
             "E2SFCA 供給比可加,精算每候選貢獻後貪婪補點;削減整體缺口快、"
             "把擁擠新市鎮完全拉到全台中位需 ~120–190 點——densification 為長線,與 MCLP 拓點互補",
             ha="center", fontsize=9, color=INK)
    fig.subplots_adjust(left=0.09, right=0.97, top=0.88, bottom=0.16, wspace=0.30)
    out = OUT / "densify.png"
    fig.savefig(out, dpi=200)
    print(f"[written] {out}")


if __name__ == "__main__":
    main()
