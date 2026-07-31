# -*- coding: utf-8 -*-
"""容量加權 E2SFCA:智取店與一般店若供給能力不同,白地結論會不會翻盤?

主分析令 S_j = 1(所有門市等價),這是 README 明列的限制之一。
台灣**沒有公開的門市取貨容量資料**,所以這裡不宣稱真值,只做情境檢定:

  S_j = w_智取 (3,016 家自助取件櫃) / 1.0 (477 家店員收發)
  w_智取 ∈ {0.6, 0.8, 1.0, 1.2},1.0 即主分析。

**為何只掃相對權重**:E2SFCA 的 A_i 對 S_j 的**齊次縮放不變**——
全部門市同乘 c,則 R_j、A_i 皆同乘 c,百分位與排序完全不動。
故唯一有影響的是兩型門市的**相對**容量,絕對水準無意義。

亦只影響人均鏡頭:`ws_absolute` 與 MCLP 建立在**行車時間**上,與 S_j 無關,
本檢定不會動到它們。

輸出 data/processed/capacity_sensitivity.csv。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import sparse, stats

from accessibility import MODES, SCENARIOS, build_weights, load_villages
from config import PROCESSED

ZHIQU_WEIGHTS = [0.6, 0.8, 1.0, 1.2]
BASELINE = 1.0
TOPN = 50


def e2sfca_weighted(vill, store, m, supply: np.ndarray) -> np.ndarray:
    """帶容量的 E2SFCA:R_j = S_j / Σ_i P_i W_ij;A_i = Σ_j R_j W_ij。"""
    W = build_weights(vill, store, m)
    demand_at_store = W.T @ vill["population"].to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        R = np.where(demand_at_store > 0, supply / demand_at_store, 0.0)
    return W @ R


def eligible(vill: pd.DataFrame) -> np.ndarray:
    """主分析的分層母體:分析區內 ∧ 納入需求。百分位一律在此子集內計算。"""
    return (vill["in_analysis_area"].to_numpy()
            & vill["include_in_demand"].fillna(False).to_numpy())


def ws_percapita(a_shopee: np.ndarray, vill: pd.DataFrame,
                 n15: np.ndarray) -> pd.Series:
    """人均白地:demand百分位 ×(1 − 蝦皮人均可及百分位),僅限 15 分內有店者。"""
    s = pd.Series(np.nan, index=vill.index)
    sub = np.flatnonzero(eligible(vill) & (n15 > 0))
    d = vill["demand_score"].to_numpy()[sub]
    s.iloc[sub] = (pd.Series(d).rank(pct=True).to_numpy()
                   * (1.0 - pd.Series(a_shopee[sub]).rank(pct=True).to_numpy()))
    return s


def main():
    vill = load_villages()
    m = MODES["drive"]
    shopee = pd.read_csv(SCENARIOS["shopee"], dtype={"store_id": str})
    cvs = pd.read_csv(SCENARIOS["cvs"])
    is_zhiqu = shopee["is_zhiqu"].to_numpy() == 1
    print(f"蝦皮 {len(shopee):,}:智取 {is_zhiqu.sum():,} / 一般 {(~is_zhiqu).sum():,}")

    # 15 分內店數(不隨 S_j 變),供人均鏡頭的子集定義
    n15 = np.asarray((build_weights(vill, shopee, m) > 0).sum(axis=1)).ravel()
    elig = eligible(vill)
    a_cvs = e2sfca_weighted(vill, cvs, m, np.ones(len(cvs)))
    cvs_pct = pd.Series(a_cvs[elig]).rank(pct=True).to_numpy()

    res = []
    for w in ZHIQU_WEIGHTS:
        supply = np.where(is_zhiqu, w, 1.0).astype(float)
        a = e2sfca_weighted(vill, shopee, m, supply)
        ws = ws_percapita(a, vill, n15)
        shopee_pct = pd.Series(a[elig]).rank(pct=True).to_numpy()
        res.append({"w_zhiqu": w,
                    "n_high_priority": int(((shopee_pct < 0.5)
                                            & (cvs_pct >= 0.5)).sum()),
                    "median_A_shopee": float(np.median(a[a > 0])),
                    "_a": a, "_ws": ws, "_top": set(ws.nlargest(TOPN).index)})

    base = next(r for r in res if r["w_zhiqu"] == BASELINE)
    for row in res:
        ok = base["_ws"].notna() & row["_ws"].notna()
        row["spearman_vs_base"] = float(
            stats.spearmanr(base["_ws"][ok], row["_ws"][ok])[0])
        row["top50_overlap"] = len(base["_top"] & row["_top"]) / TOPN
        row["spearman_A_vs_base"] = float(
            stats.spearmanr(base["_a"], row["_a"])[0])

    out = pd.DataFrame(res).drop(columns=["_a", "_ws", "_top"])
    out.to_csv(PROCESSED / "capacity_sensitivity.csv",
               index=False, encoding="utf-8-sig")
    print("\n=== 容量加權情境(一般店固定 1.0;w=1.0 為主分析)===")
    print(out.to_string(index=False, float_format=lambda x: f"{x:.4g}"))
    print(f"\n[written] {PROCESSED / 'capacity_sensitivity.csv'}")
    print("註:ws_absolute 與 MCLP 建立在行車時間上,與 S_j 無關,不受本檢定影響。")


if __name__ == "__main__":
    main()
