# -*- coding: utf-8 -*-
"""一頁式摘要專用圖(中英兩版)。

現有圖都是為 A4 全寬設計的,壓進一頁式只剩約半幅、細節會糊掉,故另繪一張:
  左 A. 拓點與加密的邊際報酬型態相反 —— 一個有值得果斷做的前幾點,一個沒有。
  右 B. 蠶食校正把帳面績效換成淨新增服務人口 —— 本專案推翻自己清單後的修正。
左圖是「發現什麼、該怎麼決策」,右圖是「怎麼推翻自己並修好」,一張圖交代完一頁式的骨幹。

用法:python src/viz/onepager_figure.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from config import PROCESSED, ROOT  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from style import apply_style, GRID  # noqa: E402

OUT = ROOT / "progress_reports" / "figures"
CORAL = "#d2604a"
TEAL = "#2f7480"
GREY = "#9a9a95"
NOTE = "#5b5b57"

TXT = {
    "zh": dict(
        a_title="A  拓點與加密的邊際報酬型態相反",
        a_x="選點數",
        a_y="目標人口達成率(%)",
        a_l1="拓點(未涵蓋人口 64 萬)",
        a_l2="加密(人均可及性缺口)",
        a_ann1="前 5 點\n吃下 25%",
        a_ann2="前 10 點\n只有 3.5%",
        a_note="拓點有值得果斷執行的前 30 點(覆蓋 55% 未涵蓋人口);加密則廣而淺,\n"
               "沒有任何單一村里的缺口大到值得優先處理——這兩線不能用同一套預算邏輯。",
        b_title="B  蠶食檢定推翻了本文自己的推薦清單,並據此重寫目標函數",
        b_x="加密補點數",
        b_y="累計淨新增服務人口(萬人)",
        b_l1="原目標函數:只填可及性缺口",
        b_l2="校正版:以 Huff 份額折減",
        b_ann="同樣 50 點\n淨新增 ×1.35\n11.0 → 14.8 萬人",
        b_note="原清單前 200 點吃下的 126.5 萬人中僅 25.8% 為淨新增,第 6 與第 9 順位的淨新增為 0。\n"
               "校正的代價是帳面缺口消除由 65.7% 降為 52.1%——選中的點大致是對的,錯的是先做哪些。",
        credit="資料:內政部村里界圖與戶政、財政部所得與營業登記、蝦皮與四大超商官方端點"
               "(2026 年 7 月,17,570 家)。分析單元為 7,986 個村里。",
    ),
    "en": dict(
        a_title="A  Expansion and infill have opposite marginal-return profiles",
        a_x="Number of sites selected",
        a_y="Share of the target population reached (%)",
        a_l1="Expansion (640k uncovered residents)",
        a_l2="Infill (per-capita accessibility gap)",
        a_ann1="First 5 sites\ntake 25%",
        a_ann2="First 10 sites\nreach only 3.5%",
        a_note="Expansion has a decisive head: 30 sites cover 55% of uncovered residents. Infill is\n"
               "broad and shallow \u2014 no single village is worth prioritising. Different budget logic.",
        b_title="B  A cannibalization test overturned this project\u2019s own shortlist",
        b_x="Number of infill sites",
        b_y="Cumulative net-new population served (10k)",
        b_l1="Original objective: close the gap only",
        b_l2="Corrected: discount by Huff share",
        b_ann="Same 50 sites\nnet-new \u00d71.35\n110k \u2192 148k",
        b_note="Of the 1.265M residents the original top-200 claimed, only 25.8% were net-new; ranks 6\n"
               "and 9 added zero. Cost of the fix: gap closure 65.7% \u2192 52.1%. Right places, wrong order.",
        credit="Sources: MOI village boundaries and household registry, MOF income and business "
               "registry, official Shopee/CVS endpoints (Jul 2026, 17,570 stores). N = 7,986 villages.",
    ),
}


def frame(ax, t: dict, xlab: str, ylab: str, title: str, note: str):
    ax.set_xlabel(xlab, fontsize=9.2)
    ax.set_ylabel(ylab, fontsize=9.2)
    ax.grid(axis="y", color=GRID, lw=0.6, alpha=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(labelsize=8.6)
    ax.set_title(title, fontsize=11.5, loc="left", pad=9)
    ax.text(0, -0.185, note, transform=ax.transAxes, ha="left", va="top",
            fontsize=8.3, color=NOTE, linespacing=1.6)


def panel_a(ax, t: dict):
    mclp = pd.read_csv(PROCESSED / "mclp_curve.csv")
    dens = pd.read_csv(PROCESSED / "densify_curve_deficit.csv")
    ax.plot(mclp["p"], mclp["covered_frac"] * 100, color=CORAL, lw=2.2,
            label=t["a_l1"], zorder=3)
    ax.plot(dens["n_new"], dens["reach_pop_frac"] * 100, color=TEAL, lw=2.2,
            label=t["a_l2"], zorder=3)

    y5 = float(mclp.loc[mclp.p == 5, "covered_frac"].iloc[0]) * 100
    y10 = float(dens.loc[dens.n_new == 10, "reach_pop_frac"].iloc[0]) * 100
    ax.scatter([5], [y5], s=28, c=CORAL, zorder=5)
    ax.scatter([10], [y10], s=28, c=TEAL, zorder=5)
    ax.annotate(t["a_ann1"], xy=(5, y5), xytext=(13, 27), fontsize=8.6,
                color=CORAL, fontweight="bold", linespacing=1.5, va="center",
                arrowprops=dict(arrowstyle="-", color=CORAL, lw=1.0))
    ax.annotate(t["a_ann2"], xy=(10, y10), xytext=(25, 4.5), fontsize=8.6,
                color=TEAL, fontweight="bold", linespacing=1.5, va="center",
                arrowprops=dict(arrowstyle="-", color=TEAL, lw=1.0))

    # MCLP 曲線只解到 p=60,兩線同框才比得出型態,故 x 軸收在 60
    ax.set_xlim(0, 60)
    ax.set_ylim(0, 100)
    ax.legend(loc="upper left", bbox_to_anchor=(-0.01, 1.0), frameon=False,
              fontsize=8.6)
    frame(ax, t, t["a_x"], t["a_y"], t["a_title"], t["a_note"])


def panel_b(ax, t: dict):
    orig = pd.read_csv(PROCESSED / "densify_curve_deficit.csv")   # 只填缺口的原版
    corr = pd.read_csv(PROCESSED / "densify_curve.csv")           # Huff 折減後
    ax.plot(orig["n_new"], orig["net_new_cum"] / 1e4, color=GREY, lw=2.0, ls="--",
            label=t["b_l1"], zorder=3)
    ax.plot(corr["n_new"], corr["net_new_cum"] / 1e4, color=TEAL, lw=2.2,
            label=t["b_l2"], zorder=3)

    y0 = float(orig.loc[orig.n_new == 50, "net_new_cum"].iloc[0]) / 1e4
    y1 = float(corr.loc[corr.n_new == 50, "net_new_cum"].iloc[0]) / 1e4
    ax.annotate("", xy=(50, y1), xytext=(50, y0),
                arrowprops=dict(arrowstyle="-|>", color=CORAL, lw=1.8, shrinkA=0,
                                shrinkB=0))
    ax.scatter([50, 50], [y0, y1], s=28, c=CORAL, zorder=5)
    ax.annotate(t["b_ann"], xy=(50, (y0 + y1) / 2), xytext=(72, 7.6),
                fontsize=8.6, color=CORAL, va="center", linespacing=1.6,
                fontweight="bold",
                arrowprops=dict(arrowstyle="-", color=CORAL, lw=1.0))

    ax.set_xlim(0, 200)
    ax.set_ylim(0, 18.5)
    ax.legend(loc="lower right", bbox_to_anchor=(1.0, 0.02), frameon=False,
              fontsize=8.6)
    frame(ax, t, t["b_x"], t["b_y"], t["b_title"], t["b_note"])


def build(lang: str):
    t = TXT[lang]
    fig = plt.figure(figsize=(13.2, 4.5))
    gs = fig.add_gridspec(1, 2, wspace=0.20, left=0.055, right=0.985,
                          top=0.88, bottom=0.30)
    panel_a(fig.add_subplot(gs[0, 0]), t)
    panel_b(fig.add_subplot(gs[0, 1]), t)
    fig.text(0.055, 0.015, t["credit"], fontsize=7.4, color="#8f8f8a", va="bottom")
    path = OUT / f"onepager_{lang}.png"
    fig.savefig(path, dpi=220, bbox_inches="tight", pad_inches=0.10)
    plt.close(fig)
    print("wrote", path)


def main():
    apply_style()
    OUT.mkdir(parents=True, exist_ok=True)
    build("zh")
    plt.rcParams["font.sans-serif"] = ["Segoe UI", "Arial", "DejaVu Sans"]
    build("en")


if __name__ == "__main__":
    main()
