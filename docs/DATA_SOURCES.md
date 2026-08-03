# 資料溯源與新鮮度紀錄(Week-1 Pipeline)

> 計畫要求:記錄所有資料的年份、抽驗門市資料新鮮度並回報過期率。
> 本檔記錄每份資料的來源、取得日期、年份、與相對原計畫的差異。

最後更新:2026-08-03

---

## 1. 超商門市(取貨點圖層)

原計畫指定 GitHub 現成資料集 `ctiml/convenience-store-data`。**實測發現該資料集最後更新為 2015-09-09,過期逾 10 年,過期率遠超計畫設定的 10% 門檻,不可用。**

依計畫預設對策「改爬官方門市頁」,改用各超商**官方即時 API**:

| 品牌 | 來源 | 端點 | 取得日期 | 家數 | 座標 | 狀態 |
|---|---|---|---|---|---|---|
| 7-11 | 統一超商官方 emap | `emap.pcsc.com.tw/EMapSDK.aspx`(POST) | 2026-07-24 | 7,362 | WGS84(X/Y ×1e6) | ✅ 完成,即時 |
| 全家 FamilyMart | 官方門市地圖 API | `api.map.com.tw/net/familyShop.aspx` | 2026-07-24 | 4,507 | WGS84(px/py) | ✅ 完成,即時 |
| OK mart | 官網門市查詢 | `okmart.com.tw/convenient_shopSearch_Result.aspx`(GET) | 2026-07-24 | **370** | TGOS geocode 366 | ✅ 完成:站上無座標,經內政部 TGOS 兩輪地址比對定位 366/370 = 98.9% |
| 萊爾富 Hi-Life | 官網門市查詢 API | `hilife.com.tw/webapi/api/ShopServices/GetShopServices`(POST) | 2026-08-01 | **1,860** | TGOS geocode 1,842 | ✅ 完成:站上無座標,經 TGOS 定位 1,842/1,860 = 99.0% |

**現行 CVS 取貨圖層 = 7-11 7,362 + 全家 4,507 + 萊爾富 1,842 + OK 366 = 14,077 家**,
皆含座標,為四大超商完整覆蓋。
(Week 1 交付時為 7-11 + 全家 = 11,869;W2 併入 OK 得 12,235;Phase 1 併入萊爾富得 14,077。)

> **萊爾富併入的影響**:競爭圖層 +15.1%,但白地清單**完全不動**
> (`ws_percapita` / `ws_absolute` 對舊版 Spearman ρ = 1.0000、Top-50 重疊 100%),
> 只有 `market_type` 分類移動 272 個村里(競爭已佔·高優先 562 → 578);
> cross-K 的 12 個半徑逐格不變。MCLP 只吃 `shopee_nearest_min`,完全不受影響。

**W2 補充**:
- **OK mart**:逆向其門市查詢 `convenient_shopSearch_Result.aspx`(公開 GET,免 auth),逐縣市抓得 **370 家**(官網現況;原計畫估 ~800,近年大幅收店)。與蝦皮不同,OK 站上**無經緯度**——地圖以 Google Maps 地址查詢字串呈現,故僅取地址,座標改走內政部 **TGOS 批次地址比對**。第一輪 60 家因原始地址寫成雙門牌(`420.422號`、`210、212號`)被配到錯門牌,最大偏差 4.6 km;自寫地址正規化器跑第二輪後,門牌完全一致者由 304 升至 349,總定位率 **366/370 = 98.9%**(4 家無法定位、17 家為模糊比對)。腳本:`src/pipeline/geocode_ok.py`。
- **萊爾富**(W2 判定為 v2,**Phase 1 後已解決**):W2 的結論是「全站 Akamai 防護,完整瀏覽器標頭仍 403」。
  重查後發現診斷方向反了——**WAF 比對的是 UA 與 TLS 指紋是否一致**,冒充 Chrome 的 requests 必被擋,
  改用 requests 預設 UA(誠實表明是程式)反而直接 200。另外站台已改版為 Angular SPA,
  舊的 `storeInquiry_street.aspx` 只回傳空殼,真正的資料在 `POST /webapi/api/ShopServices/GetShopServices`,
  需先向 `/webapi/api/AntiForgery/GetAntiForgeryToken` 取 `X-XSRF-TOKEN` cookie 再回填 header。
  空條件單次呼叫即回全台 **1,860 家**(無分頁),比 W2 估計的 ~1,400 多 33%。
  API 不含座標,故與 OK mart 同走 TGOS 批次比對,定位 **1,842/1,860 = 99.0%**;
  未定位的 18 家為無門牌號的地址(如「疏洪十六路重新橋下」)。腳本:`src/pipeline/cvs_hilife.py`。

**新鮮度驗證方式**:直接使用官方即時 API,回應含伺服器時戳(7-11 回應時戳 2026/7/24),無過期問題;無需抽樣對照。原計畫「抽 20–30 家對照」是為了驗證第三方靜態資料集,改用官方 API 後此步驟被更強的保證取代。

**座標格式備註**:
- 7-11:`X=121577218 → lon 121.577218`,`Y=25049837 → lat 25.049837`(除以 1e6)。
- 全家:`px`/`py` 已是十進位經緯度。

---

## 2. 蝦皮店到店門市(目標通路圖層)

**狀態:✅ 完成 — 3,493 家,官方即時,零缺漏(與官方彙總數完全吻合)。**

| 項目 | 值 |
|---|---|
| 來源 | 蝦皮店到店官網 `spx.tw/service-point` 前端 XHR(**瀏覽器攔截逆向取得**) |
| 端點 | `spx.tw/api/service-point/point/around/list`(GET,公開,**無需 auth/cookie**) |
| 參數 | `latitude`、`longitude`、`radius`(公尺)、`selected_radius`;回傳半徑內**最近 100 筆**(硬上限) |
| 取得日期 | 2026-07-24 |
| 家數 | **3,493**(智取店 3,016 / 一般店 477) |
| 座標 | WGS84 十進位經緯度(欄位 `latitude`/`longitude`,直接可用) |
| 檔案 | `data/raw/shopee_points.csv`(3,493 列)+ `data/interim/shopee_raw.json`(原始 JSON 供重算) |
| 腳本 | `src/pipeline/shopee.py`,可一鍵重跑 |

**取得方法(呼應原計畫「蝦皮頁面反爬」對策)**:
- `spx.tw/service-point` 為 React SPA(axios + Google Maps),門市由前端 XHR 動態載入,清單 API 藏於懶載入 chunk。站上確有反詐/captcha 防護(`/api/v4/anti_fraud/captcha/get_config`)。
- 以 **Chrome 擴充載入地圖 → 選服務類型觸發查詢 → 攔截真實 XHR**,逆向出 `around/list` 端點。實測此端點為**公開 GET、免 auth/cookie**(`credentials:'omit'` 仍正常回應),未觸發 captcha,故可直接以低頻 `requests` 複製。

**完整性策略 —— 自適應四叉樹(adaptive quadtree)**:
- 端點單次僅回「最近 100 筆」,central 台北 8km 半徑即達上限,無法一次抓全。
- `shopee.py` 以矩形涵蓋全台+離島(本島/澎湖/金門/馬祖),每格以「中心 + 到角落距離為半徑」查詢(圓涵蓋整格);**若回滿 100 筆代表未取盡 → 切四份遞迴細分**,否則該格已完整。全域以門市 `id` 去重。密集都會自動細分、鄉間維持粗格,共 **243 次查詢**完成。
- **不帶任何 `support_*` 服務過濾** → 取得所有型態(一般店 + 智取店)完整母體。

**完整性驗證(交叉比對)**:官方另有彙總端點 `spx.tw/api/networkroute/website/nolocation/home/page` 回報全台 `total_sps`;四叉樹去重後 **3,493 家與其完全吻合**,且各縣市數(新北 666、台中 482、桃園 386…)與地圖 cluster 標籤一致。座標異常筆數 0。

**欄位**:`store_id`、`station_id`、`name`(門市名/`alias`)、`is_zhiqu`(名稱含「智取」= 智取店)、`sp_point_type`、`is_spx_point`、`address`、`city`/`district`/`uptown`、`phone`、`point_status`、`is_opening`、`lon`、`lat`。

> 註:此圖層是分析的**目標通路**。官方即時 API + 全量交叉驗證,新鮮度與完整性皆優。
> 競爭側四大超商(7-11／全家／萊爾富／OK)已全部完成 geocode 併入,共 14,077 家。

---

## 3. 村里人口(需求引擎)

| 項目 | 值 |
|---|---|
| 來源 | 內政部戶政司,data.gov.tw dataset 77132「村里戶數、單一年齡人口(新增區域代碼)」 |
| 端點 | `opdadm.moi.gov.tw`(no-auth resource download) |
| 期別 | **11506 = 民國115年6月 = 2026-06**(取得時最新一期) |
| 檔案 | `data/raw/pop_village_11506.csv`(4.4 MB,210 欄) |
| 欄位 | 統計年月、區域別代碼(11碼)、區域別、村里、戶數、人口數、人口數男/女、0–100歲男女單齡 |
| 取得日期 | 2026-07-24 |
| 用途 | 家戶數、人口數、年輕人口數(單齡加總)、人口密度分子 |

---

## 4. 村里綜稅所得(網購傾向 proxy)

| 項目 | 值 |
|---|---|
| 來源 | 財政部財政資訊中心,data.gov.tw dataset 103066「綜稅綜合所得總額全國各縣市鄉鎮村里統計分析表」 |
| 端點 | `www.fia.gov.tw/WEB/fia/ias/ias111/111_165-9.csv` |
| 年度 | **111年度 = 2022**(取得時最新;每年8月更新) |
| 檔案 | `data/raw/income_village_111.csv`(0.77 MB,10 欄) |
| 欄位 | 縣市別(含鄉鎮區)、村里、納稅單位(戶)、綜合所得總額、平均數、**中位數**、第一/第三分位數、標準差、變異係數(單位千元) |
| 取得日期 | 2026-07-24 |
| 用途 | 所得分位 proxy(採中位數,較不受極端值影響) |

> **⚠ 年份不一致(計畫要求註記)**:所得為 111年度(2022),人口為 115年6月(2026),相差約 4 年。所得稅統計本質上落後(申報→核定→公布約 2 年),111 已是最新。影響方向:所得資料反映 2022 年家戶所得水準,若近年某村里所得結構快速變動(如新重劃區入住),proxy 會低估其網購傾向。敏感度分析階段會納入此不確定性。
>
> **join 註記**:所得只有文字鍵(縣市別+村里,且用「臺」字),人口/界圖有 11 碼代碼;所得→界圖需名稱對應(處理臺/台、區鄉鎮重名)。

---

## 4.5 財政部營業(稅籍)登記檔(外部效標)

用途與其他資料不同:**不是模型輸入,是拿來驗模型的**。
本專案所有需求變數都與這份檔案無關,故可當獨立效標,檢定 `demand_score` 的外部有效性。

| 項目 | 值 |
|---|---|
| 來源 | 財政部財政資訊中心「營業(稅籍)登記資料集」(全國,含已歇業以外之在營商業) |
| 檔案 | `data/raw/BGMOPEN1Y.csv`(**359 MB**,全行業) |
| 篩選 | 行業代號 `471111`/`471112`/`471113`/`471114`(便利商店),四個行業代號欄任一命中 |
| 篩後 | **22,747 筆** → `data/interim/cvs_taxreg_2607.csv`(3.0 MB,腳本自動快取) |
| 快照 | 2026-07 |
| 用到的欄位 | 營業地址、統一編號、營業人名稱、**設立日期**(民國年)、組織別名稱、行業代號 ×4 |
| 腳本 | `src/pipeline/validate_taxreg.py` |

**兩個資料工程上的坑**:

- **行政區名夾全形空白**:稅籍地址常寫成「嘉義市東　區」「臺中市西　屯　區」。
  不處理會讓 1,666 筆(7.3%)比對不到鄉鎮,而且**集中在臺中 578 / 新竹市 462 /
  臺南 381 / 嘉義市 242**——是系統性偏誤,不是隨機遺失。
  正規化(全形數字→半形、臺→台、去所有空白含 U+3000)後,比對率 92.7% → **99.9%**。
  同一個空白問題也會讓 TGOS 查無此址(TGOS 門牌庫不收「新竹市東　區」這種寫法),
  故 `geocode_ok.clean_addr` 也補上了去空白;修正前新竹市定位率僅 84.9%(全國 98.2%),
  是地理上不隨機的缺漏,對村里級分析必須處理。修正後重送 414 筆、再定位 106 筆,
  全國升至 98.6%;剩餘 308 筆多為異體字/私用區亂碼、無門牌(如「二水鄉市場內」)或多門牌合併。
- **無歇業日期**:此檔只有設立日期。單一快照只看得到活到今天的店,
  故「近年新設」實為「新設**且存活**」,存在存活者偏誤,已於報告明確標註。

> **年份與尺度**:設立日期為民國年,`110` = 2021。
> 鄉鎮級(368 個)僅為第一步:`validate_taxreg.py --tgos` 把全部 22,747 筆地址送 TGOS
> 批次比對(每日 1 萬筆上限,故一次只產下一批的單一檔案,已定位的 id 自動略過),
> 目前定位 **22,439 筆(98.6%,其中 20,715 筆門牌完全一致)**,
> 由 `validate_taxreg_village.py` 點對面接到村里,在 7,708 個村里上重跑同一組檢定。
> 落點 100% 在村里多邊形內。

---

## 5. 村里界圖資(分析單位幾何)

| 項目 | 值 |
|---|---|
| 來源 | 內政部國土測繪中心,data.gov.tw dataset 7438「村里界圖(TWD97經緯度)」 |
| 端點 | `www.tgos.tw`(TGOS Product VirtualDir) |
| 版本 | **VILLAGE_NLSC_1150624 = 民國115年6月24日 = 2026-06-24**(與人口 11506 同期,完美對齊) |
| 檔案 | `data/raw/village_boundary_twd97.zip` → 解壓至 `data/interim/village_boundary/` |
| 要素數 | **7,986 個村里** |
| CRS | TWD97[2020] 地理座標(經緯度,等同 WGS84 近似;EPSG:4326 相容) |
| 欄位 | VILLCODE(11碼)、COUNTYNAME、TOWNNAME、VILLNAME、VILLENG、COUNTYCODE、TOWNCODE |
| 取得日期 | 2026-07-24 |
| 用途 | 分析單位幾何;主鍵 VILLCODE 直接 join 人口(區域別代碼) |

---

## 6. 村里主表(Week-1 產出)

由上述人口 / 所得 / 界圖 join 而成,腳本 `src/pipeline/build_master.py`,可一鍵重跑。

| 項目 | 值 |
|---|---|
| 輸出 | `data/processed/village_master.gpkg`(layer: village_master)+ `village_master.csv` |
| 村里數 | 7,986 |
| 欄位 | VILLCODE、COUNTYNAME、TOWNNAME、VILLNAME、households(家戶數)、population(人口數)、young_pop(20–39歲)、young_ratio、area_km2、pop_density、income_median(所得中位數,千元)、year_pop/income/boundary、geometry |
| 人口 join 命中 | 7,759 / 7,986 = **97.2%**(界圖 VILLCODE == 人口 區域別代碼) |
| 所得 join 命中 | 7,708 / 7,986 = **96.5%**(名稱鍵) |
| 健全性驗證 | 總人口 23,200,772(≈全台 2,340 萬,吻合);家戶 9,888,378;所得中位數之中位 45.5 萬 |

**已知 join 缺口(誠實記錄)**:
- **227 村里無人口**:多為連江縣馬祖(134)、外島、無人工業/軍事區——界圖村里粒度細於戶籍統計。
- **51 村里(0.66%)有人口但無所得**:全因**異體字**用字差異(如 磚〔磘〕里、塩埕/鹽埕、〔那〕拔里),兩資料集 CJK 用字不同。比例極低,v1 接受;第二輪可加異體字對照表補匹配。

---

## 門市點位檔(store 圖層)

| 檔案 | 內容 | 欄位 |
|---|---|---|
| `data/raw/cvs_seven.csv` | 7-11 7,362 家 | brand, store_id, name, phone, address, city, town, lon, lat |
| `data/raw/cvs_family.csv` | 全家 4,507 家 | 同上 |

---

## 政府端點 SSL 備註

`opdadm.moi.gov.tw` 等政府伺服器憑證缺 Subject Key Identifier,Python 3.14 嚴格 SSL 會拒絕。因這些是公開、無認證、不傳機密的開放資料端點,`src/pipeline/gov_http.py` 對政府下載採 `verify=False`(僅限這些端點,超商/蝦皮不受影響)。
