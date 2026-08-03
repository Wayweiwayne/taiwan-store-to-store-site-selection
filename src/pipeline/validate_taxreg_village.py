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

from config import PROCESSED
from validate_taxreg import (FLOW_FROM_ROC, _norm, extract_cvs_from_taxreg,
                             fit_nb, load_tgos_results, report)


def village_panel() -> gpd.GeoDataFrame:
    g = gpd.read_file(PROCESSED / "village_master.gpkg", layer="village_master")
    g["VILLCODE"] = g["VILLCODE"].astype(str)
    d = pd.read_csv(PROCESSED / "demand_score.csv", dtype={"VILLCODE": str})
    g = g.merge(d[["VILLCODE", "demand_score", "include_in_demand"]],
                on="VILLCODE", how="left")
    g["population"] = pd.to_numeric(g["population"], errors="coerce").fillna(0.0)
    return g


def locate_taxreg(g: gpd.GeoDataFrame) -> pd.DataFrame:
    """稅籍店 → VILLCODE(點在面內)。回傳含 roc_year / addr_n 的已定位店。"""
    tax = extract_cvs_from_taxreg().reset_index(drop=True)
    tax.insert(0, "id", range(1, len(tax) + 1))
    geo = load_tgos_results()[["id", "lon", "lat"]]
    tax = tax.merge(geo, on="id", how="inner")

    pts = gpd.GeoDataFrame(tax, geometry=gpd.points_from_xy(tax["lon"], tax["lat"]),
                           crs="EPSG:4326").to_crs(g.crs)
    j = gpd.sjoin(pts, g[["VILLCODE", "geometry"]], how="left", predicate="within")
    # 一點可能落在相鄰多邊形共用邊上而配到兩個村里,取其一即可(數量極少)
    j = j[~j.index.duplicated(keep="first")]
    out = pd.DataFrame(j.drop(columns="geometry"))
    out["roc_year"] = pd.to_numeric(_norm(out["設立日期"]).str[:3], errors="coerce")
    out["addr_n"] = _norm(out["營業地址"])
    return out


def main() -> None:
    g = village_panel()
    tax = locate_taxreg(g)
    n_all = len(extract_cvs_from_taxreg())
    inside = tax["VILLCODE"].notna()
    print(f"稅籍超商 {n_all:,} 筆:TGOS 定位 {len(tax):,} ({len(tax) / n_all:.1%})、"
          f"落在村里內 {inside.sum():,} ({inside.sum() / n_all:.1%})")
    tax = tax[inside].copy()

    pre_addr = set(tax.loc[tax["roc_year"] < FLOW_FROM_ROC, "addr_n"])
    is_new = (tax["roc_year"] >= FLOW_FROM_ROC) & ~tax["addr_n"].isin(pre_addr)
    n_rereg = ((tax["roc_year"] >= FLOW_FROM_ROC) & tax["addr_n"].isin(pre_addr)).sum()
    print(f"民國 {FLOW_FROM_ROC}+ 登記 {(tax['roc_year'] >= FLOW_FROM_ROC).sum():,} 筆,"
          f"排除同址重複登記 {n_rereg:,} 筆 → 新地點 {is_new.sum():,} 筆")

    v = g[g["include_in_demand"].fillna(False) & (g["population"] > 0)].copy()
    v = v.set_index("VILLCODE")
    v["n_stock"] = tax.groupby("VILLCODE").size()
    v["n_flow"] = tax[is_new].groupby("VILLCODE").size()
    v["n_pre"] = tax[tax["roc_year"] < FLOW_FROM_ROC].groupby("VILLCODE").size()
    v[["n_stock", "n_flow", "n_pre"]] = v[["n_stock", "n_flow", "n_pre"]].fillna(0)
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

    # M2 的 β_demand 轉負是本階段最容易被過度解讀的一格。負號是否只是被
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

    v["stock_per_10k"] = v["n_stock"] / pop * 1e4
    v["flow_per_10k"] = v["n_flow"] / pop * 1e4
    v["demand_z"] = z
    v["saturation_z"] = sat
    out = v[["VILLCODE", "COUNTYNAME", "TOWNNAME", "VILLNAME", "population",
             "demand_score", "demand_z", "n_stock", "n_pre", "n_flow",
             "stock_per_10k", "flow_per_10k", "saturation_z"]]
    out.to_csv(PROCESSED / "taxreg_village_validation.csv",
               index=False, encoding="utf-8-sig")
    pd.DataFrame(rows).to_csv(PROCESSED / "taxreg_validation_stats_village.csv",
                              index=False, encoding="utf-8-sig")
    print(f"\n[written] {PROCESSED / 'taxreg_village_validation.csv'}")
    print(f"[written] {PROCESSED / 'taxreg_validation_stats_village.csv'}")


if __name__ == "__main__":
    main()
