# -*- coding: utf-8 -*-
"""空間自相關診斷圖:白地是不是空間叢集的?樸素標準誤低估了多少?

左panel  Moran 散布圖(白地 A 人均服務不足):橫軸為標準化的白地分數、
         縱軸為其鄰居平均。斜率即 Moran's I。林口/龜山以珊瑚色標出,
         把「連片」這件事從肉眼印象變成可讀的統計量。
右panel  同一組村里級係數,樸素 SE 與鄉鎮層 cluster-robust SE 的 95% CI 對照。

輸入 data/processed/spatial_robust_coefs.csv(由 spatial_diagnostics.py 產生)。
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "pipeline"))

from config import PROCESSED                                    # noqa: E402
from spatial_diagnostics import K_MAIN, _panels, knn_weights    # noqa: E402
from style import GRID, INK, apply_style                        # noqa: E402

OUT = ROOT / "progress_reports" / "figures"
TEAL, CORAL, MUTE = "#3f7f8a", "#c85a5a", "#9aa5a8"
HILITE = ("林口區", "龜山區")


def moran_panel(ax) -> None:
    acc, _ = _panels()
    d = acc[acc["ws_percapita"].notna()].copy()
    town = pd.read_csv(PROCESSED / "taxreg_village_validation.csv",
                       dtype={"VILLCODE": str})[["VILLCODE", "TOWNNAME"]]
    d = d.merge(town, on="VILLCODE", how="left")

    W = knn_weights(d["lon"].to_numpy(), d["lat"].to_numpy(), K_MAIN)
    x = d["ws_percapita"].to_numpy(dtype=float)
    z = (x - x.mean()) / x.std()
    lag = W @ z
    I = float((z * lag).sum() / (z * z).sum())

    hi = d["TOWNNAME"].isin(HILITE).to_numpy()
    ax.axhline(0, color=GRID, lw=1, zorder=1)
    ax.axvline(0, color=GRID, lw=1, zorder=1)
    ax.scatter(z[~hi], lag[~hi], s=7, color=MUTE, alpha=0.30, linewidth=0,
               zorder=2, label=f"其他村里({(~hi).sum():,})")
    ax.scatter(z[hi], lag[hi], s=26, color=CORAL, alpha=0.92,
               edgecolor="white", linewidth=0.5, zorder=4,
               label=f"林口 / 龜山({hi.sum()})")

    xs = np.array([z.min(), z.max()])
    ax.plot(xs, I * xs, color=TEAL, lw=2.4, zorder=5)
    ax.text(0.975, 0.055, f"Moran's I = {I:.3f}\n(999 次排列,p = 0.001)",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=11.5,
            color=TEAL, fontweight="bold", linespacing=1.5)
    ax.text(0.975, 0.955, "高值被高值包圍\n(白地連片)", transform=ax.transAxes,
            ha="right", va="top", fontsize=9.2, color="#8a8a8a", linespacing=1.5)

    ax.set_xlabel("白地 A 人均服務不足(標準化)", fontsize=10.5)
    ax.set_ylabel(f"鄰近 {K_MAIN} 個村里的平均(空間落後項)", fontsize=10.5)
    ax.set_title("白地不是散點,是連片的", fontsize=13.5, pad=26, loc="left")
    ax.text(0.0, 1.012, "斜率即 Moran's I;正斜率代表高白地村里彼此相鄰",
            transform=ax.transAxes, fontsize=9.6, color="#8a8a8a")
    leg = ax.legend(loc="upper left", frameon=False, fontsize=9.4,
                    handletextpad=0.4, borderpad=0.2)
    for h in leg.legend_handles:
        h.set_alpha(1.0)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)


def moran_bars(ax) -> None:
    """五個變數的 Moran's I,鬚為 k=4/12 的敏感度區間。"""
    d = pd.read_csv(PROCESSED / "spatial_diagnostics.csv")
    main_k = d[d["k"] == K_MAIN].set_index("variable")
    sens = d[d["k"] != K_MAIN].groupby("variable")["I"].agg(["min", "max"])
    order = ["demand_score", "ws_percapita", "ws_absolute", "closed_per_10k",
             "resid_closure_m1"]
    y = np.arange(len(order))[::-1]
    for yi, key in zip(y, order):
        r, s = main_k.loc[key], sens.loc[key]
        c = CORAL if key == "resid_closure_m1" else TEAL
        ax.plot([s["min"], s["max"]], [yi, yi], color=c, lw=6, alpha=0.22,
                solid_capstyle="round", zorder=2)
        ax.plot([0, r["I"]], [yi, yi], color=c, lw=2.0, zorder=3)
        ax.scatter([r["I"]], [yi], s=78, color=c, zorder=5, edgecolor="white",
                   linewidth=1.2)
        ax.text(r["I"] + 0.028, yi, f"{r['I']:+.3f}", va="center", fontsize=9.8,
                color=c, fontweight="bold")
        ax.text(r["I"] + 0.028, yi - 0.34, f"n={int(r['n']):,}", va="center",
                fontsize=8.2, color="#9a9a9a")

    ax.set_yticks(y, [main_k.loc[k, "label"] for k in order], fontsize=9.8)
    ax.set_xlim(0, 0.86)
    ax.set_ylim(-0.75, len(order) - 0.35)
    ax.set_xlabel(f"Moran's I(KNN k={K_MAIN};淡帶為 k=4/12 區間)", fontsize=10.5)
    ax.set_title("哪些圖層是空間叢集的?", fontsize=13.5, pad=26, loc="left")
    ax.text(0.0, 1.012, "全部 999 次排列 p = 0.001;珊瑚色為模型殘差",
            transform=ax.transAxes, fontsize=9.6, color="#8a8a8a")
    ax.grid(axis="x", color="#f0f0f0", lw=0.8, zorder=0)
    ax.tick_params(axis="y", length=0)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)


def forest_panel(ax) -> None:
    r = pd.read_csv(PROCESSED / "spatial_robust_coefs.csv").iloc[0]
    rows = [("樸素 SE(假設村里獨立)", r.se_naive, MUTE, r.p_naive),
            ("cluster-robust(368 鄉鎮)", r.se_cluster, TEAL, r.p_cluster)]
    y = np.array([1.0, 0.0])
    for yi, (lab, se, col, p) in zip(y, rows):
        lo, hi = r.beta - 1.96 * se, r.beta + 1.96 * se
        ax.plot([lo, hi], [yi, yi], color=col, lw=3.4, solid_capstyle="round",
                zorder=3)
        ax.scatter([r.beta], [yi], s=88, color=col, zorder=4,
                   edgecolor="white", linewidth=1.2)
        ax.text(r.beta, yi + 0.16, lab, ha="center", va="bottom", fontsize=10,
                color=col, fontweight="bold")
        ax.text(r.beta, yi - 0.20, f"SE {se:.4f} · Wald p = {p:.1e}",
                ha="center", va="top", fontsize=9.4, color="#6a6a6a")

    lo_n, lo_c = r.beta - 1.96 * r.se_naive, r.beta - 1.96 * r.se_cluster
    ax.annotate("", xy=(lo_c, 0.50), xytext=(lo_n, 0.50),
                arrowprops=dict(arrowstyle="-|>", color="#8a8a8a", lw=1.2))
    ax.text((lo_n + lo_c) / 2, 0.545, f"SE 膨脹 {r.inflation:.2f}×",
            ha="center", va="bottom", fontsize=9.6, color="#6a6a6a")
    ax.set_yticks([])
    ax.set_xlim(0.148, 0.335)
    ax.set_ylim(-0.62, 1.58)
    ax.set_xlabel("closure M1 β_demand(負二項 GLM,95% CI)", fontsize=10.5)
    ax.set_title("放寬「村里彼此獨立」後,結論還在嗎?", fontsize=13.5,
                 pad=26, loc="left")
    ax.text(0.0, 1.012, f"點估計完全不變(β = {r.beta:+.4f}),只換共變異數估計",
            transform=ax.transAxes, fontsize=9.6, color="#8a8a8a")
    ax.grid(axis="x", color="#f0f0f0", lw=0.8, zorder=0)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)


def main() -> None:
    apply_style()
    fig, axes = plt.subplots(1, 3, figsize=(18.2, 7.0),
                             gridspec_kw={"width_ratios": [1.15, 1.0, 1.0]})
    moran_panel(axes[0])
    moran_bars(axes[1])
    forest_panel(axes[2])

    fig.suptitle("空間自相關診斷:白地連片是真的,標準誤低估也是真的",
                 fontsize=16.5, fontweight="bold", y=0.975)
    fig.text(0.5, 0.926,
             "村里級 7,708 個觀測 · KNN k=8 row-standardized 權重 · "
             "cluster 依 368 個鄉鎮",
             ha="center", fontsize=10, color="#666")
    fig.text(0.5, 0.038,
             "closure M1 的殘差仍有空間自相關(Moran's I = 0.154,p = 0.001),"
             "故樸素標準誤確實低估:改用 cluster-robust 後 SE 膨脹 2.2 倍,p 從 1.4e-47 退到 4.2e-14。\n"
             "但結論沒有翻盤 —— z = 7.6 仍遠超任何合理門檻。「demand_score 解釋得了業者歷來試過哪些村里」放寬獨立假設後依然成立。\n"
             "註:cluster-robust 下概似值不再是正確的概似,巢狀 LR 檢定失效,故此處報 Wald z 而非 LR 卡方;此處只修了推論,沒有改模型(SAR/CAR 會改變點估計本身)。",
             ha="center", va="bottom", fontsize=9.4, color=INK, linespacing=1.95)

    fig.subplots_adjust(left=0.052, right=0.988, top=0.845, bottom=0.245,
                        wspace=0.52)
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / "p1_spatial_diagnostics.png"
    fig.savefig(p, dpi=200)
    print(f"[written] {p}")


if __name__ == "__main__":
    main()
