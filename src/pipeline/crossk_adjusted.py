# -*- coding: utf-8 -*-
"""帶共變數的 cross-K:控制都市條件之後,蝦皮還貼著競爭開嗎?

§2 已經證明蝦皮與競爭取貨網**顯著共位**,但那個虛無假設只控制了人口:
「蝦皮只是按人口撒點」。共位因此有兩種讀法,而 §2 分不開它們——

  (甲) 蝦皮**貼著競爭**開(競爭門市的位置本身帶資訊)
  (乙) 兩者**都貼著人潮**開(共位只是同一組都市條件的副產品)

README 把「競爭密度高 = 需求已驗證」列為待檢驗假說,待檢驗的就是這一步。
差別很實際:若是 (甲),競爭門市座標可以當選址訊號;若是 (乙),把競爭密度
放進 demand_score 只是在重複人口與所得,會虛增分數。

**作法:把虛無強度從「∝ 人口」換成配適出來的 inhomogeneous 強度。**
以村里當積分格點(Berman–Turner 的離散化),配適 Poisson GLM:

    E[村里 v 的店數] = area_v · exp(β0 + β1·log(人口密度) + β2·log(所得中位數)
                                      + β3·年輕人口比)

再用 μ_v 取代人口當抽樣權重,重跑同一套 199 次包絡。

> **舊虛無是新虛無的特例。**offset 取 log(area) 時,β1 = 1 且 β2 = β3 = 0
> 會讓 E[count] = area·人口密度 = 人口,正好還原 §2 的人口加權虛無。
> 所以這不是換一個虛無,是**放寬**它——並且可以直接對 β1 = 1 做 Wald 檢定,
> 看 §2 的虛無到底錯得多離譜。

⚠ **競爭密度不可以當共變數。**它就是被檢定的量。放進去等於用答案解釋答案。

⚠ **共位的顯著性需要一把尺,不是只要 p < 0.05。**任何兩個零售圖層都貼著商業街開,
所以「顯著共位」的門檻很低。這裡加一組**校準基準**:用完全相同的虛無,
跑 7-11 × 其他三家超商。它們是彼此的直接競爭者、公認貼身開店,
其共位強度就是這個市場「積極貼身」的參考刻度。蝦皮若明顯低於它,
「蝦皮貼著競爭開」這個敘事就撐不起來。

⚠ **大半徑的訊號可能只是縣市組成不同。**r = 10 km 的 cross-K 幾乎是在問
「兩張圖層有多少比例落在同一批都會區」,而共變數只到村里層,擋不住區域組成差異。
故再跑一組**加縣市固定效果**的虛無:此時虛無逐縣市重現觀測店數,
比較退化為「同一縣市內部」,大尺度訊號若在此消失,就是組成而非空間關係。

輸出 data/processed/crossk_adjusted_curve.csv(長格式,pair × null 共五組)
與 crossk_intensity_model.csv(強度模型係數)。
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.neighbors import BallTree

from config import PROCESSED
from crossk import N_SIM, RADII_KM, SEED, cross_k, l_minus_r, load_points

COVARS = ["log_pop_density", "log_income", "young_ratio"]


def village_counts(g: gpd.GeoDataFrame, xy: np.ndarray) -> tuple[np.ndarray, int]:
    """點落入各村里的家數。落在窗外(無人口村里、海上)的點回報但不計入。"""
    p = gpd.GeoDataFrame(geometry=gpd.points_from_xy(xy[:, 0], xy[:, 1]),
                         crs=g.crs)
    j = gpd.sjoin(p, g[["geometry"]], how="left", predicate="within")
    j = j[~j.index.duplicated()]
    idx = j["index_right"].to_numpy(dtype=float)
    ok = ~np.isnan(idx)
    y = np.bincount(idx[ok].astype(int), minlength=len(g)).astype(float)
    return y, int((~ok).sum())


def design(g: gpd.GeoDataFrame, fe: bool = False) -> tuple[pd.DataFrame, np.ndarray]:
    """設計矩陣與 offset。所得缺值(51 村里)以縣市中位數補,再以全國中位數兜底。

    fe=True 加入縣市固定效果:虛無因此**逐縣市重現觀測店數**,大尺度的比較退化為
    「同一個縣市內部」的比較。這是用來判斷 3 km 以上的訊號是真的空間關係,
    還是只是兩張圖層的縣市組成不同。
    """
    inc = g["income_median"]
    inc = inc.fillna(g.groupby("COUNTYNAME")["income_median"].transform("median"))
    inc = inc.fillna(inc.median())
    X = pd.DataFrame({
        "log_pop_density": np.log(g["pop_density"].to_numpy(float)),
        "log_income": np.log(inc.to_numpy(float)),
        "young_ratio": g["young_ratio"].to_numpy(float),
    }, index=g.index)
    if fe:
        X = X.join(pd.get_dummies(g["COUNTYNAME"], prefix="縣市",
                                  drop_first=True, dtype=float))
    return sm.add_constant(X), np.log(g["area_km2"].to_numpy(float))


def fit_intensity(g: gpd.GeoDataFrame, xy: np.ndarray, label: str,
                  fe: bool = False):
    """配適 inhomogeneous Poisson 強度,回傳(每村里期望店數 μ,係數表)。"""
    y, lost = village_counts(g, xy)
    X, off = design(g, fe)
    m = sm.GLM(y, X, family=sm.families.Poisson(), offset=off).fit()
    mu = np.asarray(m.predict(X, offset=off), dtype=float)

    disp = float(m.pearson_chi2 / m.df_resid)
    wald = m.t_test("log_pop_density = 1")
    coef = pd.DataFrame({
        "layer": label, "spec": "共變數 + 縣市固定效果" if fe else "共變數",
        "term": X.columns, "coef": m.params.to_numpy(), "se": m.bse.to_numpy(),
        "z": m.tvalues.to_numpy(), "p": m.pvalues.to_numpy(),
    })
    print(f"\n--- 強度模型:{label}{'(+縣市固定效果)' if fe else ''}"
          f"(n={len(g):,} 村里,{int(y.sum()):,} 點"
          f"{f',{lost} 點落在窗外' if lost else ''})---")
    print(coef[~coef["term"].str.startswith("縣市")].round(4).to_string(index=False))
    print(f"  Pearson 分散度 = {disp:.2f}(<1 = 比 Poisson 更均勻,"
          f"同一村里少見兩家;>1 = 更集中。只影響 SE,不影響 μ 的點估計)")
    print(f"  H0: β(log 人口密度) = 1(即 §2 的人口加權虛無)→ "
          f"z = {float(np.ravel(wald.tvalue)[0]):.2f}, "
          f"p = {float(np.ravel(wald.pvalue)[0]):.3g}")
    return mu, coef


def sample_points(g: gpd.GeoDataFrame, w: np.ndarray, n: int,
                  rng: np.random.Generator) -> np.ndarray:
    """依權重 w 抽村里,再於該村里多邊形內均勻取一點。w = 人口 → §2 的虛無。"""
    idx = rng.choice(len(g), size=n, replace=True, p=w / w.sum())
    hits = np.bincount(idx, minlength=len(g))
    take = np.flatnonzero(hits)
    pts = g.geometry.iloc[take].sample_points(size=hits[take],
                                              rng=int(rng.integers(1 << 31)))
    xy = gpd.GeoSeries(pts.explode(index_parts=False), crs=g.crs)
    return np.c_[xy.x, xy.y]


def envelope(g, pts1, tree2, n2, area, radii_m, w, pair, null, rng):
    """觀測 vs 199 次虛無包絡,回傳長格式一段。"""
    k_obs, nb_obs = cross_k(pts1, tree2, n2, area, radii_m)
    obs = l_minus_r(k_obs, radii_m)
    sims = np.empty((N_SIM, len(radii_m)))
    sims_nb = np.empty((N_SIM, len(radii_m)))
    for s in range(N_SIM):
        k_s, sims_nb[s] = cross_k(sample_points(g, w, len(pts1), rng),
                                  tree2, n2, area, radii_m)
        sims[s] = l_minus_r(k_s, radii_m)
        if (s + 1) % 50 == 0:
            print(f"  [{pair} / {null}] 模擬 {s + 1}/{N_SIM}")
    lo, hi = sims.min(axis=0), sims.max(axis=0)
    rank_hi = (sims >= obs).sum(axis=0) + 1
    rank_lo = (sims <= obs).sum(axis=0) + 1
    nb_null = sims_nb.mean(axis=0)
    return pd.DataFrame({
        "pair": pair, "null": null, "r_km": RADII_KM,
        "obs_L12_minus_r": obs, "null_mean": sims.mean(axis=0),
        "null_lo": lo, "null_hi": hi,
        "mc_p_twosided": np.minimum(2 * np.minimum(rank_hi, rank_lo)
                                    / (N_SIM + 1), 1.0),
        "nb_obs": nb_obs, "nb_null": nb_null, "nb_ratio": nb_obs / nb_null,
        "signal": np.where(obs > hi, "共位(高於包絡)",
                  np.where(obs < lo, "迴避(低於包絡)", "與虛無無異")),
    })


def village_scale_note(g: gpd.GeoDataFrame, xy: np.ndarray) -> None:
    """虛無點在村里內均勻散布,所以小於村里尺度的訊號會被村里大小綁住。"""
    y, _ = village_counts(g, xy)
    a = g["area_km2"].to_numpy(float)
    rad = np.sqrt(a / np.pi) * 1000.0
    occ = rad[y > 0]
    w = np.repeat(rad, y.astype(int))
    print(f"\n村里等效半徑(公尺):全體中位數 {np.median(rad):.0f};"
          f"有蝦皮的村里 {np.median(occ):.0f};依店數加權 {np.median(w):.0f}")
    print(f"  → r ≤ {np.median(w):.0f} m 的比較,虛無點多半仍落在同一個村里內,"
          f"village 內均勻假設在此尺度最弱(見限制)")


def main():
    g, shopee, cvs = load_points()
    area = g.geometry.union_all().area
    radii_m = RADII_KM * 1000.0
    pop = g["population"].to_numpy(float)

    cvs_df = pd.read_csv(PROCESSED / "cvs_all.csv")
    print(f"蝦皮 {len(shopee):,} × 競爭 {len(cvs):,};窗面積 {area/1e6:,.0f} km²")
    print(f"競爭組成:{cvs_df['chain'].value_counts().to_dict()}")

    # 校準基準:7-11 × 其他三家。同一套虛無,量出「這個市場的貼身開店長什麼樣」。
    is711 = (cvs_df["chain"] == "seven_eleven").to_numpy()
    p711, pothers = cvs[is711], cvs[~is711]

    fits = [fit_intensity(g, shopee, "蝦皮店到店"),
            fit_intensity(g, p711, "7-ELEVEN"),
            fit_intensity(g, shopee, "蝦皮店到店", fe=True),
            fit_intensity(g, p711, "7-ELEVEN", fe=True)]
    (mu_shopee, _), (mu711, _), (mu_shopee_fe, _), (mu711_fe, _) = fits
    village_scale_note(g, shopee)

    tree_cvs = BallTree(cvs, metric="euclidean")
    tree_oth = BallTree(pothers, metric="euclidean")
    rng = np.random.default_rng(SEED)
    out = pd.concat([
        envelope(g, shopee, tree_cvs, len(cvs), area, radii_m, pop,
                 "蝦皮×競爭", "人口加權(§2 原版)", rng),
        envelope(g, shopee, tree_cvs, len(cvs), area, radii_m, mu_shopee,
                 "蝦皮×競爭", "共變數調整", rng),
        envelope(g, p711, tree_oth, len(pothers), area, radii_m, mu711,
                 "7-11×其他三家", "共變數調整", rng),
        envelope(g, shopee, tree_cvs, len(cvs), area, radii_m, mu_shopee_fe,
                 "蝦皮×競爭", "共變數 + 縣市固定效果", rng),
        envelope(g, p711, tree_oth, len(pothers), area, radii_m, mu711_fe,
                 "7-11×其他三家", "共變數 + 縣市固定效果", rng),
    ], ignore_index=True)
    out.to_csv(PROCESSED / "crossk_adjusted_curve.csv", index=False,
               encoding="utf-8-sig")
    pd.concat([c for _, c in fits], ignore_index=True).to_csv(
        PROCESSED / "crossk_intensity_model.csv", index=False,
        encoding="utf-8-sig")

    print("\n=== cross-K:控制都市條件前後 ===")
    show = out[["pair", "null", "r_km", "obs_L12_minus_r", "null_lo", "null_hi",
                "mc_p_twosided", "nb_obs", "nb_null", "nb_ratio", "signal"]].copy()
    for c in ["obs_L12_minus_r", "null_lo", "null_hi"]:
        show[c] = show[c].round(0).astype(int)
    for c in ["nb_obs", "nb_null"]:
        show[c] = show[c].round(1)
    show["nb_ratio"] = show["nb_ratio"].round(2)
    print(show.to_string(index=False))

    piv = out.pivot_table(index="r_km", columns=["pair", "null"],
                          values="nb_ratio")
    print("\n--- 超額共位倍數 nb_obs/nb_null(1.0 = 與虛無無異)---")
    print(piv.round(2).to_string())
    print(f"\n[written] {PROCESSED / 'crossk_adjusted_curve.csv'}")
    print(f"[written] {PROCESSED / 'crossk_intensity_model.csv'}")


if __name__ == "__main__":
    main()
