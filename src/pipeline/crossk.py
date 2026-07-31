# -*- coding: utf-8 -*-
"""cross-K 點過程分析:蝦皮店到店與競爭取貨網,是共位還是迴避?

REPORT.md 把「競爭密度高 = 需求已驗證」列為**待檢驗假說**。這支腳本檢驗它的
空間前提:蝦皮開店的位置,是否比「單純跟著人口走」更貼近競爭門市?

  K12(r) = |A| / (n1·n2) · ΣΣ 1(d_ij ≤ r)     蝦皮 i × 競爭 j
  L12(r) = sqrt(K12/π);報 L12(r) − r,>0 為共位、<0 為迴避、=0 為獨立。

**虛無假設不是 CSR。**兩個圖層都強烈跟著人口走,拿均勻隨機當虛無會得到
「極度聚集」的廢話結論。這裡的虛無是「蝦皮只是按人口分布撒點」:
固定競爭門市,把 3,493 個蝦皮點重抽為**人口加權**的隨機點
(先依人口機率抽村里,再在該村里多邊形內均勻取一點),跑 N_SIM 次取包絡。

邊界修正:不做解析邊界修正。觀測與模擬用**完全相同的窗形與同一套未修正估計量**,
邊界效應在兩邊同向作用而抵銷,對比仍有效(代價是 K12 的絕對值不可跨研究比較)。

輸出 data/processed/crossk_curve.csv。
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
from sklearn.neighbors import BallTree

from config import PROCESSED

TWD97 = 3826                     # EPSG:3826 TWD97 / TM2 zone 121,公尺
RADII_KM = np.array([0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0,
                     5.0, 6.0, 8.0, 10.0])
N_SIM = 199                      # 199 次 → 雙尾 α = 0.01 的 rank envelope
SEED = 20260731


def load_points():
    g = gpd.read_file(PROCESSED / "village_master.gpkg", layer="village_master")
    g = g[g["population"].fillna(0) > 0].to_crs(TWD97).reset_index(drop=True)

    def _xy(csv):
        d = pd.read_csv(PROCESSED / csv)
        p = gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d.lon, d.lat),
                             crs=4326).to_crs(TWD97)
        return np.c_[p.geometry.x, p.geometry.y]

    return g, _xy("shopee_stores.csv"), _xy("cvs_all.csv")


def cross_k(pts1: np.ndarray, tree2: BallTree, n2: int, area: float,
            radii_m: np.ndarray):
    """未修正 cross-K。回傳 (K12, 每個 pts1 點在 r 內的平均鄰居數)。"""
    counts = np.array([tree2.query_radius(pts1, r=r, count_only=True).sum()
                       for r in radii_m], dtype=float)
    return area / (len(pts1) * n2) * counts, counts / len(pts1)


def l_minus_r(k: np.ndarray, radii_m: np.ndarray) -> np.ndarray:
    return np.sqrt(k / np.pi) - radii_m


def simulate_population_points(g: gpd.GeoDataFrame, n: int,
                               rng: np.random.Generator) -> np.ndarray:
    """依人口權重抽村里,再於該村里多邊形內均勻取一點 → 連續型虛無點。"""
    w = g["population"].to_numpy(dtype=float)
    idx = rng.choice(len(g), size=n, replace=True, p=w / w.sum())
    hits = np.bincount(idx, minlength=len(g))
    take = np.flatnonzero(hits)
    pts = g.geometry.iloc[take].sample_points(size=hits[take],
                                              rng=int(rng.integers(1 << 31)))
    xy = gpd.GeoSeries(pts.explode(index_parts=False), crs=g.crs)
    return np.c_[xy.x, xy.y]


def main():
    g, shopee, cvs = load_points()
    area = g.geometry.union_all().area          # 有人口村里的總面積(m²)
    radii_m = RADII_KM * 1000.0
    tree_cvs = BallTree(cvs, metric="euclidean")
    print(f"蝦皮 {len(shopee):,} × 競爭 {len(cvs):,};窗面積 {area/1e6:,.0f} km²")

    k_obs, nb_obs = cross_k(shopee, tree_cvs, len(cvs), area, radii_m)
    obs = l_minus_r(k_obs, radii_m)

    rng = np.random.default_rng(SEED)
    sims = np.empty((N_SIM, len(radii_m)))
    sims_nb = np.empty((N_SIM, len(radii_m)))
    for s in range(N_SIM):
        p = simulate_population_points(g, len(shopee), rng)
        k_s, sims_nb[s] = cross_k(p, tree_cvs, len(cvs), area, radii_m)
        sims[s] = l_minus_r(k_s, radii_m)
        if (s + 1) % 50 == 0:
            print(f"  模擬 {s + 1}/{N_SIM}")

    lo, hi = sims.min(axis=0), sims.max(axis=0)
    theo = sims.mean(axis=0)
    # 雙尾 MC p:觀測在 N_SIM+1 個值中的極端排名
    rank_hi = (sims >= obs).sum(axis=0) + 1
    rank_lo = (sims <= obs).sum(axis=0) + 1
    pval = 2 * np.minimum(rank_hi, rank_lo) / (N_SIM + 1)

    nb_null = sims_nb.mean(axis=0)
    out = pd.DataFrame({
        "r_km": RADII_KM, "obs_L12_minus_r": obs, "null_mean": theo,
        "null_lo": lo, "null_hi": hi, "mc_p_twosided": np.minimum(pval, 1.0),
        "nb_obs": nb_obs, "nb_null": nb_null, "nb_ratio": nb_obs / nb_null,
        "signal": np.where(obs > hi, "共位(高於包絡)",
                  np.where(obs < lo, "迴避(低於包絡)", "與人口虛無無異")),
    })
    out.to_csv(PROCESSED / "crossk_curve.csv", index=False, encoding="utf-8-sig")

    print(f"\n=== cross-K:蝦皮 × 競爭(虛無 = 人口加權隨機,{N_SIM} 次) ===")
    print("  L12(r)−r 單位公尺,>0 = 比虛無更靠近競爭門市")
    print("  nb_obs/nb_null = 每家蝦皮店 r 內平均競爭店數,實際 vs 人口虛無")
    show = out[["r_km", "obs_L12_minus_r", "null_lo", "null_hi",
                "mc_p_twosided", "nb_obs", "nb_null", "nb_ratio", "signal"]].copy()
    for c in ["obs_L12_minus_r", "null_lo", "null_hi"]:
        show[c] = show[c].round(0).astype(int)
    for c in ["nb_obs", "nb_null"]:
        show[c] = show[c].round(1)
    show["nb_ratio"] = show["nb_ratio"].round(2)
    print(show.to_string(index=False))
    print(f"\n[written] {PROCESSED / 'crossk_curve.csv'}")


if __name__ == "__main__":
    main()
