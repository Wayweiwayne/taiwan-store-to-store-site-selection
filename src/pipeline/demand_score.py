"""村里層級需求分數 Demand Score(Week-2)。

輸入:data/processed/village_master.csv(7,986 筆)
輸出:
  data/processed/demand_score.csv
  progress_reports/W2_demand_corr.md(相關矩陣與權重決策)

方法(可解釋性優先,不用 PCA):
  使用 4 個變數 —— young_pop(20–39,沿用 Week-1 定義)、households、
  income_median(所得中位數,千元)、pop_density。
  Step 1 Pearson 相關檢查:|r|>0.85 的配對,保留語意較直接者
          (凡涉及 households 一律保留 households),另一者權重減半 0.5。
  Step 2 標準化:pop_density、income_median 厚尾 → log1p 再 z-score;
          young_pop、households → 直接 z-score。皆於有效子集計算。
  Step 3 加權合成:等權起步(各 0.25)→ 套用 Step 1 調整 → 正規化總和=1。

缺失值政策(排除並標記):
  僅對「四個必要變數皆非空」的村里計分。任一缺失者 demand_score=NaN,
  並標記 include_in_demand=False 與 excluded_reason
  (no_population / no_income / other)。標準化統計量只用有效子集。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from config import PROCESSED, ROOT

# 分析用四變數
VARS = ["young_pop", "households", "income_median", "pop_density"]
# 厚尾 → 先 log1p 再 z-score
LOG_VARS = ["pop_density", "income_median"]
CORR_THRESHOLD = 0.85
BASE_WEIGHT = 0.25  # 等權起步

MASTER_CSV = PROCESSED / "village_master.csv"
OUT_CSV = PROCESSED / "demand_score.csv"
CORR_MD = ROOT / "progress_reports" / "W2_demand_corr.md"


def load_master() -> pd.DataFrame:
    return pd.read_csv(MASTER_CSV, dtype={"VILLCODE": str}, encoding="utf-8-sig")


def classify_exclusion(row: pd.Series) -> tuple[bool, str]:
    """回傳 (include_in_demand, excluded_reason)。"""
    pop_missing = pd.isna(row["young_pop"]) or pd.isna(row["households"]) or pd.isna(row["pop_density"])
    inc_missing = pd.isna(row["income_median"])
    if not pop_missing and not inc_missing:
        return True, ""
    # 無人口(外島/軍事/無人區):young_pop 或 households 或 pop_density 缺
    if pop_missing:
        return False, "no_population"
    # 有人口但無所得(異體字未配)
    if inc_missing:
        return False, "no_income"
    return False, "other"


def compute_correlation(valid: pd.DataFrame) -> pd.DataFrame:
    """對四個原始變數(有效子集)做 Pearson 相關矩陣。"""
    return valid[VARS].corr(method="pearson")


def decide_weights(corr: pd.DataFrame) -> tuple[dict, list]:
    """依 Step 1 規則決定權重。回傳 (final_weights, decisions)。

    等權起步 → 對 |r|>0.85 的配對,保留 households(若涉及);否則保留語意較
    直接者(young_pop 直接代表目標客群、income_median 直接代表購買力,
    pop_density 為衍生密度,語意較間接)→ 被降者權重 ×0.5 → 正規化。
    """
    weights = {v: BASE_WEIGHT for v in VARS}
    halved: set = set()
    decisions = []

    # 語意直接性排序(數字越小越直接,優先保留);households 具最高優先
    directness = {"households": 0, "young_pop": 1, "income_median": 1, "pop_density": 2}

    n = len(VARS)
    for i in range(n):
        for j in range(i + 1, n):
            a, b = VARS[i], VARS[j]
            r = corr.loc[a, b]
            if abs(r) > CORR_THRESHOLD:
                # households 一律保留;否則保留 directness 較小(較直接)者
                if directness[a] <= directness[b]:
                    keep, drop = a, b
                else:
                    keep, drop = b, a
                halved.add(drop)
                decisions.append(
                    {"pair": (a, b), "r": float(r), "keep": keep, "halved": drop}
                )

    for v in halved:
        weights[v] *= 0.5

    total = sum(weights.values())
    weights = {v: w / total for v, w in weights.items()}
    return weights, decisions


def standardize(valid: pd.DataFrame) -> pd.DataFrame:
    """在有效子集上標準化,回傳含 *_z 欄的 DataFrame(index 對齊 valid)。"""
    z = pd.DataFrame(index=valid.index)
    for v in VARS:
        x = valid[v].astype(float)
        if v in LOG_VARS:
            x = np.log1p(x)
        mean, std = x.mean(), x.std(ddof=0)
        z[v + "_z"] = (x - mean) / std
    return z


def main() -> None:
    df = load_master()
    assert len(df) == 7986, f"預期 7,986 筆,實得 {len(df)}"

    # --- 缺失值分類 ---
    incl_reason = df.apply(classify_exclusion, axis=1, result_type="expand")
    df["include_in_demand"] = incl_reason[0].astype(bool)
    df["excluded_reason"] = incl_reason[1]

    valid = df[df["include_in_demand"]].copy()

    # --- Step 1 相關性 ---
    corr = compute_correlation(valid)
    weights, decisions = decide_weights(corr)

    # --- Step 2 標準化(有效子集)---
    z = standardize(valid)
    zcols = {
        "young_pop_z": "young_pop_z",
        "household_z": "households_z",
        "income_median_z": "income_median_z",
        "pop_density_z": "pop_density_z",
    }
    # 對齊輸出 schema 欄名(household_z 對應 households_z)
    df["young_pop_z"] = np.nan
    df["household_z"] = np.nan
    df["income_median_z"] = np.nan
    df["pop_density_z"] = np.nan
    df.loc[valid.index, "young_pop_z"] = z["young_pop_z"]
    df.loc[valid.index, "household_z"] = z["households_z"]
    df.loc[valid.index, "income_median_z"] = z["income_median_z"]
    df.loc[valid.index, "pop_density_z"] = z["pop_density_z"]

    # --- Step 3 加權合成 ---
    df["demand_score"] = np.nan
    score = (
        weights["young_pop"] * df.loc[valid.index, "young_pop_z"]
        + weights["households"] * df.loc[valid.index, "household_z"]
        + weights["income_median"] * df.loc[valid.index, "income_median_z"]
        + weights["pop_density"] * df.loc[valid.index, "pop_density_z"]
    )
    df.loc[valid.index, "demand_score"] = score

    # --- 輸出 CSV ---
    out_cols = [
        "VILLCODE", "young_pop_z", "household_z", "income_median_z",
        "pop_density_z", "demand_score", "include_in_demand", "excluded_reason",
    ]
    df[out_cols].to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

    # --- 健全性:demand_score vs 各標準化變數相關 ---
    sanity = {}
    for zc in ["young_pop_z", "household_z", "income_median_z", "pop_density_z"]:
        sanity[zc] = float(df.loc[valid.index, "demand_score"].corr(df.loc[valid.index, zc]))

    write_corr_report(corr, decisions, weights, df, sanity)
    print_summary(df, weights, decisions, sanity)


def write_corr_report(corr, decisions, weights, df, sanity) -> None:
    n_total = len(df)
    n_scored = int(df["include_in_demand"].sum())
    reason_counts = df.loc[~df["include_in_demand"], "excluded_reason"].value_counts().to_dict()

    lines = []
    lines.append("# W2 Demand Score — 相關矩陣與權重決策紀錄\n")
    lines.append(f"有效子集(四變數皆非空)= **{n_scored}** 筆;相關矩陣於此子集計算。\n")

    lines.append("## Step 1 Pearson 相關矩陣(四原始變數)\n")
    lines.append("| | " + " | ".join(VARS) + " |")
    lines.append("|---|" + "---|" * len(VARS))
    for a in VARS:
        row = " | ".join(f"{corr.loc[a, b]:.4f}" for b in VARS)
        lines.append(f"| **{a}** | {row} |")
    lines.append("")

    lines.append("## 高相關配對處置(|r| > 0.85)\n")
    if not decisions:
        lines.append("無任何配對 |r| > 0.85,四變數皆維持等權基準(各 0.25),不做權重調整。\n")
    else:
        lines.append(f"共 **{len(decisions)}** 組配對超過門檻:\n")
        lines.append("| 配對 | r | 保留 | 減半(×0.5) | 理由 |")
        lines.append("|---|---|---|---|---|")
        for d in decisions:
            a, b = d["pair"]
            reason = (
                "涉及 households,依規則一律保留 households"
                if "households" in (d["keep"],) or "households" in (a, b) and d["keep"] == "households"
                else f"保留語意較直接者 {d['keep']}"
            )
            lines.append(f"| {a} × {b} | {d['r']:.4f} | {d['keep']} | {d['halved']} | {reason} |")
        lines.append("")

    lines.append("## Step 3 最終權重(正規化後總和=1)\n")
    lines.append("| 變數 | 權重 |")
    lines.append("|---|---|")
    for v in VARS:
        lines.append(f"| {v} | {weights[v]:.4f} |")
    lines.append(f"| **合計** | {sum(weights.values()):.4f} |")
    lines.append("")

    lines.append("## 筆數自洽\n")
    lines.append(f"- 總村里:{n_total}")
    lines.append(f"- 計分(include_in_demand=True):{n_scored}")
    for k, v in reason_counts.items():
        lines.append(f"- 排除 {k}:{v}")
    lines.append(f"- 檢核:{n_scored} + {sum(reason_counts.values())} = {n_scored + sum(reason_counts.values())} (應=7986)")
    lines.append("")

    lines.append("## 合成健全性檢查\n")
    lines.append("demand_score 與各標準化變數的相關係數(>0.95 表示單一變數主導→失敗):\n")
    lines.append("| 標準化變數 | 與 demand_score 之 r |")
    lines.append("|---|---|")
    for k, v in sanity.items():
        flag = " ⚠️主導" if abs(v) > 0.95 else ""
        lines.append(f"| {k} | {v:.4f}{flag} |")
    lines.append("")
    if any(abs(v) > 0.95 for v in sanity.values()):
        lines.append("**警告:偵測到單一變數主導,合成可能失敗,需檢查。**\n")
    else:
        lines.append("無單一變數主導,合成健全。\n")

    CORR_MD.write_text("\n".join(lines), encoding="utf-8")


def print_summary(df, weights, decisions, sanity) -> None:
    valid_score = df.loc[df["include_in_demand"], "demand_score"]
    reason_counts = df.loc[~df["include_in_demand"], "excluded_reason"].value_counts().to_dict()
    print("=== Demand Score 摘要 ===")
    print(f"輸出:{OUT_CSV}")
    print(f"總筆數 7986 | 計分 {int(df['include_in_demand'].sum())} | 排除 {reason_counts}")
    print(f"權重:{ {v: round(weights[v], 4) for v in VARS} }")
    print(f"高相關配對數(|r|>0.85):{len(decisions)}")
    print(f"demand_score min/median/max = {valid_score.min():.4f} / {valid_score.median():.4f} / {valid_score.max():.4f}")
    print(f"健全性(vs 標準化變數):{ {k: round(v, 4) for k, v in sanity.items()} }")


if __name__ == "__main__":
    main()
