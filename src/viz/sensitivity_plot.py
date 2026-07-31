# -*- coding: utf-8 -*-
"""敏感度檢定圖:白地排名穩定度 + MCLP 選點穩定度(雙面板)。

左 白地:各 E2SFCA 參數擾動下,ws_percapita 對基準的 Spearman ρ 與 Top-50 重疊。
        (ws_absolute 全數 ρ=1.00,另以參考線註記)。
右 MCLP:各參數擾動下,選點的「村里級」vs「縣市級」Jaccard——凸顯
        精確點位隨半徑變動,但目標縣市穩定。條上標覆蓋率。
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


def panel_ws(ax, df):
    d = df[(df.module == "白地") & (df.metric == "ws_percapita")]
    labels = d["param"].tolist()
    y = np.arange(len(labels))
    h = 0.38
    ax.barh(y + h / 2, d["spearman"], height=h, color=CORAL, label="Spearman ρ")
    ax.barh(y - h / 2, d["topk_overlap"], height=h, color=TEAL,
            label="Top-50 重疊")
    for yi, (rho, ov) in enumerate(zip(d["spearman"], d["topk_overlap"])):
        ax.text(rho + 0.01, yi + h / 2, f"{rho:.2f}", va="center", fontsize=8, color=INK)
        ax.text(ov + 0.01, yi - h / 2, f"{ov:.2f}", va="center", fontsize=8, color=INK)
    ax.axvline(0.9, color="#999", lw=0.8, ls="--")
    ax.set_yticks(y); ax.set_yticklabels(labels, fontsize=10)
    ax.set_xlim(0, 1.12); ax.set_xlabel("與基準一致度(1 = 完全一致)", fontsize=10)
    ax.set_title("白地排名穩定度(人均缺口)", fontsize=13, pad=8)
    ax.legend(loc="lower right", fontsize=9, frameon=False)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)


def panel_mclp(ax, df):
    d = df[(df.module == "MCLP") & (df.metric == "mclp")]
    labels = d["param"].tolist()
    y = np.arange(len(labels))
    h = 0.38
    ax.barh(y + h / 2, d["county_jaccard"], height=h, color=TEAL, label="縣市級 Jaccard")
    ax.barh(y - h / 2, d["topk_overlap"], height=h, color=CORAL, label="村里級 Jaccard")
    for yi, (cj, vj, cov) in enumerate(zip(d["county_jaccard"], d["topk_overlap"],
                                           d["coverage"])):
        ax.text(cj + 0.01, yi + h / 2, f"{cj:.2f}", va="center", fontsize=8, color=INK)
        ax.text(vj + 0.01, yi - h / 2, f"{vj:.2f}", va="center", fontsize=8, color=INK)
        ax.text(1.02, yi, f"覆蓋 {cov:.0%}", va="center", fontsize=8.5,
                color="#666", fontweight="bold")
    ax.set_yticks(y); ax.set_yticklabels(labels, fontsize=10)
    ax.set_xlim(0, 1.28); ax.set_xlabel("與基準選點重疊(1 = 完全一致)", fontsize=10)
    ax.set_title("MCLP 選點穩定度", fontsize=13, pad=8)
    ax.legend(loc="lower right", fontsize=9, frameon=False)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)


def main():
    apply_style()
    df = pd.read_csv(PROCESSED / "sensitivity_summary.csv")
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 6.2))
    panel_ws(axes[0], df)
    panel_mclp(axes[1], df)
    fig.suptitle("敏感度檢定:結論對關鍵參數穩健", fontsize=16, fontweight="bold", y=0.99)
    fig.text(0.30, 0.115,
             "ws_absolute(絕對缺口):所有擾動 ρ=1.00、Top-50 重疊 100% — 完全穩健",
             ha="center", fontsize=8.8, color=TEAL, style="italic")
    fig.text(0.775, 0.115,
             "精確村里隨覆蓋半徑變動,但目標縣市高度穩定(Jaccard 0.8 以上)",
             ha="center", fontsize=8.8, color=INK, style="italic")
    fig.text(0.5, 0.03,
             "one-at-a-time 單參數擾動(以校準基準為中心);白地排名近乎不變,"
             "MCLP 目標縣市穩定、精確點位視為優先「區位」而非確定地址",
             ha="center", fontsize=9, color=INK)
    fig.subplots_adjust(left=0.10, right=0.97, top=0.88, bottom=0.20, wspace=0.42)
    out = OUT / "sensitivity.png"
    fig.savefig(out, dpi=200)
    print(f"[written] {out}")


if __name__ == "__main__":
    main()
