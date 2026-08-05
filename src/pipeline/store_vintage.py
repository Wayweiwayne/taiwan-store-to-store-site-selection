# -*- coding: utf-8 -*-
"""展店年代結構:這個產業還在擴張,還是已經在原地汰換?

§1a 得到一個需要解釋的結果——**近年連鎖超商的展店落點與需求分數無關**。
最自然的解釋是「網路已近飽和,新店多是汰換而非擴張」,但那只是說法,可以量。

稅籍檔沒有歇業日期,卻有**設立日期**;而一筆登記若已結束,它會出現在已歇業檔,
否則出現在在營檔。因此**兩檔相加 = 歷來進場的完整世代表**,可以算兩件事:

  進場曲線   每個民國年新登記幾家(不受存活者偏誤影響:死掉的在另一個檔裡)
  世代存活率 該年進場者至今仍在營的比率(**同世代內**比較連鎖 vs 獨立才有意義,
             因為越晚進場曝險時間越短,跨世代直接比會被右設限誤導)

輸出 data/processed/store_vintage.csv(年 × 群組)與 store_vintage_brand.csv。

⚠ 「設立日期」是該筆**稅籍登記**的起始日,不等於該地點第一次開店的日期:
   遷址、改組、分公司重編都會產生新登記。故本章談的是「登記進場」,不是「開店」。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from config import PROCESSED
from validate_taxreg import _norm, extract_cvs_from_taxreg
from validate_taxreg_purity import CHAIN, label_brand

YEAR_FROM, YEAR_TO = 80, 115      # 民國;115 為快照當年,尚未滿年
SNAPSHOT_ROC = 115


def entries() -> pd.DataFrame:
    """歷來進場的完整世代表:在營 + 已歇業,含品牌與設立年。"""
    fr = []
    for kind, alive in (("open", True), ("closed", False)):
        d = extract_cvs_from_taxreg(kind)
        fr.append(pd.DataFrame({
            "roc_year": pd.to_numeric(_norm(d["設立日期"]).str[:3], errors="coerce"),
            "brand": label_brand(d["營業人名稱"]),
            "alive": alive}))
    e = pd.concat(fr, ignore_index=True)
    e["grp"] = np.where(e["brand"].isin(CHAIN), "連鎖", "獨立/其他")
    return e


def main() -> None:
    e = entries()
    print(f"歷來進場登記 {len(e):,} 筆(在營 {e['alive'].sum():,} / "
          f"已歇業 {(~e['alive']).sum():,});設立年 民國 "
          f"{e['roc_year'].min():.0f}–{e['roc_year'].max():.0f}")

    w = e[e["roc_year"].between(YEAR_FROM, YEAR_TO)].copy()
    t = (w.pivot_table(index="roc_year", columns="grp", values="alive",
                       aggfunc=["size", "sum"]).fillna(0))
    t.columns = [f"{b}_{a}" for a, b in t.columns]
    out = pd.DataFrame(index=t.index)
    for g, tag in (("連鎖", "chain"), ("獨立/其他", "indep")):
        out[f"n_entry_{tag}"] = t[f"{g}_size"].astype(int)
        out[f"n_alive_{tag}"] = t[f"{g}_sum"].astype(int)
        out[f"survival_{tag}"] = out[f"n_alive_{tag}"] / out[f"n_entry_{tag}"]
    out = out.reset_index()
    out["roc_year"] = out["roc_year"].astype(int)
    out["partial_year"] = out["roc_year"] == SNAPSHOT_ROC
    out.to_csv(PROCESSED / "store_vintage.csv", index=False, encoding="utf-8-sig")

    print("\n=== 連鎖:歷年進場與世代存活率 ===")
    show = out[out["roc_year"].isin([85, 90, 95, 100, 105, 108, 110, 112, 114])]
    print(show[["roc_year", "n_entry_chain", "survival_chain",
                "n_entry_indep", "survival_indep"]]
          .to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    # 同世代比較才公允:越晚進場曝險越短,跨年直接比存活率會被右設限誤導。
    ratio = (out.set_index("roc_year").loc[85:112, "survival_chain"]
             / out.set_index("roc_year").loc[85:112, "survival_indep"])
    print(f"\n同世代存活率 連鎖 / 獨立:中位 {ratio.median():.2f} 倍"
          f"(民國 85–112,{(ratio > 1).sum()}/{len(ratio)} 個世代連鎖較高)")

    # 現存網路的「登記年齡」結構。沒有歇業日期就算不出淨成長,但可以算
    # 「現存的登記裡有多少是最近才發生的」——那是汰換強度的下界。
    recent = out[out["roc_year"].between(109, 114)]
    alive_chain = int(e.loc[e["grp"] == "連鎖", "alive"].sum())
    print(f"\n連鎖近 6 年(民國 109–114)平均每年進場 "
          f"{recent['n_entry_chain'].mean():.0f} 家;"
          f"這些世代至今仍在營 {recent['n_alive_chain'].sum():,} 家,"
          f"佔現存連鎖 {alive_chain:,} 家的 "
          f"{recent['n_alive_chain'].sum() / alive_chain:.1%}"
          f"\n  → 現存連鎖登記有近三分之一是最近 6 年才發生的。")

    # 這個量能去了哪裡?同一張世代表就回答得了:晚近世代的死亡速度不隨曝險時間遞增,
    # 反而在 111–112 年那兩批衝高——真正在開拓新市場的通路不會這樣。
    print("\n=== 晚近連鎖世代的早夭率(同一套計數規則,彼此可比) ===")
    late = out[out["roc_year"].between(109, 113)].copy()
    late["曝險年數"] = SNAPSHOT_ROC - late["roc_year"]
    late["已進歇業檔"] = 1 - late["survival_chain"]
    print(late[["roc_year", "n_entry_chain", "已進歇業檔", "曝險年數"]]
          .to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("  → 曝險更短的 111、112 年世代早夭率反而高於 110 年世代。"
          "\n  ⚠ 這條倒掛是 OK 一家造成的,見下表;無歇業日期,故只能比相對速率。")

    # 把上面那條倒掛按品牌拆開。合計看到的「晚近世代早夭率反而更高」若只出現在
    # 一個品牌身上,「這個產業在汰換而不是開拓」就不成立——那是那家的退場,
    # 不是全業界的飽和。多期在營檔(taxreg_editions.py)另從存量側驗證同一件事。
    cb = w[w["brand"].isin(CHAIN) & w["roc_year"].between(108, 113)]
    ent = cb.pivot_table(index="roc_year", columns="brand", values="alive",
                         aggfunc="size").fillna(0).astype(int)
    srv = cb.pivot_table(index="roc_year", columns="brand", values="alive",
                         aggfunc="mean")
    print("\n=== 同一條倒掛按品牌拆開:進場數 / 至今仍在營比率 ===")
    print("進場登記數")
    print(ent.to_string())
    print("\n至今仍在營比率")
    print(srv.to_string(float_format=lambda x: f"{x:.3f}"))
    print("  → 統一、全家、萊爾富的晚近世代存活率是**上升**的;倒掛只出現在 OK,"
          "\n     且 OK 民國 111–113 的進場數是 108–109 的 4–6 倍。"
          "\n  → 「近年進場多為汰換」在三家健康連鎖身上不成立(見 §1e′)。")
    cohort = pd.concat([ent.add_suffix("_進場"), srv.add_suffix("_存活")], axis=1)
    cohort.to_csv(PROCESSED / "store_vintage_brand_cohort.csv", encoding="utf-8-sig")

    b = (w.groupby("brand")
          .agg(n_entry=("alive", "size"), n_alive=("alive", "sum"),
               median_year=("roc_year", "median")))
    b["survival"] = b["n_alive"] / b["n_entry"]
    b = b.sort_values("n_entry", ascending=False)
    b.to_csv(PROCESSED / "store_vintage_brand.csv", encoding="utf-8-sig")
    print("\n=== 品牌別:歷來進場 → 現存 ===")
    print(b.to_string(float_format=lambda x: f"{x:,.3f}"))

    print(f"\n[written] {PROCESSED / 'store_vintage.csv'}")
    print(f"[written] {PROCESSED / 'store_vintage_brand.csv'}")
    print(f"[written] {PROCESSED / 'store_vintage_brand_cohort.csv'}")


if __name__ == "__main__":
    main()
