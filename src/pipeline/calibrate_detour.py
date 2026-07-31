# -*- coding: utf-8 -*-
"""校準「繞路係數」與「開車有效速度」——供全台可及性以直線距離近似路網。

國家級 OSMnx/networkx routing 不可行(百萬節點)。改採:
  1. 在代表性樣本區(都會/郊區/鄉間)實建 OSMnx 走路+開車路網;
  2. 抽 OD node 對,算 網路最短路長 / 直線(haversine)距離 = 繞路係數;
  3. 開車另以 OSMnx add_edge_speeds/travel_times 推「有效速度」(km/h);
  4. 全台 E2SFCA 以  travel_time = haversine × 繞路係數 / 速度  近似。
產出校準報告 progress_reports/W2_detour_calibration.md 與 _calib.csv。
"""
from __future__ import annotations

import random
import time
from math import asin, cos, radians, sin, sqrt

import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd

from config import PROCESSED  # noqa: F401  (確保 config 路徑可用)
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "progress_reports"

SAMPLES = [
    ("中正區, 台北市, 台灣", "urban_dense"),
    ("西屯區, 台中市, 台灣", "suburban"),
    ("名間鄉, 南投縣, 台灣", "rural"),
]
N_PAIRS = 300
WALK_SPEED_KMH = 4.8   # 標準步行速
SEED = 42


def haversine_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * r * asin(sqrt(a))


def sample_ratios(G, n_pairs, rng, with_time=False):
    nodes = list(G.nodes)
    xy = {nd: (G.nodes[nd]["y"], G.nodes[nd]["x"]) for nd in nodes}
    ratios, speeds = [], []
    tries = 0
    while len(ratios) < n_pairs and tries < n_pairs * 8:
        tries += 1
        a, b = rng.sample(nodes, 2)
        la, lo = xy[a]; lb, lo2 = xy[b]
        straight = haversine_m(la, lo, lb, lo2)
        if straight < 200:  # 太近的略過,避免比值不穩
            continue
        try:
            net_len = nx.shortest_path_length(G, a, b, weight="length")
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            continue
        if net_len <= 0:
            continue
        ratios.append(net_len / straight)
        if with_time:
            try:
                tt = nx.shortest_path_length(G, a, b, weight="travel_time")  # 秒
                if tt > 0:
                    speeds.append((net_len / tt) * 3.6)  # m/s -> km/h
            except (nx.NetworkXNoPath, nx.NodeNotFound):
                pass
    return np.array(ratios), np.array(speeds)


def main():
    rng = random.Random(SEED)
    rows = []
    for place, tag in SAMPLES:
        for mode in ("walk", "drive"):
            t = time.time()
            try:
                G = ox.graph_from_place(place, network_type=mode)
            except Exception as e:  # noqa: BLE001
                print(f"[{tag}/{mode}] 下載失敗 {e}")
                continue
            with_time = mode == "drive"
            if with_time:
                G = ox.add_edge_speeds(G)
                G = ox.add_edge_travel_times(G)
            ratios, speeds = sample_ratios(G, N_PAIRS, rng, with_time=with_time)
            row = {
                "place": place, "tag": tag, "mode": mode,
                "nodes": G.number_of_nodes(), "edges": G.number_of_edges(),
                "n_pairs": len(ratios),
                "detour_median": round(float(np.median(ratios)), 4) if len(ratios) else None,
                "detour_mean": round(float(np.mean(ratios)), 4) if len(ratios) else None,
                "detour_p90": round(float(np.percentile(ratios, 90)), 4) if len(ratios) else None,
                "eff_speed_kmh": round(float(np.median(speeds)), 2) if len(speeds) else None,
                "sec": round(time.time() - t, 1),
            }
            rows.append(row)
            print(f"[{tag}/{mode}] nodes={row['nodes']} detour_med={row['detour_median']} "
                  f"speed={row['eff_speed_kmh']} ({row['sec']}s)")
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "_w2_detour_calib.csv", index=False, encoding="utf-8-sig")

    # 彙總各模式建議係數(取樣本中位數的中位)
    print("\n=== 建議校準值(各模式跨樣本中位)===")
    for mode in ("walk", "drive"):
        sub = df[df["mode"] == mode]
        det = sub["detour_median"].dropna()
        if len(det):
            print(f"  {mode}: detour={det.median():.3f}", end="")
            if mode == "drive":
                sp = sub["eff_speed_kmh"].dropna()
                print(f"  eff_speed={sp.median():.1f} km/h" if len(sp) else "  eff_speed=NA")
            else:
                print(f"  speed(固定)={WALK_SPEED_KMH} km/h")
    print(f"\n[written] {OUT / '_w2_detour_calib.csv'}")


if __name__ == "__main__":
    main()
