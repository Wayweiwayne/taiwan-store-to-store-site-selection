# 台灣蝦皮店到店「白地」展店分析

> 以公開資料建立村里級 **需求 × 可及性** 模型,把「白地」拆成兩種本質不同的缺口並各自給出量化選點方案;
> 再另外去找可以推翻自己的資料。全台 7,986 村里 · 蝦皮 3,493 家 · 競爭取貨網 14,077 家(四大超商)。

![兩類白地](progress_reports/figures/whitespace_two_lens.png)

**[▸ 一頁式摘要(PDF)](paper/onepager_zh.pdf)** · [English one-pager](paper/onepager_en.pdf) —— 決策問題、資料、方法、結果、決策意涵、驗證、限制與連結,一頁看完。

**[▸ 濃縮版報告(PDF,7 頁)](paper/summary.pdf)** —— 想再深一層從這裡開始。技術如何對應到具體障礙、未通過的檢定、可執行的結論與其使用邊界。

**[▸ 完整論文(PDF,33 頁)](paper/main.pdf)** —— 全部的推導、檢定與穩健性分析。

**[▸ 互動地圖(可直接開)](https://wayweiwayne.github.io/taiwan-store-to-store-site-selection/web/)** —— 7,986 村里面量圖可切換四個主題、疊上 17,570 個門市點位與選點結果,滑過任一村里即顯示白地分數與全國排名。

**[▸ 專案導讀](progress_reports/CASE_STUDY.md)** · [成果總報告](https://wayweiwayne.github.io/taiwan-store-to-store-site-selection/web/report.html) · [驗證專章](https://wayweiwayne.github.io/taiwan-store-to-store-site-selection/web/validation.html) —— 四份 PDF 均由 `paper/*.Rmd` 編譯,`cd paper && Rscript render.R` 可一鍵重編。

---

## 結論

全台取貨可及性分析指出**兩種本質不同的白地**——**林口/龜山型**(有店,但人均密度落後競爭,需加密)與**金門/農業縣型**(該地尚未有分店,需拓點)。
後者開 30 點即覆蓋逾半未服務人口;前者補 ~50 點可換得 14.8 萬淨新增服務人口。
兩項結論皆通過參數敏感度檢定;需求指標另以財政部稅籍檔做外部效標驗證,**並在其中一項效標上未通過**。

## 問題真正的困難

「下一家開在哪裡」的難處不是缺門市清單,而是**缺乏可以驗證答案的結果變數**——沒有公開包裹量、沒有門市層級營收、沒有一份標明「這裡開了之後成功或失敗」的歷史檔案。
既有的選址方法在這個條件下都能運作,代價是產出的結論**無法被證偽**。

本專案因此分兩段:先用標準方法產生選址結論,**再另外去找可以推翻自己的資料**。第二段才是這份工作真正的內容。

## 技術對應到的具體障礙

| 遇到的障礙 | 採用的技術 | 換到了什麼 |
|---|---|---|
| 蝦皮端點單次只回最近 100 筆,固定網格在都會漏抓、鄉村浪費配額 | 自適應四叉樹:回傳筆數觸及截斷上限即遞迴細分 | 243 次查詢抓齊全台 3,493 家,與官方彙總端點完全吻合 |
| 全國路網最短路徑不可行:單一行政區 6,609 節點 / 54 秒 | OSMnx 實建都會·郊區·鄉間三型樣本區路網,900 對 OD 迴歸校準繞路係數 | 步行 κ=1.26 / 4.8 km·h⁻¹、開車 κ=1.31 / 50.9,全國旅行時間可算 |
| 「附近沒店」與「人均分不到」被混為一談,處方剛好相反 | E2SFCA(高斯衰減 β=6 分、截斷 15 分) | 白地拆成兩型,誤用其一會給出方向完全錯誤的建議 |
| 拓點該開幾家、開哪裡,且要能證明不是隨手挑的 | MCLP,貪婪解與 PuLP/CBC 精確 MILP 並解 | 前 30 點覆蓋 55% 未涵蓋人口;p=30 時貪婪解 = 精確解 |
| 加密若每加一店就重跑一次可及性,200 點曲線算不完 | 利用 `R_k` 只取決於該點自身集水區人口,`ΔA_ik = R_k·W_ik` 解析可加 | 200 點邊際曲線一次算完,且是精確而非近似 |
| 沒有結果變數,任何選址結論都無法被證偽 | 稅籍三檔當外部效標 × 負二項 GLM(log 人口 offset);4.7 萬筆地址經 TGOS 定位後鄉鎮與村里兩尺度並估 | 存量與退場兩尺度皆通過;流量**只有弱訊號**,且集中於獨立商號 |
| 「競爭密度高 = 需求已驗證」是被廣泛使用但沒人檢驗的前提 | Ripley cross-K + Berman–Turner 非齊次卜瓦松強度 + 同業校準基準 | 共位為真,但只存在於 **1 公里以內**,且弱於同業互貼 |
| 村里觀測不獨立,當成獨立樣本會高估顯著性 | Moran's I → cluster-robust SE → SAR/SEM(GMM,KNN k=8) | SE 膨脹 2.2× 後結論不變;**ρ 的落差反成主要發現** |
| 推薦清單的增益可能只是把量體從自己既有門市搬過來 | Huff 模型把量損分回既有門市,再以份額折抵重寫目標函數 | 前 50 點的淨新增服務人口提高為 **1.35×** |
| 稅籍在營檔每日覆寫、平台不留舊版,單期快照還原不了淨成長 | Internet Archive 封存的四期歷史檔,直接數存量差 | 推翻了單期快照得出的「連鎖擴張減速」——那是 OK 一家的事 |

資料工程的三個非平凡問題(過期資料集、端點截斷、雙門牌 geocode 誤配 4.6 km)細節見 [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md)。

## 現有資訊可用的結論

| 線 | 重點區位 | 規模 | 可預期的成果 | 證據強度 |
|---|---|---|---|---|
| **拓點** | 金門、貢寮、小琉球、魚池、東石、北門 | 前 30 點 | 覆蓋 55% 未涵蓋人口(35.4 萬人);淨新增比例 78.1% | **最強**:敏感度下鄉鎮層級穩定,貪婪解 = 精確解 |
| **加密** | 后里、龍潭、北投、龜山、馬公、林口 | 約前 50 點 | 淨新增服務人口 14.8 萬;缺口消除 52.1% | 中等:須採淨新增校正順序;紓壓與淨新增的權重無法校準 |
| **守成** | 3,855 個蝦皮已覆蓋村里 | — | 重點在服務品質而非新增據點 | 描述性:未提供可據以行動的排序 |

**使用邊界必須一併交付,否則清單會被誤用。** 規範性清單的正確用法是**候選集的篩選器**——把 7,986 個村里縮到數十個值得實地評估的位置,再由租金、物件供給、加盟意願等模型外因素作最終決定。
它**不能**用來論證「業者尚未進場代表這裡有機會」,因為業者未進場的原因可能正是那些模型外因素。

## 未通過與勉強通過的檢定

十四項可證偽的檢定裡有兩項明確未通過、一項的判定隨分析單元翻轉,其中一項是本專案自己的推薦清單。**全部照寫。**

**流量效標只有弱訊號,而它是最接近「模型能預測展店」的一項。** 需求分數與零售登記**存量**(ρ=+0.52)、**歷來歇業**(ρ=+0.62)在鄉鎮與村里兩個尺度皆穩健相關。但與近年**新設**家數的關聯,在控制期初供給後於 368 個鄉鎮上消失(β=+0.084, p=0.177);把 4.7 萬筆稅籍地址全部 geocode、推到 7,708 個村里重估後,係數轉為顯著卻更小(β=+0.036, p=0.046)。
判定的翻轉來自**檢定力**而非尺度效應。真正該讀的是同一式中期初供給密度的係數:**+0.276,是需求係數的 7.7 倍**——新設地點跟著既有供給走的程度,遠高於跟著需求走。
拆成連鎖(13,480 家)與獨立商號(10,516 家)後這個弱訊號有了歸屬:獨立商號仍顯著跟著需求走(ρ=+0.456),**連鎖則完全無關**(ρ=+0.083, p=0.47)——連鎖展店由總部區域策略、物流動線與租約供給支配,這些在村里層級社經資料中不可觀測。
故本專案的清單是**規範性建議**(依需求該往哪開),不是對產業行為的描述。

**退場風險檢定未通過。** 累積歇業率與需求的 ρ=+0.62 很容易被讀成「需求低的地方店比較容易關」。以 72,188 個店期建立離散時間 hazard 重估後不成立:OR = 0.975/SD,95% CI [0.93, 1.02],p=0.30;同一式中 log(店齡) p=2e-09,證明不是檢力問題。
**需求分數量的是零售活動強度,不是門市存活機率。**

**蠶食檢定未通過,打的是自己的清單。** 加密目標函數只算可及性缺口填補,不問補上來的量是不是從既有蝦皮身上搬來的。以 Huff 分流計算:原清單前 200 點吃下的 126.5 萬人**只有 25.8% 是淨新增**(MCLP 對照組 78.1%,證明量表站得住);原清單第 6、第 9 順位的兩個村里**淨新增為 0**。
正解不是加風險欄位,而是重寫目標函數——在缺口項上按 Huff 份額 `W_ik/(W_ik+S_i)` 就地折減、且 `S_i` 隨已選點滾動更新。重解後前 50 點淨新增 109,520 → 148,336 人(**×1.35**),代價是缺口消除 65.7% → 52.1%;但 200 點時兩清單重疊率回到 71%,**錯的是先做哪些,不是選錯點**。

<details>
<summary><b>其餘十一項檢定(展開)</b></summary>

| 問的問題 | 方法 | 結果 |
|---|---|---|
| 效標裡混了非連鎖店,結論還算數嗎? | 4711xx 是營業類別碼不是品牌碼,42.9% 是獨立商行;拆兩子集重跑 | stock・closure 兩子集都成立;flow 在連鎖子集完全不顯著 |
| 會不會只是尺度太粗(生態謬誤)? | 46,769 筆稅籍店 geocode 後,三項效標全部推到 7,708 村里 | 不是:closure χ² 32.6 → **210.0**、stock 9.8 → **134.9**,方向一致且強度提高 |
| 把村里當獨立觀測,罰得多重? | Moran's I 排列檢定 + 鄉鎮層 cluster-robust SE | 殘差確有空間相依,SE 膨脹 2.2×;但結論不翻盤(z=7.56) |
| 空間相依只修推論夠嗎? | SAR/SEM 以 GMM 重估(KNN k=8),含空間分塊 CV | 方向撐得住、強度打折;**ρ 梯度**:蝦皮 0.09 / 四大超商 0.46 / 歷史歇業 0.70 |
| 白地是「沒人試過」還是「試過但失敗」? | 每村里比對歷來登記 vs 在營,分四類 | 空白村里有 30.1% 曾經有過店;兩類 demand 差距 Mann–Whitney p=1.2e-127 |
| 上一格的「退出」會不會只是搬到隔壁村里? | 退出點 × 現況通路距離,對照環帶品牌組成的逐點虛無 | 不是搬遷:O/E = 1.04×,最靈敏的近年世代 × 250 m 為 0.93× |
| 連鎖那一側到底在做什麼? | 在營 + 已歇業相加即完整世代表(47,235 筆) | 現存連鎖 30.9% 來自最近 6 年,但民國 112 年那批三年內已歇業 25.7% |
| 上一格的「汰換」是全業界還是一家的事? | Internet Archive 還原 4 期存量面板,直接數淨成長 | **上一格要修**:扣掉 OK,連鎖年化淨成長 3.0/3.8/3.0% 持平;減速全來自 OK 兩年 −57% |
| 蝦皮是否貼著競爭網開? | cross-K,虛無 = 人口加權隨機(非 CSR) | 全 12 個半徑顯著共位;超額 250 m 1.79× → 10 km 1.12× |
| 上一格會不會只是兩者都貼著人潮? | 虛無改為配適的 inhomogeneous 強度 + 縣市 FE;7-11 × 其他三家當校準尺 | **一半是**:250 m 1.79× → 1.43×,1.5 km 以上完全消失,且低於同業的 1.53× |
| 門市容量不等價會翻盤嗎? | E2SFCA 相對供給權重 0.6–1.2 掃描 | 不會;ρ ≥ 0.987、Top-50 重疊 ≥ 90% |

</details>

細節見 [`paper/summary.pdf`](paper/summary.pdf)、[`progress_reports/P1_VALIDATION.md`](progress_reports/P1_VALIDATION.md) 與 [`progress_reports/REPORT.md`](progress_reports/REPORT.md)。

## 用詞

本專案**無**營收、包裹量、租金、展店失敗率相關資料,因此刻意不做兩種宣稱:

1. 不寫「ROI 最高」,只寫「高優先機會區」。真正的 risk-adjusted ROI 需要存活率與成本資料。
   成本端已實際查過:見 **[租金資料可行性評估](docs/RENT_FEASIBILITY.md)** —— 實價登錄 26.6 萬筆租賃案件中,
   建議清單所在的 76 個鄉鎮有 73.7% 連一筆店面租賃案件都沒有,且缺口與白地共線,不是抽樣不足而是結構性的。
2. 「競爭密度高 = 需求已驗證」是**待檢驗假說**,不是結論。cross-K 只證實了假說的**空間前提**,且加入都市條件與縣市 FE 後適用範圍再被收窄到 1 公里以內、強度低於同業互貼。故 `demand_score` 本來就沒納入競爭密度,`market_type` 只拿它當「分流到加密或拓點」的標籤,不加分。

同理,加密試算中**解析精確**的是貢獻量 `ΔAᵢ`,不是選點;目標函數含飽和項,屬 monotone submodular,貪婪有 1−1/e 保證但非精確最佳解。

## 主要限制

- **旅行時間為近似**:直線距離 × 校準繞路係數,非實際 routing。離島「最近店時間」含跨海代理距離。
- **供給端未計容量**:E2SFCA 令 `S_j = 1`。已做情境檢定:智取店供給砍到 0.6 倍,白地排名 ρ = 0.987、Top-50 重疊 90%,結論不翻盤。
- **年份落差**:所得為 111 年度(2022),人口為 115 年 6 月(2026)。
- **「設立日期」≠ 開店日期**:遷址、改組、分公司重編都會產生新登記;有設立日期、無歇業日期,意謂算得出同世代存活率、算不出淨成長。
- **尺度**:三項效標雖已推到村里層級,但村里仍不是門市集水區——有蝦皮據點的村里等效半徑中位數僅 343 公尺,遠小於 15 分鐘步行圈。hazard 模型仍只涵蓋 298 個鄉鎮。
- **空間權重未做敏感度**:SAR/SEM 採 KNN k=8 而非 contiguity(為了不讓金門馬祖被整批剔除),診斷已確認 k=4/12 下不變,但空間模型本身未重做。

每一條都被歸成「值得先解 / 成本低但不翻案 / 資料不存在解不了」三類。
落在第三類、**無法靠加班補回來**的有兩項,兩項都已處理到「該做的都做了」為止:

- **多期快照序列**:稅籍檔有設立日期、無歇業日期,門市生命週期只能自己從今天開始累積。
  已建立每週快照(五通路、`snapshot.py`,含抓取失敗與筆數異常的防呆),累積中;
  存活分析目標為 ≥ 8 期。這份資料今天不存,下週就永遠少一格。
- **店面租金**:不是還沒做,是查過確認取不到。見 [租金資料可行性評估](docs/RENT_FEASIBILITY.md)。

## 專案結構

```
paper/                 onepager_zh/en.Rmd(一頁式)+ summary.Rmd(7 頁)+ main.Rmd(33 頁)+ render.R
src/collect/           五家通路的爬蟲與重試層 —— 一次性,產出已封存進 data/
src/pipeline/          E2SFCA、MCLP、加密、蠶食、外部效標、hazard、空間計量、敏感度
src/viz/               出圖(共用 style.py:配色、中文字型、比例尺、指北針)+ 互動報告產生器
web/                   index.html(互動地圖)、story.html、report.html、validation.html
progress_reports/      CASE_STUDY.md(導讀)、REPORT.md(總報告)、P1_VALIDATION.md、figures/
docs/                  DATA_SOURCES.md(資料溯源)、RENT_FEASIBILITY.md(租金資料可行性評估)
data/                  隨 repo 發布的種子資料(見下),其餘中間產物不進版控
```

## 重跑

`data/` 裡**分析真正需要的起點已隨 repo 發布**(31 個檔,壓縮後約 26 MB),所以 clone 下來就能一路跑到出圖,不必重爬、也不必重做地理定位。收在版控裡的是這些:

| 種子資料 | 為什麼補不回來 |
|---|---|
| `processed/village_master.parquet` | 7,986 村里界 + 人口/所得/戶數。存 GeoParquet 而非 GPKG:39 → 18 MB,幾何逐點無損 |
| `processed/{shopee,cvs_all,cvs_711_family,hilife,okmart}_stores.csv` | 門市點位。爬蟲重跑只會拿到**不同時點**的結果,本報告的數字就對不上了 |
| `interim/cvs_taxreg_*.csv`、`interim/taxreg_edition_*.csv` | 從 700 MB 全國稅籍檔與 Internet Archive 四期封存檔篩出的超商子集 |
| `interim/*_tgos_idmap.csv`、`raw/*_tgos/` | **TGOS 批次定位結果**。這批最貴:網頁上傳 + email 回信的人工流程,每日上限 1 萬筆,4.7 萬筆地址分十幾天才送得完 |

沒收進來的是原始下載檔(全國稅籍 700 MB、國土測繪村里界 38 MB)與所有可由上表重算的中間產物。逐檔來源、授權與抓取日期見 [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md)。

<details>
<summary><b>從封存資料重跑分析(展開)</b></summary>

Windows 下請設 `PYTHONUTF8=1`。全部跑完約需 1–2 小時,大宗是 cross-K 的 199 次模擬與敏感度的參數掃描。

```bash
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt

# 需求 + 可及性
python src/pipeline/demand_score.py
python src/pipeline/accessibility.py

# 選點
python src/pipeline/mclp.py
python src/pipeline/densify.py
python src/pipeline/cannibalization.py          # 選點清單的蠶食分流檢查

# 外部效標與退場分析
python src/pipeline/validate_taxreg.py          # 鄉鎮級三效標
python src/pipeline/validate_taxreg_purity.py   # 效標純度:連鎖 / 獨立分開重跑
python src/pipeline/validate_taxreg_village.py  # 村里級重跑
python src/pipeline/store_vintage.py            # 展店年代結構
python src/pipeline/taxreg_editions.py          # Internet Archive 多期存量面板
python src/pipeline/exit_hazard.py              # 離散時間退場 hazard,72,188 個店期

# 白地成因與風險欄(whitespace_closure 需要前面的 mclp_sites、densify_sites
# 與 taxreg_village_validation 都已存在,順序不能顛倒)
python src/pipeline/whitespace_closure.py       # 白地成因四分類
python src/pipeline/exit_relocation.py          # 「試過但退出」是不是搬遷
python src/pipeline/site_risk.py                # 選點清單的登記史風險欄

# 穩健性與進階檢定
python src/pipeline/sensitivity.py              # β / 截斷 / 繞路係數擾動
python src/pipeline/capacity_sensitivity.py     # 容量加權情境
python src/pipeline/spatial_diagnostics.py      # 空間自相關 + cluster-robust 重估
python src/pipeline/spatial_models.py           # SAR/SEM + 空間分塊 CV
python src/pipeline/crossk.py                   # cross-K,199 次模擬
python src/pipeline/crossk_adjusted.py          # 共變數調整 + 縣市 FE + 7-11 校準

# 每週門市快照(唯一有時間壓力的一項:今天不存,這週就永遠補不回來)
python src/pipeline/snapshot.py capture   # 抓一期,筆數異常會標 suspect 不列入有效觀測
python src/pipeline/snapshot.py diff      # 比對最近兩期:進場 / 退場 / 地址異動
python src/pipeline/snapshot.py status    # 看離存活分析所需的 8 期還差多少
#   排程(系統管理員 PowerShell,只需做一次)。不用 schtasks 的原因是它排不出
#   -StartWhenAvailable:個人電腦半夜多半是關機的,漏掉的那一週補不回來。
#   Register-ScheduledTask -TaskName "cvs-weekly-snapshot" -Force `
#     -Action  (New-ScheduledTaskAction -Execute "<repo>\scripts\weekly_snapshot.bat") `
#     -Trigger (New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 10:00) `
#     -Settings(New-ScheduledTaskSettingsSet -StartWhenAvailable `
#                 -ExecutionTimeLimit (New-TimeSpan -Hours 2) `
#                 -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 30))

# 出圖與報告
python src/viz/corr_network.py        # 其餘 src/viz/*.py 同
python src/viz/build_web.py           # → web/index.html(TopoJSON 內嵌單檔,約一分鐘)
python src/viz/build_report_html.py   # → web/report.html、web/validation.html
python src/viz/onepager_figure.py     # → 一頁式摘要專用圖(中英兩版)
cd paper && Rscript render.R          # → main / summary / onepager_zh / onepager_en 四份 PDF
```

</details>

<details>
<summary><b>從零重爬(展開,一般不需要)</b></summary>

只有在想抓一份**新時點**的資料時才需要跑這段;跑完得到的門市清單與本報告不同,下游數字自然也會跟著變。

```bash
# 五家通路的門市清單 → data/raw/
python src/collect/cvs_seven.py       # 官方 emap API,座標是經緯度 ×1e6
python src/collect/cvs_family.py      # api.map.com.tw,回傳 JSONP 要自己剝殼
python src/collect/cvs_hilife.py      # Angular SPA,先取 X-XSRF-TOKEN 再回填 header
python src/collect/okmart.py          # 官網只有地址,沒有座標
python src/collect/shopee.py          # 單次只回半徑內最近 100 筆 → 需 quadtree 細分掃全台

# 政府開放資料 → 村里主表
python src/pipeline/build_master.py   # 人口、所得、村里界 → village_master.parquet

# 地址 → 座標:TGOS 為網頁上傳、email 回信下載,需人工兩步,且每日上限 1 萬筆
python src/pipeline/geocode_ok.py --prepare   # 產生上傳檔
#   → 人工上傳 https://www.tgos.tw/TGOS/Addr/addrCompare,結果存 data/raw/Address_Finish.csv
python src/pipeline/geocode_ok.py --round2    # 正規化失敗地址,產生第二輪上傳檔
python src/pipeline/geocode_ok.py             # 合併兩輪 → okmart_stores.csv
python src/collect/cvs_hilife.py --tgos       # 同上流程
python src/collect/cvs_hilife.py --merge      # → hilife_stores.csv
python src/pipeline/validate_taxreg.py --tgos # 4.7 萬筆稅籍地址,分十幾天送完
python src/pipeline/build_layers.py           # 併成 cvs_all / shopee_stores 契約檔

# 繞路係數校準(需 OSMnx 實建三型樣本區路網,約十分鐘)
python src/pipeline/calibrate_detour.py
```

</details>
