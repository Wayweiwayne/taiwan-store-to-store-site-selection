# -*- coding: utf-8 -*-
"""§1f 離散時間 hazard:需求低的地方,店是不是真的比較容易關?

前三個效標問的都是「哪裡有店」——stock 是現況存量、flow 是近年新設、closure 是
歷來累積歇業數。三個都是**橫斷面計數**,而且 closure 那一項有個沒解掉的內生性:
一個鄉鎮的累積歇業數當然隨它歷來開過幾家店走,所以「歇業數隨需求上升」有一部分
只是「開過的店比較多」。§1d 已經用歇業**率**(分母 = 歷來登記數)壓過一次,
但那仍是把幾十年的事件全部壓成一個比例,沒有時間維度。

多期在營檔給了時間維度。把資料改成 **person-period**:每一筆(統編 × 期間),
只要這家店在期初還在營,它就在該期間「暴露於風險」,結果是它在期末還在不在。
這樣問的是**條件風險**——「已經開在那裡的店,下一期活不活得下來」,
分母自動就是暴露者本身,前面那個內生性不見了。

三件事要一起放進模型才有意義:

期間虛擬變數 = 基準 hazard。
    三個期間長度不等(18.4 / 11.9 / 8.2 個月),期間越長退場機率當然越高。
    期間虛擬變數把這段吸收掉,不必假設 hazard 的函數形式。

店齡。
    退場風險強烈隨店齡變化(新店早夭、老店穩定),而店齡又跟地點的需求相關
    (需求高的地方新店多)。不控制會把年齡效應誤讀成需求效應。

期初供給飽和度。
    §1a 的 flow 效標就是在控制這一項之後失去顯著性。同一個控制在這裡必須照做,
    否則「需求高的地方退場多」可能只是「需求高的地方店本來就密」。

⚠ 「退場」= 離開在營檔,含停業、統編變更、遷址跨稽徵所,不等於歇業(見 §1e′)。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from config import PROCESSED
from taxreg_editions import EDITIONS, extract
from validate_taxreg import _norm, assign_town, town_panel
from validate_taxreg_purity import CHAIN, label_brand

# 民國轉西元後的設立年份;稅籍設立日期為 7 碼 YYYMMDD
ROC_OFFSET = 1911


def person_periods() -> pd.DataFrame:
    """(統編 × 期間)的暴露—結果表:期初在營者,期末還在不在。"""
    eds = {d: extract(d, p) for d, p in EDITIONS}
    dates = [d for d, _ in EDITIONS]
    t = town_panel()
    keys = set(t["key"])

    rows = []
    for i, (a, b) in enumerate(zip(dates, dates[1:])):
        cur, nxt = eds[a], set(eds[b]["統一編號"])
        # 之後任一期又出現 = 停業復業或統編暫時脫檔,不是退場;單獨標記供敏感度檢定
        later = set().union(*(set(eds[d]["統一編號"]) for d in dates[i + 2:])) \
            if i + 2 < len(dates) else set()
        f = pd.DataFrame({
            "統一編號": cur["統一編號"].to_numpy(),
            "period": a + "→" + b,
            "period_idx": i,
            "months": (pd.Timestamp(b) - pd.Timestamp(a)).days / 30.44,
            "brand": label_brand(cur["營業人名稱"]).to_numpy(),
            "key": assign_town(cur["營業地址"], keys).to_numpy(),
            "roc_year": pd.to_numeric(_norm(cur["設立日期"]).str[:3],
                                      errors="coerce").to_numpy(),
        })
        f["exit"] = (~f["統一編號"].isin(nxt)).astype(int)
        f["reappear"] = f["統一編號"].isin(later) & (f["exit"] == 1)
        f["age"] = pd.Timestamp(a).year - (f["roc_year"] + ROC_OFFSET)
        rows.append(f)

    pp = pd.concat(rows, ignore_index=True)
    pp["is_chain"] = pp["brand"].isin(CHAIN)

    # 期初供給飽和度:同一期、同一鄉鎮的在營超商數 / 萬人。必須用**期初**的存量,
    # 用期末會把結果(退場)倒灌進解釋變數。
    sat = (pp.groupby(["period_idx", "key"]).size()
             .rename("n_start").reset_index())
    pp = pp.merge(sat, on=["period_idx", "key"], how="left")
    pp = pp.merge(t[["key", "demand_score", "population"]], on="key", how="left")
    pp["sat"] = pp["n_start"] / (pp["population"] / 1e4)
    return pp


def fit(df: pd.DataFrame, with_sat: bool, label: str) -> dict:
    """logit(exit) ~ demand_z + 期間 + log(1+店齡) [+ 飽和度];鄉鎮層 cluster-robust。

    同一鄉鎮的店共享商圈、租金與地方經濟衝擊,殘差必然相關;不 cluster 會嚴重
    低估 SE(§1c 在村里級量到膨脹 2.22 倍)。
    """
    d = df.dropna(subset=["demand_z", "age", "sat"]).copy()
    cols = {"demand_z": d["demand_z"], "log_age": np.log1p(d["age"].clip(lower=0))}
    for i in sorted(d["period_idx"].unique())[1:]:
        cols[f"period_{i}"] = (d["period_idx"] == i).astype(float)
    if with_sat:
        cols["sat_z"] = ((d["sat"] - d["sat"].mean()) / d["sat"].std())
    X = sm.add_constant(pd.DataFrame(cols).to_numpy())
    m = sm.GLM(d["exit"].to_numpy(), X, family=sm.families.Binomial()).fit(
        cov_type="cluster", cov_kwds={"groups": d["key"].to_numpy()})
    b, se, p = m.params[1], m.bse[1], m.pvalues[1]
    # 虛無結果只有附上區間才有資訊:要能說「排除掉多大的效果」,而不是「沒測到」。
    lo, hi = np.exp(b - 1.96 * se), np.exp(b + 1.96 * se)
    ja = list(cols).index("log_age") + 1
    print(f"  [{label}] n = {len(d):,} 店期、退場 {int(d['exit'].sum()):,}"
          f"  β_demand = {b:+.4f}(SE {se:.4f})"
          f"  OR = {np.exp(b):.3f}/SD [{lo:.3f}, {hi:.3f}]  p = {p:.3g}")
    row = {"model": label, "n_obs": len(d), "n_exit": int(d["exit"].sum()),
           "beta_demand": float(b), "se_demand": float(se), "p_demand": float(p),
           "or_demand": float(np.exp(b)), "or_lo": float(lo), "or_hi": float(hi),
           "with_sat": with_sat,
           # 同一條式子裡店齡的效果,是「這個模型測得到東西」的內部憑證:
           # 若連公認強的店齡梯度都測不出來,虛無就該歸因於檢力而不是效果不存在。
           "beta_log_age": float(m.params[ja]), "p_log_age": float(m.pvalues[ja])}
    if with_sat:
        j = list(cols).index("sat_z") + 1
        row |= {"beta_sat": float(m.params[j]), "p_sat": float(m.pvalues[j])}
        print(f"           期初飽和度 β = {m.params[j]:+.4f}(p = {m.pvalues[j]:.3g})"
              f";log(店齡) β = {m.params[ja]:+.4f}(p = {m.pvalues[ja]:.3g})")
    return row


def main() -> None:
    pp = person_periods()
    ok = pp["key"].notna()
    print(f"person-period {len(pp):,} 筆(統編 × 期間);鄉鎮比對成功 "
          f"{ok.sum():,}({ok.mean():.1%})")
    pp = pp[ok].copy()
    pp["demand_z"] = ((pp["demand_score"] - pp["demand_score"].mean())
                      / pp["demand_score"].std())

    print("\n=== 各期間的粗退場率(基準 hazard,期間長度不等故必須控制)===")
    g = pp.groupby("period").agg(暴露=("exit", "size"), 退場=("exit", "sum"),
                                 月數=("months", "first"))
    g["退場率"] = g["退場"] / g["暴露"]
    g["月化"] = g["退場率"] / g["月數"]
    print(g.to_string(float_format=lambda x: f"{x:.4f}"))

    print("\n=== 描述:退場率 × demand_score 五分位(連鎖 / 獨立分開)===")
    pp["q"] = pd.qcut(pp["demand_z"], 5, labels=[1, 2, 3, 4, 5])
    tab = pp.pivot_table(index="q", columns="is_chain", values="exit",
                         aggfunc=["size", "mean"], observed=True)
    tab.columns = [f"{'連鎖' if b else '獨立'}_{'n' if a == 'size' else '退場率'}"
                   for a, b in tab.columns]
    print(tab.to_string(float_format=lambda x: f"{x:,.4f}"))

    # 與 §1 的 closure 效標(ρ = +0.62)做同尺度對照。closure 量的是**歷來累積**
    # 歇業數,這裡量的是 2023–26 的**條件**退場率;兩者若不同號,問題出在
    # 「累積計數」與「當期風險」是兩件事,不是其中一個算錯。
    tw = (pp.groupby("key").agg(暴露=("exit", "size"), 退場=("exit", "sum"),
                                demand_z=("demand_z", "first")).reset_index())
    tw["exit_rate"] = tw["退場"] / tw["暴露"]
    tw = tw[tw["暴露"] >= 20]
    rho, prho = stats.spearmanr(tw["demand_z"], tw["exit_rate"])
    print(f"\n=== 鄉鎮級對照({len(tw)} 個暴露 ≥ 20 店期的鄉鎮)===")
    print(f"  Spearman(demand_z, 2023–26 退場率) ρ = {rho:+.3f}(p = {prho:.3g})")
    print("  對照 §1 的 closure 效標(歷來累積歇業數)ρ = +0.62、p = 1.1e-08")

    print("\n=== 離散時間 hazard(logit,鄉鎮層 cluster-robust)===")
    out = []
    for name, sub in (("全體", pp), ("連鎖", pp[pp["is_chain"]]),
                      ("獨立/其他", pp[~pp["is_chain"]]),
                      ("連鎖扣掉 OK", pp[pp["is_chain"] & (pp["brand"] != "OK")])):
        for sat in (False, True):
            out.append(fit(sub, sat, f"{name}{'+飽和度' if sat else ''}"))

    # 敏感度:把「消失後又回來」剔掉。這些是停業復業或統編暫時脫檔,不是真退場。
    n_re = int(pp["reappear"].sum())
    print(f"\n=== 敏感度:剔除 {n_re:,} 筆「消失後又回來」 ===")
    out.append(fit(pp[~pp["reappear"]], True, "全體(剔除復業)+飽和度"))

    res = pd.DataFrame(out)
    p = PROCESSED / "exit_hazard.csv"
    res.to_csv(p, index=False, encoding="utf-8-sig")
    print(f"\n[written] {p}")


if __name__ == "__main__":
    main()
