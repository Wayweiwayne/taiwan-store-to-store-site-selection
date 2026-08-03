# -*- coding: utf-8 -*-
"""空間自相關診斷與 cluster-robust 重估。

`validate_taxreg_village.py` 把 7,708 個村里當成獨立觀測,但超商店數與白地
分數都有強烈的空間叢集。相鄰村里的殘差彼此相關會讓標準誤低估、p 值過小,
這是村里級結論目前最明顯的統計弱點。本腳本做兩件事:

1. **診斷**:對需求分數、兩個白地分數、稅籍存量密度,以及模型的 Pearson
   殘差各算一次 Moran's I(排列推論),量化空間相依到底有多強。
2. **修正**:把同一組模型改以**鄉鎮層 cluster-robust** 標準誤重估,檢查
   結論在放寬「觀測獨立」假設後是否還站得住。

**權重採 KNN k=8、row-standardized。** 不用 queen contiguity 的理由:金門、
馬祖、澎湖、小琉球的村里在 contiguity 下沒有鄰居,而離島正是白地 B 的核心,
不能在診斷階段被排除。代價是離島的鄰居連結跨海、屬人為指定,故一併跑
k=4 / k=12 看結論是否隨 k 改變。

**檢定的替換**:cluster-robust 下概似值不再是正確的概似,巢狀 LR 檢定失效,
故本腳本一律報 Wald z 與其 p,不報 LR χ²。

輸出 data/processed/spatial_diagnostics.csv 與 spatial_robust_coefs.csv。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.neighbors import BallTree

from accessibility import load_villages
from config import PROCESSED
from validate_taxreg import fit_nb

K_MAIN = 8
K_SENS = (4, 12)
N_PERM = 999
SEED = 20260803


def knn_weights(lon: np.ndarray, lat: np.ndarray, k: int) -> sparse.csr_matrix:
    """KNN 空間權重(row-standardized)。以代表點的 haversine 距離取最近 k 個。"""
    rad = np.radians(np.column_stack([lat, lon]))
    _, idx = BallTree(rad, metric="haversine").query(rad, k=k + 1)
    idx = idx[:, 1:]                       # 第一欄是自己
    n = len(idx)
    rows = np.repeat(np.arange(n), k)
    return sparse.csr_matrix((np.full(n * k, 1.0 / k), (rows, idx.ravel())),
                             shape=(n, n))


def morans_i(x: np.ndarray, W: sparse.csr_matrix, rng) -> dict:
    """Moran's I + 排列推論。

    W 已 row-standardized(Σw = n),故 I = z'Wz / z'z,前面的 n/Σw 恰為 1。
    """
    z = x - x.mean()
    denom = float(z @ z)
    obs = float(z @ (W @ z) / denom)
    sim = np.array([float(zp @ (W @ zp) / denom)
                    for zp in (rng.permutation(z) for _ in range(N_PERM))])
    # 單尾 pseudo p,方向取觀測值那一側(Moran's I 排列推論的慣例)
    tail = (sim >= obs).sum() if obs > sim.mean() else (sim <= obs).sum()
    return {"I": obs, "E_I": float(sim.mean()),
            "z": float((obs - sim.mean()) / sim.std()),
            "p": (int(tail) + 1) / (N_PERM + 1)}


def _panels() -> tuple[pd.DataFrame, pd.DataFrame]:
    """回傳 (白地面板, 稅籍村里面板),兩者都已接上代表點座標。"""
    pts = load_villages()[["VILLCODE", "lon", "lat"]]

    acc = pd.read_csv(PROCESSED / "accessibility.csv", dtype={"VILLCODE": str})
    acc = acc.merge(pts, on="VILLCODE", how="left")
    acc = acc[acc["in_analysis_area"] & acc["include_in_demand"]].copy()

    tax = pd.read_csv(PROCESSED / "taxreg_village_validation.csv",
                      dtype={"VILLCODE": str})
    tax = tax.merge(pts, on="VILLCODE", how="left")
    return acc, tax


def _residuals(tax: pd.DataFrame) -> dict[str, np.ndarray]:
    """§1b 兩個主力模型的 Pearson 殘差 —— 空間相依真正該檢查的對象。"""
    logpop = np.log(tax["population"].to_numpy(dtype=float))
    z = tax["demand_z"].to_numpy()
    sat = tax["saturation_z"].to_numpy()
    m1 = fit_nb(tax["n_stock"].to_numpy(dtype=float), z.reshape(-1, 1), logpop)
    m2 = fit_nb(tax["n_flow"].to_numpy(dtype=float),
                np.column_stack([z, sat]), logpop)
    return {"stock M1 Pearson 殘差": m1.resid_pearson,
            "flow M2 Pearson 殘差": m2.resid_pearson}


def diagnose(acc: pd.DataFrame, tax: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    resid = _residuals(tax)
    # ws_percapita 只在「15 分內有店」的子集上有定義,故該列自成一個樣本
    wp = acc[acc["ws_percapita"].notna()]
    specs = [
        ("demand_score", "需求分數(模型輸入)", acc, acc["demand_score"]),
        ("ws_absolute", "白地 B 絕對覆蓋不足", acc, acc["ws_absolute"]),
        ("ws_percapita", "白地 A 人均服務不足", wp, wp["ws_percapita"]),
        ("stock_per_10k", "稅籍在營超商每萬人店數", tax, tax["stock_per_10k"]),
        ("resid_stock_m1", "stock M1 Pearson 殘差", tax,
         pd.Series(resid["stock M1 Pearson 殘差"], index=tax.index)),
        ("resid_flow_m2", "flow M2 Pearson 殘差", tax,
         pd.Series(resid["flow M2 Pearson 殘差"], index=tax.index)),
    ]

    rows = []
    print(f"\n=== Moran's I(KNN k={K_MAIN} row-standardized,{N_PERM} 次排列)===")
    print(f"{'變數':<26}{'n':>7}{'I':>9}{'E[I]':>9}{'z':>9}{'p':>9}")
    cache: dict[tuple[int, int], sparse.csr_matrix] = {}
    for key, label, panel, series in specs:
        x = series.to_numpy(dtype=float)
        for k in (K_MAIN, *K_SENS):
            ck = (id(panel), k)
            if ck not in cache:
                cache[ck] = knn_weights(panel["lon"].to_numpy(),
                                        panel["lat"].to_numpy(), k)
            r = morans_i(x, cache[ck], rng)
            rows.append({"variable": key, "label": label, "n": len(x),
                         "k": k, **r})
            if k == K_MAIN:
                print(f"{label:<24}{len(x):>8,}{r['I']:>9.3f}"
                      f"{r['E_I']:>9.4f}{r['z']:>9.1f}{r['p']:>9.4f}")

    d = pd.DataFrame(rows)
    sens = d[d["k"] != K_MAIN].groupby("variable")["I"].agg(["min", "max"])
    print(f"\n  k = {K_SENS[0]} / {K_SENS[1]} 的 I 區間(確認結論不靠 k 的選擇):")
    for key, label, *_ in specs:
        lo, hi = sens.loc[key]
        print(f"    {label:<24}{lo:+.3f} … {hi:+.3f}")
    return d


def refit_clustered(tax: pd.DataFrame) -> pd.DataFrame:
    """同一組模型改用鄉鎮層 cluster-robust SE。點估計不變,只看 SE 膨脹多少。"""
    town = tax["VILLCODE"].str[:8].to_numpy()      # VILLCODE 前 8 碼 = TOWNCODE
    logpop = np.log(tax["population"].to_numpy(dtype=float))
    z = tax["demand_z"].to_numpy()
    sat = tax["saturation_z"].to_numpy()
    y_s = tax["n_stock"].to_numpy(dtype=float)
    y_f = tax["n_flow"].to_numpy(dtype=float)
    pre = tax["n_pre"].to_numpy() > 0
    all_ = np.ones(len(tax), dtype=bool)

    specs = [
        ("stock M1", "β_demand", 1, y_s, z.reshape(-1, 1), all_),
        ("flow M1", "β_demand", 1, y_f, z.reshape(-1, 1), all_),
        ("flow M2", "β_demand", 1, y_f, np.column_stack([z, sat]), all_),
        ("flow M2", "β_期初供給密度", 2, y_f, np.column_stack([z, sat]), all_),
        ("flow M2(限期初已有店)", "β_demand", 1, y_f, np.column_stack([z, sat]), pre),
        ("flow M2(限期初已有店)", "β_期初供給密度", 2, y_f,
         np.column_stack([z, sat]), pre),
    ]

    print(f"\n=== cluster-robust SE(依鄉鎮 clustering,{len(np.unique(town)):,} 群)===")
    print(f"{'模型':<24}{'係數':<16}{'β':>9}{'SE樸素':>9}{'SE穩健':>9}"
          f"{'膨脹':>7}{'z':>8}{'p':>11}")
    rows = []
    for label, cname, k, y, X, m in specs:
        naive = fit_nb(y[m], X[m], logpop[m])
        rob = fit_nb(y[m], X[m], logpop[m], groups=town[m])
        se_n, se_r = naive.bse[k], rob.bse[k]
        rows.append({"model": label, "coef": cname, "n": int(m.sum()),
                     "beta": float(rob.params[k]), "se_naive": float(se_n),
                     "se_cluster": float(se_r), "inflation": float(se_r / se_n),
                     "z_cluster": float(rob.tvalues[k]),
                     "p_naive": float(naive.pvalues[k]),
                     "p_cluster": float(rob.pvalues[k])})
        print(f"{label:<22}{cname:<14}{rob.params[k]:>+9.4f}{se_n:>9.4f}"
              f"{se_r:>9.4f}{se_r / se_n:>7.2f}{rob.tvalues[k]:>8.2f}"
              f"{rob.pvalues[k]:>11.3g}")
    return pd.DataFrame(rows)


def main() -> None:
    acc, tax = _panels()
    print(f"白地面板 {len(acc):,} 村里(分析區內且納入需求)、"
          f"稅籍面板 {len(tax):,} 村里")
    d = diagnose(acc, tax)
    c = refit_clustered(tax)
    d.to_csv(PROCESSED / "spatial_diagnostics.csv", index=False,
             encoding="utf-8-sig")
    c.to_csv(PROCESSED / "spatial_robust_coefs.csv", index=False,
             encoding="utf-8-sig")
    print(f"\n[written] {PROCESSED / 'spatial_diagnostics.csv'}")
    print(f"[written] {PROCESSED / 'spatial_robust_coefs.csv'}")


if __name__ == "__main__":
    main()
