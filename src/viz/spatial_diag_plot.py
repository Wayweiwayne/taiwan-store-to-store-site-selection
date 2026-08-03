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


def forest_panel(ax) -> None:
    c = pd.read_csv(PROCESSED / "spatial_robust_coefs.csv")
    c = c.iloc[::-1].reset_index(drop=True)          # 由上往下對齊表格順序

    ys = np.arange(len(c)) * 1.0
    yt = ax.get_yaxis_transform()                    # x 為軸比例、y 為資料座標
    for y, r in zip(ys, c.itertuples()):
        for se, col, dy, lw, alpha in ((r.se_naive, MUTE, +0.17, 2.0, 1.0),
                                       (r.se_cluster, TEAL, -0.17, 2.6, 1.0)):
            lo, hi = r.beta - 1.96 * se, r.beta + 1.96 * se
            ax.plot([lo, hi], [y + dy] * 2, color=col, lw=lw, alpha=alpha,
                    solid_capstyle="round", zorder=3)
            ax.scatter([r.beta], [y + dy], s=34, color=col, zorder=4,
                       edgecolor="white", linewidth=0.8)
        ax.text(1.075, y, f"x{r.inflation:.2f}", transform=yt, fontsize=9.6,
                va="center", ha="right",
                color=INK if r.inflation > 1.5 else "#9a9a9a",
                fontweight="bold" if r.inflation > 1.5 else "normal")
        ax.text(1.235, y, f"{r.p_cluster:.1e}" if r.p_cluster < 1e-3
                else f"{r.p_cluster:.3f}", transform=yt, fontsize=9.6,
                va="center", ha="right",
                color=INK if r.p_cluster < 0.05 else "#b06060")

    ax.axvline(0, color="#c8c8c8", lw=1.1, ls=(0, (4, 3)), zorder=1)
    ax.set_yticks(ys)
    ax.set_yticklabels([f"{m}\n{k}" for m, k in zip(c["model"], c["coef"])],
                       fontsize=9.4, linespacing=1.5)
    ax.tick_params(axis="y", length=0, pad=6)
    ax.set_xlim(-0.22, 0.66)
    ax.set_ylim(ys[0] - 0.62, ys[-1] + 0.62)
    ax.set_xlabel("負二項 GLM 係數(95% CI)", fontsize=10.5)
    ax.set_title("放寬「村里彼此獨立」後,結論還在嗎?", fontsize=13.5,
                 pad=26, loc="left")
    ax.text(0.0, 1.012, "灰 = 樸素 SE;深藍 = 鄉鎮層 cluster-robust SE",
            transform=ax.transAxes, fontsize=9.6, color="#8a8a8a")
    ax.text(1.075, ys[-1] + 0.50, "SE 膨脹", transform=yt, fontsize=9.4,
            ha="right", color="#8a8a8a")
    ax.text(1.235, ys[-1] + 0.50, "穩健 p", transform=yt, fontsize=9.4,
            ha="right", color="#8a8a8a")
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)


def main() -> None:
    apply_style()
    fig, axes = plt.subplots(1, 2, figsize=(15.4, 7.0),
                             gridspec_kw={"width_ratios": [1.06, 1.0]})
    moran_panel(axes[0])
    forest_panel(axes[1])

    fig.suptitle("空間自相關診斷:白地連片是真的,標準誤低估也是真的",
                 fontsize=16.5, fontweight="bold", y=0.975)
    fig.text(0.5, 0.926,
             "村里級 7,708 個觀測 · KNN k=8 row-standardized 權重 · "
             "cluster 依 368 個鄉鎮",
             ha="center", fontsize=10, color="#666")
    fig.text(0.5, 0.038,
             "stock M1 的殘差仍有空間自相關(Moran's I = 0.154,p = 0.001),"
             "故樸素標準誤確實低估:改用 cluster-robust 後 SE 膨脹 2.2 倍。\n"
             "但即使如此,demand 對存量的效果仍以 z = 7.6 通過(p = 4.2e-14)"
             "—— 這一格是本專案最硬的結論,放寬獨立假設後依然成立。\n"
             "註:cluster-robust 下概似值不再是正確的概似,巢狀 LR 檢定失效,故此處報 Wald z 而非 LR 卡方。",
             ha="center", va="bottom", fontsize=9.4, color=INK, linespacing=1.95)

    fig.subplots_adjust(left=0.062, right=0.885, top=0.845, bottom=0.245,
                        wspace=0.30)
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / "p1_spatial_diagnostics.png"
    fig.savefig(p, dpi=200)
    print(f"[written] {p}")


if __name__ == "__main__":
    main()
