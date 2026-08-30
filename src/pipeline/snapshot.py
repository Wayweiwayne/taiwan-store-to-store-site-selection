"""每週門市快照:把「現在有哪些店」定期存檔,累積成可做進退場分析的時間序列。

§1e 用稅籍檔做了世代分析,但稅籍只有設立日期、沒有歇業日期,所以「何時關的」
永遠推不出來。唯一的解法是從今天開始自己記:每週把五個來源的門市清單原樣存下,
連續 8 週以上就能算進場 hazard 與退場存活曲線。這份資料補不回來——今天不存,
下週就永遠少一格。

刻意只存「店在不在」,不存座標:
    退場偵測只需要 store_id 的出現與消失。萊爾富與 OK 的來源沒有座標、要靠 TGOS
    人工批次補,若把座標當成快照的前提,這兩家就只能每 1–3 天跟一次、實際上等於
    做不了。座標改成對「新出現的地址」事後補,週頻率就五家都跟得上。

最重要的一件事是 guard_ratio:
    抓取失敗、對方改版、被擋 IP,在資料上跟「這週倒了一堆店」長得一模一樣。
    若不擋,一次靜默的半殘抓取就會在存活曲線上偽造一個崩盤,而且事後無從分辨。
    因此本檔數比上一次有效快照少超過 GUARD_RATIO 時,一律標成 suspect 存檔備查,
    但不列入有效觀測——寧可少一週,不可多一個假事件。
"""
from __future__ import annotations

import hashlib
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from config import DATA, ROOT

# 五支爬蟲住在 src/collect/(一次性採集,與分析線分開),但快照每週都要呼叫它們。
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collect"))

SNAP = DATA / "snapshots"
# 快照本體放 data/(未進版控、量大),但 manifest 是「這期到底有沒有抓成功」的唯一
# 稽核紀錄,必須跟著程式碼一起進版控,否則事後無法證明序列沒有斷過。
MANIFEST = ROOT / "progress_reports" / "snapshot_manifest.csv"

GUARD_RATIO = 0.80   # 本次 / 上次有效筆數低於此值即視為抓取異常,不列入有效觀測
GUARD_MIN = 50       # 首次快照的最低筆數,擋住「整包空的」也被當成基準


def _fetch_shopee() -> pd.DataFrame:
    import shopee
    return shopee.to_frame(shopee.crawl())


def _fetch(mod_name: str):
    def go() -> pd.DataFrame:
        return __import__(mod_name).crawl()
    return go


SOURCES = {
    "shopee": _fetch_shopee,
    "seven_eleven": _fetch("cvs_seven"),
    "family_mart": _fetch("cvs_family"),
    "hi_life": _fetch("cvs_hilife"),
    "ok_mart": _fetch("okmart"),
}


def _manifest() -> pd.DataFrame:
    cols = ["date", "source", "status", "n_rows", "n_prev", "sha256", "fetched_at", "note"]
    if MANIFEST.exists():
        return pd.read_csv(MANIFEST, dtype=str)
    return pd.DataFrame(columns=cols)


def _last_ok(man: pd.DataFrame, source: str) -> pd.Series | None:
    d = man[(man["source"] == source) & (man["status"] == "ok")]
    return d.iloc[-1] if len(d) else None


def capture(date: str | None = None, only: str | None = None) -> None:
    """抓取所有來源並存成一期快照。單一來源失敗不影響其他來源。"""
    date = date or datetime.now().strftime("%Y-%m-%d")
    out_dir = SNAP / date
    out_dir.mkdir(parents=True, exist_ok=True)
    man = _manifest()
    rows = []

    for name, fetch in SOURCES.items():
        if only and name != only:
            continue
        prev = _last_ok(man, name)
        n_prev = int(prev["n_rows"]) if prev is not None else 0
        rec = {"date": date, "source": name, "n_prev": n_prev, "sha256": "",
               "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "note": ""}
        try:
            df = fetch()
        # cvs_hilife 用 SystemExit 表示 API 改版,而 SystemExit 不繼承 Exception,
        # 只接 Exception 會讓它打穿這裡、把後面還沒抓的來源一起帶走。
        except (Exception, SystemExit) as e:
            rec |= {"status": "failed", "n_rows": 0,
                    "note": f"{type(e).__name__}: {e}".replace("\n", " ")[:200]}
            print(f"  [failed ] {name}: {rec['note'][:100]}")
            rows.append(rec)
            continue

        p = out_dir / f"{name}.csv"
        df.to_csv(p, index=False, encoding="utf-8-sig")
        rec["n_rows"] = len(df)
        rec["sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()[:16]

        if n_prev == 0:
            ok = len(df) >= GUARD_MIN
            rec["note"] = "" if ok else f"首次快照筆數過低(< {GUARD_MIN})"
        else:
            ok = len(df) >= n_prev * GUARD_RATIO
            rec["note"] = "" if ok else (
                f"筆數較上次有效快照少 {(1 - len(df) / n_prev):.1%},超過 "
                f"{1 - GUARD_RATIO:.0%} 門檻,判為抓取異常而非集體退場")
        rec["status"] = "ok" if ok else "suspect"
        mark = "ok     " if ok else "SUSPECT"
        print(f"  [{mark}] {name}: {len(df):,} 筆"
              + (f"(上次 {n_prev:,})" if n_prev else "(首次)")
              + (f" ← {rec['note']}" if rec["note"] else ""))
        rows.append(rec)

    man = pd.concat([man, pd.DataFrame(rows)], ignore_index=True)
    man.to_csv(MANIFEST, index=False, encoding="utf-8-sig")

    n_ok = sum(r["status"] == "ok" for r in rows)
    n_susp = sum(r["status"] == "suspect" for r in rows)
    n_fail = sum(r["status"] == "failed" for r in rows)
    print(f"\n本期結果:ok {n_ok} / suspect {n_susp} / failed {n_fail}")

    # 全軍覆沒代表的是環境層級的問題(import 壞掉、沒網路),不是單一來源改版。
    # 這種情況下留著空目錄最危險——事後看目錄列表會以為這期有抓到。刪掉並以
    # 非零離開,讓排程器與 cron.log 兩邊都留下看得見的失敗紀錄。
    if rows and n_ok == 0 and n_susp == 0:
        if not any(out_dir.iterdir()):
            out_dir.rmdir()
        print(f"[FATAL] 全部 {n_fail} 個來源都失敗,已刪除空的 {out_dir.name} 目錄")
        sys.exit(1)

    print(f"[written] {out_dir}\n[written] {MANIFEST}")


def diff(source: str | None = None) -> pd.DataFrame:
    """比對每個來源最近兩次**有效**快照,列出進場、退場與地址異動。

    只比對 status=ok 的期別:suspect 期若參與比對,會同時偽造一批退場與下一期
    的一批進場。
    """
    man = _manifest()
    out = []
    for name in SOURCES:
        if source and name != source:
            continue
        ok = man[(man["source"] == name) & (man["status"] == "ok")]
        if len(ok) < 2:
            print(f"[{name}] 有效快照僅 {len(ok)} 期,還不能比對")
            continue
        d0, d1 = ok.iloc[-2]["date"], ok.iloc[-1]["date"]
        a = pd.read_csv(SNAP / d0 / f"{name}.csv", dtype={"store_id": str})
        b = pd.read_csv(SNAP / d1 / f"{name}.csv", dtype={"store_id": str})
        a, b = a.drop_duplicates("store_id"), b.drop_duplicates("store_id")
        ida, idb = set(a["store_id"]), set(b["store_id"])
        both = a.merge(b, on="store_id", suffixes=("_0", "_1"))
        moved = both[both["address_0"].fillna("") != both["address_1"].fillna("")]

        for sid in sorted(idb - ida):
            out.append({"source": name, "from": d0, "to": d1, "event": "entry",
                        "store_id": sid})
        for sid in sorted(ida - idb):
            out.append({"source": name, "from": d0, "to": d1, "event": "exit",
                        "store_id": sid})
        for _, r in moved.iterrows():
            out.append({"source": name, "from": d0, "to": d1, "event": "moved",
                        "store_id": r["store_id"],
                        "addr_0": r["address_0"], "addr_1": r["address_1"]})
        print(f"[{name}] {d0} → {d1}:進場 {len(idb - ida)}、退場 {len(ida - idb)}、"
              f"地址異動 {len(moved)}(期末 {len(idb):,} 家)")

    res = pd.DataFrame(out)
    if len(res):
        p = SNAP / "latest_diff.csv"
        res.to_csv(p, index=False, encoding="utf-8-sig")
        print(f"\n[written] {p}")
    return res


def status() -> None:
    """看目前累積了幾期、離「可做存活分析」還差多遠。"""
    man = _manifest()
    if not len(man):
        print("尚無快照。先跑 python snapshot.py capture")
        return
    piv = (man.assign(n=man["n_rows"].astype(int))
              .pivot_table(index="date", columns="source", values="n",
                           aggfunc="last")
              .fillna(0).astype(int))
    print(piv.to_string())
    bad = man[man["status"] != "ok"]
    if len(bad):
        print("\n非有效期別(不參與比對):")
        for _, r in bad.iterrows():
            print(f"  {r['date']} {r['source']:14s} {r['status']:8s} {r['note'][:70]}")
    n_ok = man[man["status"] == "ok"].groupby("source")["date"].nunique()
    print(f"\n有效期數:\n{n_ok.to_string()}")
    print(f"存活分析目標 ≥ 8 期,最少的來源還差 {max(0, 8 - int(n_ok.min()))} 期")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "capture"
    arg = sys.argv[2] if len(sys.argv) > 2 else None
    if cmd == "capture":
        # 補抓單一來源時傳的是來源名而不是日期,分辨錯會建出一個叫 family_mart 的期別
        capture(only=arg) if arg in SOURCES else capture(date=arg)
    elif cmd == "diff":
        diff(arg)
    else:
        status()
