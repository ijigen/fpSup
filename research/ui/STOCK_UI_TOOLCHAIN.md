# 原廠 UI 是怎麼做出來的：Candera「UI Conductor」（2026-11-29）

Ver.5.02（`out/MAIN_c0000000.bin`）。證據等級：**[離線]** 韌體字串／資料；**[外部]** 廠商網頁；**[推論]** 沒驗。
目的：照原廠的開發方式做 UI，不再自己發明機制（起因：QS-Share 0.0.5–0.0.19 修一壞一）。

## 1. 工具是誰的 [離線]＋[外部]

- 韌體字串：`AnimationName: Interface implementation to be used AnimationSet name editing in UIC Conductor.`
  外掛介面都叫 `nuI*`（`nuIScene2D`、`nuIAppState`、`nuIViewport`、`nuILocalizedText`、`nuIFill`、`nuIDisableable`），
  還有 `nuProfiler`、`NUAppVariableEvent`。
- 這是 **UI Conductor**（Candera Japan；KAGA FEI 代理，工具名「exbeans® UI Conductor Tact」）：
  Windows 上的 HMI 編輯工具 ＋ 機上 runtime（核心庫＋標準外掛原始碼＋移植層＋2D/3D renderer）。
  廠商頁的概念：**App Variable**（變數綁到元件與動畫屬性）、**App State**（狀態訊息）、
  **View State Editor**（畫面切換）、事件元件＋動作元件、「Ver.1.9 把變數連到動畫的影格位置」、
  多語系編輯器輸出 CSV、Photoshop 外掛匯入、全部元素都是外掛。
- 內嵌 **Lua 5.3.3**（`$LuaVersion: Lua 5.3.3`）：綁定用的算式與條件。
- 相機端 C++：`src/apl/gui/src/uic/…`（`UicGuiMenu*_w71c1`、`UicContext`、`UicPlatForm`、
  `MenuValueConverterBase`、`DynamicListBuilder`），框架 `src/framework/{Menu,DrawMgr,EventMgr}`。
  `w71c1` = 機型代號，`TH` = 機型分支（推論）。

### 1a. 沿革與公開資料 [外部]（2026-11-29 背景代理查的，出處見各連結）
- 原始開發者是 **HI Corporation（株式会社エイチアイ）**，exbeans 是 HI 的商標（[atpress 170695](https://www.atpress.ne.jp/news/170695)）。
  2012 年併入 ArtSpark（後來的 CELSYS）；2019 年 ArtSpark 收購 Candera，HMI 事業轉到 Candera Japan；2023-08-01 轉到加賀FEI（[CELSYS 2023-05-11](https://www.celsys.com/files/user/pdf/ir/info/2023/info_2023-0511a.pdf)）。
- 版本：2013 年開始提供；v1.8.0（2017，**AppStateRequest**、可開發 control plug-in，[141974](https://www.atpress.ne.jp/news/141974)）；
  v1.9.0（2018，**view model** 變數、view state editor，[170695](https://www.atpress.ne.jp/news/170695)）；之後到 1.9.15.0（2025-11）。fp（2019）的 runtime 應是 1.9.x [推論]。
- 加賀FEI 2024／2025 的新聞稿說工具已用在「デジタルカメラ」，沒點名客戶（[412618](https://www.atpress.ne.jp/news/412618)）。SIGMA、Ricoh 都沒有公開的連結。
- **公開網路上沒有手冊、API 文件、SDK 或程式碼**；Lua、SyncRequest、二進位格式都沒公開說明。
  NBV 的 Lua 規則是 UIC 本身的功能（view model 條件），還是 SIGMA 自己加的，目前分不出來 [未知]。
- 評估版：曾有 AGL 會員免費評估（2016，[107433](https://www.atpress.ne.jp/news/107433)），
  以及 Armadillo-640 購買者可申請 3 個月全功能「UIC SDK」評估（2018，[170655](https://www.atpress.ne.jp/news/170655)）；現在還有沒有，未確認。

## 2. 原廠專案長什麼樣 [離線]

NBR 名稱池裡的建置路徑都是相對於 UIC 專案的 `../<專案>/data/…`：

| 專案資料夾 | 筆數 | 內容（推論自名稱） |
|---|---|---|
| `ResXCI/data/C43_iconData_rev5ToXci/{L,M,set,menu,qs,common,font/*}` | 2006 | 所有圖、點陣字（Photoshop → xci 轉檔，`rev5`） |
| `MainMenu`、`MenuB12`、`MenuB34`、`MenuB56`、`MenuY12`、`MenuY345`、`MenuR`、`ButtonMenu` | 15–38 | 各選單分頁的 `.cvm`（ModelCSV） |
| `LV` | 13 | 待機畫面 |
| `Common`、`CommonObj` | 19 | 共用物件（廠商說的「Common objects／reference-object」） |
| `ResRicohFont/data/fonts` | 24 | 字型 |

三個容器對到 UIC 的三種資料：**NBU** = 場景（221 個資源集＝畫面）、**NBR** = 資源（圖、字型、CSV、字串）、
**NBV** = App Variable 表（2198 個變數 {名, 型別, 初值}＋877 條規則 {觸發, 目標, 條件(Lua), 算式(Lua)}，
`projects/qs-container/tools/nbv_dump.py`）。

## 3. 原廠外掛清單（「Standard」類別，韌體字串原文）

| 類 | 外掛（說明） |
|---|---|
| 場景 | `scene2D`、`scene3D`、`viewport`、`objectBase`、`objectBase3D`、`renderImage` |
| 版面 | `layoutFlexBox`、`flexBoxItem`、item list |
| 資源 | font（ttf/otf/hhf）、`fontSetting`（csv）、image、`modelCSV`、paint、`localizedText` |
| 畫 | `drawArc`、`drawImage`、`drawRect`、`drawText`、`drawScrollbar`、Fill；SIGMA 自加的 `drawImageLayout`（layout drawImages） |
| 控制元件 | `controlValue`、`toggleVisible` |
| 事件 | `appVariableEvent`、`appVariableChangeEvent`、`appStateEvent`、`controlValueEvent`、`focusEvent`、`keyEvent`、`screenEvent`、`scrollEvent`、`timerEvent` |
| 動作 | `controlAppVariable`（通知變數變了）、`controlAppState`（送 SyncRequest）、`controlFocus`、`controlTimer`、`controlAnimation`、`transitionAnimation`、`resetObject`、`changePropertyByControl` |

我們叫的「群組／clip／apply-frame」= **動畫**：`apply-frame` 是把變數值當影格位置的綁定（廠商 1.9 功能）。

## 4. 原廠的分工 [離線]，對照我們的做法

| 事情 | 原廠 | 我們（QS-Share／Sensor Lab 0.0.x） |
|---|---|---|
| 顯示的文字 | C 只寫**整數變數**；字由綁定的 **Lua 算式**組出來（例：`PB_ShutterAngle:v()` → 查表 → `<!font_M_…>` 字形串；色溫、曝光補償都這樣） | C 組好字串再 POST_STR → 撞 0x400 待送文字區（R17）、要重試、要讓一半 |
| 一格的各種狀態 | 一個變數 × 動畫影格（`apply-frame`），由 `appVariableChangeEvent` 觸發 | 加物件、藏共用物件、哨兵、重播（R3、R7、R27 的問題都在這） |
| 變數之間的連動 | NBV 規則（觸發→目標，Lua 條件與算式），877 條 | C 端 hook 裡自己算、自己貼 |
| 清單 | `modelCSV`（.cvm）＋ `layoutFlexBox` | 同（這部分我們本來就照原廠） |
| 畫面切換 | View State（`controlAppState`、`screenEvent`） | 換整頁 NBU |
| 多語系 | `localizedText`（.nloc） | 私有字串池 |

**結論 [推論，待量]**：原廠的 C 程式碼幾乎不碰畫面，只設變數；畫面的反應全在 UIC 資料（事件→動作→動畫影格、Lua 算式）。
我們的 bug 大多出在 C 直接操作畫面（貼字串、藏物件、重播群組），這正是原廠工具沒有的路。

## 4a. 原廠 QS 的 FPS 格實際怎麼做 [離線]（`tools/page_dump.py QS_CINE`、`stock_group_dump.py 4 21_MV_FrameRate`）

- `Icon02` 上 `appVariableChangeEvent(MV_FrameRate)` → `controlAnimation(animationset '21_MV_FrameRate', apply-frame='MV_FrameRate')`。
- 動畫 `21_MV_FrameRate`（影格 0..266）裡，`Digits3` 的 `text` 屬性是**關鍵影格常數**：影格 0 → "23.98"、33 → "24"、66 → "25"、100 → "29.97"、133 → "48"、166 → "50"（頁面字串池）。
- 也就是：**C 只寫整數 `MV_FrameRate`，字是頁面資料裡的常數，靠影格選出來**；沒有任何文字被貼。
- 原廠 C 也會貼字串，但只限使用者輸入／版本類（`CM_Photographer`、`CM_FirmwareVer`、WB 備忘…，182 個字串變數不是規則算的）。

## 4b. NBV 規則引擎 [離線]（`out/decomp/full/blk_c05.c`）

| 位址 | 作用 |
|---|---|
| `C05DB308` | 註冊變數（`{type,name,value}`），每個變數建一個 Lua 物件：`%s = Variable_.new('%s')`，`:v()` 讀值（`GetValue_`） |
| `C05DC178` | 變數設定的批次處理：對每個變了的變數走它的依賴表（描述子 +0x1C），算完遞迴 |
| `C05DB530` | 同一件事的初始化版（`C05DB658` 對全部變數各跑一次）；遞迴深度上限 10 |
| `LuaFunc_Judgment_` `C05DBB00` | 條件包成 `if(%s) then JudgeResult_ = true else JudgeResult_ = false end`，第一次編譯成全域函式 `LuaFunc_Judgment_NNNNN` 快取，之後 pcall（`C0603648`） |
| `LuaFunc_Calculation_` | 算式包成 `CalcResult_ = %s`，同樣快取；依目標型別（0 整數／1 浮點／2 字串）取結果 |

- 規則記錄：`+0` 目標描述子、`+4` 條件字串（0＝無條件）、`+8` 算式字串、`+0xC`／`+0x10` 快取的函式編號（<0＝還沒編譯）。
- 結果**直接寫進目標描述子 +8**，不經 C 端 POST 與 0x400 待送文字區 [離線讀碼；沒上機]。
- 沒讀：目標變了之後怎麼通知頁面的 `appVariableChangeEvent`（推論在 `C05DC178` 的批次尾）；Lua heap 多大、編譯失敗怎麼處理。

## 5. 沒驗的、下一步

- 沒驗：Lua 算式是在 NBU 屬性綁定裡還是只在 NBV（第 1 節的 `:v()` 字串 690 條，位置未對）；
  「C 寫整數變數不經 0x400 文字區」沒在相機上量；`drawImageLayout` 是 SIGMA 自加還是 UIC 標準未確認；
  UI Conductor 的專案檔格式、版本號都不知道；`nu` 前綴的意思不知道。
- 下一步候選（要 Bei 決定）：
  1. 量一條：新增一個整數 App Variable ＋ 一條 NBV 規則（Lua 算式產生字串）綁到現有 drawText，看能不能取代 C 貼字（例：Sensor Lab 待機幀率）。
  2. 寫 NBU→「UIC 元件樹」的反組譯器：把每個畫面印成 scene / object / plugin / event→action / animation 的樹，
     新功能先在這一層找原廠最像的樹整棵抄。
  3. ~~詢問廠商~~ 2026-11-29 Bei：廠商不會給，只能自己逆向。

來源：韌體字串（`strings -n 6 out/MAIN_c0000000.bin`）；
[KAGA FEI UI Conductor](https://www.kagafei.com/jp/eng/products/candera/product_uic/)、
[Business Advantage](https://www.kagafei.com/jp/eng/products/candera/product_uic1/)、
[stmcu.jp UI Conductor](https://www.stmcu.jp/design/thirdparty/development_support_tool/82864/)。
