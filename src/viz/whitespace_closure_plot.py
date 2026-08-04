# -*- coding: utf-8 -*-
"""白地成因圖:現在沒有取貨點的地方,是沒人試過,還是試過而退出?

左   把 7,708 個村里依「現況有無超商 × 歷史有無歇業」分成四類。
中   兩種空白村里的需求分數分布 —— 退出過的那一群需求明顯較高,
     故「沒店」不能一律當成「需求不足」。
右   各推薦清單的村里歇業率中位,對照全體中位;檢查我們建議的地點
     是不是市場已經否決過的地點。

資料:財政部營業稅籍「營業中」與「停業以外之非營業中」兩檔 + 本專案自抓門市。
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
TEAL, SAND, CORAL, GREY = "#3f7f8a", "#c9a227", "#c85a5a", "#b6bcbe"
BAND = "#e8eef0"

ORDER = ["有店·有過汰換", "空白·從未有過", "空白·試過但退出", "有店·未見退出"]
FILL = {"有店·有過汰換": GREY, "有店·未見退出": GREY,
        "空白·從未有過": TEAL, "空白·試過但退出": CORAL}


def panel_origin(ax, v):
    g = (v.groupby("origin")
          .agg(n=("VILLCODE", "size"), pop=("population", "sum"))
          .reindex(ORDER))
    y = np.arange(len(g))[::-1]
    ax.barh(y, g["n"], color=[FILL[i] for i in g.index], height=0.62, zorder=3)
    for yi, (name, r) in zip(y, g.iterrows()):
        ax.text(r["n"] + 60, yi, f"{r['n']:,} 村里 · {r['pop'] / 1e4:,.0f} 萬人",
                va="center", fontsize=9.6, color=INK)
    ax.set_yticks(y, g.index, fontsize=10.5)
    ax.set_xlim(0, g["n"].max() * 1.42)
    ax.set_xlabel("村里數", fontsize=10)
    ax.set_title("① 白地的兩種來歷", fontsize=13.5, pad=10)
    ax.grid(axis="x", color="#eee", lw=0.8, zorder=0)
    for sp in ["top", "right", "left"]:
        ax.spines[sp].set_visible(False)


def panel_demand(ax, v, pu):
    blank = v[v["no_cvs_now"]]
    a = blank.loc[blank["ever_closed"], "demand_score"]
    b = blank.loc[~blank["ever_closed"], "demand_score"]
    bins = np.linspace(min(a.min(), b.min()), np.percentile(
        pd.concat([a, b]), 99.5), 46)
    for d, c, lab in [(b, TEAL, f"從未有過(n={len(b):,})"),
                      (a, CORAL, f"試過但退出(n={len(a):,})")]:
        ax.hist(d, bins=bins, density=True, color=c, alpha=0.5, zorder=3,
                label=lab)
        ax.axvline(d.median(), color=c, lw=2.0, ls="--", zorder=4)
    ax.set_ylim(0, ax.get_ylim()[1] * 1.30)
    ax.set_title("② 兩種空白的需求並不一樣", fontsize=13.5, pad=10)
    ax.set_xlabel("村里 demand_score(標準化)", fontsize=10)
    ax.set_ylabel("密度", fontsize=10)
    ax.legend(frameon=False, fontsize=9.6, loc="upper right")
    ax.text(0.035, 0.965,
            f"中位 {b.median():+.2f} → {a.median():+.2f}\n"
            f"Mann–Whitney p = {pu:.1e}",
            transform=ax.transAxes, va="top", ha="left", fontsize=9.5,
            color=INK, linespacing=1.6,
            bbox=dict(boxstyle="round,pad=0.5", fc=BAND, ec="none"))
    ax.grid(axis="y", color="#eee", lw=0.8, zorder=0)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)


def panel_lists(ax, v, s):
    med = float(s.loc[s["metric"] == "closure_rate_median_all", "value"].iat[0])
    rows = [("MCLP 30 點", "mclp_sites"), ("加密前 50 點", "densify_sites"),
            ("白地 B Top200", "ws_absolute"), ("白地 A Top200", "ws_percapita")]
    y = np.arange(len(rows))[::-1]
    for yi, (label, key) in zip(y, rows):
        cr = float(s.loc[s["metric"] == f"{key}_closure_rate_median",
                         "value"].iat[0])
        c = TEAL if cr < med else CORAL
        ax.plot([med, cr], [yi, yi], color=c, lw=2.2, zorder=3,
                solid_capstyle="round")
        ax.scatter([cr], [yi], s=90, color=c, zorder=5,
                   edgecolor="white", linewidth=1.2)
        ax.text(cr - 0.035, yi, f"{cr:.2f}", va="center", ha="right",
                fontsize=9.6, color=c, fontweight="bold")
    ax.axvline(med, color="#8a8a8a", lw=1.2, ls="--", zorder=2)
    ax.text(med - 0.02, -0.62, f"全體村里中位 {med:.2f}",
            fontsize=9, color="#8a8a8a", va="center", ha="right")
    ax.set_yticks(y, [r[0] for r in rows], fontsize=10.5)
    ax.set_ylim(-0.95, len(rows) - 0.45)
    ax.set_xlim(-0.12, max(med, 0.62) + 0.14)
    ax.set_xlabel("村里歇業率中位(已歇業 ÷ 歷來登記)", fontsize=10)
    ax.set_title("③ 我們推薦的地點被市場否決過嗎", fontsize=13.5, pad=10)
    ax.grid(axis="x", color="#eee", lw=0.8, zorder=0)
    for sp in ["top", "right", "left"]:
        ax.spines[sp].set_visible(False)


def main():
    apply_style()
    v = pd.read_csv(PROCESSED / "whitespace_closure.csv",
                    dtype={"VILLCODE": str})
    s = pd.read_csv(PROCESSED / "whitespace_closure_stats.csv")
    v["no_cvs_now"] = v["n_cvs_now"] == 0
    pu = float(s.loc[s["metric"] == "mannwhitney_p", "value"].iat[0])

    fig, axes = plt.subplots(1, 3, figsize=(17.4, 7.0))
    panel_origin(axes[0], v)
    panel_demand(axes[1], v, pu)
    panel_lists(axes[2], v, s)

    fig.suptitle("白地成因:沒有取貨點的地方,是沒人試過,還是試過而退出?",
                 fontsize=16.5, fontweight="bold", y=0.975)
    fig.text(0.5, 0.925,
             "7,708 個村里 · 現況門市為本專案自抓的四大超商 14,077 家 · "
             "歷史退出為財政部稅籍已歇業超商 22,437 家(TGOS 定位)",
             ha="center", fontsize=10, color="#666")
    fig.text(0.5, 0.048,
             "現在完全沒有超商的 2,736 個村里裡,30.1% 曾經有過而且收掉了(涵蓋 148 萬人);這些村里的需求中位明顯高於「從未有過」的那一群,"
             "故「沒店」不等於「需求不足」。\n"
             "推薦清單的歇業率都低於全體中位,MCLP 選點尤其低 —— 但要小心:MCLP 的 30 點中有 16 點根本沒有任何超商登記史,"
             "歇業率低是因為分母極小,不是因為在當地被驗證過可行。\n"
             "註:歇業檔只有設立日期、沒有歇業日期,故「曾經退出」是歷年累積、無法切期別,也無法區分搬遷與真正退出。",
             ha="center", va="bottom", fontsize=9.4, color=INK, linespacing=1.9)
    fig.subplots_adjust(left=0.085, right=0.985, top=0.862, bottom=0.255,
                        wspace=0.42)
    out = OUT / "p1_whitespace_closure.png"
    fig.savefig(out, dpi=200)
    print(f"[written] {out}")


if __name__ == "__main__":
    main()
