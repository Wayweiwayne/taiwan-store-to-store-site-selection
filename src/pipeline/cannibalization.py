# -*- coding: utf-8 -*-
"""選點清單的「這個增益是新的,還是從自己人身上搬過來的」風險欄。

densify.py 的貪婪加點最大化的是**缺口消除**——把高優先村里的人均可及 A 補到全台
中位。缺口只看 A 有沒有到中位,不問這些新增的 A 是從哪來的。而 E2SFCA 的 A 是
**人均**量:同一群人被兩家店服務,兩家的 R 都會被這群人稀釋。所以一個緊貼既有蝦皮
門市的新點,帳面上仍會抬高村里的 A(多了一條 R_k·W_ik),但真實世界裡它多半只是
把既有門市的取件量分掉,總服務人口幾乎沒動。清單上看不出這件事,是它最容易被誤用
的地方——比照 §1d 的 evidence 欄,這裡把它變成欄位。

⚠ densify 的貪婪其實已有**部分**的反重疊機制:村里一旦跨過中位就不再貢獻缺口,
   第二個點擺在旁邊拿不到分數。但那只擋住「兩個新點互相重疊」,擋不住「新點與**既有
   蝦皮門市**重疊」——既有門市的服務早就反映在 A0 裡,缺口函數對它是無感的。

兩個尺度,刻意分開:

  重疊人口比 overlap_pop
      Σ_i pop_i·W_ik·1[既有蝦皮 15 分內可及] / Σ_i pop_i·W_ik。
      分母就是 E2SFCA Step-1 的 R_k 分母(該點自身集水區人口),不另立標準。
      問的是「我要服務的人裡,有多少本來就搆得到蝦皮」。這是上界,偏保守:
      只要圈內有一家既有店就整格計入,不管那家遠在 14 分鐘外。

  分流比 divert_share(Huff 疊加)
      把村里 i 的蝦皮取件量按吸引力分配:新點吃下 W_ik/(W_ik+S_i),S_i = Σ_既有 W_ij。
      S_i > 0 的村里,新點吃到的每一分都是從既有門市嘴裡挖的;S_i = 0 的村里則是
      淨新增。divert_share = 前者 / 全部吃下量。既有門市越遠(S_i 越小)新點越佔優,
      分流就越低——這是 overlap_pop 分不出來的那一層。

  淨新增服務人口 net_new_pop = Σ_i pop_i·W_ik/(W_ik+S_i)·1[S_i = 0](人)
      絕對量,不是比例。比例高但母數小的點,實務上不值得開。

  最痛既有店量損比 max_hit / 分流量加權負載 hit_load_pct(見 store_impact)
      前三個量在西部平原全部飽和(93% 村里 15 分內都有蝦皮 → 分流比 = 1.000),
      真正還有鑑別力的是「量掉在哪一家、那一家忙不忙」。

⚠ 淨新增 = 0 **不等於**這個點沒價值,這條界線必須守住,否則就是打稻草人。
   加密鏡頭本來針對的就是「已覆蓋但人均不足」(林口型),它要的是**減壓**而不是
   擴大覆蓋——分流一家爆量的店正是目的。所以分級不能只看 net_new_pop,一定要問
   被分流的那家忙不忙:忙 = 減壓、不忙 = 把客人搬到隔壁。

MCLP 清單一併算,當對照組:那是「絕對覆蓋不足」鏡頭選出來的點,照定義附近沒有
蝦皮,分流應該接近 0。若不是,就是這支程式或那份清單有問題。

⚠ Huff 分配是**行為假設**,不是量測。真實取件會受店型、營業時間、順路與否影響,
   本專案沒有取件量資料可校準。故 divert_share 只能當**相對排序**用,不要當成
   「會掉幾成業績」的預測值。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import sparse, stats
from sklearn.neighbors import BallTree

from config import PROCESSED
from accessibility import (EARTH_KM, MODES, build_weights, coverage_metrics,
                           load_villages)

M = MODES["drive"]
LISTS = {"MCLP": ("mclp_sites.csv", "rank"),
         "加密": ("densify_sites.csv", "order"),
         "加密(原版)": ("densify_sites_deficit.csv", "order")}


def existing_pressure(vill: pd.DataFrame, shopee: pd.DataFrame) -> np.ndarray:
    """S_i = Σ_既有蝦皮 W_ij:村里 i 對既有蝦皮網絡的總吸引力(0 = 15 分內無店)。"""
    return np.asarray(build_weights(vill, shopee, M).sum(axis=1)).ravel()


def overlap_stats(vill: pd.DataFrame, sites: pd.DataFrame, S: np.ndarray,
                  shopee: pd.DataFrame) -> pd.DataFrame:
    """每個選點的重疊人口比、Huff 分流比、淨新增人口與最痛既有店量損比。"""
    Wc = build_weights(vill, sites, M)
    pop = vill["population"].to_numpy(float)
    C = Wc.tocoo()
    i, k, w = C.row, C.col, C.data

    raw = pop[i] * w                       # E2SFCA 集水區人口(未分配)
    huff = pop[i] * w / (w + S[i])         # Huff 分配後新點實際吃下的人口
    covered = S[i] > 0
    n = len(sites)

    def by_site(v):
        return np.bincount(k, weights=v, minlength=n)

    raw_all, huff_all = by_site(raw), by_site(huff)
    raw_cov, huff_cov = by_site(raw * covered), by_site(huff * covered)

    with np.errstate(divide="ignore", invalid="ignore"):
        out = pd.DataFrame({
            "catchment_pop": raw_all,
            "overlap_pop": np.where(raw_all > 0, raw_cov / raw_all, np.nan),
            "divert_share": np.where(huff_all > 0, huff_cov / huff_all, np.nan),
            "capture_pop": huff_all,
            "net_new_pop": huff_all - huff_cov,
        })
    out["nearest_shopee_min"] = coverage_metrics(sites, shopee, M)[0]
    return pd.concat([out, store_impact(vill, Wc, S, shopee)], axis=1)


def store_impact(vill, Wc, S, shopee) -> pd.DataFrame:
    """量損落到**哪一家**既有店身上。

    divert_share 幾乎是二元的:西部平原 93% 村里 15 分內都有蝦皮,只要集水區沒跨到
    山區,分流比就是 1.000。它答的其實是「集水區覆蓋比例」,不是「衝擊強度」——
    新點是貼著一家強店開、還是散在十家弱店的邊緣,divert_share 都給 1.000。

    強度要看被吃的那一方:把新點從村里 i 拿走的量 pop_i·W_ik/(W_ik+S_i),再依
    W_ij/S_i 分回各既有店 j,得 loss_j;除以該店現有量 vol_j = Σ_i pop_i·W_ij/S_i。
    取全清單中最痛的那一家,就是這個點的 max_hit。此量在 divert_share 飽和後仍有
    鑑別力。

    但 max_hit 高**不等於**壞。加密鏡頭要的就是「有店但人均不足」的減壓,分流一家
    爆量的店正是目的;分流一家本來就沒人的店才是浪費。兩者 max_hit 可以一樣高,
    差別只在被分流那家的負載,故必須一併給負載。

    ⚠ 負載不能取 max_hit 那一家的。max_hit = loss_j/vol_j 的分母就是負載,它**結構性
       地**挑出最小的店——用它的負載去代表「被分流對象忙不忙」會系統性偏低,把減壓
       誤判成浪費。故 hit_load_pct 改取**分流量加權**的平均負載百分位
       Σ_j loss_j·pct_j / Σ_j loss_j:量掉在哪家店身上,那家的忙碌程度就佔多少權重。
    """
    pop = vill["population"].to_numpy(float)
    We = build_weights(vill, shopee, M).tocsr()
    inv = np.where(S > 0, 1.0 / np.where(S > 0, S, 1.0), 0.0)
    H = sparse.diags(inv) @ We                      # H[i,j] = 既有店 j 分到村里 i 的比例
    vol = H.T @ pop                                 # 各既有店現有服務量

    Cc = Wc.tocoo()
    g = pop[Cc.row] * Cc.data / (Cc.data + S[Cc.row])
    G = sparse.csr_matrix((g, (Cc.row, Cc.col)), shape=Wc.shape)
    loss = (H.T @ G).tocsc()                        # 既有店 × 選點

    vol_pct = pd.Series(np.where(vol > 0, vol, np.nan)).rank(pct=True).to_numpy()

    n = Wc.shape[1]
    hit_max, hit_n = np.zeros(n), np.zeros(n, dtype=int)
    hit_load = np.full(n, np.nan)
    for k in range(n):
        col = loss[:, k].tocoo()
        if col.nnz == 0:
            continue
        r = col.data / np.where(vol[col.row] > 0, vol[col.row], np.nan)
        if np.isnan(r).all():
            continue
        hit_max[k] = np.nanmax(r)
        hit_n[k] = int(np.nansum(r >= 0.10))
        pct, wt = vol_pct[col.row], col.data
        ok = ~np.isnan(pct) & (wt > 0)
        if ok.any():
            hit_load[k] = np.average(pct[ok], weights=wt[ok])
    # 分流量再大,若攤在十幾家店上就是正常競爭;集中在一家才是換位
    return pd.DataFrame({"max_hit": hit_max, "hit_load_pct": hit_load,
                         "n_hit_10pct": hit_n})


def _sib_min(s: pd.DataFrame) -> np.ndarray:
    """清單內最近的另一個選點的行車分鐘(自己不算)。"""
    rad = np.radians(s[["lat", "lon"]].to_numpy())
    dist, _ = BallTree(rad, metric="haversine").query(rad, k=2)
    return dist[:, 1] * EARTH_KM * M["detour"] / M["speed"] * 60.0


def main() -> None:
    vill = load_villages()
    shopee = pd.read_csv(PROCESSED / "shopee_stores.csv").dropna(subset=["lon", "lat"])
    S = existing_pressure(vill, shopee)
    print(f"村里 {len(vill)};15 分車程內有既有蝦皮者 {int((S > 0).sum()):,}"
          f"({(S > 0).mean():.1%})")

    out = []
    for label, (fname, order_col) in LISTS.items():
        s = pd.read_csv(PROCESSED / fname, dtype={"VILLCODE": str})
        d = pd.concat([s.reset_index(drop=True),
                       overlap_stats(vill, s, S, shopee)], axis=1)
        d["list"] = label
        d["order"] = d[order_col]
        # 清單內部重疊:貪婪只在村里跨過中位後才罷手,兩個新點仍可能貼在一起
        d["nearest_sib_min"] = _sib_min(s)
        out.append(d)

    d = pd.concat(out, ignore_index=True)
    # 門檻取整數而非清單分位:分位會隨清單長度浮動,跨版本不可比,也不能對外解釋。
    # 0.30 = 一家既有店掉三成量;0.50 = 吃下的人有一半本來就在網內;
    # 0.70 = 被分流那家店的負載落在全體蝦皮門市前三成(還撐得住再分一次的門檻)。
    busy = d["hit_load_pct"] >= 0.70
    d["cannibalization"] = np.select(
        [(d["max_hit"] >= 0.30) & busy,
         d["max_hit"] >= 0.30,
         (d["divert_share"] >= 0.80) & (d["net_new_pop"] < 1_000) & ~busy,
         (d["divert_share"] >= 0.80) & (d["net_new_pop"] < 1_000),
         d["divert_share"] >= 0.80,
         d["divert_share"] >= 0.50],
        ["減壓:分流對象是高負載店,正是加密目的",
         "換位風險:分流對象本身不忙,等於把客人搬到隔壁",
         "增益薄:無淨新增,分流對象也不忙,建議降序",
         "減壓:無淨新增但分流對象高負載,可開",
         "高分流:淨增仍可觀,須併算既有店產能",
         "中分流:一半以上是淨新增"],
        default="低分流:多為淨新增服務人口")

    cols = ["list", "order", "VILLCODE", "COUNTYNAME", "TOWNNAME", "VILLNAME",
            "population", "nearest_shopee_min", "nearest_sib_min", "catchment_pop",
            "overlap_pop", "divert_share", "capture_pop", "net_new_pop",
            "max_hit", "hit_load_pct", "n_hit_10pct", "cannibalization"]
    d = d[cols].sort_values(["list", "order"])
    d.to_csv(PROCESSED / "cannibalization.csv", index=False, encoding="utf-8-sig")

    for label in LISTS:
        sub = d[d["list"] == label]
        print(f"\n=== {label}(n = {len(sub)})===")
        print(f"  最近既有蝦皮 中位 {sub['nearest_shopee_min'].median():.1f} 分"
              f";清單內最近同伴 中位 {sub['nearest_sib_min'].median():.1f} 分")
        print(f"  重疊人口比 中位 {sub['overlap_pop'].median():.1%}"
              f";分流比 中位 {sub['divert_share'].median():.1%}")
        print(f"  吃下量 合計 {sub['capture_pop'].sum():,.0f} 人,其中淨新增 "
              f"{sub['net_new_pop'].sum():,.0f}({sub['net_new_pop'].sum() / sub['capture_pop'].sum():.1%})")
        print(f"  最痛既有店量損比 max_hit 中位 {sub['max_hit'].median():.1%}"
              f"、≥30% 者 {int((sub['max_hit'] >= 0.30).sum())} 點"
              f";該店負載百分位 中位 {sub['hit_load_pct'].median():.0%}")
        print("   " + sub["cannibalization"].value_counts()
              .to_string().replace("\n", "\n   "))

    # 貪婪排序最大化的是缺口消除,完全沒看淨新增。兩者若脫鉤,排序本身就要打折。
    # ρ 為負是**對的方向**(排越前面淨新增越大),問題在強度:−0.265 等於幾乎沒對齊。
    print("\n=== 加密清單的排序值不值得信 ===")
    for label in ["加密(原版)", "加密"]:
        a = d[d["list"] == label].copy()
        rho, prho = stats.spearmanr(a["order"], a["net_new_pop"])
        top = a.nsmallest(50, "order")["net_new_pop"].sum()
        best = a.nlargest(50, "net_new_pop")["net_new_pop"].sum()
        far = a["nearest_shopee_min"] > M["tmax"]
        low = a["cannibalization"].str.startswith("低分流")
        print(f"\n  [{label}]")
        print(f"    Spearman(順序, 淨新增人口) ρ = {rho:+.3f}(p = {prho:.3g})")
        print(f"    前 50 點淨新增 {top:,.0f} 人;事後按淨新增重排取前 50 為 "
              f"{best:,.0f} 人(離上界差 {best / top:.2f} 倍)")
        print(f"    低分流點 {int(low.sum())} 個,其中 {int((low & far).sum())} 個"
              f"本身就在既有蝦皮 {M['tmax']:.0f} 分集水區外"
              f"({(low & far).sum() / max(low.sum(), 1):.0%})")
    x = set(d.loc[d["list"] == "加密", "VILLCODE"].head(50))
    y = set(d.loc[d["list"] == "MCLP", "VILLCODE"])
    print(f"\n  校正後加密前 50 與 MCLP 30 點的村里重疊:{len(x & y)} 個"
          "——校正把加密清單推向覆蓋擴張,需檢查它是否已退化成另一份 MCLP")

    print("\n=== 加密清單前 20 點逐點 ===")
    t = d[d["list"] == "加密"].head(20)
    print(t[["order", "COUNTYNAME", "TOWNNAME", "VILLNAME", "nearest_shopee_min",
             "divert_share", "net_new_pop", "max_hit", "hit_load_pct",
             "cannibalization"]]
          .to_string(index=False, float_format=lambda x: f"{x:,.3f}"))
    print(f"\n[written] {PROCESSED / 'cannibalization.csv'}")


if __name__ == "__main__":
    main()
