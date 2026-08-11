# -*- coding: utf-8 -*-
"""外部驗證(村里級)——把鄉鎮級的同一組檢定推進到分析的原生尺度。

鄉鎮級版本(`validate_taxreg.py`)最大的方法學弱點是**尺度不匹配**:
368 個鄉鎮遠大於門市 15 分鐘集水區,鄉鎮內的空間異質性被平均掉,
「未拒絕虛無」有可能只是尺度太粗造成的稀釋。本腳本把 22,747 筆稅籍地址
經 TGOS 定位後點對面接到村里,在**與白地分析完全相同的空間單元**上重跑,
使 flow 的虛無結果不再有「尺度不對」這個退路。

模型與鄉鎮級一致:負二項 GLM、`log(人口)` 為 offset、巢狀 LR 檢定。

輸出 data/processed/taxreg_village_validation.csv 與 taxreg_validation_stats_village.csv。
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy import stats

from config import PROCESSED
from validate_taxreg import (FLOW_FROM_ROC, _lr, _norm, extract_cvs_from_taxreg,
                             fit_nb, load_tgos_results, report)


def village_panel() -> gpd.GeoDataFrame:
    g = gpd.read_parquet(PROCESSED / "village_master.parquet")
    g["VILLCODE"] = g["VILLCODE"].astype(str)
    d = pd.read_csv(PROCESSED / "demand_score.csv", dtype={"VILLCODE": str})
    g = g.merge(d[["VILLCODE", "demand_score", "include_in_demand"]],
                on="VILLCODE", how="left")
    g["population"] = pd.to_numeric(g["population"], errors="coerce").fillna(0.0)
    return g


def locate_taxreg(g: gpd.GeoDataFrame, kind: str = "open") -> pd.DataFrame:
    """稅籍店 → VILLCODE(點在面內)。回傳含 roc_year / addr_n 的已定位店。

    id 由該 kind 的稅籍檔列序產生,必須與 `prepare_tgos_upload` 用同一份快取,
    否則 TGOS 結果會接到別家店上。
    """
    tax = extract_cvs_from_taxreg(kind).reset_index(drop=True)
    tax.insert(0, "id", range(1, len(tax) + 1))
    geo = load_tgos_results(kind)[["id", "lon", "lat"]]
    tax = tax.merge(geo, on="id", how="inner")
    if tax.empty:
        return pd.DataFrame(columns=list(tax.columns) + ["VILLCODE", "roc_year",
                                                         "addr_n"])

    pts = gpd.GeoDataFrame(tax, geometry=gpd.points_from_xy(tax["lon"], tax["lat"]),
                           crs="EPSG:4326").to_crs(g.crs)
    j = gpd.sjoin(pts, g[["VILLCODE", "geometry"]], how="left", predicate="within")
    # 一點可能落在相鄰多邊形共用邊上而配到兩個村里,取其一即可(數量極少)
    j = j[~j.index.duplicated(keep="first")]
    out = pd.DataFrame(j.drop(columns="geometry"))
    out["roc_year"] = pd.to_numeric(_norm(out["設立日期"]).str[:3], errors="coerce")
    out["addr_n"] = _norm(out["營業地址"])
    return out


def _locate(g: gpd.GeoDataFrame, kind: str) -> pd.DataFrame:
    tax = locate_taxreg(g, kind)
    n_all = len(extract_cvs_from_taxreg(kind))
    if tax.empty:
        print(f"[{kind}] 尚無 TGOS 座標(共 {n_all:,} 筆待定位),本層跳過")
        return tax
    inside = tax["VILLCODE"].notna()
    print(f"[{kind}] 稅籍超商 {n_all:,} 筆:TGOS 定位 {len(tax):,} "
          f"({len(tax) / n_all:.1%})、落在村里內 {inside.sum():,} "
          f"({inside.sum() / n_all:.1%})")
    return tax[inside].copy()


def closure_criterion(v: pd.DataFrame) -> dict:
    """村里級 closure 效標:歷來已歇業超商密度 ~ demand_score(NB-GLM)。

    在營檔尚未定位完成前,這是唯一能在原生尺度上跑的稅籍效標。它問的是
    「業者歷來試過哪裡」——一家店開了又收,仍然證明當時有人判斷該地值得試。
    村里殘差有空間相依,故同時報鄉鎮層 cluster-robust 的 Wald 檢定。
    """
    v["demand_z"] = ((v["demand_score"] - v["demand_score"].mean())
                     / v["demand_score"].std())
    z = v["demand_z"].to_numpy()
    y = v["n_closed"].to_numpy(dtype=float)
    logpop = np.log(v["population"].to_numpy())
    rate = y / v["population"].to_numpy() * 1e4
    town = (v["COUNTYNAME"] + v["TOWNNAME"]).to_numpy()

    m0 = fit_nb(y, None, logpop)
    m1 = fit_nb(y, z.reshape(-1, 1), logpop)
    chi2, p = _lr(m0, m1)
    mr = fit_nb(y, z.reshape(-1, 1), logpop, groups=town)
    rho, prho = stats.spearmanr(z, rate)
    print(f"\n=== closure:歷來已歇業超商(村里級)===")
    print(f"  總量 {y.sum():,.0f} 家 / {len(y):,} 村里;每萬人中位 {np.median(rate):.2f}"
          f";無歇業紀錄村里 {(y == 0).mean():.1%}")
    print(f"  [M1] ~ demand   β = {m1.params[1]:+.4f} (×{np.exp(m1.params[1]):.3f}/SD)"
          f"  LR χ²={chi2:.1f}, p={p:.3g}")
    print(f"       Spearman ρ = {rho:+.3f} (p={prho:.3g})")
    print(f"  [cluster-robust,368 鄉鎮] SE {m1.bse[1]:.4f} → {mr.bse[1]:.4f}"
          f"(膨脹 {mr.bse[1] / m1.bse[1]:.2f}×),Wald z={mr.tvalues[1]:.2f}, "
          f"p={mr.pvalues[1]:.3g}")
    return {"criterion": "closure:歷來已歇業超商(村里)", "total": float(y.sum()),
            "n_unit": int(len(y)), "m1_beta_demand": float(m1.params[1]),
            "m1_lr_chi2": float(chi2), "m1_lr_p": float(p),
            "spearman_rho": float(rho), "spearman_p": float(prho),
            "se_naive": float(m1.bse[1]), "se_cluster": float(mr.bse[1]),
            "se_inflation": float(mr.bse[1] / m1.bse[1]),
            "wald_z_cluster": float(mr.tvalues[1]),
            "wald_p_cluster": float(mr.pvalues[1])}


def main() -> None:
    g = village_panel()
    tax = _locate(g, "open")
    clo = _locate(g, "closed")

    v = g[g["include_in_demand"].fillna(False) & (g["population"] > 0)].copy()
    v = v.set_index("VILLCODE")
    v["n_closed"] = clo.groupby("VILLCODE").size() if len(clo) else 0
    if tax.empty:
        # 在營檔的村里座標還沒到齊時,先用歇業層做一次村里級效標檢定並寫出,
        # 讓白地成因分析可以先跑;stock/flow 兩欄待在營檔定位完成後補。
        v["n_closed"] = v["n_closed"].fillna(0)
        v = v.reset_index()
        rows = [closure_criterion(v)]
        v["closed_per_10k"] = v["n_closed"] / v["population"] * 1e4
        v[["VILLCODE", "COUNTYNAME", "TOWNNAME", "VILLNAME", "population",
           "demand_score", "demand_z", "n_closed", "closed_per_10k"]].to_csv(
            PROCESSED / "taxreg_village_validation.csv",
            index=False, encoding="utf-8-sig")
        pd.DataFrame(rows).to_csv(
            PROCESSED / "taxreg_validation_stats_village.csv",
            index=False, encoding="utf-8-sig")
        print(f"\n[written] {PROCESSED / 'taxreg_village_validation.csv'}"
              f"(僅歇業層;在營層待 TGOS)")
        print(f"[written] {PROCESSED / 'taxreg_validation_stats_village.csv'}")
        return

    pre_addr = (set(tax.loc[tax["roc_year"] < FLOW_FROM_ROC, "addr_n"])
                | set(clo.loc[clo["roc_year"] < FLOW_FROM_ROC, "addr_n"]))
    is_new = (tax["roc_year"] >= FLOW_FROM_ROC) & ~tax["addr_n"].isin(pre_addr)
    n_rereg = ((tax["roc_year"] >= FLOW_FROM_ROC) & tax["addr_n"].isin(pre_addr)).sum()
    print(f"民國 {FLOW_FROM_ROC}+ 登記 {(tax['roc_year'] >= FLOW_FROM_ROC).sum():,} 筆,"
          f"排除同址舊登記 {n_rereg:,} 筆 → 新地點 {is_new.sum():,} 筆")

    v["n_stock"] = tax.groupby("VILLCODE").size()
    v["n_flow"] = tax[is_new].groupby("VILLCODE").size()
    v["n_pre"] = tax[tax["roc_year"] < FLOW_FROM_ROC].groupby("VILLCODE").size()
    cnt = ["n_stock", "n_flow", "n_pre", "n_closed"]
    v[cnt] = v[cnt].fillna(0)
    v = v.reset_index()

    z = ((v["demand_score"] - v["demand_score"].mean())
         / v["demand_score"].std()).to_numpy()
    pop = v["population"].to_numpy()
    logpop = np.log(pop)
    sat_raw = np.log1p(v["n_pre"].to_numpy() / pop * 1e4)
    sat = (sat_raw - sat_raw.mean()) / sat_raw.std()

    print(f"\n村里 {len(v):,} 個(納入需求 ∧ 人口>0);"
          f"無店村里 {(v['n_stock'] == 0).mean():.1%}、無新設村里 {(v['n_flow'] == 0).mean():.1%}")

    rows = []
    for col, label, s in [
            ("n_stock", "stock:在營超商(2026-07 快照)", None),
            ("n_flow", f"flow:民國 {FLOW_FROM_ROC}–115 年新設且存活", sat)]:
        y = v[col].to_numpy(dtype=float)
        rows.append(report(label, y, z, logpop, y / pop * 1e4, sat=s, unit="村里"))

    # M2 的 β_demand 只勉強過 5%,是最容易被過度解讀的一格。它是否只由
    # 「期初無店」的村里撐起來?限縮到期初已有店者重跑一次,把答案寫進 stats。
    m = (v["n_pre"] > 0).to_numpy()
    y_f = v["n_flow"].to_numpy(dtype=float)
    m2r = fit_nb(y_f[m], np.column_stack([z[m], sat[m]]), logpop[m])
    print(f"\n  [M2 穩健性] 僅期初已有店的 {int(m.sum()):,} 村里:"
          f"β_demand = {m2r.params[1]:+.4f} (p={m2r.pvalues[1]:.3g})、"
          f"β_飽和 = {m2r.params[2]:+.4f} (p={m2r.pvalues[2]:.3g})")
    rows[-1] |= {"m2r_n": int(m.sum()), "m2r_beta_demand": float(m2r.params[1]),
                 "m2r_p_demand": float(m2r.pvalues[1]),
                 "m2r_beta_saturation": float(m2r.params[2]),
                 "m2r_p_saturation": float(m2r.pvalues[2])}
    rows.append(closure_criterion(v))   # 退場效標另有 cluster-robust 報告,單獨跑

    v["stock_per_10k"] = v["n_stock"] / pop * 1e4
    v["flow_per_10k"] = v["n_flow"] / pop * 1e4
    v["closed_per_10k"] = v["n_closed"] / pop * 1e4
    v["demand_z"] = z
    v["saturation_z"] = sat
    out = v[["VILLCODE", "COUNTYNAME", "TOWNNAME", "VILLNAME", "population",
             "demand_score", "demand_z", "n_stock", "n_pre", "n_flow",
             "n_closed", "stock_per_10k", "flow_per_10k", "closed_per_10k",
             "saturation_z"]]
    out.to_csv(PROCESSED / "taxreg_village_validation.csv",
               index=False, encoding="utf-8-sig")
    pd.DataFrame(rows).to_csv(PROCESSED / "taxreg_validation_stats_village.csv",
                              index=False, encoding="utf-8-sig")
    print(f"\n[written] {PROCESSED / 'taxreg_village_validation.csv'}")
    print(f"[written] {PROCESSED / 'taxreg_validation_stats_village.csv'}")


if __name__ == "__main__":
    main()
