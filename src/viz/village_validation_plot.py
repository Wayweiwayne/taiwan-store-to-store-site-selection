# -*- coding: utf-8 -*-
"""多重效標圖:同一個 demand_score,對上稅籍檔的三種問法。

稅籍檔拆成「營業中」與「非營業中」兩份後,可以問三個不同的問題,而三個答案
的強度差很多 —— 這正是判斷 demand_score 能拿去做什麼、不能做什麼的依據。

左 係數森林圖 —— stock(業者現在開在哪)、flow(近年新開在哪)、
   closure(業者歷來試過哪裡)三個效標的 β_demand,並把 closure 推到村里尺度。
右 歇業率 × 需求五分位 —— 反直覺的一格:需求越高的鄉鎮,歇業率反而越高。

輸出 progress_reports/figures/p1_village_validation.png。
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
from validate_taxreg import fit_nb  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from style import apply_style, INK  # noqa: E402

OUT = ROOT / "progress_reports" / "figures"
TEAL, SAND, CORAL = "#3f7f8a", "#c9a227", "#c85a5a"
MUTE, BAND = "#9aa5a8", "#e8eef0"


def _z(a: np.ndarray) -> np.ndarray:
    return (a - a.mean()) / a.std()


def coef(d, ycol, with_sat, k, groups=None):
    """第 k 個係數的 (β, 95% CI 下界, 上界)。k=1 為 demand、k=2 為期初飽和度。"""
    y = d[ycol].to_numpy(dtype=float)
    pop = d["population"].to_numpy(dtype=float)
    X = [_z(d["demand_score"].to_numpy())]
    if with_sat:
        X.append(_z(np.log1p(d["n_pre"].to_numpy() / pop * 1e4)))
    m = fit_nb(y, np.column_stack(X), np.log(pop), groups=groups)
    ci = m.conf_int()
    return m.params[k], ci[k][0], ci[k][1]


def forest(ax, town: pd.DataFrame, vil: pd.DataFrame):
    t_lab, v_lab = f"鄉鎮({len(town):,})", f"村里({len(vil):,})"
    groups = [                                        # 由上往下排
        ("stock  業者「現在」開在哪", TEAL, [
            ("β_demand", t_lab, TEAL, coef(town, "n_stock", False, 1)),
            ("β_demand", v_lab, TEAL, coef(vil, "n_stock", False, 1))]),
        ("flow  業者「近年新」開在哪(民國 110–115)", "#a08020", [
            ("β_demand  M1", t_lab, SAND, coef(town, "n_flow", False, 1)),
            ("β_demand  M1", v_lab, SAND, coef(vil, "n_flow", False, 1)),
            ("β_demand  M2 控制期初供給", t_lab, SAND,
             coef(town, "n_flow", True, 1)),
            ("β_demand  M2 控制期初供給", v_lab, SAND,
             coef(vil, "n_flow", True, 1)),
            ("β_期初供給密度  M2", v_lab, CORAL, coef(vil, "n_flow", True, 2))]),
        ("closure  業者「歷來試過」哪裡", CORAL, [
            ("β_demand", t_lab, CORAL, coef(town, "n_closed", False, 1)),
            ("β_demand", v_lab, CORAL, coef(vil, "n_closed", False, 1)),
            ("β_demand  cluster-robust", v_lab + " ×368 群", CORAL,
             coef(vil, "n_closed", False, 1,
                  groups=vil["VILLCODE"].str[:8].to_numpy()))]),
    ]
    ax.axvline(0, color=MUTE, lw=1.1, ls="--", zorder=1)
    yt = ax.get_yaxis_transform()
    y = 0.0
    for head, hc, rows in groups:
        y -= 1.05
        ax.text(-0.60, y, head, va="center", ha="left", fontsize=10.6,
                fontweight="bold", color=hc, transform=yt)
        for par, scale, c, (b, lo, hi) in rows:
            y -= 1.0
            sig = lo * hi > 0                          # CI 不跨 0
            ax.plot([lo, hi], [y, y], color=c, lw=2.2, solid_capstyle="round",
                    alpha=1.0 if sig else 0.42, zorder=3)
            ax.scatter([b], [y], s=62, color=c if sig else "white", zorder=4,
                       edgecolor=c, linewidth=1.8)
            ax.text(hi + 0.014, y, f"{b:+.3f}", va="center", fontsize=9.4,
                    color=INK if sig else MUTE,
                    fontweight="bold" if sig else "normal")
            ax.text(-0.585, y, par, va="center", ha="left", fontsize=9.5,
                    color=INK, transform=yt)
            ax.text(-0.175, y, scale, va="center", ha="left", fontsize=9.2,
                    color="#7b7b7b", transform=yt)

    ax.set_ylim(y - 0.8, 0.35)
    ax.set_xlim(-0.10, 0.50)
    ax.set_yticks([])
    ax.set_xlabel("負二項 GLM 係數(log 人口為 offset)± 95% CI", fontsize=10)
    ax.set_title("同一個 demand_score,三種問法 × 兩種尺度", fontsize=13.5,
                 pad=26, loc="left")
    ax.text(0.0, 1.012, "實心 = 95% CI 不跨 0;空心 = 無法拒絕虛無",
            transform=ax.transAxes, fontsize=9.2, color="#7b7b7b", va="bottom")
    ax.grid(axis="x", color="#f0f0f0", lw=0.8, zorder=0)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)


def churn(ax, town: pd.DataFrame):
    """歇業率(已歇業 ÷ 歷來登記)× 需求五分位。每格加總後相除,不取村里率平均。"""
    d = town[town["n_ever"] > 0].copy()
    d["q"] = pd.qcut(d["demand_z"], 5, labels=False)
    g = d.groupby("q").agg(n=("TOWNNAME", "size"), closed=("n_closed", "sum"),
                           ever=("n_ever", "sum"), stock=("n_stock", "sum"),
                           pop=("population", "sum"))
    rate = (g["closed"] / g["ever"]).to_numpy()
    x = np.arange(5)

    ax.bar(x, rate, width=0.60, color=CORAL, alpha=0.82, zorder=3)
    for xi, r, n, ev in zip(x, rate, g["n"], g["ever"]):
        ax.text(xi, r + 0.011, f"{r:.3f}", ha="center", fontsize=10.4,
                fontweight="bold", color=CORAL)
        ax.text(xi, 0.016, f"{n} 鄉鎮\n歷來 {ev:,.0f} 家", ha="center",
                va="bottom", fontsize=8.2, color="white", linespacing=1.5)
    med = d["n_closed"].sum() / d["n_ever"].sum()
    ax.axhline(med, color="#8a8a8a", lw=1.1, ls="--", zorder=4)
    ax.text(4.80, med, f"全國 {med:.3f}", va="bottom", ha="right", fontsize=9,
            color="#8a8a8a")

    m = sm.GLM(np.column_stack([d["n_closed"], d["n_ever"] - d["n_closed"]]),
               sm.add_constant(d["demand_z"].to_numpy().reshape(-1, 1)),
               family=sm.families.Binomial()).fit()
    ax.text(0.035, 0.955,
            f"二項 GLM(logit)β = {m.params[1]:+.4f}\n"
            f"OR = {np.exp(m.params[1]):.3f} / SD,p = {m.pvalues[1]:.2e}",
            transform=ax.transAxes, va="top", ha="left", fontsize=9.5,
            color=INK, linespacing=1.6,
            bbox=dict(boxstyle="round,pad=0.5", fc=BAND, ec="none"))

    ax.set_xticks(x, ["Q1\n最低", "Q2", "Q3", "Q4", "Q5\n最高"], fontsize=9.8)
    ax.set_xlim(-0.62, 4.85)
    ax.set_ylim(0, max(rate) * 1.26)
    ax.set_xlabel("鄉鎮 demand_score 五分位  →", fontsize=10)
    ax.set_ylabel("歇業率(已歇業 ÷ 歷來登記)", fontsize=10)
    ax.set_title("需求越高,歇業率也越高", fontsize=13.5, pad=26, loc="left")
    ax.text(0.0, 1.012,
            "高需求地區不是「開了比較容易活」,而是「開得多、也收得多」",
            transform=ax.transAxes, fontsize=9.2, color="#7b7b7b", va="bottom")
    ax.grid(axis="y", color="#f0f0f0", lw=0.8, zorder=0)
    ax.tick_params(axis="x", length=0)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)


def main():
    apply_style()
    town = pd.read_csv(PROCESSED / "taxreg_town_validation.csv")
    vil = pd.read_csv(PROCESSED / "taxreg_village_validation.csv",
                      dtype={"VILLCODE": str})

    fig, axes = plt.subplots(1, 2, figsize=(15.8, 7.6),
                             gridspec_kw={"width_ratios": [1.22, 1.0]})
    forest(axes[0], town, vil)
    churn(axes[1], town)

    lk = town[(town.COUNTYNAME == "新北市") & (town.TOWNNAME == "林口區")].iloc[0]
    fig.suptitle("三種效標 × 兩種尺度:流量效標的判定隨分析單元翻轉,但實質解讀不變",
                 fontsize=16.0, fontweight="bold", y=0.975, x=0.5)
    fig.text(0.5, 0.926,
             "368 鄉鎮 / 7,708 村里 · 在營稅籍超商 24,488 家(24,330 家經 TGOS 定位)· "
             "歷來已歇業 22,747 家(22,437 家經 TGOS 定位)",
             ha="center", fontsize=10, color="#666")
    fig.text(0.5, 0.045,
             "stock 與 closure 在兩個尺度都穩健為正。flow 的 β_demand 在鄉鎮尺度控制期初供給後 95% CI 跨 0(β = +0.084、p = 0.177),"
             "同一設定推到村里尺度(368 → 7,708 個單元)後不再跨 0(β = +0.036、p = 0.046);判定的翻轉來自檢定力而非尺度效應。\n"
             "但實質解讀不變:同一式中期初供給密度的係數為 +0.276,是需求係數的 7.7 倍,僅取期初已有店的 4,955 村里亦然(+0.043 對 +0.423)。\n"
             "右圖是反直覺但可複製的一格:歇業率隨需求單調上升(0.361 → 0.494)。這說明 demand_score 抓到的是「零售活動強度」,"
             "不是「存活機率」—— 它能告訴你哪裡值得試,不能告訴你試了會不會活。\n"
             f"註:林口區是少數兩者背離的鄉鎮 —— 需求全國第 2,歇業率 {lk.closure_rate:.3f}(全國第 27 百分位),"
             "屬「開了就活得下來」的市場;稅籍檔無歇業日期,故歇業率為歷年累積、無法切期別。",
             ha="center", va="bottom", fontsize=9.4, color=INK, linespacing=1.95)
    fig.subplots_adjust(left=0.305, right=0.978, top=0.845, bottom=0.245,
                        wspace=0.30)
    out = OUT / "p1_village_validation.png"
    fig.savefig(out, dpi=200)
    print(f"[written] {out}")


if __name__ == "__main__":
    main()
