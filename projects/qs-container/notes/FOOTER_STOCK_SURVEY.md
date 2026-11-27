# QS-Share 選項列：原廠「會變的選項排」機制普查（2026-11-28，離線）

起因：Bei 問「為什麼是 ISO」，要把**所有**原廠候選機制列出來比。本筆記只讀資料與反組譯，沒上機、沒改產品。
規則編號 R1..R22 見 `GUI_ENGINE_RULES.md`；這份新提的待量規則編 U1..U6。

證據等級：**[實機]** 相機上量到／看到（附截圖或紀錄）；**[日常]** 原廠畫面每天看得到、但沒有截圖編號；
**[離線]** 頁面資料或反組譯讀到；**[推論]** 沒驗過。偏移 `+0x…` 都是頁面內位移（同 `qs_page_data.Page()`、同其他筆記）。

工具（這次新增，唯讀、離線）：
- `tools/page_dump.py <頁名…|ALL> --out DIR`：任一頁的物件樹＋元件＋事件／動作＋群組＋clip（本筆記的偏移都從它來）。
- `tools/nbv_dump.py <字>`：韌體的 app 變數表 NBV（見 §3.4，這次才找到）。
- 既有：`qs_page_data.Page()/Model()`、`tools/stock_group_dump.py`、`research/ui/tools/nbr_stock.py show <cvm>`（CSV 內容）。

**沒普查到的**（不是「全部」）：QS_STILL／QS_STILLlike（假設同 QS_CINE，沒逐一比）；LV_* 即時畫面、Playback 回放 HUD、SoftKeyboard
（只數了元件數，沒讀機制）；ButtonMenu 只讀了 ISO 與 COLOR 兩頁；R2_* 回放子頁只讀了 R2_1_02；狀態機（FT4S）；
`list` 記錄（0x10008）只解出欄位對照的大意、沒逐欄驗；NBV 877 條計算規則只讀了 QS_SCROLL_* 與數了文字規則；
`scrollEvent`／`drawScrollbar`／`toggleVisible`／`controlTimer` 的執行語意。

---

## 0. 結論先講

1. **為什麼以前挑 ISO**：QS 裡**只有 ISO 的選項數會在執行期變**（1/3 段 vs 1 段、一般 vs 擴展：四種清單），而且清單比 10 格長、要捲動。
   其他 QS 功能的格數都是**每個 id 固定**（FPS 9、AE 3、FORMAT 2…），「不能選」只用反灰表示。所以「數量會變＋捲動」原廠只有 ISO 這一個先例。[離線]
2. 但原廠其實有**三類**做法，不只 ISO：
   - (a) **Footer 依 id 固定版面**（大多數功能）；(b) **共用格子上的版面群組，由變數挑影格**（ISO、WB、COLOR、陰影補正）；
   - (c) **`list` 元件讀 CSV**（數量真的由資料決定）——QS 裡沒有看得到的 list，但 COLOR 按鍵選單、回放 RAW 調整頁的 **`QSFooter`**、QS 編輯頁底下那排都是它。
3. 原廠讓「進到這格時一定會重畫」的共同招式是**離開時把變數設成 −1**（FPS `QS_EXCL21`、WB `QS_EXCL18`、ISO、C 端關 QS 時 `QS_QSMode = -1`）。
   0.0.17 壞掉（R3/R4：同值不觸發、合併）正是因為**少了這一招**。[離線＋R3/R4 實機]
4. **建議 H1**（§5；2026-11-28 probe2 量完 U1–U4 全部 [實機]，GUI_ENGINE_RULES R23–R26；做成 0.0.19test）：選項列畫在原廠 Footer 的 10 格（0.0.17 已上機畫得出字），版面（顯示幾格、格寬、框）用**我們的群組**，
   由**每格一個、離開就設 −1 的變數**的變化事件播（抄 FPS/WB 的 −1 與 ISO/WB 的共用格群組）；不加物件。
   靠的規則多數已 [實機]；還差 3 條，用**一個**探針建置量（§6）。

---

## 1. QS_CINE 每個原廠功能的底下那排（全部 32 個 CINE 功能）

QSMode（339 @+0xd430a）的 **Footer 群組**（@+0xd55f7，事件 @+0xd4356 → 動作 @+0xd437a，apply-frame `QS_QSMode`）在 t(id) 設：
Image 9148（@+0xd8fd2）顯示與否、10 格（9150..9159，父 9149 `layoutFlexBox` @+0xd924e）的圖與 collapse、以及**每個功能 holder 的顯示**（holder 只在自己的 id 可見）。[離線]；
「Footer 在每次換格都重播，也在我們的 id 上」= R7 [實機]（SS3693→SS3692）。

| UI | 功能 | holder（物件 @偏移） | 底下那排 | 格數 | 游標 | 反灰（FooterColor 影格） | 數量怎麼變 |
|---|---|---|---|---|---|---|---|
| 0 | 拍攝模式 | '0' 301 @+0xdffaf | holder 自己的 Image（P/A/S/M＋C1..C6） | — | Cursor10@CM_ShootingMode | ShootingModeFooterColor | 固定；C1..C6 名字是**字串變數** `MBM_C1Icon..`（drawImageLayout，字形圖） |
| 1 | 快門 | '1' 302 @+0xe29e9 | 自有：刻度圖（Speed／Angle 由 toggleVisible 選） | — | 自有 | 整排 Color | 值清單 list（不可見） |
| 2 | 光圈 | '2' 303 @+0xe77dd | 自有：刻度圖 Aperture | — | 自有 | 整排 Color | `changePropertyByControl` 改 controlValue min/max（範圍） |
| 3 | 曝光補償 | '3' 304 @+0xec5bf | 自有：刻度圖 | — | 自有 | ScaleColor | 固定 |
| 4 | ISO | '8' 309 @+0xed347 | **共用格＋Step1_3／Step1_1 群組**（@+0xd58a4／+0xd594a，影格＝`QS_SCROLL_ISOAnimeCtl`） | 10 窗 | **自有 Cursor 4806**（@+0xee684，`QS_SCROLL_ISOCursor`） | Gr_1_3_Hi／Gr_1_1_Hi（影格＝捲動位置） | **四種清單**：等值事件挑群組 interval（@+0xed607..+0xed733） |
| 8 | 測光 | '9' 310 | Footer 格 | 3 | Cursor3@CM_AEMeteringMode | — | 固定 |
| 15 | HDR | '17' 318 | Footer 格 | 2 | Cursor2 | Gray（整排） | 固定 |
| 17 | DC 裁切 | '11' 312 | Footer 格 | 3 | Cursor3 | Gray | 固定 |
| 20 | FORMAT | '19' 341 | Footer 格 | 2 | Cursor2 | Gray | 固定 |
| 21 | RES | '20' 343 | Footer 格 | 2（原廠）；uishare 改到 ≤8 | Cursor2 | Gray | 原廠固定；uishare 開機時依 sup 數改 |
| 22 | FPS | '21' 345 @+0xf9ecf | Footer 格 | 9 | Cursor9@MV_FrameRate | **Gray2_9／3_9／4_9／7_9／8_9**（預先做好的組合） | 固定 9 格；**能選的範圍**由 EXCLChk 10043 依 `QS_EXCL21` 改 max（@+0xfa8c1 起） |
| 23 | 音訊 | '22' 323 | Footer 格 | 2 | Cursor2 | Gray | 固定 |
| 24 | 音量增益 | '24_W91C1' 11188 @+0x10185a | 自有：音量表（171 個 drawRect）＋3 個 drawText（固定字串 1910） | — | 自有 | — | — |
| 25 | WB | '18' 319 @+0xf76e2 | **共用格＋WhiteBalance 群組**（@+0xd5a31，影格＝`QS_SCROLL_WBItemNoS`） | 10 窗／12 項 | Cursor10@`QS_SCROLL_WBCursor` | Gray | 固定 12 項、捲動；視窗由 **NBV 計算規則**算（§3.4） |
| 26 | 色溫 K | '26_W91C1' 11164 @+0x111f5b | 自有：轉輪（drawImageLayout SettingValue，ColorTemp 群組影格＝`CM_WBFIX_ColorTemp`） | — | 自有 | — | 單一值 |
| 27 | COLOR | '23' 324 @+0xfc044 | **自有的 10 格 flexBox**（Image 11609 @+0xfda49）＋ColorMode_image 群組（@+0xd5f51，影格＝`QS_SCROLL_ItemNoS`） | 10 窗／16 項 | Cursor10@`QS_SCROLL_Cursor` | 三套 interval（ColorMode／_EXCL1／_EXCL2） | 固定 16 項、捲動；三種灰法由 `Area` toggleVisible（@+0xfce94，select-value＝EXCL_ColorMode）挑 |
| 28 | 色彩效果 | '24' 11017 @+0xff524 | 共用格＋ColorMode 群組（@+0xd5ac2，影格＝CM_COLFIX_ColorMode） | — | Cursor10@QS_AnimeControl | — | 固定 |
| 29 | 色調 | '25' 326 | 自有：圖 | — | 自有 | FooterColor（自有） | 固定 |
| 31 | 陰影補正 | '27' 328 @+0x11339b | 共用格＋ColorShading 群組（@+0xd5b68，影格＝`QS_SCROLL_ItemNoS`） | 10 窗 | Cursor10@QS_SCROLL_Cursor | Gray／Gray1_10_1／Gray9_10 | 固定、捲動（NBV 規則，與 COLOR **共用** QS_SCROLL_ItemNoS／Cursor） |
| 32 | 對焦模式 | '28' 908 | Footer 格 | 2 | Cursor2 | Gray1_2_1／Gray1_2_2 | 固定 |
| 33 | 對焦框 | '29' 330 | Footer 格 | 3 | Cursor3 | Gray1_10_2／Gray2_10 | 固定 |
| 34 | 常時 AF | '30' 347 | Footer 格 | 2 | Cursor2 | — | 固定 |
| 35 | 臉／眼 | '35' 11231 | Footer 格 | 3 | Cursor3 | Gray | 固定 |
| 36 | 微距 | '31' 332 | Footer 格 | 2 | Cursor2 | Gray | 固定 |
| 37 | 峰值 | '32' 333 | Footer 格 | 9 | Cursor9 | Gray | 固定 |
| 38 | OS | '33' 334 | Footer 格 | 2 | Cursor2 | Gray | 固定 |
| 39 | ES | '34' 862 | Footer 格 | 2 | Cursor2 | Gray | 固定 |
| 44 | DVF | '44' 10992 | Footer 格 | 4 | Cursor4 | Gray | 固定 |
| 45 | 時間碼 | '35' 336 @+0x119b55 | 自有：數字圖（Hour/Minute/Second/Frame 各一群組，影格＝變數值） | — | 自有 | Color | — |
| 46 | 鎖定 | '36' 337 | 自有：drawText LockMessage（文字 key 由 Lock 群組依 CM_LockSetting 換） | — | — | — | — |
| 47 | LCD 亮度 | '37' 338 | 自有：drawRect 刻度 | — | 自有 | — | 單一值 |
| 48 | 耳機音量 | '48' 11455 @+0x11e080 | 自有：drawRect 刻度＋drawText | — | 自有 | — | 單一值 |

（表由 `qs_page_data.Model` 在每個 t(id) 取值產生；格數 = Footer 在 t(id) 沒 collapse 的格。[離線]）

共通的原廠形式 [離線]：
- **游標**：Cursor 9113（@+0xdfbf7，drawRect 92×74）＋ CursorN 群組（N = 2/3/4/5/7/9/10，clip 3..11 @+0xdfc8b..+0xdff57），
  每個 N 一組**預先算好、置中**的 x（例 Cursor3 = 374/466/558）。holder 進場事件（QS_QSMode == 自己 id，type 7）播 CursorN at 值變數＋Cursor ON；
  值變數變再播一次（R20 [離線]）。**原廠沒有 Cursor6／Cursor8**（沒有 6 或 8 格的功能；uishare 的 8 格借 Cursor7 改，`footer_n8`）。
- **置中**：flexBox（9149）把沒 collapse 的格並排置中（R9 [實機]）＋游標位置按 N 預先做好。
- **反灰**：FooterColor 群組（@+0xd5c4f）**20 個命名 interval**（White、Gray、Gray4_9…），每個是一種「哪幾格灰」的組合，由 holder 的等值事件挑。
  **原廠沒有「每格自己一個灰的變數」**，只有預先做好的組合。黃色：QS 底下那排原廠沒有。
- **文字**：Footer 10 格只有 drawImage（圖）。整頁只有 6 個 drawText（R14 筆記、QS_TILE_DRAWING §4c）。執行期文字只見於 C1..C6（drawImageLayout，字形表固定 R16）。
- **「進場一定重畫」**：FPS holder 離開（QS_QSMode < 22 @+0xfa1fa、> 22 @+0xfa2bc）時 `QS_EXCL21 ← -1`（@+0xfa226／+0xfa2e8）、進場（== 22 @+0xfa05d）時 `QS_EXCL21 ← EXCL_FrameRate`；
  WB 同形（`QS_EXCL18 ← -1` @+0xf79cf、FooterGuidChk value ← -1 @+0xf7998）；C 端 `UicGuiMenuQs__v21`（C0580548）關 QS 時寫 `QS_QSMode = -1`、清 `QS_SCROLL_ISOGrayType`
  （qs-touch/notes/QS_REPLACE_RESEARCH.md:190）。也就是：**原廠每次進場都讓變數從 −1 變成實值，保證 change 事件會發**。[離線]

## 2. holder 自己畫的那排（不經 Footer 10 格）

| 功能 | 畫法 | 執行期文字 | 能否當選項排 |
|---|---|---|---|
| 快門／光圈／曝光 | 一張刻度圖，群組影格＝值變數（ShutterSpeed、Aperture、ExposureCompensation） | 否 | 否（單值刻度） |
| ISO | 共用格 Step 群組＋自有 Cursor／Arrow／AnimeCtl（toggleVisible 依 `QS_SCROLL_ISOAnimeType` 選一個子物件，子物件的 controlValue 綁 `QS_SCROLL_ISOAnimeCtl`，controlValueEvent 播群組） | 否（圖） | 是（見 §3.2） |
| K 轉輪 | drawImageLayout `SettingValue`＋◀▶；ColorTemp 群組影格＝CM_WBFIX_ColorTemp（每個值一段固定字串） | 字串來自影格 key（預先做好） | 子 QS 的「◀ 值 ▶」可照抄 |
| TC | Hour/Minute/Second/Frame 四群組各播數字圖 | 否 | 否 |
| LCD／耳機 | drawRect 刻度；耳機另有固定字串 drawText | 否 | 否 |
| 音量增益 | 音量表 drawRect、三個固定字串 drawText；SelectCh 群組 86 對 | 否 | 否 |

## 3. 會變的選項排：每個原廠機制

### 3.1 A：Footer 依 id 固定版面（FPS、AE、FORMAT…）

- 位置：QSMode Footer 群組（@+0xd55f7）的格子 clip（9150/9151 cid 2、9152..9159 cid 3）在 t(id) 的 image／collapse；holder 事件播 CursorN、FooterColor。
- 數量：**每個 id 固定**；可選範圍另由 controlValue min/max 限（FPS EXCLChk）。
- 文字／圖／色：圖由影格 key；灰由 FooterColor 預製組合；無文字、無黃。
- 游標、置中：CursorN（預製）、flexBox。
- 我們照抄的代價：在 Footer 原有 clip 加 t(49..72) 的 key（**含 3..8 格的 cid 3 —— uishare `footer_label` 也改這 6 筆**）、在 10 格加 drawText（元件，不是物件）。
- 依賴規則：R7 [實機]、R9 [實機]、R13 [實機]、在原廠格子加 drawText 畫得出 [實機 SS3687]。
- 缺點：**數量執行期不能變**（只能「每 id 最多 m 格、其餘空白」）；格寬每 id 固定。= `FOOTER_FIXED_LAYOUT.md`（C）。

### 3.2 B：ISO 形式——共用格子上的版面群組＋等值事件挑清單＋影格＝捲動位置

- 位置：holder '8' 309；Step1_3（@+0xd58a4，interval Full 0..1133、HiExp 1266..2000）、Step1_1（@+0xd594a）是 **QSMode 擁有、配對 9148＋10 格**的群組；
  holder 事件 lid 24..27（@+0xed607..）在 `QS_SCROLL_ISOAnime == 1..4` 時播對應 interval，影格 = `QS_SCROLL_ISOAnimeCtl`。
- 誰寫變數：**韌體 C**（`out/decomp/full/blk_c05.c:94876` 讀、`:95095` 寫 `QS_SCROLL_ISOAnimeCtl`，同函式寫 `QS_SCROLL_ISOCursor`、`QS_SCROLL_Arrow`，
  都經 `FUN_c054dd38()` vt+0x2C）；`QS_SCROLL_ISOAnime` 由 NBV 規則從 `QS_SCROLL_ISOAnimeType` 算（§3.4）。[離線]
- 數量：4 種預製清單；捲動 = 影格（每 33 一格，Full 35 個位置）。游標：holder 自有 Cursor 4806 的 CursorFrame（92 px 間距 10 位置）。
- 文字／色：圖；灰 = FooterColor 的 Gr_1_3_Hi／Gr_1_1_Hi（影格＝捲動位置，也就是「每個捲動位置一種灰組合」）。
- 照抄代價：整套照抄要加物件（Cursor、Arrow、AnimeCtl 與 8 個子物件）；只抄「共用格上的版面群組」則不加物件。
- 依賴：群組由 holder（QSMode 的子物件）的事件播、要蓋過同一次換格的 Footer 重播——**原廠 ISO 底下那排每天畫得出來 [日常]**，
  但是靠「事件先後」還是靠「變數在下一輪才變」，資料看不出來 [推論]。vt+0x2C 寫入會不會合併、同值觸不觸發：**沒量**。

### 3.3 C：WB／COLOR／陰影補正——視窗群組＋頁面寫「目前值」＋NBV 算視窗

- WB：'18' 319；子物件 '0' 10637 進場時 `QS_SCROLL_WBCurrent ← CM_WhiteBalance`（@+0xf7d47，頁面寫）；Area 1040（@+0xf87ff）在 QS_QSMode == 25 與
  CM_WhiteBalance 變時播 WhiteBalance（@+0xd5a31，影格 `QS_SCROLL_WBItemNoS`）與 Cursor10（影格 `QS_SCROLL_WBCursor`）。[離線]
- 視窗起點、游標、箭頭**不是頁面也不是 C 算的**，是 NBV 計算規則：`QS_SCROLL_WBCurrent` 變 → 算 `WBItemNoS／WBItemNoE／WBArrow／WBCursor`（§3.4）。[離線]
- COLOR：holder 自己有 10 格 flexBox（Image 11609）＋三個 `Area` 子物件（toggleVisible 依 EXCL_ColorMode 選）各播一種灰法的 interval；
  Check 10853 有「12→13 跳 14」這種**跳過某格**的事件（@+0xfcc2c 起）。陰影補正與 COLOR **共用** `QS_SCROLL_ItemNoS／Cursor`（跨功能共用變數的原廠先例）。
- 數量：每個功能固定項數（WB 12、COLOR 16、陰影 12），10 窗捲動。文字：圖。灰：預製 interval。
- 照抄代價：共用格群組不加物件；COLOR 那種自有 flexBox 要加物件。NBV 規則要加的話是**另一個資源**（不是頁面），見 §3.4。
- 依賴：同 3.2 的「群組蓋過 Footer」[日常]；NBV 規則何時算、會不會在同一輪看到頁面剛寫的 Current：**沒量**。

### 3.4 新發現：NBV——韌體的 app 變數表與計算規則 [離線]

- `0xC2D8CF40` 有一個 `NBV\0` 容器（v1.0）：tag 1 = 字串池 315,356 B（變數名與 **Lua 程式碼**），tag 0x60001 @0xC2DD9F28 = 2198 個變數 {名, 型別, 初值}（12 B）
  ＋ **877 條計算規則 {觸發變數, 目標變數, 條件(Lua), 算式(Lua)}**（16 B）。`tools/nbv_dump.py` 讀。
- 例：`QS_SCROLL_WBCurrent → QS_SCROLL_WBCursor = curr - indxs`；`QS_SCROLL_ISOAnimeType → QS_SCROLL_ISOAnime`（條件 `QS_QSMode:v() == 4 and …`）。
- **500 條是文字規則**（`string.format(...)`）：原廠在資料裡把整數算成字串變數，給 drawText 顯示（例 `CM_ISOSensitivity → CM_ISOSensitivityText`、`CM_ShutterSpeed → CM_ShutterSpeedText`）。
  ＝「執行期文字」的原廠形式是**字串變數＋drawText**（807 個 `text` 綁定散在各頁），只是原廠的字串由 NBV 算、我們的由 C 貼（R1 POST_STR [實機]）。
- 對我們：C 已能算任何東西，NBV 不是必要；而且它是開機載入的資源（註冊函式 C05DB308 只登記純變數，research/ui/MAINB2_ROW_EXTENSION.md），執行期加規則**沒有已知入口**。
  規則的觸發語意（只在觸發變數變時算？條件何時求值？）**沒量**。

### 3.5 D：`list` 元件（CSV 決定列數）——QS 外面才有看得到的

| 在哪 | 物件 @偏移 | CSV（`nbr_stock.py show`） | 每列能帶什麼 |
|---|---|---|---|
| COLOR 按鍵選單（橫排） | ColorButtonMenu List 14 @+0x4388，list 記錄 @+0x43ec，model clip @+0x46a0（3 份 CSV 依影格換） | `ListColorButtonMenu.cvm` @0xC0D566EC：NO,IMAGE,**enable**,Left,Right,FocusOn | IMAGE→圖；**enable→ListIcon `do-modulate-color`（每列灰）**；Left/Right/FocusOn→按鍵動作的 layout-item-index（每列導航） |
| 回放 RAW 調整頁的 **`QSFooter`**（橫排） | R2_1_02 QSFooter 83 @+0x2b03、List 9635 @+0x318b，記錄 @+0x31ef，model clip @+0x3308（5 份 CSV＋max-value） | `R2_1_02_Footer.cvm` @0xC0F922AC：NO,IMAGE,POPUP,**EX1**,Left,Right,FocusOn | IMAGE、EX1→select-value（每列兩種圖選一）；另有 `drawScrollbar`（'blind' 4457）與左右箭頭 |
| QS 編輯頁底下那排（橫排，35 項） | Y2_3C List 14 @+0xc0151，記錄 @+0xc01b5，model clip @+0xc025e | `Y2_3_CINE.cvm`：NO,ID,IMAGE,KEY,memo | IMAGE→ListIcon；**KEY→ListText.text**、ID→ListId（**兩個 drawText**） |

- 數量：CSV 列數＋controlValue max（clip 可換）。捲動：`scrollEvent`、`drawScrollbar`（語意沒讀）。
- 游標：**焦點**——ListItem 的 focusEvent 把自己的 drawRect border 打開（ColorButtonMenu ListItem 15 @+0x47d2、Y2_3C ListItem 15 @+0xc0669）；選哪一列 = `controlFocus layout-item-index`。
- [實機]：編輯頁的列由我們經共用取檔處理器 C05E5BEC 加、文字照 KEY 畫（10-29 起）；列數由 CSV 決定、橫向捲動每天在用。
- 問題：QS 頁的焦點在 8 格上（轉盤改值、焦點不動）；list 的選取與捲動是**焦點驅動**——QS 裡要「不搶焦點、由變數選列與捲動」沒有原廠先例 [推論]。
  頁面開著時換 model／CSV 會不會重建列（L1）、列少時置中（L2）、黃色（L3 只見灰）、上限（L4）**都沒量**。QS_CINE 要加 List＋ListItem＋2..3 個子物件（約 5 物件）。

### 3.6 E：設定頁 CSV 列與 popup（MenuItem_Select*）

- 直排；popup 依選項數有三種頁（`MenuItem_Select_4_and_Under`、`MenuItem_Select`、`MenuItem_Select_10_and_Over`）。
  **是頁面作者在做頁時挑的**：例 B2_2 頁裡直接放一份 `MenuItem_Select_4`（OBJ 4260 @+0x1e04d），不是執行期依數量換 [離線]。
- 每列灰＋「無法選擇」對話框 = CSV `Enabled,Enabled2`（fp-native-ui §3a [實機]）。
- 與 QS 底下那排無關（不同頁、直排、要焦點）；只當「每列灰由資料給」的先例。

### 3.7 其他「位置在執行期算」的原廠形式

- QS 頁尾 `Option`（8512 @+0x11f365）：`submenu_width` 變 → `changePropertyByControl … position X formula='1024 - 43 - value - 55'`（@+0x11f604）。
  原廠**有用公式在執行期擺位置**（不是只有預製影格）[離線]。我們目前不需要（flexBox 已置中）。
- LV_*、Playback：大量 toggleVisible／flexBox／drawText（例 Playback 99 個 drawText、9 個 flexBox），**沒讀機制**。

### 3.8 我們自己的兩版（對照）

- **0.0.15test**：自己加 168 個物件畫選項列。[實機] 能用；違反「不加物件」。
- **0.0.17test**：0.0.15 的字搬進原廠 10 格（drawText 元件）＋我們的 Width／Count／Position／Size 群組，由**單一** QSC_FW／FK／FB 的變化事件播。
  [實機] SS3687／3688 第一次進 RECIPE 畫得出、框跟轉盤；SS3689 換到 FPS 全空：Footer 在換格時把格子收起，我們的值跟上一格相同 → 不觸發（R4），
  哨兵 99 被合併（R3）。**少的就是原廠的「離開設 −1」。**

## 4. 比較表

要求：①數量執行期變（0..15，最多顯示 7、捲動）②執行期文字 ③兩行 ④白／灰／黃 ⑤框跟轉盤 ⑥像原廠置中 ⑦不壞原廠格 ⑧不加物件 ⑨用到的規則都 [實機]；⑩與 uishare 3..8 格的關係。

| 候選 | ① | ② | ③ | ④ | ⑤ | ⑥ | ⑦ | ⑧ | ⑨ | ⑩ |
|---|---|---|---|---|---|---|---|---|---|---|
| A 原廠一般形式（Footer 依 id 固定；FOOTER_FIXED_LAYOUT） | ✗ 每 id 固定 | ○ 加 drawText | ○ | ○（drawText 色 R14） | ○ | △ 少於 m 時偏 | ○ | ○ | 多數 ○ | ✗ 要改 3..8 的 Footer clip（同一筆） |
| B 整套照抄 ISO | ○ 預製幾種 | ✗ 原廠是圖；要加 drawText | ○ | △ 灰是預製組合 | ○ 自有游標 | ○ | ○ | ✗ 加游標／箭頭／AnimeCtl | ✗ vt+0x2C 語意、蓋過 Footer 的先後沒量 | ○ 只配對、不改 |
| C 照抄 WB/COLOR 視窗 | ✗ 項數固定，只捲動 | ✗ 同 B | ○ | △ | ○ | ○ | ○ | ○（不抄 COLOR 的自有 flexBox 時） | ✗ NBV 不能加；先後沒量 | ○ |
| D list 讀 CSV（放進 QS） | ○ 真的由資料 | ○ KEY 欄 | ○ 兩個 text 欄 | △ 灰有（enable）；黃沒見過 | ✗ 焦點驅動，QS 焦點在格子 | ？ L2 沒量 | ○ | ✗ 約 5 物件 | ✗ L1..L4、無焦點選取都沒量 | ○ 不碰 Footer |
| E 設定頁 popup | — 不同頁 | | | | | | | | | |
| 0.0.15 自己的物件 | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ✗ 168 物件 | ○ [實機] | ○ |
| 0.0.17 單一變數的變化事件 | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ✗ 壞在 R3/R4 | ○ 不改 3..8 |
| 0.0.18 我們的 QS_QSMode 事件重播 | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ✗ mask-0 與我們的範圍事件誰先，沒量 | ○ |
| **H1 建議**（§5：B/C 的共用格群組＋FPS/WB 的 −1 重設＋0.0.17 的字） | ○ | ○ | ○ | ○ | ○ | ○ | ○（§5 的還原） | ○ | 差 U1..U3（一個探針） | ○ 不改 3..8 的 Footer clip |
| H2 A＋H1（Footer 放最大版面、H1 改數量） | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | 同 H1 | ✗ 同 A |
| H3 D＋原廠游標（list 放進 QS 底下、框用 Cursor 9113） | ○ | ○ | ○ | △ | △ 捲動仍要焦點 | ？ | ？ | ✗ | ✗ 更多沒量 | ○ |
| H4 用 id 編版面（每種格數一個 id，Footer 照原廠播） | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ 只靠 R7 | ✗；另外每個 id 都要標題／值／按鍵的整套影格，id 數 × 版面數爆量 → 不建議 |

（○ 符合；△ 部分；✗ 不符；？ 不知道）

## 5. 建議：H1

**照抄的原廠部分**
1. 格子與置中：原廠 Footer 的 10 格（9148 > 9149 flexBox > 9150..9159）、Cursor 9113。（A/B/C 共用，R9 [實機]）
2. 版面：**QSMode 擁有、配對 9148／格子／9113 的群組，影格由變數挑**（= ISO 的 Step1_3、WB 的 WhiteBalance 的形式）：
   0.0.17 的 Count（collapse）、Width（objectBase size＋drawImage rect）、Position／Size（9113）四組，影格同 0.0.17（SS3687/3688 [實機]）。
3. **保證每次進場都觸發**（= FPS `QS_EXCL21`／WB `QS_EXCL18` 的「離開設 −1」＋ C 端關 QS 時清變數）：
   - 變數**每格一份**（格 k = 1..8：`QSC_FK<k>`、`QSC_FW<k>`、`QSC_FB<k>`，或把 FK/FW 合成一個版面影格）。原廠也是**每個功能自己一份**（QS_EXCL21、QS_EXCL18…）。
   - 焦點 hook（已有，R6）在換格時：**離開的格**貼 −1、**進入的格**貼實值。兩個是不同變數，同一輪不會互相合併（R3 只合併同一變數）。
     進入的格上次離開時已是 −1 → 實值一定不同 → change 事件一定發（R4 [實機]）。
   - 關 QS（版面載入 hook 看到不是 QS）時把 8 格都貼 −1；下次開 QS 的第一次貼值在另一輪 → 會發。
   - 事件：QSMode 上每格每變數一個**範圍**事件（0..31，排除 −1；R13 [實機]），動作 = 播對應群組、影格 = 該變數。
4. 文字：0.0.17 的角色 drawText（加在 10 格裡的元件，顏色固定在角色上：白／灰／黃；兩行 = 兩個角色）綁 `QSC_<角色><格>` 字串（R1/R14/R15/R17 [實機]）。
   **Footer 不碰 drawText**（Footer 配對只有 9148 cid 5 的 is-visible、格子 cid 2/3 的 image／collapse／color、holder 的 is-visible、
   holder '24' 底下 325／11127 的事件 type；[離線] @+0xd55f7，逐對列過屬性名），
   所以字和字色不必重播，同值不觸發也沒關係（值相同 = 畫面本來就對）。
5. 回原廠格的還原：Footer 不設格子的 size、不碰 9113 的大小 [離線]，所以要我們自己還原——QSMode 上一個 **QS_QSMode 範圍 0..48** 的事件播 Width／Size 的「原廠」影格
   （= 每格 Icon02 的原廠 0..48 範圍事件同形）。這兩個屬性 Footer 不碰，先後無關。
6. 捲動（>7 項）：C 換字、換 FB（框位置）；每次都是新值或新字 → 照常觸發。

**為什麼不是別的**
- A 數量不能變、而且要改 uishare 也改的 3..8 格 Footer clip。
- B 整套抄要加物件；C 數量固定。H1 只抄它們「共用格上的版面群組」那一半。
- D 選取與捲動靠焦點，QS 的焦點在 8 格上；未量的太多。
- 0.0.18 靠「我們的 QS_QSMode 事件排在 Footer 之後」——mask-0 事件走的路不同（R21），沒辦法用 R5 推。H1 只用 change 事件，
  而「我們貼的值的事件在換格事件之後」是 R6 [實機]。

**加了什麼**：物件 0。元件：10 格 × 角色 drawText（0.0.17 已有）。記錄：四個群組（0.0.17 已有）、24 個變數的範圍事件（8 格 × 3）、
1 個 0..48 還原事件、名字表 +24 個私有變數名。**原廠記錄的修改**：只在 QSMode 加群組／事件、在格子／9113 加我們的 clip；**不改 Footer 群組、不改 3..8 的 cid 3、不改 Cursor7**。

**與 uishare qs_recipe（res-custom／OG）**：它改格子 3..8 的 Footer clip cid 3（`footer_label`）、Cursor 9113 cid 7 與 QSMode 的 Cursor7 群組（`footer_n8`）、RES holder 343 的動作與 controlValue（`fpSup/uishare/ui/qs_recipe.json`）。
H1 用新的 clip id 與新的群組，不碰這些記錄 [離線]。共用的只有頁面標頭 0x10002（兩層都會改計數）——兩層的配置標頭怎麼合併，這次**沒查** [推論：qs_layer 已在處理同類問題]。

**H1 依賴的規則**

| 規則 | 狀態 |
|---|---|
| R1 貼值排隊、R3 同輪合併、R4 同值不觸發 | [實機] |
| R6 hook 的貼值在換格事件之後處理 | [實機] |
| R7 Footer 每次換格重播（我們的 id 也是） | [實機] |
| R9 flexBox 依 collapse／size 重排置中 | [實機] |
| R11/R12/R13（local 編號、子樹、範圍事件＋apply-frame） | [實機] |
| R14 drawText 顏色、在原廠格子裡加 drawText 畫得出 | [實機]（SS3670–3672、SS3687） |
| **U1** 我們貼的值的 change 事件，其群組在**同一次換格的 Footer 重播之後**套用 | **[實機]** R24：probe2 SS3694–3698 |
| **U2** 離開貼 −1、進入貼實值（不同輪）→ 進入時一定觸發；含「我們的格 → 原廠格 → 我們的格」 | **[實機]** R23：probe2 ring 1/1、8/8、3/3 |
| **U3** 關 QS 時貼的 −1 會留到下次開 QS（頁面不在時變數照常更新），開 QS 的第一次貼值會觸發 | **[實機]** R25：probe2 P8c 1/1、SS3699 |
| U4 我們在 QSMode 加的 **0..48** 範圍事件在換到原廠格時會發 | **[實機]** R26：probe2 P8d 3/3 |
| U5 子 QS 開關（8 格 id 一起換）時，per-tile 變數的 −1／實值在不同輪 | [推論] |
| U6 vt+0x2C setter（原廠 ISO 的 C 端用）的合併與同值語意 | 沒量；H1 **不用**它 |

## 6. 要量的（最小探針；一個測試建置 `qsprobe-engine` probe2，不上產品，不寫設定、不送 S1/S2、不 menu save）

手法同 probe1：探針事件只做 `controlAppVariable QSC_Key ← 代碼`，qc_key 把（代碼、序號）寫進 RAM 環；Bei 手按，我只 `mem get` 讀環與截圖。

| 探針 | 做法 | 預期（各假設） |
|---|---|---|
| **P8a（U2）** | 格 A、B 是我們的；hook 離開貼 `QSP_T<k> = -1`、進入貼 5；事件「`QSP_T<k>` 範圍 0..31 → 代碼 40+k」。Bei：A→B→A→B（各 3 次），再 A→原廠格→A | 每次進入正好 1 筆 40+k：U2 成立／有時 0 筆：−1 沒生效或被合併（H1 不成立，改用 0.0.17 的 parity：每次貼的值交替 m / m+16，只靠 R3/R4/R6） |
| **P8b（U1）** | 同一個 40+k 事件另播一個測試群組：格 1 不收起、圖 `set_common_1` | 每次進入截圖格 1 都看得到：我們的在 Footer 之後（U1）／看不到：之前（H1 的版面要改放進 Footer，退回 A/H2） |
| **P8c（U3）** | 在 A 上關 QS（版面載入 hook 貼 −1）→ 重開 QS（焦點在 A） | 重開後 1 筆 40+A、格 1 看得到：U3 成立／0 筆：要改在開 QS 時另一輪貼 |
| **P8d（U4）** | QSMode 加「QS_QSMode 範圍 0..48 → 代碼 50」 | 從我們的格到原廠格每次 1 筆 50；原廠格之間移動也各 1 筆 |

建置（2026-11-28，離線，沒上機）：`projects/qs-probe-engine` 的 `QS-Share_v0.0.15probe2`（變數 QSC_T1..8、P8b 的圖是 `set_wb_01`「AWB」、解讀 `tools/probe_ring.py`、測試 `test_probe.py` 9 個＋突變 9/9；probe1 原始碼存 `validation/20261128-probe1/source/`）。
**結果（2026-11-28 上機）**：P8a 1/1、8/8、3/3；P8b SS3694–3699（QR 有 AWB、FPS 夾在選項間、K 沒有）；P8c 1/1；P8d 3/3 → U1–U4 [實機]（R23–R26）。
四個合在同一個建置、一次上機（約 8 次換格、4 張截圖、讀 2 次環）。U5（子 QS）等 P8 過了再用產品建置驗；U6 H1 不用，不量。
**若選 D（list）**要另外量 L1..L4 與「不搶焦點時 list 的選列與捲動」——這次不建議，不列探針細節。

## 7. 給 skill 與規則表的新事實（已寫進 fp-native-ui §5b）

- NBV（0xC2D8CF40）：877 條「觸發→目標」Lua 計算規則，500 條產生字串；WB／COLOR／陰影的捲動視窗與 ISO 的清單選擇是它算的 [離線]。
- 原廠「進場一定重畫」= 離開時設 −1（FPS/WB holder、C 端關 QS）[離線]。
- list 的 CSV 欄可以驅動每列灰（ColorButtonMenu `enable` → `do-modulate-color`）與每列導航（Left/Right/FocusOn）[離線]——L3 的「灰」部分有原廠先例，黃色仍沒有。
- 原廠有一個叫 `QSFooter` 的 list 選項排（R2_1_02 回放 RAW 調整頁）[離線]。

---

## 給 Bei 的白話摘要

1. 以前選 ISO，是因為 QS 裡只有 ISO 的「選項數會變、而且會捲動」，其他功能底下那排的格數都是寫死的。
2. 這次把 QS 32 個功能、還有 QS 外面的按鍵選單、回放頁、QS 設定頁、設定 popup 都翻過一遍，原廠做法其實分三類：
   每個功能固定幾格；在共用格子上換一組事先排好的樣子（ISO、白平衡、COLOR）；用清單讀表格（按鍵選單、QS 設定頁底下那排）。
3. 原廠要讓「游標一移進來就一定重畫」，都用同一招：離開時把那個數字設成 −1，下次進來它一定「變了」，畫面就會重畫。
4. 0.0.17 壞掉（換到 FPS 底下全空），正好就是少了這一招。
5. 建議的做法：字照 0.0.17 畫在原廠底下那 10 格（相機上已經畫得出來）；顯示幾格、格寬、框的位置，照 ISO／白平衡的做法用我們的群組換；
   觸發照 FPS／白平衡的「離開設 −1」，每一格自己一個數字。
6. 不加任何物件、不動 res-custom／OG 也在改的那幾筆原廠資料。
7. 清單讀表格那條路也能做，但 QS 裡游標停在上面 8 格、清單要搶游標才能選和捲動，原廠沒有先例，要量的太多，先不走。
8. 還沒在相機上直接量過的有三件：設 −1 再設回會不會每次都重畫、我們的畫面會不會被原廠蓋掉、關掉 QS 再開會不會重畫。
   一個測試卡、你手按大約 8 次換格、4 張截圖就能量完。
9. 如果第一件不成立，退路是「每次貼的數字交替換一個等價的值」；這是我們自己想的，不是原廠做法，要你點頭才用。
10. 這次沒看的：STILL 模式的 QS、即時畫面與回放的資訊列、軟鍵盤、其他按鍵選單；所以不是「全部」。

| 做法 | 選項數可變 | 自己算的字 | 灰／黃 | 框跟轉盤 | 不加物件 | 相機上量過 | 要動 res-custom 也改的資料 |
|---|---|---|---|---|---|---|---|
| 每功能固定幾格（原廠一般） | 不行 | 可以 | 可以 | 可以 | 是 | 大多量過 | 要 |
| 整套照抄 ISO | 幾種固定樣子 | 要另加字 | 灰只能預製 | 可以 | 否 | 沒有 | 不用 |
| 照抄白平衡／COLOR 捲動 | 不行（只捲動） | 要另加字 | 灰只能預製 | 可以 | 是 | 沒有 | 不用 |
| 清單讀表格 | 可以 | 可以 | 灰可以、黃沒見過 | 要搶游標 | 否（約 5 個） | 大多沒有 | 不用 |
| 0.0.15 自己的物件 | 可以 | 可以 | 可以 | 可以 | 否（168 個） | 量過、能用 | 不用 |
| 0.0.17 | 可以 | 可以 | 可以 | 可以 | 是 | 量過、會壞 | 不用 |
| **建議：共用格群組＋離開設 −1** | 可以 | 可以 | 可以 | 可以 | 是 | 還差 3 件（一次探針） | 不用 |
