# -*- coding: utf-8 -*-
"""把分析成果打包成一份可直接雙擊開啟的單檔互動報告 web/index.html。

村里界圖原始檔 38MB,直接轉 GeoJSON 仍有 5.6MB,且逐一 simplify 會在相鄰村里
之間留下裂縫。改走 TopoJSON:共用邊界只存一次、量化後以差分編碼,拓樸簡化不會
拆開鄰接關係,壓到 1.9MB 且沒有裂縫。

`report_template.html` 是手寫的版面(HTML/CSS/JS 皆可單獨編輯),本腳本只負責
把資料塞進 `/*__DATA__*/` 佔位處。這樣改版面不必動 Python、改資料不必動版面。

輸出 web/index.html:資料全部內嵌,雙擊即可開啟,不必架 server(外部只依賴
Leaflet 與底圖磚的 CDN,故仍需連網)。
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import topojson as tp

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "pipeline"))

from config import PROCESSED  # noqa: E402

OUT = ROOT / "web" / "index.html"
TEMPLATE = Path(__file__).with_name("report_template.html")

# 量化到 ~23m、拓樸簡化 ~66m:全國尺度看不出差別,離島輪廓仍完整
TOPOQUANTIZE = 2e4
TOPOSIMPLIFY = 0.0006
N_BINS = 6
MARKET_TYPES = ["蝦皮已覆蓋", "競爭已佔·高優先", "純未服務"]


def _round(a, nd: int) -> list:
    """轉成 JSON 可寫的 list,NaN 轉 None(JSON 沒有 NaN)。"""
    out = np.round(np.asarray(a, dtype=float), nd)
    return [None if not np.isfinite(v) else float(v) for v in out]


def _bins(x: pd.Series) -> list[float]:
    """等分位分級的界線;色階在 JS 端只做查表。"""
    q = np.linspace(0, 1, N_BINS + 1)[1:-1]
    return [round(float(v), 4) for v in x.dropna().quantile(q)]


def build_villages() -> tuple[dict, dict]:
    g = gpd.read_parquet(PROCESSED / "village_master.parquet")
    acc = pd.read_csv(PROCESSED / "accessibility.csv", dtype={"VILLCODE": str})
    acc = acc[["VILLCODE", "A_shopee_drive", "shopee_nearest_min", "shopee_n_15min",
               "ws_absolute", "ws_percapita", "market_type"]]
    d = g[["VILLCODE", "COUNTYNAME", "TOWNNAME", "VILLNAME", "population"]].merge(
        acc, on="VILLCODE", how="left")
    assert len(d) == len(g), "merge 改變了列數,拓樸順序會對不上"

    print(f"  建立拓樸({len(g):,} 村里,約需一分鐘)…")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        topo = tp.Topology(g[["geometry"]], prequantize=1e6,
                           topoquantize=TOPOQUANTIZE, toposimplify=TOPOSIMPLIFY,
                           shared_coords=False, prevent_oversimplify=True)
    t = json.loads(topo.to_json())
    for obj in t["objects"].values():                 # 屬性另以欄狀陣列傳,省 240KB
        for geom in obj["geometries"]:
            geom.pop("properties", None)

    counties = sorted(d["COUNTYNAME"].dropna().unique())
    cidx = {c: i for i, c in enumerate(counties)}
    # 可及性百分位:原始 A 值量級極小(1e-5),對讀者無意義,改給排名
    apct = d["A_shopee_drive"].rank(pct=True) * 100

    vil = {
        "counties": counties,
        "market_types": MARKET_TYPES,
        "county": [cidx.get(c, -1) for c in d["COUNTYNAME"]],
        "name": (d["TOWNNAME"].fillna("") + d["VILLNAME"].fillna("")).tolist(),
        "pop": [int(v) if np.isfinite(v) else 0 for v in d["population"]],
        "wsa": _round(d["ws_absolute"], 3),
        "wsp": _round(d["ws_percapita"], 3),
        "apct": _round(apct, 1),
        "mt": [MARKET_TYPES.index(v) if v in MARKET_TYPES else -1
               for v in d["market_type"]],
        "near": _round(d["shopee_nearest_min"], 1),
        "n15": [int(v) if np.isfinite(v) else 0 for v in d["shopee_n_15min"]],
        "bins": {"wsa": _bins(d["ws_absolute"]), "wsp": _bins(d["ws_percapita"]),
                 "apct": _bins(apct)},
    }
    return t, vil


def build_points() -> dict:
    sp = pd.read_csv(PROCESSED / "shopee_stores.csv")
    cvs = pd.read_csv(PROCESSED / "cvs_all.csv")
    chains = sorted(cvs["chain"].dropna().unique())
    ci = {c: i for i, c in enumerate(chains)}

    def xy(df, extra=None):
        cols = [df["lon"].round(4), df["lat"].round(4)]
        if extra is not None:
            cols.append(extra)
        return [list(r) for r in zip(*[c.tolist() for c in cols])]

    mclp = pd.read_csv(PROCESSED / "mclp_sites.csv")
    dens = pd.read_csv(PROCESSED / "densify_sites.csv").head(50)
    return {
        "chains": chains,
        "shopee": xy(sp, sp["is_zhiqu"].fillna(False).astype(int)),
        "cvs": xy(cvs, cvs["chain"].map(ci).fillna(-1).astype(int)),
        "mclp": [{"r": int(r.rank), "lon": round(r.lon, 4), "lat": round(r.lat, 4),
                  "n": f"{r.county}{r.town}{r.village}", "p": int(r.cover_pop_self)}
                 for r in mclp.itertuples()],
        "densify": [{"r": int(r.order), "lon": round(r.lon, 4),
                     "lat": round(r.lat, 4),
                     "n": f"{r.COUNTYNAME}{r.TOWNNAME}{r.VILLNAME}",
                     "p": int(r.population)} for r in dens.itertuples()],
    }


def main() -> None:
    topo, vil = build_villages()
    pts = build_points()
    payload = {"topo": topo, "vil": vil, **pts}
    blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    html = TEMPLATE.read_text(encoding="utf-8")
    assert "/*__DATA__*/" in html, "樣板缺少 /*__DATA__*/ 佔位"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html.replace("/*__DATA__*/", blob), encoding="utf-8")

    print(f"  資料 {len(blob) / 1e6:.2f} MB(村里 {len(vil['name']):,}、"
          f"蝦皮 {len(pts['shopee']):,}、競爭 {len(pts['cvs']):,})")
    print(f"[written] {OUT}  {OUT.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
