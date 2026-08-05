"""單次請求層的重試。

原本只有 shopee.py 自帶重試,其餘四支爬蟲一有偶發錯誤就整支中斷——首次跑每週
快照時,全家就在第三個縣市收到一份壞掉的 JSONP 而整批失敗(重跑即正常)。
互動式執行時這只是重跑一次的成本,但排程是無人值守的,一次偶發失敗就等於那一週
的序列缺一格,而這種缺格補不回來。
"""
from __future__ import annotations

import time
from typing import Callable, TypeVar

T = TypeVar("T")


def with_retry(fn: Callable[[], T], *, label: str = "", tries: int = 3,
               base: float = 2.0) -> T:
    """重試 fn(),指數退避。全部失敗才把最後一個例外往外丟。

    不吞掉最終失敗:呼叫端(snapshot.py)需要知道這次抓取不完整,
    把不完整的清單當成有效觀測會被讀成一批門市集體退場。
    """
    for i in range(tries):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001 — 各來源的失敗型別不一,一律退避重試
            if i == tries - 1:
                raise
            wait = base * 2 ** i
            print(f"  [retry {i + 1}/{tries - 1}] {label}:{type(e).__name__} → {wait:.0f}s")
            time.sleep(wait)
    raise AssertionError("unreachable")
