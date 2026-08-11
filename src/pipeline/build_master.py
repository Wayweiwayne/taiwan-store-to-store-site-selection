"""建立村里主表 GeoDataFrame(Week-1 DoD 主體)。

一村里一列:VILLCODE、行政區名、幾何、家戶數、人口數、年輕人口數(20–39)、
人口密度、所得中位數。並記錄各來源年份。

Joins:
  界圖 ↔ 人口:VILLCODE(11碼)== 區域別代碼,乾淨對齊。
  界圖 ↔ 所得:名稱鍵(縣市+鄉鎮+村里),正規化臺/台與空白。
"""
from __future__ import annotations

import geopandas as gpd
import pandas as pd

from config import INTERIM, PROCESSED, RAW

# --- 資料年份(寫入主表供追溯)---
YEAR_POP = "11506"      # 民國115年6月 = 2026-06
YEAR_INCOME = "111"     # 111年度 = 2022
YEAR_BOUNDARY = "1150624"  # 民國115年6月24日 = 2026-06-24

YOUNG_MIN, YOUNG_MAX = 20, 39  # 網購傾向 proxy 年齡帶
TWD97_TM2 = 3826               # 面積計算用投影(公尺)


def _norm(s: pd.Series) -> pd.Series:
    """名稱正規化:臺→台、去空白,供所得名稱 join。"""
    return s.astype(str).str.strip().str.replace("臺", "台", regex=False)


# 異體字對照(界圖字面 -> 所得檔常用字),供第二輪 variant join 救回未配村里。
# 來源:W2 income reconciliation;僅單向(異體 -> 常用)。
VARIANT_PAIRS = [
    ("磘", "窯"), ("塩", "鹽"), ("菁", "青"), ("藔", "寮"), ("鰲", "鼇"),
    ("坵", "丘"), ("湳", "楠"), ("崙", "崘"), ("﨑", "崎"), ("嵜", "崎"),
    ("菓", "果"), ("勅", "敕"), ("薗", "園"), ("桞", "柳"), ("砛", "石"),
    ("堘", "塍"), ("冨", "富"), ("刧", "劫"), ("硘", "瓷"), ("竂", "寮"),
]


def _apply_variants(s: pd.Series) -> pd.Series:
    """將界圖村里名中的異體字替換為所得檔常用字(逐條套用)。"""
    out = s.astype(str)
    for a, b in VARIANT_PAIRS:
        out = out.str.replace(a, b, regex=False)
    return out


def load_boundary() -> gpd.GeoDataFrame:
    g = gpd.read_file(INTERIM / "village_boundary" / f"VILLAGE_NLSC_{YEAR_BOUNDARY}.shp")
    g = g[["VILLCODE", "COUNTYNAME", "TOWNNAME", "VILLNAME", "geometry"]].copy()
    if g.crs is None:
        g.set_crs(epsg=4326, inplace=True)
    # 面積(km²):投影到 TWD97 TM2 再算
    g["area_km2"] = g.to_crs(epsg=TWD97_TM2).area / 1e6
    return g


def load_population() -> pd.DataFrame:
    pop = pd.read_csv(RAW / f"pop_village_{YEAR_POP}.csv", dtype={"區域別代碼": str})
    young_cols = []
    for age in range(YOUNG_MIN, YOUNG_MAX + 1):
        for g in ("男", "女"):
            col = f"{age}歲-{g}"
            if col in pop.columns:
                young_cols.append(col)
    pop["young_pop"] = pop[young_cols].sum(axis=1)
    out = pop[["區域別代碼", "戶數", "人口數", "young_pop"]].rename(
        columns={"區域別代碼": "VILLCODE", "戶數": "households", "人口數": "population"}
    )
    return out


def load_income() -> pd.DataFrame:
    inc = pd.read_csv(RAW / f"income_village_{YEAR_INCOME}.csv", encoding="utf-8-sig")
    inc.columns = [c.strip().lstrip("\ufeff") for c in inc.columns]
    inc = inc.rename(columns={"縣市別": "area", "村里": "vill", "中位數": "income_median"})
    inc["join_key"] = _norm(inc["area"]) + _norm(inc["vill"])
    # 部分村里名重複於不同區,area 已含鄉鎮區故 key 唯一性高;仍去重取第一
    return inc[["join_key", "income_median"]].drop_duplicates("join_key")


def build() -> gpd.GeoDataFrame:
    g = load_boundary()
    pop = load_population()
    inc = load_income()

    m = g.merge(pop, on="VILLCODE", how="left")

    # --- 所得 join(兩輪):direct 名稱鍵 -> 異體字 variant 救回 ---
    # 第一輪:直接名稱鍵
    m["join_key"] = _norm(m["COUNTYNAME"]) + _norm(m["TOWNNAME"]) + _norm(m["VILLNAME"])
    m = m.merge(inc, on="join_key", how="left")
    m["income_join_method"] = m["income_median"].notna().map({True: "direct", False: "missing"})

    # 第二輪:對第一輪未配者,套異體字對照重建 key 再 join
    miss = m["income_median"].isna()
    if miss.any():
        variant_key = (
            _norm(m.loc[miss, "COUNTYNAME"])
            + _norm(m.loc[miss, "TOWNNAME"])
            + _norm(_apply_variants(m.loc[miss, "VILLNAME"]))
        )
        vk = variant_key.to_frame("join_key").merge(inc, on="join_key", how="left")
        vk.index = m.loc[miss].index
        recovered = vk["income_median"].notna()
        m.loc[vk.index[recovered], "income_median"] = vk.loc[recovered, "income_median"].values
        m.loc[vk.index[recovered], "income_join_method"] = "variant_matched"

    m = m.drop(columns="join_key")

    m["pop_density"] = m["population"] / m["area_km2"]
    m["young_ratio"] = m["young_pop"] / m["population"].where(m["population"] > 0)

    # 年份追溯欄
    m["year_pop"] = YEAR_POP
    m["year_income"] = YEAR_INCOME
    m["year_boundary"] = YEAR_BOUNDARY

    cols = [
        "VILLCODE", "COUNTYNAME", "TOWNNAME", "VILLNAME",
        "households", "population", "young_pop", "young_ratio",
        "area_km2", "pop_density", "income_median", "income_join_method",
        "year_pop", "year_income", "year_boundary", "geometry",
    ]
    return m[cols]


def report(m: gpd.GeoDataFrame) -> None:
    n = len(m)
    print(f"村里總數:{n}")
    print(f"人口 join 命中:{m['population'].notna().sum()} ({m['population'].notna().mean()*100:.1f}%)")
    print(f"所得 join 命中:{m['income_median'].notna().sum()} ({m['income_median'].notna().mean()*100:.1f}%)")
    print(f"總人口:{int(m['population'].sum()):,} | 總家戶:{int(m['households'].sum()):,}")
    print("欄位摘要:")
    print(m[["households", "population", "young_pop", "young_ratio",
             "pop_density", "income_median"]].describe().round(2).to_string())


if __name__ == "__main__":
    m = build()
    report(m)
    out = PROCESSED / "village_master.parquet"
    # GeoParquet 而非 GPKG:39 MB → 18 MB,得以隨 repo 發布,且幾何逐點無損。
    # 曾試過把座標捨入到小數 5 位(約 1 公尺)再壓到 11 MB,但 representative_point()
    # 會因此跳位,最近門市時間最多差 2.03 分鐘、2 個村里的 market_type 被改判——
    # 算出來的數字就對不上已發布的論文,故不做任何精度處理。
    m.to_parquet(out, compression="brotli")
    m.drop(columns="geometry").to_csv(PROCESSED / "village_master.csv", index=False, encoding="utf-8-sig")
    print(f"\n完成 → {out}")
