# -*- coding: utf-8 -*-
"""共用繪圖樣式:和諧、低對比、學術期刊調性(呼應使用者偏好)。"""
from __future__ import annotations

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrow

# 中文字型(Windows 內建,避免豆腐)
CJK = "Microsoft JhengHei"

# 和諧調色:單色相藍階(可及性)、柔和珊瑚(門市點)、沉穩中性
BLUE_SEQ = "Blues"            # 可及性漸層(sequential,低對比)
CORAL = "#e8836b"            # 門市點(柔和珊瑚,非刺眼正紅)
INK = "#2b2b2b"              # 文字/標註
GRID = "#d9d9d9"
LAND_NA = "#f0f0ee"          # 無資料村里底色(暖灰)


def apply_style():
    mpl.rcParams.update({
        "font.sans-serif": [CJK, "Microsoft YaHei", "DejaVu Sans"],
        "font.family": "sans-serif",
        "axes.unicode_minus": False,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
        "font.size": 11,
        "axes.titlesize": 14,
        "axes.titleweight": "bold",
        "text.color": INK,
        "axes.edgecolor": GRID,
    })


def north_arrow(ax, x=0.06, y=0.92):
    """左上角極簡指北針。"""
    ax.annotate(
        "N", xy=(x, y - 0.055), xytext=(x, y), xycoords="axes fraction",
        ha="center", va="center", fontsize=13, fontweight="bold", color=INK,
        arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.6),
    )


def scale_bar(ax, lon0, lat0, length_km=50, lat_ref=23.6):
    """簡易比例尺(以緯度換算經度公里數)。"""
    km_per_deg = 111.32 * abs(__import__("math").cos(__import__("math").radians(lat_ref)))
    dx = length_km / km_per_deg
    ax.plot([lon0, lon0 + dx], [lat0, lat0], color=INK, lw=2.4, solid_capstyle="butt")
    ax.text(lon0 + dx / 2, lat0 + 0.03, f"{length_km} km",
            ha="center", va="bottom", fontsize=8.5, color=INK)
