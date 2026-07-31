# Week 2 波次 1 — Sub-agent 任務指令

> 對應:`03_W2執行計畫_含分工.md`(原 Agent A/B/C 三線分工的改寫版)
> 本檔用途:直接複製貼上給 Claude Code 的三個 sub-agent 任務
> 波次 1 的三個任務**彼此完全獨立**,可同時派發

---

## 0. 派發前你必須先做完的事

這些是 sub-agent 做不到或不該做的,先自己處理:

- [ ] **TGOS API key 已申請下來並測試過**(填表、收信、同意條款,agent 無法代辦)
      拿到後跑一次單一地址測試,確認回傳格式,把範例回應貼進 SA-2 的 prompt
- [ ] **確認萊爾富/OK 的地址清單檔案路徑與欄位名**(下面 prompt 裡的 `<<<路徑>>>` 要換掉)
- [ ] **P4 / P5 自己做掉**(十分鐘的事,派 agent 的來回成本比自己做高)
      - `.gitignore` 加 `data/raw/shopee_points.csv`
      - README 資料段註明「原始點位由 pipeline 重跑取得」
      - 三個下載檔補 SHA256、`verify=False` 加註解
- [ ] OSRM 架設**不在波次 1**,但建議現在就開始跑(extract/customize 要等很久),
      等波次 2 才會用到

---

## 1. 共用前言(貼在每個任務 prompt 的最前面)

Sub-agent 不繼承你的對話歷史,也不知道 Week 1 做了什麼。以下這段三個任務都要帶:

```
【專案背景】
台灣蝦皮店到店「服務白地」分析。目標是找出有超商但無蝦皮取貨點、
或兩者皆不可及的村里,作為展店建議的依據。這是作品集專案,
方法可解釋性優先於模型複雜度。

【Week 1 已交付】
- data/processed/village_master.csv  村里主表,7,986 筆
- data/processed/cvs_711_family.csv  7-11 + 全家門市,11,869 筆
- data/processed/shopee_stores.csv   蝦皮門市,3,493 筆

【全專案鐵則】
1. VILLCODE 一律以字串型別讀寫,保留前導零。
   讀檔一律指定 dtype={'VILLCODE': str}。這是本專案最常見的 silent bug 來源。
2. 所有中間產物必須由 src/pipeline/ 底下的腳本重跑產生。
   禁止手動編輯 data/processed/ 內的任何檔案。
3. 不要改動不屬於你這個任務的檔案。
4. 遇到規格上的疑義,停下來在回報中列出問題,不要自行決定後繼續跑。

【回報格式】
完成後只回傳:
(a) 產出檔案路徑與筆數
(b) 關鍵數字(各任務下方指定)
(c) 遇到的問題與你的處置
不要回傳完整程式碼、不要回傳資料內容預覽。
```

---

## 2. SA-1 — Demand Score

**依賴**:無,可立即開工
**唯一交付物**:`data/processed/demand_score.csv`

```
【任務】建構村里層級的需求分數 Demand Score。

【輸入】
data/processed/village_master.csv(7,986 筆,dtype={'VILLCODE': str})

【使用變數】
1. 年輕人口數(15–49 歲)
2. 家戶數
3. 所得中位數
4. 人口密度(人/km²)

註:所得一律使用中位數,不使用平均數。

【步驟】

Step 1 — 相關性檢查(先做,結果會影響後續)
對四個原始變數做 Pearson 相關矩陣,輸出到 docs/W2_demand_corr.md。
預期人口密度×家戶數、年輕人口×家戶數會高度相關。

若任兩變數 |r| > 0.85,依以下規則處置:
  - 保留語意較直接的那個(涉及家戶數時一律保留家戶數)
  - 另一個變數的權重減半(0.5),不是刪除
  - 在 docs/W2_demand_corr.md 記錄「哪兩個變數、r 值多少、保留誰、為什麼」
不要用 PCA。本專案可解釋性優先。

Step 2 — 標準化
- 人口密度、所得中位數:厚尾分布,先 log1p 再做 z-score
- 年輕人口數、家戶數:直接 z-score
缺失值處理方式請在回報中說明你採用了什麼(不要靜默填 0)。

Step 3 — 加權合成
β 等權起步(各 0.25),再套用 Step 1 決定的權重調整,權重最後重新正規化至總和為 1。
demand_score = Σ(權重 × 標準化值)

【輸出 schema】
data/processed/demand_score.csv
  VILLCODE            str,保留前導零
  young_pop_z         float
  household_z         float
  income_median_z     float   (log1p 後標準化)
  pop_density_z       float   (log1p 後標準化)
  demand_score        float

【Definition of Done】
- 7,986 筆全部有 demand_score,無 NaN
- docs/W2_demand_corr.md 內含相關矩陣與權重決策紀錄
- demand_score 的分布做過檢查:不應該有單一變數主導(檢查
  demand_score 與各單一變數的相關係數,若任一 > 0.95 表示合成失敗)

【回報關鍵數字】
- 相關矩陣中 |r| > 0.85 的配對有幾組、分別是誰
- 最終採用的四個權重
- demand_score 的 min / median / max
- demand_score 與各單一變數的相關係數(四個值)
```

---

## 3. SA-2 — 萊爾富 + OK geocode 與四鏈合併

**依賴**:TGOS API key(你先辦好)
**唯一交付物**:`data/processed/cvs_all.csv`

```
【任務】將萊爾富與 OK 超商的地址清單 geocode 成座標,
並與 Week 1 已有的 7-11 / 全家合併成完整的四鏈超商圖層。

【背景與重要性】
Week 1 的競品圖層只有 7-11 和全家(11,869 家),缺了萊爾富與 OK
約 2,200 家。這個缺漏會直接汙染「情境 A(有超商、無蝦皮)」的分類
結果——某些村里被判定為無超商,其實只是我們資料裡沒有。
補齊後情境分類必須重跑。

【輸入】
<<<萊爾富地址清單路徑>>>
<<<OK 超商地址清單路徑>>>
data/processed/cvs_711_family.csv(11,869 筆,已有座標)

【Geocoding 服務優先序】
1. TGOS 全國門牌地址定位服務(對台灣門牌命中率最高)
   API key 在環境變數 TGOS_API_KEY
2. 命中失敗才改打 NLSC 地址定位
3. Nominatim 只作為最後備援,且要遵守其 1 req/sec 限制

【地址前處理(做這步命中率會差很多)】
- 全形字元轉半形(數字、英文、括號)
- 移除樓層與室別資訊(「3樓」「之1」「B1」等)
- 縣市名補全(清單中若只有「板橋區文化路一段100號」要補成
  「新北市板橋區文化路一段100號」)
- 「台」/「臺」兩種寫法都試

【合併規則】
四鏈合併為單一檔案,chain 欄位值統一使用:
  seven_eleven / family_mart / hi_life / ok_mart
已有座標的 7-11 / 全家直接沿用,geocode_source 填 'week1'。

【輸出 schema】
data/processed/cvs_all.csv
  chain            str   四值之一,如上
  store_id         str
  name             str
  address          str   前處理後的地址
  lon              float
  lat              float
  geocode_source   str   'tgos' / 'nlsc' / 'nominatim' / 'week1'

docs/geocode_failures.csv
  chain, store_id, name, address_original, address_cleaned, fail_reason

【Definition of Done】
- 萊爾富 + OK 的 geocode 命中率 ≥ 95%
- cvs_all.csv 總筆數落在 13,800–14,300(對照各鏈公開門市數)
- 座標合理性檢查全過:lon 介於 118–122.1、lat 介於 21.8–26.4
  (含外島;超出範圍者一律列為失敗,不要留在主檔)
- 四個 chain 值各自的筆數與該鏈公開門市數量級相符

【回報關鍵數字】
- 萊爾富、OK 各自的命中率
- 各 geocode_source 的使用筆數分布
- cvs_all.csv 總筆數,以及四個 chain 各自筆數
- 座標越界被剔除的筆數
- 失敗案例的主要原因分類(前三名)

【注意】
- API 有 rate limit,批次之間加 sleep,並實作重試
- 中途做 checkpoint 存檔,不要跑到一半失敗就全部重來
- 這個任務完成後要通知主 session,情境分類需要重跑
```

---

## 4. SA-3 — 所得 join 對帳與智取店分類驗證

**依賴**:無,可立即開工
**唯一交付物**:`docs/W2_data_quality.md` + 更新後的主表所得欄位

```
【任務】兩件資料品質工作,彼此獨立。

═══ 任務 A:所得 join reconciliation ═══

【問題描述】
Week 1 將所得資料 join 進村里主表時,回報的命中率是 96.5%,
但未配到的村里數是 51 筆。7,986 × 3.5% ≈ 279,兩個數字對不起來。
需要查清楚差異來自哪裡。

【要做的】
1. 製作 reconciliation 表,使以下等式成立且每一類都有確切數字:
   7,986 = 成功配對 + 異體字導致未配 + 所得檔中確實無此村里 + 其他
   「其他」類若不為 0,必須逐筆列出並說明。

2. 建立異體字對照表(10–20 條),常見的例如:
   磘/磚、塩/鹽、菁/青、藔/寮、鰲/鼇、坵/丘
   用對照表重試 join,能救回多少算多少。

3. 更新主表所得欄位,並在主表新增一欄
   income_join_method:'direct' / 'variant_matched' / 'missing'

【Definition of Done】
- reconciliation 等式四類數字加總等於 7,986,無殘留
- 96.5% 這個數字的來源被解釋清楚(是分母不同?還是計算錯誤?)
- 異體字救回筆數有紀錄

═══ 任務 B:蝦皮智取店/一般店分類驗證 ═══

【問題描述】
Week 1 依店名字串將蝦皮門市分為「智取店」與「一般店」,
但這個分類方式未經驗證。

【要做的】
1. 先對 shopee_stores.csv 的 sp_point_type 欄位跑完整 value_counts(),
   確認它到底有幾個相異值。Week 1 抽樣只看到一個值,
   需要確認是真的只有一個,還是抽樣沒抽到。
   同時對其他所有欄位也跑一次 value_counts()(限制輸出前 10 個值),
   看有沒有被忽略的分類線索。

2. 隨機抽樣 20 家(依現行分類:智取 10 家、一般 10 家,
   random_state 固定為 42 以便重現),
   輸出成待人工核對的表格:
   docs/shopee_type_sample.csv
     store_id, name, address, classified_as, official_type(留空), match(留空)

   ⚠ 不要自行上網查證或推測官方分類結果。
   official_type 與 match 兩欄由人類對照 spx.tw 官方篩選器後填寫。
   你的工作到產出這張待驗證表為止。

【Definition of Done】
- 所有欄位的 value_counts() 結果記錄在 docs/W2_data_quality.md
- 20 家抽樣表已產出,格式正確,兩個待填欄位為空

【共同輸出】
docs/W2_data_quality.md,包含:
  - 任務 A 的 reconciliation 表與異體字對照表
  - 任務 B 的 value_counts() 結果與觀察
  - 一段「這兩項對後續分析的影響」的簡短說明

【回報關鍵數字】
- reconciliation 四類各自筆數
- 異體字救回筆數
- sp_point_type 的相異值個數與各自筆數
- 其他欄位中是否發現可用的分類線索(有/無,若有請說明)
```

---

## 5. 波次 1 收束(主 session 做,不派 agent)

三個 sub-agent 都回報後,由你自己做:

1. **檢查 SA-2 交付的 `cvs_all.csv`**,確認總數在區間內
2. **重跑情境分類**,計算「因補齊萊爾富/OK 而改變情境歸屬的村里數」
   — 這個數字是 README 的好素材,量化了資料完整性對結論的影響
3. **人工核對 SA-3 的 20 家抽樣**,填回 `official_type` 與 `match`,算出準確率
4. **檢查 SA-1 的權重決策是否合理**,不合理就手動覆寫並記錄理由
5. 確認 OSRM 兩個 server 已就緒,再進波次 2

---

## 6. 派發方式

三個任務彼此獨立,要明確要求平行:

```
請同時開三個 sub-agent 執行以下三個任務,不要循序執行。
每個 agent 只做自己的任務,不要碰其他 agent 的輸出檔案。

[貼上共用前言]

--- Agent 1 ---
[貼上 SA-1 全文]

--- Agent 2 ---
[貼上 SA-2 全文]

--- Agent 3 ---
[貼上 SA-3 全文]
```

Claude Code 預設對平行化偏保守,「請同時開三個」這種明確指定數量的講法,
比「請平行處理」有效得多。

---

## 7. 之後的波次(此處僅列,細節等波次 1 收完再寫)

| 波次 | 任務 | 依賴 |
|---|---|---|
| 2 | 距離矩陣(蝦皮 + 超商一次算完) | OSRM 就緒 + cvs_all.csv |
| 3 | E2SFCA 計算 / 兩張缺口地圖 | 距離矩陣 |
| — | W2_REPORT 判讀與反直覺處待查清單 | 人類自己做 |

**波次 3 前的提醒**:E2SFCA 的兩階段邏輯建議先自己手算小樣本
(20 村里 × 5 門市)跑一遍,確認能講清楚 R_j 與 A_i 各代表什麼,
再讓 sub-agent 做全台規模。否則 sanity check 失敗時,
你分不出來是 bug 還是真發現。

另外原計畫都會用步行 profile、非都會用行車 profile,
會讓 E2SFCA 供給端的分母混加兩種距離度量。
建議整套跑兩次(全步行一套、全行車一套),不要混用。
