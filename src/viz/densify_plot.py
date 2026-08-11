# -*- coding: utf-8 -*-
"""加密試算成果圖:兩種目標函數的取捨(雙面板)。

左:補點數 vs 人均缺口消除%——校正版必然較低,它自願放棄帳面績效。
右:補點數 vs 累計淨新增服務人口——校正版必然較高,這就是換來的東西。
兩面板的高低恰好相反,取捨因此不需要文字說明就看得見;而兩線在 200 點處
重新收斂,對應「選中的點大致相同、差別在順序」這個結論。
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from config import PROCESSED, ROOT  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from style import apply_style, INK  # noqa: E402

OUT = ROOT / "progress_reports" / "figures"
CORAL, TEAL = "#c85a5a", "#3f7f8a"
MARK = 50          # 預算受限時最可能的規模,取捨在此最明顯


def _annotate_gap(ax, n, y_lo, y_hi, text):
    """在 MARK 點畫出兩線的落差並標註。"""
    ax.annotate("", xy=(n, y_hi), xytext=(n, y_lo),
                arrowprops=dict(arrowstyle="<->", color="#444", lw=1.3))
    ax.text(n + 7, (y_lo + y_hi) / 2, text, fontsize=10.5, color="#333",
            va="center", ha="left",
            bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="#ccc", lw=0.8))


def panel(ax, orig, corr, col, scale, ylab, title, fmt):
    for d, color, lab, ls in [(orig, CORAL, "原目標函數", "--"),
                              (corr, TEAL, "淨新增校正", "-")]:
        ax.plot(d["n_new"], d[col] * scale, color=color, lw=2.4, ls=ls,
                label=lab)
    ax.axvline(MARK, color="#bbb", lw=0.8, ls=":")
    lo, hi = sorted([orig[col].iloc[MARK] * scale, corr[col].iloc[MARK] * scale])
    _annotate_gap(ax, MARK, lo, hi, fmt)
    ax.set_xlabel("新增取貨點數", fontsize=11)
    ax.set_ylabel(ylab, fontsize=11)
    ax.set_xlim(0, orig["n_new"].max())
    ax.set_ylim(0, None)
    ax.grid(True, color="#ececec", lw=0.7)
    ax.legend(loc="lower right", fontsize=9.5, frameon=False)
    ax.set_title(title, fontsize=13, pad=8)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)


def main():
    apply_style()
    orig = pd.read_csv(PROCESSED / "densify_curve_deficit.csv")
    corr = pd.read_csv(PROCESSED / "densify_curve.csv")

    fig, axes = plt.subplots(1, 2, figsize=(13.5, 6.0))
    d_gap = (orig["closed_frac"].iloc[MARK] - corr["closed_frac"].iloc[MARK]) * 100
    ratio = corr["net_new_cum"].iloc[MARK] / orig["net_new_cum"].iloc[MARK]
    panel(axes[0], orig, corr, "closed_frac", 100, "人均缺口消除 (%)",
          "帳面績效:讓掉的", f"少 {d_gap:.1f} pp")
    panel(axes[1], orig, corr, "net_new_cum", 1e-3, "累計淨新增服務人口(千人)",
          "實際增益:換來的", f"×{ratio:.2f}")

    fig.suptitle("加密試算:把分流折抵進目標函數之後",
                 fontsize=16, fontweight="bold", y=0.98)
    fig.text(0.5, 0.02,
             f"在 {MARK} 點的預算下,校正版以 {d_gap:.1f} 個百分點的缺口消除換得 "
             f"{ratio:.2f} 倍的淨新增人口;兩線於 200 點處收斂,"
             "顯示原設定選中的點大致正確,錯的是先做哪些",
             ha="center", fontsize=9, color=INK)
    fig.subplots_adjust(left=0.07, right=0.97, top=0.88, bottom=0.16, wspace=0.24)
    out = OUT / "densify.png"
    fig.savefig(out, dpi=200)
    print(f"[written] {out}(讓掉 {d_gap:.1f} pp、換得 ×{ratio:.2f})")


if __name__ == "__main__":
    main()
