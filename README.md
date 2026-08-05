# 台灣蝦皮店到店「白地」展店分析

> 以公開資料建立村里級 **需求 × 可及性** 模型,把「白地」拆成兩種本質不同的缺口,
> 並各自給出量化選點方案。全台 7,986 村里 · 蝦皮 3,493 家 · 競爭取貨網 14,077 家(四大超商)。

![兩類白地](progress_reports/figures/whitespace_two_lens.png)

> **[▸ 互動版報告(單檔 HTML,可直接開啟)](web/index.html)** —— 7,986 村里的面量圖可切換四個主題、
> 疊上 17,570 個門市點位與選點結果,滑過任一村里即顯示其白地分數與全國排名。

> **[▸ 專案導讀](progress_reports/CASE_STUDY.md)**([網頁版](web/story.html))—— 第一次看這個專案建議從這裡開始:
> 不談方法細節,只講在回答什麼問題、過程中做了哪些判斷、以及哪裡還不能下結論。
> 完整推導另有網頁版:[成果總報告](web/report.html) · [驗證專章](web/validation.html)。

---

## 一句話結論

全台取貨可及性分析指出**兩種本質不同的白地**——
**林口/龜山型**(有店,但人均密度落後競爭,需 densification)與
**金門/農業縣型**(根本沒店,需 footprint 拓點)。
前者補 ~50 點可削減約三分之二人均缺口,後者開 30 點即覆蓋逾半未服務人口。
兩項結論皆通過參數敏感度檢定;需求指標另以財政部稅籍超商做外部效標驗證。

## 問題

蝦皮店到店該往哪開下一家?

```
資料 pipeline ──► 需求分數 ──► E2SFCA 可及性 ──┬─► 白地 A 人均不足 ──► 加密試算
                                              └─► 白地 B 絕對不足 ──► MCLP 拓點
                                                         └────────► 敏感度檢定
                     └──────────────────────────────────────────► 外部效標驗證
```

## 資料

| 圖層 | 內容 | 筆數 | 來源 |
|---|---|---|---|
| 村里主表 | 界圖 + 人口 + 所得 | 7,986 | 內政部 / 財政部 open data |
| 目標通路 | 蝦皮店到店(智取 3,016 / 一般 477) | 3,493 | 官方 XHR 端點 |
| 競爭取貨網 | 7-11 7,362 + 全家 4,507 + 萊爾富 1,842 + OK 366 | 14,077 | 各超商官方 API + TGOS geocode |
| 外部效標 | 稅籍登記超商 4711xx(在營 24,488 / 已歇業 22,747 / 停業 499) | 47,734 | 財政部營業登記檔 ×3 |

全部為公開資料。界圖 data.gov.tw #7438(`VILLAGE_NLSC_1150624`)、人口 #77132(期別 11506)、
所得 #103066(111 年度);門市點位 2026-07-24 至 08-01 抓取;稅籍檔為 2026-07 快照,
分屬 data.gov.tw #9400(在營)、#75141(停業以外之非營業中)、#75140(停業)三個資料集。

資料工程上有三個非平凡的問題,細節見 [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md):

- **原計畫指定的 GitHub 超商資料集已過期 10 年** → 改爬各超商官方即時 API。
- **蝦皮端點單次只回最近 100 筆** → 自寫自適應四叉樹,回滿 100 就遞迴細分,243 次查詢抓齊全台;
  去重後 3,493 家與官方彙總端點完全吻合。
- **OK mart 與萊爾富官網只給地址不給座標** → 走內政部 TGOS 批次地址比對。OK mart 第一輪有 60 家
  因原始地址寫成雙門牌(`420.422號`、`210、212號`)被配到錯的門牌號,最大偏差 4.6 km;
  自寫地址正規化器跑第二輪後,門牌完全一致者由 304 家升至 349 家,總定位率 366/370 = **98.9%**。
  同一支正規化器接著處理萊爾富(1,842/1,860)與 22,747 筆已歇業稅籍地址(22,439,**98.6%**)。

## 方法

**旅行時間**:全國路網 routing 不可行(單一行政區即 6,609 節點 / 54 秒),
改在都會/郊區/鄉間三型樣本區實建 OSMnx 路網、各抽 300 對 OD 校準繞路係數:
走路 1.26 / 4.8 km·h⁻¹,開車 1.31 / 50.9 km·h⁻¹。

**E2SFCA**:高斯衰減 `G(t) = exp(−t²/2β²)`,β = 6 分、截斷 15 分。
Step1 `R_j = 1/Σᵢ Pᵢ·G`,Step2 `Aᵢ = Σⱼ Rⱼ·G`。蝦皮與競爭網各算一版。

> **關鍵語意**:E2SFCA 的「可及性低」是**人均**概念(供給 ÷ 加權人口),**不是「附近沒店」**。
> 這個區分是整份分析的樞紐,也是把白地分成兩種的理由。

**兩類白地**

| 類型 | 定義 | 語意 |
|---|---|---|
| A 人均服務不足 | demand 百分位 × (1 − 蝦皮人均可及百分位),僅限 15 分內有店者 | 有店,但每人分到的服務不足 |
| B 絕對覆蓋不足 | demand 百分位 × 最近蝦皮行車時間百分位 | 附近真的沒店 |

**選點**:白地 B 用 MCLP(貪婪 + PuLP/CBC 精確 MILP 對照);
白地 A 用加密試算——利用 E2SFCA 的 `R_j` 只取決於該店自身集水區人口這點,
新增一店的貢獻 `ΔAᵢ = R_k·W_ik` 是**解析可加**的,不必重跑 E2SFCA。

## 主要發現

- **市場型態三分**:蝦皮已覆蓋 3,855 / 競爭已佔·高優先 578 / 純未服務 3,275 村里。
- **林口/龜山重劃區是最強白地**:人口高、需求高,蝦皮有店但只有競爭網的兩成
  (林口 21:80、龜山 33:163)。
- **MCLP 前 30 點覆蓋 55% 未服務人口**,貪婪解與 CBC 精確解在 p=30 完全一致(皆 354k)。
  金門三點的 union 覆蓋 137.1k,即該縣 137.7k 未服務人口的 **99.6%**。
- **加密邊際遞減明顯**:前 ~50 點削減 66% 人均缺口,但要把擁擠新市鎮完全拉到全台中位需 ~120–190 點。
  **但那三分之二的缺口消除有約四分之三只是重新分配**——這 200 點吃下的 126.5 萬人裡只有 25.8%
  是淨新增服務人口(見下節)。加密守的是市佔,不是新客。
- **敏感度**:`ws_absolute` 在 6 種參數擾動下 Spearman ρ = 1.00、Top-50 重疊 100%;
  `ws_percapita` ρ = 0.90–1.00。MCLP 的**村里**選擇對半徑敏感(Jaccard 低至 0.05),
  但**縣市**層級 Jaccard 0.80–1.00 —— 故輸出應解讀為優先區位而非門市地址。

## 驗證與穩健性(Phase 1)

用十三個可證偽的檢定去打模型最脆弱的地方。**其中三項未通過、兩項推翻了前一項(或自己中途)的結論,全部照寫。**

| 問的問題 | 方法 | 結果 |
|---|---|---|
| demand_score 有外部效度嗎? | 財政部稅籍超商(鄉鎮比對成功:在營 24,487 / 歷來已歇業 22,719)× 負二項 GLM(log 人口 offset) | **stock 通過**(ρ=+0.52, p=0.0017)、**closure 通過**(ρ=+0.62, p=1.1e-08)、**flow 邊際通過**(p=0.028,控制期初供給後 CI 跨 0) |
| 效標裡混了非連鎖店,結論還算數嗎? | 4711xx 是營業類別碼不是品牌碼,42.9% 是獨立商行;拆成連鎖 / 獨立兩子集分別重跑 | stock・closure **兩子集都成立**;**flow 在連鎖子集完全不顯著**(β=+0.043, p=0.47),上一格的邊際通過全由獨立店貢獻 |
| 上一格會不會只是尺度太粗? | 22,439 筆已歇業店定位(22,437 筆落在台灣範圍內)後,closure 效標推到 7,708 村里(分析原生尺度) | **不是**:χ² 32.6 → **210.0**(樸素 SE;見下一列的空間修正),ρ=+0.46 |
| 把村里當獨立觀測,罰得多重? | Moran's I 排列檢定 + 鄉鎮層 cluster-robust SE | 殘差確有空間相依,**SE 膨脹 2.2×**;但 closure 結論不翻盤(z=7.56, p=4.2e-14) |
| 白地是「沒人試過」還是「試過但失敗」? | 每村里比對歷來登記 vs 在營,分四類 | **空白村里有 30.1% 曾經有過店**;兩類的 demand_z 差距 Mann–Whitney p=1.2e-127 |
| 上一格的「退出」會不會只是搬到隔壁村里? | 退出點 × 現況通路距離,對照 R–5 km 環帶品牌組成的逐點虛無模型 | **不是搬遷**:O/E = 1.04×,最靈敏的近年世代 × 250 m 為 **0.93×**;但揪出「空白村里」質心到最近現存超商中位僅 **687 m** |
| 連鎖那一側到底在做什麼? | 在營 + 已歇業相加即完整世代表(47,235 筆),算歷年進場與同世代存活率 | 現存連鎖登記 **30.9% 來自最近 6 年**,但民國 112 年那批三年內已歇業 **25.7%**,高於曝險更久的 110 年那批(13.7%)——**曝險梯度被翻轉** |
| 上一格的「汰換」是全業界,還是一家的事? | 在營檔每日覆寫、平台不留舊版,但 Internet Archive 留了十幾期;取一年一期還原 4 期存量面板,**直接數淨成長** | **上一格要修**:扣掉 OK,連鎖年化淨成長 3.0 / 3.8 / 3.0% **持平不減速**;合計看到的減速全來自 **OK 兩年 −57%**(830 → 364) |
| 需求低的地方,店真的比較容易關嗎? | 72,188 店期 × 離散時間 hazard(logit,鄉鎮層 cluster-robust;控期間長度、店齡、期初供給飽和度) | **未通過,且是很緊的虛無**:OR = 0.975/SD、**95% CI [0.93, 1.02]**;同一條式子裡 log(店齡) p = 2e-09,故不是檢力問題 |
| 加密清單的增益是新客,還是把既有客搬過來? | Huff 疊加算分流,量損分回各既有店並看該店負載;MCLP 清單當對照組 | **未通過**:加密 200 點吃下 126.5 萬人**只有 25.8% 是淨新增**(MCLP 對照組 **78.1%**);88 點(44%)建議降序,貪婪順序 × 淨新增 **ρ = −0.265** |
| 蝦皮是否貼著競爭網開? | cross-K,虛無 = 人口加權隨機(非 CSR) | 全 12 個半徑顯著**共位**;超額 250 m 1.79× → 10 km 1.12× |
| 上一格的共位,會不會只是兩者都貼著人潮? | 虛無改為配適的 inhomogeneous 強度(村里層 Poisson GLM,共變數 = 人口密度/所得/年輕人口比;競爭密度**不**入模)+ 縣市固定效果;7-11 × 其他三家當校準尺 | **一半是**:250 m 超額 1.79× → **1.43×**,且 1.5 km 以上完全消失(超額被消去 93–120%);剩下的仍低於 7-11 對三家對手的 **1.53×** |
| 門市容量不等價會翻盤嗎? | E2SFCA 相對供給權重 0.6–1.2 掃描 | **不會**;ρ ≥ 0.987、Top-50 重疊 ≥ 90% |

> **flow 沒能獨立通過是有意義的結果,不是失敗**:demand_score 抓得到需求**存量**在哪,
> 也解釋得了業者**歷來試過**哪裡,但一旦控制期初供給密度,就不再解釋短期展店**流量**。
> 故本專案的白地清單是**規範性建議**(該往哪開),不是對產業行為的描述(業者實際往哪開)。
>
> 拆開子集後這個負面結果更明確了:**不顯著的是連鎖那一側**(p = 0.47),獨立商號則顯著
> 跟著需求走(ρ = +0.46)。原因不是連鎖停止擴張——多期在營檔顯示扣掉 OK 之後,
> 連鎖 3 年淨增 1,329 家、年化穩定在 ~3%;而是**連鎖的展店落點由內部商圈保護規則、
> 租約與加盟主來源決定**,本來就不該跟一個跨鄉鎮的需求分數相關。
> **負面結果因此有了歸屬,而不是效標作廢。**
>
> **需求高 ≠ 開了就活**:demand_score 量的是**零售活動強度**,不是**存活機率**——
> 它能告訴你哪裡值得試,不能告訴你試了會不會活。
> **歷來累積**歇業率隨需求五分位單調上升(0.361 → 0.494,p=5.3e-11);
> 但改問**當期條件風險**(72,188 店期 × 離散時間 hazard)後,兩者是**正交**的
> (OR = 0.975/SD、CI [0.93, 1.02])。所以精確的說法不是「需求高反而危險」,
> 而是「需求跟存活根本是兩個維度」——白地清單不保證你活得久,
> 但也沒有系統性地把你指向死亡陷阱。
>
> 交叉佐證:**林口區是少數兩者背離的鄉鎮**——需求全國第 2,歇業率僅 0.359
> (全國第 27 百分位),屬「開了就活得下來」的市場;而蝦皮在該區僅 21 點、
> 競爭四大 80 點。故林口的缺口是**通路配置**問題,不是零售需求問題。
>
> **第三個負面結果打的是自己的推薦清單。** 加密試算最大化的是「人均可及缺口消除」,
> 而人均可及是**除以人**的量——貼著既有蝦皮開的新點照樣抬高它,實際上只是分掉既有門市的量。
> 把分流算出來:**200 點吃下的 126.5 萬人只有 25.8% 是淨新增**。
> 這不是統計上的邊緣判讀,因為 MCLP 清單用同一支程式當對照組得到 **78.1%**——
> 量表沒問題,是加密的目標函數少了一項。
> 最刺的一條:50 個低分流點裡有 45 個(90%)本身就落在既有蝦皮 15 分集水區外,
> 也就是加密清單裡唯一產生淨新增的那批點,做的其實是偏鄉覆蓋。
> 已做成 `cannibalization` 欄可事後過濾(88 點建議降序),但正解是重寫目標函數。

細節與限制見 **[`progress_reports/P1_VALIDATION.md`](progress_reports/P1_VALIDATION.md)**。

完整成果見 **[`progress_reports/REPORT.md`](progress_reports/REPORT.md)**。

## 成果圖

| 圖 | 內容 | 腳本 |
|---|---|---|
| `demand_correlation.png` | 需求變數相關網絡 + Spearman 矩陣 | `src/viz/corr_network.py` |
| `sample_accessibility_dual.png` | 蝦皮 vs 競爭可及性雙面板 | `src/viz/map_accessibility.py` |
| `whitespace_two_lens.png` | 兩類白地對照 | `src/viz/map_whitespace_two.py` |
| `whitespace_bivariate.png` | 白地 bivariate choropleth | `src/viz/map_whitespace.py` |
| `whitespace_zoom_linkou.png` | 林口/龜山密度落後 zoom | `src/viz/map_zoom_linkou.py` |
| `mclp_sites.png` | MCLP 30 點選址 + 邊際曲線 | `src/viz/map_mclp.py` |
| `densify.png` | 加密填補曲線 + 補點鄉鎮 | `src/viz/densify_plot.py` |
| `sensitivity.png` | 白地 / MCLP 穩定度 | `src/viz/sensitivity_plot.py` |
| `p1_external_validation.png` | 稅籍超商外部效標(stock / flow / closure) | `src/viz/validation_plot.py` |
| `p1_criterion_purity.png` | 效標純度:連鎖 vs 獨立子集的係數對照 | `src/viz/purity_plot.py` |
| `p1_store_vintage.png` | 展店年代結構:進場曲線 / 同世代存活率 / 品牌啞鈴圖 | `src/viz/vintage_plot.py` |
| `p1_whitespace_closure.png` | 白地成因四象限:沒人試過 vs 試過但退出 | `src/viz/whitespace_closure_plot.py` |
| `p1_village_validation.png` | 三效標係數森林圖 + 歇業率 × 需求五分位 | `src/viz/village_validation_plot.py` |
| `p1_spatial_diagnostics.png` | Moran 散布圖 + 樸素 vs cluster-robust CI 對照 | `src/viz/spatial_diag_plot.py` |
| `p1_crossk.png` | cross-K 共位檢定 + 街廓尺度衰減 | `src/viz/crossk_plot.py` |
| `p1_crossk_adjusted.png` | 控制都市條件與縣市後的共位殘量,附 7-11 校準線 | `src/viz/crossk_adjusted_plot.py` |

## 如何重跑

`data/` 未納入版控(原始檔含大型政府開放資料)。從零重建:

```bash
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt

# W1 抓資料 → 建村里主表
python src/pipeline/cvs_seven.py
python src/pipeline/cvs_family.py
python src/pipeline/shopee.py
python src/pipeline/okmart.py
python src/pipeline/cvs_hilife.py
python src/pipeline/build_master.py

# OK mart / 萊爾富 geocode(TGOS 為網頁上傳、email 回信下載,需人工兩步)
python src/pipeline/geocode_ok.py --prepare   # 產生上傳檔
#   → 人工上傳 https://www.tgos.tw/TGOS/Addr/addrCompare,結果存 data/raw/Address_Finish.csv
python src/pipeline/geocode_ok.py --round2    # 正規化失敗地址,產生第二輪上傳檔
python src/pipeline/geocode_ok.py             # 合併兩輪 → okmart_stores.csv
python src/pipeline/cvs_hilife.py --tgos      # 同上流程,結果存 data/raw/hilife_tgos/
python src/pipeline/cvs_hilife.py --merge     # → hilife_stores.csv

python src/pipeline/build_layers.py           # 併成 cvs_all / shopee_stores 契約檔

# W2 需求 + 可及性
python src/pipeline/demand_score.py
python src/pipeline/calibrate_detour.py
python src/pipeline/accessibility.py

# W3 選點 + 驗證
python src/pipeline/mclp.py
python src/pipeline/densify.py
python src/pipeline/sensitivity.py

# P1 驗證與穩健性
python src/pipeline/validate_taxreg.py          # 稅籍外部效標(首次會從 359MB 原始檔篩超商)
python src/pipeline/validate_taxreg_purity.py   # 效標純度:連鎖 / 獨立分開重跑
python src/pipeline/validate_taxreg.py --tgos   # 產生 TGOS 上傳檔(可重跑,自動略過已定位的 id)
python src/pipeline/validate_taxreg_village.py  # 村里級重跑(需先回收座標)
python src/pipeline/store_vintage.py            # 展店年代結構(兩檔相加還原世代表)
python src/pipeline/whitespace_closure.py       # 白地成因四分類
python src/pipeline/site_risk.py                # 選點清單的登記史風險欄
python src/pipeline/cannibalization.py          # 選點清單的分流風險欄
python src/pipeline/exit_relocation.py          # 「試過但退出」是不是搬遷
python src/pipeline/spatial_diagnostics.py      # 空間自相關診斷 + cluster-robust 重估
python src/pipeline/crossk.py                   # cross-K,199 次模擬
python src/pipeline/crossk_adjusted.py          # 共變數調整 + 縣市 FE + 7-11 校準(5 組包絡)
python src/pipeline/capacity_sensitivity.py

# P2 每週門市快照(唯一有時間壓力的一項:今天不存,這週就永遠補不回來)
python src/pipeline/snapshot.py capture   # 抓一期,失敗或筆數異常會標 suspect 不列入有效觀測
python src/pipeline/snapshot.py diff      # 比對最近兩期有效快照:進場 / 退場 / 地址異動
python src/pipeline/snapshot.py status    # 看累積幾期、離存活分析的 8 期還差多少
#   排程(系統管理員 PowerShell,只需做一次):
#   schtasks /create /tn "cvs-weekly-snapshot" /tr "<repo>\scripts\weekly_snapshot.bat" /sc weekly /d MON /st 03:00

# 出圖
python src/viz/corr_network.py   # 其餘 src/viz/*.py 同

# 互動報告(把村里界圖壓成 TopoJSON 後內嵌成單檔 HTML,約需一分鐘)
python src/viz/build_web.py      # → web/index.html

# 書面報告的網頁版(markdown → HTML,套同一套版面)
python src/viz/build_report_html.py   # → web/report.html、web/validation.html
```

Windows 下請設 `PYTHONUTF8=1`。

## 專案結構

```
README.md              專案門面(本檔)
requirements.txt
src/pipeline/          資料抓取、清理、geocode、E2SFCA、MCLP、加密、敏感度、外部驗證
src/viz/               出圖(共用 style.py:配色、中文字型、比例尺、指北針)
                       build_web.py + report_template.html → 互動報告
                       build_report_html.py + paper_template.html → 書面報告網頁版
web/                   網頁成品:index.html(互動地圖)、story.html、report.html、validation.html
progress_reports/      導讀 CASE_STUDY.md + 總報告 REPORT.md + 分項 W1/W2/W3 + P1 驗證報告 + figures/
progress_reports/audit/  資料稽核腳本與逐列佐證檔(報告數字的原始依據)
docs/DATA_SOURCES.md   資料溯源、端點、新鮮度與已知缺口
docs/planning/         提案 → 定案計畫 → 審查報告 → 各週執行計畫(過程紀錄)
data/                  raw / interim / processed(未版控,見「如何重跑」)
```

> `docs/planning/` 保留專案的決策脈絡;**看成果請直接讀
> [`progress_reports/CASE_STUDY.md`](progress_reports/CASE_STUDY.md)(導讀)或
> [`progress_reports/REPORT.md`](progress_reports/REPORT.md)(完整推導)**。

## 限制

- **旅行時間為近似**:直線距離 × 校準繞路係數,非實際 routing。離島「最近店時間」含跨海代理距離,
  僅供相對排序。
- **供給端未計容量**:E2SFCA 令 `S_j = 1`,智取店與一般店視為等價。
  台灣無公開的門市取貨容量資料,故不宣稱真值——但已做情境檢定:
  即使把智取店供給砍到一般店的 0.6 倍,白地排名 ρ = 0.987、Top-50 重疊 90%,**結論不翻盤**。
- **競爭網涵蓋四大超商**:7-11 / 全家 / 萊爾富 / OK,共 14,077 家。
  萊爾富 1,842 家併入後(+15.1%)白地清單**完全不動**(`ws_percapita` ρ = 1.0000、Top-50 重疊 100%),
  只有 `market_type` 分類移動 272 個村里(高優先 562 → 578)。全家便利購等小型通路仍未納入。
- **年份落差**:所得為 111 年度(2022),人口為 115 年 6 月(2026);新重劃區網購傾向可能被低估。
- **自建競爭網只有一個截面**:爬取的 14,077 家是存活至今的 stock,無進退場歷史。
  稅籍檔的「非營業中」檔補上了退場側(22,747 家),但**該檔無歇業日期**,
  故歇業率為歷年累積、無法切期別,也無法算年化退出風險。
- **「設立日期」不等於開店日期**:遷址、改組、分公司重編都會產生新登記,
  故世代分析談的是「登記進場」而非「開店」;有設立日期、無歇業日期,
  意謂**算得出同世代存活率、算不出淨成長**。
- **空間相依只修了推論、沒修模型**:村里級檢定已改報鄉鎮層 cluster-robust SE
  (SE 膨脹 2.2×,結論不變),但未改配適 SAR/SEM/CAR——那會移動點估計本身。
- **模型是規範性的**:外部驗證顯示 demand_score 預測得了超商**存量**分布(ρ=+0.52)
  與**歷來試過**哪裡(ρ=+0.62),但一旦控制期初供給密度就預測不了近年**新設**分布
  (β_demand 的 95% CI 跨 0)。清單回答「依需求該往哪開」,不是「業者會往哪開」。
- **需求分數不等於存活機率**:歇業率隨需求單調上升,故高分村里是「值得試」,
  不是「試了會活」。要回答後者需要營收、租金或年化退出率資料。

上列每一條在 **[`docs/planning/05_Phase2規劃.md`](docs/planning/05_Phase2規劃.md)** 都被分成
「值得先解 / 成本低但不翻案 / 資料不存在解不了」三類,並排出下一階段的優先序。
其中唯一**無法靠加班補回來**的是多期快照序列——稅籍檔沒有歇業日期,
門市生命週期分析今天做不了,只能從現在開始累積。

## 用詞紀律

本專案**無**營收、包裹量、租金、失敗率資料,因此刻意不做兩種宣稱:

1. 不寫「ROI 最高」,只寫「高優先機會區」。真正的 risk-adjusted ROI 需要存活率與成本資料。
2. 「競爭密度高 = 需求已驗證」是**待檢驗假說**,不是結論——競爭店多也可能只反映都市化、
   交通節點,或超商自身的網路策略。
   Phase 1 的 cross-K 只證實了假說的**空間前提**(蝦皮確實比人口虛無更貼近競爭門市,
   且是街廓尺度),但共位無法區辨「需求已驗證」「共同追逐同一批街廓」「直接模仿選址」
   三種解釋——那需要進退場時序或包裹量資料。**故用詞維持「待檢驗假說」。**
   後續把虛無換成配適的都市條件強度後,**假說的適用範圍再被收窄到 1 公里以內**:
   1.5 km 以上的超額 100% 是人口密度與年齡結構,且連 1 km 內的殘餘共位都低於
   7-11 對其他三家的水準。故本專案**不把競爭密度當獨立的需求證據**——
   `demand_score` 本來就沒有納入它,`market_type` 只拿它當「分流到加密或拓點」的標籤,
   不加分。

同理,加密試算中**解析精確**的是貢獻量 `ΔAᵢ`,不是選點;選點目標含飽和項
`Σᵢ popᵢ·max(0, med − Aᵢ)`,屬 monotone submodular,貪婪有 1−1/e 保證但非精確最佳解。
