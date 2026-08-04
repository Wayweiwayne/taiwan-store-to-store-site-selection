# -*- coding: utf-8 -*-
"""外部效標驗證圖:demand_score vs 財政部稅籍超商(鄉鎮級,368 個)。

左 stock 在營超商密度 —— demand_score 與之強相關,合成指標抓到了真實需求。
右 flow  近年新設且存活密度 —— 關係較弱但仍在,且控制期初供給密度後即消失。

擬合線為負二項 GLM(log 人口 offset)的預測每萬人店數 exp(α + βz)×10⁴。
資料為 BGMOPEN1.csv(營業中);已歇業者另存於 BGMOPEN1Y.csv,見白地成因圖。
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from config import PROCESSED, ROOT  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from style import apply_style, INK  # noqa: E402

OUT = ROOT / "progress_reports" / "figures"
TEAL, SAND = "#3f7f8a", "#c9a227"
BAND = "#e8eef0"


def nb_rate_curve(y, z, pop, grid):
    """負二項 GLM(offset=log 人口)的預測每萬人店數。"""
    m = sm.GLM(y, sm.add_constant(z.reshape(-1, 1)),
               family=sm.families.NegativeBinomial(alpha=1.0),
               offset=np.log(pop)).fit()
    return np.exp(m.params[0] + m.params[1] * grid) * 1e4, m


def panel(ax, t, cnt_col, rate_col, color, title, note):
    z = t["demand_z"].to_numpy()
    pop = t["population"].to_numpy()
    y = t[cnt_col].to_numpy(dtype=float)
    rate = t[rate_col].to_numpy()

    ax.scatter(z, rate, s=6 + pop / 6000, color=color, alpha=0.38,
               edgecolor="white", linewidth=0.4, zorder=3)
    # 擬合線只畫到 z 的 2–98 百分位:指數連結函數在稀疏的高需求尾端外插會誇大
    lo, hi = np.percentile(z, [2, 98])
    grid = np.linspace(lo, hi, 200)
    curve, m = nb_rate_curve(y, z, pop, grid)
    ax.plot(grid, curve, color=color, lw=2.6, zorder=5)
    ax.axhline(np.median(rate), color="#aaa", lw=0.9, ls="--", zorder=1)
    ax.text(z.min(), np.median(rate), f"全國中位 {np.median(rate):.2f} ",
            va="bottom", ha="left", fontsize=8.5, color="#8a8a8a")
    ax.set_xlim(z.min() - 0.35, z.max() + 0.45)
    ax.set_ylim(-rate.max() * 0.04, rate.max() * 1.12)

    ax.set_title(title, fontsize=13.5, pad=10)
    ax.set_xlabel("鄉鎮 demand_score(人口加權,標準化)", fontsize=10)
    ax.set_ylabel(note, fontsize=10)
    ax.grid(axis="y", color="#eee", lw=0.8, zorder=0)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)
    return m


def main():
    apply_style()
    t = pd.read_csv(PROCESSED / "taxreg_town_validation.csv")
    s = pd.read_csv(PROCESSED / "taxreg_validation_stats.csv")
    st, fl = s.iloc[0], s.iloc[1]

    fig, axes = plt.subplots(1, 2, figsize=(14.0, 7.2))
    panel(axes[0], t, "n_stock", "stock_per_10k", TEAL,
          "stock:在營超商(2026-07 快照)", "每萬人在營超商家數")
    panel(axes[1], t, "n_flow", "flow_per_10k", SAND,
          "flow:民國 110–115 年新設且存活", "每萬人新設超商家數")

    for ax, r, verdict, vc in [
            (axes[0], st, "通過", TEAL),
            (axes[1], fl, "邊際通過", "#a08020")]:
        ax.text(0.035, 0.955,
                f"Spearman ρ = {r['spearman_rho']:+.3f}\n"
                f"NB-GLM β = {r['m1_beta_demand']:+.3f}(×"
                f"{np.exp(r['m1_beta_demand']):.2f} / SD)\n"
                f"LR χ² = {r['m1_lr_chi2']:.1f}, p = {r['m1_lr_p']:.3g}",
                transform=ax.transAxes, va="top", ha="left", fontsize=9.5,
                color=INK, linespacing=1.6,
                bbox=dict(boxstyle="round,pad=0.5", fc=BAND, ec="none"))
        ax.text(0.965, 0.955, verdict, transform=ax.transAxes, va="top",
                ha="right", fontsize=12, fontweight="bold", color=vc)

    lk = t[(t.COUNTYNAME == "新北市") & (t.TOWNNAME == "林口區")].iloc[0]
    axes[0].scatter([lk.demand_z], [lk.stock_per_10k], s=70, facecolor="none",
                    edgecolor="#c85a5a", linewidth=1.8, zorder=6)
    axes[0].annotate(
        f"林口區:需求全國第 2,\n每萬人超商 {lk.stock_per_10k:.1f} 家、"
        f"略高於中位\n(超商密度並不低 —— 蝦皮的缺口\n是相對於競爭通路,不是相對於零售總量)",
        xy=(lk.demand_z, lk.stock_per_10k),
        xytext=(lk.demand_z - 2.9, lk.stock_per_10k + 9.0),
        fontsize=9.8, color="#c85a5a", linespacing=1.6, ha="left",
        arrowprops=dict(arrowstyle="-|>", color="#c85a5a", lw=1.3,
                        connectionstyle="arc3,rad=-0.25"))

    fig.suptitle("外部效標驗證:自建 demand_score 對上財政部營業稅籍超商",
                 fontsize=16.5, fontweight="bold", y=0.975)
    fig.text(0.5, 0.928,
             "368 鄉鎮 · 在營稅籍超商 24,487 家(行業代號 4711xx)· 點面積正比於人口",
             ha="center", fontsize=10, color="#666")
    fig.text(0.5, 0.052,
             "負二項 GLM 以 log(人口) 為 offset,檢定的是「扣掉人口規模後 demand_score 是否仍有解釋力」;擬合線只畫至 z 的 2–98 百分位。\n"
             "stock 穩健通過;flow 僅邊際顯著,且一旦控制期初供給密度就掉到 p = 0.18 —— 故白地清單仍應讀成規範性建議,不是對業者行為的預測。\n"
             "註:稅籍檔無歇業日期,flow 實為「新設且存活」,存在存活者偏誤;鄉鎮尺度亦遠大於門市集水區。",
             ha="center", va="bottom", fontsize=9.4, color=INK, linespacing=1.9)
    fig.subplots_adjust(left=0.062, right=0.985, top=0.865, bottom=0.275,
                        wspace=0.20)
    out = OUT / "p1_external_validation.png"
    fig.savefig(out, dpi=200)
    print(f"[written] {out}")


if __name__ == "__main__":
    main()
