# -*- coding: utf-8 -*-
"""敏感度檢定:白地排名(W2)與 MCLP 選點(W3)對關鍵參數是否穩健。

作法(one-at-a-time,以基準為中心單參數擾動):
  E2SFCA 參數  β(高斯,6)、t_max(截斷,15)、繞路係數 detour(1.31)。
  MCLP 參數    SERVE_MIN(未涵蓋門檻,10)、COVER_MIN(覆蓋半徑分,10)。
量測:
  白地  —— 各擾動下 ws_percapita / ws_absolute 對基準的 Spearman ρ,及 Top-50 村里重疊率。
  MCLP  —— 各擾動下 p=30 選點對基準的 Jaccard 重疊,及覆蓋未服務人口占比。
輸出 sensitivity_summary.csv + 圖 sensitivity.png。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import geopandas as gpd
from scipy.stats import spearmanr

from config import PROCESSED
from accessibility import load_villages, e2sfca, coverage_metrics, SCENARIOS
import mclp

BASE = {"detour": 1.31, "speed": 50.9, "beta": 6.0, "tmax": 15.0}
TOPK = 50
P = 30


def _ws(vill, shopee, cvs, m):
    """回傳含 ws_percapita / ws_absolute 的 DataFrame(僅 drive 情境)。"""
    df = vill[["VILLCODE", "demand_score", "include_in_demand",
               "in_analysis_area"]].copy()
    df["A_shopee"] = e2sfca(vill, shopee, m)
    nn, cnt = coverage_metrics(vill, shopee, m)
    df["nearest_min"] = nn
    df["n_15min"] = cnt
    elig = df["in_analysis_area"] & df["include_in_demand"].fillna(False)
    df["ws_absolute"] = np.nan
    sub = df[elig]
    df.loc[elig, "ws_absolute"] = (sub["demand_score"].rank(pct=True)
                                   * sub["nearest_min"].rank(pct=True)).values
    crowd = elig & (df["n_15min"] > 0)
    subc = df[crowd]
    df["ws_percapita"] = np.nan
    df.loc[crowd, "ws_percapita"] = (subc["demand_score"].rank(pct=True)
                                     * (1 - subc["A_shopee"].rank(pct=True))).values
    return df


def _topk(s: pd.Series, k: int) -> set:
    return set(s.dropna().nlargest(k).index)


def whitespace_sensitivity(vill, shopee, cvs):
    base = _ws(vill, shopee, cvs, BASE)
    variants = {
        "β=4": {**BASE, "beta": 4.0},
        "β=8": {**BASE, "beta": 8.0},
        "t_max=12": {**BASE, "tmax": 12.0},
        "t_max=20": {**BASE, "tmax": 20.0},
        "detour=1.20": {**BASE, "detour": 1.20},
        "detour=1.45": {**BASE, "detour": 1.45},
    }
    rows = []
    for name, m in variants.items():
        v = _ws(vill, shopee, cvs, m)
        for score in ["ws_percapita", "ws_absolute"]:
            mask = base[score].notna() & v[score].notna()
            rho = spearmanr(base.loc[mask, score], v.loc[mask, score]).correlation
            ov = len(_topk(base[score], TOPK) & _topk(v[score], TOPK)) / TOPK
            rows.append({"module": "白地", "param": name, "metric": score,
                         "spearman": rho, "topk_overlap": ov})
    return base, pd.DataFrame(rows)


def mclp_sensitivity(under_base_df):
    """以基準 accessibility(nearest_min 已定)為底,擾動 SERVE_MIN / COVER_MIN。"""
    def run(serve, cover):
        df = under_base_df[under_base_df["shopee_nearest_min"] > serve].copy()
        df = df.reset_index(drop=True)
        pop = df["population"].to_numpy(float)
        mclp.COVER_MIN = cover
        covers = mclp.coverage_lists(df)
        chosen, _, cum, _ = mclp.greedy_curve(pop, covers, [P])
        sel = df.iloc[chosen[:P]]
        frac = cum[P - 1] / pop.sum() if len(cum) >= P else cum[-1] / pop.sum()
        return set(sel["VILLCODE"]), set(sel["COUNTYNAME"]), frac

    base_sites, base_cty, base_frac = run(10.0, 10.0)
    variants = {
        "SERVE=8": (8.0, 10.0), "SERVE=15": (15.0, 10.0),
        "COVER=8": (10.0, 8.0), "COVER=15": (10.0, 15.0),
    }
    def jac(a, b):
        return len(a & b) / len(a | b)
    rows = [{"module": "MCLP", "param": "基準(S=10,C=10)", "metric": "base",
             "spearman": np.nan, "topk_overlap": 1.0, "county_jaccard": 1.0,
             "coverage": base_frac}]
    for name, (s, c) in variants.items():
        sites, cty, frac = run(s, c)
        rows.append({"module": "MCLP", "param": name, "metric": "mclp",
                     "spearman": np.nan, "topk_overlap": jac(base_sites, sites),
                     "county_jaccard": jac(base_cty, cty), "coverage": frac})
    mclp.COVER_MIN = 10.0
    return pd.DataFrame(rows)


def build_candidate_frame():
    """MCLP 候選全集:分析區內、納入需求村里(未套用未涵蓋門檻),含 nearest_min。"""
    g = gpd.read_file(PROCESSED / "village_master.gpkg", layer="village_master")
    g["VILLCODE"] = g["VILLCODE"].astype(str)
    pts = g.geometry.representative_point()
    base = pd.DataFrame({"VILLCODE": g["VILLCODE"].values,
                         "COUNTYNAME": g["COUNTYNAME"].values,
                         "lon": pts.x.values, "lat": pts.y.values})
    a = pd.read_csv(PROCESSED / "accessibility.csv", dtype={"VILLCODE": str})
    df = base.merge(a, on="VILLCODE", how="inner")
    elig = df["in_analysis_area"] & df["include_in_demand"].fillna(False)
    df = df[elig].copy()
    df["population"] = df["population"].fillna(0.0)
    return df.reset_index(drop=True)


def main():
    vill = load_villages()
    shopee = pd.read_csv(SCENARIOS["shopee"]).dropna(subset=["lon", "lat"])
    cvs = pd.read_csv(SCENARIOS["cvs"]).dropna(subset=["lon", "lat"])

    print("=== 白地排名敏感度 ===")
    _, ws_tbl = whitespace_sensitivity(vill, shopee, cvs)
    print(ws_tbl.to_string(index=False))

    print("\n=== MCLP 選點敏感度 ===")
    cand = build_candidate_frame()
    mclp_tbl = mclp_sensitivity(cand)
    print(mclp_tbl.to_string(index=False))

    out = pd.concat([ws_tbl, mclp_tbl], ignore_index=True)
    out.to_csv(PROCESSED / "sensitivity_summary.csv", index=False,
               encoding="utf-8-sig")
    print(f"\n[written] {PROCESSED / 'sensitivity_summary.csv'}")


if __name__ == "__main__":
    main()
