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
- 所以這很可能**只在模擬器**。可能的差別（推論，未驗）：模擬器卡用 `--emu-no-lv`，改值後不重啟 LV；相機上改 DC 會 commit、重啟 LV，可能整頁重畫。GUI cycle 時序也不同（33 ms 固定）。
- 教訓：模擬器量到的 UI 問題，先拿**相機上用過的舊版**跑同一情境；舊版也有、Bei 沒看過 → 先問 Bei 相機上有沒有，再追。這一下午的五個修法都是追模擬器的現象。

## 沒測
相機；LCD 上實際的框（含 AUTO／CUSTOM 的待機 AF 視窗，H_AFBOX 只處理左右黑邊）；錄影中；HDMI；QS 編輯器裡選 DSQ 的流程（模擬器是直接改記錄）；比 1:1 窄或比 4.49:1 寬的框；轉盤方向與階數在相機上。
