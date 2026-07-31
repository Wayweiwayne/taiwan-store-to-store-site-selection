"""Central config: paths and data-source URLs for the Week-1 data pipeline."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW = DATA / "raw"
INTERIM = DATA / "interim"
PROCESSED = DATA / "processed"

for _p in (RAW, INTERIM, PROCESSED):
    _p.mkdir(parents=True, exist_ok=True)

# --- Data sources ---
# 四大超商門市座標(GitHub 現成資料集)
CVS_SOURCES = {
    # ctiml/convenience-store-data — 7-11, FamilyMart, Hi-Life, OK
    "ctiml_base": "https://raw.githubusercontent.com/ctiml/convenience-store-data/master",
}

# 蝦皮店到店官方門市查詢 API(2026-07-24 由 spx.tw/service-point 前端 XHR 逆向取得)
# GET,公開無需 auth/cookie;每次呼叫回傳半徑內「最近 100 筆」→ 需 quadtree 細分蒐集全台。
SHOPEE_AROUND_LIST = "https://spx.tw/api/service-point/point/around/list"
SHOPEE_PAGE_CAP = 100  # API 單次回傳上限,達此值代表該格未取盡,須細分

# 內政部村里單齡人口(data.gov.tw dataset 77132)
POP_DATASET = "https://data.gov.tw/dataset/77132"

# 使用者代理,降頻爬取用
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
REQUEST_TIMEOUT = 30
CRAWL_DELAY = 1.0  # 秒,禮貌爬取
