# -*- coding: utf-8 -*-
"""外部驗證:demand_score 能否預測超商業者的實際展店行為(鄉鎮級)。

本專案的 demand_score 是自建合成指標,內部一致性不等於外部有效性。
這裡拿一份**完全獨立、非本專案產出**的資料當外部效標——
財政部營業(稅籍)登記檔中的超商(行業代號 4711xx)——問:

  「超商業者用真金白銀開店的地方,是不是我的模型認為需求高的地方?」

兩個效標:
  stock  全部在營超商家數(2026-07 快照)
  flow   民國 110–115 年新設(且存活至今)家數 —— 較嚴,測的是近期展店決策

模型:負二項 GLM,`log(人口)` 為 offset(店數本就隨人口等比例成長,
必須先扣掉才能看 demand_score 有沒有**額外**解釋力)。
以巢狀模型 LR 檢定比較 offset-only vs offset + demand_score。

⚠ 存活者偏誤:稅籍檔僅有設立日期、無歇業日期,單一快照只看得到活到今天的店。
   故 flow 實為「新設且存活」,非「新設」。方向上會低估高汰換率地區的展店活躍度。

輸出 data/processed/taxreg_town_validation.csv。
`--tgos` 另產村里級所需的 TGOS 批次地址上傳檔(見 `prepare_tgos_upload`)。
"""
from __future__ import annotations

import sys

import geopandas as gpd
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from config import INTERIM, PROCESSED, RAW
from geocode_ok import clean_addr

CVS_INDUSTRY = {"471111", "471112", "471113", "471114"}   # 超商/便利商店
TAXREG_RAW = RAW / "BGMOPEN1Y.csv"
TAXREG_CVS = INTERIM / "cvs_taxreg_2607.csv"
FLOW_FROM_ROC = 110          # 民國年;110 = 2021
TGOS_CHUNK = 5_000           # TGOS 批次上傳單檔筆數上限


def _norm(s: pd.Series) -> pd.Series:
    """正規化地址/地名以便比對:全形數字→半形、臺→台、去空白。

    稅籍地址的行政區名常夾全形空白(如「嘉義市東　區」「臺中市西　屯　區」),
    不去掉會讓 1,666 筆(7.3%)比對不到,且集中在少數縣市 → 系統性偏誤。
    """
    trans = str.maketrans("０１２３４５６７８９臺", "0123456789台")
    return (s.astype(str).str.translate(trans)
             .str.replace(r"[\s\u3000]", "", regex=True))


def extract_cvs_from_taxreg() -> pd.DataFrame:
    """從 359MB 全國稅籍檔篩出超商;已篩過則直接讀中繼檔。"""
    if TAXREG_CVS.exists():
        return pd.read_csv(TAXREG_CVS, dtype=str)
    cols = ["營業地址", "統一編號", "營業人名稱", "設立日期", "組織別名稱",
            "行業代號", "行業代號1", "行業代號2", "行業代號3"]
    chunks = []
    for ch in pd.read_csv(TAXREG_RAW, dtype=str, chunksize=200_000, usecols=cols):
        code_cols = ["行業代號", "行業代號1", "行業代號2", "行業代號3"]
        hit = ch[code_cols].isin(CVS_INDUSTRY).any(axis=1)
        chunks.append(ch[hit])
    out = pd.concat(chunks, ignore_index=True)
    out.to_csv(TAXREG_CVS, index=False, encoding="utf-8-sig")
    return out


def prepare_tgos_upload() -> None:
    """產生稅籍地址的 TGOS 批次上傳檔,供日後把驗證從鄉鎮級推進到村里級。

    鄉鎮級只有 368 個觀測、且鄉鎮遠大於門市集水區,對選點結論的解析度不足。
    村里級需要每筆稅籍地址的座標,而稅籍檔只有地址 → 走與 OK mart 同一條
    TGOS 批次比對路徑(網頁上傳、email 回收),故此處只產檔不定位。
    """
    tax = extract_cvs_from_taxreg().reset_index(drop=True)
    tax.insert(0, "id", range(1, len(tax) + 1))
    up = pd.DataFrame({"id": tax["id"],
                       "Address": tax["營業地址"].map(clean_addr),
                       "Response_Address": "", "Response_X": "", "Response_Y": ""})
    for i in range(0, len(up), TGOS_CHUNK):
        p = INTERIM / f"taxreg_tgos_upload_{i // TGOS_CHUNK + 1:02d}.csv"
        up.iloc[i:i + TGOS_CHUNK].to_csv(p, index=False, encoding="utf-8-sig")
        print(f"[written] {p} ({len(up.iloc[i:i + TGOS_CHUNK]):,} 筆)")
    idmap = INTERIM / "taxreg_tgos_idmap.csv"
    tax[["id", "統一編號", "營業人名稱", "營業地址", "設立日期"]].to_csv(
        idmap, index=False, encoding="utf-8-sig")
    print(f"[written] {idmap} ({len(tax):,} 筆)")
    print("→ 人工上傳 https://www.tgos.tw/TGOS/Addr/addrCompare,結果存 data/raw/")


def town_panel() -> pd.DataFrame:
    """鄉鎮級面板:人口、人口加權 demand_score。"""
    g = gpd.read_file(PROCESSED / "village_master.gpkg", layer="village_master")
    g["VILLCODE"] = g["VILLCODE"].astype(str)
    d = pd.read_csv(PROCESSED / "demand_score.csv", dtype={"VILLCODE": str})
    v = g[["VILLCODE", "COUNTYNAME", "TOWNNAME", "population"]].merge(
        d[["VILLCODE", "demand_score", "include_in_demand"]], on="VILLCODE", how="left")
    v["population"] = v["population"].fillna(0.0)
    v = v[v["include_in_demand"].fillna(False)]

    def _wmean(x):
        w = v.loc[x.index, "population"]
        return np.average(x, weights=w) if w.sum() > 0 else np.nan

    t = (v.groupby(["COUNTYNAME", "TOWNNAME"])
           .agg(population=("population", "sum"),
                demand_score=("demand_score", _wmean),
                n_village=("VILLCODE", "size"))
           .reset_index())
    t["key"] = _norm(t["COUNTYNAME"]) + _norm(t["TOWNNAME"])
    return t


def assign_town(addr: pd.Series, keys: set[str]) -> pd.Series:
    """以界圖的『縣市+鄉鎮』字串做地址前綴比對。鄉鎮名長度 2–4 字不一,逐長度試。"""
    a = _norm(addr)
    out = pd.Series(pd.NA, index=a.index, dtype="object")
    for n in (7, 6, 5):                      # 縣市3 + 鄉鎮2~4
        todo = out.isna()
        if not todo.any():
            break
        cand = a[todo].str[:n]
        out.loc[todo] = cand.where(cand.isin(keys))
    return out


def fit_nb(y: np.ndarray, X: np.ndarray | None, logpop: np.ndarray):
    """負二項 GLM,log(人口) 為 offset。X=None 為 offset-only 虛無模型。"""
    M = sm.add_constant(X) if X is not None else np.ones((len(y), 1))
    return sm.GLM(y, M, family=sm.families.NegativeBinomial(alpha=1.0),
                  offset=logpop).fit()


def _lr(m_small, m_big, df: int = 1):
    chi2 = 2 * (m_big.llf - m_small.llf)
    return chi2, stats.chi2.sf(chi2, df)


def report(name: str, y: np.ndarray, z: np.ndarray, logpop: np.ndarray,
           rate: np.ndarray, sat: np.ndarray | None = None):
    """sat = 期初供給飽和度(標準化 log 每萬人店數);給了就多跑一個控制飽和的模型。"""
    m0 = fit_nb(y, None, logpop)
    m1 = fit_nb(y, z.reshape(-1, 1), logpop)
    chi2, p = _lr(m0, m1)
    rho, prho = stats.spearmanr(z, rate)
    print(f"\n=== {name} ===")
    print(f"  總量 {y.sum():,.0f} 家 / {len(y)} 鄉鎮;每萬人中位 {np.median(rate):.2f}")
    print(f"  [M1] ~ demand              β = {m1.params[1]:+.4f}"
          f"  (×{np.exp(m1.params[1]):.3f}/SD)  LR χ²={chi2:.1f}, p={p:.3g}")
    print(f"       Spearman(demand, 每萬人店數) ρ = {rho:+.3f}(p = {prho:.3g})")
    row = {"criterion": name, "total": float(y.sum()),
           "m1_beta_demand": float(m1.params[1]), "m1_lr_chi2": float(chi2),
           "m1_lr_p": float(p), "spearman_rho": float(rho),
           "spearman_p": float(prho), "aic_null": float(m0.aic),
           "aic_m1": float(m1.aic)}
    if sat is not None:
        m2 = fit_nb(y, np.column_stack([z, sat]), logpop)
        c2, p2 = _lr(m1, m2)
        bd, bs = m2.params[1], m2.params[2]
        print(f"  [M2] ~ demand + 期初飽和度  β_demand = {bd:+.4f}"
              f" (p={m2.pvalues[1]:.3g})、β_飽和 = {bs:+.4f} (p={m2.pvalues[2]:.3g})")
        print(f"       加入飽和度 LR χ²={c2:.1f}, p={p2:.3g};AIC {m1.aic:.0f} → {m2.aic:.0f}")
        row |= {"m2_beta_demand": float(bd), "m2_p_demand": float(m2.pvalues[1]),
                "m2_beta_saturation": float(bs), "m2_p_saturation": float(m2.pvalues[2]),
                "m2_lr_chi2": float(c2), "m2_lr_p": float(p2), "aic_m2": float(m2.aic)}
    return row


def main():
    tax = extract_cvs_from_taxreg()
    town = town_panel()
    keys = set(town["key"])

    tax["key"] = assign_town(tax["營業地址"], keys)
    matched = tax["key"].notna()
    print(f"稅籍超商 {len(tax):,} 筆,鄉鎮比對成功 {matched.sum():,} "
          f"({matched.mean():.1%})")

    tax = tax[matched].copy()
    tax["roc_year"] = pd.to_numeric(_norm(tax["設立日期"]).str[:3], errors="coerce")
    tax["addr_n"] = _norm(tax["營業地址"])

    # 「新設」須是新地點:同址在期初前已有登記者多為換約/改組重新登記,排除。
    pre_addr = set(tax.loc[tax["roc_year"] < FLOW_FROM_ROC, "addr_n"])
    is_new = (tax["roc_year"] >= FLOW_FROM_ROC) & ~tax["addr_n"].isin(pre_addr)
    n_rereg = ((tax["roc_year"] >= FLOW_FROM_ROC) & tax["addr_n"].isin(pre_addr)).sum()
    print(f"民國 {FLOW_FROM_ROC}+ 登記 {(tax['roc_year'] >= FLOW_FROM_ROC).sum():,} 筆,"
          f"排除同址重複登記 {n_rereg:,} 筆 → 新地點 {is_new.sum():,} 筆")

    stock = tax.groupby("key").size().rename("n_stock")
    flow = tax[is_new].groupby("key").size().rename("n_flow")
    # 期初供給:民國 110 年之前就設立的店。與 flow 有時序先後,避免用含 flow 的
    # 當期存量當解釋變數(新店本身就計入 stock,會內生)。
    pre = (tax[tax["roc_year"] < FLOW_FROM_ROC].groupby("key").size()
           .rename("n_pre"))
    t = town.join(stock, on="key").join(flow, on="key").join(pre, on="key")
    t[["n_stock", "n_flow", "n_pre"]] = t[["n_stock", "n_flow", "n_pre"]].fillna(0)

    t = t[t["population"] > 0].reset_index(drop=True)
    z = ((t["demand_score"] - t["demand_score"].mean())
         / t["demand_score"].std()).to_numpy()
    pop = t["population"].to_numpy()
    logpop = np.log(pop)
    sat_raw = np.log1p(t["n_pre"].to_numpy() / pop * 1e4)   # 期初每萬人店數
    sat = (sat_raw - sat_raw.mean()) / sat_raw.std()

    rows = []
    for col, label, s in [
            ("n_stock", "stock:在營超商(2026-07 快照)", None),
            ("n_flow", f"flow:民國 {FLOW_FROM_ROC}–115 年新設且存活", sat)]:
        y = t[col].to_numpy(dtype=float)
        rows.append(report(label, y, z, logpop, y / pop * 1e4, sat=s))

    t["stock_per_10k"] = t["n_stock"] / pop * 1e4
    t["flow_per_10k"] = t["n_flow"] / pop * 1e4
    t["pre_per_10k"] = t["n_pre"] / pop * 1e4
    t["demand_z"] = z
    t["saturation_z"] = sat
    out = t[["COUNTYNAME", "TOWNNAME", "population", "n_village", "demand_score",
             "demand_z", "n_stock", "n_pre", "n_flow", "stock_per_10k",
             "pre_per_10k", "flow_per_10k", "saturation_z"]]
    out.to_csv(PROCESSED / "taxreg_town_validation.csv",
               index=False, encoding="utf-8-sig")
    pd.DataFrame(rows).to_csv(PROCESSED / "taxreg_validation_stats.csv",
                              index=False, encoding="utf-8-sig")
    print(f"\n[written] {PROCESSED / 'taxreg_town_validation.csv'}")
    print(f"[written] {PROCESSED / 'taxreg_validation_stats.csv'}")


if __name__ == "__main__":
    if "--tgos" in sys.argv:
        prepare_tgos_upload()
    else:
        main()
