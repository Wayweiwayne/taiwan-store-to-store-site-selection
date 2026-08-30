"""實價登錄租賃案件的覆蓋率評估:能不能用來估「建議點位的店面租金」?

Phase 2 把租金列為 P2:白地分析只回答「哪裡沒人服務」,不回答「進去要花多少錢」。
若能把店面租金接進 site_risk,排序就能從「覆蓋人口」升級成「單位成本覆蓋人口」,
也就是從選址建議升級成投資建議。唯一帶有街廓級地址的公開租金來源,是內政部
實價登錄的租賃案件(每季 *_lvr_land_c.csv)。

本檔不建任何模型,只回答一個先決問題:那些案件實際落在哪些鄉鎮?

理由是這件事的失敗模式很不對稱。租金模型再漂亮,只要建議點位所在的鄉鎮沒有店面
租賃案件,租金欄就是一整排 NaN;而一旦用縣市均值或鄰近鄉鎮補值,補出來的 ROI
會長得跟真的估計一模一樣,卻沒有任何在地證據支撐——那比不做更危險,因為它會被
當成數字引用。所以先算覆蓋率、再決定要不要做,而不是做完再看覆蓋率。

判準刻意訂在鄉鎮層級而非村里層級:
    鄉鎮是村里的上界。同一個鄉鎮裡的店面租金在市中心與郊區可以差三倍,所以
    鄉鎮級案件數只是「村里級可用性」的寬鬆上界。若連這個上界都不足,村里必然不足,
    結論就不必再往下追。反過來若上界充足,才值得花力氣把地址地理編碼到村里。
"""
from __future__ import annotations

import glob
import re
from pathlib import Path

import pandas as pd

from config import DATA, PROCESSED, ROOT

LVR = DATA / "raw" / "lvr"
OUT = ROOT / "progress_reports" / "rent_coverage.csv"

# 案件數門檻。租金分布右尾很長(同鄉鎮的路邊店與商圈店可差數倍),單一案件無法
# 代表一個鄉鎮,故除了「有沒有」也看「夠不夠算一個穩定的中位數」。
THRESHOLDS = (1, 5, 30)


def _load() -> pd.DataFrame:
    """讀入所有季別 × 縣市的租賃案件,縣市名取自各季 manifest 而非硬編檔名前綴。

    檔名前綴(a=臺北、b=臺中…)是內政部自訂的,沒有官方保證跨季不變;manifest.csv
    每季都附,直接讀它就不會因為某一季換了編碼而默默把縣市對錯。
    """
    frames = []
    for season_dir in sorted(p for p in LVR.iterdir() if p.is_dir()):
        man = pd.read_csv(season_dir / "manifest.csv", dtype=str)
        cmap = dict(zip(man["name"], man["description"]))
        for f in sorted(glob.glob(str(season_dir / "*_lvr_land_c.csv"))):
            name = Path(f).name
            county = re.sub(r"不動產租賃$", "", cmap.get(name, "")).strip()
            t = pd.read_csv(f, dtype=str, low_memory=False)
            # 內政部每個檔的第一列是英文欄名的重複表頭,不濾掉會混進統計。不能比對
            # 「鄉鎮市區 == '鄉鎮市區'」——那一格裝的是英文的 the villages and...,
            # 比對中文欄名會整列漏掉。改用租賃年月日必為民國日期數字來認。
            t = t[t["租賃年月日"].fillna("").str.fullmatch(r"\d{6,7}")]
            frames.append(t.assign(county=county, season=season_dir.name))
    df = pd.concat(frames, ignore_index=True)
    print(f"[讀入] {len(frames)} 檔(季別 × 縣市),租賃案件 {len(df):,} 筆")
    return df


def _storefront(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """切出三種鬆緊不同的店面樣本。

    覆蓋率不足這種結論最怕的反駁是「你定義訂太嚴」,所以刻意一路放寬到超出合理範圍:
      strict  建物型態=店面(店鋪)。這才是我們真正要的標的。
      loose   ＋主要用途=商業用。涵蓋登記成辦公商業大樓、實際做店面的案件。
      widest  再＋住商用。這一層其實已經失真——住商混合的透天厝租金主要由住宅
              需求決定,拿來估店面租金會系統性低估——但正因為它偏向「讓覆蓋率
              好看」的方向失真,若連它都不夠,不足就不是定義造成的。
    """
    bt, mu = df["建物型態"].fillna(""), df["主要用途"].fillna("")
    tiers = {
        "strict": df[bt.str.contains("店面")],
        "loose": df[bt.str.contains("店面") | (mu == "商業用")],
        "widest": df[bt.str.contains("店面") | mu.isin(["商業用", "住商用"])],
    }
    print("[口徑] " + " / ".join(f"{k} {len(v):,} 筆" for k, v in tiers.items()))
    return tiers


def _target_towns() -> dict[str, pd.DataFrame]:
    """三份建議點位清單各自的鄉鎮集合。

    MCLP 是「從零開始鋪 30 點」的最優解,加密清單是「在現網上加點」的貪婪解,
    兩者的空間分布很不一樣(前者鋪向未服務的偏鄉,後者才會回到都會邊緣),
    所以租金可用性必須分開評估,不能只看其中一份就下結論。
    """
    def load(fn, county_col, town_col, head=None):
        d = pd.read_csv(PROCESSED / fn, dtype=str)
        if head:
            d = d.head(head)
        return d[[county_col, town_col]].rename(
            columns={county_col: "county", town_col: "town"})

    return {
        "MCLP 前 30 點": load("mclp_sites.csv", "county", "town"),
        "加密前 50 點": load("densify_sites.csv", "COUNTYNAME", "TOWNNAME", 50),
        "加密(缺口加權)前 50 點":
            load("densify_sites_deficit.csv", "COUNTYNAME", "TOWNNAME", 50),
    }


def _norm(s: pd.Series) -> pd.Series:
    """臺/台 在實價登錄與村里界圖之間並不一致,不統一會憑空生出零覆蓋。"""
    return s.astype(str).str.strip().str.replace("臺", "台", regex=False)


def main() -> None:
    df = _load()
    tiers = _storefront(df)
    names = list(tiers)

    town_counts = pd.concat(
        [(sub.assign(county=_norm(sub["county"]), town=_norm(sub["鄉鎮市區"]))
             .groupby(["county", "town"]).size().rename(k))
         for k, sub in tiers.items()], axis=1).fillna(0).astype(int)
    print("[鄉鎮] 全台 368 個鄉鎮市區中,有案件的:"
          + " / ".join(f"{k} {(town_counts[k] > 0).sum()}" for k in names))

    rows = []
    for label, tgt in _target_towns().items():
        towns = tgt.assign(county=_norm(tgt["county"]),
                           town=_norm(tgt["town"])).drop_duplicates()
        m = towns.merge(town_counts.reset_index(), on=["county", "town"], how="left")
        m[names] = m[names].fillna(0).astype(int)
        n = len(m)
        print(f"\n【{label}】落在 {n} 個鄉鎮")
        for k in THRESHOLDS:
            hits = " / ".join(f"{nm} {(m[nm] >= k).sum():2d} ({(m[nm] >= k).mean():5.1%})"
                              for nm in names)
            print(f"  案件數 ≥ {k:2d}:{hits}")
        m.insert(0, "list", label)
        rows.append(m.sort_values("widest"))

    res = pd.concat(rows, ignore_index=True)
    res.to_csv(OUT, index=False, encoding="utf-8-sig")
    print(f"\n[written] {OUT}")

    # 把零覆蓋的鄉鎮原樣列出來。覆蓋率是個百分比,看不出「缺的是哪一種地方」;
    # 而這批鄉鎮的名字本身就是結論的一部分——白地之所以是白地,跟這裡沒有商業
    # 租賃市場是同一件事的兩面。
    zero = res[res["widest"] == 0]
    if len(zero):
        print(f"\n完全沒有商業租賃案件的鄉鎮({len(zero)} 個點位所在):")
        for lab, g in zero.groupby("list", sort=False):
            names = "、".join(f"{r['county']}{r['town']}" for _, r in g.iterrows())
            print(f"  {lab}:{names}")


if __name__ == "__main__":
    main()
