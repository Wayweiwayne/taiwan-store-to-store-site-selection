# -*- coding: utf-8 -*-
"""效標純度檢定:稅籍「便利商店」裡有 43% 不是連鎖超商,效標還算數嗎?

`validate_taxreg.py` 用行業代號 4711xx 當外部效標,但這個代號涵蓋所有
「便利商店」型態的營業登記,實際點名下去只有一半掛得上連鎖招牌:

    在營 24,488 家 = 四大連鎖 13,480(55.0%)+ 其他連鎖 492 + 獨立店 10,516

而蝦皮店到店依附的是**連鎖通路**(7-11、全家、萊爾富、OK),不是巷口的
獨立商行。若 stock 效標 ρ=+0.52 主要由那 10,516 家獨立店撐起來,那它測到的
是「零售活動強度」而非「連鎖通路展店決策」,效標與待驗證對象就不對盤。

故把三個稅籍檔各自拆成連鎖/獨立兩個子集,分別重跑同一組模型,比較:
  β_連鎖 明顯較大 → 效標更貼近店到店場景,原結論加強
  兩者相近         → demand_score 抓的是通用零售需求,誠實寫進限制
  β_獨立 較大      → 警訊,需說明 demand_score 可能偏向街邊零售而非連鎖選址

品牌辨識靠 `營業人名稱`。連鎖店多以「總公司+分公司/門市」登記,名稱直接帶
品牌;抽樣核對過 1,264 筆地址對得上的 7-11 門市,92% 登記名義含「統一超商」,
其餘 8% 是加盟主自己的商號(信義玉山商行等)→ 本法會低估連鎖、高估獨立,
是保守的方向。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from config import PROCESSED
from validate_taxreg import (FLOW_FROM_ROC, KINDS, extract_cvs_from_taxreg,
                             prep_kind, report, report_closure_rate,
                             town_panel)

# OK 超商的登記主體在民國 108 年前後由「來來超商」更名為「富達零售」。
# 更名時仍在營的分公司隨主體改名,早已收掉的則留著舊名 → 舊名 1,615 筆全在
# 已歇業檔、新名 364 筆全在在營檔(在營 364 vs 自建爬取 366,對得上)。
# 漏掉任一個都會讓 OK 整條通路從效標裡消失。
CHAIN = {
    "統一超商": "統一超商",
    "全家": "全家便利商店",
    "萊爾富": "萊爾富",
    "OK": "來來超商|富達零售",
}
# 福客多民國 94 年被全家併購、美廉社是量販型態,兩者都不是店到店通路,
# 但也不是「巷口獨立商行」。單獨列出以免污染任一邊。
OTHER_CHAIN = "福客多|美廉社|三商家購"


def label_brand(name: pd.Series) -> pd.Series:
    n = name.astype(str)
    out = pd.Series("獨立/其他", index=n.index, dtype="object")
    out[n.str.contains(OTHER_CHAIN, regex=True)] = "其他連鎖"
    for brand, pat in CHAIN.items():          # 連鎖後設,優先於其他連鎖
        out[n.str.contains(pat, regex=True)] = brand
    return out


def composition() -> pd.DataFrame:
    """各稅籍檔的品牌組成表,供報告引用。"""
    rows = {}
    for kind, (_, _, label) in KINDS.items():
        b = label_brand(extract_cvs_from_taxreg(kind)["營業人名稱"])
        rows[label] = b.value_counts()
    out = pd.DataFrame(rows).fillna(0).astype(int)
    order = list(CHAIN) + ["其他連鎖", "獨立/其他"]
    return out.reindex([i for i in order if i in out.index])


def main():
    town = town_panel()
    keys = set(town["key"])
    tax = {k: prep_kind(k, keys) for k in ("open", "closed")}
    for d in tax.values():
        d["brand"] = label_brand(d["營業人名稱"])
        d["grp"] = np.where(d["brand"].isin(CHAIN), "連鎖", "獨立/其他")

    print("\n=== 品牌組成(全國,未限鄉鎮比對成功) ===")
    comp = composition()
    print(comp.to_string())
    comp.to_csv(PROCESSED / "taxreg_brand_composition.csv", encoding="utf-8-sig")

    op, cl = tax["open"], tax["closed"]
    # flow 的「新地點」判準與主分析一致:同址在期初前已有登記者不算新開拓。
    # 判斷同址時**不分子集**——連鎖接手獨立店的舊店面同樣不是新地點。
    pre_addr = set(pd.concat([op.loc[op["roc_year"] < FLOW_FROM_ROC, "addr_n"],
                              cl.loc[cl["roc_year"] < FLOW_FROM_ROC, "addr_n"]]))

    t = town[town["population"] > 0].copy()
    for g in ("連鎖", "獨立/其他"):
        o, c = op[op["grp"] == g], cl[cl["grp"] == g]
        new = o[(o["roc_year"] >= FLOW_FROM_ROC) & ~o["addr_n"].isin(pre_addr)]
        for col, s in [("stock", o.groupby("key").size()),
                       ("closed", c.groupby("key").size()),
                       ("flow", new.groupby("key").size()),
                       ("pre", o[o["roc_year"] < FLOW_FROM_ROC].groupby("key").size())]:
            t = t.join(s.rename(f"{col}_{g[:2]}"), on="key")
    cnt = [c for c in t.columns if c.split("_")[0] in
           ("stock", "closed", "flow", "pre")]
    t[cnt] = t[cnt].fillna(0)
    t = t.reset_index(drop=True)

    z = ((t["demand_score"] - t["demand_score"].mean())
         / t["demand_score"].std()).to_numpy()
    pop = t["population"].to_numpy()
    logpop = np.log(pop)

    rows = []
    for g in ("連鎖", "獨立/其他"):
        sfx = g[:2]
        sat_raw = np.log1p(t[f"pre_{sfx}"].to_numpy() / pop * 1e4)
        sat = (sat_raw - sat_raw.mean()) / sat_raw.std()
        print(f"\n{'━' * 62}\n■ 子集:{g}\n{'━' * 62}")
        for col, label, s in [
                ("stock", "stock:在營", None),
                ("flow", f"flow:民國 {FLOW_FROM_ROC}+ 新設且存活", sat),
                ("closed", "closure:歷來已歇業", None)]:
            y = t[f"{col}_{sfx}"].to_numpy(dtype=float)
            r = report(f"[{g}] {label}", y, z, logpop, y / pop * 1e4, sat=s)
            rows.append({"subset": g} | r)
        r = report_closure_rate(t[f"closed_{sfx}"].to_numpy(dtype=float),
                                t[f"stock_{sfx}"].to_numpy(dtype=float), z)
        rows.append({"subset": g} | r)

    t["demand_z"] = z
    for c in cnt:
        t[c + "_per_10k"] = t[c] / pop * 1e4
    t.drop(columns="key").to_csv(PROCESSED / "taxreg_purity_town.csv",
                                 index=False, encoding="utf-8-sig")
    st = pd.DataFrame(rows)
    st.to_csv(PROCESSED / "taxreg_purity_stats.csv",
              index=False, encoding="utf-8-sig")

    print(f"\n{'=' * 62}\n對照表:β_demand(每 1 SD 需求的倍率)\n{'=' * 62}")
    st["crit"] = st["criterion"].str.replace(r"^\[.*?\]\s*", "", regex=True)
    piv = st.pivot(index="crit", columns="subset", values="m1_beta_demand")
    rho = st.pivot(index="crit", columns="subset", values="spearman_rho")
    for c in piv.index:
        a, b = piv.loc[c, "連鎖"], piv.loc[c, "獨立/其他"]
        print(f"  {c:34s}連鎖 β={a:+.3f} ρ={rho.loc[c, '連鎖']:+.3f}"
              f"   |   獨立 β={b:+.3f} ρ={rho.loc[c, '獨立/其他']:+.3f}")
    print(f"\n[written] {PROCESSED / 'taxreg_purity_town.csv'}")
    print(f"[written] {PROCESSED / 'taxreg_purity_stats.csv'}")


if __name__ == "__main__":
    main()
