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
    """回傳 (ΔA 稀疏矩陣 [村里 × 候選], R_cand, W)。ΔA[:,k] = R_k·W_ik。"""
    W = build_weights(vill, cand, M)                 # 村里 × 候選
    pop = vill["population"].to_numpy(float)
    demand = W.T @ pop
    with np.errstate(divide="ignore", invalid="ignore"):
        R = np.where(demand > 0, 1.0 / demand, 0.0)
    dA = W @ sparse.diags(R)
    return dA.tocsc(), R, W.tocsc()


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


def greedy_densify_netnew(A0, dA, Wc, S, target_idx, pop, med, max_new=200):
    """同上,但每個村里的缺口消除量再乘上該點在當地的 Huff 份額 W_ik/(W_ik+S_i)。

    §1g 揭露的問題:缺口函數只問「A 有沒有補到中位」,不問這些 A 是不是從既有蝦皮
    門市身上搬來的。緊貼既有店的候選點帳面缺口消除很大,實際上只是把取件量分掉——
    貪婪順序與淨新增人口的 Spearman ρ = −0.265,即**排序方向是反的**。

    此處不另立雙目標權重(權重無從校準),改在缺口項上就地折減:候選 k 在村里 i
    拿到的分數,按它在當地相對於既有網絡的吸引力份額打折。S_i = 0(既有網絡搆不到)
    時份額為 1,分數不打折;既有店越近份額越低。

    S 隨已選點滾動更新,因此同時擋住「新點互相貼」——原版只靠「跨過中位就不再得分」
    擋這件事,擋不住兩個新點都停在中位以下的情形。
    """
    A = A0.copy()
    tgt = np.zeros(len(A0), dtype=bool)
    tgt[target_idx] = True
    tpop = pop * tgt
    S = S.astype(float).copy()

    def deficit(a):
        return (tpop * np.maximum(0.0, med - a)).sum()

    dA = dA.tocsc()
    Wc = Wc.tocsc()
    chosen, curve = [], [deficit(A)]
    avail = list(range(dA.shape[1]))
    for _ in range(max_new):
        best_k, best_score = -1, 0.0
        for k in avail:
            rows = dA.indices[dA.indptr[k]:dA.indptr[k + 1]]
            if len(rows) == 0:
                continue
            d_a = dA.data[dA.indptr[k]:dA.indptr[k + 1]]
            w = np.asarray(Wc[rows, k].todense()).ravel()
            cut = tpop[rows] * (np.maximum(0.0, med - A[rows])
                                - np.maximum(0.0, med - A[rows] - d_a))
            score = float((cut * w / (w + S[rows])).sum())
            if score > best_score + 1e-9:
                best_k, best_score = k, score
        if best_k < 0:
            break
        A = A + dA[:, best_k].toarray().ravel()
        S = S + np.asarray(Wc[:, best_k].todense()).ravel()
        chosen.append(best_k)
        curve.append(deficit(A))
        avail.remove(best_k)
        if curve[-1] <= 1e-6:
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
    dA, R, Wc = contribution_matrix(vill, cand_geo)

    shopee = pd.read_csv(PROCESSED / "shopee_stores.csv").dropna(subset=["lon", "lat"])
    S = np.asarray(build_weights(vill, shopee, M).sum(axis=1)).ravel()
    print(f"15 分車程內有既有蝦皮的村里 {int((S > 0).sum()):,}({(S > 0).mean():.1%})")

    cand_full = df.loc[cand_mask].reset_index(drop=True)
    tgt_pop_total = pop[target_idx].sum()

    def reach_curve(chosen):
        """沿選點順序累加,回傳達中位的高優先人口占比(ΔA 可加)。"""
        A = A0.copy()
        out = [pop[target_idx][A[target_idx] >= med].sum() / tgt_pop_total]
        for k in chosen:
            A = A + dA[:, k].toarray().ravel()
            out.append(pop[target_idx][A[target_idx] >= med].sum() / tgt_pop_total)
        return np.array(out)

    def net_new(chosen):
        """清單累計淨新增服務人口:S_i = 0 之村里才算,且 S 隨已選點滾動更新。"""
        Sr, tot = S.astype(float).copy(), []
        for k in chosen:
            col = Wc[:, k].tocoo()
            i, w = col.row, col.data
            tot.append(float((pop[i] * w / (w + Sr[i]) * (Sr[i] <= 0)).sum()))
            Sr = Sr + np.asarray(Wc[:, k].todense()).ravel()
        return np.array(tot)

    runs = {}
    for label, fn in [("缺口(原版)", greedy_densify),
                      ("淨新增校正", greedy_densify_netnew)]:
        args = (A0, dA, target_idx, pop, med) if fn is greedy_densify \
            else (A0, dA, Wc, S, target_idx, pop, med)
        chosen, curve, _ = fn(*args, max_new=200)
        runs[label] = (chosen, curve, 1 - curve / curve[0], reach_curve(chosen),
                       net_new(chosen))

    print("\n=== 兩種目標函數對照 ===")
    print(f"{'補點數':>8}{'缺口消除(原)':>14}{'缺口消除(校正)':>16}"
          f"{'淨新增(原)':>14}{'淨新增(校正)':>15}")
    for n in [10, 30, 50, 120, 200]:
        row = [f"{n:>8}"]
        for label in runs:
            _, _, closed, _, nn = runs[label]
            row.append(f"{closed[n]:>13.1%}" if n < len(closed) else f"{'—':>13}")
        for label in runs:
            *_, nn = runs[label]
            row.append(f"{nn[:n].sum():>13,.0f}" if n <= len(nn) else f"{'—':>13}")
        print("".join(row))

    a, b = runs["缺口(原版)"], runs["淨新增校正"]
    overlap = len(set(a[0][:50]) & set(b[0][:50]))
    print(f"\n前 50 點重疊 {overlap} 個({overlap / 50:.0%});"
          f"前 50 點淨新增 {a[4][:50].sum():,.0f} → {b[4][:50].sum():,.0f} 人"
          f"(×{b[4][:50].sum() / max(a[4][:50].sum(), 1):.2f})")
    print(f"前 50 點缺口消除 {a[2][50]:.1%} → {b[2][50]:.1%}"
          f"(讓掉 {a[2][50] - b[2][50]:.1%} 個百分點換上面那個倍數)")

    for label, fname, cname in [
            ("淨新增校正", "densify_sites.csv", "densify_curve.csv"),
            ("缺口(原版)", "densify_sites_deficit.csv", "densify_curve_deficit.csv")]:
        chosen, curve, closed, reach, nn = runs[label]
        sel = cand_full.iloc[chosen].copy()
        sel.insert(0, "order", np.arange(1, len(sel) + 1))
        sel["net_new_pop_step"] = nn
        sel[["order", "VILLCODE", "COUNTYNAME", "TOWNNAME", "VILLNAME", "lon", "lat",
             "population", "A_shopee_drive", "net_new_pop_step"]] \
            .to_csv(PROCESSED / fname, index=False, encoding="utf-8-sig")
        pd.DataFrame({"n_new": np.arange(len(curve)), "deficit": curve,
                      "closed_frac": closed, "reach_pop_frac": reach,
                      "net_new_cum": np.r_[0, np.cumsum(nn)]}) \
            .to_csv(PROCESSED / cname, index=False, encoding="utf-8-sig")
        if label == "淨新增校正":
            print("\n補點鄉鎮分布 Top10(淨新增校正):")
            print(sel.groupby(["COUNTYNAME", "TOWNNAME"]).size()
                  .sort_values(ascending=False).head(10).to_string())
    print(f"\n[written] {PROCESSED/'densify_sites.csv'} / "
          f"{PROCESSED/'densify_sites_deficit.csv'} / "
          f"{PROCESSED/'densify_curve.csv'} / {PROCESSED/'densify_curve_deficit.csv'}")


if __name__ == "__main__":
    main()
