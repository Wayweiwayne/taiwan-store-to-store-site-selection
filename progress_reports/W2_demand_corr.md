# W2 Demand Score — 相關矩陣與權重決策紀錄

有效子集(四變數皆非空)= **7708** 筆;相關矩陣於此子集計算。

## Step 1 Pearson 相關矩陣(四原始變數)

| | young_pop | households | income_median | pop_density |
|---|---|---|---|---|
| **young_pop** | 1.0000 | 0.9701 | 0.3862 | 0.3141 |
| **households** | 0.9701 | 1.0000 | 0.4573 | 0.3893 |
| **income_median** | 0.3862 | 0.4573 | 1.0000 | 0.3070 |
| **pop_density** | 0.3141 | 0.3893 | 0.3070 | 1.0000 |

## 高相關配對處置(|r| > 0.85)

共 **1** 組配對超過門檻:

| 配對 | r | 保留 | 減半(×0.5) | 理由 |
|---|---|---|---|---|
| young_pop × households | 0.9701 | households | young_pop | 涉及 households,依規則一律保留 households |

## Step 3 最終權重(正規化後總和=1)

| 變數 | 權重 |
|---|---|
| young_pop | 0.1429 |
| households | 0.2857 |
| income_median | 0.2857 |
| pop_density | 0.2857 |
| **合計** | 1.0000 |

## 筆數自洽

- 總村里:7986
- 計分(include_in_demand=True):7708
- 排除 no_population:227
- 排除 no_income:51
- 檢核:7708 + 278 = 7986 (應=7986)

## 合成健全性檢查

demand_score 與各標準化變數的相關係數(>0.95 表示單一變數主導→失敗):

| 標準化變數 | 與 demand_score 之 r |
|---|---|
| young_pop_z | 0.8324 |
| household_z | 0.8805 |
| income_median_z | 0.7696 |
| pop_density_z | 0.7886 |

無單一變數主導,合成健全。
