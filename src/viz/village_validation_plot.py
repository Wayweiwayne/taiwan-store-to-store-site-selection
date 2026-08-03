# -*- coding: utf-8 -*-
"""村里級外部驗證圖:把鄉鎮級的同一組檢定推到分析的原生尺度後,結論怎麼變。

鄉鎮級(368 個)最容易被質疑的是尺度不匹配——鄉鎮遠大於門市 15 分鐘集水區,
flow 的「未拒絕虛無」可能只是空間異質性被平均掉。本圖把同一組模型在 7,708 個
村里(與白地分析完全相同的單元)重跑,讓那條退路消失。

左 係數森林圖 —— stock 在兩個尺度都穩健為正;flow 在兩個尺度都貼著 0。
右 五分位熱區 —— 新設門市跟著**期初供給密度**走,不跟著需求走。

右圖是左圖 β_飽和 那一格的白話版:同一列(供給密度固定)由左往右看,新設密度沒有
系統性上升;同一欄由下往上看則明顯變濃。
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from config import PROCESSED, ROOT  # noqa: E402
from validate_taxreg import fit_nb  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from style import apply_style, INK  # noqa: E402

OUT = ROOT / "progress_reports" / "figures"
TEAL, SAND, CORAL = "#3f7f8a", "#c9a227", "#c85a5a"
MUTE = "#9aa5a8"


def _z(a: np.ndarray) -> np.ndarray:
    return (a - a.mean()) / a.std()


def coef(d: pd.DataFrame, ycol: str, with_sat: bool, k: int):
    """回傳第 k 個係數的 (β, 95% CI 下界, 上界)。k=1 為 demand、k=2 為飽和。"""
    y = d[ycol].to_numpy(dtype=float)
    pop = d["population"].to_numpy(dtype=float)
    X = [_z(d["demand_score"].to_numpy())]
    if with_sat:
        X.append(_z(np.log1p(d["n_pre"].to_numpy() / pop * 1e4)))
    m = fit_nb(y, np.column_stack(X), np.log(pop))
    ci = m.conf_int()
    return m.params[k], ci[k][0], ci[k][1]


def forest(ax, town: pd.DataFrame, vil: pd.DataFrame):
    pre = vil[vil["n_pre"] > 0]
    v_lab, t_lab = f"村里({len(vil):,})", f"鄉鎮({len(town):,})"
    groups = [                                        # 由上往下排
        ("M1  存量 stock ~ demand", TEAL, [
            ("β_demand", t_lab, TEAL, coef(town, "n_stock", False, 1)),
            ("β_demand", v_lab, TEAL, coef(vil, "n_stock", False, 1))]),
        ("M1  流量 flow ~ demand", "#a08020", [
            ("β_demand", t_lab, SAND, coef(town, "n_flow", False, 1)),
            ("β_demand", v_lab, SAND, coef(vil, "n_flow", False, 1))]),
        ("M2  流量 flow ~ demand + 期初供給密度", CORAL, [
            ("β_demand", v_lab, SAND, coef(vil, "n_flow", True, 1)),
            ("β_期初供給密度", v_lab, CORAL, coef(vil, "n_flow", True, 2)),
            ("β_demand", f"期初已有店({len(pre):,})", SAND,
             coef(pre, "n_flow", True, 1)),
            ("β_期初供給密度", f"期初已有店({len(pre):,})", CORAL,
             coef(pre, "n_flow", True, 2))]),
    ]
    ax.axvline(0, color=MUTE, lw=1.1, ls="--", zorder=1)
    yt = ax.get_yaxis_transform()
    y = 0.0
    for head, hc, rows in groups:
        y -= 1.05
        ax.text(-0.62, y, head, va="center", ha="left", fontsize=10.6,
                fontweight="bold", color=hc, transform=yt)
        for par, scale, c, (b, lo, hi) in rows:
            y -= 1.0
            sig = lo * hi > 0                          # CI 不跨 0
            ax.plot([lo, hi], [y, y], color=c, lw=2.2, solid_capstyle="round",
                    alpha=1.0 if sig else 0.45, zorder=3)
            ax.scatter([b], [y], s=62, color=c if sig else "white", zorder=4,
                       edgecolor=c, linewidth=1.8)
            ax.text(hi + 0.022, y, f"{b:+.3f}", va="center", fontsize=9.4,
                    color=INK if sig else MUTE,
                    fontweight="bold" if sig else "normal")
            ax.text(-0.585, y, par, va="center", ha="left", fontsize=9.6,
                    color=INK, transform=yt)
            ax.text(-0.285, y, scale, va="center", ha="left", fontsize=9.4,
                    color="#7b7b7b", transform=yt)

    ax.set_ylim(y - 0.8, 0.35)
    ax.set_xlim(-0.30, 0.72)
    ax.set_yticks([])
    ax.set_xlabel("負二項 GLM 係數(log 人口為 offset)± 95% CI", fontsize=10)
    ax.set_title("同一組檢定,兩個空間尺度", fontsize=13.5, pad=26, loc="left")
    ax.text(0.0, 1.012, "實心 = 95% CI 不跨 0;空心 = 無法拒絕虛無",
            transform=ax.transAxes, fontsize=9.2, color="#7b7b7b", va="bottom")
    ax.grid(axis="x", color="#f0f0f0", lw=0.8, zorder=0)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)


def heat(ax, vil: pd.DataFrame):
    """5×5 每萬人新設店數:欄=需求五分位,列=期初供給密度(無店 + 正值四分位)。"""
    d = vil.copy()
    d["dq"] = pd.qcut(d["demand_score"], 5, labels=False)
    pre_rate = d["n_pre"] / d["population"] * 1e4
    has = d["n_pre"] > 0
    d["sq"] = 0
    d.loc[has, "sq"] = pd.qcut(pre_rate[has], 4, labels=False) + 1

    # 每格用「加總後相除」而非「平均每村的率」:後者會被小人口村里的極端率主導
    g = d.groupby(["sq", "dq"])[["n_flow", "population"]].sum()
    M = (g["n_flow"] / g["population"] * 1e4).unstack().to_numpy()
    N = d.groupby(["sq", "dq"]).size().unstack().to_numpy()

    im = ax.imshow(M, origin="lower", cmap="YlGnBu", aspect="auto",
                   vmin=0, vmax=np.nanmax(M))
    hi = np.nanmax(M) * 0.55
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            ax.text(j, i + 0.13, f"{M[i, j]:.2f}", ha="center", va="center",
                    fontsize=10.6, fontweight="bold",
                    color="white" if M[i, j] > hi else INK)
            ax.text(j, i - 0.24, f"n={N[i, j]:,}", ha="center", va="center",
                    fontsize=7.6, color="white" if M[i, j] > hi else "#7b7b7b")

    ax.set_xticks(range(5), ["Q1\n最低", "Q2", "Q3", "Q4", "Q5\n最高"], fontsize=9.5)
    ax.set_yticks(range(5), ["期初無店", "有店 Q1\n最稀", "有店 Q2",
                             "有店 Q3", "有店 Q4\n最密"], fontsize=9.5)
    ax.set_xlabel("村里 demand_score 五分位  →", fontsize=10)
    ax.set_ylabel("期初(民國 110 年前)每萬人超商密度  →", fontsize=10)
    ax.set_title("每萬人新設超商家數(民國 110–115)", fontsize=13.5, pad=26,
                 loc="left")
    ax.text(0.0, 1.012,
            "同一欄由下往上(既有供給↑)明顯變濃;同一列由左往右(需求↑)沒有系統性變化",
            transform=ax.transAxes, fontsize=9.2, color="#7b7b7b", va="bottom")
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    cb = ax.figure.colorbar(im, ax=ax, fraction=0.043, pad=0.025)
    cb.outline.set_visible(False)
    cb.ax.tick_params(labelsize=8.5, length=0)


def main():
    apply_style()
    town = pd.read_csv(PROCESSED / "taxreg_town_validation.csv")
    vil = pd.read_csv(PROCESSED / "taxreg_village_validation.csv",
                      dtype={"VILLCODE": str})

    fig, axes = plt.subplots(1, 2, figsize=(15.6, 7.6),
                             gridspec_kw={"width_ratios": [1.16, 1.0]})
    forest(axes[0], town, vil)
    heat(axes[1], vil)

    fig.suptitle("外部效標驗證推進到村里尺度:需求解釋存量,供給密度解釋流量",
                 fontsize=16.5, fontweight="bold", y=0.975, x=0.5)
    fig.text(0.5, 0.926,
             f"稅籍超商 22,439 家經 TGOS 定位(98.6%)· {len(vil):,} 個村里"
             "(納入需求且人口>0)· 與白地分析同一空間單元",
             ha="center", fontsize=10, color="#666")
    fig.text(0.5, 0.045,
             "尺度從 368 鄉鎮細到 7,708 村里後,stock 的效果不減反增(LR χ² 32.6 → 210.0),"
             "flow 則在兩個尺度都無法拒絕虛無 ——「鄉鎮太粗」不再是 flow 虛無結果的解釋。\n"
             "M2 顯示新設門市跟著既有供給密度走(β 穩健為正);β_demand 的負號則不穩健"
             "(限縮到期初已有店的村里即掉到 p = 0.11),故僅能說「不跟著需求走」,不能說「避開高需求」。\n"
             "註:稅籍檔無歇業日期,flow 實為「新設且存活」,存在存活者偏誤;期初供給密度以民國 110 年前的存量計算,避免用當期存量造成內生性。",
             ha="center", va="bottom", fontsize=9.4, color=INK, linespacing=1.95)
    fig.subplots_adjust(left=0.215, right=0.975, top=0.845, bottom=0.245,
                        wspace=0.46)
    out = OUT / "p1_village_validation.png"
    fig.savefig(out, dpi=200)
    print(f"[written] {out}")


if __name__ == "__main__":
    main()
