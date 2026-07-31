# -*- coding: utf-8 -*-
"""加密試算:林口型「有店但人均不足」白地,補幾個取貨點可把人均可及拉回全台中位。

對應 W2「A 人均服務不足」鏡頭(擴容/densification,非 footprint 擴張)。

關鍵洞察(讓計算精確且快速):
  E2SFCA Step-1 供給比 R_j = 1 / Σ_i pop_i·W_ij 只取決於「該店自身集水區人口」,
  與其他店無關。故新增一店 k 對可及性的貢獻 ΔA_i = R_k·W_ik 為**固定、可加**——
  不需每加一店重跑 E2SFCA。預算每個候選的貢獻向量後,以貪婪選點填補中位缺口。

目標:把「競爭已佔·高優先」村里的 A_shopee_drive 補到全台中位(med)。
候選點 = 高優先村里代表點(在缺口叢集內開新點,可同時惠及相鄰村里)。
輸出:每叢集(鄉鎮)需補點數、邊際缺口曲線、densify_sites.csv。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import geopandas as gpd
from scipy import sparse

from config import PROCESSED
from accessibility import load_villages, build_weights, MODES

M = MODES["drive"]
TARGET_TYPE = "競爭已佔·高優先"


def load_target_and_median(vill: pd.DataFrame):
    a = pd.read_csv(PROCESSED / "accessibility.csv", dtype={"VILLCODE": str})
    g = gpd.read_file(PROCESSED / "village_master.gpkg", layer="village_master")
    g["VILLCODE"] = g["VILLCODE"].astype(str)
    names = g[["VILLCODE", "COUNTYNAME", "TOWNNAME", "VILLNAME"]]
    df = (vill.merge(a[["VILLCODE", "A_shopee_drive", "market_type"]], on="VILLCODE",
                     how="left")
              .merge(names, on="VILLCODE", how="left"))
    elig = df["in_analysis_area"] & df["include_in_demand"].fillna(False)
    med = df.loc[elig, "A_shopee_drive"].median()
    return df, med, elig


def contribution_matrix(vill, cand):
    """回傳 (ΔA 稀疏矩陣 [村里 × 候選], R_cand)。ΔA[:,k] = R_k·W_ik。"""
    W = build_weights(vill, cand, M)                 # 村里 × 候選
    pop = vill["population"].to_numpy(float)
    demand = W.T @ pop
    with np.errstate(divide="ignore", invalid="ignore"):
        R = np.where(demand > 0, 1.0 / demand, 0.0)
    dA = W @ sparse.diags(R)
    return dA.tocsc(), R


def greedy_densify(A0, dA, target_idx, pop, med, max_new=200):
    """貪婪加點,回傳每步 (cand_k, 補後仍缺口人口)。缺口=Σ pop·max(0, med−A)。"""
    A = A0.copy()
    tgt = np.zeros(len(A0), dtype=bool)
    tgt[target_idx] = True
    tpop = pop * tgt

    def deficit(a):
        return (tpop * np.maximum(0.0, med - a)).sum()

    chosen, curve = [], [deficit(A)]
    avail = list(range(dA.shape[1]))
    for _ in range(max_new):
        best_k, best_d, best_A = -1, curve[-1], None
        for k in avail:
            Ak = A + dA[:, k].toarray().ravel()   # 不封頂:超過中位無害於缺口計算
            d = deficit(Ak)
            if d < best_d - 1e-9:
                best_k, best_d, best_A = k, d, Ak
        if best_k < 0:
            break
        A = best_A
        chosen.append(best_k)
        curve.append(best_d)
        avail.remove(best_k)
        if best_d <= 1e-6:
            break
    return chosen, np.array(curve), A


def main():
    vill = load_villages()
    df, med, elig = load_target_and_median(vill)
    print(f"全台 A_shopee_drive 中位(med)= {med:.4g}")

    cand_mask = (df["market_type"] == TARGET_TYPE).to_numpy()
    target_idx = np.flatnonzero(cand_mask & (df["A_shopee_drive"] < med).to_numpy())
    print(f"高優先村里 {int(cand_mask.sum())};其中低於中位(待補){len(target_idx)}")

    cand_geo = df.loc[cand_mask, ["lat", "lon"]].reset_index(drop=True)

    A0 = df["A_shopee_drive"].fillna(0.0).to_numpy(float)
    pop = df["population"].to_numpy(float)
    dA, R = contribution_matrix(vill, cand_geo)

    chosen, curve, Afin = greedy_densify(A0, dA, target_idx, pop, med, max_new=200)
    closed = 1 - curve / curve[0]

    # 更易懂的指標:達中位的高優先人口占比(沿貪婪順序累加,ΔA 可加)
    tgt_pop_total = pop[target_idx].sum()
    A = A0.copy()
    reach = [pop[target_idx][A[target_idx] >= med].sum() / tgt_pop_total]
    for k in chosen:
        A = A + dA[:, k].toarray().ravel()
        reach.append(pop[target_idx][A[target_idx] >= med].sum() / tgt_pop_total)
    reach = np.array(reach)

    print(f"\n補 {len(chosen)} 點後:缺口消除 {closed[-1]:.1%}、"
          f"達中位高優先人口占比 {reach[-1]:.1%}")
    print("  補點數  缺口消除  達中位人口占比")
    for n in [10, 20, 30, 50, 80, 120]:
        if n <= len(chosen):
            print(f"   +{n:3d}    {closed[n]:6.1%}    {reach[n]:6.1%}")

    # 選點歸屬鄉鎮
    cand_full = df.loc[cand_mask].reset_index(drop=True)
    sel = cand_full.iloc[chosen].copy()
    sel.insert(0, "order", np.arange(1, len(sel) + 1))
    town = sel.groupby(["COUNTYNAME", "TOWNNAME"]).size().sort_values(ascending=False)
    print("\n補點鄉鎮分布 Top10:")
    print(town.head(10).to_string())

    out = sel[["order", "VILLCODE", "COUNTYNAME", "TOWNNAME", "VILLNAME",
               "lon", "lat", "population", "A_shopee_drive"]]
    out.to_csv(PROCESSED / "densify_sites.csv", index=False, encoding="utf-8-sig")
    cdf = pd.DataFrame({"n_new": np.arange(len(curve)), "deficit": curve,
                        "closed_frac": closed, "reach_pop_frac": reach})
    cdf.to_csv(PROCESSED / "densify_curve.csv", index=False, encoding="utf-8-sig")
    print(f"\n[written] {PROCESSED/'densify_sites.csv'} / {PROCESSED/'densify_curve.csv'}")


if __name__ == "__main__":
    main()
