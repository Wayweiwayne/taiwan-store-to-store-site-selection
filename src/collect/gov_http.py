"""政府開放資料下載 helper。

部分政府伺服器(如 opdadm.moi.gov.tw)憑證缺 Subject Key Identifier,
Python 3.14 的嚴格 SSL 驗證會拒絕。這些是公開、無認證的開放資料端點,
不傳送任何機密,故關閉憑證驗證是安全且務實的取捨。
"""
from __future__ import annotations

import sys
from pathlib import Path

import urllib3

import requests

# 本檔在 src/collect/ 下執行,共用設定與 TGOS 位址工具仍住在 src/pipeline/。
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from config import REQUEST_TIMEOUT, USER_AGENT

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def download(url: str, dest, timeout: int = 180) -> int:
    """下載至 dest,回傳位元組數。政府開放資料端點,verify=False。"""
    r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout, verify=False)
    r.raise_for_status()
    with open(dest, "wb") as f:
        f.write(r.content)
    return len(r.content)


def get_json(url: str, timeout: int = REQUEST_TIMEOUT):
    r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout, verify=False)
    r.raise_for_status()
    return r.json()
