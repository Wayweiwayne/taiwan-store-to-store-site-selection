# -*- coding: utf-8 -*-
"""Task A: 所得 join reconciliation + 異體字救回。
唯讀 village_master.csv 與 raw income;不覆寫主表。
"""
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
RAW = ROOT / "data" / "raw"
OUT = ROOT / "progress_reports"


def norm(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip().str.replace("臺", "台", regex=False)


# 異體字對照(村里名常見)：左=界圖可能用字, 右=所得檔可能用字，雙向都試
VARIANT_PAIRS = [
    ("磘", "窯"), ("塩", "鹽"), ("菁", "青"), ("藔", "寮"), ("鰲", "鼇"),
    ("坵", "丘"), ("湳", "楠"), ("崙", "崘"), ("﨑", "崎"), ("嵜", "崎"),
    ("菓", "果"), ("勅", "敕"), ("薗", "園"), ("桞", "柳"), ("砛", "石"),
    ("堘", "塍"), ("冨", "富"), ("刧", "劫"), ("硘", "瓷"), ("竂", "寮"),
]


def apply_variants(name: str) -> str:
    """把界圖字面上的異體字轉為常用字（單向：異體->常用）。"""
    if not isinstance(name, str):
        return ""
    for a, b in VARIANT_PAIRS:
        name = name.replace(a, b)
    return name


def main():
    vm = pd.read_csv(PROC / "village_master.csv", dtype={"VILLCODE": str})
    N = len(vm)
    print(f"[village_master] rows={N}")
    print(f"[income_median] null={vm['income_median'].isnull().sum()}")

    inc = pd.read_csv(RAW / "income_village_111.csv", encoding="utf-8-sig")
    inc.columns = [c.strip().lstrip("\ufeff") for c in inc.columns]
    inc = inc.rename(columns={"縣市別": "area", "村里": "vill", "中位數": "income_median"})
    inc["join_key"] = norm(inc["area"]) + norm(inc["vill"])
    inc_keys = set(inc.drop_duplicates("join_key")["join_key"])
    inc_lookup = dict(zip(inc.drop_duplicates("join_key")["join_key"], inc.drop_duplicates("join_key")["income_median"]))

    # 重建 direct join_key（與 build_master 相同邏輯）
    vm["join_key"] = norm(vm["COUNTYNAME"]) + norm(vm["TOWNNAME"]) + norm(vm["VILLNAME"])

    # --- 分類 ---
    vm["direct_hit"] = vm["join_key"].isin(inc_keys)
    direct = int(vm["direct_hit"].sum())

    unmatched = vm[~vm["direct_hit"]].copy()
    print(f"[direct] {direct}  [unmatched] {len(unmatched)}")

    # 對未配者：套異體字轉換後重試
    unmatched["variant_key"] = norm(unmatched["COUNTYNAME"]) + norm(unmatched["TOWNNAME"]) + unmatched["VILLNAME"].map(apply_variants).pipe(lambda s: norm(s))
    unmatched["variant_hit"] = unmatched["variant_key"].isin(inc_keys)

    # 找出救回的（哪條規則）
    recovered_rows = []
    for _, r in unmatched[unmatched["variant_hit"]].iterrows():
        orig = norm(pd.Series([r["VILLNAME"]]))[0]
        conv = norm(pd.Series([apply_variants(r["VILLNAME"])]))[0]
        rule = "; ".join(f"{a}->{b}" for a, b in VARIANT_PAIRS if a in str(r["VILLNAME"]))
        recovered_rows.append({
            "VILLCODE": r["VILLCODE"],
            "VILLNAME": r["VILLNAME"],
            "matched_income_median": inc_lookup.get(r["variant_key"]),
            "variant_rule": rule,
        })
    variant_matched = len(recovered_rows)
    print(f"[variant_matched] {variant_matched}")

    still = unmatched[~unmatched["variant_hit"]].copy()

    # 剩餘：判斷所得檔中是否根本無此村里（用村里名判定 town+vill 完全不在所得任何 key）
    # 「確實無此村里」= town+vill 名稱在所得檔任一縣市下都找不到（即所得檔缺該村里）
    # 我們用縣市+鄉鎮完整 key 判定；若同一 town 存在其它村里於 income 但此村里缺 -> 所得檔確無
    inc_town_prefix = set(norm(inc["area"]))  # area 已含縣市+鄉鎮
    still["town_key"] = norm(still["COUNTYNAME"]) + norm(still["TOWNNAME"])
    still["town_in_income"] = still["town_key"].isin(inc_town_prefix)

    # 所得檔確無此村里：該鄉鎮在所得檔存在，但此村里名不在 -> 所得檔真的缺這一列
    truly_missing = still[still["town_in_income"]].copy()
    # 其他：連該鄉鎮都不在所得檔（整個鄉鎮缺，可能是山地鄉/新設區/名稱對不上鄉鎮層級）
    other = still[~still["town_in_income"]].copy()

    print(f"[truly_missing_in_income] {len(truly_missing)}")
    print(f"[other] {len(other)}")
    print(f"CHECK sum = {direct + variant_matched + len(truly_missing) + len(other)} (should be {N})")

    # 輸出救回檔
    rec = pd.DataFrame(recovered_rows, columns=["VILLCODE", "VILLNAME", "matched_income_median", "variant_rule"])
    rec.to_csv(OUT / "income_variant_recovered.csv", index=False, encoding="utf-8-sig")
    print(f"[written] {OUT / 'income_variant_recovered.csv'}  rows={len(rec)}")

    # 逐筆列出 other（供回報）
    print("\n=== OTHER 逐筆 ===")
    for _, r in other.iterrows():
        print(f"  {r['VILLCODE']} | {r['COUNTYNAME']}{r['TOWNNAME']}{r['VILLNAME']}")

    # 列出部分 truly_missing 樣本
    print("\n=== TRULY_MISSING 前20樣本 ===")
    for _, r in truly_missing.head(20).iterrows():
        print(f"  {r['VILLCODE']} | {r['COUNTYNAME']}{r['TOWNNAME']}{r['VILLNAME']}")

    # 診斷 96.5% 來源
    print("\n=== 96.5% 診斷 ===")
    print(f"7708/7986 = {7708/7986*100:.2f}%")
    print(f"direct/{N} = {direct/N*100:.2f}%")
    print(f"income raw rows = {len(inc)}  unique keys = {len(inc_keys)}")

    # 存 reconciliation 摘要
    summary = pd.DataFrame([
        {"category": "direct_match", "count": direct},
        {"category": "variant_matched", "count": variant_matched},
        {"category": "truly_missing_in_income", "count": len(truly_missing)},
        {"category": "other", "count": len(other)},
        {"category": "TOTAL", "count": direct + variant_matched + len(truly_missing) + len(other)},
    ])
    summary.to_csv(OUT / "_w2_reconcile_summary.csv", index=False, encoding="utf-8-sig")
    other[["VILLCODE", "COUNTYNAME", "TOWNNAME", "VILLNAME"]].to_csv(OUT / "_w2_other_rows.csv", index=False, encoding="utf-8-sig")
    truly_missing[["VILLCODE", "COUNTYNAME", "TOWNNAME", "VILLNAME"]].to_csv(OUT / "_w2_truly_missing.csv", index=False, encoding="utf-8-sig")


if __name__ == "__main__":
    main()
