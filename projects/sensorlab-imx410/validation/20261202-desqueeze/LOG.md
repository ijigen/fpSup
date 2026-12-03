# Sensor Lab 0.1.3test：DESQUEEZE（2026-12-02，離線＋EmuFP，沒上機）

Bei 12-01／12-02：
- 「替 SensorLab 再做一個 QS 功能……off 不還原、auto 還原成 sensor 裁切比例、custom（AEL 進入）調長寬比」。
- 「Custom 邏輯跟其他 QS 相同，選項不列 CUSTOM」「預設只列 OFF AUTO，AEL 進入後調 寬 比 高」「以整數為主」。
- 「取代K」「先只改LCD」。

## 做了什麼
| 地方 | 改動 |
|---|---|
| `qs/slqs.c` | 新功能 F_DSQ（`DESQUEEZE`，名稱鍵 `DSQ`，文字標題）。值 OFF／AUTO／CUSTOM；小字是形狀（`16:9`、`1.75:1`）；選項列只有 OFF／AUTO（AUTO 下面寫形狀）；轉盤 OFF↔AUTO，CUSTOM 轉一下回 AUTO。AEL＝子 QS（DESQUEEZE、WIDTH、HEIGHT），整數 1..99，前 ±1／後 ±10，第一步從 AUTO 的整數比例起算。規則全照 `preview/dcres.html`（intRatio／ratioText：常見比例 1 % 內，否則 H ≤ 10 最近的整數比）。 |
| 紀錄 | SLQ2 v3（+3 字：模式、W、H）；v2 紀錄照讀，DESQUEEZE＝OFF。`build_slqs.py --settings-from` 收 v2／v3。 |
| `apply/` | `struct ap_sel` +`dsq, dsq_w, dsq_h`（AP_ABI 4）。commit 在 `apc_build` 之後呼叫 `apc_desqueeze`，只換 LV 的框（box／aspect／det）：AUTO＝raster × DNG DefaultScale（沒有 tag 就是 raster），RATIO＝W:H。界限 1:3..5:1：**沒有量測依據**（不讓框寬低於 360 px、高低於 324 px；OFF 下產品配方最寬已有 4.49:1、最窄 1:1）。 |
| 不變 | DNG 的 DefaultScale、FrameRate、BlackLevel，錄影資料，回放。改 DESQUEEZE＝一次 commit（和其他 QS 改值一樣會重啟 LV）。 |
| 網頁 | AEL 進 DESQUEEZE 子 QS 的焦點改成第 1 格（和 DC／RES 一樣，相機的子 QS 就是這樣）。 |

## 驗證
- 離線：`tools/test.py fast`；`test_slqs` 88＋新的：Preview 24、25（相機 C 對網頁逐步比對，含不常見形狀 1.39:1／1.37:1／1.75:1、整數種子 7:5／11:8／7:4、HEIGHT 停在 1、關掉重開）、Record 2（v3 保存、v2 照讀＝OFF、轉盤送到 apply）；`test_apply.DesqueezeTests` 2（六個 DC 預設 × RES 清單的配方：OFF＝原框、AUTO＝raster×DefaultScale、21:9、界限、DNG 欄位不變）；`node --test preview/test_client.js`。
- 變異：`test_slqs.py --mutate dsq:` 9/9 抓到（1 % 規則與 H ≤ 10 兩個第一輪漏網，補序列 25／26 後抓到）；apply 2/2（AUTO 不換框、拿掉 1:3 界限，`DesqueezeTests`，已列入 test_apply 變異表）。
  第一輪「9/9」是假的：全部被同一個本來就失敗的測試（寫死 AP_ABI 3）抓到 → `mutate()` 現在先跑一次沒變異的全套，不綠就停（教訓變成工具檢查）。
- EmuFP（`emu/`，Bei 的設定與記錄，QS-Share 0.1.6test 的記錄只把第 7 格（原廠 K，id 50）換成 DSQ）：
  - `walk-main`、`walk-isolate`：第 7 格顯示 DESQUEEZE OFF；選項列 OFF／AUTO（AUTO 下 3:2）；AUTO 小字 3:2；AEL → 子 QS（DESQUEEZE、WIDTH 3、HEIGHT 2）；改 WIDTH／HEIGHT → CUSTOM、小字 W:H；回來、關、重開都保留；重開機後從紀錄讀回（11:2）。
  - 模擬器轉盤：`FDIAL+`／`RDIAL+` 都是我們的 −，前轉盤一按跳 2～3 階（EmuFP 一按 4 個邊緣），後轉盤 ±10 正確。方向與階數**沒和相機校正**。
  - LV 換框：模擬器用 `--emu-no-lv` 建置（F4），**LCD 上的框沒有驗**。

## 發現：QS-Share 0.1.6test 子 QS 改值後回來有標題殘影（原本就有，不是 DESQUEEZE 造成）
- `walk-dc-change`：DC 子 QS 裡改 WIDTH，回來後 DC 疊在 FORMAT、WIDTH 疊在 DC 圖示、RATIO 疊在 FPS（兩次都有）。
- `walk-isolate`：子 QS 沒改值就回來＝乾淨（A、B）；改了值＝殘影（D）。12-01 的 `subqs_return` 情境只移動不改值，所以沒抓到。
- `walk-frames`：改值時只有變了的格子 `QSC_F<k>` 1→2；回來時每格再翻一次 → 那幾格落在影格 1，殘影正好就在這幾格。值和小字是對的（DNG、12bit），只有標題那段沒清掉。
- 「重畫範圍沒包含舊字」**已排除** [模擬器 `emu/walk-rects`]：回來那一輪 UIC 三筆紀錄（0xC37B7060 起，+8 x、+0xC y、+0x10 w、+0x14 h）
  聯集＝x 0..1024、y 76..681，第 1 格標題區在裡面——那塊有重畫，畫出來的標題物件還是舊字。
  `emu/walk-rects-ab`：乾淨回來（A）那一輪聯集 y 76..609，也包含標題區 → 兩邊都有重畫；差別在標題物件畫的字串。
  A 回來時第 1 格切到影格 2（緩衝 1，上次就是 FORMAT 的空白標題）；D 回來時切到影格 1（緩衝 0，上次套用時是子 QS 的 "DESQUEEZE"，這次寫成空白）。
  推論（未驗）：標題 drawText 換成同一個緩衝、內容改成單一空白時沒有重新取字串。
- 成因未查完：值（Digits）與小字同一個緩衝、同一個影格事件都對，只有標題（成員 drawText 2）留舊字。下一步：讀那一格標題 drawText
  實際持有的字串指標／內容（回來前後），對照 `qs_page_data.py` 標題的影格 key，再修 QS-Share（新版號）。

## 疊字追查（12-02 下午，QS-Share 0.1.6test，全部 EmuFP；成因未解）
- 情境 `projects/emufp-lab/scenarios/subqs_change_return.json`：DESQUEEZE 子 QS 改 WIDTH→回來、DC 子 QS 改 WIDTH→回來、關掉重開。
  每次跑之前卡要還原（Sensor Lab／QS-Share 的紀錄會被改）：`private/fixtures-dsq/` 的 Sensor Lab BIN＋待測 QS-Share BIN 組一張新卡。
  **0.1.6test 跑這個情境會失敗**（`dsq-back` 第 1、2 格疊字；`dc-back` 同樣）。還沒有基準（沒有一版是對的）。
- `emu/emu_txt.py`（struct st：`txt`／`t_sel`／`posts`，位移 `qs-container/tools/st_offsets.py`）：回來時第 1 格 `QSC_F1`＝1、緩衝 0＝主 QS 的字（標題 `' '`、值 DNG），
  畫面卻是 DESQUEEZE／CUSTOM——不只標題，值也是舊的；小字對。**我們的緩衝與影格都對，畫的不是它們。**
- 記憶體 dump（`memsave` 0xC0000000..0xC8000000，回來前後）：回來那一刻 UIC 在堆上新配了 "DESQUEEZE"×2、"CUSTOM"×2（0xC6D97508..）——
  引擎在回來時**重新取了子 QS 的字**（影格 2 的內容或它自己的舊副本），而不是我們剛寫的影格 1。
- 試過的修法（都只在模擬器，皆失敗；版號 0.1.7test 作廢）：
  | 試法 | 結果 |
  |---|---|
  | 標題空白改 `""`／兩個空白 | 一樣疊字 → 不是「空白」 |
  | 關閉後借 retry 事件下一輪再翻一次（開、關都做＝0.1.7test） | 更糟：子 QS 裡改值也不更新、回來多格空白 |
  | 只在關閉後再翻 | walk5 乾淨一次，情境裡仍疊字＋DC 子 QS 整個舊內容 → 看時序，不可靠 |
  | 關閉時先寫字翻影格、再送 id | 一樣疊字 |
  | 先寫字、兩個緩衝都放新字、再送 id | 更糟：全部格子顯示子 QS 的字 → 畫面不是從緩衝當下內容來 |
- 推論（未驗）：id 改變的那一輪，引擎用它自己保存的「某個影格上次播放時取的字」重播群組，同一輪我們的影格事件不生效。
  要修得逆向 UIC 在一個 GUI cycle 內處理「id 改變的重播」與 appVariableChangeEvent 的順序／字串快取（相關：R28、R29、P9）。
- 工具：`test_qs_page.mutate()` 也加了「沒變異的全套先要綠」（同 test_slqs）。

## 舊版也一樣（12-02 晚，Bei：「DC RES RECIPE 不都有子QS嗎？」）
- `emu/subqs_dc_change_return.json`（只走 DC 子 QS：改 WIDTH→AEL 回來→關→重開），卡是 `cards/bei-014`（QS-Share 0.0.14test＋Sensor Lab 0.0.19test）、`bei-v114`（0.1.4＋0.0.19）、`bei-v116`（0.1.6＋0.1.2）的複本。
  **三版在模擬器回來都疊字**（FORMAT／DC、WIDTH 疊在 DC 圖示、RATIO／FPS），關掉重開都乾淨：`emu/ver/sheet-0014-0104-0106.png`（列＝版本，欄＝子 QS、改值、回來、重開）。
- 相機上：11-30 只做了「進 DC 子 QS 再回來」（沒改值，乾淨）；Bei 這幾版在相機上用過子 QS 改值（Sensor Lab 記錄有改過），沒回報疊字。
- ~~所以這很可能只在模擬器~~ **錯**：Bei 12-02 回「你這樣說還真的會」——**相機上也有**，只是之前沒注意到／沒回報。所以是真的 bug，至少從 0.0.14test 就有。
- 教訓（仍成立）：模擬器量到的 UI 問題，先拿相機上用過的舊版跑同一情境，並直接問 Bei 相機上有沒有；不要自己推「只在模擬器」。

## 成因（12-02 晚，EmuFP + GDB 斷點量到）→ QS-Share 0.1.8test
- 工具：QEMU 執行中用 HMP `gdbserver unix:/tmp/...` 開 GDB stub，`projects/emufp-lab/tools/rsp.py`（最小 RSP 用戶端）。
  **觀察點（Z2/Z3）一觸發這個 QEMU 就卡死，斷點（Z0）可用**；斷點命中後要「拔掉→單步→裝回→continue」，否則永遠停在同一點。
- `emu/emu_setlog.py`：斷點在 UIC 字串屬性 setter `FUN_c05d6990(obj, flag, ?, idx, [sp]=新字串)`，記每次呼叫的新字串與物件「目前字串」
  （槽 = `[obj+0x20] + u16[[obj+0x1C]+2·idx]·4`）。setter 先 `strcmp(目前, 新)`（`FUN_c0013e2c`），**相同就跳過**（不重畫）。
- 量到（`emu/set3/`，第 1 格標題，DSQ 子 QS 改 WIDTH 再回來）：
  | 步驟 | 新 key | 物件目前字串（指標位置） | 結果 |
  |---|---|---|---|
  | AEL 開子 QS（影格 1） | 緩衝 0 'DESQUEEZE' | ' '（緩衝 1） | SET → 指標移到**緩衝 0** |
  | RDIAL 改值（影格 2） | 緩衝 1 'DESQUEEZE' | 'DESQUEEZE'（緩衝 0） | 相同 → SKIP，指標**留在緩衝 0** |
  | AEL 回來：C 把主 QS 的字寫進「另一個」＝緩衝 0，影格 1 | 緩衝 0 ' ' | ' '（緩衝 0，剛被我們改掉） | 相同 → SKIP，**沒重畫** → 畫面還是 DESQUEEZE |
  物件的字串槽**指著我們的緩衝**（不是複本），所以我們改寫它時字跟著變、卻沒有重畫事件；之後同樣的字 strcmp 相同被跳過。
  值（CUSTOM）同理。只要一段字在某次翻影格時沒變、下一次翻影格時變了，就會中（DC 子 QS、RES、RECIPE 都一樣；0.0.8test 起就有）。
- 同一個 bug 也在一般轉盤：`matrix` 轉盤走法 0.1.6test 的 FPS 小字在 50→48.713 時停在「14 recipes」（應為 15）、DC+1 後停在 14（應為 12）。
- 先前「UIC 回來時重新取了子 QS 的字」的推論是錯的：那些堆上的 "DESQUEEZE"／"CUSTOM" 是第 7 格（主 QS 的 DESQUEEZE）正常的字。

### 修法（QS-Share 0.1.8test；0.1.7test 已作廢不重用）
- 每格四段文字（標題 L、值 V、小字 S、黃字 Y）各自記「UIC 指著哪個緩衝」（`t_sel[k][r]`）。有變的那段寫進另一個緩衝，沒變的不動；
  影格 `QSC_F<k> = 1 + Σ sel_r << r`（1..16），頁面每段字的 key 在影格 f 取緩衝 `((f−1)>>r)&1`（`qs_page_data.txt_buffer`）。
  每次翻影格至少一段有變 → 值一定不同（R4）、一個 cycle 一次（R28）；被指著的緩衝永遠不會被我們改寫。
- 沒有新物件、新變數；值群組每段字 2 個 key → 16 個（頁面 +8000 B）。

### 驗證（全部模擬器＋離線，沒上機）
- `test_qs_page` 新測試 `Keys.test_a_sub_qs_value_change_then_back_shows_the_main_texts`：`GuiText` 是上面量到的規則（指標＋strcmp 跳過），
  開子 QS、轉三格、回來、再開、改值、回來，每步「畫面上的字 = C 要的字」。變異 2/2 抓到（頁面回到 1/2 影格；C 沒變的也翻）。
  舊寫法用這個模型在第一個轉盤就錯（第 2 格的值）。全套：test_qs_page、test_qsct 45、api5 17、api7 11、api8 12 OK。
- EmuFP：`subqs_change_return`、`subqs_dc_change_return` 新基準（回來＝關掉重開，0 px），每次用新卡（`emu/mkcard.sh`）跑兩次 PASS；
  0.1.6test 跑同一情境 FAIL（dsq-back 7968 px、dc-back 3058 px）。`subqs_return`（12-01 基準 61 步）PASS。
  `matrix` W2（0.1.8＋0.1.2）對 W1：主走法 14 步全同；轉盤走法差在 FPS／DC 小字（上面那個舊 bug 修掉）＋ `qs` 那張待機畫面閃爍欄。
- 全套變異 `test_qs_page.py --mutate`：110/129。這次改的地方 5/5 抓到（兩個舊樣式 `yellow buffer not compared`／`frame not posted`
  對不上新程式碼 → 改成新寫法的樣式後重跑抓到）。其餘漏網是舊的、和這版無關：0.0.4～0.0.7test 的重試機制與 `qc_post_buf`（死碼）、
  `nobind`（0.1.4test 起頁尾走影格不用綁定）、`API 2 tables refused`；`title flag ignored`／`borrowed icon` 的樣式在上一版 HEAD 就對不上。
- 情境的 `open` 截圖偶爾截到 QS 還沒畫的待機畫面（舊卡那次 89k px）——截圖時機，不是版本差。

### 沒測
相機（Bei 手按子 QS 改值回來、轉盤改 FPS／DC 看小字）；錄影中；QS 編輯頁；Sensor Lab 不在、只有 QS-Share；頁面 +8000 B 對開 QS 時間的影響（模擬器時序不準）。

## 沒測（DESQUEEZE）
相機；LCD 上實際的框（含 AUTO／CUSTOM 的待機 AF 視窗，H_AFBOX 只處理左右黑邊）；錄影中；HDMI；QS 編輯器裡選 DSQ 的流程（模擬器是直接改記錄）；比 1:1 窄或比 4.49:1 寬的框；轉盤方向與階數在相機上。

## 12-03：DESQUEEZE 改名 ASPECT（Bei 12-03）→ Sensor Lab 0.1.5test＋QS-Share 0.1.9test
- Bei：「這個功能本意並非用於變形鏡頭還原……主要就是用於非 1:1 錄製格式的監看還原」→ 選 ASPECT（另提 MON. ASPECT、PAR）。
- 0.1.4test（12-03，Bei 要求）：子 QS WIDTH／HEIGHT 前後轉盤都 ±1（原後轉盤 ±10）；上機 Bei「看起來沒什麼問題」（LOG-live018.md）。
- 0.1.5test：`FN_LABEL` DESQUEEZE → ASPECT；`FN_ICON` = `qss_aspect`（自訂 QS 縮圖、QS 格標題）。規格頁 dcres.html 同步。
- QS-Share 0.1.9test：自有標題圖 `qss_aspect`（150×74，`icons/build_icons.py`：A=AUDIO、S=FPS、P=PRE-AF、E=PRE-AF、C=COLOR、T=TC；
  SHUTTER 的 TT 是黏在一起的一段，不能用）。
- 測試：test_slqs 90、test_qsct 45、test_qs_page 77 OK。EmuFP（卡 v119：QS-Share 0.1.9 用 Bei 卡上紀錄、Sensor Lab 0.1.5 --emu-no-lv 用 fixture）：
  QS 第 7 格標題是圖 ASPECT、子 QS 第一格文字 ASPECT、AEL 回來乾淨（`emu/aspect019/tile7-sub-back.png`）。
- 沒測：自訂 QS（編輯頁）的縮圖——模擬器沒有走到編輯頁的步驟；相機。
