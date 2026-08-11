# -*- coding: utf-8 -*-
"""外部驗證:demand_score 能否預測超商業者的實際展店行為(鄉鎮級)。

本專案的 demand_score 是自建合成指標,內部一致性不等於外部有效性。
這裡拿一份**完全獨立、非本專案產出**的資料當外部效標——
財政部營業(稅籍)登記檔中的超商(行業代號 4711xx)——問:

  「超商業者用真金白銀開店的地方,是不是我的模型認為需求高的地方?」

財政部把稅籍登記拆成三個檔,本專案三個都用:

  BGMOPEN1.csv   營業中          → stock、flow 效標
  BGMOPEN1Y.csv  停業以外之非營業中 → closure(已歇業/註銷)效標
  BGMOPEN1X.csv  停業(暫停營業)   → 僅供對照,家數極少

三個效標:
  stock    在營超商家數 —— 測「業者現在把店開在哪」
  flow     民國 110 年後新設且仍在營 —— 較嚴,測近期展店決策
  closure  歷來已歇業家數 —— 測「哪裡開了會收掉」,兼作白地成因判讀

模型:負二項 GLM,`log(人口)` 為 offset(店數本就隨人口等比例成長,
必須先扣掉才能看 demand_score 有沒有**額外**解釋力)。
以巢狀模型 LR 檢定比較 offset-only vs offset + demand_score。

⚠ 三個檔都只有設立日期、沒有歇業日期(停業檔例外,有停業日期)。
   故 flow 實為「新設**且存活**」;歇業檔是歷年累積、無法切期別。
"""
from __future__ import annotations

import sys

import geopandas as gpd
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from config import INTERIM, PROCESSED, RAW
from geocode_ok import _read_result, clean_addr, to_wgs84

CVS_INDUSTRY = {"471111", "471112", "471113", "471114"}   # 超商/便利商店
# 每個 kind 一組(原始檔, 中繼快取, 說明)。
# 三個檔的營業狀態互斥,合起來才是「歷來登記過的超商」全集。
KINDS = {
    "open":   ("BGMOPEN1.csv",  "cvs_taxreg_open.csv",   "營業中"),
    "closed": ("BGMOPEN1Y.csv", "cvs_taxreg_2607.csv",   "非營業中(已歇業/註銷)"),
    "susp":   ("BGMOPEN1X.csv", "cvs_taxreg_susp.csv",   "停業"),
}
# TGOS 結果檔一個 kind 一個資料夾。**不可與 OK mart 或彼此混放**:
# 各檔的 id 都從 1 起算,混在一起會靜默撞號、把座標接到別家店上。
TGOS = {
    "closed": (RAW / "taxreg_tgos", INTERIM / "taxreg_tgos_idmap.csv"),
    "open":   (RAW / "taxreg_open_tgos", INTERIM / "taxreg_open_tgos_idmap.csv"),
}
FLOW_FROM_ROC = 110          # 民國年;110 = 2021
# TGOS 批次比對有**每日 1 萬筆**上限(超額的整批只會回
# 「已超過比對筆數限制:每日 1萬 筆」且無座標)。故一天只產一檔、留 200 筆餘裕。
TGOS_CHUNK = 9_800


def _norm(s: pd.Series) -> pd.Series:
    """正規化地址/地名以便比對:全形數字→半形、臺→台、去空白。

    稅籍地址的行政區名常夾全形空白(如「嘉義市東　區」「臺中市西　屯　區」),
    不去掉會讓 1,666 筆(7.3%)比對不到,且集中在少數縣市 → 系統性偏誤。
    """
    # 全形空白寫成字面字元而非 \u3000:裝了 pyarrow 之後 pandas 改用 Arrow 字串後端,
    # 正則交給 RE2 執行,而 RE2 不認 \uXXXX 跳脫,會直接拋 ArrowInvalid。
    trans = str.maketrans("０１２３４５６７８９臺", "0123456789台")
    return (s.astype(str).str.translate(trans)
             .str.replace("[\\s\u3000]", "", regex=True))


def extract_cvs_from_taxreg(kind: str = "open") -> pd.DataFrame:
    """從數百 MB 的全國稅籍檔篩出超商;已篩過則直接讀中繼檔。"""
    raw_name, cache_name, _ = KINDS[kind]
    cache = INTERIM / cache_name
    if cache.exists():
        return pd.read_csv(cache, dtype=str)
    code_cols = ["行業代號", "行業代號1", "行業代號2", "行業代號3"]
    cols = ["營業地址", "統一編號", "營業人名稱", "設立日期", "組織別名稱"] + code_cols
    chunks = []
    for ch in pd.read_csv(RAW / raw_name, dtype=str, chunksize=200_000,
                          usecols=cols):
        chunks.append(ch[ch[code_cols].isin(CVS_INDUSTRY).any(axis=1)])
    out = pd.concat(chunks, ignore_index=True)
    out.to_csv(cache, index=False, encoding="utf-8-sig")
    return out


def load_tgos_results(kind: str = "closed") -> pd.DataFrame:
    """回收該 kind 的 TGOS 結果檔:展開多筆候選、剔除配額錯誤、每 id 取最佳候選。

    超過每日 1 萬筆上限的批次**仍會回傳一個看似正常的結果檔**,只是
    Response_Address 是「已超過比對筆數限制…」且無座標。不濾掉的話這些 id
    會被當成「已處理」而永遠不再重送。
    """
    tgos_dir, _ = TGOS[kind]
    files = sorted(tgos_dir.glob("*.csv")) if tgos_dir.exists() else []
    if not files:
        return pd.DataFrame(columns=["id", "Address", "Response_Address",
                                     "lon", "lat", "score"])
    res = pd.concat([_read_result(p, i) for i, p in enumerate(files)],
                    ignore_index=True)
    res = res[~res["Response_Address"].fillna("").str.contains("超過比對筆數限制")]
    res = (res.sort_values(["id", "score"], ascending=[True, False])
              .drop_duplicates(subset="id", keep="first"))
    x = pd.to_numeric(res["Response_X"], errors="coerce")
    y = pd.to_numeric(res["Response_Y"], errors="coerce")
    res = res[x.notna() & y.notna()].copy()
    res["lon"], res["lat"] = to_wgs84(x[res.index], y[res.index])
    return res[["id", "Address", "Response_Address", "lon", "lat", "score"]]


def prepare_tgos_upload(kind: str = "open") -> None:
    """產生稅籍地址的 TGOS 批次上傳檔,供把驗證從鄉鎮級推進到村里級。

    鄉鎮級只有 368 個觀測、且鄉鎮遠大於門市集水區,對選點結論的解析度不足。
    村里級需要每筆稅籍地址的座標,而稅籍檔只有地址 → 走與 OK mart 同一條
    TGOS 批次比對路徑(網頁上傳、email 回收),故此處只產檔不定位。

    可重複執行:已定位的 id 會被略過,只產出還缺的批次,以配合每日筆數上限。
    """
    tgos_dir, idmap = TGOS[kind]
    prefix = f"taxreg_{kind}_tgos_upload"
    tax = extract_cvs_from_taxreg(kind).reset_index(drop=True)
    tax.insert(0, "id", range(1, len(tax) + 1))
    tax[["id", "統一編號", "營業人名稱", "營業地址", "設立日期"]].to_csv(
        idmap, index=False, encoding="utf-8-sig")

    done = load_tgos_results(kind)
    up = pd.DataFrame({"id": tax["id"],
                       "Address": tax["營業地址"].map(clean_addr),
                       "Response_Address": "", "Response_X": "", "Response_Y": ""})
    up = up[~up["id"].isin(set(done["id"]))]
    exact = int((done["score"] == 2).sum()) if len(done) else 0
    print(f"[{KINDS[kind][2]}] 稅籍 {len(tax):,} 筆:已定位 {len(done):,}"
          f"(門牌完全一致 {exact:,}),待送 {len(up):,}")

    for p in sorted(INTERIM.glob(f"{prefix}_*.csv")):
        p.unlink()          # 留著舊批次檔會讓人把已定位的 id 再送一次、白白吃掉配額
    if not len(up):
        print("全部已定位,無需再送。")
        return
    # 只產「下一批」一個檔:配額是每日制,一次給多檔只會讓超額的批次整批作廢。
    ch = up.iloc[:TGOS_CHUNK]
    # TGOS 只檢查「欄位數量」,不會告訴你是哪一列壞掉:地址裡殘留一個逗號就會
    # 讓整檔在上傳時被退回。clean_addr 已負責清除,這裡再擋一次以免日後改壞。
    bad = ch[ch["Address"].str.contains(r"[,，]", regex=True)]
    assert bad.empty, f"地址殘留逗號,TGOS 會退整檔:\n{bad[['id', 'Address']]}"
    p = INTERIM / f"{prefix}_{ch['id'].iat[0]:05d}_{ch['id'].iat[-1]:05d}.csv"
    ch.to_csv(p, index=False, encoding="utf-8-sig")
    print(f"[written] {p} ({len(ch):,} 筆)")
    print(f"→ 上傳 https://www.tgos.tw/TGOS/Addr/addrCompare,結果存 {tgos_dir},"
          f"再跑一次本指令取得下一批(還剩 {len(up) - len(ch):,} 筆)")


def town_panel() -> pd.DataFrame:
    """鄉鎮級面板:人口、人口加權 demand_score。"""
    g = gpd.read_parquet(PROCESSED / "village_master.parquet")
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


def fit_nb(y: np.ndarray, X: np.ndarray | None, logpop: np.ndarray,
           groups: np.ndarray | None = None):
    """負二項 GLM,log(人口) 為 offset。X=None 為 offset-only 虛無模型。

    groups 給了就改用 cluster-robust 共變異數(點估計與 llf 完全不變,只換
    標準誤);村里級用得到,因相鄰村里殘差相關會讓預設 SE 低估。
    """
    M = sm.add_constant(X) if X is not None else np.ones((len(y), 1))
    mod = sm.GLM(y, M, family=sm.families.NegativeBinomial(alpha=1.0),
                 offset=logpop)
    if groups is None:
        return mod.fit()
    return mod.fit(cov_type="cluster", cov_kwds={"groups": groups})


def _lr(m_small, m_big, df: int = 1):
    chi2 = 2 * (m_big.llf - m_small.llf)
    return chi2, stats.chi2.sf(chi2, df)


def report(name: str, y: np.ndarray, z: np.ndarray, logpop: np.ndarray,
           rate: np.ndarray, sat: np.ndarray | None = None, unit: str = "鄉鎮"):
    """sat = 期初供給飽和度(標準化 log 每萬人店數);給了就多跑一個控制飽和的模型。"""
    m0 = fit_nb(y, None, logpop)
    m1 = fit_nb(y, z.reshape(-1, 1), logpop)
    chi2, p = _lr(m0, m1)
    rho, prho = stats.spearmanr(z, rate)
    print(f"\n=== {name} ===")
    print(f"  總量 {y.sum():,.0f} 家 / {len(y):,} {unit};每萬人中位 {np.median(rate):.2f}")
    print(f"  [M1] ~ demand              β = {m1.params[1]:+.4f}"
          f"  (×{np.exp(m1.params[1]):.3f}/SD)  LR χ²={chi2:.1f}, p={p:.3g}")
    print(f"       Spearman(demand, 每萬人店數) ρ = {rho:+.3f}(p = {prho:.3g})")
    row = {"criterion": name, "total": float(y.sum()), "n_unit": int(len(y)),
           "m1_beta_demand": float(m1.params[1]),
           "m1_se_demand": float(m1.bse[1]), "m1_lr_chi2": float(chi2),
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


def report_closure_rate(n_closed: np.ndarray, n_open: np.ndarray,
                        z: np.ndarray) -> dict:
    """歇業率 ~ demand_score:二項 GLM(logit),分母為歷來登記過的店數。

    這一項與 stock/flow 問的不是同一件事。stock 問「業者開在哪」,
    歇業率問「開了以後收不收得掉」——需求高的地方若歇業率同時較低,
    才能說 demand_score 抓到的是可持續的需求,而不只是熱鬧。
    """
    n_ever = n_closed + n_open
    ok = n_ever > 0
    endog = np.column_stack([n_closed[ok], n_open[ok]])
    fam = sm.families.Binomial()
    m0 = sm.GLM(endog, np.ones((ok.sum(), 1)), family=fam).fit()
    m1 = sm.GLM(endog, sm.add_constant(z[ok].reshape(-1, 1)), family=fam).fit()
    chi2, p = _lr(m0, m1)
    rate = n_closed[ok] / n_ever[ok]
    rho, prho = stats.spearmanr(z[ok], rate)
    print("\n=== closure rate:歷來歇業 / 歷來登記 ===")
    print(f"  {ok.sum():,} 個鄉鎮有登記紀錄;歇業率中位 {np.median(rate):.3f}")
    print(f"  [M1] logit(歇業率) ~ demand   β = {m1.params[1]:+.4f}"
          f"  (OR {np.exp(m1.params[1]):.3f}/SD)  LR χ²={chi2:.1f}, p={p:.3g}")
    print(f"       Spearman(demand, 歇業率) ρ = {rho:+.3f}(p = {prho:.3g})")
    return {"criterion": "closure_rate:歷來歇業/歷來登記",
            "total": float(n_closed.sum()), "n_unit": int(ok.sum()),
            "m1_beta_demand": float(m1.params[1]),
            "m1_se_demand": float(m1.bse[1]), "m1_lr_chi2": float(chi2),
            "m1_lr_p": float(p), "spearman_rho": float(rho),
            "spearman_p": float(prho), "aic_null": float(m0.aic),
            "aic_m1": float(m1.aic)}


def prep_kind(kind: str, keys: set[str]) -> pd.DataFrame:
    """讀某一狀態的稅籍超商,接上鄉鎮、解析設立年、正規化地址。"""
    tax = extract_cvs_from_taxreg(kind)
    tax["key"] = assign_town(tax["營業地址"], keys)
    m = tax["key"].notna()
    print(f"[{KINDS[kind][2]}] 超商 {len(tax):,} 筆,"
          f"鄉鎮比對成功 {m.sum():,}({m.mean():.1%})")
    tax = tax[m].copy()
    tax["roc_year"] = pd.to_numeric(_norm(tax["設立日期"]).str[:3], errors="coerce")
    tax["addr_n"] = _norm(tax["營業地址"])
    return tax


def main():
    town = town_panel()
    keys = set(town["key"])
    op = prep_kind("open", keys)
    cl = prep_kind("closed", keys)
    sp = prep_kind("susp", keys)

    # 「新設」須是新地點:同址在期初前已有登記(不論現在是否還在營)者多為
    # 換約/改組重新登記,或接手已收掉的店面,兩者都不是「開拓新地點」。
    pre_addr = (set(op.loc[op["roc_year"] < FLOW_FROM_ROC, "addr_n"])
                | set(cl.loc[cl["roc_year"] < FLOW_FROM_ROC, "addr_n"]))
    recent = op["roc_year"] >= FLOW_FROM_ROC
    is_new = recent & ~op["addr_n"].isin(pre_addr)
    print(f"民國 {FLOW_FROM_ROC}+ 登記且在營 {recent.sum():,} 筆,"
          f"排除同址舊登記 {(recent & ~is_new).sum():,} 筆 → 新地點 {is_new.sum():,} 筆")

    counts = {
        "n_stock": op.groupby("key").size(),
        "n_closed": cl.groupby("key").size(),
        "n_susp": sp.groupby("key").size(),
        "n_flow": op[is_new].groupby("key").size(),
        # 期初供給:民國 110 年前設立且仍在營。與 flow 有時序先後,避免用含
        # flow 的當期存量當解釋變數(新店本身就計入 stock,會內生)。
        "n_pre": op[op["roc_year"] < FLOW_FROM_ROC].groupby("key").size(),
    }
    t = town.copy()
    for name, s in counts.items():
        t = t.join(s.rename(name), on="key")
    t[list(counts)] = t[list(counts)].fillna(0)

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
            ("n_flow", f"flow:民國 {FLOW_FROM_ROC}–115 年新設且存活", sat),
            ("n_closed", "closure:歷來已歇業超商", None)]:
        y = t[col].to_numpy(dtype=float)
        rows.append(report(label, y, z, logpop, y / pop * 1e4, sat=s))
    rows.append(report_closure_rate(t["n_closed"].to_numpy(dtype=float),
                                    t["n_stock"].to_numpy(dtype=float), z))

    for col in ("n_stock", "n_flow", "n_pre", "n_closed"):
        t[col.replace("n_", "") + "_per_10k"] = t[col] / pop * 1e4
    t["n_ever"] = t["n_stock"] + t["n_closed"]
    t["closure_rate"] = np.where(t["n_ever"] > 0, t["n_closed"] / t["n_ever"], np.nan)
    t["demand_z"] = z
    t["saturation_z"] = sat
    out = t[["COUNTYNAME", "TOWNNAME", "population", "n_village", "demand_score",
             "demand_z", "n_stock", "n_pre", "n_flow", "n_closed", "n_susp",
             "n_ever", "closure_rate", "stock_per_10k", "pre_per_10k",
             "flow_per_10k", "closed_per_10k", "saturation_z"]]
    out.to_csv(PROCESSED / "taxreg_town_validation.csv",
               index=False, encoding="utf-8-sig")
    pd.DataFrame(rows).to_csv(PROCESSED / "taxreg_validation_stats.csv",
                              index=False, encoding="utf-8-sig")
    print(f"\n[written] {PROCESSED / 'taxreg_town_validation.csv'}")
    print(f"[written] {PROCESSED / 'taxreg_validation_stats.csv'}")


if __name__ == "__main__":
    if "--tgos" in sys.argv:
        i = sys.argv.index("--tgos")
        kind = sys.argv[i + 1] if len(sys.argv) > i + 1 else "open"
        prepare_tgos_upload(kind)
    else:
        main()
