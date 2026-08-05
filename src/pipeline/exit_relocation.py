# -*- coding: utf-8 -*-
"""§1d 的「試過但退出」村里,退的是通路還是只是換了個門牌?

村里是行政單元,不是市場單元。一家店往外搬 300 公尺就可能跨過村里界,
原村里於是被記成「試過但退出」,而通路其實一步也沒離開這塊地方。
稅籍檔會把這種搬遷**同時**記進歇業檔(舊登記)與在營檔(新登記),
村里層級的計數分不出兩者——本腳本改用距離把它分出來。

現況通路用本專案自抓的四大超商 14,077 家,不用在營稅籍檔:後者定位尚未完成,
且含大量非店到店的獨立商行,拿來當「通路還在不在」的判準會失真。

**結論是否定的:搬遷解釋不了這些退出。** 直覺作法(同品牌現存店在 500 m 內就算搬遷)
會判出 51%,但那幾乎全是 base rate——7-11 佔現存店 52%,任何地點附近有 7-11 都不稀奇。
改用逐點虛無模型(R 內的店視為從該點 R–5 km 環帶的品牌組成隨機抽出)後,
觀測/期望在 500 m 只有 1.04×(z=1.47);而**最該出現訊號的那一格**——民國 105 年後
設立、故必然是近年才收掉的連鎖登記 × 250 m——是 0.93×(z=−0.44),連方向都不對。

真正站得住的發現是另一件事:這 823 個村里的**質心到最近現存超商中位僅 687 m**,
61.6% 在 1 km 內就有店。村里是行政單元而非市場單元,§1d 的「空白」是**多邊形內沒有店**,
不是「這塊地方沒有服務」。(主分析的白地建立在 15 分鐘行車集水區上,不受此影響。)

⚠ 只有連鎖退出點做得了品牌比對。獨立商行在現況通路裡沒有對應物(本專案只抓四大),
   故獨立點只回答得了「附近還有沒有店」,回答不了「是不是同一家搬走」。

輸出 data/processed/exit_relocation.csv(村里級)與 exit_relocation_stats.csv。
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from config import PROCESSED
from validate_taxreg_purity import CHAIN, label_brand
from validate_taxreg_village import locate_taxreg, village_panel

METRIC = "EPSG:3826"          # TWD97 TM2,單位公尺
RADII = (250, 500, 1000)
MAIN_R = 500
# 稅籍品牌名 → cvs_all 的 chain 代碼(兩邊都是四大,一對一)
CHAIN_CODE = {"統一超商": "seven_eleven", "全家": "family_mart",
              "萊爾富": "hi_life", "OK": "ok_mart"}


def live_stores() -> gpd.GeoDataFrame:
    d = pd.read_csv(PROCESSED / "cvs_all.csv")
    d = d[d["lon"].notna() & d["lat"].notna()]
    return gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d["lon"], d["lat"]),
                            crs="EPSG:4326").to_crs(METRIC)


def _nearest(src: gpd.GeoDataFrame, dst: gpd.GeoDataFrame) -> np.ndarray:
    """src 每點到 dst 最近點的距離(公尺);dst 為空時回傳 inf。"""
    if len(dst) == 0:
        return np.full(len(src), np.inf)
    tree = cKDTree(np.c_[dst.geometry.x, dst.geometry.y])
    return tree.query(np.c_[src.geometry.x, src.geometry.y])[0]


def main() -> None:
    g = village_panel().to_crs(METRIC)
    wc = pd.read_csv(PROCESSED / "whitespace_closure.csv", dtype={"VILLCODE": str})
    target = wc[wc["origin"] == "空白·試過但退出"]
    keys = set(target["VILLCODE"])
    print(f"「空白·試過但退出」村里 {len(target):,} 個,人口 "
          f"{target['population'].sum():,.0f}\n")

    closed = locate_taxreg(g, "closed")
    closed["brand"] = label_brand(closed["營業人名稱"])
    closed = closed[closed["VILLCODE"].isin(keys)].copy()
    pts = gpd.GeoDataFrame(
        closed, geometry=gpd.points_from_xy(closed["lon"], closed["lat"]),
        crs="EPSG:4326").to_crs(METRIC)
    print(f"落在這些村里的已歇業登記 {len(pts):,} 筆")
    print(pts["brand"].value_counts().to_string(), "\n")

    live = live_stores()
    pts["d_any"] = _nearest(pts, live)
    # 同品牌距離只對四大有意義;獨立/其他在現況通路裡沒有對應物,留 NaN
    pts["d_same"] = np.nan
    for brand, code in CHAIN_CODE.items():
        m = pts["brand"] == brand
        if m.any():
            pts.loc[m, "d_same"] = _nearest(pts[m], live[live["chain"] == code])
    pts["is_chain"] = pts["brand"].isin(CHAIN)

    def classify(r: float) -> pd.Series:
        """純描述,不作因果宣稱:同品牌是否在附近,是否被下面的虛無模型否證。"""
        same = pts["d_same"] <= r
        near = pts["d_any"] <= r
        return pd.Series(np.where(same, "同品牌仍在附近",
                                  np.where(near, "僅他牌仍在附近", "附近已無任何店")),
                         index=pts.index)

    rows = []
    print("=== 退出點周邊的現況(描述統計,尚未排除 base rate)===")
    for r in RADII:
        cls = classify(r)
        ch = cls[pts["is_chain"]]
        tag = "  ←主分析" if r == MAIN_R else ""
        print(f"\n半徑 {r} m{tag}")
        print("  連鎖退出點 n=%d" % len(ch))
        for k, v in ch.value_counts().items():
            print(f"    {k:22s} {v:5,d}  {v / len(ch):6.1%}")
            rows.append({"metric": f"chain_{k}_r{r}", "value": float(v),
                         "share": float(v / len(ch))})
        ind = cls[~pts["is_chain"]]
        near = (pts.loc[~pts["is_chain"], "d_any"] <= r).mean()
        print(f"  獨立退出點 n={len(ind)}:{near:.1%} 在 {r} m 內仍有現存超商")
        rows.append({"metric": f"indep_any_near_r{r}", "value": float(near),
                     "share": float(near)})

    pts["origin_class"] = classify(MAIN_R)

    # 「同品牌就在附近」有個 base-rate 陷阱:7-11 佔現存店 52%,隨便一個地點
    # 500 m 內有 7-11 本來就不稀奇。虛無模型:R 內的現存店,是從該地點
    # R–5 km 環帶的品牌組成裡隨機抽出來的(即「這一帶就是這種品牌結構」)。
    # 用環帶而非整個 5 km 圓,分母才不會把待檢定的 R 內店算進去。
    # 於是 P(R 內出現同品牌) = 1 − (1 − p_環帶)^k,k = R 內現存店數。
    # 搬遷會讓觀測值高於這個期望值;單純的都市密度不會。
    tree = cKDTree(np.c_[live.geometry.x, live.geometry.y])
    pxy = np.c_[pts.geometry.x, pts.geometry.y]
    code = pts["brand"].map(CHAIN_CODE)
    chain_arr = live["chain"].to_numpy()
    def over_expected(r: int, keep: np.ndarray) -> tuple[float, float, float]:
        near_i = tree.query_ball_point(pxy, r)
        far_i = tree.query_ball_point(pxy, 5000)
        obs, exp = [], []
        for idx_n, idx_f, c, k in zip(near_i, far_i, code, keep):
            if not (k and isinstance(c, str)):
                continue
            ring = np.setdiff1d(idx_f, idx_n, assume_unique=False)
            if not len(ring):
                continue
            p = (chain_arr[ring] == c).mean()
            obs.append(float((chain_arr[idx_n] == c).any()))
            exp.append(1 - (1 - p) ** len(idx_n))
        o, e = np.array(obs), np.array(exp)
        return o.sum(), e.sum(), (o.sum() - e.sum()) / np.sqrt((e * (1 - e)).sum())

    # 老登記不該有搬遷對應物:民國 85 年設立的登記可能是 20 年前收的,
    # 那家店搬去哪早已不可考。設立年越晚的歇業登記,收掉的時間必然越近,
    # 搬遷訊號若存在就該集中在那裡——這是本檢定最靈敏的一格。
    recent = (pd.to_numeric(pts["roc_year"], errors="coerce") >= 105).to_numpy()
    print("\n=== 對照:同品牌是否比「這一帶的品牌結構」更常出現在緊鄰處 ===")
    print("  半徑         全部退出點 O/E (z)      民國 105 後設立者 O/E (z)")
    for r in RADII:
        o, e, z = over_expected(r, np.ones(len(pts), bool))
        o2, e2, z2 = over_expected(r, recent)
        print(f"  {r:5d} m   {o:5.0f}/{e:6.1f} = {o / e:4.2f}× ({z:5.2f})"
              f"    {o2:4.0f}/{e2:5.1f} = {o2 / e2:4.2f}× ({z2:5.2f})")
        rows += [{"metric": f"same_brand_OE_r{r}", "value": float(o / e), "share": float(z)},
                 {"metric": f"same_brand_OE_recent_r{r}", "value": float(o2 / e2),
                  "share": float(z2)}]
    print(f"  (民國 105 年後設立的連鎖退出登記 n={int(recent[pts['is_chain']].sum())})")

    print("\n=== 分品牌(半徑 500 m)===")
    ch5 = pts[pts["is_chain"]]
    for b in CHAIN:
        s = ch5[ch5["brand"] == b]
        if not len(s):
            continue
        hit = (s["d_same"] <= MAIN_R).mean()
        base = (live["chain"] == CHAIN_CODE[b]).mean()
        print(f"  {b:5s} 退出 {len(s):3d} 筆 | 同品牌 500 m 內 {hit:5.1%}"
              f" | 該品牌佔全國現存店 {base:5.1%}")
        rows.append({"metric": f"same_brand_hit_{b}", "value": float(hit),
                     "share": float(base)})

    # 村里層級:這個村里的「退出」有多少比例其實只是搬遷?
    ch = pts[pts["is_chain"]]
    vil = (ch.assign(same=ch["origin_class"] == "同品牌仍在附近")
             .groupby("VILLCODE")
             .agg(n_chain_exit=("same", "size"), n_same=("same", "sum"),
                  d_same_min=("d_same", "min"), d_any_min=("d_any", "min")))
    vil["same_share"] = vil["n_same"] / vil["n_chain_exit"]
    n_v = len(vil)
    full = (vil["same_share"] == 1).sum()
    none = (vil["same_share"] == 0).sum()
    print(f"\n=== 有連鎖退出點的 {n_v:,} 個村里(半徑 {MAIN_R} m)===")
    print(f"  退出點周邊全都還有同品牌:{full:,}({full / n_v:.1%})")
    print(f"  一個都沒有              :{none:,}({none / n_v:.1%})")
    print(f"  部分                    :{n_v - full - none:,}")
    rows += [{"metric": "villages_with_chain_exit", "value": float(n_v), "share": np.nan},
             {"metric": "villages_all_same_brand_near", "value": float(full),
              "share": float(full / n_v)},
             {"metric": "villages_none_same_brand_near", "value": float(none),
              "share": float(none / n_v)}]

    # 這些村里到底有多「沒有店」?村里質心到最近現存超商的距離。
    cen = target.merge(g[["VILLCODE", "geometry"]], on="VILLCODE", how="inner")
    cen = gpd.GeoDataFrame(cen, geometry="geometry", crs=g.crs)
    cen["geometry"] = cen.geometry.centroid
    cen["d_centroid"] = _nearest(cen, live)
    q = cen["d_centroid"].quantile([0.25, 0.5, 0.75])
    within1k = (cen["d_centroid"] <= 1000).mean()
    print(f"\n=== 村里質心到最近現存超商 ===")
    print(f"  四分位 {q[0.25]:,.0f} / 中位 {q[0.5]:,.0f} / {q[0.75]:,.0f} m"
          f" | 1 km 內有店 {within1k:.1%}")
    rows += [{"metric": "centroid_dist_median", "value": float(q[0.5]), "share": np.nan},
             {"metric": "centroid_within_1km", "value": float(within1k),
              "share": float(within1k)}]

    out = (target[["VILLCODE", "COUNTYNAME", "TOWNNAME", "VILLNAME", "population",
                   "demand_score", "n_closed", "n_shopee_now", "market_type"]]
           .merge(vil.reset_index(), on="VILLCODE", how="left")
           .merge(cen[["VILLCODE", "d_centroid"]], on="VILLCODE", how="left"))
    out["verdict"] = np.where(
        out["n_chain_exit"].isna(), "僅獨立店退出(無法比對品牌)",
        np.where(out["same_share"] == 1, "連鎖退出點周邊全有同品牌",
                 np.where(out["same_share"] > 0, "部分有同品牌", "周邊已無同品牌")))
    print(f"\n=== {len(out):,} 個村里的周邊現況 ===")
    vc = out["verdict"].value_counts()
    for k, v in vc.items():
        print(f"  {k:24s} {v:4,d}  {v / len(out):6.1%}")
        rows.append({"metric": f"verdict_{k}", "value": float(v),
                     "share": float(v / len(out))})

    out.to_csv(PROCESSED / "exit_relocation.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(rows).to_csv(PROCESSED / "exit_relocation_stats.csv",
                              index=False, encoding="utf-8-sig")
    print(f"\n[written] {PROCESSED / 'exit_relocation.csv'}")
    print(f"[written] {PROCESSED / 'exit_relocation_stats.csv'}")


if __name__ == "__main__":
    main()
