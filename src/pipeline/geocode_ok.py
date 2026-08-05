# -*- coding: utf-8 -*-
"""OK mart 地址 → 座標:TGOS 批次地址比對結果回收。

流程(TGOS「批次地址比對服務」為網頁上傳、email 通知下載,非即時 API):
  1. `okmart.py` 爬地址 → `data/raw/okmart_addr.csv`
  2. `prepare_upload()` 產生官方範本格式上傳檔 → `data/interim/okmart_tgos_upload.csv`
     (欄位 id,Address,Response_Address,Response_X,Response_Y;UTF-8 BOM)
     人工上傳 https://www.tgos.tw/TGOS/Addr/addrCompare
  3. 收到完成信後下載結果 CSV 放到 `data/raw/Address_Finish.csv`
  4. `prepare_round2()` 挑出未定位/門牌對錯的列,正規化地址後產生第二輪上傳檔
     (OK mart 常見雙門牌寫法如「420.422號」「210、212號」會被 TGOS 解析錯)
     人工上傳後下載結果放到 `data/raw/Address_Finish_r2.csv`
  5. 本腳本 `merge()` 以 id 回接店號(第二輪優先),輸出 `data/processed/okmart_stores.csv`

座標系自動判斷:TGOS 依申請時選項可能回 WGS84(EPSG:4326)或 TWD97 TM2(EPSG:3826)。
"""
from __future__ import annotations

import re
import sys

import numpy as np
import pandas as pd

from config import INTERIM, PROCESSED, RAW

UPLOAD = INTERIM / "okmart_tgos_upload.csv"
UPLOAD2 = INTERIM / "okmart_tgos_upload_r2.csv"
IDMAP = INTERIM / "okmart_tgos_idmap.csv"
RESULT = RAW / "Address_Finish.csv"
RESULT2 = RAW / "Address_Finish_r2.csv"
OUT = PROCESSED / "okmart_stores.csv"

# 區 優先於 鄉鎮市,否則「平鎮區」會被非貪婪切成「平鎮」
# 縣市層級容忍異體字「巿」(U+5DFF),原始通路資料常見誤植
TOWN_RE = re.compile(r"^.{2,3}[市巿縣](?P<town>.{1,3}區|.{1,3}[鄉鎮]|.{1,3}市)")

FULLWIDTH = str.maketrans("０１２３４５６７８９", "0123456789")
HOUSE_NO = re.compile(r"(\d+)號")
# 門牌主體:123 或 123之4
UNIT = r"\d+(?:之\d+)?"
COMPOUND = re.compile(rf"({UNIT})\s*[、,，./／+~～]\s*(?={UNIT}號)")
FLOOR = re.compile(r"號.*$")
# TGOS 門牌庫不收園區名,夾在鄉鎮市區與路名之間會導致查無此址。
# 不可加入泛用的「園區」:會把「大園區」「桃園區」等行政區名吃掉。
ZONE = re.compile(r"(?<=[區鄉鎮市])[\u4e00-\u9fff]{0,4}(?:加工出口區|科學工業園區|科學園區|工業區)")
# 稅籍地址常帶鄰別(「永平村８鄰永平路」),TGOS 門牌庫不收,留著會查無此址
LIN = re.compile(r"\d+鄰")
DASH = "-－—―–"                  # 含 U+2015(稅籍檔 820 筆)與 U+2013
CN_DIGITS = {c: str(i) for i, c in enumerate("〇一二三四五六七八九")}


def _cn_house_no(m: re.Match) -> str:
    s = m[1]
    if "十" in s:  # 十/十X/X十/X十X
        a, _, b = s.partition("十")
        n = (int(CN_DIGITS[a]) if a else 1) * 10 + (int(CN_DIGITS[b]) if b else 0)
    else:
        n = int("".join(CN_DIGITS[c] for c in s))
    return f"{n}號"


def clean_addr(s: str) -> str:
    """把 OK mart 的自由書寫地址壓成 TGOS 能解析的單一門牌。"""
    s = str(s).translate(FULLWIDTH)
    s = re.sub(r"[(（].*?[)）]", "", s)
    # 稅籍地址的行政區名常夾全形空白(「新竹市東　區」),TGOS 會查無此址;
    # 新竹市東區因此整區失敗 17%,對村里級分析是地理上不隨機的缺漏,必須清掉。
    s = re.sub(r"[\s\u3000]", "", s)
    s = ZONE.sub("", s)
    s = LIN.sub("", s)
    s = re.sub(r"([〇一二三四五六七八九十]{1,3})號", _cn_house_no, s)
    # 123-4:後數小於前數視為「之」,否則是門牌區間、取前者
    s = re.sub(rf"(\d+)[{DASH}]\s*(\d+)(?=號)",
               lambda m: f"{m[1]}之{m[2]}" if int(m[2]) < int(m[1]) else m[1], s)
    prev = None
    while prev != s:  # 三重以上門牌需反覆收斂
        prev, s = s, COMPOUND.sub("", s)
    s = FLOOR.sub("號", s).strip()
    # 殘留逗號一定要清掉:TGOS 批次檔是 CSV,地址裡留一個半形或全形逗號會被
    # 算成多一個欄位,整個檔在上傳時就被擋下(「欄位數量不正確」),而且錯誤
    # 訊息不會指出是哪一列。COMPOUND 收不掉的非標準複合門牌會走到這裡,例如
    # 「南雅東路31之1,31之5,-6,-7號」。逗號在門牌裡永遠是「多門牌並列」,
    # 故取第一個門牌而非整串刪除——刪除會黏成「31之131之5之6之7號」這種假門牌。
    s = re.split(r"[,，]", s)[0]
    # 切掉後半段會連「號」一起切走(「…31之1」),補回來;若整串根本沒有門牌
    # 數字(純路名)就維持原樣,硬加一個「號」只會讓 TGOS 查無此址。
    if not s.endswith("號") and HOUSE_NO.search(f"{s}號"):
        s += "號"
    return s


def _needs_retry(result: pd.DataFrame) -> pd.Series:
    """未定位,或 TGOS 回傳門牌不在原地址門牌集合內(複合門牌解析錯)。"""
    no_coord = pd.to_numeric(result["Response_X"], errors="coerce").isna()
    src = result["Address"].map(lambda s: set(HOUSE_NO.findall(str(s).translate(FULLWIDTH))))
    dst = result["Response_Address"].map(lambda s: HOUSE_NO.findall(str(s)))
    wrong = [bool(a) and bool(b) and b[0] not in a for a, b in zip(src, dst)]
    return no_coord | pd.Series(wrong, index=result.index)


def prepare_round2() -> None:
    res = pd.read_csv(RESULT, encoding="utf-8-sig")
    bad = res[_needs_retry(res)].copy()
    bad["clean"] = bad["Address"].map(clean_addr)

    town = lambda s: s.str.extract(TOWN_RE)["town"]
    lost = bad[town(bad["Address"]).notna() & town(bad["clean"]).isna()]
    if len(lost):  # 正規化不得吃掉行政區(比對鎖定鄉鎮市區時會直接查無)
        raise SystemExit("正規化後遺失鄉鎮市區:\n"
                         + lost[["id", "Address", "clean"]].to_string(index=False))

    bad["Address"] = bad["clean"]
    bad[["id", "Address"]].assign(
        Response_Address="", Response_X="", Response_Y=""
    ).to_csv(UPLOAD2, index=False, encoding="utf-8-sig")
    print(f"[written] {UPLOAD2} ({len(bad)} 筆待重比對)")


def prepare_upload() -> None:
    d = pd.read_csv(RAW / "okmart_addr.csv", dtype={"store_id": str})
    d = d.reset_index(drop=True)
    d.insert(0, "id", range(1, len(d) + 1))
    up = pd.DataFrame({"id": d["id"], "Address": d["address"],
                       "Response_Address": "", "Response_X": "", "Response_Y": ""})
    up.to_csv(UPLOAD, index=False, encoding="utf-8-sig")
    d[["id", "store_id", "name", "address", "city"]].to_csv(
        IDMAP, index=False, encoding="utf-8-sig")
    print(f"[written] {UPLOAD} ({len(up)} 筆) / {IDMAP}")


def to_wgs84(x: pd.Series, y: pd.Series) -> tuple[pd.Series, pd.Series]:
    """回傳 (lon, lat)。以數值範圍判斷 TGOS 回傳的座標系。"""
    if x.dropna().between(119, 123).mean() > 0.9:
        return x, y
    from pyproj import Transformer
    tr = Transformer.from_crs("EPSG:3826", "EPSG:4326", always_xy=True)
    lon, lat = tr.transform(x.to_numpy(), y.to_numpy())
    return pd.Series(lon, index=x.index), pd.Series(lat, index=y.index)


RESP = ["Response_Address", "Response_X", "Response_Y"]


def _read_result(path, rnd: int) -> pd.DataFrame:
    """讀 TGOS 結果檔。多筆回傳是打包在同一列、以分號分隔,需展開成多列候選。"""
    d = pd.read_csv(path, encoding="utf-8-sig", dtype=str)
    d.columns = [c.strip() for c in d.columns]
    for c in RESP:
        d[c] = d[c].fillna("").str.split(";")
    d = d.explode(RESP, ignore_index=True)  # 三欄候選數一致,同步展開
    for c in RESP:
        d[c] = d[c].str.strip().replace("", pd.NA)
    d["id"] = d["id"].astype(int)
    d["round"] = rnd
    # 2=門牌號與輸入完全一致 / 1=有座標但門牌是模糊比對來的 / 0=無座標
    d["score"] = (~_needs_retry(d)).astype(int) + \
        pd.to_numeric(d["Response_X"], errors="coerce").notna().astype(int)
    return d


def merge() -> pd.DataFrame:
    idm = pd.read_csv(IDMAP, dtype={"store_id": str}, encoding="utf-8-sig")
    pool = [_read_result(RESULT, 1)]
    if RESULT2.exists():
        pool.append(_read_result(RESULT2, 2))
    res = pd.concat(pool, ignore_index=True)
    # 每個 id 取最佳候選:先比品質,同分時採用地址已正規化的第二輪
    res = (res.sort_values(["id", "score", "round"], ascending=[True, False, False])
              .drop_duplicates(subset="id", keep="first"))
    if len(pool) > 1:
        print("採用輪次:", res["round"].value_counts().sort_index().to_dict(),
              "| 門牌完全一致", int((res["score"] == 2).sum()))

    df = idm.merge(res[["id", "Response_Address", "Response_X", "Response_Y",
                        "round", "score"]], on="id", how="left")
    x = pd.to_numeric(df["Response_X"], errors="coerce")
    y = pd.to_numeric(df["Response_Y"], errors="coerce")
    ok = x.notna() & y.notna()
    print(f"比對成功 {int(ok.sum())}/{len(df)} ({ok.mean():.1%})")
    if not ok.any():
        raise SystemExit("結果檔無有效座標,請確認下載的是完成檔。")
    if (~ok).any():
        print("未定位門市:")
        print(df.loc[~ok, ["store_id", "name", "address"]].to_string(index=False))

    df = df[ok].copy()
    lon, lat = to_wgs84(x[ok], y[ok])
    df["lon"], df["lat"] = lon, lat
    inbox = df["lon"].between(118, 122.5) & df["lat"].between(21.5, 26.5)
    if not inbox.all():
        print(f"[warn] {int((~inbox).sum())} 筆座標落在台灣範圍外,已剔除")
        df = df[inbox]

    df["chain"] = "ok_mart"
    df["phone"] = pd.NA
    df["town"] = df["address"].str.extract(TOWN_RE)["town"]
    # 標記輪次與門牌品質:exact=回傳門牌號與輸入一致,fuzzy=模糊比對(誤差以百公尺計)
    df["geocode_source"] = ("tgos_r" + df["round"].astype(int).astype(str)
                            + np.where(df["score"] == 2, "_exact", "_fuzzy"))
    cols = ["chain", "store_id", "name", "phone", "address",
            "city", "town", "lon", "lat", "geocode_source"]
    return df[cols]


if __name__ == "__main__":
    if "--prepare" in sys.argv:
        prepare_upload()
    elif "--round2" in sys.argv:
        prepare_round2()
    else:
        out = merge()
        out.to_csv(OUT, index=False, encoding="utf-8-sig")
        print(f"\n[written] {OUT} ({len(out)} 家)")
