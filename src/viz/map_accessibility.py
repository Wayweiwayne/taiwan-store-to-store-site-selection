# -*- coding: utf-8 -*-
"""樣板圖:兩情境開車可及性 choropleth(藍階)+ 門市點(珊瑚)。

風格對標 Wuhan G2SFCA 期刊圖:單色相藍階分級 + 柔和紅點、乾淨白底、
指北針 + 比例尺、繁中標題。主島聚焦(離島 inset 後續再加)。
"""
from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from config import PROCESSED, ROOT  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from style import (apply_style, north_arrow, scale_bar,  # noqa: E402
                   BLUE_SEQ, CORAL, LAND_NA, INK)

OUT = ROOT / "progress_reports" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

# 主島聚焦範圍(排除金門/馬祖/南沙,離島另做 inset)
BBOX = (119.9, 21.85, 122.05, 25.35)  # lon0, lat0, lon1, lat1


def load():
    g = gpd.read_file(PROCESSED / "village_master.gpkg", layer="village_master")
    g["VILLCODE"] = g["VILLCODE"].astype(str)
    a = pd.read_csv(PROCESSED / "accessibility.csv", dtype={"VILLCODE": str})
    g = g.merge(a, on="VILLCODE", how="left")
    g = g.cx[BBOX[0]:BBOX[2], BBOX[1]:BBOX[3]]  # 空間裁切至主島
    return g


def panel(ax, g, col, stores, title):
    # 無資料底色
    g.plot(ax=ax, color=LAND_NA, edgecolor="white", linewidth=0.08)
    # 有值者:藍階 5 級分位(和諧、低對比)
    sub = g[g[col] > 0]
    sub.plot(
        ax=ax, column=col, cmap=BLUE_SEQ, scheme="quantiles", k=5,
        edgecolor="white", linewidth=0.08,
        legend=True,
        legend_kwds={"title": "可及性 (A)", "loc": "lower left",
                     "fontsize": 8, "title_fontsize": 9, "frameon": False,
                     "fmt": "{:.2e}"},
    )
    # 門市點:柔和珊瑚小點
    ax.scatter(stores["lon"], stores["lat"], s=0.9, c=CORAL,
               alpha=0.45, linewidths=0, zorder=5)
    ax.set_title(title, pad=10)
    ax.set_xlim(BBOX[0], BBOX[2]); ax.set_ylim(BBOX[1], BBOX[3])
    ax.set_aspect(1 / __import__("math").cos(__import__("math").radians(23.6)))
    ax.set_axis_off()
    north_arrow(ax)
    scale_bar(ax, BBOX[0] + 0.15, BBOX[1] + 0.15, 50)


def main():
    apply_style()
    g = load()
    shopee = pd.read_csv(PROCESSED / "shopee_stores.csv").dropna(subset=["lon", "lat"])
    # 必須與 accessibility.py 算 A_cvs_drive 用的同一份圖層,否則圖上的點與底色不同源
    cvs = pd.read_csv(PROCESSED / "cvs_all.csv").dropna(subset=["lon", "lat"])

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 8.2))
    panel(axes[0], g, "A_shopee_drive", shopee,
          "情境 A|蝦皮店到店 15 分鐘開車可及性")
    panel(axes[1], g, "A_cvs_drive", cvs,
          "情境 B|競爭超商取貨網 可及性")
    fig.suptitle("全台村里店到店可及性(E2SFCA・開車)",
                 fontsize=16, fontweight="bold", y=0.97)
    fig.text(0.5, 0.045,
             "藍階=每人可及性(分位分級,越深越高)  ·  珊瑚點=門市據點",
             ha="center", fontsize=9.5, color=INK)
    fig.subplots_adjust(left=0.02, right=0.98, top=0.90, bottom=0.08, wspace=0.02)
    out = OUT / "sample_accessibility_dual.png"
    fig.savefig(out, dpi=200)
    print(f"[written] {out}")


if __name__ == "__main__":
    main()
