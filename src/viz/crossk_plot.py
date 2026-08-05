# -*- coding: utf-8 -*-
"""cross-K 圖:蝦皮店到店與競爭取貨網是共位還是迴避?

左 L12(r)−r 與模擬包絡:觀測曲線全程位於包絡上方 → 各尺度皆顯著共位。
右 每家蝦皮店 r 內的平均競爭店數,實際 ÷ 人口虛無:超額由 250 m 的 1.79×
  單調衰減到 10 km 的 1.12× → 共位是**街廓尺度**現象,不是縣市尺度的巧合。

虛無不是 CSR 而是「人口加權隨機」:兩圖層都跟著人口走,用均勻隨機當虛無只會
得到「極度聚集」的廢話。這張圖問的是「比單純跟著人口撒點更靠近競爭店嗎」。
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
CORAL, TEAL, BAND = "#c85a5a", "#3f7f8a", "#dfe7ea"


def panel_envelope(ax, d):
    """以虛無平均為基準線的置中包絡圖。

    原始尺度下 L12−r 從 1.3 km 漲到 21 km,觀測與包絡的差距(數百公尺)會被
    壓成一條線;扣掉虛無平均後才看得出「觀測穩定落在包絡之外」。
    """
    r, mu = d["r_km"], d["null_mean"]
    ax.axhline(0, color=TEAL, lw=1.4, ls="--", zorder=3, label="人口虛無平均(基準)")
    ax.fill_between(r, d["null_lo"] - mu, d["null_hi"] - mu, color=BAND, zorder=1,
                    label="人口虛無包絡(199 次模擬全距)")
    ax.plot(r, d["obs_L12_minus_r"] - mu, color=CORAL, lw=2.6, marker="o", ms=5.5,
            mec="white", mew=1.0, zorder=5, label="實際觀測")

    ax.set_xscale("log")
    ax.set_xticks(r)
    ax.set_xticklabels([f"{v:g}" for v in r], fontsize=9)
    ax.minorticks_off()
    ax.set_xlabel("半徑 r(公里,對數軸)", fontsize=10.5)
    ax.set_ylabel("$L_{12}(r)-r$ 減去虛無平均(公尺)", fontsize=10.5)
    ax.set_title("觀測曲線全程位於人口虛無包絡之外\n"
                 "(高於基準 = 比單純跟著人口撒點更貼近競爭門市)",
                 fontsize=13.5, pad=10)
    ax.legend(loc="upper left", fontsize=9.5, frameon=False)
    ax.grid(color="#eee", lw=0.8, zorder=0)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)

    i = 6
    ax.annotate("全 12 個半徑 $p$ = 0.01\n(199 次模擬可達的最小值)",
                xy=(r[i], d["obs_L12_minus_r"][i] - mu[i]),
                xytext=(1.9, -420), fontsize=9.8, color=CORAL, linespacing=1.6,
                ha="left", va="top",
                arrowprops=dict(arrowstyle="-|>", color=CORAL, lw=1.2,
                                connectionstyle="arc3,rad=-0.3"))


def panel_ratio(ax, d):
    x = np.arange(len(d))
    ax.axhline(1.0, color="#999", lw=1.1, ls="--", zorder=2)
    ax.bar(x, d["nb_ratio"], width=0.62, color=CORAL, alpha=0.75, zorder=3)
    for xi, (rt, ob, nu) in enumerate(zip(d["nb_ratio"], d["nb_obs"], d["nb_null"])):
        ax.text(xi, rt + 0.012, f"{rt:.2f}×", ha="center", va="bottom",
                fontsize=8.8, color=INK)
    ax.set_xticks(x)
    ax.set_xticklabels([f"{v:g}" for v in d["r_km"]], fontsize=9)
    ax.set_ylim(0.95, 1.92)
    ax.set_xlabel("半徑 r(公里)", fontsize=10.5)
    ax.set_ylabel("實際 ÷ 人口虛無(r 內平均競爭店數)", fontsize=10.5)
    ax.set_title("超額共位隨距離單調衰減 —— 街廓尺度現象", fontsize=13.5, pad=10)
    ax.grid(axis="y", color="#eee", lw=0.8, zorder=0)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)

    a, b = d.iloc[0], d.iloc[-1]
    ax.text(0.5, 0.86,
            f"250 m 內:每家蝦皮店平均有 {a.nb_obs:.1f} 家競爭店,"
            f"人口虛無只預期 {a.nb_null:.1f} 家\n"
            f"10 km 內:{b.nb_obs:.0f} vs {b.nb_null:.0f} —— 超額幾乎抹平",
            transform=ax.transAxes, ha="center", va="top", fontsize=9.6,
            color=INK, linespacing=1.7,
            bbox=dict(boxstyle="round,pad=0.55", fc="#f5f1ea", ec="none"))


def main():
    apply_style()
    d = pd.read_csv(PROCESSED / "crossk_curve.csv")
    fig, axes = plt.subplots(1, 2, figsize=(14.0, 7.0))
    panel_envelope(axes[0], d)
    panel_ratio(axes[1], d)

    fig.suptitle("cross-K 點過程檢定:蝦皮店到店確實「貼著」競爭取貨網開",
                 fontsize=16.5, fontweight="bold", y=0.985)
    fig.text(0.5, 0.938,
             "蝦皮 3,493 家 × 競爭取貨網 14,077 家 · 窗面積 36,689 km² · "
             "虛無 = 人口加權隨機重抽蝦皮點位(非 CSR)",
             ha="center", fontsize=10, color="#666")
    fig.text(0.5, 0.052,
             "為何虛無不是 CSR:兩個圖層都強烈跟著人口走,拿均勻隨機當虛無必然得到「顯著聚集」的廢話結論。"
             "此處固定競爭門市,把蝦皮點依人口機率重抽 199 次,問的是「比單純跟著人口撒點更靠近競爭店嗎」。\n"
             "解讀:共位事實成立,但這只是 REPORT.md 所列待檢驗假說的空間前提 —— "
             "共位可能反映需求已驗證,也可能只是雙方都在追逐同一批交通節點與街廓;本檢定無法區辨兩者。\n"
             "邊界修正:觀測與模擬共用同一窗形與同一套未修正估計量,邊界效應同向抵銷;代價是 cross-K 絕對值不可跨研究比較。",
             ha="center", va="bottom", fontsize=9.4, color=INK, linespacing=1.9)
    fig.subplots_adjust(left=0.065, right=0.985, top=0.815, bottom=0.275,
                        wspace=0.20)
    out = OUT / "p1_crossk.png"
    fig.savefig(out, dpi=200)
    print(f"[written] {out}")


if __name__ == "__main__":
    main()
