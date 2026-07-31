# -*- coding: utf-8 -*-
"""Task B: 蝦皮 sp_point_type 驗證 + value_counts + 20 家抽樣。"""
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
OUT = ROOT / "progress_reports"


def main():
    df = pd.read_csv(PROC / "shopee_stores.csv", dtype=str)
    print(f"[shopee_stores] rows={len(df)}  cols={list(df.columns)}")
    print(f"[is_zhiqu] {df['is_zhiqu'].value_counts().to_dict()}")

    print("\n=== sp_point_type value_counts (完整) ===")
    print(df["sp_point_type"].value_counts(dropna=False).to_string())

    print("\n=== 各欄位 value_counts 前10 ===")
    for col in df.columns:
        print(f"\n--- {col} (nunique={df[col].nunique(dropna=False)}) ---")
        print(df[col].value_counts(dropna=False).head(10).to_string())

    # 20 家抽樣：is_zhiqu 智取(1) 10 家 + 一般(0) 10 家，random_state=42
    zhiqu = df[df["is_zhiqu"] == "1"].sample(n=10, random_state=42)
    normal = df[df["is_zhiqu"] == "0"].sample(n=10, random_state=42)
    sample = pd.concat([zhiqu, normal], ignore_index=True)
    sample["classified_as"] = sample["is_zhiqu"].map({"1": "智取店", "0": "一般店"})
    out = pd.DataFrame({
        "store_id": sample["store_id"],
        "name": sample["name"],
        "address": sample["address"],
        "classified_as": sample["classified_as"],
        "official_type": "",
        "match": "",
    })
    out.to_csv(OUT / "shopee_type_sample.csv", index=False, encoding="utf-8-sig")
    print(f"\n[written] {OUT / 'shopee_type_sample.csv'}  rows={len(out)}")


if __name__ == "__main__":
    main()
