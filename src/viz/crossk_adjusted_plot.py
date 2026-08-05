# -*- coding: utf-8 -*-
"""控制都市條件後的 cross-K:共位剩下多少,又剩在哪個尺度?

左 以共變數調整虛無的置中包絡:觀測曲線在近距離仍高於包絡,越過某個半徑後
  掉進包絡、再往下穿出——同一條曲線同時看得到共位與迴避,這是 §2 看不到的。
右 超額倍數的四條線並排。§2 原版(人口虛無)是上界,共變數調整把它壓下來,
  縣市固定效果再問「剩下的是不是縣市組成」,7-11 × 其他三家則是刻度尺:
  直接競爭者彼此貼身開店長什麼樣。

不畫「顯著」兩個字當結論:任何兩張零售圖層都會顯著共位,重點是**剩多少、剩在哪**。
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
PALE, CORAL, TEAL, BAND = "#eaa89b", "#c2453a", "#3f7f8a", "#dfe7ea"
SHOPEE, C711 = "蝦皮×競爭", "7-11×其他三家"
POP, ADJ, FE = "人口加權(§2 原版)", "共變數調整", "共變數 + 縣市固定效果"


def pick(d, pair, null):
    return d[(d["pair"] == pair) & (d["null"] == null)].reset_index(drop=True)


def regimes(a: pd.DataFrame) -> dict[str, str]:
    """把 12 個半徑依訊號歸成連續區段,讓標註跟著資料走而不是寫死。"""
    out, cur, start = {}, None, None
    for r, s in zip(a["r_km"], a["signal"]):
        key = s.split("(")[0]
        if key != cur:
            if cur is not None:
                out[cur] = (start, prev)
            cur, start = key, r
        prev = r
    out[cur] = (start, prev)
    return {k: (f"{lo:g} km" if lo == hi else f"{lo:g}–{hi:g} km")
            for k, (lo, hi) in out.items()}


def panel_envelope(ax, a):
    r, mu = a["r_km"], a["null_mean"]
    ax.axhline(0, color=TEAL, lw=1.4, ls="--", zorder=3,
               label="虛無平均(共變數 + 縣市固定效果)")
    ax.fill_between(r, a["null_lo"] - mu, a["null_hi"] - mu, color=BAND, zorder=1,
                    label="虛無包絡(199 次模擬全距)")
    ax.plot(r, a["obs_L12_minus_r"] - mu, color=CORAL, lw=2.6, marker="o", ms=5.5,
            mec="white", mew=1.0, zorder=5, label="實際觀測")

    ax.set_xscale("log")
    ax.set_xticks(r)
    ax.set_xticklabels([f"{v:g}" for v in r], fontsize=9)
    ax.minorticks_off()
    ax.set_xlabel("半徑 r(公里,對數軸)", fontsize=10.5)
    ax.set_ylabel("$L_{12}(r)-r$ 減去虛無平均(公尺)", fontsize=10.5)
    ax.set_title("控制都市條件與縣市後,共位只剩在 1 km 以內\n"
                 "(高於基準 = 比同縣市、同都市條件下的隨機點更貼近競爭門市)",
                 fontsize=13.5, pad=10)
    ax.legend(loc="upper left", fontsize=9.5, frameon=False)
    ax.grid(color="#eee", lw=0.8, zorder=0)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)

    seg = regimes(a)
    txt = "\n".join(f"{v}:{k}" for k, v in seg.items())
    ax.text(0.03, 0.30, txt, transform=ax.transAxes, ha="left", va="top",
            fontsize=9.8, color=INK, linespacing=1.75,
            bbox=dict(boxstyle="round,pad=0.55", fc="#f5f1ea", ec="none"))


def panel_ratio(ax, d):
    series = [(pick(d, SHOPEE, POP), PALE, "-", "o",
               "蝦皮:人口加權虛無(§2 原版)"),
              (pick(d, SHOPEE, ADJ), CORAL, "-", "o", "蝦皮:共變數調整"),
              (pick(d, SHOPEE, FE), CORAL, "--", "s", "蝦皮:共變數 + 縣市固定效果"),
              (pick(d, C711, ADJ), TEAL, "-", "o", "7-11 × 其他三家:共變數調整"),
              (pick(d, C711, FE), TEAL, "--", "s", "7-11 × 其他三家:+ 縣市固定效果")]
    ax.axhline(1.0, color="#999", lw=1.1, ls="--", zorder=2)
    for a, c, ls, mk, lab in series:
        if a.empty:
            continue
        ax.plot(a["r_km"], a["nb_ratio"], color=c, ls=ls, lw=2.2, marker=mk,
                ms=4.8, mec="white", mew=0.8, label=lab, zorder=4)

    ax.set_xscale("log")
    ax.set_xticks(series[0][0]["r_km"])
    ax.set_xticklabels([f"{v:g}" for v in series[0][0]["r_km"]], fontsize=9)
    ax.minorticks_off()
    ax.set_xlabel("半徑 r(公里,對數軸)", fontsize=10.5)
    ax.set_ylabel("實際 ÷ 虛無(r 內平均對手店數)", fontsize=10.5)
    ax.set_title("§2 的超額大半是都市條件;剩下的仍低於同業互貼的刻度",
                 fontsize=13.5, pad=10)
    ax.legend(loc="upper right", fontsize=9.2, frameon=False)
    ax.grid(color="#eee", lw=0.8, zorder=0)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)

    s_pop, s_fe, c_fe = (pick(d, SHOPEE, POP), pick(d, SHOPEE, FE),
                         pick(d, C711, FE))
    ax.text(0.02, 0.06,
            f"250 m:§2 原版 {s_pop.nb_ratio[0]:.2f}× → 全控之後 "
            f"{s_fe.nb_ratio[0]:.2f}×,而同一把尺下 7-11 對其他三家是 "
            f"{c_fe.nb_ratio[0]:.2f}×\n"
            f"10 km:蝦皮 {s_fe.nb_ratio.iloc[-1]:.2f}×(已落回包絡內),"
            f"7-11 仍有 {c_fe.nb_ratio.iloc[-1]:.2f}× 且仍顯著",
            transform=ax.transAxes, ha="left", va="bottom", fontsize=9.5,
            color=INK, linespacing=1.7,
            bbox=dict(boxstyle="round,pad=0.55", fc="#f5f1ea", ec="none"))


def main():
    apply_style()
    d = pd.read_csv(PROCESSED / "crossk_adjusted_curve.csv")
    m = pd.read_csv(PROCESSED / "crossk_intensity_model.csv")
    b = m[(m["spec"] == "共變數") & (m["term"] == "log_pop_density")]
    b = dict(zip(b["layer"], b["coef"]))

    fig, axes = plt.subplots(1, 2, figsize=(14.6, 7.2))
    panel_envelope(axes[0], pick(d, SHOPEE, FE))
    panel_ratio(axes[1], d)

    fig.suptitle("控制都市條件後的 cross-K:共位是真的,但只到街廓,而且比同業互貼還弱",
                 fontsize=16.5, fontweight="bold", y=0.985)
    fig.text(0.5, 0.938,
             "虛無強度 = 村里層 Poisson GLM(offset log 面積;共變數 log 人口密度、"
             "log 所得中位數、年輕人口比)· 199 次模擬 · 競爭密度**不**入模,它是被檢定的量",
             ha="center", fontsize=10, color="#666")
    fig.text(0.5, 0.045,
             f"為什麼要換虛無:§2 的虛無等價於「強度正比於人口」,亦即 log 人口密度係數 = 1。"
             f"實際配適得 {b.get('蝦皮店到店', float('nan')):.2f}"
             f"(7-11 為 {b.get('7-ELEVEN', float('nan')):.2f}),"
             f"蝦皮明顯超線性集中於稠密區——舊虛無把點撒得比蝦皮實際更鄉村,因而系統性高估共位。\n"
             "為什麼要有校準線:任何兩張零售圖層都會顯著共位,p 值不是刻度。7-11 與其他三家是公認彼此貼身的直接競爭者,"
             "用同一套虛無量它,才知道蝦皮的共位算強還是算弱。\n"
             "為什麼還要加縣市固定效果:只控共變數時,3 km 以上會出現看似「迴避」的 0.93×;加上縣市固定效果後它落回包絡內。"
             "那是兩張圖層的縣市組成不同,不是空間關係——這一步擋掉了一個本來會寫進報告的錯誤結論。\n"
             "限制:虛無點在村里多邊形內均勻散布,而有蝦皮的村里等效半徑中位數僅 343 m,"
             "故 250 m 一格的超額是上界;要再收緊,需要一般營業登記當「商業店面」的抽樣母體。",
             ha="center", va="bottom", fontsize=9.4, color=INK, linespacing=1.9)
    fig.subplots_adjust(left=0.062, right=0.985, top=0.815, bottom=0.305,
                        wspace=0.20)
    out = OUT / "p1_crossk_adjusted.png"
    fig.savefig(out, dpi=200)
    print(f"[written] {out}")


if __name__ == "__main__":
    main()
