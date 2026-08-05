"""用歷史版本的在營稅籍檔回溯出超商的退場時點。

稅籍三檔都只有設立日期、沒有歇業日期,所以「何時關的」原本推不出來,只能從
今天起自己存快照(snapshot.py)再等好幾個月。但在營檔 BGMOPEN1 是每日覆寫
**同一個固定網址**,平台自己不留舊版,Internet Archive 卻留了十幾期。

於是同一招可以往回做:某個統編在第 M 期的在營檔裡、在第 M+1 期不見了,
就代表它在這兩個日期之間離開了營業中狀態。取一年一期,立刻得到跨數年的
區間設限(interval-censored)退場資料,涵蓋全部超商登記、含獨立商號。

兩件事要小心:

離開在營檔 ≠ 已歇業。
    停業(BGMOPEN1X)也會從在營檔消失,而且日後可能復業;統編變更、遷址跨稽徵所
    也可能造成同樣現象。故本檔輸出的欄位叫 exit,不叫 closure,並且把「消失後
    又回來」的個案單獨標記,不計入退場。

封存檔可能是殘檔。
    Wayback 抓大檔案時會截斷,幾期的檔案大小明顯偏小。少掉的那截會被讀成
    一整批店同時退場——與 snapshot.py 擋的是同一種假事件,故這裡同樣先驗
    每期的超商筆數,偏離鄰期太多就拒收整期。
"""
from __future__ import annotations

import zipfile

import pandas as pd

from config import INTERIM, PROCESSED, RAW
from validate_taxreg import CVS_INDUSTRY
from validate_taxreg_purity import label_brand

EDITIONS_DIR = RAW / "taxreg_editions"
# 一年一期。最後一期直接用手上的現行檔,省一次 60 MB 下載,也比封存檔可靠。
EDITIONS = [
    ("2023-05-19", EDITIONS_DIR / "BGMOPEN1_2023-05-19.zip"),
    ("2024-11-28", EDITIONS_DIR / "BGMOPEN1_2024-11-28.zip"),
    ("2025-11-26", EDITIONS_DIR / "BGMOPEN1_2025-11-26.zip"),
    ("2026-08-04", RAW / "BGMOPEN1.csv"),
]
GUARD_RATIO = 0.85   # 與鄰期比,超商筆數低於此比例即視為殘檔

CODE_COLS = ["行業代號", "行業代號1", "行業代號2", "行業代號3"]
COLS = ["營業地址", "統一編號", "營業人名稱", "設立日期", "組織別名稱"] + CODE_COLS


def _open_stream(path):
    if path.suffix == ".zip":
        z = zipfile.ZipFile(path)
        inner = [n for n in z.namelist() if n.lower().endswith(".csv")]
        if len(inner) != 1:
            raise ValueError(f"{path.name} 內含 {len(inner)} 個 csv,預期 1 個")
        return z.open(inner[0])
    return path.open("rb")


def extract(date: str, path) -> pd.DataFrame:
    """從一期全國稅籍檔篩出超商;篩過就讀中繼檔。"""
    cache = INTERIM / f"taxreg_edition_{date}.csv"
    if cache.exists():
        return pd.read_csv(cache, dtype=str)
    if not path.exists():
        raise FileNotFoundError(f"{date} 的原始檔不存在:{path}")
    chunks = []
    with _open_stream(path) as fh:
        for ch in pd.read_csv(fh, dtype=str, chunksize=200_000, usecols=COLS,
                              encoding="utf-8", encoding_errors="replace"):
            chunks.append(ch[ch[CODE_COLS].isin(CVS_INDUSTRY).any(axis=1)])
    out = pd.concat(chunks, ignore_index=True).drop_duplicates("統一編號")
    out.to_csv(cache, index=False, encoding="utf-8-sig")
    return out


def build() -> pd.DataFrame:
    eds = {d: extract(d, p) for d, p in EDITIONS}
    n = {d: len(v) for d, v in eds.items()}
    print("各期在營超商筆數:")
    for d in n:
        print(f"  {d}  {n[d]:,}")

    # 殘檔偵測:整體趨勢是緩慢成長,任一期明顯低於鄰期就是截斷,不是集體退場
    vals = list(n.values())
    for i, (d, v) in enumerate(n.items()):
        nb = [vals[j] for j in (i - 1, i + 1) if 0 <= j < len(vals)]
        if v < max(nb) * GUARD_RATIO:
            raise SystemExit(
                f"{d} 只有 {v:,} 筆,低於鄰期 {max(nb):,} 的 {GUARD_RATIO:.0%},"
                "研判為 Wayback 截斷的殘檔;換一期封存日期重抓。")

    dates = [d for d, _ in EDITIONS]
    present = pd.DataFrame({d: pd.Series(True, index=eds[d]["統一編號"])
                            for d in dates}).fillna(False)
    present.index.name = "統一編號"

    seq = present.to_numpy()
    out = []
    for uid, row in zip(present.index, seq):
        idx = [i for i, v in enumerate(row) if v]
        first, last = idx[0], idx[-1]
        gap = (last - first + 1) != len(idx)      # 中間缺席過又回來
        if last == len(dates) - 1:
            status, after, before = "仍在營", dates[last], ""
        else:
            status, after, before = "退場", dates[last], dates[last + 1]
        out.append({"統一編號": uid, "status": status,
                    "first_seen": dates[first], "exit_after": after,
                    "exit_before": before, "reappeared": gap})
    res = pd.DataFrame(out)

    # 名稱、地址、設立日期取「最後一次出現」那期的版本
    meta = pd.concat([eds[d].assign(_d=d) for d in dates], ignore_index=True)
    meta = meta.sort_values("_d").drop_duplicates("統一編號", keep="last")
    res = res.merge(meta[["統一編號", "營業人名稱", "營業地址", "設立日期",
                          "組織別名稱"]], on="統一編號", how="left")
    res["brand"] = label_brand(res["營業人名稱"])
    res.loc[res["reappeared"], "status"] = "曾消失又回來"

    p = PROCESSED / "taxreg_exit_intervals.csv"
    res.to_csv(p, index=False, encoding="utf-8-sig")

    print(f"\n登記過的超商統編合計 {len(res):,}")
    print(res["status"].value_counts().to_string())
    ex = res[res["status"] == "退場"]
    print(f"\n可定出退場區間的 {len(ex):,} 筆,分佈於各區間:")
    print(ex.groupby(["exit_after", "exit_before"]).size().to_string())
    print("\n退場者的連鎖/獨立組成:")
    print(ex["brand"].value_counts().to_string())
    print(f"\n[written] {p}")
    return res


def flows() -> pd.DataFrame:
    """各期間、各品牌的進場 / 退場 / 淨成長。

    §1e 只能從同世代存活率**反推**「這個產業在汰換而不是開拓」,並且明講
    「無歇業日期,故算不出任何一年的期末存量與淨成長」。有了多期在營檔,
    這兩個量可以直接數出來,不必再靠推論。

    進場含遷址、改組、分公司重編造成的新登記,故是「登記進場」而非「開店」,
    與 §1e 的口徑一致。
    """
    eds = {d: extract(d, p) for d, p in EDITIONS}
    dates = [d for d, _ in EDITIONS]
    ids = {d: dict(zip(eds[d]["統一編號"], label_brand(eds[d]["營業人名稱"])))
           for d in dates}

    rows = []
    for a, b in zip(dates, dates[1:]):
        months = (pd.Timestamp(b) - pd.Timestamp(a)).days / 30.44
        sa, sb = set(ids[a]), set(ids[b])
        for brand in sorted(set(ids[a].values()) | set(ids[b].values())):
            ba = {u for u in sa if ids[a][u] == brand}
            bb = {u for u in sb if ids[b][u] == brand}
            ent, ext = len(bb - ba), len(ba - bb)
            rows.append({"期間": f"{a}→{b}", "月數": round(months, 1),
                         "brand": brand, "期初": len(ba), "期末": len(bb),
                         "進場": ent, "退場": ext, "淨成長": len(bb) - len(ba),
                         "年化淨成長率": (len(bb) - len(ba)) / len(ba) * 12 / months
                                        if ba else float("nan"),
                         # 汰換 = 同期進退場中較小者,即「換掉而非增減」的部分
                         "汰換率": min(ent, ext) / len(ba) if ba else float("nan")})
    f = pd.DataFrame(rows)
    p = PROCESSED / "taxreg_edition_flows.csv"
    f.to_csv(p, index=False, encoding="utf-8-sig")

    fmt = lambda x: f"{x:,.3f}" if isinstance(x, float) else f"{x:,}"
    for per in f["期間"].unique():
        print(f"\n=== {per}({f.loc[f['期間'] == per, '月數'].iat[0]} 個月)===")
        print(f[f["期間"] == per]
              .drop(columns=["期間", "月數"])
              .to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    chain = f[f["brand"] != "獨立/其他"]
    print("\n=== 四大連鎖合計(含/不含 OK)===")
    for label, sub in (("全部連鎖", chain),
                       ("扣掉 OK", chain[chain["brand"] != "OK"])):
        g = sub.groupby("期間")[["期初", "期末", "進場", "退場", "淨成長"]].sum()
        print(f"\n{label}")
        print(g.to_string())
    print(f"\n[written] {p}")
    return f


if __name__ == "__main__":
    import sys
    flows() if "--flows" in sys.argv else build()
