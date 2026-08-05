# -*- coding: utf-8 -*-
"""展店年代結構圖:產業還在擴張,還是已經在原地汰換?

左  歷年進場登記數(連鎖 vs 獨立)—— 兩檔相加是完整的世代表,不受存活者偏誤影響。
中  同世代存活率 —— 越晚進場曝險越短,故只能**同世代橫向比**:連鎖穩定約 2 倍於獨立。
右  品牌別的「歷來進場 → 現存」啞鈴圖 —— OK 只剩 18.5%,與 §1a 的更名線索互相印證。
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
from style import INK, apply_style  # noqa: E402

OUT = ROOT / "progress_reports" / "figures"
CHAIN_C, INDEP_C = "#3f7f8a", "#c9a227"
BAND = "#e8eef0"
BRAND_C = {"統一超商": "#2f6570", "全家": "#57919b", "萊爾富": "#8bb6bc",
           "OK": "#c85a5a", "其他連鎖": "#b9b09a", "獨立/其他": "#c9a227"}


def _roc_axis(ax, d):
    ax.set_xlim(d["roc_year"].min() - 1, d["roc_year"].max() + 1)
    ticks = list(range(80, 116, 5))
    ax.set_xticks(ticks, [f"{y}\n({y + 1911})" for y in ticks], fontsize=8.6)
    ax.set_xlabel("稅籍登記設立年(民國 / 西元)", fontsize=10)
    ax.grid(axis="y", color="#eee", lw=0.8, zorder=0)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)


def panel_entry(ax, d):
    full = d[~d["partial_year"]]
    ax.axvspan(108.5, 114.5, color=BAND, zorder=1)
    ax.text(111.5, 60, "近 6 年", ha="center", fontsize=8.6, color="#8a8a8a",
            zorder=6)
    for col, c, lab in [("n_entry_chain", CHAIN_C, "連鎖(7-11・全家・萊爾富・OK)"),
                        ("n_entry_indep", INDEP_C, "獨立/其他")]:
        ax.fill_between(full["roc_year"], full[col], color=c, alpha=0.16, zorder=2)
        ax.plot(full["roc_year"], full[col], color=c, lw=2.4, zorder=4, label=lab)
    part = d[d["partial_year"]]
    ax.scatter(part["roc_year"], part["n_entry_chain"], s=34, facecolor="white",
               edgecolor=CHAIN_C, linewidth=1.6, zorder=5)
    ax.scatter(part["roc_year"], part["n_entry_indep"], s=34, facecolor="white",
               edgecolor=INDEP_C, linewidth=1.6, zorder=5)
    ax.annotate("115 年為快照當年,\n未滿一年(空心)",
                xy=(114.85, part["n_entry_indep"].iat[0] + 40),
                xytext=(114.35, 1190),
                fontsize=8.6, color="#8a8a8a", ha="right", linespacing=1.5,
                arrowprops=dict(arrowstyle="-", color="#bbb", lw=1.0))
    # 分母 13,480 = 現存連鎖登記總數,含設立年早於民國 80 的 93 筆,故不在本 CSV 的
    # 年份窗內;數字與 store_vintage.py 的輸出一致(用窗內 13,387 會得到 31.1%)。
    rec = d[d["roc_year"].between(109, 114)]
    ax.text(0.975, 0.965,
            f"民國 109–114 年:連鎖平均每年進場 "
            f"{rec['n_entry_chain'].mean():.0f} 家\n"
            f"這些世代至今仍在營 {rec['n_alive_chain'].sum():,} 家,"
            f"佔現存連鎖 13,480 家的 30.9%",
            transform=ax.transAxes, va="top", ha="right", fontsize=9.3,
            color=INK, linespacing=1.6,
            bbox=dict(boxstyle="round,pad=0.5", fc=BAND, ec="none"), zorder=6)
    ax.set_ylim(0, 1750)
    ax.set_yticks(range(0, 1501, 250))
    ax.set_ylabel("該年新登記家數", fontsize=10)
    ax.set_title("A  歷年進場登記數", fontsize=12.5, pad=10, loc="left")
    _roc_axis(ax, d)
    ax.legend(fontsize=8.8, frameon=False, loc="upper left",
              bbox_to_anchor=(0, 0.86))


def panel_survival(ax, d):
    full = d[(~d["partial_year"]) & (d["roc_year"] <= 114)]
    for col, c, lab in [("survival_chain", CHAIN_C, "連鎖"),
                        ("survival_indep", INDEP_C, "獨立/其他")]:
        ax.plot(full["roc_year"], full[col], color=c, lw=2.4, zorder=4, label=lab)
        ax.scatter(full["roc_year"], full[col], s=13, color=c, zorder=5)
    ax.fill_between(full["roc_year"], full["survival_indep"],
                    full["survival_chain"], color=CHAIN_C, alpha=0.10, zorder=2)
    # 與 store_vintage.py 一致:民國 85–112(80–84 每年進場僅數十家、比值不穩;
    # 113 以後兩邊都還沒開始明顯汰換)。
    sub = full[full["roc_year"].between(85, 112)]
    rat = sub["survival_chain"] / sub["survival_indep"]
    ax.text(0.035, 0.955,
            f"同世代存活率  連鎖 / 獨立\n民國 85–112 中位 {rat.median():.2f} 倍"
            f"({len(rat)} 個世代中 {(rat > 1).sum()} 個連鎖較高)",
            transform=ax.transAxes, va="top", ha="left", fontsize=9.3,
            color=INK, linespacing=1.6,
            bbox=dict(boxstyle="round,pad=0.5", fc=BAND, ec="none"))
    ax.annotate("右側必然偏高:\n晚近世代曝險時間短,\n只能同世代橫向比",
                xy=(112.5, 0.90), xytext=(101, 0.965), fontsize=8.6,
                color="#8a8a8a", linespacing=1.5, ha="center",
                arrowprops=dict(arrowstyle="-|>", color="#bbb", lw=1.0,
                                connectionstyle="arc3,rad=-0.2"))
    ax.set_ylim(0, 1.06)
    ax.set_yticks(np.arange(0, 1.01, 0.25),
                  ["0", "25%", "50%", "75%", "100%"], fontsize=9)
    ax.set_ylabel("該世代至今仍在營的比率", fontsize=10)
    ax.set_title("B  同世代存活率", fontsize=12.5, pad=10, loc="left")
    _roc_axis(ax, d)
    ax.legend(fontsize=8.8, frameon=False, loc="lower right")


def panel_brand(ax, b):
    b = b.sort_values("n_entry")
    y = np.arange(len(b))
    for i, (name, r) in enumerate(b.iterrows()):
        c = BRAND_C.get(name, "#999")
        ax.plot([r["n_alive"], r["n_entry"]], [i, i], color=c, lw=2.0,
                alpha=0.45, zorder=2, solid_capstyle="round")
        ax.scatter([r["n_entry"]], [i], s=52, facecolor="white", edgecolor=c,
                   linewidth=1.8, zorder=4)
        ax.scatter([r["n_alive"]], [i], s=62, color=c, zorder=5)
        ax.text(r["n_entry"] * 1.10, i, f"存活 {r['survival']:.1%}",
                va="center", fontsize=9,
                color=c, fontweight="bold" if name == "OK" else "normal")
    ax.set_yticks(y, b.index, fontsize=10)
    ax.set_xscale("log")
    ax.set_xlim(230, 70_000)
    ax.set_xticks([500, 1000, 5000, 10000, 25000],
                  ["500", "1,000", "5,000", "10,000", "25,000"], fontsize=9)
    ax.set_xlabel("家數(對數刻度)", fontsize=10)
    ax.set_title("C  歷來進場(空心)→ 現存(實心)", fontsize=12.5, pad=10,
                 loc="left")
    ax.grid(axis="x", color="#eee", lw=0.8, zorder=0)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(axis="y", length=0)
    i_ok = list(b.index).index("OK")
    ax.annotate("OK 歷來 1,956 家登記只剩 361 家。\n"
                "登記主體已由「來來超商」更名為\n"
                "「富達零售」,舊名 1,615 筆全數\n"
                "落在已歇業檔——不同時收兩個\n"
                "名字,整條通路會從效標裡消失。",
                xy=(400, i_ok - 0.14), xytext=(2900, i_ok - 0.90),
                fontsize=8.5, color="#c85a5a", linespacing=1.6, ha="left",
                va="center",
                arrowprops=dict(arrowstyle="-|>", color="#c85a5a", lw=1.2,
                                connectionstyle="arc3,rad=-0.18"))
    ax.set_ylim(-0.72, len(b) - 0.35)


def main():
    apply_style()
    d = pd.read_csv(PROCESSED / "store_vintage.csv")
    b = pd.read_csv(PROCESSED / "store_vintage_brand.csv", index_col=0)

    fig, axes = plt.subplots(1, 3, figsize=(17.6, 6.6))
    panel_entry(axes[0], d)
    panel_survival(axes[1], d)
    panel_brand(axes[2], b)

    fig.suptitle("展店年代結構:連鎖超商還在擴張,還是已經在原地汰換?",
                 fontsize=16.5, fontweight="bold", y=0.975)
    fig.text(0.5, 0.905,
             "財政部營業稅籍 4711xx · 在營 24,488 + 已歇業 22,747 = 歷來進場 47,235 筆"
             "(兩檔相加即完整世代表,進場數不受存活者偏誤影響)",
             ha="center", fontsize=9.8, color="#666")
    fig.text(0.5, 0.020,
             "為什麼要做這件事:§1a 發現近年連鎖展店的落點與需求分數無關,「網路已飽和、新店多為汰換」是最自然的解釋——這裡把它量出來。\n"
             "現存連鎖登記有 30.9% 是最近 6 年(民國 109–114)才發生的;而民國 112 年那批連鎖登記"
             "三年內已有 25.7% 進了歇業檔,高於曝險更久的 110 年那批(13.7%)。\n"
             "一個真正在開拓新市場的通路不會這樣 → 這個量能主要是汰換與重新登記,其落點由既有店網與租約決定,本來就不該跟需求分數相關。\n"
             "註:「設立日期」是稅籍登記的起始日,遷址、改組、分公司重編都會產生新登記,故本圖談的是「登記進場」而非「開店」;稅籍檔無歇業日期,故算得出存活率、算不出淨成長。",
             ha="center", va="bottom", fontsize=9.2, color=INK, linespacing=1.9)
    fig.subplots_adjust(left=0.045, right=0.988, top=0.845, bottom=0.285,
                        wspace=0.24)
    out = OUT / "p1_store_vintage.png"
    fig.savefig(out, dpi=200)
    print(f"[written] {out}")


if __name__ == "__main__":
    main()
