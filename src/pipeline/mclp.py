# -*- coding: utf-8 -*-
"""MCLP 最大覆蓋選點:對「蝦皮未涵蓋」村里,選 p 個新取貨點覆蓋最多未服務人口。

情境對應「B 絕對覆蓋不足」鏡頭(footprint 擴張):
  需求點 = 候選點 = 未涵蓋村里(最近蝦皮店行車 > SERVE_MIN 分)代表點。
  覆蓋 a_ij = 1  若 村里 i 落在 新點 j 的 COVER_MIN 分車程半徑內。
  目標 max Σ_i pop_i · y_i,s.t. y_i ≤ Σ_{j∈cover(i)} x_j、Σ_j x_j = p、x,y∈{0,1}。

雙解法:
  greedy —— 次模貪婪(1−1/e 保證),掃 p 畫邊際覆蓋曲線。
  exact  —— PuLP + CBC 精確 MILP(固定 P_EXACT),與貪婪對照。
輸出 data/processed/mclp_sites.csv(精確解 p 個點,依邊際覆蓋排序)。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import geopandas as gpd
import pulp
from sklearn.neighbors import BallTree

from config import PROCESSED

EARTH_KM = 6371.0088
DETOUR, SPEED = 1.31, 50.9        # 開車校準常數(繞路係數 / km·h⁻¹)
SERVE_MIN = 10.0                  # 未涵蓋門檻:最近蝦皮店行車 > 此值(分)
COVER_MIN = 10.0                  # 新點覆蓋半徑(分車程)
P_EXACT = 30                      # 精確 MILP 選點數
P_CURVE = list(range(2, 62, 2))   # 邊際覆蓋曲線掃描


def _cover_radius_km(minutes: float) -> float:
    return minutes * SPEED / DETOUR / 60.0


def load_underserved() -> pd.DataFrame:
    g = gpd.read_file(PROCESSED / "village_master.gpkg", layer="village_master")
    g["VILLCODE"] = g["VILLCODE"].astype(str)
    pts = g.geometry.representative_point()
    base = pd.DataFrame({
        "VILLCODE": g["VILLCODE"].values,
        "county": g["COUNTYNAME"].values,
        "town": g["TOWNNAME"].values,
        "village": g["VILLNAME"].values,
        "lon": pts.x.values, "lat": pts.y.values,
    })
    a = pd.read_csv(PROCESSED / "accessibility.csv", dtype={"VILLCODE": str})
    df = base.merge(a, on="VILLCODE", how="inner")
    elig = df["in_analysis_area"] & df["include_in_demand"].fillna(False)
    under = df[elig & (df["shopee_nearest_min"] > SERVE_MIN)].copy()
    under["population"] = under["population"].fillna(0.0)
    return under.reset_index(drop=True)


def coverage_lists(df: pd.DataFrame):
    """回傳 covers[j] = 候選 j 覆蓋的需求點索引 (list[np.ndarray])。候選=需求=同一集合。"""
    rad = np.radians(df[["lat", "lon"]].to_numpy())
    tree = BallTree(rad, metric="haversine")
    r = _cover_radius_km(COVER_MIN) / EARTH_KM
    covers = tree.query_radius(rad, r=r)   # 對稱:j 覆蓋 i ⇔ i 覆蓋 j
    return covers


def greedy_curve(pop: np.ndarray, covers, p_values):
    """貪婪選點,回傳 {p: (chosen_idx, covered_pop)} 及每步邊際貢獻。"""
    n = len(pop)
    covered = np.zeros(n, dtype=bool)
    chosen, marginal, cum = [], [], []
    remaining = set(range(n))
    pmax = max(p_values)
    for _ in range(pmax):
        best_j, best_gain, best_newly = -1, -1.0, None
        for j in remaining:
            newly = covers[j][~covered[covers[j]]]
            gain = pop[newly].sum()
            if gain > best_gain:
                best_j, best_gain, best_newly = j, gain, newly
        if best_j < 0 or best_gain <= 0:
            break
        covered[best_newly] = True
        chosen.append(best_j)
        marginal.append(best_gain)
        cum.append(pop[covered].sum())
        remaining.discard(best_j)
    curve = {p: (chosen[:p], cum[p - 1] if p - 1 < len(cum) else cum[-1])
             for p in p_values if chosen}
    return chosen, marginal, cum, curve


def county_union(df: pd.DataFrame, covers, pop: np.ndarray, chosen) -> pd.DataFrame:
    """各縣市選點的 union 覆蓋人口。單點覆蓋圈彼此重疊,相加會灌水到超過縣總人口。"""
    rows = []
    for cty in df["county"].iloc[chosen].unique():
        js = [j for j in chosen if df["county"].iat[j] == cty]
        u = sorted(set().union(*(covers[j].tolist() for j in js)))
        rows.append({"county": cty, "n_sites": len(js),
                     "sum_individual": sum(pop[covers[j]].sum() for j in js),
                     "union_pop": pop[u].sum(),
                     "county_underserved": pop[(df["county"] == cty).to_numpy()].sum()})
    return (pd.DataFrame(rows).sort_values("union_pop", ascending=False)
                              .reset_index(drop=True))


def exact_mclp(pop: np.ndarray, covers, p: int):
    """PuLP + CBC 精確 MILP。回傳 (chosen_idx, covered_pop)。"""
    n = len(pop)
    prob = pulp.LpProblem("MCLP", pulp.LpMaximize)
    x = {j: pulp.LpVariable(f"x_{j}", cat="Binary") for j in range(n)}
    y = {i: pulp.LpVariable(f"y_{i}", cat="Binary") for i in range(n)}
    covered_by = [[] for _ in range(n)]
    for j in range(n):
        for i in covers[j]:
            covered_by[i].append(j)
    prob += pulp.lpSum(pop[i] * y[i] for i in range(n))
    prob += pulp.lpSum(x.values()) == p
    for i in range(n):
        prob += y[i] <= pulp.lpSum(x[j] for j in covered_by[i])
    prob.solve(pulp.PULP_CBC_CMD(msg=0))
    chosen = [j for j in range(n) if x[j].value() > 0.5]
    cov_pop = sum(pop[i] for i in range(n) if y[i].value() > 0.5)
    return chosen, cov_pop, pulp.LpStatus[prob.status]


def main():
    df = load_underserved()
    pop = df["population"].to_numpy(dtype=float)
    total = pop.sum()
    print(f"未涵蓋村里(最近蝦皮>{SERVE_MIN:.0f}分):{len(df)},未服務人口 {total/1e6:.2f}M")
    print(f"覆蓋半徑 {_cover_radius_km(COVER_MIN):.1f} km({COVER_MIN:.0f}分車程)")

    covers = coverage_lists(df)

    chosen_g, marginal, cum, curve = greedy_curve(pop, covers, P_CURVE)
    print("\n=== 貪婪邊際覆蓋曲線 ===")
    for p in [5, 10, 20, 30, 40, 60]:
        if p <= len(cum):
            print(f"  p={p:2d}: 覆蓋 {cum[p-1]/1e3:6.1f}k 人 ({cum[p-1]/total:5.1%})")

    chosen_e, cov_e, status = exact_mclp(pop, covers, P_EXACT)
    print(f"\n=== 精確 MILP (p={P_EXACT}, {status}) ===")
    print(f"  覆蓋 {cov_e/1e3:.1f}k 人 ({cov_e/total:.1%});"
          f"貪婪同 p = {cum[P_EXACT-1]/1e3:.1f}k ({cum[P_EXACT-1]/total:.1%})")

    # 依貪婪邊際貢獻排序輸出精確解點位(邊際值用貪婪近似,供解讀)
    sites = df.iloc[chosen_e].copy()
    sites["cover_pop_self"] = [pop[covers[j]].sum() for j in chosen_e]
    sites = sites.sort_values("cover_pop_self", ascending=False).reset_index(drop=True)
    sites.insert(0, "rank", np.arange(1, len(sites) + 1))
    out = sites[["rank", "VILLCODE", "county", "town", "village", "lon", "lat",
                 "population", "shopee_nearest_min", "cover_pop_self"]]
    out.to_csv(PROCESSED / "mclp_sites.csv", index=False, encoding="utf-8-sig")
    print(f"\n[written] {PROCESSED / 'mclp_sites.csv'}")
    print("\nTop 12 選點(依自身+鄰域覆蓋人口):")
    print(out.head(12).to_string(index=False))

    cu = county_union(df, covers, pop, chosen_e)
    cu.to_csv(PROCESSED / "mclp_county_union.csv", index=False, encoding="utf-8-sig")
    print("\n各縣市 union 覆蓋(單點覆蓋不可相加):")
    print(cu.head(6).to_string(index=False))

    # 曲線另存,供繪圖
    cdf = pd.DataFrame({"p": np.arange(1, len(cum) + 1),
                        "covered_pop": cum, "marginal_pop": marginal,
                        "covered_frac": np.array(cum) / total})
    cdf.to_csv(PROCESSED / "mclp_curve.csv", index=False, encoding="utf-8-sig")
    print(f"[written] {PROCESSED / 'mclp_curve.csv'}")


if __name__ == "__main__":
    main()
