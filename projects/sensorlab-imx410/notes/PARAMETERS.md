# Sensor Lab-IMX410 參數清冊（名稱／用途／設計依據）

日期：2026-11-19。只讀原始碼與筆記整理，沒有碰相機、沒有跑測試、沒有改任何既有檔案。

## 1. 這份是什麼

Bei 11-19 的要求：每個欄位、每個設定都要標**名稱、用途、設計依據**（誰在什麼時候決定、哪一次量測、或哪一個韌體事實）；找不到依據就明講。
這份是清冊；之後由別人把同樣的標示寫回程式裡。

讀的版本：`qs/build_slqs.py` `VERSION = '0.0.14test'`（= `fpSup/loader-v4/names_v4.py` 的 `SL41`）。

涵蓋：
- `apply/ap.h`、`apply/ap.c`、`apply/ap_calc.c`：全部讀過。
- `core/core.h`、`core/core.c`、`core/core_data.h`：全部讀過。`core_data.h` 是產生的檔，出處是 Python 那一行。
- `qs/slqs.c`：#define、結構、位元深度、格率、清單、MB/s、記錄、進入點都讀過；QR 編碼／繪製、QR 掃描、文字組字、`sq_test` 那幾段只掃過常數（見第 5 節）。
- `menu/slm_runtime.h`、`menu/slm_state.h`：全部讀過。
- `qs/build_slqs.py`、`fpSup/loader-v4/names_v4.py`：只列會進 BIN 的建置參數。

沒涵蓋的在第 5 節。

### 怎麼讀表

可信度欄只用這七種：

| 標記 | 意思 |
|---|---|
| 上機量測 | 有量測或上機紀錄（依據欄寫哪個檔）。我沒有重跑。 |
| 韌體事實 | 筆記標明讀自韌體，或我今天在反編譯／韌體映像裡對到。 |
| 移植 | 值與 RES-Custom、isp-lab、imx410-lab 的原始碼相同；原專案當初怎麼得到的，這裡沒有往回查。 |
| Bei 決定 | 規格或筆記裡有 Bei 的決定與日期。 |
| 僅註解 | 只有程式註解，或筆記寫了值但沒寫理由，或是代理自己定的。 |
| 結構 | 由別的項目算出來或互相核對的值（大小、計數、內部記號），不需要外部依據。 |
| 無依據 | 在本專案、isp-lab、imx410-lab、open-gate 的筆記與 `research/` 裡都找不到。 |

依據欄的縮寫：

| 縮寫 | 檔案 |
|---|---|
| SPEC | `QS_DC_RES_SPEC.md` |
| AD / PD / BD | `notes/APPLY_DESIGN.md` / `notes/PLAYBACK_DESIGN.md` / `notes/BITDEPTH_8_10.md` |
| MB / QRN / QSD | `notes/MBPS_TILE_RESEARCH.md` / `notes/QR_QS_RESEARCH.md` / `notes/QR_SCAN_DESIGN.md` |
| DVM / FFR / FFS | `notes/DEFECT_VIRTUAL_MODES.md` / `notes/FIRST_FRAME_REPAIR.md` / `notes/FIRST_FRAME_SENSOR_RESET.md` |
| RC | `projects/open-gate/build/res-custom/`（ogc.c、ogc_layout.py、ogc_shims.S、ogc_virtual.c、ogc_binfilt.c） |
| ISPF / ISPC / QPY / V2 | `projects/isp-lab/host/isp_formula.py` / `isp_custom.py` / `quality.py` / `isp-lab/notes/ISP_FORMULA_V2.md` |
| RCFG / SMC / MR | `projects/imx410-lab/readout_cfg.py` / `smc.py` / `offline/mode_rules.py` |
| MTR / RULES | `imx410-lab/notes/MODE_TABLE_RULES.md` / `IMX410_RULES.md` |
| IMG✓ | 我今天離線讀 `out/MAIN_c0000000.bin`，該位址的字與程式寫的原廠字相同 |
| DEC | 位址出現在 `out/decomp/full/blk_c0X.c`（只 grep；除了位元深度那幾行，沒有逐一讀反編譯） |

三點提醒：
- 「移植」不等於「驗證過」。例如 `ap.c:29` 註解說每個位址在 RES-Custom 都上機證實過，我只確認了 RES-Custom 的原始碼裡有同一個位址。
- 純診斷計數器、同一個結構裡性質相同的欄位，合在一列並把名稱全部列出。
- 行號以今天的檔案為準；`slqs.c` 少數規則的行號可能差幾行。

## 2. 無依據清單（Bei 先看這裡）

### 2.1 會進韌體幾何、時序、記憶體或 hook 的（危險的在前）

| # | 項目 | 值 | 為什麼危險 | 查到什麼 |
|---|---|---|---|---|
| 1 | `apc_box` 比 3:2 窄時寬度取 16 的倍數（ap_calc.c:218；ISPC:246 同） | floor(1080·a/16)·16 | 決定 LV 緩衝框；已經讓比 3:2 窄的格式待機 AF 失準（11-19） | 程式註解自己寫 NO RECORDED BASIS；最接近的規則「可見寬是 16 的倍數」講的是 ISP 光柵，原廠 LCD 寬 1620 不是 16 的倍數 |
| 2 | `AP_CLASS_MAX[6]`（ap.c:605） | {7,3,1,5,2,6} | H_FRCLASS 用它改寫韌體的格率清單類別；表錯了，載體會被韌體改掉或選到錯的清單 | 註解寫「res-custom class_max」，但 RES-Custom 目錄裡找不到這個名稱，也找不到這組數字 |
| 3 | `FO_BYTES`（slqs.c:65） | 0x800 | 韌體檔案物件的暫存大小，後面緊接寫入緩衝；不夠大會被韌體寫穿 | 沒有紀錄。RES-Custom 的 file-object scratch 是 0x1000 B（RC ogc_layout.py:66；裡面含不含緩衝沒細讀） |
| 4 | `APC_VIS_CUT`（ap_calc.c:50） | 8 | 改寫待機 canvas 的可見與光柵 | 只有 1335→1334（差 1）上機證實（AD:520）；允許到 8 沒有紀錄 |
| 5 | `H_RECRATE` 接受窗（ap.c:1202-1204） | 分子 ≤ 0x01000000、\|fps×100 − rank\| ≤ 1 | 窗外就不改，DNG 會寫成載體格率而不是實際格率 | 兩個門檻都沒有紀錄 |
| 6 | `ap_pb_tag` 回放准入界限（ap.c:756-757） | 寬 32..6064、高 12..4050 | 決定哪些片段能進我們的回放路徑 | −16／−10 是原廠邊；6064、4050、32、12 沒有紀錄 |
| 7 | `ap_pb_canvas`／`ap_ff_arm` 的 8192 上限（ap.c:819, 931） | 8192 | 回放 canvas 幾何與首幀 sentinel 位址的防呆 | 沒有紀錄 |
| 8 | `H_OUT` 描述子位址窗（ap.c:1261） | 0xC0000000..0xC4000000 | 窗外的 LV 描述子不改 | RC ogc.c 有同一個常數，用途沒核對；沒有說明 |
| 9 | `MAXR`（slqs.c:84） | 80 | core 最多回 160 個配方；超過 80 整格變「沒有資料」 | 沒有紀錄；有沒有測試涵蓋「任何 DC×RES 都不超過 80」我沒查 |
| 10 | `CORE_MAX_SENSOR`（core.h:56） | 96 | 感光元件寫入清單容量；滿了回 `CORE_E_SENSOR` | 沒有紀錄 |
| 11 | `tpl[4]`（ap.c:310,467） | 4 | LV 描述子範本格數；滿了那個描述子回原廠形狀 | 沒有紀錄 |
| 12 | `ap_run` 回合上限（ap.c:1940） | 8 | 連轉時最多連續重提交 8 次 | 註解只寫 bounded |
| 13 | `AP_PB_TAGS`、`AP_GLYPHS`、圖塊佇列（ap.c:94,104,463） | 8、8、4 | 常駐記憶體大小；滿了就不記／不註冊 | 沒有紀錄 |
| 14 | `AP_TR_FRAMES`（ap.c:872） | 4 | 首幀 trace 筆數（只影響診斷） | 沒有紀錄 |
| 15 | `ap_pb_tag` DefaultScale 界限（ap.c:740） | ≤ 0xFFFF | 超過當 1:1 | 沒有紀錄 |
| 16 | `HEADER_VERSION`（build_slqs.py:46） | 20 | 寫進 loader-v4 檔頭 | 沒有說明 20 代表什麼 |

### 2.2 介面與估算用的（不進韌體幾何）

| 項目 | 值 | 查到什麼 |
|---|---|---|
| `WMIN / HMIN`（slqs.c:86-87） | 256 / 144 | 網頁版同值（dcres.html:227），沒有理由 |
| 格率容差 `same / ge_tol …`（slqs.c:371-378） | 5e-4 fps | 網頁版同值，沒有理由 |
| `asp_near`（slqs.c:2169） | 0.2 % | 沒有紀錄 |
| `DIVK[8]`（slqs.c:158） | 1,2,3,4,5,6,8,12 | 網頁版同值，沒有理由 |
| `N_MEM`、`N_CACHE`（slqs.c:80,85） | 8、4 | 沒有紀錄（網頁版的記憶不設上限） |
| lossless 幀大小的 `80×n + 80896`（slqs.c:998） | — | MB 筆記裡沒查到 |
| 引擎時間 `47/10000、46/100、2000 us`（slqs.c:1002） | — | MB 筆記裡沒查到 |
| 寫入時間的 `+510 us`（slqs.c:1010） | — | 沒查到 |
| MB/s 近似旗標 `dl > 750`（slqs.c:1977） | 75 % | 沒有紀錄 |
| `SCAN_SHOW_US`（slqs.c:1465） | 30 s | 沒有紀錄 |
| QR 解碼影像界限（slqs.c:1578） | 64..2048 px | 沒有紀錄 |
| 選單 FPS 超過 50 列時丟哪些（slm_runtime.h:61-64） | 丟配方最高點 | 沒有紀錄 |
| `ap_glyph_want`（ap.c:692） | ≤ 9999 | 沒有紀錄；功能預設關 |
| `AP_E_REENTER`（ap.h:56） | −10 | 宣告了但沒有任何地方回傳 |

### 2.3 有紀錄，但不是 Bei 的決定，也沒有量測（在表裡標「僅註解」或「移植」）

| 項目 | 值 | 紀錄怎麼寫 |
|---|---|---|
| `APC_PPM_TOL`（ap_calc.c:31） | 50 ppm | AD:229「50 ppm 是我定的」、AD:348「未問、照建議」 |
| 載體挑法 `apc_carrier`（ap_calc.c:146） | 不慢於所選的最慢原廠格率 | AD:163 是提案；Bei 只定了「自動設載體」（AD:347） |
| 16:9 判定與 DefaultScale 的門檻 | 0.5 %、limit_denominator(1000) | 從 isp_custom.py 帶過來，那邊也沒有理由 |
| `APC_BLV_BASE`（ap_calc.c:96） | 1012 起 16 格 | 註解只說 225 段裡看到 1021..1024 |
| `KNOWN_H` 吸附（core.c:689） | ±4 | isp_formula.py 註解 |
| `zr()`（core.c:840） | 0.2 % | quality.py 註解 |
| `CD_Q_CROP_FOV`、`CD_Q_VCROP`（core_data.h:29-31） | 1.5 %、12 列 | quality.py 註解 |
| CS 狀態 `6`（ap.c:1715） | 6 | RES-Custom 同寫法，「6」的意義沒有紀錄 |
| lossless bpp（slqs.c:987） | 5.0 / +2 / +1.5 | 註解說照 MB v2；MB:12 現在寫的式子是 4.7 + 0.5·log2(ISO/100)…，兩邊不同 |
| SSD cluster（slqs.c:974） | 524288 | MB:212 寫 1 TB 才是 512 KiB，≤ 512 GiB 是 256 KiB |
| `AP_DEFC_WORDS`（ap.c:77） | 0x4000 | 只量過 Bei 那一台（14454 字）；別台缺陷多的話會退回原廠表 |
| `BOOT_*`（slqs.c:2347-2354） | 100 ms、5、1.5 s、20、28、0x800 | validation README 有設計說明，沒有量測 |
| 初始 S（slqs.c:2569） | HD、÷3、59.94 | 網頁版的初始值，沒有理由 |
| `SLM_ROWS`（slm_state.h:4） | 50 | menu_lists.py 同值，沒有理由 |

## 3. 位元深度切換

Bei 問「控制位元深度切換表的參數有沒有列出來」：之前沒有，這一節就是。

先講三件事：
- **哪個尺寸／格率／媒體允許哪個位數**是原廠韌體的限制表，另外在 `notes/BIT_DEPTH_RULES.md` 研究（今天那個檔還不存在）。這裡不重複，只列 Sensor Lab 自己用到的參數。
- Sensor Lab **沒有碰**原廠的位數清單類別。RES-Custom 在 `C04A13E4` 有一個 bitclass gate（RC ogc_shims.S:636），Sensor Lab 的 `AP_SITES` 沒有這個點；BD「Live checks」第 4 點也寫原廠 normaliser（`bitnorm`）沒有移植。所以某些載體下原廠會不會把位數改回去，現在不知道。
- 8／10-bit（0.0.3test）與 FORMAT 轉盤（0.0.4test）在筆記裡**只有離線驗證**：BD 的「Live checks (not done)」沒有後續紀錄；AGENT_BRIEF 引用的 `validation/20261108-format-dial/` 不存在（存在的是 `validation/20261108-bitdepth-mov/`）。

### 3.1 一條線看完

1. 選單 BIT 列或 QS FORMAT 轉盤寫**原廠設定** `MV_DNGQuality`（列值 0/1/2）。
2. 原廠轉換表 `C2E401CC` 把列值換成 `eRawBitType` 4/3/0，setter `C04AAE08` 存進設定。
3. 開 LV 或開錄時，`FUN_c043b828` 讀 `eRawBitType`，選路線表 TAB1／TAB2／TAB3，交給 picker `C043CCF8`。
4. Sensor Lab 的 `H_PICK` 在三張表都回同一個 entry（同一個虛擬 mode），並記下 `pick_bits` = 8／10／12。
5. `H_CANVAS` 依 `pick_bits` 寫 canvas 的平面碼（+0x80／+0x84）。**感光元件讀出與 AD 不變，位數是 ISP 丟掉的。**
6. `pick_bits == 12` 時，錄 12 還是 14 由配方決定：只有 1:1 的 14-bit AD 配方錄真 14-bit。

### 3.2 原廠設定與寫入路徑

| 名稱（檔:行） | 值 | 用途 | 依據 | 可信度 |
|---|---|---|---|---|
| `MV_DNGQuality`（原廠 GUI 變數；slqs.c:562） | 0 = 8 bit、1 = 10 bit、2 = RAW bit | 選單 BIT 列的列值；QS 寫完 setter 後也貼這個值讓選單同步 | BD:71-75 [驗 decomp]；SPEC「FORMAT 轉盤直接選位數」Bei 11-08 | 韌體事實 |
| `eRawBitType`（原廠設定值） | 4 = 8-bit、3 = 10-bit、其他 = 12-bit 路線 | 原廠真正存的位數；picker 靠它選表 | DEC blk_c04.c:40288-40295（`param_2 + 0x20 == 4` → TAB1、`== 3` → TAB2、else TAB3）；RC ogc.c:63 | 韌體事實 |
| 原廠轉換表（只在 slqs.c:553 的註解） | `C2E401CC`：列 0/1/2 → 4/3/0 | 列值 → eRawBitType；Sensor Lab 不讀這張表，`depth_set` 把對應寫死 | BD:72（converter `FUN_c06bd770`）[驗 decomp]；我沒有自己讀這張表 | 韌體事實 |
| `BIT_SET` (slqs.c:557) | 0xC04AAE08 | 選單 BIT 列的原廠 setter（MenuAction_w71c1 v74 = FUN_c005bef0(settings, type, 0)） | BD:72-73；DEC blk_c04.c | 韌體事實 |
| `BIT_POST` (slqs.c:558) | 0xC0593F30 | 貼 `MV_DNGQuality` 進 GUI 佇列（QS 的 GUI 沒訂閱它） | BD:73-74；RC ogc_files.c | 韌體事實 |
| `AP_BIT_GET` (ap.c:38) | 0xC005BF28 | (settings) → eRawBitType | BD:39；DEC blk_c04.c | 韌體事實 |
| `ap_raw_bits()` (ap.c:2000-2004) | 4→8、3→10、其他→12 | 讀原廠位數（「12」也代表 14） | 同 FUN_c043b828 的規則 | 韌體事實 |
| `depth_set()` (slqs.c:559-566) | 8 → setter(4)＋貼 0；10 → setter(3)＋貼 1；其他 → setter(0)＋貼 2 | QS FORMAT 轉盤寫位數；寫完清快取，下一次讀回（原廠可能留別的值） | BD 0.0.4test 節；SPEC 11-08；沒上機 | 韌體事實 |
| `depth_now()` (slqs.c:542-551) | 8／10／12 | 每個版面讀一次原廠位數；變了就丟掉 defaultPick 的 memo | BD「What changed」 | 韌體事實 |
| `st.md_force` 位元 16..23 (slqs.c:229, 545) | 0 = 讀韌體；8／10／12 = 強制 | 只給離線測試（sq_test 11） | BD | 結構 |
| `list = {0x19, 0x1E}` (ap.c:1907) | EXCL_FRAMERATE、EXCL_BITDEPTH | 設完載體後請原廠重算**格率與位數**兩個清單類別 | RC ogc.c:78-79, 544-546 | 移植 |
| 選單 BIT 列（menu/menu_lists.py:38-40，不在這次清冊的檔案裡） | `BIT_ROWS` = 8 bit、10 bit、RAW bit，三列都可選 | 原廠列，值 0/1/2 直接寫原廠變數 | SPEC（第一版 8／10 反灰，Bei 10-29）→ 0.0.3test 可選（Bei 11-08） | Bei 決定 |

### 3.3 路線表與 picker

| 名稱（檔:行） | 值 | 這張表是什麼 | 依據 | 可信度 |
|---|---|---|---|---|
| `AP_TAB1` (ap.c:36) | 0xC0BE5810 | CinemaDNG **8-bit** 路線表（eRawBitType 4）；profile id 131 起 | DEC blk_c04.c:40288-40289；BD 表 | 韌體事實 |
| `AP_TAB2` (ap.c:37) | 0xC0BE59B0 | CinemaDNG **10-bit** 路線表（eRawBitType 3）；profile id 151 起 | DEC blk_c04.c:40291-40292；BD 表 | 韌體事實 |
| `AP_TAB3` (ap.c:35) | 0xC0BE5B50 | CinemaDNG **12-bit** 路線表（其他值）；profile id 171 起；14-bit 也走這張 | DEC blk_c04.c:40295；BD 表 | 韌體事實 |
| `AP_TABS` (ap.c:39) | 0xC0BE4990 | **待機**表（MOV*／MAG* 鍵），跟位數無關；CinemaDNG 待機其實問 TAB3 那一類（live 10-30） | AD:376、AD §14 | 上機量測 |
| 三張表的關係 | 各 26 個 key；同一個 key 在三張表用**同一個感光元件 mode**，只有 profile 不同 | 所以一個 slot 可以服務三種位數 | BD 表 [驗]（test_apply `test_stock_cdng_tables_share_the_sensor_mode_per_key`；我沒有跑）；例外：12-bit 的 FHD120CROP／FHD100CROP 用 mode 132／133 | 韌體事實 |
| 表的第一個字 | TAB1/2/3 = 5；TABS = 1 | entry 的類別欄（我們的 `entry[0] = 5`、`sentry[0] = 1`） | IMG（今天讀到 5、5、5、1） | 韌體事實 |
| `H_PICK` (ap.c:168, 1113-1145) | 站點 C043CCF8 | 表是 TAB1/2/3 且 key 尾碼 = 載體 → 交我們的 entry、記 `pick_bits`；待機表的 MOV* → 交 `sentry`；其餘原廠 | RC；AD:200；BD；IMG✓ | 韌體事實 |
| `ap.pick_bits` (ap.c:510, 1127) | 0／8／10／12 | 最後一次交出 entry 的表的位數；`H_CANVAS`、`H_BLK`、`H_BLV` 都看它 | BD | 韌體事實 |
| `ap.low_picks` (ap.c:510, 1128) | 計數 | 從 TAB1／TAB2 交出的次數 | BD | 結構 |
| `ap_status.rec_bits / low_picks` (ap.h:92-94) | = 上面兩個 | 給 sq_test 17 讀 | BD | 結構 |
| `AP_BASE_PID` (ap.c:33) | 171 | 三種位數都用 12-bit 的 profile 171 當基底列，再蓋平面碼 | ISPC `BASE_ID`；BD | 移植 |

### 3.4 平面碼（真正決定 DNG 位數的字）

| 名稱（檔:行） | 值 | 用途 | 依據 | 可信度 |
|---|---|---|---|---|
| canvas `+0x80 / +0x84`，12-bit (core.c:757) | 7 / 7 | 12-bit 平面碼 | ISPF:43 `PLANE` R7；BD（profile 171 = 7/7）[驗 native gather] | 韌體事實 |
| 同上，14-bit (core.c:758) | 7 / 8 | 14-bit 平面碼（只有 `spec.bits == 14`） | ISPF:43；notes/RWZM_14BIT_CHECK.md | 上機量測 |
| 同上，10-bit (ap.c:1175；core.c:756) | 10 / 9 | 10-bit：`pick_bits == 10` 時 `H_CANVAS` 蓋掉公式的值 | BD（profile 151 = 10/9）[驗 native gather]；沒上機 | 韌體事實 |
| 同上，8-bit (ap.c:1175；core.c:755) | 10 / 10 | 8-bit：同上 | BD（profile 131 = 10/10）[驗 native gather]；沒上機 | 韌體事實 |
| 蓋平面碼的條件 (ap.c:1174) | `!sb && (pick_bits == 8 \|\| pick_bits == 10)` | 只蓋錄影 canvas，不蓋 MOV 表待機那份 | BD「What changed」 | 僅註解 |
| 未驗的風險 | — | 原廠只把 8／10 的平面碼配自己的 12-bit AD mode；配 14-bit AD 或 11-bit fast AD 的讀出會不會取對位元，沒有證據 | BD「Live checks」第 1 點，標 [推] | 無依據 |

### 3.5 12 與 14 的規則（原廠位數 = RAW bit 時）

| 名稱（檔:行） | 值 | 用途 | 依據 | 可信度 |
|---|---|---|---|---|
| `cd_ro[].bits`、`cd_qual[].bits/ad` (core_data.h:33,155) | 12／14；AD 11／12／14 | 讀出 key 的 AD 位數；AD 11 = fast 讀出、平面仍是 12 | RCFG；QPY `ad_of` | 移植 |
| META +0x3C (core.c:437-439) | 12→0、14→1 | mode 列的位數旗標；決定 DMA 每行字數與黑位 | MR；ap.c:929 註解 | 移植 |
| 14→12 容器 (ap_calc.c:302-303) | AD 14 且（zoom ≠ 1024 或有 CRCT bin）→ `spec.bits = 12` | 經 RWZM／CRCT 的 14-bit 只有 12-bit 內容，所以用 12-bit 容器 | notes/RWZM_14BIT_CHECK.md（766 幀）；SPEC「錄的位數」Bei 10-30；AGENT_BRIEF「14-bit product policy」（live 10-30） | 上機量測 |
| `apc_out.rec14` / `ap_slot.rec14` (ap_calc.c:304) | `spec.bits == 14` | 這個 slot 是真 14-bit | 同上 | 上機量測 |
| `rec_bits()` (slqs.c:534-537) | 同一條規則的 QS 版 | FORMAT 小字、MB/s、defaultPick 用 | SPEC 10-30 | Bei 決定 |
| `out_bits()` (slqs.c:569-573) | 原廠 12 → `rec_bits`；8／10 → 原廠值 | 實際錄的位數 | BD；SPEC 11-08 | Bei 決定 |
| `H_BLK6 / H_BLK` (ap.c:185-186, 1334) | 站點 C02CA1C0／C02CA21C；條件 `rec14 && 錄影 entry 被選 && pick_bits == 12` → 回 14 | 真 14-bit DNG 的 BlackLevel 要用 14-bit 尺度（原廠會寫 256 配 16383 白位） | notes/RWZM_14BIT_CHECK.md §1；BD（8／10 維持原廠黑位）；IMG✓ | 上機量測 |
| `H_BLV` (ap.c:237, 1343-1358) | 只在位數 12／14、我們的配方、TAB3 | BlackLevel 數值修正；8／10-bit 不修 | validation/20261116-blk-snap/LOG.md | 上機量測 |
| `blv_bits`、`blv_tab[16]` (ap_calc.c:314-317) | 位數 = `spec.bits`；14：(ped−1024)×1024；12：×256，1:1 再 −384 | 修正表（每個配方一張） | LOG.md:66,98 | 上機量測 |
| R15 (core.c:796) | 14-bit 且光柵寬 > 4192 → HMAX ≥ 911 | 14-bit 寬幅的行時間下限 | isp-lab STATUS_20261028.md:12 | 上機量測 |
| `cd_ro[].hmin`（14-bit key） | 870 | 14-bit 讀出的 HMAX 下限（12-bit 是 445／400／340／330） | RCFG | 移植 |
| `ap_ff_arm` (ap.c:929) | fmt 0 → 12、1 → 14，其他不 arm | 首幀檢查只認 12／14；8／10-bit 只會 `ff_skips++` | BD「Interplay」 | 僅註解 |
| `dpick_before` 第 2 步 (slqs.c:597) | `out_bits` 高的優先 | 預設配方比的是**錄的**位數；原廠 8／10 時這一步永遠平手 | SPEC「配方預設」Bei 10-29、10-30 | Bei 決定 |

### 3.6 QS 顯示、MB/s、QR、回放

| 名稱（檔:行） | 值 | 用途 | 依據 | 可信度 |
|---|---|---|---|---|
| FORMAT 選項 (slqs.c:2076-2079) | `8bit`、`10bit`、`<配方自己的>bit`、`MOV`（灰） | 框在目前的原廠位數 | SPEC 11-08 | Bei 決定 |
| `depth_idx()` (slqs.c:567) | 8→0、10→1、其他→2 | 選項索引 | SPEC 11-08 | Bei 決定 |
| FORMAT.adj (slqs.c:2260-2263) | 一次一格、兩端停 | 轉盤 | SPEC 11-08 | Bei 決定 |
| FORMAT 小字 (slqs.c:1971) | `out_bits` + "bit" | 顯示錄的位數；ADC 格仍顯示 AD 位數 | SPEC 10-30 | Bei 決定 |
| MB/s 的 `b` (slqs.c:985) | `out_bits` | 未壓縮／lossless 估算 | SPEC 10-30；BD | Bei 決定 |
| `ll_no` (slqs.c:999) | 8-bit → lossless 不可用 | Lossless 只收 10／12-bit（control.c） | BD「Interplay」；BD 也寫同一檢查拒絕 14，這裡沒處理（open question 5） | 僅註解 |
| QR 欄位 `AD` (QF 8) | 0／1／2 = 11／12／14 | 碼裡是 AD 位數；**不帶原廠位數設定** | SPEC 10-30；BD | Bei 決定 |
| 回放位數 enum (ap.c:777) | 8→4、10→3、其他→0 | 比對 player 物件的位數欄 | 同 eRawBitType | 韌體事實 |
| `AP_PB14_EN` (ap.c:91) | 0 | 14-bit 片段走 12-bit 路線表，之後 canvas 碼改 8 | validation/20261102-playback-raw14-fix | 上機量測 |
| 回放 canvas 碼 (ap.c:820) | 14-bit → +0x80 低位元組 = 8 | 14-bit 回放的平面碼 | 同上 | 上機量測 |
| `H_PBRAW14` (ap.c:208, 1402-1415) | 站點 C01CE450 | 原廠把 plane 8 當 RAW12 讀；改成 14 | 同上；IMG✓ | 上機量測 |
| `ap_pb_blocked` (ap.c:793) | 位數 0／8／10／12 才放行 | v1 回放：14-bit 會被原廠當 RAW8 | 註解；PD | 僅註解 |

### 3.7 這一節沒有的東西

- 原廠的位數限制表（哪個尺寸／格率／SD 或 SSD 可以選哪個位數）：看 `notes/BIT_DEPTH_RULES.md`（研究中）。
- 8／10-bit 的 DNG 實測（BitsPerSample、WhiteLevel、BlackLevel、mod-4 檢查）：沒有紀錄。
- 原廠 normaliser 在哪些載體會改位數：沒有紀錄。

## 4. 全表

### 4.1 `apply/ap.h`

| 名稱（檔:行） | 值 | 用途（管什麼／錯了會怎樣） | 依據 | 可信度 |
|---|---|---|---|---|
| `AP_ABI` (ap.h:24) | 3 | `ap_sel`／`ap_status` 的介面版本；對不上 `ap_request` 回 `AP_E_ABI`、不套用 | 註解列出 2→3 的沿革（v0.7.26test 加首幀計數）；AD §12.1 記 ABI 2 | 僅註解 |
| `AP_MEM_BYTES` (ap.h:97) | 0x37000 | `struct ap` 的常駐記憶體大小（含 veneer 程式碼）；太小 `ap_init` 回 `AP_E_ABI`，太大白佔 sup 區塊 | `_Static_assert(sizeof(struct ap) <= AP_MEM_BYTES)` (ap.c:525)；沿革 DVM:29（0x16000→0x36000）＋註解（+0x1000 trace） | 結構 |
| `ap_sel.bytes, abi` (ap.h:32) | sizeof, 3 | 介面檢查 | 同 `AP_ABI` | 結構 |
| `ap_sel.valid` (ap.h:33) | 0/1 | 0 = 沒有配方 → 回原廠 | AD §11.3 | 僅註解 |
| `ap_sel.fmt` (ap.h:34) | 0 = CinemaDNG | 非 0 → `AP_E_FORMAT`、回原廠 | SPEC「FORMAT 固定 DNG、MOV 反灰」(Bei 10-29) | Bei 決定 |
| `ap_sel.dcw, dch, rw, rh` (ap.h:35) | px | DC 裁切與 RES；餵 `core_qualities_tol` | SPEC DC／RES 節 (Bei 10-29) | Bei 決定 |
| `ap_sel.key, hbin, vbin` (ap.h:36) | 索引 / 1,3 | 指定配方（讀出 key＋CRCT bin）；找不到 → `AP_E_RECIPE` | AD §11.3；配方定義 QPY | 移植 |
| `ap_sel.hm` (ap.h:37) | HMAX | 只做核對（要等於配方的 hm），不同 → `AP_E_RECIPE` | 註解 "its HMAX (checked)" | 僅註解 |
| `ap_sel.vmax` (ap.h:37) | VMAX | 所選格率的 VMAX；超出 `vmin_lo..CD_VMAX_MAX` → `AP_E_RECIPE` | `CD_VMAX_MAX` 見 4.4 | 移植 |
| `ap_sel.fps_n, fps_d` (ap.h:38) | 有理數 | 使用者選的格率；決定載體與 DNG FrameRate | AD §11.4、§12.4 | Bei 決定 |
| `ap_sel.kh, kv, km` (ap.h:39) | 0..5, 0..5, 0/1 | CRCT 核與 SOFT/STD；超界 → `AP_E_RECIPE` | SPEC「ISP bin 的選項／模式」(Bei 10-29)；RC ogc_binfilt.c | Bei 決定 |
| `ap_sel.standby` (ap.h:40) | 1 | 待機也跑我們的讀出；0 → `AP_E_STANDBY` | AD:346 Bei 10-29「當然要啊」；AD §14 | Bei 決定 |
| `AP_OK / AP_IDLE / AP_PENDING` (ap.h:46) | 0 / 1 / 2 | 回傳碼：完成／無事／欠著 | ap.h 檔頭契約 | 結構 |
| `AP_E_ABI` (ap.h:47) | −1 | 結構大小或 ABI 不合 | 註解 | 結構 |
| `AP_E_HOOKS` (ap.h:48) | −2 | hook 點不是原廠字或 claim 被拒：一個都不裝 | ap.c:1619-1634 | 結構 |
| `AP_E_NOTREADY` (ap.h:49) | −3 | mode 描述表還沒建（第一次 LV 前）；會重試 | ap.c:1820 | 結構 |
| `AP_E_RECIPE` (ap.h:50) | −4 | 配方不在 `core_qualities_tol` 的清單或 HMAX 不合 | ap_calc.c:276-282 | 結構 |
| `AP_E_CORE` (ap.h:51) | −5 | `core_quality_plan`／`core_smc_create` 拒絕（detail=CORE_E_*） | ap_calc.c:283-287 | 結構 |
| `AP_E_ISP` (ap.h:52) | −6 | `core_isp_plan` 拒絕（detail=ISP_WHY_*） | ap_calc.c:320 | 結構 |
| `AP_E_RATE` (ap.h:53) | −7 | 原廠格率 setter 沒收下載體 | ap.c:1910-1917 | 結構 |
| `AP_E_FORMAT` (ap.h:54) | −8 | 不是 CinemaDNG | ap.c:1818 | 結構 |
| `AP_E_BUSY` (ap.h:55) | −9 | 提交當下正在錄影／XMP／MOV 寫入 | ap.c:1893 | 結構 |
| `AP_E_REENTER` (ap.h:56) | −10 | 宣告了但 ap.c 沒有任何地方回傳它 | grep ap.c：無使用 | 無依據 |
| `AP_E_STANDBY` (ap.h:57) | −11 | 待機跑不了該讀出（路線閘門）→ 原廠 | AD §14（v0.7.1test HD 2K 11b 3x2 開錄凍結，live2 item 14） | 上機量測 |
| `ap_status.armed, active, cur, mode_id, pid` (ap.h:64-65) | — | 狀態：hook 已裝、哪個 slot 生效、它的虛擬 mode／profile id | ap.c:2032-2033 | 結構 |
| `ap_status.result, detail` (ap.h:66) | — | 上次提交的結果與細節碼 | ap.c:2034 | 結構 |
| `ap_status` 計數器：`commits, refusals, lv_reloads, owed, picks, lookups, canvases, recrates, standby_picks, carrier, carrier_sets, fast, commit_us, gated, blacks` (ap.h:67-73) | — | 診斷用（sq_test 17 讀）；不影響行為 | ap.c:2035-2040 | 結構 |
| `ap_status.defc, defc_builds, defc_skips, defc_loads, defc_last` (ap.h:74-78) | −6..1 | 缺陷表換算狀態；`defc_last` 的負碼說明為何沒建 | DVM；ap.c:1676-1704 | 結構 |
| `ap_status.first_arms, first_skips, first_checks, first_intact, first_ok, first_miss` (ap.h:80-85) | — | 首幀 +1 列的檢查計數（只檢查、不修） | FFR；validation/20261104-first-frame-trace/README.md | 結構 |
| `ap_status.trace_n, trace_lost` (ap.h:86) | — | 首幀 trace 筆數／滿了丟掉的 | 同上 | 結構 |
| `ap_status.resync_calls, resync_skips, resync_us, resync_seen, resync_ours` (ap.h:87-91) | — | REC 開始 resync 的計數（產品中 `AP_RESYNC`=0，只數不做） | validation/20261104-resync-review | 結構 |
| `ap_status.rec_bits` (ap.h:92) | 0/8/10/12 | 最後一次 picker 回答的 CDNG 表位數（= `pick_bits`） | BD「What changed」 | 韌體事實 |
| `ap_status.low_picks` (ap.h:94) | — | 從 TAB1/TAB2 回答的次數 | BD | 結構 |
| `ap_pb_ctl which 0` (ap.h:116) | 0/1/2，預設 1 | 回放 canvas 模式：0 關、1 開、2 只在有 slot 生效時 | PD；ap.c:1615 | 僅註解 |
| `ap_pb_ctl which 1` (ap.h:117) | 預設 0 | HUD 尺寸圖塊實驗開關 | ap.c:1465 註解（v0.7.22test：關才是產品） | 僅註解 |
| `ap_pb_ctl which 2` (ap.h:117) | 預設 0xFFFFFFFF | 非原廠片段的 PB_Resolution 值；slm_runtime.h 設成 `AP_PB_PAGE_FRAME` | slm_runtime.h:357；Bei 11-03 choice c（註解） | Bei 決定 |
| `ap_pb_ctl which 3` (ap.h:118) | 預設 1 | 准入守門：只放行驗證過標頭的選中片段；0 是舊診斷路徑 | PD:31-33 | 僅註解 |

### 4.2 `apply/ap.c`

#### 4.2.1 韌體位址與常數（#define）

| 名稱（檔:行） | 值 | 用途（管什麼／錯了會怎樣） | 依據 | 可信度 |
|---|---|---|---|---|
| `AP_IMAGER` (ap.c:30) | 0xC343B588 | IMX410 物件：+0 mode 描述表、+4 目前 mode；錯了七張表的基底全錯 | RC ogc_layout.py 同位址；DEC blk_c03.c；research/…/CAMERA_STATE_SOURCES.md | 移植 |
| `AP_HOLDER` (ap.c:31) | 0xC343B67C | 暫存器紀錄 holder（+0 → {base,count}）＝REG 表基底 | RC test_v3_rescustom.py 同位址；imx410-lab MODE_TABLES_CONSUMERS.md | 移植 |
| `AP_MAPPING` (ap.c:32) | 0xC0BD05D4 | profile id → profile 列；取 171 與 5 的基底列 | RC 同位址；open-gate IMX410_FULL_DESIGN.md；DEC blk_c04.c | 移植 |
| `AP_BASE_PID` (ap.c:33) | 171 | 錄影 canvas 的基底 profile（公式的字蓋在它上面）；換別的列，公式沒驗過 | ISPC `BASE_ID`；BD 表：171 = 原廠 12-bit CDNG profile（plane 7/7）[驗 native gather] | 移植 |
| `AP_LV_MGR` (ap.c:34) | 0xC375D840 | LV 管理者：+8 目前 canvas（H_GS 用） | RC 同位址；open-gate LV_PROFILE_SELECTION.md | 移植 |
| `AP_TAB3` (ap.c:35) | 0xC0BE5B50 | picker 路線表，12-bit（eRawBitType 其他值） | DEC blk_c04.c:40295（FUN_c043b828 else 分支）；RC ogc.c | 韌體事實 |
| `AP_TAB1` (ap.c:36) | 0xC0BE5810 | picker 路線表，8-bit（eRawBitType 4） | DEC blk_c04.c:40288-40289；RC ogc.c:63 | 韌體事實 |
| `AP_TAB2` (ap.c:37) | 0xC0BE59B0 | picker 路線表，10-bit（eRawBitType 3） | DEC blk_c04.c:40291-40292；BD | 韌體事實 |
| `AP_BIT_GET` (ap.c:38) | 0xC005BF28 | (settings) → eRawBitType；`ap_raw_bits` 用 | BD:39；open-gate IMX410_FULL_DESIGN.md；DEC blk_c04.c | 韌體事實 |
| `AP_TABS` (ap.c:39) | 0xC0BE4990 | picker 待機表（MOV*／MAG* 鍵）；認待機 LV 啟動 | AD:376；ISPC；open-gate LV_PROFILE_SELECTION.md | 韌體事實 |
| `AP_SBASE_PID` (ap.c:40) | 5 | 待機虛擬 profile 的基底列（原廠待機 profile 5） | AD §12.2；ISPC `PREV_PROFILES[0]` | 移植 |
| `AP_FR_SET` (ap.c:41) | 0xC005C0B8 | 原廠格率 setter (settings, enum, 0)；設載體 | AD §12.4；open-gate HSW_240FPS_MODE12.md；DEC | 韌體事實 |
| `AP_EXCL_MGR` (ap.c:43) | 0xC049EC58 | 取格率／位數清單類別管理者 | RC ogc.c:76 | 移植 |
| `AP_EXCL_RECOMPUTE` (ap.c:44) | 0xC049EE78 | 重算清單類別（設完載體後） | RC ogc.c:77、ogc_virtual.c:151-152 | 移植 |
| `list = {0x19, 0x1E, ~0}` (ap.c:1907) | EXCL_FRAMERATE, EXCL_BITDEPTH | 要重算的兩個清單：格率、**位元深度** | RC ogc.c:78-79, 544 | 移植 |
| `AP_ICACHE` (ap.c:45) | 0xC000EABC | 清 I-cache（改時脈字之後） | ISPC `_flush`；research BOOT_BANNER.md | 移植 |
| `AP_CLK_SITE` (ap.c:46) | 0xC0189440 | >99 fps 時脈閘的 Thumb movw 字 | RC（CLK0）；AD §12.3；IMG✓ | 移植 |
| `AP_CLK_STOCK` (ap.c:47) | 0x2C49F241 | 該處原廠字（claim 核對用） | IMG✓（0xC0189440 = 2C49F241） | 韌體事實 |
| `AP_CLK_OPEN` (ap.c:48) | 0x7CFFF64F | movw ip,#0xffff：把閘門打開；只在 fast slot 生效時寫 | RC build_v3_rescustom CLK0（註解）；AD §12.3 | 移植 |
| `AP_GET_OBJ` (ap.c:49) | 0xC0057AE8 | 取 settings 物件 | RC；BD:71；DEC | 移植 |
| `AP_GET_FMT` (ap.c:50) | 0xC005BE90 | (settings) → 0 = CinemaDNG | RC；open-gate FLAG_AND_PICKER_DISAGREE.md | 移植 |
| `AP_CINE` (ap.c:51) | 0xC0058340 | (settings) → CinemaMode，0 = STILL | 註解「screenflip flip.c」；research/ui/CUSTOM_QS.md；DEC | 僅註解 |
| `AP_FR_GET` (ap.c:52) | 0xC005C0F0 | (settings) → 格率內部 enum（載體） | RC；AD | 移植 |
| `AP_CAMSCH1 / AP_CS_GET / AP_CS_SET` (ap.c:53-55) | 0xC0207188 / 0xC0207440 / 0xC02073B8 | LV 停／起前後的相機狀態取／設 | RC ogc_virtual.c:105-109；ISPC | 移植 |
| CS 狀態 `6` (ap.c:1715,1721) | 6 | LV 停之前先把狀態設成 6，之後還原 | RC ogc_virtual.c:105 同寫法；「6」的意義沒有紀錄 | 移植 |
| `AP_LV_HOLDER / AP_LV_STOP / AP_LV_START` (ap.c:56-58) | 0xC0423C48 / 0xC0423D28 / 0xC0423C88 | 取 LV holder、停 LV、起 LV（提交交易） | RC；ISPC；open-gate OG_BOOT_RESTORE_STABILITY_REVIEW | 移植 |
| `AP_DCACHE` (ap.c:59) | 0xC000E91C | 清 D-cache | 記憶 firmware-file-read-idiom；RC；DEC | 移植 |
| `AP_TICK_US` (ap.c:60) | 0xC002B6E0 | 韌體微秒 tick | AD；research HDMI_RAW_FORMAT.md 等 6 篇；DEC | 韌體事實 |
| `AP_MOV_SELECTOR / AP_MOVREC_SEL21 / AP_MOVREC_DEFAULT` (ap.c:61-63) | 0xC347D1D4 / 0xC3476609 / 0xC347E08F | 錄影中旗標（selector==0x21 選哪一個位元組） | RC ogc.c `ap_busy`；記憶 movie-recording-flag-selector | 移植 |
| `AP_XMP_FOBJ` (ap.c:64) | 0xC358E140 | XMP 檔案物件（非 0 = 忙） | RC ogc.c | 移植 |
| `AP_MOV_ACTIVE` (ap.c:65) | 0xC35A952C | MOV writer 活動旗標 | RC test_v3_rescustom.py | 移植 |
| `AP_DEFC_CTX` (ap.c:72) | 0xC343A66C | c030e2a0／c0310740 的第一個參數 | DVM；imx410-lab DEFECT_CORRECTION.md | 韌體事實 |
| `AP_DEFC_BUFP` (ap.c:73) | 0xC343A71C | → flash 缺陷緩衝；0 = 還沒載入 | DVM:24 | 韌體事實 |
| `AP_DEFC_DIR` (ap.c:74) | 0x16000 | 緩衝內目錄位移（+0 valid、+4 n、+8 ids[64]、+0x88 sizes） | DVM:24 | 韌體事實 |
| `AP_DEFC_BYTES` (ap.c:75) | 0x40000 | 缺陷緩衝大小；用來算點清單區的邊界 | DVM；註解（partition 0xF） | 韌體事實 |
| `AP_DEFC_CONV` (ap.c:76) | 0xC0310740 | 韌體自己的缺陷表換算器 | DVM:42（對 Python 移植逐 u16 相同，5 個配方）；DEC | 韌體事實 |
| `AP_DEFC_WORDS` (ap.c:77) | 0x4000 | 每 slot 的換算表容量（u32）；來源表比它大 → −3、用原廠表 | DVM:29；註解：Bei 那台 1x1 表 0x61 = 14454 字（單機，別台沒量） | 上機量測 |
| 目錄上限 `nt > 64` (ap.c:1686) | 64 | 目錄表數上限 | 註解 `u16 ids[64]`（AP_DEFC_DIR 佈局） | 僅註解 |
| 結尾標記 `ff >= 4` (ap.c:1700) | 4 個 0xFFFF | 換算後的表必須有結尾標記才交出去，否則 −6 | 註解；DVM 未查到「4」 | 僅註解 |
| `AP_KEYBLD` (ap.c:80) | 0xC043BCBC | 回放 key 建立的回傳位址（H_PBNAME 認呼叫者） | RC ogc.c；PD；open-gate OG3K_PLAYBACK_PROFILE_CLASSES.md | 移植 |
| `AP_PB_BITS16` (ap.c:81) | 0xC05C1ED0 | 讀 TIFF SHORT（BitsPerSample） | PD；DEC blk_c05.c | 韌體事實 |
| `AP_PB_LONG` (ap.c:82) | 0xC05C1DB8 | 讀 TIFF LONG（寬／高） | notes/PLAYBACK_6K_HALFRES_RE.md；DEC | 韌體事實 |
| `AP_PB_PAIR` (ap.c:83) | 0xC05C1E40 | 讀 DefaultCropSize 對 | 只有註解；DEC 有此函式 | 僅註解 |
| `AP_TAG_READ` (ap.c:84) | 0xC00BA4D8 | 讀 RATIONAL 標籤（DefaultScale） | research HDR_READERS.md；DEC | 韌體事實 |
| `AP_TAG_SET` (ap.c:85) | 0xC00BA310 | IFD writer 的 setter（寫 DefaultScale 0xC61E） | notes/CPU_X2_DESIGN.md；research HDR_PRODUCERS.md | 韌體事實 |
| `AP_NBR_LOAD` (ap.c:86) | 0xC05E84D9 | 註冊 NBR 資源包（Thumb） | RC ogc_shims.S；fpsup-ui | 移植 |
| `AP_GUI_OBJECT` (ap.c:87) | 0xC37B7048 | GUI app 物件 | RC ogc_files.c；research UI_AND_STRINGS_BY_ADDITION.md | 移植 |
| `AP_PB_VAR_SET` (ap.c:88) | 0xC059F5C8 | 回放 notifier 的變數 setter | 只有註解；DEC 有此函式 | 僅註解 |
| `AP_PB_RES_NAME` (ap.c:89) | 0xC2DF65B0 | 字串 "PB_Resolution" 位址 | IMG✓（該處位元組 "PB_R…"） | 韌體事實 |
| `AP_PB_OWN_NAME` (ap.c:90) | 0xC2DF7C30 | 字串 "PB_OwnModel" 位址 | IMG✓（"PB_O…"） | 韌體事實 |
| `AP_PB14_EN` (ap.c:91) | 0 | 14-bit 片段交給韌體時的位數 enum（走 12-bit 路線表，之後 canvas 碼 8） | 註解（FUN_c043bc68 取 4/3/其他）；validation/20261102-playback-raw14-fix | 上機量測 |
| `AP_PB_RES_STOCK` (ap.c:93) | 0xFFFFFFFF | 「不改 PB_Resolution」的記號 | 內部約定 | 結構 |
| `AP_PB_TAGS` (ap.c:94) | 8 | 記住最近幾個片段的標籤（索引檢視會讀很多個） | 沒有任何筆記說明為何 8 | 無依據 |
| `AP_PB_RING_CAP` (ap.c:95) | 0x6F090/0x5EC = 300 | 回放描述表容量；到 300 就不再配置，避免寫出表外 | PD:19（C05C2D10 配 0x6F090 B、每項 0x5EC B；第 301 個寫出表外，明列為模型） | 韌體事實 |
| `AP_PB_MAX_AREA` (ap.c:101) | 3968×2634 | 回放准入的最大光柵面積；更大的片段在配置前拒絕（6K 曾凍結） | 註解：Bei 11-18「try it」；validation/20261118-og4k-play；PD:76（只是尺寸計算，未證明池夠） | Bei 決定 |
| `AP_PB_RAW_SETUP` (ap.c:102) | 0xC31DECCC | C01CDBE0 的 RAW 讀取設定基底（H_PBRAW14 認 r5） | PD；DEC blk_c01.c | 韌體事實 |
| `AP_TADD_STOCK` (ap.c:103) | 0x0282EB05 | 唯一 K_TADD 點被換掉的 Thumb add.w 字 | IMG✓（0xC01CE450） | 韌體事實 |
| `AP_GLYPHS` (ap.c:104) | 8 | 最多註冊幾個 HUD 尺寸圖塊（NBR 包不能回收） | 沒有筆記說明為何 8；功能預設關 | 無依據 |
| `AP_GLYPH_BYTES` (ap.c:105) | (6988+7)&~7 | 每個 NBR 包的位元組數 | pb_glyph.h:6 `AP_GLYPH_PACK_LEN`（pb_glyph.py 產生） | 結構 |
| `AP_VMID0` (ap.c:107) | 230 | 兩個虛擬 mode id（230、231）輪流 | RC ogc_layout.py:238；AD:56（<250 才有名稱槽、不是原廠 70 個 id、避開 0x99..0xB7）；AD:47 [驗 res-lab 20261014-parity-live] | 移植 |
| `AP_VPID0` (ap.c:108) | 74 | 虛擬 profile id：錄影 74/75、待機 76/77（+2） | RC ogc_layout.py:163,238（空的 class-0 mapping 槽 74..79）；AD:200,376 | 移植 |
| `AP_MAGIC` (ap.c:109) | "SLP1" | `struct ap` 有效記號 | 內部約定 | 結構 |
| `AP_ASPECT_ENUM` (ap.c:110) | 9 | 兩個比例點回 9；ratio getter 對 9 回我們的寬高比 | RC ogc_shims.S:303（"unowned enum 9"）；「>= 9 會 assert」只有註解 | 移植 |
| `Z_STRIDE / Z_FIELD` (ap.c:111-112) | 0x5C / 0x128 | 放大鏡表：列寬與描述表欄位 | RC ogc_layout.py:182 `ZOOM = (0x128, 0x12C, 0x5C)`；MR:19 | 移植 |
| `TB_FIELD[]` (ap.c:137) | 00,08,24,40,48,F4,00 | 七張 mode 表在描述表裡的欄位位移 | RC ogc_layout.py:167 `TABLES` | 移植 |
| `TB_STRIDE[]` (ap.c:138) | 0x20,100,0x28,0x38,0x14,0x68,0x288 | 七張表的列寬；錯了假索引落不到我們的列 | RC `TABLES`；export_core.py:113 核對 smc.STRIDE | 移植 |
| `BUF_BYTES(st)` (ap.c:139) | (st+32+7)&~7 | 每列緩衝＝列寬＋32 的對齊餘量 | RC ogc_layout.py:183 `BUF_SLACK = 32` | 移植 |
| `VW` (ap.c:284) | 22 字 | 一個 veneer 的大小（88 B，8 對齊） | `_Static_assert` (ap.c:526)；veneer 佈局註解 | 結構 |
| `AP_VENEER[14]` (ap.c:285) | ARM 機器碼 | 通用 veneer：存暫存器、8 對齊堆疊、呼叫 `ap_hook` | 註解逐字說明；記憶 arm-stack-alignment；test_apply（未執行） | 僅註解 |
| `AP_FF_WORDS` (ap.c:869) | 16（64 B） | 首幀 sentinel 長度（寫在 row 0 最後 64 B） | FFR:18 | 僅註解 |
| `AP_FF_RAS` (ap.c:870) | 0x4C | frame 結構裡 raster 的位移 | 註解（FUN_c0378a50）；validation/20261104-first-frame-trace | 韌體事實 |
| `AP_TR_FRAMES` (ap.c:872) | 4 | 每段錄影追蹤幾個完成／寫入 | 沒有說明為何 4 | 無依據 |
| `AP_TR_N` (ap.c:873) | 1+2×4+3 = 12 | trace 環大小 | `_Static_assert` (ap.c:879) | 結構 |
| `AP_TR_MAGIC / AP_TR_VER` (ap.c:874-875) | "SFTR" / 1 | trace 表頭 | 內部約定 | 結構 |
| `AP_TMR_BASEP` (ap.c:876) | 0xC30337F0 | → timer 區塊（timer5 計數 +0x54） | research PC_SAMPLER_HOOKPOINTS.md；DEC | 韌體事實 |
| `AP_TMR_EPOCH` (ap.c:877) | 0xC30781A4 | tick 的軟體 epoch | 同上 | 韌體事實 |
| trace 讀的暫存器 0x30100588/58C/590、0x30182210/2214/2218、0x301821E8/2280/2048 (ap.c:909,948,971) | — | TG frame／line／flags、BUFA1 DMA 狀態；只讀 | notes/FIRST_FRAME_DMA_START_RE.md；imx410-lab bufa1.py、VMAX_SOURCE.md | 韌體事實 |
| sentinel 種子 `0x5346F11E`、`0x9E3779B9` (ap.c:934) | — | 每段錄影的 xorshift 種子；任意常數 | 任意值，不需依據 | 結構 |
| `ap_ff_arm` 界限：`w <= 8192`、`rows 4..8192`、`(w*bits)&31 == 0` (ap.c:931) | — | sentinel 位址算得出來才 arm；不合就 `ff_skips++`（只影響診斷） | 8192 沒有紀錄；fmt 0/1 = 12/14-bit 字數見註解 FUN_c0630e90 | 無依據 |
| `AP_RS_IMGR` (ap.c:1013) | 0xC0322E48 | 取 imager 物件 | imx410-lab ISO_MODE_SWITCH.md；research CRCT_PATH_SELECTOR_SOLVED.md | 韌體事實 |
| `AP_RS_V27` (ap.c:1014) | 0xC0325110 | IMX410 v27(obj, suspend) | FFS:66 | 韌體事實 |
| `AP_RS_PERIOD` (ap.c:1015) | 0xC0125CA9 | 幀週期（us），v27 自己的 guard | FFS:66 | 韌體事實 |
| `AP_RS_VD` (ap.c:1016) | 0xC01269A9 | 等下一個 VD | notes/FIRST_FRAME_DMA_START_RE.md | 韌體事實 |
| `AP_RS_MIN_US` (ap.c:1017) | 15000 | 幀週期 ≤ 15 ms 時 v27 不動作 → 計為 skip | FFS:66（C0125CA8() > 15000 才執行） | 韌體事實 |
| `AP_RESYNC` (ap.c:1020) | 0 | REC 開始的感光元件 pause/resume 產品中關閉 | validation/20261104-resync-review（沒看到修好，REC 開始多 50–80 ms） | 上機量測 |
| `AP_CLASS_MAX[6]` (ap.c:605) | {7,3,1,5,2,6} | FUN_c04a1120 的 6 個清單類別各自允許的最快格率 enum；H_FRCLASS 用它挑「剛好放得下載體」的類別 | 註解稱「res-custom class_max」；RC 目錄 grep `class_max`／此數列都找不到；RC ogc_shims.S:629 只有 gate 本身 | 無依據 |
| `ap_rank(0)` (ap.c:600) | 1500 | 隱藏的 15 fps enum 的 rank | RC ogc_layout.py:295 `RATE_RANKS` | 移植 |
| `AP_STANDBY_PIDS[6]` (ap.c:621) | 5,210,227,257,258,259 | 六個原廠待機 profile：寫 +0x20/+0x28 可見尺寸 | RC ogc_layout.py:235 `PREV_PROFILES`；ISPC | 移植 |
| `AP_PB_STOCK_RAS[4]` (ap.c:784) | 4112×2170, 3856×2170, 1936×1090, 1296×730 | v1 回放：只有這四種原廠光柵（裁切+16/+10）不擋 | 註解（十二個原廠 movie profile）；PD | 韌體事實 |
| `ap_run` 回合上限 (ap.c:1940) | 8 | 連轉時最多連續重提交幾次 | 沒有紀錄（註解只寫 bounded） | 無依據 |

#### 4.2.2 hook 表 `AP_SITES`（ap.c:155-265；51 個產品 hook＋1 個 TEST；另有時脈字 claim）

每一列的 stock 字我今天都對過 `out/MAIN_c0000000.bin`（IMG✓，全部相同）。「RC」= RES-Custom 有同一個點。

| H_*（行） | 位址 | stock 字 | 類型 | hook 做什麼 | 依據 | 可信度 |
|---|---|---|---|---|---|---|
| `H_LK0` lk_tim (156) | C0320BA0 | E92D00F0 | ENTRY | 我們的 mode id → 回落在我們那列的假索引 | RC ogc.c；AD:198；IMG✓ | 移植 |
| lk_meta (157) | C0320B38 | E92D00F0 | ENTRY | 同上（META） | RC ogc_layout.py；IMG✓ | 移植 |
| lk_r28 (158) | C0320E90 | E92D04F0 | ENTRY | 同上（R28） | RC；IMG✓ | 移植 |
| lk_r38 (159) | C0320F60 | E92D04F0 | ENTRY | 同上（R38） | RC；IMG✓ | 移植 |
| lk_r14 (160) | C0320EF8 | E92D04F0 | ENTRY | 同上（R14） | RC；IMG✓ | 移植 |
| lk_r68 (161) | C0320C00 | E92D00F0 | ENTRY | 同上（R68） | RC；IMG✓ | 移植 |
| lk_reg (162) | C0326DB8 | E92D04F0 | ENTRY | 同上（REG） | RC；IMG✓ | 移植 |
| `H_LK_R10` (163) | C031FFA0 | E92D00F0 | ENTRY | 回 R10 的值（SoC 讀出模式號） | RC；imx410-lab L7_14BIT.md；IMG✓ | 移植 |
| `H_AC38` (164) | C031AC38 | E92D4CF0 | ENTRY | 放大鏡表：給 donor 的列（換成我們的 id） | RC；IMG✓ | 移植 |
| `H_ACD8` (165) | C031ACD8 | E92D4BF0 | ENTRY | 內嵌掃描看到 donor | RC；IMG✓ | 移植 |
| `H_ZG` (166) | C031B660 | EB001724 | BL | 「目前 mode」回 donor | RC ogc_shims.S；IMG✓ | 移植 |
| `H_V32` (167) | C03249A0 | E92D4DF0 | ENTRY | 我們的 id 不讓 v32 寫視窗（REG 列已帶） | RC；註解 imx410-lab KEEP_WINDOW；IMG✓ | 移植 |
| `H_PICK` (168) | C043CCF8 | E92D4CF0 | ENTRY | picker：TAB1/2/3＋載體尾碼相符 → 交我們的 entry；記 `pick_bits`；待機表 MOV* → `sentry` | RC；AD:200,§14；BD；DEC blk_c04.c；IMG✓ | 韌體事實 |
| `H_VPRO` (169) | C043A18C | E79C1105 | BL | 虛擬 pid → 基底列（171 或 5） | RC ogc_shims.S；AD:201；IMG✓ | 移植 |
| `H_CANVAS` (170) | C043A19C | E1A00004 | BL | 把公式的字（mask）寫進 canvas；8/10-bit 平面碼；待機裁到上限；+0x30 引擎格率；回放 canvas 轉 `ap_pb_canvas` | RC；AD:201,265（經 FUN_c0439d18 實跑）；IMG✓ | 移植 |
| `H_GS` (171) | C03A6DD8 | E92D4010 | ENTRY | 我們的錄影 canvas 算「raw movie」（回 1） | RC ogc_shims.S:362；IMG✓ | 移植 |
| `H_RECRATE` (172) | C00C9BD0 | E92D41F0 | ENTRY | DNG FrameRate：原廠值≈載體時換成我們的有理數 | RC ogc_layout.py（recrate）；AD §11.4；IMG✓ | 移植 |
| `H_BINPATH` (173) | C0325228 | E92D00F0 | ENTRY | CRCT 選擇器之後修第二次 ÷3、設 SOFT/STD | RC；V2 R3；research CRCT_PATH_SELECTOR_SOLVED.md；IMG✓ | 移植 |
| `H_BINK1` (174) | C032DDF0 | FA0C1FEE | BL | 寫水平／垂直合併核（driver 位元組） | RC ogc_binfilt.c；ISPC；IMG✓ | 移植 |
| `H_BINK2` (175) | C032DE70 | FA0C1FD4 | BL | 同上（第二個寫入點） | RC；IMG✓ | 移植 |
| `H_OUT` (176) | C0437E98 | E92D4030 | ENTRY | LV 輸出描述子：1620×911/1080 → LV 框；320×180/213 → 320×det_h | RC ogc_shims.S；AD:205；IMG✓ | 移植 |
| `H_ASP1` (177) | C0306EA0 | E3A00003 | MID | YUV 比例點（原廠回 3 = 16:9）→ 回 9 | RC；ISPC `ASPECT_SITES`；IMG✓ | 移植 |
| `H_ASP2` (178) | C0306EEC | E3A00003 | MID | 同上 | RC；ISPC；IMG✓ | 移植 |
| `H_RATIO` (179) | C02DAFA0 | E92D4010 | ENTRY | enum 9 → 我們的 {w,h} | RC ogc_shims.S:303；IMG✓ | 移植 |
| `H_FRMAX` (180) | C00A87E4 | E1A01004 | MID | 格率正規化上限放寬到載體 | RC（G_FRMAX）；AD:446 Bei 10-29「一起搬」；IMG✓ | Bei 決定 |
| `H_FRCLASS` (181) | C04A121C | E1A00001 | MID | 格率清單類別放寬到容得下載體 | RC ogc_shims.S:629；AD:446；IMG✓ | Bei 決定 |
| `H_BLK6` (185) | C02CA1C0 | EB0041AA | BL | BlackLevel 位移用的位數：真 14-bit slot 回 14 | AD；notes/RWZM_14BIT_CHECK.md §1；IMG✓ | 上機量測 |
| `H_BLK` (186) | C02CA21C | EB004193 | BL | 同上（desc +0x08） | 同上；IMG✓ | 上機量測 |
| `H_PBTAG` (190) | C05C1A58 | E92D40F0 | ENTRY | 回放讀標籤後：記裁切／光柵／位數／DefaultScale，驗證選中片段 | PD；DEC；IMG✓ | 韌體事實 |
| `H_PBNAME` (191) | C0437B48 | E92D4BF0 | ENTRY | 只觀察：回放 key 建立時記 DefaultCropSize 與位數 enum | RC ogc_shims.S；PD；IMG✓ | 移植 |
| `H_DSCALE` (192) | C02C43C0 | E52DE004 | ENTRY | 錄影寫 DNG 時加 DefaultScale (0xC61E) | 註解：Bei 10-30；notes/CPU_X2_DESIGN.md；IMG✓ | Bei 決定 |
| `H_PBW` (193) | C059F8B8 | E92D4030 | ENTRY | HUD 寬：沒有圖塊時歸零（只在圖塊實驗開時） | 只有註解；DEC 有此函式；IMG✓ | 僅註解 |
| `H_PBH` (194) | C059F8F8 | E92D4030 | ENTRY | HUD 高：同上 | 只有註解；IMG✓ | 僅註解 |
| `H_PBRES` (195) | C05A1500 | E92D40F0 | ENTRY | 非原廠尺寸的片段：PB_OwnModel=1、PB_Resolution=空白框 | validation/20261103-pb-hide-fhd、-pb-size-text；IMG✓ | 上機量測 |
| `H_PBPREP1` (199) | C05BDE80 | EB00007E | BL | 解碼準備前：面積太大／非選中／非原廠 → 拒絕；格率類別 11..13 → 10 | PD:23,31-33（函式名）；位址本身只有註解；IMG✓ | 僅註解 |
| `H_PBPREP2` (200) | C05BDFE8 | EB000024 | BL | 同上（單格路徑） | 同上；IMG✓ | 僅註解 |
| `H_FIT` (203) | C02F455C | E300EE04 | MID | YUV fitter 不把我們的比例吸到 3:2/16:9 | AD §15-16；validation/20261030-lv-aspect-fix；IMG✓ | 上機量測 |
| `H_YUV32` (204) | C0306E70 | E3A00002 | MID | W v2 的 LCD 3:2 分支 → 回 9（16:9 slot 回 3） | AD §17；validation/20261101-yuv-32-branch；IMG✓ | 上機量測 |
| `H_YUV_FALLBACK` (205) | C0306F28 | E28D102C | MID | W v2 fallback：改給 slot 自己的寬高比 | PD；IMG✓ | 僅註解 |
| `H_PBHEADER` (206) | C05BDC9C | EBEC0E19 | BL | v11 解析前：綁定 owner／檔案，讀 Compression | PD:31（原字 EBEC0E19）；IMG✓ | 韌體事實 |
| `H_PBRING` (207) | C05C2DE8 | EBE968FE | BL | 描述表到 300 就停止配置 | PD:19；validation/20261102-playback-ring-fix；IMG✓ | 韌體事實 |
| `H_PBRAW14` (208) | C01CE450 | 0282EB05 | TADD | RAW14 回放：讀取格式改成 14（原廠把 plane 8 當 RAW12） | validation/20261102-playback-raw14-fix；notes/RESCUSTOM_COEXIST_DESIGN.md；IMG✓ | 上機量測 |
| `H_PBOWN` (211) | C05A2440 | E92D4030 | ENTRY | 非原廠尺寸 → PB_OwnModel 強制 1（顯示文字列） | notes/STATUS_20261030.md；validation/20261103-pb-size-text；IMG✓ | 上機量測 |
| `H_DEFC` (216) | C030F624 | FA0C99D5 | BL | 把換算好的缺陷表交給 DEFC（r5 = mode） | DVM；imx410-lab DEFECT_CORRECTION.md；IMG✓ | 韌體事實 |
| `H_FFARM` (221) | C031C948 | FA0C5492 | BL | 首幀 raster 交給 DMA 前寫 sentinel | FFR；IMG✓ | 韌體事實 |
| `H_FFFIX` (222) | C038BDB4 | EBFFA581 | BL | 幀到 writer 時檢查 sentinel（只計數） | FFR；validation/20261104-first-frame-trace；IMG✓ | 韌體事實 |
| `H_FFDONE` (224) | C031BCA0 | E92D4070 | ENTRY | BUFA1 完成回呼（IRQ）：記 trace | FFR；IMG✓ | 韌體事實 |
| `H_RESYNC` (227) | C031BF88 | EBFFDD1C | BL | ContSet_Adr1 的 SetImgMode_s 之後 resync（產品中關） | validation/20261104-first-frame-resync/README.md；註解：v0.7.28test 上機從沒走到這點；IMG✓ | 上機量測 |
| `H_RESYNC2` (231) | C030D168 | EB0018A4 | BL | ImgCtrl 任務的 SetImgMode_s：REC 開始真正走的切換 | 註解（v0.7.28test 上機：C031BF88 沒走到）；qs/README.md；IMG✓ | 上機量測 |
| `H_BLV` (237) | C02CA2A0 | EB0B6A46 | BL | BlackLevel 數值：依 CRCT pedestal 查表加修正 | validation/20261116-blk-snap/LOG.md（225／431 段）；IMG✓ | 上機量測 |
| `H_AFBOX` (259) | C0686ACC | E3550000 | MID | AF 框換算：直柱畫面改成「高度貼滿」的鏡像擬合 | validation/20261119-af/LOG.md（D=1024×682 實測、11 個視窗）；Bei 11-19；**這一版還沒上機**（AGENT_BRIEF） | 韌體事實 |
| `H_RECDLY`（TEST）(263) | C0379180 | EBFE4F84 | BL | 只在 TEST build：REC 開始前睡 N ms | validation/20261107-rec-delay/README.md；IMG✓ | 韌體事實 |
| 時脈字 claim (ap.c:1637) | C0189440 | 2C49F241 | — | 不是 hook：`ap_clock` 改寫整個字 | 見 `AP_CLK_*` | 移植 |
| `K_ENTRY/K_MID/K_BL/K_TADD` (ap.c:144) | — | 0..3 | — | hook 類型：函式入口／函式中間（重播被換掉的指令）／BL 呼叫點／Thumb BLX＋重播 ADD | ap.c:1622-1654 | 結構 |
| `ap_init` 檢查：被重播的指令不可讀 pc (ap.c:1628) | — | Rn/Rd/Rm ≠ 15 | — | 有一個不合就全部不裝 | ARM 指令格式 | 結構 |
| `ap_reach` (ap.c:1586) | — | ±32 MiB | — | ARM B 的可達範圍；K_TADD 另查 ±16 MiB | ARM／Thumb 指令格式 | 結構 |

#### 4.2.3 hook 裡的規則與魔術數字

| 名稱（檔:行） | 值 | 用途 | 依據 | 可信度 |
|---|---|---|---|---|
| picker 表 → 位數 (ap.c:1119) | TAB3→12、TAB2→10、TAB1→8 | 決定 `pick_bits` | DEC blk_c04.c:40288-40295；BD | 韌體事實 |
| `ap_key_rate` (ap.c:583) | 去掉尾碼 "CROP"、比對載體尾碼、前一字元不可是數字或 `_` | key 的格率要等於載體才交我們的 entry | AD:200；MENU_DESIGN:107（CROP 尾碼被去掉；CM_DCCrop On/Auto 的行為沒驗過） | 僅註解 |
| picker 不看 `busy()` (ap.c:1121-1126) | — | 待機與錄影永遠同一條路線 | AD §14：v0.7.1test 凍結（live2 item 14） | 上機量測 |
| `entry = {5, pid, mode, key}` (ap.c:1873) | 類別 5 | 韌體讀的錄影 entry | AD:200；IMG：TAB1/2/3 第一個字 = 5 | 韌體事實 |
| `sentry = {1, spid, mode, skey}` (ap.c:1877) | 類別 1 | 待機 entry | AD:376；IMG：AP_TABS 第一個字 = 1 | 韌體事實 |
| key 字串 "SL"+尾碼、"SLMOV" (ap.c:1871-1876) | — | 韌體只拿來寫 log | 註解 | 僅註解 |
| canvas 判回放 `+0x80 & 0x10000` (ap.c:1156) | bit 16 | movie-playback 類別的 canvas | 註解；open-gate OG3K_PLAYBACK_PROFILE_CLASSES.md §14 | 移植 |
| canvas `+0x80 / +0x84`（8/10-bit）(ap.c:1175) | 10/10、10/9 | 8／10-bit 表的平面碼 | BD（原廠 profile 131/151 的值 [驗 native gather]）；ISPF `PLANE` R7 | 韌體事實 |
| canvas `+0x30 = engine` (ap.c:1181) | float | 引擎格率 | RC；AD:201 | 移植 |
| 待機裁切寫 +0x20/+0x28/+0x0C/+0x10 (ap.c:1177-1180) | sv, sr | 待機可見／光柵裁到上限；條件 `sb ‖ !busy()` | AD:520（1335→1334 上機證實） | 上機量測 |
| 六個待機 pid 寫 +0x20/+0x28 (ap.c:1186-1188) | sb_w, sb_h | 原廠待機 profile 的可見尺寸跟著 slot | ISPC standby_diffs；AD:201 | 移植 |
| `H_RECRATE` 接受窗 (ap.c:1202-1204) | `out[0] <= 0x01000000`、fps×100 與 rank 差 ≤ 1 | 原廠寫的 FrameRate 要「就是載體」才換成我們的 | 兩個門檻都沒有紀錄 | 無依據 |
| `H_BINPATH` (ap.c:1214-1216) | in+0x10/+0x14 == 3或1；o+8==4 && o+0x24==3 → 1；o+0x48 = km | 修 CRCT 第二次 ÷3、寫 SOFT/STD | RC ogc_binpath（註解）；V2 R3（10-27 實測） | 移植 |
| `binfilt` 位元 (ap_calc.c:258) | 0x800 有效、0x200 H、0x400 V、bit8 km、低 4 bit kh、bit4-7 kv | BINFILT 設定字 | RC ogc_binfilt.c；SPEC（BINFILT bit 8 = SOFT/STD） | 移植 |
| 水平核 side 表 (ap.c:1227) | 21,16,11,8,4,0（合計 64） | 核 (1,1,1)…(0,1,0) 的水平係數 | RC ogc_binfilt.c:27-31 逐字相同 | 移植 |
| 垂直核 side 表 (ap.c:1237) | 1365,1024,683,512,256,0（合計 4096） | 垂直係數 | RC ogc_binfilt.c:36-40 逐字相同 | 移植 |
| driver 位移 +0x29..2B、+0x1C+3i、+8+6i (ap.c:1229-1241) | — | 核係數在 driver 物件裡的位置 | RC ogc_binfilt.c 同位移 | 移植 |
| `H_OUT` idx (ap.c:1251) | 只處理 0 與 2 | idx 0 = LCD 緩衝、idx 2 = 偵測影像 | ISPC（idx 2 kind 0x20）；AD:205 | 移植 |
| `H_OUT` 原廠尺寸 (ap.c:1263-1264) | 1620×911（或選中後 1080）；320×180（或 213） | 只改這幾種原廠描述子 | AD:205；open-gate OG3K_PLAYBACK_PROFILE_CLASSES.md:739 | 移植 |
| `H_OUT` 描述子位址窗 (ap.c:1261) | 0xC0000000 ≤ d < 0xC4000000 | 描述子指標不在這段就不動 | RC ogc.c 有同一常數（用途未核對）；沒有說明 | 無依據 |
| `ap_tpl.words[11]` (ap.c:291,849-850) | 11 字；[0],[4]=寬、[1],[5]=高 | LV 描述子範本：複製原廠 11 字、換四個欄位 | RC（og3kout）；ISPC lvout_rules | 移植 |
| `tpl[4]` (ap.c:310,467) | 4 | 每個 slot／回放可快取的描述子數 | 沒有紀錄；滿了就不改（回原廠） | 無依據 |
| `H_BLK` 條件 (ap.c:1334) | `rec14 && rec_picked && pick_bits == 12` → 14 | 只有 TAB3 的真 14-bit 才改位移 | BD「What changed」 | 僅註解 |
| `H_BLV` 檢查 (ap.c:1349-1353) | 4 個 {num, 0x400}、四個 num 相同、`f[14]==4`、pedestal 索引 < 16、位數相符 | 不合就不修（`blv_skip++`） | validation/20261116-blk-snap/LOG.md；註解 | 上機量測 |
| CRCT pedestal 暫存器 (ap.c:1352) | 0x300F0318 & 0x3FFF | 讀目前 pedestal（DN14） | LOG.md；imx410-lab IMX410_RULES.md；DEC blk_c06.c | 韌體事實 |
| `H_AFBOX` 框架位移 f[19],f[24],f[31],f[11],f[53],f[54] (ap.c:1361) | sp+0x14,0x28,0x44,fp,0x9C,0xA0 | D_w、D_h、pair_h、pair_w、imgW、imgH | AP_SITES 註解；反組譯 C0686800..C0686D30（test_af_box 跑 ROM，未執行） | 韌體事實 |
| `H_AFBOX` wrap 規則 (ap.c:1372) | imgH < D_h + 2 不動 | 原廠式子到 D_h+1 都對，D_h+2 起才繞回 | 註解（C0686B9C..）；LOG.md | 韌體事實 |
| `H_AFBOX` 不動的情況 (ap.c:1367-1369) | 無 slot／16:9／回放／pair 不是我們的框 | 維持原廠 | 註解：Bei 11-19 | Bei 決定 |
| `ap_pb_tag` 准入界限 (ap.c:756-757) | rw 32..6064 且 16 的倍數；rh 12..4050 且偶數；crop = rw−16, rh−10；Compression=1；位數 8/10/12/14 | 回放選中片段要全合才算 valid | −16/−10 = 原廠邊（ISPF `MARGIN`）；6064/4050/32/12 沒有紀錄 | 無依據 |
| `ap_pb_tag` DefaultScale 界限 (ap.c:740) | 四個值非 0 且 ≤ 0xFFFF | 否則當 1:1 | 沒有紀錄 | 無依據 |
| `ap_pb_tag` owner 關係 (ap.c:742-744) | context == ras + 0x114；owner = ras − 0x98；file = owner + 0x88 | 認出「選中 player」的那次讀取 | ap_pb 註解（v11：context=obj+0x1ac、raster=obj+0x98）；PD:31 | 韌體事實 |
| `ap_pb_selected` 物件位移 (ap.c:778-779) | +0x98/+0x9C 光柵、+0x54/+0x58 裁切、+0xA8 位數 enum、+0x68 格率類別 | 比對 player 物件與記下的標籤 | PD（函式層級）；位移只有程式 | 僅註解 |
| `ap_pb_compression` 界限 (ap.c:710,717) | bytes 8..0x500000；IFD ≤ 512 項 | 讀 IFD0 的 Compression | PD:31（512）；0x500000 沒有紀錄 | 僅註解 |
| `ap_pb_canvas` 界限 (ap.c:819) | rw,rh ≤ 8192；rw ≥ cw、rh ≥ ch | 不合就不改 canvas | 沒有紀錄 | 無依據 |
| `ap_pb_canvas` 寫的字 (ap.c:827-832) | +0x1C=2（非 16:9）、+0x0C/+0x10/+0xD8/+0xE0/+0xF4/+0xF8 = 光柵、+0x20/+0x28 = 裁切、+0x60/+0xD0/+0x64/+0xD4 = 1024、+0x80 低位元組 = 8（14-bit） | 回放 canvas 改成片段的幾何 | RC（13 組回放對）；open-gate OG3K_PLAYBACK_PROFILE_CLASSES §14；validation/20261102-playback-* | 移植 |
| 回放格率類別 11..13 → 10 (ap.c:1439-1440) | — | ≥239 fps 的片段用 119.88/59.94 的節奏播 | PD:23（C06A0770／C05BCB60） | 韌體事實 |
| `H_PBRES` 原廠尺寸 (ap.c:1473-1474) | 3840×2160、1920×1080、4096×2160、1280×720 | 這四種以外算非原廠 | 註解；原廠影片尺寸 | 僅註解 |
| `ap_glyph_want` 上限 (ap.c:692) | v ≤ 9999；佇列 4 | HUD 數字圖塊排隊 | 沒有紀錄；功能預設關 | 無依據 |
| `ap_glyph_build` FNV (ap.c:645-646) | 0x811C9DC5 / 0x01000193 | NBR 檔名表的 key（FNV-1a） | pb_glyph.py 範本 | 僅註解 |
| `ap_boot_ready` 條件 (ap.c:1989-1993) | 已 armed、不在提交、沒回放、不忙、(lv_seen 或 CINE LV 在跑)、CinemaDNG、描述表存在 | 開機套用可否提交 | validation/20261104-boot-apply、20261105-boot-apply2/3（live 11-05） | 上機量測 |
| `ap_raw_bits` (ap.c:2003) | eRawBitType 4→8、3→10、其他→12 | 讀原廠位數 | DEC blk_c04.c:40288-40295；BD:39 | 韌體事實 |

#### 4.2.4 結構欄位

| 名稱（檔:行） | 值 | 用途 | 依據 | 可信度 |
|---|---|---|---|---|
| `ap_slot.valid, id, pid` (ap.c:293) | — | slot 有效、虛擬 mode id（230/231）、虛擬 profile id（74/75） | 見 `AP_VMID0`／`AP_VPID0` | 移植 |
| `ap_slot.donor` (ap.c:293) | mode id | 放大鏡／zg 看到的原廠 mode | `cd_ro.donor`（RCFG） | 移植 |
| `ap_slot.carrier, rank, engine, sfx_len, sfx[8]` (ap.c:293-294) | — | 載體 enum、fps×100、引擎格率、key 尾碼 | `APC_RATES`（4.3） | 移植 |
| `ap_slot.row[TB_N]` (ap.c:295) | 位址 | 七張表裡我們那一列放在哪 | RC clone_row／fake_index | 移植 |
| `ap_slot.r10, zok, zrow[23]` (ap.c:296-297) | — | R10 值；放大鏡列是否有效；donor 的放大鏡列（id 換成我們的） | RC；SMC `R10_OF_CLS` | 移植 |
| `ap_slot.base_row` (ap.c:298) | mapping[171] | 錄影 canvas 的基底列 | `AP_BASE_PID` | 移植 |
| `ap_slot.isp[65], mask[3]` (ap.c:299) | — | 公式的 65 個 canvas 字與「哪些字是公式的」遮罩 | `core_isp_plan`（4.5） | 移植 |
| `ap_slot.sb_w, sb_h` (ap.c:300) | — | 原廠待機 profile 要寫的可見尺寸 | `core_isp_plan.standby` | 移植 |
| `ap_slot.asp[2], is169` (ap.c:300) | — | LV 顯示比例（limit_denominator 1000）、是否算 16:9 | `apc_box`（4.3） | 移植 |
| `ap_slot.box_w, box_h, det_h` (ap.c:300) | — | LV 緩衝框與偵測影像高 | `apc_box`（4.3） | 移植 |
| `ap_slot.dng_n, dng_d` (ap.c:301) | — | DNG FrameRate | `apc_dng_rate` | Bei 決定 |
| `ap_slot.binfilt, fast, rec14, sok` (ap.c:301) | — | BINFILT 字、>99 引擎、真 14-bit、MOV 表待機可用 | 4.3 | 移植 |
| `ap_slot.blv_bits, blv_tab[16]` (ap.c:302-303) | — | BlackLevel 修正表（資料，不含公式） | Bei 11-16「套用端不放公式」；blk-snap LOG.md | Bei 決定 |
| `ap_slot.ds_on, ds[4]` (ap.c:304) | — | DNG DefaultScale | `apc_dscale` | Bei 決定 |
| `ap_slot.entry[4], key[16]` (ap.c:305-306) | — | 交給 picker 的錄影 entry 與它的 key 字串 | 4.2.3 | 韌體事實 |
| `ap_slot.spid, sby, sbase_row, smask[3], sentry[4], skey[16]` (ap.c:307-309) | — | 待機讀出：虛擬 pid（76/77）、是否啟用（= sok）、基底列、待機要寫的字、entry | AD §12.2 | 移植 |
| `ap_slot.tpl[4]` (ap.c:310) | — | 這個 slot 回答過的 LV 描述子範本 | 見 `tpl[4]` | 移植 |
| `ap_slot.buf[BUF_TOTAL/4]` (ap.c:311) | — | 七列的緩衝 | `BUF_BYTES` | 結構 |
| `ap_slot.sv[2], sr[2], sclamp` (ap.c:312) | — | 待機裁過的可見／光柵與是否有裁 | `APC_VIS_CUT`（4.3） | 上機量測 |
| `ap_slot.defc` (ap.c:313) | 0/1 | 這個 slot 有自己的缺陷表 | DVM | 結構 |
| `ap_slot.rec_w, rec_h` (ap.c:314) | — | 錄影光柵（首幀 sentinel 用） | FFR | 結構 |
| `ap_slot.pt, smode, meta[2]`（PURPLE TEST）(ap.c:316) | — | 只在 TEST build | validation/20261108-purple-stock-diff | 結構 |
| `ap_ff.state, ras, row, rows, seed, id` (ap.c:321-326) | — | 一段錄影的首幀檢查狀態 | FFR | 結構 |
| `ap_trec`（56 字）欄位 `kind, seq, epoch, raw, us, tg_frame, tg_line, tg_flags, ras, x[4], ok, head0[8], tail0[16], head1[8], tailn[8], pad[2]` (ap.c:329-338) | — | 一筆首幀 trace | validation/20261104-first-frame-trace/README.md（字位移） | 結構 |
| `ap_trace` 欄位 `magic, ver, rec_words, nmax, n, lost, take, live, seed, row, rows, id, done, writes, pad[2], r[12]` (ap.c:339-346) | — | trace 環（sq_test 33 讀） | 同上 | 結構 |
| `ap_defc.tbl, list[128]` (ap.c:450) | — | 交給 FUN_c0635d80 的 {表位址（非快取別名）、128 個點暫存器字} | DVM；註解 | 韌體事實 |
| `ap_pbtag.cw, ch, rw, rh, bits, ds[4]` (ap.c:453) | — | 一個片段的裁切／光柵／位數／DefaultScale | PD | 結構 |
| `ap_pb.magic` (ap.c:455) | "SLPB" (0x42504C53) | 回放狀態記號 | 內部約定 | 結構 |
| `ap_pb.mode, glyph_on, res_val, block` (ap.c:456-458,471) | 1, 0, ~0, 1 | `ap_pb_ctl` 0/1/2/3 的四個開關（預設值在 ap.c:1615） | 見 4.1 `ap_pb_ctl` | 僅註解 |
| `ap_pb.cw, ch, en, seq` (ap.c:459) | — | 回放 key 建立時的片段裁切與位數 enum | H_PBNAME | 結構 |
| `ap_pb.active, ras_w, ras_h, bits, is169, asp[2], box_w, box_h, det_h` (ap.c:460-461) | — | 我們的回放 canvas 生效中、它的幾何與顯示框 | `ap_pb_canvas` | 結構 |
| `ap_pb` 計數器 `latches, patches, skips, tags, fix14, dscale_w, hud_hidden, res_sets, glyphs, gfail, outs, refused, preps, own_sets, too_big` (ap.c:462,471,479-480) | — | 診斷用 | — | 結構 |
| `ap_pb.gq[4], gqn, gval[8], gn` (ap.c:463-464) | — | HUD 圖塊佇列與已註冊的數字 | 見 `AP_GLYPHS` | 結構 |
| `ap_pb.tag[8], tag_next, tpl[4]` (ap.c:465-467) | — | 最近片段標籤、LV 描述子範本 | 見 `AP_PB_TAGS` | 結構 |
| `ap_pb.pbc` (ap.c:471) | 0/1 | 目前 canvas 是回放類：LV 比例 hook 不套錄影配方的形狀 | 註解 v0.7.0test | 僅註解 |
| `ap_pb.owner, file, valid, prepared, selected` (ap.c:474-475) | — | 選中 player 的那一個片段（與索引檢視分開） | PD:31 | 結構 |
| `ap_pb.header_owner, header_file, header_tiff, compression` (ap.c:476) | — | v11 標頭綁定與 Compression | PD:31 | 結構 |
| `ap_pb.own_text, own_forced, own_last` (ap.c:479) | — | PB_OwnModel 的強制與還原 | validation/20261103-pb-size-text | 結構 |
| `struct ap.ven[AP_NHOOK][VW]` (ap.c:484) | — | 每個 hook 的 veneer（可執行，放最前面保證 8 對齊） | veneer 佈局註解 | 結構 |
| `ap.magic, abi, armed, svc` (ap.c:485) | — | 記號、ABI、hook 已裝、loader 服務指標 | — | 結構 |
| `ap.active, cur, picked, in_commit, owed, seq` (ap.c:486) | picked：slot+1（錄影）或 \|0x100（待機） | 哪個 slot 生效、picker 交出了哪個、提交中、欠提交、請求序號 | AD §11.5、§12.1 | 結構 |
| `ap.have, want, run` (ap.c:487) | `ap_sel` | 已提交／最新要求／正在提交的選擇 | AD §12.1（Bei 10-29：修改事件套用） | Bei 決定 |
| `ap.result, detail` 與計數器 `commits, refusals, lv_reloads, picks, lookups, canvases, recrates, commit_us, standby_picks, carrier_sets, gated, blacks` (ap.c:488-490) | — | 診斷用 | — | 結構 |
| `ap.clk_ok, clk_open` (ap.c:490) | — | 時脈字已 claim、目前是否打開 | AD §12.3 | 結構 |
| `ap.slot[2]` (ap.c:491) | 2 | 兩個 slot 輪替（韌體可能還握著的列不會被改寫） | AD:56 | 僅註解 |
| `ap.out, work` (ap.c:492-493) | — | `apc_build` 的輸出與暫存 | — | 結構 |
| `ap.glyph[8][…]` (ap.c:495) | — | NBR 包（交給韌體後不釋放） | — | 結構 |
| `ap.defc_builds, defc_skips, defc_loads, defc_last, defc[2], dtab[2][0x4000]` (ap.c:497-500) | — | 缺陷表狀態與兩個 slot 的表 | DVM:29 | 結構 |
| `ap.ff, ff_arms, ff_skips, ff_checks, ff_ok, ff_intact, ff_miss` (ap.c:502-503) | — | 首幀檢查 | FFR | 結構 |
| `ap.rs_calls, rs_skips, rs_us, rs_last, rs_seen, rs_ours` (ap.c:504) | rs_last：1 太快、2 不是 v27、3 已關 | resync 計數 | validation/20261104-resync-review | 結構 |
| `ap.tr` (ap.c:505) | — | 首幀 trace | — | 結構 |
| `ap.lv_seen, pb_since` (ap.c:506) | — | 看過待機 LV 啟動、之後有沒有回放 hook | validation/20261105-boot-apply2 | 結構 |
| `ap.pick_bits` (ap.c:510) | 0/8/10/12 | **最後一次交出 entry 的路線表位數**；canvas 的平面碼與 BlackLevel 都看它 | BD | 韌體事實 |
| `ap.low_picks` (ap.c:510) | — | TAB1/TAB2 次數 | BD | 結構 |
| `ap.blk_bits, blk_ours, blv_n, blv_skip, blv_last` (ap.c:513-514) | — | H_BLK → H_BLV 的交接與計數 | blk-snap LOG.md | 結構 |
| `ap.rd`、`ap.bs`、`ap.pt_*`（TEST）(ap.c:516-522) | — | 只在 TEST build | build_slqs.py 旗標 | 結構 |

#### 4.2.5 只在 TEST build 的項目（產品 BIN 不含）

| 名稱（檔:行） | 值 | 用途 | 依據 | 可信度 |
|---|---|---|---|---|
| `AP_RD_MAGIC / AP_RD_N / AP_RD_MAX_MS` (ap.c:353-355) | "RDLY" / 16 / 200 | REC 開始延遲的環與上限 | validation/20261107-rec-delay/README.md | 僅註解 |
| `AP_RD_FN / AP_RD_SLEEP` (ap.c:356-357) | 0xC030CF98 / 0xC03705D8 | REC 開始的描述子複製；tk_dly_tsk 包裝 | FFR；research TASK_ABI_VERIFIED.md；DEC | 韌體事實 |
| `ap_rdrec` 欄位 `seq, ms, t0, t1, t2, rc, line0, line2, arm_us, arm_line, ff, pad, bits, sw, sw_dt, cur` (ap.c:359-372) | — | 一次 REC 開始的紀錄 | build_slqs.py `PURPLE_FIELDS` | 結構 |
| `ap_rd` 欄位 `magic, ms, ver, n, sleeps, clamped, rec_words, nmax, bits, smode, live, refused, commits, sw_total, pad[2], r[16]` (ap.c:373-382) | — | 延遲控制＋環 | 同上 | 結構 |
| `AP_BS_MAGIC / AP_BS_N / AP_BS_WORDS` (ap.c:411-413) | "BSNP" / 32 / 48 | BlackLevel 快照環 | AGENT_BRIEF「BLK-SNAP TEST build」 | 結構 |
| `ap_bsrec.w[48]` 的 48 個字 (ap.c:396-410) | 位址見註解 | clamp 迴圈的暫存器／狀態快照 | build_slqs.py `BLK_SNAP_ADDRS`；0x300F0250..031C 在 DEC blk_c06.c；0xC343A84C、A8C4、A978..A980、B5AC 只有註解 | 僅註解 |
| `AP_CUR_MODE` (ap.c:430) | 0xC343A6D8 | 目前感光元件 mode | research CAMERA_STATE_SOURCES.md | 韌體事實 |
| `PT_TWIN/NOWIN/ROWS/RWZM/SBSTOCK/ALL` (ap.c:431-437) | 0x01/02/04/08/10/1F | 首幀紫色實驗的五個開關 | validation/20261108-purple-stock-diff | 僅註解 |
| `AP_PT_TWIN` (ap.c:438) | 2 | twin mode id = id+2（232/233） | 註解 | 僅註解 |
| `AP_PT_COL00/04/64/D4` (ap.c:440-443) | 0xC0BE3ADC / 3FA4 / 149C / 1964 | FUN_c0439d18 的欄位表 | research CRCT_PATH_SELECTOR_SOLVED.md（64、D4）；00、04 只有註解 | 僅註解 |
| `AP_PT_SMODES[4]` (ap.c:444) | 7,101,123,151 | 原廠 UHD 四個格率的 mode | 註解 | 僅註解 |
| `AP_PT_WIN[5]` (ap.c:445) | 2,6,7,8,9 | REG 字：0003、0022..0025 | `cd_reg_order` 索引相符 | 結構 |
| `ap_pt_latch` 門檻：1 %、3840×2160、4112×2176、445×5398、+8/+4 (ap.c:1778-1800) | — | 實驗開關的一致性檢查 | 只有註解 | 僅註解 |

### 4.3 `apply/ap_calc.c`

| 名稱（檔:行） | 值 | 用途（管什麼／錯了會怎樣） | 依據 | 可信度 |
|---|---|---|---|---|
| `APC_TOL_NUM / APC_TOL_DEN` (ap_calc.c:25-26) | 1/50 = 2 % | 配方清單的可見寬容；必須等於 slqs.c 的 `TOL_*`，否則 QS 選得到、apply 找不到（`AP_E_RECIPE`） | SPEC「看到的尺寸與寬容」Bei 10-29：每軸少 2 % 以內；isp-lab VISIBLE_TOLERANCE.md | Bei 決定 |
| `APC_LCD_W / APC_LCD_H` (ap_calc.c:27-28) | 1620 / 1080 | LV 緩衝的整片 LCD 尺寸（LV 框的外框） | ISPC:235（STILL 的 3:2 範本）；AD:205（原廠描述子 1620×1080） | 移植 |
| `APC_DET_W / APC_DET_HMAX` (ap_calc.c:29-30) | 320 / 240 | 偵測影像（idx 2）的寬與最大高；超過 240 就不改（det_h=0） | ISPC:278（kind 0x20 上限 76800 = 320×240 B） | 移植 |
| `APC_PPM_TOL` (ap_calc.c:31) | 20000（= 50 ppm） | DNG FrameRate：實際值與所選格率差多少內寫所選值；也用於載體「算相等」 | AD:229「50 ppm 是我定的」、AD:348「未問、照建議」——代理自定，沒問 Bei、沒量測 | 僅註解 |
| `APC_RATES[9]` (ap_calc.c:36-42) | {enum, fps×100, 引擎 float, num, den, 尾碼} ×9 | 九個原廠載體：內部 enum、rank、canvas +0x30 的引擎格率、有理數、picker key 尾碼；100/119.88 的引擎是 50/60 | RC ogc_layout.py:295 `RATE_RANKS`、:317 `RATES`；AD:7（100/120 載體 engine=50/60） | 移植 |
| `APC_SB_WORDS[14]` (ap_calc.c:44) | 0x0C,10,1C,20,28,38,58,60,C4,D0,F4,F8,FC,100 | 待機 profile 只取公式裡「預覽側」的這 14 個字 | AD §12.2；ISPC standby_diffs（未逐字核對） | 移植 |
| `APC_SRC_MAX_W` (ap_calc.c:46) | 2100 | 預覽來源寬上限（路線閘門） | ISPF:37 `SRC_MAX` R6；V2:25 | 移植 |
| `APC_SRC_MAX_H` (ap_calc.c:47) | 1710 | 預覽來源列數上限；超過會凍結 | ISPF:38 R12（E1 1702 列跑過、4040 列 10-28 凍結兩次）；AD:369 | 上機量測 |
| `APC_VIS_MAX_W` (ap_calc.c:48) | 2000 | 可見寬上限 | ISPF:39；V2:25 R6 | 移植 |
| `APC_VIS_MAX_H` (ap_calc.c:49) | 1334 | 只給 MOV 表待機（sok）：原廠待機 profile 的可見高上限 | ISPF:48 `STANDBY_VIS_MAX`；AD:513（全片幅 ÷3 = 2016×1344 → ≤1334，不是凍結規則） | 移植 |
| `APC_VIS_CUT` (ap_calc.c:50) | 8 | 待機可見超過上限時，最多裁幾列／欄去貼上限（同時改光柵） | AD:520 只記 1335→1334（差 1）上機證實；「8」沒有紀錄 | 無依據 |
| `apc_out.mode` (ap_calc.c:60) | `core_mode` | 八張表的列（TIM/META/R28/R38/R14/R68/REG/R10） | `core_smc_create` | 移植 |
| `apc_out.donor, key, hm, vmax` (ap_calc.c:61) | — | 放大鏡 donor、讀出 key、HMAX、VMAX | `core_quality_plan` | 移植 |
| `apc_out.carrier, rank, engine, sfx_len, sfx[6]` (ap_calc.c:61-62) | — | 載體（見 `apc_carrier`） | AD §12.4 | Bei 決定 |
| `apc_out.isp[65], mask[3]` (ap_calc.c:63) | — | 公式的 canvas 字與遮罩 | `core_isp_plan` | 移植 |
| `apc_out.rec_w, rec_h` (ap_calc.c:64) | — | 錄影光柵 | `core_isp_plan.rec` | 移植 |
| `apc_out.sb_w, sb_h` (ap_calc.c:64) | — | 原廠待機 profile 的可見尺寸 | `core_isp_plan.standby` | 移植 |
| `apc_out.asp_n, asp_d` (ap_calc.c:65) | limit_denominator(1000) | RES 輸出影像的寬高比 | ISPC display_diffs；「1000」沒有理由紀錄 | 移植 |
| `apc_out.is169` (ap_calc.c:66) | 16:9 的 0.5 % 內 | 是的話維持原廠顯示 | ISPC display_diffs（0.005）；門檻沒有理由紀錄 | 移植 |
| `apc_out.box_w, box_h, det_h` (ap_calc.c:67) | — | LV 緩衝框（idx 0）與偵測影像高（idx 2） | `apc_box` | 移植 |
| `apc_out.dng_n, dng_d` (ap_calc.c:68) | — | DNG FrameRate | AD §11.4 | 僅註解 |
| `apc_out.binfilt` (ap_calc.c:68) | — | BINFILT 設定字 | RC ogc_binfilt.c | 移植 |
| `apc_out.detail` (ap_calc.c:69) | — | 拒絕原因碼 | — | 結構 |
| `apc_out.fast` (ap_calc.c:70) | engine > 99.0 | 走高速路徑、時脈閘強制打開 | RC（rate() 預設）；AD §12.3；research HIGH_FRAME_RATE_PATH.md | 移植 |
| `apc_out.sok, smask[3]` (ap_calc.c:71) | — | MOV 表待機可用與它要寫的字 | AD §12.2 | 移植 |
| `apc_out.src_w/h, vis_w/h, ras_w/h` (ap_calc.c:72) | — | 預覽來源／可見／光柵（閘門用） | `core_isp_plan` | 移植 |
| `apc_out.rec14` (ap_calc.c:73) | spec.bits == 14 | 真 14-bit DNG（只有 1:1） | notes/RWZM_14BIT_CHECK.md（766 幀）；SPEC「錄的位數」Bei 10-30 | 上機量測 |
| `apc_out.ds_on, ds[4]` (ap_calc.c:74) | — | DNG DefaultScale | 註解：Bei 10-30 | Bei 決定 |
| `apc_out.sv_w/h, sr_w/h, sclamp` (ap_calc.c:81) | — | 待機裁過的可見／光柵 | AD:520 | 上機量測 |
| `apc_out.rok` (ap_calc.c:88) | — | 錄影路線可在待機跑（v0.7.2 的唯一閘門） | AD §14、AD:518 | 上機量測 |
| `apc_out.blv_bits, blv_tab[16]` (ap_calc.c:93-94) | — | BlackLevel 修正表 | blk-snap LOG.md；Bei 11-16 | 上機量測 |
| `APC_BLV_BASE` (ap_calc.c:96) | 1012 | 修正表涵蓋 pedestal 1012..1027；範圍外不修 | 註解：225 段裡看到 1021..1024；為何取 1012 起 16 格沒有紀錄 | 僅註解 |
| `APC_OK / APC_E_*` (ap_calc.c:98) | 0, −4..−7 | 與 `AP_E_*` 同值 | ap.h | 結構 |
| `apc_carrier` 規則 (ap_calc.c:146-154) | 不慢於所選格率的最慢原廠格率（50 ppm 內算相等），否則 119.88 | 選載體；選錯 → DNG 計時、清單類別、>99 閘門都跟著錯 | AD §12.4；AD:347 Bei 10-29「載體格率：自動改原廠格率設定」（挑法是 AD:163 的提案，Bei 沒有明講選哪一種） | 僅註解 |
| 引擎格率 >119.88 (ap_calc.c:271) | 實際格率的 float | 超過 119.88 時 +0x30 宣告實際格率 | RC rate() 預設（註解）；research HIGH_FRAME_RATE_PATH.md | 移植 |
| `fast` 門檻 (ap_calc.c:272) | 0x42C60000（99.0f） | engine > 99 才開時脈閘 | AD:130（>99.99 fps 一整族閘門）；RC | 移植 |
| `apc_dng_rate` 廣播格率判定 (ap_calc.c:179-182) | k×1000/1001，誤差 ≤ 1e-5，且 sd ≠ 1 | 29.97 寫成 30000/1001 | AD:227；1e-5 門檻沒有紀錄 | 僅註解 |
| `apc_box` 16:9 判定 (ap_calc.c:193-194) | 0.5 % | `is169` | ISPC:254；沒有理由紀錄 | 移植 |
| `apc_box` 3:2 吸附 (ap_calc.c:206-208) | 0.5 % 內 → 1620×1080 | 比 3:2 窄一點的錄影不能拿到 1616×1080（AF 視窗會被釘在頂端） | validation/20261119-af（y0 = 2 @1616×1080、304 @1620×1074）；Bei 11-19 待機 AF 測試 | 上機量測 |
| `apc_box` 比 3:2 寬 (ap_calc.c:209-211) | 寬 1620、高 = round(1620/a) 取偶數 | 上下留黑 | 註解：Bei 10-27（isp-lab lv_box "user 10-27"） | Bei 決定 |
| `apc_box` 比 3:2 窄：寬度取 16 的倍數 (ap_calc.c:218) | floor(1080·a / 16)·16 | 左右留黑的 LV 框寬 | **程式註解自己寫 NO RECORDED BASIS**；ISPC:246 同；原廠 LCD 寬 1620 本身不是 16 的倍數 | 無依據 |
| `apc_box` det_h (ap_calc.c:221-222) | round(320/a)，> 240 → 0 | 偵測影像高 | ISPC:290 | 移植 |
| `apc_dscale` (ap_calc.c:234-242) | 像素不是正方（> 0.5 %）才寫；拉長短軸；limit_denominator(1000) | DNG DefaultScale | 註解：Bei 10-30（v0.6.0）；0.5 % 與 1000 沒有理由紀錄 | Bei 決定 |
| `apc_route_ok` (ap_calc.c:245-248) | 來源 ≤ 2100×1710、可見寬 ≤ 2000、光柵 ≤ 來源、可見 > 0 | 錄影路線能不能在待機跑；不過 → `AP_E_STANDBY` | AD:518；ISPF R6/R12；isp-lab 10-28 p5（HD 3x2 可見 1671..1686 列 6/6 通過） | 上機量測 |
| `apc_standby_ok` (ap_calc.c:249-252) | 再加可見高 ≤ 1334 | MOV 表待機（基底 profile 5） | AD:513,518 | 移植 |
| `apc_binfilt` (ap_calc.c:254-259) | 見 4.2.3 | 沒有 CRCT bin → 0；kh/kv > 5 或 km > 1 → 拒絕 | SPEC（6 個核、SOFT/STD）；RC | 移植 |
| video clamp 位元 (ap_calc.c:293-294) | `r38[0x04] \|= 0x08`、`r38[0x19] \|= 0xC0` | 每個配方都開 video clamp；不開的話 14-bit 黑位逐格跳 1 DN14 | 0.0.9test（Bei 的 SSD 片段 6048×2014 14-bit）；validation/20261117-clamp-all；open-gate/notes/VIDEO_CLAMP_V3.md | 上機量測 |
| `spec.hirate` (ap_calc.c:297) | rank ≥ 10000 | canvas +0xB0 跟著 100/120 載體 | AD:7（v0.7.11test） | 僅註解 |
| `spec.record_preview` (ap_calc.c:298) | = fast | >99 引擎時預覽優先用錄影取樣（C） | AD:5（v0.7.12test，使用者確認 v0.7.11 未解決）；validation/20261102-hirate-* | 上機量測 |
| 14→12 容器規則 (ap_calc.c:302-303) | AD 14 且（任一軸 zoom ≠ 1024 或有 CRCT bin）→ bits = 12 | 經 RWZM 的 14-bit 只有 12-bit 內容 | notes/RWZM_14BIT_CHECK.md（766 幀）；SPEC「錄的位數」Bei 10-30 | 上機量測 |
| `blv_tab` 公式 (ap_calc.c:316-317) | 14-bit：(ped−1024)×1024；12-bit：(ped−1024)×256，1:1 再 −384 | BlackLevel 分子的修正量（DN×1024） | validation/20261116-blk-snap/LOG.md:66,98（−0.375；431 段 × 6 ISO；例外試過退回） | 上機量測 |
| 顯示比例用 rec_w : rec_h (ap_calc.c:334) | — | LV 顯示 RES 的輸出形狀（含兩軸獨立縮放）；實體比例交給 DefaultScale | 註解；validation/20261102-res-output-aspect | 上機量測 |
| 實體比例 an/ad (ap_calc.c:328-330) | rec × max(Z,1024) × sx × bin | DefaultScale 用 | 註解 aspect.dng_aspect | 僅註解 |
| 待機裁切規則 (ap_calc.c:341-346) | 可見超過上限但 ≤ 上限+8 → 裁到上限，光柵減同量 | 見 `APC_VIS_CUT` | AD:520 | 上機量測 |

### 4.4 `core/core_data.h`（由 `core/export_core.py` 從 Python 產生；真正的出處是 Python 那一行）

| 名稱（檔:行） | 值 | 用途（管什麼／錯了會怎樣） | 依據 | 可信度 |
|---|---|---|---|---|
| `CD_SENSOR_H` (core_data.h:4) | 4040 | 有效列數；決定「全高」與視窗判斷 | RCFG:168（active rows） | 僅註解 |
| `CD_WIN_TOP / CD_WIN_BOTTOM` (core_data.h:5-6) | 56 / 4104 | 視窗可讀的感光元件列範圍；超出 → `CORE_E_WINROWS` | RCFG:169（2x2 亮列邊界，SMC round 4） | 上機量測 |
| `CD_VMAX_MAX` (core_data.h:7) | 16384 | VMAX 上限；16385 會繞回並卡死 shell | RCFG:166（SoC 0x30100020 欄位 14 bit；longexp 2026-10-23） | 上機量測 |
| `CD_V3_MARGIN` (core_data.h:8) | 16 | 新 V3 視窗多讀的列（≥ 14 列未曝光）；可被環境變數 `V3_MARGIN` 改掉（產生時） | RCFG:58；RULES §72 | 上機量測 |
| `CD_V3_SKIP` (core_data.h:9) | 16 | V3 視窗跳列數（目前不用） | RCFG:57 | 上機量測 |
| `CD_V3_SKIP_ON` (core_data.h:10) | 0 | 已撤回：開了未曝光帶會跑進畫面 | RCFG:59-60 | 上機量測 |
| `CD_V3_FULL_SKIP` (core_data.h:11) | 28 | 新 V3 全高：14 好列＋14 未曝光列之後才開始 | RCFG:179；RULES §76 | 上機量測 |
| `CD_LINE_SHORT` (core_data.h:12) | 16 | 1x1 窄格式每行比格式寬少 16 欄 | RCFG:190（4176→4160 等，RULES §72、xoff.py） | 上機量測 |
| `CD_CLK` (core_data.h:13) | 72000000 | 感光元件計時時脈；所有 fps、RS 都用它 | RCFG:15；SPEC（RS = HMAX×行數÷72 MHz）；出處量測沒查到 | 僅註解 |
| `CD_WIDE14_W / CD_WIDE14_HMAX` (core_data.h:14-15) | 4192 / 911 | R15：14-bit 光柵寬於 4192 要 HMAX ≥ 911 | isp-lab STATUS_20261028.md:12（870 壞 40/48 幀、911 壞 0/38；875–905 都壞） | 上機量測 |
| `CD_LINE_PX_NUM / DEN` (core_data.h:16-17) | 29/2 = 14.5 | R11：每個行時脈最多 14.5 個光柵像素 → HMAX 下限 | ISPF:45（量到 15.1 壞、14.9 好） | 上機量測 |
| `CD_Q_NEAR_UNITY` (core_data.h:18) | 1025 | R2：CRCT bin 兩軸都 1:1 時 RWZM 改 1025 | V2:21（bin4：b3x3-z1025、b3x1-z1025 通過） | 上機量測 |
| `CD_Q_WIDEN` (core_data.h:19) | 16 | R2 重試：多裁 16 px 感光元件補回 1025 少掉的 | V2:21（少掉的 ≤16 px 由感光元件裁切補）；QPY:66 | 僅註解 |
| `CD_Q_SENSOR_W` (core_data.h:20) | 6064 | 加寬重試的上限 | QPY:66；原廠全寬格式 6064（`cd_stock`） | 韌體事實 |
| `CD_SRC_MAX_H` (core_data.h:21) | 1710 | 同 `APC_SRC_MAX_H` | ISPF:38 R12 | 上機量測 |
| `CD_Q_MARGIN_W / H` (core_data.h:22-23) | 16 / 10 | 原廠邊：可見 = 錄影 − 16×10（DNG DefaultCrop） | ISPF:40 `MARGIN`；SPEC（扣原廠 16×10 邊） | 韌體事實 |
| `CD_Q_VMARGIN` (core_data.h:24) | 4992（= 4.875 列×1024） | 每個配方在錄影下方至少留的 RWZM 輸入列；不留 → 首幀紫 | QPY:60（原廠 RWZM profile 最小的餘量，FHD mode 27）；validation/20261110-vertical-margin；Bei 11-10 | 上機量測 |
| `CD_Q_VM_TOL_NUM / DEN` (core_data.h:25-26) | 3/100 | 2 % 留不住餘量的配方可用到 3 % | QPY:61 註解：Bei 11-10 | Bei 決定 |
| `CD_Q_CROP_W / CD_Q_CROP_H` (core_data.h:27-28) | 16 / 4 | (E) 精確合併：RES 與合併結果差在一個讀出寬度步（16）／4 列內 → 1:1 | QPY:62（原廠 UHD CROP 1:1 裁 4 列）；validation/20261110-binning-exact | 僅註解 |
| `CD_Q_CROP_FOV_NUM / DEN` (core_data.h:29-30) | 3/200 = 1.5 % | (E) 每軸最多損失的視野 | QPY:63；AGENT_BRIEF 0.0.6test；門檻沒有理由紀錄 | 僅註解 |
| `CD_Q_VCROP` (core_data.h:31) | 12 | (V) RWZM 開的配方可 1:1 裁掉的備用列上限 | QPY:64（÷6 預設帶 10 列＋捨入） | 僅註解 |
| `CD_N_KEYS` (core_data.h:32) | 40 | 讀出 key 數 | RCFG `READOUTS` | 結構 |
| `cd_ro[].mh, mv` (core_data.h:33) | 1..3, 1..6 | 感光元件合併倍率（水平、垂直） | RCFG `READOUTS`；RULES | 移植 |
| `cd_ro[].bits` | 12 / 14 | AD 位數（平面深度） | RCFG | 移植 |
| `cd_ro[].donor` | mode id（6,10,98,11,139,8,140,12） | 放大鏡／zg 借用的原廠 mode | RCFG | 移植 |
| `cd_ro[].hmin` | 870/445/400/340/330 | HMAX 下限（72 MHz 週期）；低於它 → `CORE_E_HMAX` | RCFG:6（line-time floor） | 移植 |
| `cd_ro[].over` | 19..54 | 影像列之外的 receiver 行數 | RCFG:7 | 移植 |
| `cd_ro[].centre` | 2080 或 −1 | 視窗置中的感光元件列；−1 = 不能開視窗 | RCFG:7 | 移植 |
| `cd_ro[].v016, v016_min` | 7..50；2/7/−1 | 暫存器 0016（消隱）預設值與測過的最小值；決定 VMAX 下限 | RCFG | 移植 |
| `cd_ro[].fast_set` | 0/1 | 是否先寫「fast Family A」那組暫存器（`cd_fast`） | RCFG；imx410-lab bins.diff('8','139') | 移植 |
| `cd_ro[].is_new` | 0/1 | 新的（非原廠）讀出類別：影響 V3 跳列、DYO | RCFG | 移植 |
| `cd_ro[].y0` | 0/20/34/40 | TIM 起始列；0 = 用 `cd_base_y0` | RCFG | 移植 |
| `cd_ro[].rows_full` | 0/2014/1358/1352/1344/672 | 全高時實際送出的列數 | RCFG:163-165（17..1377 有紋理 → 1358；14v3 標 [I] 假設相同） | 移植 |
| `cd_ro[].cls` | 16..23 | 讀出類別（R10、cat 規則用） | export_core.py:69；SMC | 移植 |
| `cd_ro[].nfmt, fmt_w[4], fmt_code[4]` | 寬 6064/5073/4176/4016/3032/2016；碼 41,42,44,57,47,48,59,24,3,43 | 可用的格式寬與寫進 0001 的格式碼 | RCFG `fmt` | 移植 |
| `cd_ro[].extra_start, extra_n` | — | 這個 key 額外的感光元件暫存器寫入在 `cd_pairs` 的位置 | RCFG `extra` | 結構 |
| `cd_key_name[40]` (core_data.h:76) | "14","12",… | key 名稱（測試與 QR 用索引） | RCFG | 結構 |
| `cd_pairs[540]` (core_data.h:79) | {reg,val} | 各 key 的額外感光元件暫存器（V2／V3 Family） | RCFG:49-51（mode 139 Family B 等）；逐值未核對 | 移植 |
| `cd_v3win[2]` (core_data.h:150) | {0x08B6,1},{0x08B7,0x68} | V3 視窗跳 16 列（目前因 `V3_SKIP_ON=0` 不寫） | RCFG:52-56 | 上機量測 |
| `cd_qual[40]` (core_data.h:155) | {key, ISP bits, AD} | 配方列舉順序；AD 11 = fast | QPY:67 `QUAL`、`ad_of` | 移植 |
| `cd_qbins[4]` (core_data.h:163) | (1,1),(1,3),(3,1),(3,3) | CRCT bin 組合 | QPY:68；V2 R3 | 移植 |
| `cd_base_x0[]` (core_data.h:166) | hbin 1→8、2→4、3→6 | TIM 的起始欄 | SMC:24 | 移植 |
| `cd_base_y0[]` (core_data.h:171) | cls 16,17→40；18,19→20；20,21→14；22,23→8 | TIM 的起始列 | SMC:25 | 移植 |
| `cd_vadd[]` (core_data.h:176) | vbin 1→1、2→2、3→2、6→3 | META +0x48 | SMC:26 | 移植 |
| `cd_r10[]` (core_data.h:181) | cls 16..23 → 2,3,6,7,4,5,4,5 | R10 = SoC 讀出模式號；用錯錄到垃圾 | SMC:27-30（imx410-lab MODE_TABLES.md §1；isp-lab validation/20261027-smoke vm1 V41） | 上機量測 |
| `cd_reg_order[161]` (core_data.h:185) | 暫存器號 | REG 列裡 161 個暫存器的順序 | imx410-lab readout_export `REG_ORDER`；export_core.py:114 核對 | 移植 |
| `cd_fast[77]` (core_data.h:202) | {reg,val} | fast Family A 那組暫存器 | imx410-lab bins.diff('8','139')（原廠 mode 8 與 139 的差） | 移植 |
| `RK_EXACT..RK_NEAREST` (core_data.h:214) | 0..5 | 規則種類 | SMC fit | 結構 |
| `cd_rules[325]` (core_data.h:217) | {表, 種類, 位移, 參數} | 每個表欄位怎麼算：TIM 14、META 48、R28 18、R38 26、R14 8、R68 50、REG 161 | SMC `fit()`（擬合 70 個原廠 mode）；MTR；imx410-lab SMC_VERIFY.md | 移植 |
| `cd_cat[126], cd_cat_ent[1014]` (core_data.h:549,572) | 查表 | 「依類別（或類別＋視窗）取值」的規則資料 | SMC fit 輸出 | 移植 |
| `cd_lin[1], cd_lin_ent[1]` (core_data.h:829,832) | x=A_F5C… {0,1,2,0,1} | 唯一的線性規則：REG 0016 = F5C/2 | SMC fit 輸出 | 移植 |
| `cd_stock[70]` (core_data.h:837) | {cls,w,h} | 70 個原廠 mode 的類別與尺寸（nearest 規則用） | SMC fit（原廠表） | 韌體事實 |
| `cd_near[][]` (core_data.h:852) | `CD_N_NEAR` = 0 | 目前沒有 nearest 規則（陣列佔位） | export_core.py | 結構 |
| `cd_defect[11]` (core_data.h:857) | (hb,vb,w,h)→表 id | 幾何 → 缺陷表 id（校正那個 mode 的編號） | MR:14-16；imx410-lab DEFECT_CORRECTION.md | 韌體事實 |
| `cd_defect_fb[4]` (core_data.h:863) | (1,1)→97、(2,2)→98、(3,3)→139、(3,6)→140 | 沒有自己表的幾何用哪張 | MR:17 | 移植 |
| `CD_K_EVAL_W` (core_data.h:866-867) | 0.949 | R28 評價格寬係數 | MR:26；MTR:50（原廠 95 個裡有不合 ✗） | 移植 |
| `CD_K_EVAL_H` (core_data.h:868-869) | 0.9541 | R28 評價格高係數 | MR:26；MTR:51 ✓ | 移植 |
| `CD_K_AF_W / CD_K_AF_H` (core_data.h:870-873) | 0.949 / 0.9437 | R28 AF 格寬／高係數 | MR:26；MTR:53 ✓ | 移植 |

### 4.5 `core/core.h`、`core/core.c`

| 名稱（檔:行） | 值 | 用途（管什麼／錯了會怎樣） | 依據 | 可信度 |
|---|---|---|---|---|
| `CORE_E_KEY … CORE_E_ISP` (core.h:13-40) | −1..−30 | 每個 Python raise 對一個碼（讀出計畫 −1..−17、smc −20..−26、isp −30） | core.h 註解 | 結構 |
| `ISP_WHY_RWZM…BITS` (core.h:43) | 1..8 | isp 計畫不可能的原因 | ISPF NotPossible | 結構 |
| `enum core_attr`（25 個）(core.h:47) | A_CLS…A_DYO | smc 屬性順序；export_core.py 讀這個 enum 當索引 | SMC attrs_from_plan | 結構 |
| `T_TIM…T_R10` (core.h:54) | 0..7 | 表的順序 | SMC `TABLES` | 結構 |
| `CORE_MAX_SENSOR` (core.h:56) | 96 | 一個計畫最多幾筆感光元件寫入；超過 → `CORE_E_SENSOR` | 沒有紀錄（最大 extra 32＋固定幾筆） | 無依據 |
| `core_plan` 欄位 `key, hdr, donor, bits, mh, mv, is_new, cw, ch, ow, oh, fmt_w, line_w, raster_w, out_h, y_skip, receiver_lines, sw_num/den, sh_num/den, fast_set, tim_line, r38_words, hmax, vmax, vmin, rx_width, rx_end, n_sensor, sensor[96][2]` (core.h:58-67) | — | 讀出計畫 | RCFG `plan()` | 移植 |
| `core_mode` 列大小 (core.h:71) | tim 0x20、meta 100、r28 0x28、r38 0x38、r14 0x14、r68 0x68、reg 0x288、r10 8 | 八列的位元組數 | = `TB_STRIDE`；export_core.py:113 | 移植 |
| `core_spec` 欄位 `win_w, win_h, zh, zv, sx, sy, vbin, hbin, bits, hirate, has_rec, rec_w, rec_h, record_preview` (core.h:74-78) | — | ISP 規格 | ISPF `Spec` | 移植 |
| `PATH_B/C/D/E1/E3` (core.h:80) | 1..5 | 預覽路徑 | V2 | 移植 |
| `core_isp_result` 欄位 `why, rec[2], act[2], path, preview[4], source[2], visible[2], raster[2], standby[2], words[65], mask[3]` (core.h:82-87) | — | ISP 計畫結果 | ISPF `plan` | 移植 |
| `CORE_MAX_QUAL` (core.h:103) | 160 = 4×40 | 配方上限 = key 數 × CRCT bin 數 | 結構上界 | 結構 |
| `core_quality` 欄位 `mh, mv, ad, hbin, vbin, key, bits, cw, ch, sw, sh, hmax, rows, capped, hm, vmin_lo, vmin, vmax, fps_milli, win_w, win_h, zh, zv, rec_w, rec_h, path, seq, lines, vis_w, vis_h, rs_us` (core.h:105-123) | — | 一個配方（quality.py 的一筆） | QPY | 移植 |
| `line_width` (core.c:197-200) | mh==1 且 w<6000 → w−16 | 窄 1x1 格式的實際行寬 | RCFG:197；`CD_LINE_SHORT` | 上機量測 |
| `full_rows` (core.c:202-206) | rows_full 或 int(4040/mv)//2×2；新 V3 再 −28 | 全高送出的列數 | RCFG:187 | 移植 |
| 最寬格式 0.5 % 內修剪 (core.c:236) | 1000·lw·mh ≥ 995·cw | 裁切比格式寬一點點時裁到格式 | RCFG:220（OG on 3x3）；isp-lab VISIBLE_TOLERANCE.md:22 | 移植 |
| 視窗判定 (core.c:242) | ch < 4040 − 2·mv | 是否開垂直視窗 | RCFG | 移植 |
| 3:1 水平無垂直 → 拒絕 (core.c:243) | — | `CORE_E_H3V1` | SPEC（3x1 紅藍會消失）；RULES §72 | 僅註解 |
| R16 列裁切 (core.c:250-255) | 全高、偶數、置中：y_crop = (rows_out−rows)//4×2 | 不能開視窗的讀出改全高再裁列 | isp-lab R16_CANDIDATES.md；QPY | 移植 |
| `lines` (core.c:257-259) | 影像列＋over（＋視窗時的 y_skip） | receiver 行數（RS、VMAX 下限用） | RCFG | 移植 |
| `vmin = lines + 2·v016 + 12` (core.c:263) | — | VMAX 下限 → 最高 fps；算低了讀出不完整 | RCFG:262；「+12」沒有說明 | 移植 |
| `vmax` (core.c:266) | round(CLK/(hm·fps))，Python float 逐位相同 | 格率 → VMAX | core.c 註解；README（未讀） | 結構 |
| `rx_w` (core.c:273) | ceil(sw/12)×12 | receiver 寬 | RCFG:273 | 移植 |
| `raster_w` (core.c:275) | min(格式寬或 lw 取 16 倍數, ceil(sw/16)×16) | ISP 處理的光柵寬 | RCFG | 移植 |
| 視窗起點 (core.c:280-285) | centre − H·mv，調到 ≡ 1 (mod 4)（±2 內） | 寫進 0022/0023；超出 56..4104 → 拒絕 | RCFG:282；RCFG:58（起點 = 1 mod 4） | 移植 |
| 視窗暫存器 (core.c:294-296) | 0003=1、0022/0023=起點、0024/0025=H | 感光元件垂直視窗 | RULES；RC（v32 的五個暫存器） | 移植 |
| HDR 分支 (core.c:303-316) | 0242 \|= 1、0738 = hdr | apply 永遠傳 hdr=0：產品不走 | RCFG | 移植 |
| `tim_line / r38_words` (core.c:324-325) | fast 且 fmt<6000：fmt+4、fmt//12+1 | fast 窄格式的 TIM 行與 R38 字數 | RCFG:309-310 | 移植 |
| `rx_end` (core.c:327) | lines − 2 | receiver 結束行 | RCFG | 移植 |
| `derive.hd` (core.c:351) | 1.7 < W·hb/(H·vb) < 2.0 | 「HD 形狀」：決定 R38 clamp 位元、META +0x54 | MR derive；MTR；AGENT_BRIEF（clamp 看讀出比例不是 win 欄位） | 移植 |
| `derive.fullw` (core.c:352) | W·hb ≥ 6048 | 全寬 | MR | 移植 |
| `derive.dtab` 預設 (core.c:359) | 97 | 找不到時的缺陷表 | MR | 移植 |
| `derive.full1x1` (core.c:363) | 6064×4042 1x1 | — | MR | 移植 |
| `r28()` (core.c:367-376) | 16×16 格：寬 = 偶數四捨五入(W·K/16)… | R28：評價格／AF 格的大小與起點 | MR `_r28`；MTR:50-53 | 移植 |
| `r38_ob` S / N 表 (core.c:388) | S: vb1→24、2→10、3→8、6→6；N: 3,3,2,1；ACQ 1x1 → 30 | R38 的 OB 列範圍 [s, s+2ⁿ) | MTR:70 | 移植 |
| `r68_flag / r68_crop` (core.c:397-413) | −8、−40、−59、−32、4042 | R68 裁切旗標與座標（缺陷表換算用） | MR；imx410-lab DEFECT_CORRECTION.md | 移植 |
| `exact()` TIM (core.c:422-428) | +04 HMAX、+06 TAIL、+08 VMAX、+0A x0、+0C x1、+0E y0、+10 y1 | TIM 列各欄 | MR；MTR | 移植 |
| `exact()` META (core.c:431-447) | +04/14/24 寬、+08/18/28 高、+2C..+38（ACQ 全寬才有，6000/4000）、+3C 位數（12→0、14→1）、+40 fps、+44/4C hbin、+48 vadd、+50 vbin、+54（hd→1 否則 2）、+58（全寬→0）、+5C = 2×0016、+60 類別 | META 列各欄 | MR；MTR | 移植 |
| META +0x3C (core.c:437-439) | 12→0、14→1 | **位元深度旗標**：決定 DMA 每行字數（12-bit w·3/8、14-bit w·7/16）與黑位；其他位數 → `CORE_E_LOOKUP` | MR；ap.c:929 註解（FUN_c0630e90） | 移植 |
| `exact()` R14 +0x0C (core.c:449-452) | vbin 1→0x22、2→0x33、3→0x22、6→0x11，再 \|0x100 | — | MR；意義沒有紀錄 | 移植 |
| `exact()` R38 (core.c:463-475) | +04（hd→8）、+06..+0C 範圍、+10/+1A、+12/+1C、+14..+18 OB 第 1 組（hd → \|0xC000）、+1E..+22 第 2 組 | R38 列；+04 bit 3 與 +18 bit 14-15 就是 video clamp（ap_calc.c 之後一律打開） | MR；MTR:70-72；open-gate VIDEO_CLAMP_V3.md | 移植 |
| `exact()` R68 (core.c:477-498) | +04 表 id、+08 旗標、+0C = 97、+10..+1C 裁切、+20（hbin→0/7/2）、+24（vbin→0/7/1/3）、+2C DYO、+30..+64 = 0 | R68 列；+0C 是換算的來源表（一律 97） | MR；DVM | 移植 |
| `A_DYO` (core.c:612) | 新類別：vbin 2→2、3→66，其餘 0 | R68 +0x2C | SMC:132-133（v2 同原廠 acq 2x2；v3 跳取樣需要 66 配 y0=20） | 移植 |
| `A_ACQ/A_CROP/A_CONT` (core.c:611) | 0 | 新 mode 都不是靜態擷取 mode | SMC attrs_from_plan | 移植 |
| `rule_value` RK_LIN (core.c:535) | int(p/q·x + r/s) 截斷 | 線性規則 | SMC | 結構 |
| `rule_value` RK_NEAREST (core.c:543-554) | 同類別裡 \|Δw\|+\|Δh\| 最小的原廠 mode | 目前沒有規則用到 | SMC | 結構 |
| `UNITY` (core.c:631) | 1024 | RWZM 1:1 | ISPF | 移植 |
| `UNITY_STOCK` (core.c:632) | 1023 | 原廠把 1:1 寫成 1023 | ISPF:35 | 韌體事實 |
| `RWZM_MAX` (core.c:633) | 8191 | R1：RWZM 上限 | ISPF:36 | 移植 |
| `SRC_MAX` (core.c:634) | 2100 | R6：預覽來源寬 | ISPF:37；V2:25 | 移植 |
| `VIS_MAX_W` (core.c:635) | 2000 | R6：可見寬 | ISPF:39；V2:25 | 移植 |
| `MARGIN_W / MARGIN_H` (core.c:636-637) | 16 / 10 | 原廠邊 | ISPF:40 | 韌體事實 |
| `E3_W_MAX` (core.c:638) | 6300 | E3（÷3 預覽）的視窗寬上限 | ISPF:42 | 移植 |
| `STANDBY_DIV / STANDBY_W / STANDBY_H` (core.c:639-641) | 3 / 2000 / 1334 | 原廠待機 profile：全片幅 ÷3，可見上限 | ISPF:47-48 | 移植 |
| `KNOWN_H` 吸附 (core.c:689-693) | 可見寬 2000 時，高在 1125／1334 的 ±4 內就吸過去 | 用相機實際顯示過的高 | ISPF:41 註解；±4 沒有紀錄 | 僅註解 |
| `isp_visible` 可見寬 (core.c:687) | 16 的倍數，不超過來源−16 | R6 | V2:25 | 移植 |
| R1 檢查 (core.c:705-706) | z = 1024 或 1024 < z ≤ 8191 | 否則 `ISP_WHY_RWZM` | V2 R1 | 移植 |
| bin 檢查 (core.c:707) | 只有 1 或 3 | `ISP_WHY_BIN` | ISPF:44（CRCT enum；5 沒有核） | 移植 |
| R2 檢查 (core.c:708) | 有 bin 且兩軸 1024 → 拒絕 | `ISP_WHY_UNITYBIN` | V2:21（只拿到左上角裁切） | 上機量測 |
| R8 rec 檢查 (core.c:709-712) | 寬 16 的倍數、高偶數、≤ 最多、> 邊 | `ISP_WHY_REC` | V2 R8 | 移植 |
| 路徑選擇 (core.c:715-742) | B／C／D／E1／E3；R14：E 預覽裝不下 act 時改 C | 預覽取樣路徑 | V2 R4/R5/R9/R10/R12/R14；isp-lab STATUS_20261028.md（R14 移了 121 例） | 移植 |
| `record_preview` 條件 (core.c:728) | fh==fv 或（record_preview 且 act 寬 ≤ 2000）且 C 放得下 | >99 引擎時優先 C | AD:5 | 上機量測 |
| R7 平面碼 (core.c:754-760) | 8→10/10、10→10/9、12→7/7、14→7/8 | canvas +0x80/+0x84：**錄進 DNG 的位元深度** | ISPF:43 `PLANE`；BD（原廠 profile 131/151/171 的值） | 韌體事實 |
| canvas 字 (core.c:761-769) | +00/+04/+DC/+E4 rec；+24/+2C act；+F4/+F8 視窗；+0C/+10/+D8/+E0 光柵；+20/+28 可見；+58/+C4 預覽 bin；+60/+D0 預覽 RWZM；+64/+D4 錄影 RWZM；+5C/+C8 錄影 bin；+FC/+100 sx/sy（float）；+80/+84 平面碼；+B0 hirate；+38（E3→16，否則 1）；+1C=1、+88=0、+90=1、+C0=0 | 公式寫的 32 個 canvas 字 | ISPF `row`；AD:265（對 FUN_c0439d18 實跑）；+1C/+88/+90/+C0 的意義沒有紀錄 | 移植 |
| `standby[]` (core.c:776-777) | min(2000 或 1334, 可見·p·s / 3072) | 原廠待機 profile 的可見尺寸 | ISPC standby_diffs | 移植 |
| `core_line_hmax` (core.c:792-798) | ceil(w·2/29)；14-bit 且 w>4192 → ≥911 | R11／R15 的 HMAX | 見 `CD_LINE_PX_*`、`CD_WIDE14_*` | 上機量測 |
| `zr()` (core.c:840-844) | z < 1026 → 1024 | 0.2 % 內當 1:1（錄影改裁切） | QPY:121；門檻沒有理由紀錄 | 僅註解 |
| `crop_ok` (E) (core.c:849-852) | 0 ≤ b−o ≤ lim 且損失 ≤ 1.5 % | 精確合併 | 見 `CD_Q_CROP_*`；Bei 11-10「2x2 3x3 6x6 最重要」 | Bei 決定 |
| (V) 規則 (core.c:875-884) | RWZM 開的配方：垂直比例改成保比例那個（否則 1:1），條件是多裁 1..12 列且餘量夠 | 精確合併 | QPY；validation/20261110-binning-exact | 僅註解 |
| `q_pick` (core.c:909-920) | 同一品質取 fps 最高的讀出變體，平手取先列的 | 每個品質一筆 | QPY pick | 移植 |
| `short_ok` (core.c:924-927) | rec ≤ RES 且每軸少 ≤ tol | 寬容判定 | SPEC（2 %） | Bei 決定 |
| `r16_rows` (core.c:936-941) | 偶數；有 tol 時整幀少 ≤ tol 就用整幀 | R16 的列數 | QPY r16_rows | 移植 |
| `vmargin` (core.c:953-960) | R·1024 − (y0 + rec_h)·z，y0 = (est − rec_h)/4·2 | 錄影下方剩幾列 RWZM 輸入（×1024） | 註解：ContSet_Adr1 @C031BE60 的擺法；validation/20261110-vertical-margin | 韌體事實 |
| `VM_OFF` (core.c:952) | 2^40 | RWZM 關時的「無限餘量」記號 | 內部約定 | 結構 |
| `q_margin` 四步 (core.c:997-1017) | 1 兩軸比例各小一級；2 較短的錄影（tol 內）；3 兩者；4 用 3 % 再試 2-3；都不行 → 不列 | 垂直餘量修正（837 個預設裡 62 個不列） | AGENT_BRIEF 0.0.5test；Bei 11-10（不加列、RS／fps 不變） | Bei 決定 |
| `qualities` 輸入檢查 (core.c:1036-1038) | 負尺寸、cap < 1 fps、tol > 1 → `CORE_E_INPUT` | — | core.h 註解 | 結構 |
| `rs_us` (core.c:1086) | round(hm·lines/CLK·1e3, 3)×1000 | 捲簾時間 | SPEC（RS = HMAX × 讀出行數 ÷ 72 MHz） | Bei 決定 |
| `vis_w / vis_h` (core.c:1085) | rec − 16 / − 10 | 看到的尺寸 | SPEC | Bei 決定 |

### 4.6 `qs/slqs.c`

#### 4.6.1 韌體位址

| 名稱（檔:行） | 值 | 用途 | 依據 | 可信度 |
|---|---|---|---|---|
| `F_CTOR/F_OPEN/F_READ/F_WRITE/F_SEEK/F_CLOSE/F_DTOR` (slqs.c:58-64) | 0xC0365E90 / 5FB0 / 6060 / 60E8 / 61E0 / 6020 / 5ED0 | 韌體檔案 API：把設定記錄寫回自己的 BIN | RC ogc.c 同七個位址；記憶 file-api-open-modes；DEC | 移植 |
| open 模式 `7` (slqs.c:1774) | 7 | 覆寫、不截斷、不建立檔案 | 記憶 file-api-open-modes、sup-writeback-must-not-create | 僅註解 |
| `FO_BYTES` (slqs.c:65) | 0x800 | 檔案物件暫存大小（DMA 區） | 沒有紀錄；build_slqs.py:55 `DMA_BYTES = 0x800 + 0x400` 同值 | 無依據 |
| `MOV_SELECTOR / MOVREC_DEFAULT / MOVREC_SEL21 / XMP_FOBJ_PTR / MOV_ACTIVE` (slqs.c:66-70) | 同 ap.c 的 `AP_MOV_*` | `busy()`：錄影中鎖住七格 | RC ogc.c | 移植 |
| `UIC_DRAW` (slqs.c:112) | 0xC38D3D0C | GUI 的 DrawingObserver；我們註冊在它那一組的後面 | qs/README.md；live7 2026-10-29（註解）；DEC | 上機量測 |
| `DRAW_CTRL` (slqs.c:113) | 0xC3783020 | DrawController | QRN；research OSD_PERSISTENT_MARKER.md | 韌體事實 |
| `DRAW_LAYERS` (slqs.c:114) | ctrl+0x58 | 4 個圖層 | qs/README.md；OSD_PERSISTENT_MARKER.md | 韌體事實 |
| `DRAW_COUNT` (slqs.c:115) | ctrl+0x48 | 每組觀察者數（3 格，滿了韌體 assert） | 只有註解（FUN_c0528300 asserts at 3） | 僅註解 |
| `F_OBS_ADD / F_OBS_DEL / F_DRAW_REQ` (slqs.c:116-118) | 0xC0528300 / 0xC05283D8 / 0xC05284E8 | 加／移除觀察者、要求重畫 | qs/README.md；OSD_PERSISTENT_MARKER.md；DEC | 韌體事實 |
| `QS_STATE_FN` (slqs.c:119) | 0xC05666A0 | QS GUI 狀態；+0xBC = 焦點格的內部 id | qs-container/README.md；DEC | 韌體事實 |
| `QS_GET_FN` (slqs.c:120) | 0xC0061B08 | CINE 版面第 k 格的內部 id | research/ui/CUSTOM_QS.md；DEC | 韌體事實 |
| `SETTINGS_FN` (slqs.c:121) | 0xC0057AE8 | = `AP_GET_OBJ` | RC | 移植 |
| `QS_SUB_ID0` (slqs.c:122) | 70 | 內部 id ≥ 70 是容器的臨時子 QS（70..77）：這時不畫 QR | qs-container（qsct.c，未讀） | 僅註解 |
| `QSC_UI_BASE / QSC_INT_BASE` (slqs.c:123-124) | 49 / 54 | 容器 ui_id → 內部格 id | 註解：qsct.c UI_BASE／INT_BASE（未讀） | 僅註解 |
| `F_MUTEX_LOCK / F_MUTEX_UNLOCK` (slqs.c:125-126) | 0xC0010298 / 0xC00102D0 | DrawController 的鎖（mutex 在 ctrl+0x78，slqs.c:1412） | research DIR_ENUM_API.md；DEC | 韌體事實 |
| `UIC_OWNER / UIC_OWNER_VT` (slqs.c:127-128) | 0xC37859E0 / 0xC0D1D6C4 | QS 頁發佈時的擁有者與它的 vtable | qs/README.md；DEC | 僅註解 |
| `UIC_RECS / UIC_RECS_END` (slqs.c:129-130) | 0xC37B7060 / 0xC37B71A0 | 十筆 0x20 B 的 UIC 紀錄（mode 0/2 且寬高 > 0 才算 QS 頁在） | 只有註解（C055F0F0()+0x18） | 僅註解 |
| 媒體讀取 `0xC0366A98 / 0xC0518410 / 0xC0518490 / 0xC31CAA80 / 0xC006D530 / 0xC00913F8` (slqs.c:946-964) | — | drv(1/5)、SSD ready、掛載、MediaSelect 項目與值 | validation/2026-10-29-media/LOG.md §5、ssd_run.py；MB | 上機量測 |
| `BIT_SET` (slqs.c:557) | 0xC04AAE08 | 選單 BIT 列的原廠 setter（MenuAction_w71c1 v74） | BD:71-75 [驗 decomp]；SPEC 11-08；DEC blk_c04.c | 韌體事實 |
| `BIT_POST` / `GUI_POST_INT` (slqs.c:558, 2360) | 0xC0593F30 | 把變數訊息丟進 GUI 佇列 | BD；RC ogc_files.c；research CUSTOM_QS.md | 韌體事實 |
| `QRT_OBJ_VT` (slqs.c:1442) | 0xC3588D68 | QR 解碼物件的 vtable 字（頁面進入時才換、離開還原） | QSD §11 | 韌體事實 |
| `QRT_VT_STOCK / QRT_VT_RTTI / QRT_VT_DTOR / QRT_DECODE` (slqs.c:1443-1446) | 0xC2DFE860 / 0xC2DFE88C / 0xC05C4640 / 0xC05C4E50 | 原廠 XC_QrCode vtable 與它的四個字 | QSD；DEC | 韌體事實 |
| `QRT_DST_MAX` (slqs.c:1447) | 0x35A | 原廠解碼輸出緩衝大小 | 註解（FUN_c05c49f0） | 僅註解 |
| `MQR_VT` 與 `MQR_V12/V62/V72/V73` (slqs.c:1448-1452) | 0xC0CD35C4 +0x30/+0xF8/+0x120/+0x124 | MenuQrCodeReadHandler 的 vtable 格 | QSD；validation/20261104-qr-scan-build* | 韌體事實 |
| `MQR_BASE_V62` (slqs.c:1453) | 0xC046C118 | 基底類別的 v62 | 只有註解；DEC 有此函式 | 僅註解 |
| `MQR_S_V62/V72/V73` (slqs.c:1462-1464) | 0xC0476DF0 / 6B38 / 6BB0 | 三個格的原廠值（claim 核對） | QSD；validation/20261108-qr-rec-revert | 韌體事實 |
| `LV_EXE / LV_READ_MODE` (slqs.c:1454-1455) | 0xC0370CF8 / 0xC03714A8 | LV 執行器、QR 讀取模式開關 | QSD；validation/20261104-qr-scan-build3 | 韌體事實 |
| `KEY_DEV / KEY_POST` (slqs.c:1456-1457) | 0xC02DBAF0 / 0xC02DBBE8 | 送按鍵碼進按鍵佇列 | notes/MENU_DESIGN.md；validation/20261104-qr-scan-build3 | 韌體事實 |
| `KEY_QS_ON / KEY_QS_OFF` (slqs.c:1458-1459) | 0x22 / 0x23 | QS 鍵的按下／放開碼 | 註解（shell 按鍵表 .data 0xC2F205C0）；validation/20261104-qr-scan-build3 | 僅註解 |
| `MQR_PHASE_END` (slqs.c:1460) | 3 | handler +0x30 = 3：結束訊息什麼都不做 | 註解；QSD | 僅註解 |
| `STBY_V72 / STBY_V72_STOCK` (slqs.c:2355-2356) | 0xC0CD7A88 / 0xC0481D80 | 待機畫面進入的 vtable 格（開機套用的觸發） | validation/20261105-boot-apply2/README.md；IMG✓（該格 = C0481D80） | 韌體事實 |
| `TK_CRE_TSK / TK_STA_TSK / TK_SLEEP_MS` (slqs.c:2357-2359) | 0xC0016A58 / 0xC0016BC0 / 0xC03705D8 | 建任務、起任務、睡眠 | research TASK_PRIORITY_MAP.md、TASK_ABI_VERIFIED.md；DEC | 韌體事實 |
| `GUI_WATCH / GUI_OBJECT` (slqs.c:2361-2362) | 0xC0560FB0 / 0xC37B7048 | 訂閱變數變更、GUI app 物件 | RC ogc_files.c；research CUSTOM_QS.md | 移植 |

#### 4.6.2 設定記錄、上限、表格

| 名稱（檔:行） | 值 | 用途 | 依據 | 可信度 |
|---|---|---|---|---|
| `CFG_MAGIC` (slqs.c:72) | "SL42" | BIN 檔頭後 cfg 區的記號；不合 → `SL_RELEASE` | build_slqs.py:48 同值 | 結構 |
| `REC_MAGIC / REC_VERSION` (slqs.c:73-74) | "SLQ2" / 2 | 設定記錄記號與版本；不合 → 用預設 | build_slqs.py:58-59；slqs.c 檔頭「記錄維持版本 2」 | 結構 |
| `REC_WORDS` (slqs.c:1713) | 2+30+4×8+1 = 65 | 記錄字數（含 FNV-1a 檢查碼） | build_slqs.py:56 同式 | 結構 |
| 記錄欄位 1：`dcw, dch` (slqs.c:188) | px | DC 裁切 | SPEC DC 節 | Bei 決定 |
| `dclock, reslock` | 0/1 | DC／RES 比例鎖 | SPEC「比例：上鎖／解鎖」 | Bei 決定 |
| `daw, dah, raw, rah` | px | 上鎖或選預設當下的比例（不逐步重算） | SPEC「10-29 邏輯檢查後的修正」 | Bei 決定 |
| `rat` (slqs.c:189) | 0..4 | RES 相對 DC 的倍率索引（×1、2/3、1/2、1/3、1/6） | SPEC 定案 2、4 | Bei 決定 |
| `resk` | 0 或 KL 索引+1 | 固定 K／HD／1x2／1x3 的標籤（記名稱） | SPEC「固定 K 記成標籤」 | Bei 決定 |
| `custom, cw, ch` | — | 自訂 RES（像素） | SPEC 定案 1、4 | Bei 決定 |
| `nmem, mem[8][4]` (slqs.c:190) | — | 每個裁切底下記住的自訂 RES | SPEC 定案 1；容量 8 見 `N_MEM` | Bei 決定 |
| `fps_n, fps_d` (slqs.c:191) | — | 所選格率 | SPEC FPS 節 | Bei 決定 |
| `fc_n, fc_d` | — | 唯一保留的細調格率 | SPEC「外面只保留一個細調值」 | Bei 決定 |
| `fine` | 0/1 | 細調模式中（不存進記錄） | SPEC | Bei 決定 |
| `rq, rd_ok, rd[7]` (slqs.c:192) | — | 使用者選的配方（ad<<16\|mh<<12\|mv<<8\|hb<<4\|vb）與七個參數 | SPEC「選了的 recipe 不會被覆蓋」 | Bei 決定 |
| `kh, kv, km` (slqs.c:193) | 0..5, 0..5, 0/1 | ISP bin 的核與 SOFT/STD | SPEC「ISP bin 的選項／模式」 | Bei 決定 |
| 記錄**不含**位元深度 | — | 位元深度存在原廠設定（MV_DNGQuality），不在這個記錄裡 | BD「Source of truth = the stock bit-depth setting」；SPEC 11-08 | Bei 決定 |
| `rec_load` 檢查 (slqs.c:1752-1758) | 尺寸 16／2 對齊、256×144..6048×4040、rat<5、resk≤11、鎖 ≤1、核 ≤5 等 | 壞記錄 → 用預設 | 見各上限 | 結構 |
| `rec_load` CPU×2 轉換 (slqs.c:1757) | rd[K_HB]==2 → 1；rq 的 hb 2 → 1 | 舊記錄裡的 ISP HBIN 2（已移除）改成 1 | validation/20261105-cpux2-archive（live 11-05：103 MB/s，需要 457） | 上機量測 |
| 初始 S (slqs.c:2569-2570) | DC 6048×3402（HD）、鎖、rat 3（÷3）、59.94、kh=kv=1 | 沒有記錄時的預設 | preview/dcres.html 的初始 S；kh=kv=1 = (1,2,1)「預設，原廠 record 0 用的」(SPEC)；HD／÷3／59.94 沒有理由紀錄 | 僅註解 |
| `N_DC` / `DCW[] DCH[] DCN[]` (slqs.c:75,151-153) | OG 6048×4040、HD 6048×3402、S35 4192×2358、APS-C 3952×2624、S16 2096×1240、SQ 4032×4032 | DC 預設 | SPEC「常見裁切（matrix 現值）」Bei 10-29 | Bei 決定 |
| `N_RAT` / `RAT_N[] RAT_D[]` (slqs.c:76,154) | 1, 2/3, 1/2, 1/3, 1/6 | RES 乾淨倍率 | SPEC 定案 2、4 | Bei 決定 |
| `N_KL / N_KHD` / `KL_W[] KL_H[] KL_N[]` (slqs.c:77-78,155-157) | 1K..6K（1024..6144）、UHD 3840×2160、FHD 1920×1080、1x2、1x3 | RES 固定清單 | SPEC RES 節（1K–6K）；UHD/FHD 只在 HD 上；1x2／1x3 = 0.0.6test（Bei 11-10） | Bei 決定 |
| `VM_ROWS` (slqs.c:79) | 10 | ÷6 預設少 10 列（留垂直餘量） | QPY:65；AGENT_BRIEF 0.0.6test | 僅註解 |
| `DIVK[8]` (slqs.c:158) | 1,2,3,4,5,6,8,12 | 倍率提示文字認得的除數 | preview/dcres.html 同值；沒有理由紀錄 | 無依據 |
| `N_MEM` (slqs.c:80) | 8 | 記住幾個裁切的自訂 RES；滿了丟最舊（網頁版全部保留） | 沒有紀錄 | 無依據 |
| `N_LIST` (slqs.c:81) | 16 | RES 清單容量（5＋7＋2＋2 = 16，剛好） | 結構上界 | 結構 |
| `N_STD` / `STD_N[] STD_D[] STD_S[]` (slqs.c:82,160-166) | 29 個：23.976 … 1000 | FPS 常用格率 | SPEC「常用格率（23.976 … 1000）」；每一個格率為何入選沒有紀錄；menu_lists.py 同表 | Bei 決定 |
| `N_FPS` (slqs.c:83) | 29 + 2×80 + 2 | FPS 清單容量 | 結構上界 | 結構 |
| `MAXR` (slqs.c:84) | 80 | 每個 DC×RES 保留的配方數；core 回超過 80 → 整格當「沒有資料」 | 沒有紀錄；core 上限是 160（`CORE_MAX_QUAL`） | 無依據 |
| `N_CACHE` (slqs.c:85) | 4 | 配方快取格數 | 沒有紀錄（效能） | 無依據 |
| `WMIN / HMIN` (slqs.c:86-87) | 256 / 144 | DC／RES 的最小尺寸 | preview/dcres.html:227 同值；沒有理由紀錄 | 無依據 |
| `WMAX / HMAX` (slqs.c:88-89) | 6048 / 4040 | DC 的最大尺寸 | SPEC（OG 6048×4040） | Bei 決定 |
| `TXT / FT` (slqs.c:90-91) | 64 / 64 | 文字緩衝 | 容量 | 結構 |
| `TOL_NUM / TOL_DEN` (slqs.c:93-94) | 1/50 = 2 % | 可見寬容（= `APC_TOL_*`） | SPEC「看到的尺寸與寬容」Bei 10-29 | Bei 決定 |
| `NATIVE_W[4]` (slqs.c:574) | 6048, 5040, 4144, 3984 | DC WIDTH 粗調會停的原生讀出寬 | SPEC「感光元件原生寬度標點」Bei 10-30、11-02 修正；RULES（約 1582 行） | Bei 決定 |
| `HW_MODES[9]` (slqs.c:167) | 1x1,1x2,1x3,2x1,2x2,2x3,3x2,3x3,3x6 | 感光元件有的合併（反灰原因「no 3x1」用） | SPEC「反灰要寫原因」；RULES §72 | Bei 決定 |
| `KERN[6]`, `MODE[2]` (slqs.c:168-169) | (1,1,1)(1,2,1)(1,4,1)(1,6,1)(1,14,1)(0,1,0)；SOFT/STD | ISP bin 核的顯示文字 | SPEC「ISP bin 的選項」；open-gate/build/imx410_binfilt.py KERNELS | Bei 決定 |
| `OPTS_B[13]` (slqs.c:2026) | 1, 3×6×2 | ISP bin 選項：1，SOFT×6，STD×6 | SPEC；註解 live5（STD 選不到） | Bei 決定 |
| `SL_LE` (slqs.c:171) | "<" | 相機字型沒有 ≤ | SPEC；註解 live5 | 上機量測 |
| `FN_LABEL / FN_NAME / FN_ICON / SUB_LABEL` (slqs.c:173-177) | — | 七個功能與子格的標題、名稱、圖示 | SPEC；AGENT_BRIEF「只用原廠字串」 | Bei 決定 |
| `QSC_F_REPLACE(12/23/25/21)` (slqs.c:2579-2582) | DC→12、RES→23、FPS→25、FORMAT→21 | 取代原廠 QS 的哪一格（內部 id） | qsprobe/validation/2026-10-28-live/LOG.md:9（CINE 版面 `21 12 23 25 …`）；id 對功能的對應見 research/ui/CUSTOM_QS.md（未核對） | 上機量測 |
| `QSC_F_CINE / QSC_F_LOCK_REC / QSC_F_TITLE / QSC_F_DIAL_HINT` (slqs.c:2578-2585) | — | 只在 CINE、錄影中鎖、顯示標題、顯示轉盤步數 | qs-container/qsc.h；SPEC | 結構 |
| 子格數 (slqs.c:2591) | DC 3、RES 3、RECIPE 7、FPS 1 | 子 QS 的格數（最多 7＋主功能） | SPEC「子 QS 最多 7 格加上主功能」 | Bei 決定 |
| `cfg` 欄位 `magic, version, state_off, dma_off, rec_off` (slqs.c:2553) | — | BIN 裡的佈局（由 build_slqs.py 寫） | build_slqs.py:309 | 結構 |
| `sup_entry` 檢查 (slqs.c:2560-2563) | loader 服務版本 ≥ 6、cfg 版本 = 2、區塊放得下 | 不合 → 不載入 | build_slqs.py | 結構 |

#### 4.6.3 位元深度（細節見第 3 節）

| 名稱（檔:行） | 值 | 用途 | 依據 | 可信度 |
|---|---|---|---|---|
| `rec_bits()` (slqs.c:534-537) | AD 14 且兩軸 1024 且無 bin → 14，否則 12 | 配方自己錄的位數 | SPEC「錄的位數」Bei 10-30；notes/RWZM_14BIT_CHECK.md | 上機量測 |
| `depth_now()` (slqs.c:542-551) | 8/10/12 | 讀原廠位數（每個版面讀一次） | BD；SPEC 11-08 | 韌體事實 |
| `depth_set()` (slqs.c:559-566) | 8→(4,0)、10→(3,1)、其他→(0,2) | 寫原廠位數：setter 給 eRawBitType、再貼 MV_DNGQuality 列值 | BD:71-75 [驗 decomp]；SPEC 11-08；**沒上機** | 韌體事實 |
| `depth_idx()` (slqs.c:567) | 8→0、10→1、其他→2 | FORMAT 選項索引 | SPEC 11-08 | Bei 決定 |
| `out_bits()` (slqs.c:569-573) | 原廠 12 → `rec_bits`；否則原廠值 | 實際錄的位數（FORMAT 小字、MB/s、defaultPick） | BD；SPEC 11-08 | Bei 決定 |
| `st.bd.read_at, ok, bits` (slqs.c:285) | — | 位數快取 | BD | 結構 |
| `st.md_force` (slqs.c:229) | 1 + (位數<<16 \| ssd<<8 \| sd_mode) | 離線測試取代相機讀值（sq_test 11）；位元 16..23 = 位數（0 = 讀韌體） | BD「sq_test 11 bits 16..23」 | 結構 |
| FORMAT 選項 (slqs.c:2076-2079) | "8bit"、"10bit"、"<配方自己的>bit"、"MOV"（灰，`grey = 8`） | QS FORMAT 格下方選項 | SPEC「FORMAT 轉盤直接選位數」Bei 11-08 | Bei 決定 |
| FORMAT.adj (slqs.c:2260-2263) | 一次一格、到兩端停、選不到 MOV | 轉盤 | SPEC 11-08 | Bei 決定 |

#### 4.6.4 規則與容差

| 名稱（檔:行） | 值 | 用途 | 依據 | 可信度 |
|---|---|---|---|---|
| `same / ge_tol / gt_tol / lt_tol` (slqs.c:371-378) | 5e-4 fps | 格率「相等」「到得了」的容差 | preview/dcres.html:336,343 同值；沒有理由紀錄 | 無依據 |
| `usable()` (slqs.c:527) | 配方最高格率 ≥ 所選 − 5e-4 | 配方在目前 FPS 能不能用 | SPEC（DC→RES→FPS→RECIPE，配方不拉低 FPS） | Bei 決定 |
| `rate_q` (slqs.c:365) | CLK / (hm × lo) | 配方最高格率 | SPEC FPS 節 | Bei 決定 |
| `fps_max` 上限 (slqs.c:642) | 1000 | FPS 清單上限 | SPEC「上限 1000」 | Bei 決定 |
| `fps_list` (slqs.c:655) | 常用格率＋每個預設配方的最高＋一個細調值；超過最高的反灰 | FPS 清單 | SPEC FPS 節 | Bei 決定 |
| `fix_fps` (slqs.c:705) | 超過新上限 → 最高的可用常用格率 | DC／RES 改變後 | SPEC「10-29 邏輯檢查後的修正」 | Bei 決定 |
| `fine_step` (slqs.c:726) | VMAX ±1，後轉盤 10 步；顯示沒變就再走 | 細調 | SPEC「AEL = 細調」 | Bei 決定 |
| `vmax_of` (slqs.c:1021) | ceil(CLK·fd/(hm·fn))，夾在 lo..16384 | 所選格率的 VMAX | SPEC；`CD_VMAX_MAX` | 移植 |
| `dpick_before`（defaultPick）(slqs.c:590) | 1 垂直合併最接近；2 **錄的位數高**；3 水平最接近；4 RS 大 | 沒選過配方時的預設 | SPEC「配方預設」Bei 10-29、10-30（比錄的位數） | Bei 決定 |
| `nearest()` (slqs.c:602) | 參數差異數最少，平手取格率高 | 選的配方用不了時的替代 | SPEC「暫時改用最接近的可用 recipe」 | Bei 決定 |
| `k_label` (slqs.c:388) | 寬÷1024 取最近的整數或 .5（< 0.75K 用一位小數） | K 標籤 | SPEC RES 節 | Bei 決定 |
| `res_list` 高度 (slqs.c:416) | 整數倍用 floorEven(H/k)；非整數用寬×比例；÷6 再 −10 | RES 清單 | SPEC 定案 8；0.0.6test | Bei 決定 |
| 預設吸附 (slqs.c:2231) | 寬 ±16 px、高 ±2 內吸到預設 | WIDTH／HEIGHT 調到接近預設 | SPEC「寬高在一步以內接近預設時直接吸到預設上」 | Bei 決定 |
| `asp_near` (slqs.c:2169) | 2/1000 | 鎖比例時要吸附的預設比例要在 0.2 % 內 | 沒有紀錄 | 無依據 |
| 轉盤步 (slqs.c:2218) | 寬 16（粗 ×10）、高 2（粗 ×10） | WIDTH／HEIGHT | SPEC 定案 10（前轉盤維持 16 px） | Bei 決定 |
| `visible()` 短判定 (slqs.c:807) | vis_h+10 < rh 或 vis_w+16 < rw | 黃色標示 | SPEC 寬容節 | Bei 決定 |
| `rwzm()` (slqs.c:930) | z < 1029 顯示 1:1 | RWZM 文字 | SPEC「RWZM 在 0.5 % 以內都顯示 1:1」 | Bei 決定 |
| `rw_on` (slqs.c:818) | z > 1024 | 提示 "+RW" | AGENT_BRIEF 0.0.6test（Bei 11-10） | Bei 決定 |
| mm 換算 (slqs.c:1834) | 35.9 mm / 6048 px | DC 小字 | SPEC「mm 換算」 | Bei 決定 |
| `media_rc` 速率 (slqs.c:972) | SSD 390、UHS-II 240、其餘 87 MB/s | MB/s 的媒體負載率 | MB:212-214（`sdcard test3` 390 [量]、UHS-I 87 [量]） | 上機量測 |
| `media_rc` cluster (slqs.c:974-975) | SSD 524288、SD 131072 | 每幀寫入向上取整的單位 | MB:212（1 TB 512 KiB、≤512 GiB 256 KiB）——程式固定用 512 KiB；SD 131072 未查到 | 僅註解 |
| 媒體判定 (slqs.c:967-969) | 只有一邊掛載就用那邊，否則用存的選擇；SSD 還要 ready | SD 或 SSD | validation/2026-10-29-media/LOG.md §5（method B） | 上機量測 |
| 未壓縮幀大小 (slqs.c:989) | W×H×b/8 + 79184 | MB/s 大字 | MB:9-10,26（檔頭 79184 B [量]） | 上機量測 |
| lossless bpp (slqs.c:987-988) | 5.0，14-bit +2，1:1 +1.5（×16 = 80+32+24） | LL 預測 | 註解「MB v2（Bei 10-29: conservative）」；MB:12 現行寫的是 4.7 + 0.5·log2(ISO/100)…（與程式不同） | 僅註解 |
| tile 格 (slqs.c:991-996) | 寬 32..512（32 倍數）、高 16..512（16 倍數）、≤160 格、成本 = 補白面積 + 32250×格數 | 原廠 tile 規則 | MB:132-133（tile_grid.h） | 移植 |
| lossless 幀大小 (slqs.c:998) | px×b16/128 + 80×n + 80896 | LL 幀 | 80／80896 在 MB 沒查到 | 無依據 |
| 引擎時間 (slqs.c:1002) | gpw·gph·47/10000 + gnx·gph·46/100 + 2000 us | 每幀壓縮時間 → 超過的幀寫 raw | 47／46／2000 在 MB 沒查到（記憶 ljpeg-throughput-measured 有 169.7 Mpix/s，未核對換算） | 無依據 |
| 寫入時間 (slqs.c:1010) | 幀（取整到 cluster）/ 速率 + 510 us | 負載率 | 510 us 沒查到 | 無依據 |
| `LL_MAX_FRAME` (slqs.c:145) | 16 MiB | lossless 拒絕超過的幀 → "LL —" | MB:239（PROGRESS_20260930 §10） | 移植 |
| `ll_no` 8-bit (slqs.c:999) | b == 8 | lossless 只收 10／12-bit | BD（fpSup/lossless/control.c capture_eligible）；BD 也指出同一個檢查會拒絕 14，但這裡照樣估 | 僅註解 |
| MB/s 近似旗標 (slqs.c:1977) | dl > 750 ‰ | LL 負載 > 75 % 標近似 | 沒有紀錄 | 無依據 |
| `SCAN_SHOW_US` (slqs.c:1465) | 30 s | QR 掃描結果在格子上顯示多久 | 沒有紀錄 | 無依據 |
| QR 解碼影像界限 (slqs.c:1578) | 64..2048 px | 我們的解碼器只收這個範圍 | 沒有紀錄 | 無依據 |

#### 4.6.5 QR

| 名稱（檔:行） | 值 | 用途 | 依據 | 可信度 |
|---|---|---|---|---|
| `QR_URL` (slqs.c:104) | https://ijigen.github.io/fpSup/sensor_lab_imx410/# | 碼的網址前綴 | QRN §3.4；site/README.md | Bei 決定 |
| `QR_CHARS` (slqs.c:105) | 37 | 213 bit + CRC-8 + 1 pad = 222 = 37×6 | 算式 | 結構 |
| `QR_VER / QR_N / QR_DATA_CW / QR_EC_CW` (slqs.c:106-109) | 5 / 37 / 108 / 26 | QR Version 5-L | QR 規格；QRN | 結構 |
| `QR_QZ` (slqs.c:110) | 2 模組 | 靜區 | 註解：Bei 10-29（≥ 2）；QR 規格是 4 | Bei 決定 |
| `QRD_BYTES` (slqs.c:111) | 9600 | 解碼器工作區 | `_Static_assert`（qrdec.c 之後） | 結構 |
| `OSD_W / OSD_H` (slqs.c:131-132) | 1024 / 682 | 主 OSD 層（ARGB4444） | QRN:23；live6／live7 截圖 | 上機量測 |
| `TILE_W/H, TILE_Y0, TILE_DY, TILE_BX, TILE_BY` (slqs.c:135-140) | 256, 223, 77, 231, 4, 5 | QS 格子與對焦框的位置 | 註解 live6 2693／live7 2726；QRN:320 | 上機量測 |
| `QR_SIDE_MAX` (slqs.c:141) | 211 | 對焦框內側 | 算式 | 結構 |
| `QR_SHADOW` (slqs.c:142) | 44100 | 蓋掉的像素備份（205² = 42025 ＋餘量） | 算式；QRN:320 | 結構 |
| `ARGB_WHITE / ARGB_BLACK` (slqs.c:143-144) | 0xFFFF / 0xF000 | QR 的兩個顏色 | ARGB4444 | 結構 |
| `N_QF / QF_BITS` (slqs.c:1077-1078) | 27 / 213 | 欄位數與總位元 | QRN §3.4 | 結構 |
| QF 0 `VER` | 4 bit，值 1 | 版本 | QRN §3.4 | 結構 |
| QF 1-2 `DCW, DCH` | 13, 12 | DC 裁切 | 同上 | 結構 |
| QF 3-4 `RESW, RESH` | 13, 12 | RES | 同上 | 結構 |
| QF 5 `FPS` | 5 | 0..28 常用格率索引、29 細調／其他、30 配方最高 | 同上 | 結構 |
| QF 6-7 `VMAX, HMAX` | 15, 16 | 格率的 VMAX、HMAX | 同上 | 結構 |
| QF 8 `AD` | 2 | 0=11、1=12、2=14（**AD 位數，不是錄的位數**） | SPEC「QR 的 ad 照舊是 14」 | Bei 決定 |
| QF 9-10 `MH, MV` | 2, 3 | 感光元件合併 | 同上 | 結構 |
| QF 11-12 `HBIN, VBIN` | 4, 4 | ISP bin | 同上 | 結構 |
| QF 13 `KEY` | 6 | 讀出 key 索引 | 同上 | 結構 |
| QF 14-16 `KH, KV, KM` | 3, 3, 1 | 核與模式 | 同上 | 結構 |
| QF 17 `RCP` | 1 | 配方是 CUSTOM | 同上 | 結構 |
| QF 18-19 `VISW, VISH` | 13, 12 | 看到的尺寸 | 同上 | 結構 |
| QF 20 `RS` | 17 | 捲簾時間 us（上限 131071） | 同上 | 結構 |
| QF 21 `FMT` | 1 | 0 = DNG | 同上 | 結構 |
| QF 22 `RESC` | 1 | RES 是 CUSTOM | 同上 | 結構 |
| QF 23-24 `SCW, SCH` | 13, 12 | 感光元件裁切 | 同上 | 結構 |
| QF 25-26 `WINW, WINH` | 13, 12 | ISP 視窗 | 同上 | 結構 |
| QR **不帶原廠位元深度** | — | 掃碼不會還原 8／10-bit | BD「QR payload v1 (it carries no depth)」 | 僅註解 |
| CRC-8 (slqs.c:1109-1113) | poly 0x07、init 0 | 213 bit 的檢查碼 | QRN §3.4 | 結構 |
| `QF_INPUT` (slqs.c:1479) | 欄位 0-5、8-12、14-16、21、23、24 | 舊碼只比對「輸入」欄位，其餘由現在的 core 重算 | 註解：Bei（舊碼要繼續能用，0.0.5test） | Bei 決定 |
| `qr_map_rate` (slqs.c:1491-) | pick 30 → 配方最高；29 → 不快於碼的最快 VMAX 步 | 垂直餘量改動後的格率對應 | AGENT_BRIEF 0.0.5test | 僅註解 |

#### 4.6.6 開機套用

| 名稱（檔:行） | 值 | 用途 | 依據 | 可信度 |
|---|---|---|---|---|
| `BOOT_POLL_MS` (slqs.c:2347) | 100 | 輪詢間隔 | validation/20261104-boot-apply/README.md:17 | 僅註解 |
| `BOOT_STABLE` (slqs.c:2348) | 5 | `ap_boot_ready` 連續成立幾次才貼訊息（約 0.5 s） | 同上 | 僅註解 |
| `BOOT_GAP_US` (slqs.c:2349) | 1.5 s | 兩次貼訊息的間隔 | slqs.c 註解；validation README 沒寫理由 | 僅註解 |
| `BOOT_TRIES` (slqs.c:2350) | 20 | 最多貼幾次 | validation/20261105-boot-apply2/README.md:48 | 僅註解 |
| `BOOT_VAR` (slqs.c:2351) | "SLM_Boot" | 私有 app 變數 | 設計 | 結構 |
| `BOOT_PRIORITY` (slqs.c:2352) | 28 | 輪詢任務優先權 | boot-apply2/README.md:54（低於 UI、shell 25、gyro 20；writer 也是 28） | 僅註解 |
| `BOOT_STACK` (slqs.c:2353) | 0x800 | 任務堆疊 | boot-apply/README.md:17（2 KiB）；大小沒量過 | 僅註解 |
| `BOOT_PARK_MS` (slqs.c:2354) | 0xFFFFFF | 做完後每約 4.7 小時醒一次 | 註解 | 僅註解 |
| 任務屬性 (slqs.c:2435-2436) | 0x41、名稱 "LSBOOT" | tk_cre_tsk 參數 | research TASK_ABI_VERIFIED.md（未核對 0x41） | 僅註解 |

#### 4.6.7 `struct st` 的其他欄位

| 名稱（檔:行） | 值 | 用途 | 依據 | 可信度 |
|---|---|---|---|---|
| `svc, block, rec_off, dma_off` (slqs.c:203-205) | — | loader 服務、區塊、記錄與 DMA 區位移 | build_slqs.py | 結構 |
| `s` (slqs.c:206) | `struct sel` | 目前的選擇（= 記錄） | 4.6.2 | 結構 |
| 計數器 `dirty, loaded, writes, write_fails, write_why, leaves, applies, computes, hits, fallbacks` (slqs.c:207) | — | 診斷用；`write_why` 2 = 檔案不是自己、3 = 寫入／讀回失敗 | slqs.c:1767-1784 | 結構 |
| `f[7], sub[7][7], subs[7], t, arg[7][8]` (slqs.c:209-213) | — | 向容器註冊的功能表 | qs-container/qsc.h | 結構 |
| `v, sm, fl, fs` (slqs.c:214-215) | — | 文字緩衝 | — | 結構 |
| `cache[4], tick, memo, memo_ok, memo_key[12], cur, scratch[160]` (slqs.c:217-222) | — | 配方快取與 `cur_recipe` 的 memo | 註解 v0.4.1test | 結構 |
| `list[16], n_list, fl_e[N_FPS], n_fl` (slqs.c:223-226) | — | RES 與 FPS 清單 | — | 結構 |
| `md.read_at, ok, ssd, ssd_ready, ssd_mnt, sd_mnt, sd_mode, ms_a, ms_raw, ms_b` (slqs.c:228) | — | 媒體讀值（每次 QS 讀一次） | validation/2026-10-29-media/LOG.md §5 | 上機量測 |
| `applied.*` (slqs.c:231) | valid, dcw, dch, rw, rh, key, hm, vmax, fps_n, fps_d, kh, kv, km, ri | 下一次要交給 apply 的選擇 | `sq_apply` | 結構 |
| `ap_mem, ap_last, ap_st, ap_init_rc, ap_rc, ap_pushes, ap_boot_owed` (slqs.c:233-237) | — | apply 單元的記憶體與狀態 | ap.h | 結構 |
| `pb_ui_result, menu` (slqs.c:238-239) | — | 回放頁套用結果、選單狀態 | 4.7 | 結構 |
| `qr.*` (slqs.c:241-253) | on, force, group, shows, hides, draws, enc_ret, why, n, scale, x0, y0, side, reg, tile, slot, gui_slot, have_sh, nbuf, buf[4], restores, mask, info[24], obs, vt[8], code, url[96], cw, gen, mat, fn, best, live, prior[4], qs, sh | QR 編碼與繪製狀態 | QRN；qs/README.md | 結構 |
| `lt[16], push_pause` (slqs.c:260-261) | — | leave() 計時與暫停套用（sq_test 29／30） | 註解 | 結構 |
| `scan.*` (slqs.c:263-274) | dvt[5], vt_ok, vt_why, on_page, armed, arms, arm_refused, disarms, decodes, ours, ours_ok, results, sensorlab, invalid, accepted, refused, applied, to_qs, goes, pending, last, last_at, diff, unpack_rc, f[27], code, out, qd | QR 掃描狀態 | QSD §11 | 結構 |
| `boot.*` (slqs.c:276-283) | task, var_ok, polls, ready_polls, posts, runs, done, why, last_rc, last_post, tries, stable, stby_ok, stby_enters, lv_load, entry_rc, tramp[2] | 開機套用狀態 | validation/20261104-boot-apply 等 | 結構 |
| `sq_push` 的 `standby = 1`、`fmt = 0` (slqs.c:1044) | — | 一律要求待機也跑我們的讀出；只送 DNG | AD:346 Bei 10-29；SPEC | Bei 決定 |

### 4.7 `menu/slm_state.h`、`menu/slm_runtime.h`

| 名稱（檔:行） | 值 | 用途 | 依據 | 可信度 |
|---|---|---|---|---|
| `SLM_ROWS` (slm_state.h:4) | 50 | 每個清單最多幾列（FPS 最多 50） | menu_lists.py:42 `CAP['FPS'] = 50`；「50」沒有理由紀錄 | 僅註解 |
| `SLM_TEXT` (slm_state.h:5) | 32 | 一列文字長度 | 容量 | 結構 |
| `SLM_LVTEXT` (slm_state.h:6) | 192 | LV 格率字串（7 個圖、每個最多 25 字元）；0.0.15test 起只放整數的圖（最多 4 個） | 註解算式 | 結構 |
| `slm_row.a, b, enabled, custom, text` (slm_state.h:7-10) | — | 一列：兩個值（寬高或格率 n/d）、可選、是否 CUSTOM、文字 | slm_runtime.h slm_build | 結構 |
| `slm_state` 欄位 `ready, attempted, result, updates, picks, rejected, opened, go, count[3], current[3], sent[3], sending, bank, desc[3], reader, row[3][50], summary[2][3][32], owed, lv_result, lv_on, lv_bank, lv_posts, lvfps[2][2][192]` (slm_state.h:11-22) | — | 選單模型狀態；`result` 非 0 = 設定失敗碼（20/21 列太多、30-41 model、50-52 資源、100+ 頁面套用） | slm_runtime.h | 結構 |
| `SLM_VALUE / SLM_PICK / SLM_COUNT / SLM_LOCK / SLM_SUMMARY / SLM_MODEL`（`SLM_LVFPS` 0.0.16test 起由 `SLM_LV_VAR` 取代） (slm_runtime.h:14-19,205) | 變數名 | 私有 app 變數與 modelCSV 名稱 | notes/MENU_DESIGN.md；menu/slm_page.py（未讀） | 結構 |
| 三個清單 (slm_runtime.h:37-83) | DC：6 個預設＋CUSTOM；RES：QS 的清單＋CUSTOM；FPS：QS 的清單（CUSTOM 一列） | 選單列的內容 | SPEC「生效與選單」Bei 10-29 | Bei 決定 |
| **位元深度列不在這裡** | — | BIT 列是原廠列（menu_lists.py:38 `BIT_ROWS` 三列都可選，值 0/1/2 直接寫原廠變數） | BD；SPEC（第一版 8／10 反灰 → 0.0.3test 可選，Bei 11-08） | Bei 決定 |
| RES 列上限 (slm_runtime.h:49) | n_list ≥ 12 → result 20 | RES 頁只放得下 12 列 | 註解：slm_page.py SPEC cap；menu_lists.py:42（HD 11 個預設＋CUSTOM） | 結構 |
| FPS 列超過 50 的取捨 (slm_runtime.h:61-64) | 只留常用格率、細調值、目前選的 | 放不下時丟配方最高點 | 沒有紀錄 | 無依據 |
| `slm_cell_text` (slm_runtime.h:119-128) | 剛好四位數字的文字加 ".0" | 避免被當成 .nloc 字串 id（1000 = 關閉） | 註解 live2 SS2784 | 上機量測 |
| 變更事件裡不提交 (slm_runtime.h:5-10, 277-285) | 只記錄＋排隊貼變數 | 事件裡重建清單會凍結 | 註解 v0.7.1test（live v1 item 3 凍結）；AGENT_BRIEF | 上機量測 |
| `slm_post` (slm_runtime.h:96) | 0xC0593F30 | 貼整數變數 | 同 `BIT_POST` | 韌體事實 |
| 貼字串變數 (slm_runtime.h:217,233,293) | 0xC0593FE0 | 貼字串指標變數 | RC ogc_files.c；notes/MENU_DESIGN.md | 移植 |
| `slm_lookup` (slm_runtime.h:99-105) | app+0x888、0xC05DB419 | 找 app 變數 | RC ogc_files.c；research MAINB2_ROW_EXTENSION.md | 移植 |
| `slm_variable` (slm_runtime.h:110) | 0xC05DB309 | 定義 app 變數 | RC ogc_files.c；research（7 篇） | 移植 |
| `slm_model` 資源函式 (slm_runtime.h:135-139,154) | 0xC05E0321 / 0xC05D8BD9 / 0xC05D8B79 / 0xC05D8BF9 / 0xC05D8359 / 0xC05D83A9 | 取 modelCSV 資源、實例、介面、通知 | open-gate IMX410_FULL_DESIGN.md；DEC | 韌體事實 |
| `slm_model` 介面核對 (slm_runtime.h:140-141) | f+0x14 = 0xC05F4861、+0x18 = 0xC05F4879、+0x30 = 0xC05F4929、+0x34 = 0xC05F4941、+0x38 = 0xC05F4959 | 五個函式指標不是這些值就不動（result 35） | 第一個在 open-gate IMX410_FULL_DESIGN.md；其餘四個只有程式 | 僅註解 |
| modelCSV 欄 (slm_runtime.h:150) | NO, TEXT, "Popup", "blank", Enabled, Enabled2（"1"/"2" 或 "0"） | 每列六格 | menu_lists.py:43 `CSV_HEADER` | 結構 |
| `SLM_STOCK_RATE[9]` (slm_runtime.h:206) | 23.98 … 119.88 | MOV 時 LV 顯示原廠格率 | `APC_RATES` 順序 | 結構 |
| `slm_lv_text` (slm_runtime.h:203-219) | 整數 = 該頁數字圖（`font_S_`／`font_M_`）＋有小數時小數點圖；小數 = `font_S3_` 數字圖；回傳形狀格 slot = (整數位數 − 1) × 3 + 小數位數在 {0,2,3} 的序號；非數字、0 位或超過 4 位整數、沒有對應形狀的小數位數 → −1、兩段都 " " | LV 格率：「29.」＋「97」＋「FPS」，照原廠位圖的排法與字形 | 0.0.7test Bei 11-15（數字圖）；Bei 2026-11-19 選 B「可以參考 RES-Custom 的做法」；Bei 2026-11-24：原廠位圖好看、問為什麼只有整數用原廠圖 | Bei 決定 |
| `slm_lv_image` (slm_runtime.h:185-195) | `<!` + 字型前綴 + 字元或名稱 + `,BOTTOM>` | 組一個內嵌圖標記 | 原廠 `LV_RemainingRecTimeString*` 的寫法（0.0.7test） | 韌體事實 |
| `slm_lv_post` (slm_runtime.h:221-248) | 每頁只貼「現在這格」的三個變數（單位只在換格時貼一次）；離開的那格三個變數貼 `SLM_LV_BLANK` | 兩個格率不會同時出現 | 0.0.16test 結構（test_runtime） | 結構 |
| `SLM_LV_BLANK`、`SLM_LV_UNIT` (slm_runtime.h:183-184) | " "、"FPS" | 沒在用的格／在用的格的單位，常數字串（GUI 只留指標） | 同 0.0.7test 的空白初值；單位字樣見 `SLM_LVUNIT_S` | 結構 |
| `SLM_LV_VAR[2][3][12]`／`SLM_LV_DIGITS`／`SLM_LV_NFRAC`／`SLM_LV_FRAC`／`SLM_LV_SLOTS`／`SLM_LV_FRAC_FONT`／`SLM_LV_DOT[2]` (slm_lv_page.h，產生的) | `SLM_Lv<S\|M><I\|F\|U><a..l>`；4；3；{0,2,3}；12；`font_S3_`；`font_S_kigou_01`、`font_M_kigou_01` | 每頁每個形狀一組物件（整數＋點／小數／單位）的字串變數名、形狀表、圖名 | 字串變數不能移動 rect（RC 用 clip 移，open-gate/build/res-custom-v4/vr_ui.py:405-433），所以每個形狀一組固定物件；由 slm_lv_page.py 產生 | 結構；偏離 RC 有註解 |
| `SLOT_DIGITS`、`SLOT_FRAC` (slm_lv_page.py:67-68) | 4；(0, 2, 3) | 整數最多幾位；FPS 格文字可能的小數位數 | FPS 清單到 1000（QS_DC_RES_SPEC「FPS」）；slqs.c `STD_S`、`f3_put` | 規格／結構 |
| `SLOT_UNUSED` (slm_lv_page.py:70) | (1,0)、(1,2)、(4,2) | 這三種形狀不建物件（格號與變數保留） | 頁面區塊最多 64 個私有字串（fpSup/fpsup-ui/fpui_stock.c `MAX_STRINGS`），十二種全建要 65；FPS 格文字不會有這三種形狀（`STD_S`、`f3_put`、`SLM_STOCK_RATE`） | 結構 |
| `SLM_LVFRAC` (slm_state.h:11) | 60 | 小數圖的緩衝區：3 個 `<!font_S3_9,BOTTOM>`（各 19）+ NUL = 58，進位 | 註解算式 | 結構 |
| `SLM_LVUNIT_S` (slm_state.h:12) | "FPS" | 單位字樣 | 原廠 LV 位圖 `M_fps_*`／`L_fps_*` 本身畫的字 | 韌體事實 |
| `lvff[2][2][60]`、`lv_slot[2]` (slm_state.h:31-32) | 240 B + 8 B | 小數圖的雙 bank 緩衝；每頁目前用的格（1 + slot，0 = 沒有） | 同 `lvfps` 的做法 | 結構 |
| `UNIT_FONT` (slm_lv_page.py:77) | `Other_fontsetting` | "FPS" 的字型（原廠拉丁字型） | RC vr_ui.py:354 | 移植 |
| `UNIT_PX, ALIGN_LEFT, ALIGN_BOTTOM` (slm_lv_page.py:78) | 1, 1, 3 | drawText 的 unit／horz-align／vert-align；圖物件的 horz-align 也是 1 | RC vr_ui.py:421；11-24 上機（SS3582／SS3589／SS3595）靠左、靠下如預期 | 移植；MEDIUM 上機看過 |
| `UNIT_COLOUR`、`EDGE_COLOUR` (slm_lv_page.py:79-80) | 0xFFFFFFFF、0x000000FF | 白字；黑邊複本的顏色 | RC vr_ui.py:416、:414 | 移植；黑色沒上機看過 |
| `EDGE_OFFSETS` (slm_lv_page.py:81) | (±2,0)、(0,±2)、(±1,±1) 共 8 個 | "FPS" 黑邊複本相對白字的位移；每個複本是自己的一個物件，畫在白字之前 | 目標：原廠 `M_fps_*`／`L_fps_*` 小數與 FPS 周圍是黑（亮度 0）邊，2 px alpha 240..255 + 第 3 px 約 128..176（test_lv_page.StockEdge）；做法：RC `LV_EDGE_OFFSETS` 的前 8 個（內圈，vr_ui.py:319-322）——4 個 2 px 給直邊與筆畫末端 2 px 全黑，4 個對角 1 px 補細筆畫的 1 px 縫並修圓角（上機 size 26 筆畫亮 2 px + 1 px 軟邊，SS3595）；外圈 8 個（3 px）不取 | Bei 2026-11-24（黑邊）＋原廠量測＋移植；沒上機看過 |
| `UNIT_FLAGS` (slm_lv_page.py:92) | 0x4000203F | drawText 紀錄的屬性遮罩 | RC vr_ui.py:420；原廠解析器離線跑過；11-24 上機畫得出來 | 移植 |
| `DIGIT_W`、`DIGIT_INK` (slm_lv_page.py:93-94) | MEDIUM 23、LARGE 29 px；(4,3)、(5,4) | 整數數字圖寬；左／右留白 | XCI 表頭（test_lv_page）；MEDIUM SS3589，LARGE 推算 | 韌體事實／上機量測（M） |
| `UNIT_SIZE` (slm_lv_page.py:98) | 26 px（兩頁） | "FPS" 字級 = 原廠位圖 FPS 的高度 | 原廠 18..19 px；純文字字型上機量到大寫 18 px@25（SS3582）、20@28（SS3589）、28@38（SS3593）→ 26 約 19 px；SS3595 上機 y 650-668 與原廠相同 | 上機量測（M）；LARGE 沒看過 |
| `INT_DROP` (slm_lv_page.py:105) | MEDIUM 3、LARGE 4 px | 我們所有框比 donor 推出的頂再低多少：整數落在原廠位圖的列 | MEDIUM 上機 SS3590／SS3593／SS3594／SS3595（641-668 相同）；與圖的列數算出來一致（`M_fps_*` 整數亮列 3..30 @638、`font_S_` 3..30 @635）；LARGE 沒上機：同一算法（`L_fps_*` 4..38 @634、`font_M_` 4..38 @630）→ 4 | 上機量測（M）／推算（L） |
| `FRAC_FONT`、`FRAC_W`、`FRAC_H`、`FRAC_INK`、`FRAC_FOOT` (slm_lv_page.py:116-119) | `font_S3_`；17；25；(3,3)；21 | 小數數字圖：字型、寬、高、左右留白、最後一條亮列 | `font_S3_0..9` 就是原廠位圖小數的字形（`M_fps_3` 的 "9" 與 `font_S3_9` 98 % 像素相同，亮 11×19 px，帶黑邊）；XCI 表頭與像素（test_lv_page） | 韌體事實；Bei 2026-11-24（為什麼只有整數用原廠圖） |
| `INT_FOOT` (slm_lv_page.py:120) | MEDIUM 30、LARGE 38 | 整數數字圖最後一條亮列 → 小數框頂 = 整數框頂 + `INT_FOOT` − `FRAC_FOOT`（腳同列）；小數框高與字級都是 25（圖＝字級＝框，跟整數物件上機驗過的 38／38／38 同一種關係） | 圖的像素；MEDIUM 算出 y 650-668 = 原廠小數的列（SS3594） | 韌體事實；沒上機看過 |
| `DOT` (slm_lv_page.py:126) | MEDIUM `font_S_kigou_01` 11 px、LARGE `font_M_kigou_01` 14 px | 小數點圖（接在整數後面，同一段文字） | 0.0.7test..0.0.14test 上機畫的就是這組；`font_S3_` 沒有小數點圖 | 上機驗過的組合 |
| `FRAC_GAP` (slm_lv_page.py:129) | −1 px | 小數框起點相對小數點圖框尾：點前 6、點後 5 px（原廠 6..7／5） | 圖的留白：3 + gap + 3 = 5；Bei 2026-11-24「點的左右等距」 | 推算；沒上機看過 |
| `UNIT_SIZE_MIN` (slm_lv_page.py:134) | 20 px | "FPS" 放不下時可退到的最小字級；再放不下就不畫單位（數字優先） | 沒有紀錄依據；沒上機看過 | 無 |
| `TEXT_CAL` (slm_lv_page.py:142) | size 28：FPS 寬 39、單獨 FPS 起點 +1（其餘欄位現在沒用到） | 預測 "FPS" 墨跡（定位、框寬、放不放得下），對字級線性 | SS3589（MEDIUM、size 28）：F 86-96、P 99-110、S 113-124；`bare` 沒量過 | 上機量測（M）；線性是假設 |
| `UNIT_GAP` (slm_lv_page.py:143) | 6 px（兩頁） | 最後一個數字圖框尾到 "FPS" 框 | 原廠數字到 F 淨空 10..11 px（L：11..12）→ 10 − 3（圖留白）− 1（`bare`） | 原廠量測＋推算 |
| `UNIT_RAISE` (slm_lv_page.py:147) | MEDIUM 4、LARGE 5 px | "FPS" 框比整數框高多少：腳同列 | MEDIUM：SS3582、SS3589、SS3595（650-668 與原廠相同）；LARGE 沒上機看過 | 上機量測（M）／推算（L） |
| `CENTRE` (slm_lv_page.py:151) | MEDIUM 104 | **原廠的 x 規則**：MEDIUM 整個格率的墨跡置中於 x 104；LARGE 沒有 → 從原廠左緣 x 6 | 原廠 FrameRate clip：MEDIUM 十個格率 x + 寬 ÷ 2 = 103.0..104.5；LARGE 只有寬（test_lv_page.StockBitmaps） | 韌體事實 |
| `INT_LEFT` (slm_lv_page.py:156) | 4 px | MEDIUM 整數框的最小 x；小數改圖之後沒有形狀會碰到 | Bei 2026-11-24「應該要與邊緣等距」；SS3582 | Bei 決定＋上機量測 |
| `BOX_SLACK` (slm_lv_page.py:160) | 8 px | "FPS" 框比預測墨跡寬多少（不超過右邊的欄位） | 沒有紀錄依據 | 無 |
| `NEXT_FIELD` (slm_lv_page.py:162) | ShutterSpeed、ShutterAngle | 右邊的狀態欄 x（MEDIUM 218、LARGE 181）：框與預測墨跡都 ≤ 它 | 頁面資料；RC vr_ui.py:471-472 | 韌體事實 |
| `place()` 的退級規則 (slm_lv_page.py:181-205) | "FPS" 從 26 往下找放得下的字級，到 20 還不行就不畫單位 | LARGE：3 位＋2 位小數（119.88）→ 24；3 位＋3 位小數（細調 ≥ 100）與 "1000.000" → 沒有單位；"1000.000" 的數字本身超過 181 約 2 px。MEDIUM 全部 26 | 預測墨跡不過 `NEXT_FIELD`；LARGE 全部沒上機看過 | 推算 |
| `INSERT_ARGS`、`build(batch=True)` (menu/slm_page.py:423-435；LV 頁用) | 24；一個新物件（4 筆紀錄）一個 INSERT | 套用端每個 INSERT 都搬一次頁面後段（LV 這裡 113 KB），所以新紀錄併批 | fpSup/fpsup-ui/fpui_stock.c `MAX_ARGS` 與 `OP_INSERT` 的 `fst_move`；模擬器量到第一次版面 240..260 M 指令（每筆一個 INSERT，696 個）→ 60..80 M（105 個）；選單頁沒開（位元組不變） | 韌體／套用端事實＋模擬量測；沒上機量過時間 |
| `sq_test` 51 (slqs.c:2530) | (文字 a, 輸出 b, c = 0 MEDIUM／1 LARGE) → slot | 只跑 `slm_lv_text`（不貼變數、不動狀態） | 離線測試用 | 結構 |
| `sq_test` 52 (slqs.c:2532) | — | 跑 `slm_lv_post`（會貼 GUI 變數）；只給離線測試，上機不要從 USB 任務叫 | 離線測試用 | 結構 |
| `slm_pick` CUSTOM (slm_runtime.h:249-262) | 容器 API ≥ 5（FPS ≥ 6）；寫 "QS" 進頁面的 request、貼 SLM_Go | 選 CUSTOM → 退出選單開子 QS | SPEC「選單選 CUSTOM」Bei 10-29 | Bei 決定 |
| `SLM_REQUEST_OFFSET` (slm_page.h:5) | 348 | 頁面資料裡 request 字串的位移（產生的） | menu/slm_page.py 產生 | 結構 |
| `slm_format_locked` (slm_runtime.h:24-25) | 格式 ≠ CinemaDNG | MOV 時三列鎖住 | SPEC（MOV 反灰） | Bei 決定 |

### 4.8 建置參數（`qs/build_slqs.py`、`fpSup/loader-v4/names_v4.py`）

| 名稱（檔:行） | 值 | 用途 | 依據 | 可信度 |
|---|---|---|---|---|
| `SUP_ID` (build_slqs.py:38) | 'SL41' | sup id（檔頭） | names_v4.py | 結構 |
| `VERSION` (build_slqs.py:42) | '0.0.14test' | 版本（檔名與檔頭）；必須等於 names_v4 | names_v4.py `SUPS['SL41']`；CLAUDE.md「內容變了就換版本號」 | Bei 決定 |
| `NAME` (build_slqs.py:45) | 'Sensor Lab-IMX410' | 顯示名稱 | names_v4.py；AGENT_BRIEF（Bei 11-07） | Bei 決定 |
| 檔名基底 (names_v4.py) | 'SensorLab-IMX410' → `SensorLab-IMX410_v0.0.14test.BIN` | 卡上的檔名 | names_v4.py | Bei 決定 |
| `HEADER_VERSION` (build_slqs.py:46) | 20 | loader-v4 檔頭的 version 欄 | 沒有說明「20」代表什麼 | 無依據 |
| `CFG_MAGIC / CFG_WORDS` (build_slqs.py:48-49) | "SL42" / 5 | cfg 區 | = slqs.c | 結構 |
| `STATE_RESERVE` (build_slqs.py:50) | 143360 + 0x37000 + 0x3200 + 0x40 + 0x2800 + 0x340 + 0x100（0x100 = 0.0.15test 的 `lvfu`；0.0.16test 只用 72 B，保留不動） | `struct st` 的保留空間 | `_Static_assert`（slqs.c:291） | 結構 |
| `DMA_BYTES` (build_slqs.py:55) | 0x800 + 0x400 | 檔案物件＋寫入／讀回緩衝 | = `FO_BYTES` + 0x400；sup_entry 檢查 | 結構 |
| `REC_WORDS` (build_slqs.py:56) | 65 | = slqs.c | — | 結構 |
| `SETTINGS_CFG_VERSION` (build_slqs.py:57) | 2 | cfg 版本（`--settings-from` 核對） | = slqs.c sup_entry | 結構 |
| `SETTINGS_REC_MAGIC / SETTINGS_REC_VERSION` (build_slqs.py:58-59) | "SLQ2" / 2 | 記錄記號與版本 | = slqs.c | 結構 |
| 佈局 (build_slqs.py:306-309) | state_off、dma_off 都 64 對齊；block = dma_off + DMA_BYTES | BIN 的區塊配置 | loader-v4 | 結構 |
| `REC_DELAY_DEFINE / REC_DELAY_RESERVE` (build_slqs.py:260-261) | -DAP_REC_DELAY_TEST / 0x800 | TEST build | 註解 | 結構 |
| `PURPLE_DEFINE / PURPLE_RESERVE` (build_slqs.py:262-263) | -DAP_PURPLE_TEST / 0xC00 | TEST build | 註解 | 結構 |
| `BLK_SNAP_DEFINE / BLK_SNAP_RESERVE` (build_slqs.py:266-267) | -DAP_BLK_SNAP_TEST / 0x1900 | TEST build | 註解 | 結構 |
| `DISPLAY_MAX / FILE_MAX` (names_v4.py) | 23 / 39 | 名稱長度上限 | 註解（sloader4.c struct sup disp[24]、NAME_MAX − 1） | 結構 |
| `SUPS['QSCT']` (names_v4.py) | QS-Share 0.0.5test | Sensor Lab 需要的容器 | AGENT_BRIEF | 結構 |
| `GUI_QUEUE`／`GUI_QUEUE_CUR`／`GUI_STRBUF_USED`／`GUI_STRBUF_MAX` (qs-container/qsct.c，`CODE_MENU` 之後) | 0xC378BF30／0x2986C／0x14C28／0x400 | GUI 事件佇列物件、其中指向「寫入中緩衝區」的字、該緩衝區的文字區已用量、文字區大小：貼文字前先看放不放得下 | 韌體反組譯 2026-11-24：POST_STR C0593FE0 → FUN_c055e1e8（佇列物件 = FUN_c055e0f0）→ 文字事件 FUN_c055ee50（複製到 +0x14828+已用；`strlen + 已用 > 0x400` → "GUI_STRBUF_FULL"、不排進佇列）；上機 SS3654 的症狀與模擬一致 | 韌體事實；沒在真機上讀過這些字 |
| `CODE_RETRY` (qs-container/qsct.c) | 7 | 經按鍵變數 `QSC_Key` 要求「GUI 取走佇列後再貼一次文字」；不是任何按鍵（頁面只寫 1..6） | 0.0.4test 修法；`qc_key` 本來就在變數回呼裡重貼文字 | 結構 |
| `GUI_STRBUF_STOCK` (qs-container/qsct.c)／`SLM_STRBUF_STOCK` (menu/slm_runtime.h) | 0x200 | 文字區裡我們的文字不用的那一半，留給同一輪裡在我們之後貼文字的人（原廠、別的 sup） | Bei 2026-11-25「擠掉原廠的資料這是大問題」；韌體：放不下是「貼的當下」才丟（FUN_c055ee50）；大小沒有量測依據（一半） | Bei 決定＋韌體事實；大小無依據 |
| `QC_RETRY_SOFT` (qsct.c)／`SLM_AGAIN_SOFT` (slm_runtime.h) | 4 | 連續幾輪還被擋之後改用整個文字區（重貼要能結束） | 沒有紀錄依據 | 無 |
| `g_assert, g_asserts` (qs-container/qsct.c `struct st` 尾端) | — | QS 這一輪第一次變成我們的時，把我們每一格的反灰狀態當成變化重貼一次（先相反值再正確值）；次數 | 上機 2026-11-25 SS3658／SS3659（RECIPE 第一次開是灰的、QSC_G5 = 0）；頁面資料：格子根的反灰動畫也被原廠排除事件播放、我們只有 QSC_G<k> 變化才播（test_qs_page.GreyAssert）；寫法同 `QSC_Arw` | 上機症狀＋頁面資料；因果是推論 |
| `SLM_GUI_QUEUE`／`SLM_GUI_QUEUE_CUR`／`SLM_STRBUF_USED`／`SLM_STRBUF_MAX` (menu/slm_runtime.h) | 0xC378BF30／0x2986C／0x14C28／0x400 | 同 qsct.c 的 `GUI_QUEUE…`：Sensor Lab 自己貼文字前看文字區 | 同上（韌體反組譯 2026-11-24） | 韌體事實 |
| `SLM_AGAIN` (menu/slm_runtime.h) | 變數 `SLM_Again`（整數） | 有文字被擋時貼一個新的非零值；GUI 取走佇列後回呼 `slm_again`，重跑 `slm_publish` | 跟 `SLM_Refresh` → `slm_format_changed` 同一種做法（變數回呼裡只貼變數） | 結構 |
| `text_owed, again, again_seq, again_run, agains` (menu/slm_state.h) | — | 被擋的文字數、重貼要求已送出、它的值、連續沒清完的輪數、回呼次數 | 0.0.17test | 結構 |
| `deferred, retry, retries` (qs-container/qsct.c `struct st` 尾端) | — | 被擋下的文字數、重貼要求已送出、重貼次數（診斷） | 0.0.4test | 結構 |

## 5. 數量、沒做的

### 5.1 數量

第 4 節（全表）700 列。有些列合併了同性質的欄位（計數器、同一結構的狀態欄），所以名稱數比列數多。

| 可信度 | 列數 |
|---|---|
| 移植 | 198 |
| 結構 | 156 |
| 韌體事實 | 86 |
| Bei 決定 | 84 |
| 僅註解 | 79 |
| 上機量測 | 64 |
| 無依據 | 33 |
| 合計 | 700 |

第 3 節（位元深度）另有 54 列，大多與第 4 節重複，沒有算進上面：韌體事實 20、上機量測 11、Bei 決定 10、移植 5、僅註解 4、結構 3、無依據 1（8／10-bit 平面碼配 14-bit 或 11-bit AD 的風險）。

51 個產品 hook 點加 1 個 TEST 點加時脈字，原廠字全部對過韌體映像，都相同。

### 5.2 沒做的

- `qs/slqs.c` 這幾段只掃過常數，沒有逐行讀：
  - 1130–1440：QR 編碼器、遮罩評分、繪製觀察者。
  - 1500–1700：QR 掃描（解碼掛接、欄位還原 `qr_unpack` 與套用）。
  - 1790–2020：`sq_leave`、`sq_value`、`sq_small` 的文字組字。
  - 2100–2180：RECIPE 的 footer。
  - 2365–2545：開機輪詢與 `sq_test`。`sq_test` 的各個 op 編號（約 50 個）沒有列。
- `core_data.h` 的資料逐值沒有往回查：`cd_ro` 40 個 key × 19 欄、`cd_pairs` 540 筆、`cd_fast` 77 筆、`cd_rules` 325 條、`cd_cat_ent` 1014 筆。表裡只列每一欄的意思與它的 Python 出處。
- 被 include 進來的產生檔沒有列：`apply/pb_glyph.h`、`apply/pb_page.h`、`menu/slm_page.h`、`menu/slm_lv_page.h`、`qs/qrdec.c`、`fpui_stock.c`、`fpui_load.h`。只列了程式直接用到的幾個常數。
- `qs-container`（QS-Share）的參數沒有列。
- 「移植」的項目沒有往原專案追到最初的量測。
- 測試沒有跑。表裡寫「test_apply 驗」的地方是轉述筆記。
- 反編譯只讀了 `FUN_c043b828`（位元深度選表）那幾行；其他位址只確認出現在反編譯檔裡。
- 筆記互相矛盾的地方只記下來，沒有判斷哪邊對：lossless bpp（程式 5.0，MB:12 是 4.7 起算）、SSD cluster（程式 512 KiB，MB:212 分容量）、AGENT_BRIEF 引用的 `validation/20261108-format-dial/` 不存在。
