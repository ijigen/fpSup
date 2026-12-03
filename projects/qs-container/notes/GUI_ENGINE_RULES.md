# QS-Share：頁面引擎規則表（2026-11-28，Bei：先量再用，fp-native-ui §5a）

QS-Share 0.0.15test（現行、上機過）與 0.0.18test 選項列設計（停放）依賴的每一條 GUI 引擎規則。
等級：**[實機]** 相機上量到／看到（附截圖或紀錄）、**[離線]** 頁面資料或反組譯讀到、**[推論]** 沒驗過。
[推論] 的規則不准當設計前提；每條都附「最小上機探針」與各假設的預期結果。

## 規則表

| # | 規則 | 用在 | 等級 | 證據 |
|---|---|---|---|---|
| R1 | `C0593F30`（POST_INT）／`C0593FE0`（POST_STR）是排隊寫入，GUI 用靜默 setter `C05DC778` 套用，不回呼 C 的訂閱 | 全部貼文 | [實機] | README「子 QS」；qs-touch §17.1（`C055F8F0` → `C05DC778`） |
| R2 | 頁面 `controlAppVariable` 寫值走 notifying setter（`C05F15E0` → `C05DC7C8`），會呼叫 C 訂閱 | QSC_Key（轉盤、AEL、重試） | [實機] | v0.2.0 起每次轉盤／AEL |
| R3 | 同一 GUI cycle 內同一變數連貼多次會合併：只比最後的值，中間值不觸發事件（1→2→1 = 沒事件） | 0.0.17 哨兵（失效的原因）；`QSC_Arw` 先 2 再 0/1（同樣無效） | **[實機]** | probe1 ring-step3 #195、#197（press 31、33：貼 2、1，0 個 code 20） |
| R4 | 貼值等於現值時不觸發 change 事件；**原廠清單（ListItem OK／Right 的 controlAppVariable）選到變數現值那一列也一樣** | 全部 int 事件；設定頁清單 | **[實機]**（貼值）／**[模擬器]**（清單選同列） | probe1 ring-step3 #194、#196（press 30、32：貼同值 1，0 個 code 20）；清單：EmuFP＋GDB 2026-12-03，LUT 0.1.9test 設定頁 Gamma 未設定（LC_GammaV 0）、選唯一一列 0 → settings_choice **0 次**（同一頁 Color space 6→2 = 1 次）；LUT 0.1.10test 起在 ListItem OK／Right 的兩個原廠動作後加一個 LC_Key 通知（82+列），量到：值有變時先 change 事件、後通知（同一按鍵），值沒變時只有通知（`projects/emufp-lab/runs/lut019/gdb_lut019_bmd.log`、`gdb_lut0110_bmd.log`；`projects/lut-sup/validation/20261203-bmd-range/README.md`） |
| R5 | 同一物件、同一變數上多個（範圍）事件依**記錄順序**執行，不看 local id | 0.0.18 的重播 | **[實機]** | probe1：每次換到我們的格子都是 21 → 22（x 記錄在前、local 較大），ring-step2 #117/118 … #189/190，約 30 次、無例外 |
| R6 | 焦點 hook（`FUN_c0582da0`）裡貼的值，在同一次換格的 QS_QSMode 頁面事件**之後**才處理（它的 change 事件排在最後） | 0.0.17／0.0.18 選項列 | **[實機]** | probe1：每次都是 31（hook）→ 21、22、24（QS_QSMode 事件）→ 23（QSC_PC 事件），例 ring-step2 #116–121、#188–193 |
| R7 | QS_QSMode 每次變，QSMode 自己的事件（實例名 QS_QSMode、mask 0）在 t(QS_QSMode) 重播 Footer 群組；我們的 id 上（K2 保持 D）Image 9148 隱藏、格子 collapse | 0.0.15（9148 藏起原廠圖）、0.0.17/18 | **[實機]** 2026-11-28 SS3693→SS3692（ES OFF/ON 移到 QR 立刻消失，validation/20261128-p7） | 頁面 +0xD4356/+0xD437A 是唯一播 Footer 的 QSMode 事件；原廠各格底下那排每格不同（日常畫面）；0.0.17 SS3689 我們的格子被收起。**我們抄的同形事件（P4，code 25）一次都沒觸發**，所以「mask-0 事件每次變化都觸發」沒有直接量到 |
| R8 | 同一屬性被兩個群組在同一 cycle 套用，後套用的贏 | 0.0.17/18 選項列；0.0.12 的灰 | [推論] | 一般預期；順序見 R5／R6 |
| R9 | flexBox 會因 clip 改 `collapse`／objectBase `size` 重排、置中 | 0.0.17/18 選項列 | [實機] | 原廠：每個功能的 Footer 群組改 collapse（各功能格數不同、置中，日常畫面）；我們的 size：0.0.17test SS3687 = SS3683（128 px 間距、7 格置中）、SS3688 轉盤框跟著走 |
| R10 | 看不見的物件，其事件不觸發 | v0.2.1 修 1（值物件加一份 Icon02 事件） | [實機] | 2026-10-29 live 2 |
| R11 | 物件 local 編號：元件、事件、clip 共用一個空間，撞號互吃 | 0.0.11 起 | [實機] | 0.0.9/0.0.10（QS_TILE_DRAWING.md） |
| R12 | 群組配對的物件必須在群組擁有者的子樹內才會被播 | 編輯頁、QS 頁 | [實機] | 2026-11-03 SS__3066 |
| R13 | 範圍事件（type 0x23）＋ `apply-frame` 變數：在 t(值) 播群組 | 格子 id 事件、QSMENU 事件 | [實機] | 0.0.7test 起每格 |
| R14 | drawText `color` 欄位有效；drawText 內嵌圖（`<!img,CENTER>`）不吃顏色 | 小字灰／黃、選項列 | [實機] | 0.0.8–0.0.10 SS3670–3672 |
| R15 | 私有字串 id（位址 − SL_ALIAS）當 key 值、image 名都解析得到（要 borrow） | 文字緩衝、自有圖 | [實機] | 編輯頁 10-29；0.0.14/0.0.15 SS3683–3686 |
| R16 | drawImageLayout 的字形表由韌體固定（數字＋少數符號，無字母／×） | 0.0.9 起不用 Digits | [實機] | SS3670 |
| R17 | GUI 待貼文字區 0x400 bytes（`FUN_c055ee50` 檢查），放不下的文字貼文被丟 | 0.0.4 重試、0.0.5 讓一半 | [實機] | 0.0.4test：開機後第一次開 QS 的 FPS 值掉了 |
| R18 | 開機發佈 `C04CB864` 早於所有 sup entry | 0.0.10–0.0.13 | [實機] | 0.0.10 計數 |
| R19 | `QS_QSMode` 可以不等於焦點格的 MV_QSMENU（SS3689：焦點在 FPS 格、MV_QSMENU_QS4 = 51、QS_QSMode = 50） | 0.0.17/18 只用 49..72 範圍，影響小 | [實機] 觀察、成因未知 | SS3689 gui geti；probe1 只記了 internal focus（UI + 5，與 MV 一致），沒讀 QS_QSMode 本身，仍未解 |
| R21 | 在 QSMode 加一個與原廠同形的 mask-0、實例名 QS_QSMode 事件（local 不同）**不會**觸發 | 不能用「再抄一個原廠 mask-0 事件」掛在同一變數 | **[實機]** | probe1 code 25：約 30 次換格 0 次 |
| R22 | 換到原廠格（QS_QSMode 不在 49..72）時，我們的 49..72 範圍事件不觸發；hook 照樣跑、我們的貼文照樣觸發 | 全部 | **[實機]** | probe1 hook id 50（第 7 格，MV 26 = 原廠 WB/K）：只有 31 → 23，ring-step2 #128/129、#172/173、#180/181 |
| R23 | 每格一個變數，焦點 hook 離開時貼 −1、進入時貼實值（不同變數、同一輪各一筆）→ 每次進入恰好 1 個 change 事件；含「我們的格 → 原廠格 → 我們的格」 | 0.0.19test 選項列（H1） | **[實機]** | probe2 ring-final：第一次進入 1/1、我們→我們 8/8、從原廠格回來 3/3（projects/qs-container/validation/20261128-probe2） |
| R24 | 我們貼的值觸發的 change 事件，其群組在**同一次換格的 Footer 重播之後**套用（Footer 收起的 9148／格子 1 會被我們的群組打開） | 0.0.19test 版面群組 | **[實機]** | probe2 SS3694／3696／3698（QR：AWB 圖在）、SS3695（FPS：AWB 夾在選項間）；SS3697（K：沒有 AWB，原廠 ◀6500K▶） |
| R25 | 關 QS 時（版面載入 hook）貼的 −1 會留到下次開 QS；開 QS 時第一次貼的實值會觸發 | 0.0.19test | **[實機]** | probe2 P8c 1/1、SS3699（重開 QR：AWB） |
| R26 | 我們在 QSMode 加的 **QS_QSMode 範圍 0..48** 事件，換到原廠格時會觸發 | 0.0.19test 原廠格還原 | **[實機]** | probe2 P8d 3/3（我們的格 → K） |
| R27 | 群組把一個事件的 `type` 從 0 開成 3（on-visible＋value-change）**不會**讓它觸發；物件一直看得見 | 子 QS 回原廠格（原廠值靠誰重畫）；0.0.8 起的「我們的值群組藏共用物件」 | **[實機]** 一次觀察 | SS3717（0.0.19test，validation/20261128-v019test）：子 QS 回來，第 7 格 id 72→26，`Icon02` id 群組把 QSMENU 184／185 開成 3，標題回來（Icon01 0..48 事件），值「6500K」沒回來——K 的值群組沒人播。頁面資料：那一輪沒有別的東西再藏 Digits（我們的 49..72 事件不在範圍、QSC_F7 不貼、QSMENU 我們的事件 type 在 t(26) 是 0、QSMode 的群組不配對格子裡的物件） |
| P9? | on-visible 事件在物件**再次變成看得見**時（不是建頁）會不會觸發 | 子 QS 回來的通用修法（見下「P9」） | **未量** | — |
| R28 | **一個影格變數在一個 GUI cycle 內只能變一次**：雙緩衝（字寫進另一格、送影格號）時，若同一變數在同一 cycle 被翻兩次（0→1→0），R3 合併成「沒變」不觸發事件，而正在顯示的那格已被改寫 → 顯示原始字形標記碼、選項列空框 | QS-Share 0.1.x 的文字影格：**每段文字各自一個影格變數**（0.1.2test），不要讓多段文字共用一個（0.1.3test 失敗） | **[模擬器]** EmuFP 2026-11-30：0.1.3test（每格／每個底部格共用影格）重開 QS 顯示 `<!font_menu_LB_D,CENTER>`、DC 選項列空框；0.1.2test（各自一個）與 0.0.3 逐像素相同（projects/emufp-lab FINDINGS F7） |
| R31 | drawText 的文字屬性 setter（`FUN_c05d6990`）：新字串和物件**目前字串** `strcmp` 相同就跳過（不重畫）；物件的字串槽**直接指著我們的緩衝**（不是複本） → 我們改寫被指著的緩衝＝字變了卻不重畫，之後同字又被跳過 | QS-Share 0.1.8test：每段字自己的緩衝選擇（影格 1..16），被指著的緩衝不寫 | **[模擬器]** GDB 斷點 | EmuFP 2026-12-02 `sensorlab-imx410/validation/20261202-desqueeze/emu/set3`；子 QS 改值回來的殘字、轉盤改 FPS 時小字不更新（0.0.8..0.1.6test） |
| R20 | 原廠 holder（如 '0'）的 QS_QSMode 事件（type 7）在焦點進入時依值變數重播游標群組（Cursor10 at CM_ShootingMode）＋Cursor ON；值變數另一個事件再播一次 | 0.0.18 照這個形式 | [離線] | 頁面 holder 301 ev 8 @+0xE00A0、ev 9 @+0xE0330 |
| R32 | **有 cap 的清單（max-value 綁變數，如 LC_GammaM）會把超出範圍的值夾回 cap 並觸發 change 事件**：C 貼 255（清單外）→ 變數讀到 cap（5），訂閱收到 5；若 C 拒絕 5 又重貼 255 → 無限循環（約 200 次/秒）；若 5 剛好有效 → 被當成使用者選了最後一列 [推論，沒量] | 別用「貼清單外的值」逼清單發事件（manager 的 LC_Choice 255 能用，推測因為它沒 cap）；要知道「選了」用 ListItem OK 的通知（R4 那列） | **[模擬器]** | EmuFP＋GDB 2026-12-03，LUT 0.1.10test 候選（未設定時貼 255，已放棄）：Color space 換成 BMD 後 LC_GammaV 讀到 5、settings_choice(row 1) 連續被呼叫直到選了 Gamma（那次的 log 被之後的量測覆寫了；數字與截圖：`projects/lut-sup/validation/20261203-bmd-range/README.md`、`projects/emufp-lab/runs/lut019/v0110_gdb/`）；夾的是寫入當下的 cap（貼 V 在貼 M 之前，M 還是 5）[推論] |
| R33 | **清單框寬度 `submenu_width` 是韌體每次換列焦點就重寫的共用變數**：列的 MenuItem_Select FocusOn 送出 sync request（Y5_1 系是 `submenu_01`）→ `CommonAppSyncReqListener` → `FUN_c04b6238`，在「holder 0xC3768F94 的寬度表」裡依 request 名、依語言（`[0xC376922C]`）查到值就寫；換畫面時 ScrNotFound 先寫 947，頁名在 handler 表（Ma*/B/R/Y/其他）才換 holder → **FT_* 私有頁沿用最後一個原廠頁的表**。C 在進頁時貼的寬度會被第一次焦點蓋掉 | LUT 0.1.11test：設定頁的寬度物件（submenu_width_01/_02，事件沒寫變數名、吃頁面預設 variable-name）改跟私有 LC_PopW（583，只登記不貼）；別再對 submenu_width 貼值 | **[模擬器]**＋[離線]＋相機現象 | EmuFP＋GDB 2026-12-04（`projects/emufp-lab/runs/lut0111/`）：斷點 `FUN_c04b6238` 每次換列一次、request `submenu_01`、holder getter 0xC04B8E08（MainB1 表，經 MainB1→FT_Y6 進來）、英文 891；把語言改 6、holder 改 MainY5 表（0xC04B8F98）→ 227、清單框 x≈797..1024 字被壓（= 相機 12-04 SS__3954/3957/3960、`gui seti submenu_width 583` 立刻讀回 227）。表：MainB1 `submenu_01` 英 891／中 583、MainY5 英 289／中 227（`out/MAIN_c0000000.bin` 0xC0CE7E18、0xC0CE9930，每語言一組）。相機上的 227 是經 MainY5 進來的推論（沒在相機上確認 holder） |
| R34 | **ApplyFrame 的值超過群組終點不會換到那個影格**：清單 List 的 SetList 群組（0x1000B，一筆 ('SetList', 0, 33)）終點 33 時，ApplyFrame 貼 2（影格 0x42 = 66）仍顯示第一個模型（值 0 的）；把終點改 66 後顯示第三個模型。原廠三狀態群組的終點都過 33（Blind ('Off',0,33)('On',66,100)） | 清單加第三個 variant 模型（LUT 0.1.12test Color matrix `LC_MATRIX_P`）要一起改 SetList 群組終點（`settings_y51.set_list_end`） | **[模擬器]** | EmuFP 2026-12-04：終點 33 → `projects/emufp-lab/runs/lut_p6k_matrix-20261204-053904/matrix_popup.png`（LC_MatrixX 2，畫出 Standard／OFF）；終點 66 → `runs/lut_p6k_matrix-20261204-055229/`、`-055958/matrix_popup.png`（Pocket 6K 一列）；值 0（影格 0）在終點 66 時仍是第一個模型（`-055958/film_matrix_popup.png`，Standard／OFF）；值 1（影格 33，LC_MATRIX_C）在模擬器沒看 |

## 探針（一個測試用建置 `qsprobe-engine`，不上產品；不寫設定、不送 S1/S2、不 menu save）

共同手法：探針事件的動作一律是 `controlAppVariable QSC_Key ← 代碼`（R2：notifying setter → qsct `qc_key`），
`qc_key` 收到 20..29 的代碼只把（代碼、序號）寫進 RAM 環（64 筆），用 `mem get` 讀（位址從 build json）。
Bei 手按開 QS、在我們的格子之間移動、轉一格轉盤；我只讀記憶體、不送鍵。

| 探針 | 做法 | 預期（各假設） |
|---|---|---|
| P1（R3、R4） | 轉盤一按，C 對 `QSC_PB` 連貼 1、2、1（現值 1）；頁面事件「QSC_PB 任何變化 → 代碼 20」 | 合併成無變化：環裡 0 筆 20／只看最終值且有變：1 筆／每筆貼文各算：2 筆（1→2、2→1） |
| P1b（R4） | 再貼一次同值 1 | 0 筆：同值不觸發／1 筆：同值也觸發 |
| P2（R5、R8 順序） | QSMode 加兩個 QS_QSMode 49..72 事件：E_x（記錄在前、local 大）→ 代碼 21、E_y（記錄在後、local 小）→ 代碼 22 | 環裡 21 先：依記錄順序／22 先：依 local id／不固定：兩種都出現 |
| P3（R6） | 焦點 hook 裡貼 `QSC_PC` = 序號；事件「QSC_PC 變化 → 23」、「QS_QSMode 49..72 → 24」 | 每次移動 24 先 23 後：我們的貼文在焦點變化之後處理／23 先：之前／混雜：不固定（設計不能依賴順序） |
| P4（R7 時機） | 在 Footer 播放的同一個原廠事件旁，看不到原廠的；改用：QSMode 的實例名事件形式（mask 0、QS_QSMode）加一個我們的 → 代碼 25 | 每次 QS_QSMode 變都有 25：mask 0 事件 = 任何變化（R7 成立）／只有部分：另有條件 |
| P5（R19） | 每次 24 時 C 記下 QS_QSMode、`+0xBC`、8 格 MV_QSMENU | QS_QSMode = 焦點格 id：SS3689 是暫態／不等：找出規則 |

R9（flexBox 重排）已由 0.0.17test SS3687/3688 量到，不再探。R8（後套用贏）由 P2 的順序＋一張截圖（兩個事件各把同一個 drawText 設成 "X"／"Y"）確認，可併在 P2。

## 量測結果（qsprobe-engine 0.0.15probe1，2026-11-28；projects/qs-container/validation/20261128-probe1/）

- 部署：卡上 0.0.15test 換成 probe1（同設定），LOAD.LOG probe1 @C51B1C00；Bei 手按 QS、換格約 30 次（step 2）、在 RECIPE 轉撥盤 4 下（step 3）。
- P1（R3、R4）：press 31、33（貼 2、1，原值 1）與 press 30、32（貼同值 1）都 0 個 code 20（ring-step3 #194–197）→ 合併、只比最後值；同值不觸發。
  QSC_PB 的事件形式（type 3 任何變化）本身有效：同形的 QSC_PC 事件每次都觸發（code 23）。
- P2（R5）：我們的格子每次 21 → 22（記錄順序；x 的 local 較大），無例外。
- P3（R6）：每次 31（hook 同步記錄）→ 21/22/24（QS_QSMode 事件）→ 23（hook 貼的 QSC_PC 的事件）。
- P4（R21）：抄原廠的 mask-0 QS_QSMode 事件 0 次觸發。解讀 [推論]：原廠那個 Footer 事件靠「物件＋實例名」綁定，同名第二個不被派發，或 mask-0 事件只在建頁時跑。
  原廠那排每格不同、0.0.17 我們的格子被收起，都支持原廠那個本身每次都會跑（R7 仍是推論）。
- P5：internal focus 54..60 = UI 49..55 + 5，與 MV 一致；hook id 50 = 第 7 格原廠 WB（MV 26），只有 31 → 23（R22）。QS_QSMode 本身沒讀，R19 未解。

## 0.0.18test 設計還差什麼（2026-11-28 量完後）

- R3、R4、R5、R6 都已 [實機]。0.0.17 壞的原因確認：哨兵被合併（R3），同值不觸發（R4），而貼文在換格事件之後（R6）——前一格同樣的 FK 不觸發，格子留在原廠 Footer 收起的狀態。
- 0.0.18 的重播（我們的 49..72 事件依當下變數重播四組影格）要成立，還需要「原廠 mask-0 Footer 事件排在我們的範圍事件之前」。記錄順序（R5）只量了兩個範圍事件之間；mask-0 與範圍事件混排沒量（R21 顯示 mask-0 走的路可能不同）。**仍是推論。**
- 只靠已量規則的替代：讓每次貼的影格值都和前一次不同（例：FK = m + 16·(換格次數 mod 2)，群組在 m 與 m+16 兩處放同樣的 key），change 事件就一定觸發，而且依 R6 一定在換格事件（含原廠 Footer）之後。

## （舊）0.0.18test 設計還差什麼

依賴 R5（我們的 QS_QSMode 事件在原廠的之後）、R6 與 R3。三條都 [推論]／未知，**不能上機前就當成立**；先跑 P1–P3。
若 P2 顯示順序不固定或與記錄順序相反，0.0.18 的修法無效，選項列要換成不依賴順序的形式（見 C：每 id 靜態 key、像原廠）。

## 量測結果（qsprobe-engine 0.0.15probe2，2026-11-28；projects/qs-container/validation/20261128-probe2/）

- 設計與探針：`FOOTER_STOCK_SURVEY.md` §5（H1）、§6（P8a–P8d）。部署讀回 0.0.15test（ebba0967）帶設定建、寫入讀回相同；LOAD.LOG probe2 @C51B1C00；結束後還原 0.0.15test。
- Bei 手按開 QS；換格用 USB 方向鍵（ring 照常記錄：USB 方向鍵在手開的 QS 裡走同一條路徑）；關 QS 用 USB QS 鍵；重開 Bei 手按。
- R23（U2）、R24（U1）、R25（U3）、R26（U4）全部 [實機]，見上表。我們的群組沒有漏到原廠格（SS3697）。
- 旁觀：USB QS 鍵關 QS 後 ping 連續 ERR 1–2 次後恢復（兩次），沒凍結。
- 沒測：子 QS／AEL（U5：子 QS 開關時 8 格 id 一起換，−1 與實值是否不同輪）、熱重開、錄影中。

## 子 QS 回原廠格值空白（SS3717，2026-11-29，離線分析；沒上機）

- 成因與 R27 見上表。0.0.8test 起我們的值群組（我們的 id 上）把每格的共用值物件（Digits、Icon、Icon3…）設 is-visible 0；
  原廠只在建頁或「設定變數變了」時播自己的值群組，不會在頁面活著時換 id（原廠沒有這條路）。子 QS 回來是活著換 id → 原廠格值空白，
  關 QS 再開（重新建頁）才回來。v0.2.0 live2 #11 是同樣的症狀（那時是 Icon02 整個藏起來、事件不觸發，R10；v0.2.1 修好，0.0.8 換成原廠形式後又出現）。
  不是 0.0.19 的選項列：QSMode 上的群組（Footer、Width/Count/Position/Size、原廠的）沒有任何一對配到格子裡的物件；−1 只貼 QSC_W/K/B<ui>。
- AWB 時 K 的灰（179 `QS_ACTDEACT2_ActDeact26`）回來也是同一條：不會重跑，回來後是白的（0.0.12 README 已列為推論，這次同機制）。
- 回歸測試：`test_qs_page.StockForm.test_sub_qs_return_redraws_the_stock_value`（`expectedFailure`：修好前一定失敗；K 模式與 AWB、子 QS id 72／66／65）。

### 修法候選（都還不能做）

| 候選 | 怎麼做 | 依賴 | 狀態 |
|---|---|---|---|
| G1 原廠建頁的同一條路 | `Icon02` id 群組在我們的 id 把 QSMENU 設不可見、原廠 id 設可見；回原廠 id 時 QSMENU 變可見，它上面開著的 on-visible 事件照原廠的條件與順序重跑（＝建頁）。涵蓋所有原廠功能（含有條件的 FORMAT／WB／快門／對焦／音訊、灰）。我們在 QSMENU 上的事件（QSC_F<k> 影格、反灰）要搬到我們的成員上 | **P9**（未量）；R10、R13 [實機] | 等 P9 |
| G2 回來時重建 QS 頁 | 子 QS 回來時讓 QS 重新載入版面（原廠換 id 的唯一做法） | 畫面會變（可能閃一下）→ **要 Bei 決定**；觸發方式未量 | 等 Bei |
| G3 我們抄原廠事件重播 | 每格每個原廠 id 一個 `MV_QSMENU_QSk == x` 事件，動作抄那個 id 建頁時會跑的原廠事件 | R5、R13 [實機]；但原廠值事件有條件（FORMAT 115/117、WB 148/149、快門 103/104、對焦 130/131、音訊）而且互相開關 type（K 的 WB 群組在 AWB 把 185 關掉），單一 id 事件抄不出來；只能做 K 這種，而且要自己排順序 → 是發明，不建議 | 不做 |

### P9（最小探針；測試建置 `qsprobe-engine` probe3，不上產品；不寫設定、不送 S1/S2、不 menu save）

- 建置：0.0.19test 的頁面＋qsct.c probe 版（probe1/2 的 RAM 環：`qc_key` 收到 20..29 只記（代碼、序號））。
- 頁面只加 3 個事件，都掛在**我們已有的格子成員** String 上（它由 `Icon02` id 群組在原廠 id 藏、我們的 id 顯示——G1 要靠的同一種切換）：
  - E27：第 7 格成員，`appVariableChangeEvent` 變數 `QSC_PV`（新私有 int，從不貼），type 0x01（只有 on-visible）→ `controlAppVariable QSC_Key ← 27`。
  - E28：同物件、同變數，type 0x02（只有 value-change）→ `QSC_Key ← 28`（對照：應該永遠 0 筆）。
  - E29：第 1 格成員（開 QS 時就是我們的 id），同 E27 形式 → `QSC_Key ← 29`（對照：建頁時 on-visible 本來就會發）。
- Bei 的版面不動（第 7 格 = 原廠 K）。Bei 手開 QS → 我讀環 → AEL（RECIPE，進子 QS；第 7 格變成 71/72、成員變看得見）→ 讀環 → AEL 回來 → 再進出子 QS 兩次 → 讀環。
- 預期：
  - 每次開 QS 1 筆 29、0 筆 27（第 7 格建頁時是 K、成員藏著）：建頁 on-visible 照常；若 0 筆 29 → 探針本身無效，停。
  - 每次進子 QS 1 筆 27 → **P9 成立**（再次看得見會重跑 on-visible），G1 可做。
  - 每次進子 QS 0 筆 27 → P9 不成立，G1 不能做；剩 G2（Bei 決定）。
  - 任何時候有 28 → 模型錯（QSC_PV 沒變卻觸發），停下重查。
- 約 3 次進出子 QS、讀 3–4 次環，不用截圖（要的話回來時截一張看 K）。
- **已建（2026-11-29，離線）**：`projects/qs-probe-p9`（QS-Share 0.0.19probe3，不 commit）。另加 E26（retry 物件 on-visible → 26，建頁基準：E29 的成員是被 id 群組打開的，不是一開始就看得見）。環也記 C 端的 31 子 QS 開、32 關、33 版面載入；解讀 `tools/probe_ring.py`。測試 10 項、突變 9/9。注意：子 QS 回來用 **AEL**（MENU 在子 QS 是原廠 MENU，會關 QS）。
