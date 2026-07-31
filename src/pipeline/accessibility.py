# -*- coding: utf-8 -*-
"""E2SFCA 兩情境可及性引擎(直線距離 × 校準繞路係數近似路網)。

兩情境:
  A. shopee  —— 蝦皮店到店 3,493 家(目標通路;低可及=蝦皮服務不足)
  B. cvs     —— 7-11 交貨便 + 全家店到店 11,869 家(競爭取貨網;OK 待併入)

方法(Enhanced 2-Step Floating Catchment Area):
  距離 = haversine(村里代表點 → 門市);travel_time = 距離 × 繞路係數 ÷ 速度。
  權重 W_ij = 高斯衰減 G(t) = exp(-t^2 / (2β^2)),t > t_max 者截斷為 0。
  Step1  供給比 R_j = S_j / Σ_i P_i·W_ij   (S_j=1;P_i=村里人口)
  Step2  可及性 A_i = Σ_j R_j·W_ij
  走路 / 開車各算一版(常數見 W2_detour_calibration.md)。

輸出 data/processed/accessibility.csv:每村里 A_shopee_{walk,drive}、A_cvs_{walk,drive}、
demand_score 與白地分層旗標。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import geopandas as gpd
from scipy import sparse
from sklearn.neighbors import BallTree

from config import PROCESSED

EARTH_KM = 6371.0088

# --- 校準常數(progress_reports/W2_detour_calibration.md)---
MODES = {
    #        繞路係數  速度 km/h  高斯 β(分)  截斷 t_max(分)
    "walk":  {"detour": 1.26, "speed": 4.8,  "beta": 6.0, "tmax": 15.0},
    "drive": {"detour": 1.31, "speed": 50.9, "beta": 6.0, "tmax": 15.0},
}

_CVS_ALL = PROCESSED / "cvs_all.csv"  # 7-11+全家+OK;缺 OK 時退回兩鏈
SCENARIOS = {
    "shopee": PROCESSED / "shopee_stores.csv",
    "cvs":    _CVS_ALL if _CVS_ALL.exists() else PROCESSED / "cvs_711_family.csv",
}


def _tmax_radius_km(m: dict) -> float:
    """截斷 travel_time 對應的直線半徑(用於 BallTree 半徑查詢)。"""
    return m["tmax"] * m["speed"] / m["detour"] / 60.0


def load_villages() -> pd.DataFrame:
    gdf = gpd.read_file(PROCESSED / "village_master.gpkg", layer="village_master")
    gdf["VILLCODE"] = gdf["VILLCODE"].astype(str)
    pts = gdf.geometry.representative_point()  # 保證落在多邊形內
    df = pd.DataFrame({
        "VILLCODE": gdf["VILLCODE"].values,
        "lon": pts.x.values,
        "lat": pts.y.values,
        "population": pd.to_numeric(gdf["population"], errors="coerce").fillna(0.0).values,
    })
    dem = pd.read_csv(PROCESSED / "demand_score.csv", dtype={"VILLCODE": str})
    df = df.merge(dem[["VILLCODE", "demand_score", "include_in_demand"]],
                  on="VILLCODE", how="left")
    # 排除遠疆離島(南沙/東沙):落在本島+近島 bbox 外者不參與可及性
    in_area = (df["lon"].between(118.0, 122.1)) & (df["lat"].between(21.7, 26.5))
    df["in_analysis_area"] = in_area
    return df


def build_weights(vill: pd.DataFrame, store: pd.DataFrame, m: dict) -> sparse.csr_matrix:
    """回傳 稀疏 W(村里列 × 門市欄),元素 = 高斯衰減權重。"""
    v_rad = np.radians(vill[["lat", "lon"]].to_numpy())
    s_rad = np.radians(store[["lat", "lon"]].to_numpy())
    tree = BallTree(s_rad, metric="haversine")
    r = _tmax_radius_km(m) / EARTH_KM  # haversine 半徑(弧度)
    idx, dist = tree.query_radius(v_rad, r=r, return_distance=True)

    rows, cols, vals = [], [], []
    inv_speed = m["detour"] / m["speed"] * 60.0  # 分/公里
    two_beta2 = 2.0 * m["beta"] ** 2
    for i, (js, ds) in enumerate(zip(idx, dist)):
        if len(js) == 0:
            continue
        km = ds * EARTH_KM
        t = km * inv_speed
        w = np.exp(-(t ** 2) / two_beta2)
        rows.extend([i] * len(js))
        cols.extend(js.tolist())
        vals.extend(w.tolist())
    return sparse.csr_matrix((vals, (rows, cols)),
                             shape=(len(vill), len(store)))


def coverage_metrics(vill: pd.DataFrame, store: pd.DataFrame, m: dict):
    """絕對覆蓋(非人均):最近門市行車時間(分)、catchment 內門市數。"""
    v_rad = np.radians(vill[["lat", "lon"]].to_numpy())
    s_rad = np.radians(store[["lat", "lon"]].to_numpy())
    tree = BallTree(s_rad, metric="haversine")
    dist, _ = tree.query(v_rad, k=1)
    nearest_km = dist[:, 0] * EARTH_KM
    nearest_min = nearest_km * m["detour"] / m["speed"] * 60.0
    r = _tmax_radius_km(m) / EARTH_KM
    cnt = tree.query_radius(v_rad, r=r, count_only=True)
    return nearest_min, cnt.astype(int)


def e2sfca(vill: pd.DataFrame, store: pd.DataFrame, m: dict) -> np.ndarray:
    W = build_weights(vill, store, m)
    pop = vill["population"].to_numpy()
    # Step1: 每門市供給比 R_j = S_j / Σ_i P_i W_ij   (S_j = 1)
    demand_at_store = W.T @ pop                      # 長度 = 門市數
    with np.errstate(divide="ignore", invalid="ignore"):
        R = np.where(demand_at_store > 0, 1.0 / demand_at_store, 0.0)
    # Step2: 可及性 A_i = Σ_j R_j W_ij
    return W @ R


def add_white_space(out: pd.DataFrame) -> pd.DataFrame:
    """兩類白地分數(開車為主),在「分析區內 ∧ 納入需求」村里中取百分位。

    兩鏡頭刻意分流(避免離島在兩者都奪冠):
    A. 人均服務不足(ws_percapita)—— 僅限「附近有店」(15 分內 ≥1 家)的村里,
       = 需求百分位 × (1 − 蝦皮人均可及百分位)。目標=有店但每人分到少(林口型)。
    B. 絕對覆蓋不足(ws_absolute)—— 全體,= 需求百分位 × 最近蝦皮店行車時間百分位。
       目標=附近真的很少/沒有蝦皮店(鄉間、離島型)。

    market_type(沿用人均視角)三分:蝦皮已覆蓋 / 競爭已佔·高優先 / 純未服務。
    """
    elig = out["in_analysis_area"] & out["include_in_demand"].fillna(False)
    sub = out[elig].copy()
    d = sub["demand_score"].rank(pct=True)
    s = sub["A_shopee_drive"].rank(pct=True)          # 人均可及(高=好)
    c = sub["A_cvs_drive"].rank(pct=True)
    far = sub["shopee_nearest_min"].rank(pct=True)     # 最近店時間(高=遠=差)

    # B 絕對覆蓋:全體
    out["ws_absolute"] = np.nan
    out.loc[elig, "ws_absolute"] = (d * far).values

    # A 人均不足:僅限附近有店者,百分位在此子集內重算
    crowd = elig & (out["shopee_n_15min"] > 0)
    subc = out[crowd]
    dc = subc["demand_score"].rank(pct=True)
    sc = subc["A_shopee_drive"].rank(pct=True)
    out["ws_percapita"] = np.nan
    out.loc[crowd, "ws_percapita"] = (dc * (1.0 - sc)).values

    mtype = np.where(
        s >= 0.5, "蝦皮已覆蓋",
        np.where(c >= 0.5, "競爭已佔·高優先", "純未服務"),
    )
    out["market_type"] = pd.NA
    out.loc[elig, "market_type"] = mtype
    return out


def main():
    vill = load_villages()
    print(f"村里 {len(vill)}(分析區內 {int(vill['in_analysis_area'].sum())})")

    out = vill[["VILLCODE", "population", "demand_score",
                "include_in_demand", "in_analysis_area"]].copy()

    for scen, path in SCENARIOS.items():
        store = pd.read_csv(path)
        store = store.dropna(subset=["lon", "lat"])
        print(f"[{scen}] 門市 {len(store)}")
        for mode, m in MODES.items():
            A = e2sfca(vill, store, m)
            col = f"A_{scen}_{mode}"
            out[col] = A
            served = (A > 0).sum()
            print(f"  {mode}: A>0 {served} 村里, 中位 {np.median(A[A > 0]):.4g}")

    # 絕對覆蓋(蝦皮・開車):最近店行車時間、15 分鐘內店數
    shopee = pd.read_csv(SCENARIOS["shopee"]).dropna(subset=["lon", "lat"])
    nearest_min, cnt = coverage_metrics(vill, shopee, MODES["drive"])
    out["shopee_nearest_min"] = nearest_min
    out["shopee_n_15min"] = cnt

    out = add_white_space(out)
    print("\n=== 白地分層(分析區內 ∧ 納入需求)===")
    print(out["market_type"].value_counts(dropna=True).to_string())
    for score, label in [("ws_percapita", "A 人均服務不足"),
                         ("ws_absolute", "B 絕對覆蓋不足")]:
        top = out.nlargest(8, score)[
            ["VILLCODE", "population", "shopee_nearest_min", "shopee_n_15min",
             "A_shopee_drive", score, "market_type"]]
        print(f"\nTop 8 白地 — {label}:")
        print(top.to_string(index=False))

    out.to_csv(PROCESSED / "accessibility.csv", index=False, encoding="utf-8-sig")
    print(f"\n[written] {PROCESSED / 'accessibility.csv'}")


if __name__ == "__main__":
    main()
