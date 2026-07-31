# W2 資料品質驗證報告

> 對應 SA-3 任務:所得 join 對帳(異體字救回)+ 蝦皮智取分類驗證。
> 由主 session 補跑腳本產出(子代理無 Python 執行權限,僅撰寫腳本)。
> 最後更新:2026-07-24

---

## 任務 A:所得 join reconciliation

輸入唯讀 `village_master.csv`(7,986 村里)與 `income_village_111.csv`。所得中位數缺值 **278** 筆。

| 分類 | 筆數 | 說明 |
|---|---|---|
| direct_match | 7,708 | 縣市+鄉鎮+村里名直接命中(臺/台正規化後) |
| variant_matched | **0** | 套 SA-3 預設 20 條異體字對照後救回 |
| truly_missing_in_income | 278 | 該鄉鎮存在於所得檔,但此村里名對不上 |
| other | 0 | 連鄉鎮層級都不在所得檔 |
| **合計** | 7,986 | ✓ 自洽 |

**關鍵發現:SA-3 預設的 20 條異體字對照實際救回 0 筆。** 真正的落差型態並非單一異體字替換,而是:

1. **界圖用「方括號罕用字」寫法**:如 `新北市樹林區[獇]寮里`,界圖以 `[X]` 標註罕用字,所得檔則用其他寫法。
2. **連江縣馬祖多筆 VILLNAME 為空(nan)**:界圖有村里碼但無村里名(如 `09007010S31 連江縣南竿鄉`),本就無法以名稱 join,且這些多屬無人口村里。

278 筆缺口中,**227 筆同時無人口**(demand 本就排除),真正「有人口但缺所得」僅 **51 筆(0.66%)**。此為 v1 可接受範圍(DATA_SOURCES.md 已誠實記錄)。若第二輪要救回,需改為:剝除方括號標記 + base-char 對照,而非固定異體字對表——ROI 低,暫不投入。

**產出檔**(皆在 `progress_reports/audit/`):
- `income_variant_recovered.csv`(0 列)
- `_w2_reconcile_summary.csv`、`_w2_truly_missing.csv`(278 筆逐列)
- `_w2_taskA_reconcile.py`(稽核腳本)

**build_master.py 變更(SA-3 已寫入,未執行)**:新增 `income_join_method` 欄(direct / variant_matched / missing)與 `VARIANT_PAIRS`/`_apply_variants()`。因異體字對照實測救回 0,波次一收束重跑主表時此欄實質等同 direct/missing 兩值;保留欄位供後續改進。

---

## 任務 B:蝦皮門市型態分類驗證

輸入唯讀 `shopee_stores.csv`(3,493 家)。

**`is_zhiqu`(名稱含「智取」)× `sp_point_type` 交叉表:**

| is_zhiqu \ sp_point_type | 1 | 2 | 合計 |
|---|---|---|---|
| **0(一般店)** | 393 | 84 | 477 |
| **1(智取店)** | 3,014 | 2 | 3,016 |
| **合計** | 3,407 | 86 | 3,493 |

**結論:兩個分類欄是正交維度,名稱判智取的 3016/477 拆分正確。**

- `is_zhiqu`:門市**營運型態**——智取店(自助取件櫃,3,016)vs 一般店(477)。以名稱「智取」判定可靠。
- `sp_point_type=2`(86 家)**全數為「美廉社」合作通路**(如「美廉社 五股御成店」),`=1`(3,407)為蝦皮直營據點。此欄辨識的是**通路夥伴身分**,非取件型態。
- 交叉後:477 一般店 = 393 蝦皮直營一般店 + 84 美廉社;3,016 智取店幾乎全為 sp_point_type=1。

**建議**:分析保留 `is_zhiqu` 作為型態旗標;另可加派生欄 `is_pxmart = (sp_point_type==2)` 標記美廉社合作點,做通路結構分析時有用。

**其他欄位健全性**:`is_opening` 全為 1(3,493 家全營業);`point_status` 0=3,472 / 3=20 / 2=1;`store_id`/`station_id` 皆唯一(nunique=3,493,無重複);座標無異常(前述交叉驗證座標異常 0 筆)。

**產出檔**:`progress_reports/audit/shopee_type_sample.csv`(20 家抽樣)、
同目錄 `_w2_taskB_shopee.py`(稽核腳本)。
