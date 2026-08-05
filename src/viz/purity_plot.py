# -*- coding: utf-8 -*-
"""效標純度檢定圖:外部效標裡的「便利商店」有 43% 不是連鎖超商,結論還站得住嗎?

左上 組成 —— 稅籍 4711xx 的品牌拆解,說明問題從何而來。
右上 係數 —— 四個效標 × 連鎖/獨立兩子集的 β_demand 與 95% CI,一眼看出分歧點。
左下 stock —— 兩個子集都成立,連鎖略弱但顯著;效標主結論不是被獨立店撐起來的。
右下 flow  —— 連鎖子集完全平的,獨立子集才有斜率。總體 flow 的邊際顯著是後者貢獻的。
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
from style import INK, apply_style  # noqa: E402

OUT = ROOT / "progress_reports" / "figures"
CHAIN_C, INDEP_C = "#3f7f8a", "#c9a227"
BAND = "#e8eef0"
BRAND_C = {"統一超商": "#2f6570", "全家": "#57919b", "萊爾富": "#8bb6bc",
           "OK": "#bcd4d8", "其他連鎖": "#e3dcc6", "獨立/其他": "#c9a227"}
FOUR = ["統一超商", "全家", "萊爾富", "OK"]
CRIT = [("stock:在營", "stock\n在營家數"),
        ("flow:民國 110+ 新設且存活", "flow\n近年新設且存活"),
        ("closure:歷來已歇業", "closure\n歷來已歇業家數"),
        ("closure_rate:歷來歇業/歷來登記", "closure rate\n歇業 / 歷來登記")]


def panel_composition(ax, comp):
    """堆疊條:兩個稅籍檔的品牌組成。"""
    cols = ["營業中", "非營業中(已歇業/註銷)"]
    labels = ["在營 24,488 家", "已歇業 22,747 家"]
    for i, (c, lab) in enumerate(zip(cols, labels)):
        tot, left = comp[c].sum(), 0.0
        for b in comp.index:
            w = comp.loc[b, c] / tot
            ax.barh(i, w, left=left, height=0.52, color=BRAND_C[b],
                    edgecolor="white", linewidth=1.1, zorder=3)
            if w > 0.045:
                ax.text(left + w / 2, i, f"{w:.0%}", ha="center", va="center",
                        fontsize=9, color="white" if b != "其他連鎖" else "#8a8a7a",
                        fontweight="bold", zorder=4)
            left += w
        # 分界線畫在「四大連鎖」之後,與下方分析的子集定義一致
        # (福客多/美廉社雖是連鎖但非店到店通路,分析時併入「獨立/其他」)
        chain = comp.loc[FOUR, c].sum() / tot
        ax.plot([chain, chain], [i - 0.42, i + 0.42], color=INK, lw=2.2, zorder=5)
        ax.text(chain, i + 0.44, f"四大連鎖 {chain:.1%}", ha="center",
                va="bottom", fontsize=9.5, color=INK, fontweight="bold")
    ax.set_yticks([0, 1], labels, fontsize=11)
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.62, 1.72)
    ax.invert_yaxis()
    ax.set_xticks(np.arange(0, 1.01, 0.25), ["0", "25%", "50%", "75%", "100%"],
                  fontsize=9)
    ax.set_title("A  外部效標的組成:行業代號 4711xx 有將近一半不是連鎖超商",
                 fontsize=12.5, pad=12, loc="left")
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.tick_params(length=0)
    handles = [plt.Rectangle((0, 0), 1, 1, fc=BRAND_C[b]) for b in comp.index]
    ax.legend(handles, list(comp.index), ncol=6, fontsize=8.8, frameon=False,
              loc="lower center", bbox_to_anchor=(0.5, -0.30),
              columnspacing=1.1, handlelength=1.1, handleheight=0.9)


def panel_coefs(ax, st):
    """森林圖:β_demand ± 1.96 SE。"""
    for j, (crit, lab) in enumerate(CRIT):
        for k, (grp, col) in enumerate([("連鎖", CHAIN_C), ("獨立/其他", INDEP_C)]):
            r = st[(st["crit"] == crit) & (st["subset"] == grp)].iloc[0]
            y = j + (0.17 if k == 0 else -0.17)
            b, se = r["m1_beta_demand"], r["m1_se_demand"]
            ax.plot([b - 1.96 * se, b + 1.96 * se], [y, y], color=col, lw=2.2,
                    solid_capstyle="round", zorder=3)
            sig = r["m1_lr_p"] < 0.05
            ax.scatter([b], [y], s=62, color=col if sig else "white",
                       edgecolor=col, linewidth=1.8, zorder=4)
            ax.text(b + 1.96 * se + 0.022, y, f"p = {r['m1_lr_p']:.3g}",
                    va="center", fontsize=8.6,
                    color=col if sig else "#9a9a9a")
    ax.axvline(0, color="#999", lw=1.0, ls="--", zorder=1)
    ax.set_yticks(range(len(CRIT)), [l for _, l in CRIT], fontsize=9.8)
    ax.invert_yaxis()
    ax.set_xlabel("β_demand:每 +1 SD 需求分數的對數倍率(95% CI)", fontsize=10)
    ax.set_xlim(-0.12, 0.63)
    ax.grid(axis="x", color="#eee", lw=0.8, zorder=0)
    ax.set_title("B  拆開之後:三個效標一致,flow 分岔", fontsize=12.5,
                 pad=12, loc="left")
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.scatter([], [], s=62, color=CHAIN_C, label="連鎖(7-11・全家・萊爾富・OK)")
    ax.scatter([], [], s=62, color=INDEP_C, label="獨立/其他")
    ax.scatter([], [], s=62, facecolor="white", edgecolor="#9a9a9a",
               linewidth=1.8, label="空心 = 未達 p<0.05")
    ax.legend(fontsize=8.8, frameon=False, loc="lower right", ncol=1,
              handletextpad=0.4)


def _curve(ax, z, y, pop, grid, color, label):
    """與 validate_taxreg.py 的 M1 同型:NB-GLM + log(人口) offset。"""
    m = sm.GLM(y, sm.add_constant(z.reshape(-1, 1)),
               family=sm.families.NegativeBinomial(alpha=1.0),
               offset=np.log(pop)).fit()
    ax.plot(grid, np.exp(m.params[0] + m.params[1] * grid) * 1e4, color=color,
            lw=2.8, zorder=5, label=label)


def panel_scatter(ax, t, col, title, ylab, note):
    z, pop = t["demand_z"].to_numpy(), t["population"].to_numpy()
    lo, hi = np.percentile(z, [2, 98])
    grid = np.linspace(lo, hi, 200)
    top = 0
    for grp, color in [("連鎖", CHAIN_C), ("獨立", INDEP_C)]:
        y = t[f"{col}_{grp}"].to_numpy(dtype=float)
        rate = y / pop * 1e4
        top = max(top, np.percentile(rate, 99))
        ax.scatter(z, rate, s=5 + pop / 9000, color=color, alpha=0.30,
                   edgecolor="white", linewidth=0.3, zorder=3)
        _curve(ax, z, y, pop, grid, color, grp)
    ax.set_ylim(-top * 0.05, top * 1.20)
    ax.set_xlim(z.min() - 0.3, z.max() + 0.35)
    ax.set_title(title, fontsize=12.5, pad=12, loc="left")
    ax.set_xlabel("鄉鎮 demand_score(人口加權,標準化)", fontsize=10)
    ax.set_ylabel(ylab, fontsize=10)
    ax.grid(axis="y", color="#eee", lw=0.8, zorder=0)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.text(0.035, 0.955, note, transform=ax.transAxes, va="top", ha="left",
            fontsize=9.3, color=INK, linespacing=1.6,
            bbox=dict(boxstyle="round,pad=0.5", fc=BAND, ec="none"))


def main():
    apply_style()
    comp = pd.read_csv(PROCESSED / "taxreg_brand_composition.csv", index_col=0)
    t = pd.read_csv(PROCESSED / "taxreg_purity_town.csv")
    st = pd.read_csv(PROCESSED / "taxreg_purity_stats.csv")
    st["crit"] = st["criterion"].str.replace(r"^\[.*?\]\s*", "", regex=True)

    def g(crit, subset, field):
        return st[(st["crit"] == crit) & (st["subset"] == subset)].iloc[0][field]

    fig, axes = plt.subplots(2, 2, figsize=(14.6, 11.4))
    panel_composition(axes[0, 0], comp)
    panel_coefs(axes[0, 1], st)

    sc = "stock:在營"
    panel_scatter(
        axes[1, 0], t, "stock", "C  stock:兩個子集都成立", "每萬人在營家數",
        f"連鎖  ρ = {g(sc, '連鎖', 'spearman_rho'):+.3f}、"
        f"β = {g(sc, '連鎖', 'm1_beta_demand'):+.3f}"
        f"(p = {g(sc, '連鎖', 'm1_lr_p'):.3g})\n"
        f"獨立  ρ = {g(sc, '獨立/其他', 'spearman_rho'):+.3f}、"
        f"β = {g(sc, '獨立/其他', 'm1_beta_demand'):+.3f}"
        f"(p = {g(sc, '獨立/其他', 'm1_lr_p'):.3g})\n"
        "→ 效標不是被獨立店撐起來的")
    fc = "flow:民國 110+ 新設且存活"
    panel_scatter(
        axes[1, 1], t, "flow", "D  flow:只有獨立店有斜率", "每萬人新設家數",
        f"連鎖  ρ = {g(fc, '連鎖', 'spearman_rho'):+.3f}、"
        f"β = {g(fc, '連鎖', 'm1_beta_demand'):+.3f}"
        f"(p = {g(fc, '連鎖', 'm1_lr_p'):.3g})← 不顯著\n"
        f"獨立  ρ = {g(fc, '獨立/其他', 'spearman_rho'):+.3f}、"
        f"β = {g(fc, '獨立/其他', 'm1_beta_demand'):+.3f}"
        f"(p = {g(fc, '獨立/其他', 'm1_lr_p'):.3g})\n"
        "→ 總體 flow 的邊際顯著由獨立店貢獻")
    for ax in axes[1]:
        ax.legend(fontsize=9, frameon=False, loc="upper right",
                  title="NB-GLM 擬合", title_fontsize=9)

    fig.suptitle("效標純度檢定:把稅籍超商拆成「連鎖」與「獨立」再問一次",
                 fontsize=17, fontweight="bold", y=0.980)
    fig.text(0.5, 0.943,
             "368 鄉鎮 · 財政部營業稅籍 4711xx · 連鎖以營業人名稱辨識"
             "(OK 超商登記主體已由「來來超商」更名為「富達零售」,兩者都算)",
             ha="center", fontsize=10, color="#666")
    fig.text(0.5, 0.020,
             "為什麼要做這件事:蝦皮店到店依附的是連鎖通路,若效標的解釋力主要來自巷口獨立商行,效標就與待驗證的對象不對盤。\n"
             "結論:stock 與 closure 在兩個子集都成立,原結論不受影響;但 flow 在連鎖子集完全不顯著(ρ=+0.08, p=0.47)——"
             "近年連鎖展店的落點與本模型的需求分數無關。\n"
             "這與「連鎖網路已近飽和、新店多為既有商圈內的補點與換約」相符,也再次說明白地清單是規範性建議,不是對業者行為的預測。",
             ha="center", va="bottom", fontsize=9.4, color=INK, linespacing=1.9)
    fig.subplots_adjust(left=0.075, right=0.985, top=0.905, bottom=0.135,
                        wspace=0.22, hspace=0.42)
    out = OUT / "p1_criterion_purity.png"
    fig.savefig(out, dpi=200)
    print(f"[written] {out}")


if __name__ == "__main__":
    main()
