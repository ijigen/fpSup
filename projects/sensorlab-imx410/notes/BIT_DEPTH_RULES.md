# CinemaDNG 位元深度被鎖在 8-bit：原廠規則與 Sensor Lab 的關係

2026-11-19，離線（沒有碰相機）。韌體 5.02，映像 `out/MAIN_c0000000.bin`（載入位址 0xC0000000；`0xC2E401CC` 這類資料位址也在這個檔，檔案位移 = 位址 − 0xC0000000）。
反編譯 `out/decomp/full/blk_c0X.c`，有疑問的地方用 capstone 看組語。
標記：**[驗]** = 讀過組語或反編譯；**[推]** = 推論；**[機]** = 既有上機紀錄；**[?]** = 沒查出來。

## 0. 結論

- 位元深度的限制**只看三件事**：錄影格式（CinemaDNG）、**原廠解析度設定（SetMovRecSize，2 = FHD、3 = UHD）**、媒體（SSD 是否選用）。**不看格率**，也不看 SD 的速度等級。
- 規則：CinemaDNG + UHD(3) + 不是 SSD → 讀出來一律是 4（8-bit）。FHD(2) 或 SSD → 不限制。
- Sensor Lab **完全不讀也不寫** SetMovRecSize，裝上之後使用者也選不到原廠 FHD / UHD。這個值是裝之前留下來的，變成使用者看不到、改不了的狀態。
  Bei 今天的相機是 3（UHD）+ SD → 8-bit；11-18 的 12-bit OG 4K 片段只能是當時這個值為 2（FHD）或用 SSD [推，見 §3]。
- 限制是在**讀取時**套的：setter 照樣把值存進去，讀出來才被改成 4。所以 QS 的 FORMAT 轉盤「寫了又讀回 8」，不是清單反灰。
- 建議（Bei 決定）：做法 (b) —— 在位深正規化器出口 `C00A7FFC` 加一個 hook，Sensor Lab 的格式啟用時放行。理由與另外兩個做法見 §5。
- **資料量是另一件事**：3024×2020 12-bit 29.97 未壓縮約 275 MB/s，超過這張 SD 量到的速度。解掉限制不等於錄得下來（§5 風險）。

## 1. 從選單列 / setter 到設定值

| 名稱 | 位址 | 作用 | 依據 |
|---|---|---|---|
| 原廠位元深度清單 `B2_5_2` / `B2_5_2_excl` | `_excl` 在 `0xC0F8E71C`（113 B） | 選單的三列。`_excl` 版：第 1 列（8-bit）`1,2` 可選，第 2、3 列（10 / 12-bit）`0,0` 反灰 | [驗] 映像內容；變體由 `EXCL_CinemaDNGQuality` 挑（fp-native-ui §3a） |
| GUI 變數 `MV_DNGQuality` | 回呼 `FUN_c057a5f0`（註冊在 blk_c05.c:90859、90876） | 選單列選定後的值（列號 0 / 1 / 2） | [驗] |
| 列 → 列舉 轉換表 | `0xC2E401CC`，轉換器 `FUN_c06bd770` | (eRawBitType, 列)：(4,0)、(3,1)、(0,2)、(1,3) | [驗] 映像內容 |
| `MenuAction_w71c1::v74` | `0xC04AAE08` | `FUN_c005bef0(FUN_c0057ae8(), r1, 0)`；r0 不用 | [驗] 組語 |
| `FUN_c005bef0` | `0xC005BEF0` | 取設定工廠 vtable `+0x198` 的項目（位元深度），呼叫 `FUN_c00663b0(item, 值, 0xFFFF, 0)` | [驗] blk_c00.c:67739 |
| `FUN_c0075558`（setter 本體） | `0xC0075558` | 讀舊值 → `v9`（`C008C718`）把**原始值**寫進儲存位置 → 快取 `item+0x14` = 原始值 → 讀新值；新舊不同就通知 | [驗] 組語 `C00755FC str r7,[r4,#0x14]` |
| `FUN_c00911a0` / `FUN_c0091008` / `FUN_c00910f8` | `0xC00911A0` 等 | 通知：把這個項目和它 `v1` 列出的項目（遞迴）的快取旗標 `item+5` 清成 0 | [驗] 組語 `C0091258 strb r6,[r4,#5]`，r6 = 0 |
| getter `FUN_c00691e8` | `0xC00691E8` | 快取無效時：回傳 `v8(儲存值)` 並存進快取。**正規化在這裡發生** | [驗] blk_c00.c:76334 |
| `MenuItemMovieCinemaDNGQuality::v8` | `0xC00A7EE0`（vtable `0xC07420DC` 的 `+0x28`） | **位元深度正規化器**（§2） | [驗] 組語全讀 |
| `MenuItemMovieCinemaDNGQuality::v1` | `0xC00A8058` | 這個項目變了要重算誰：只有格率（`+0x1A4`） | [驗] |
| `FUN_c005bf28` | `0xC005BF28` | 讀位元深度（經 getter，所以是正規化後的值）。Sensor Lab 的 `ap_raw_bits()` 用它 | [驗]；`apply/ap.c:2000` |
| 原始儲存位置 | 設定區塊（`FUN_c00897e8()` 的回傳）`+0x788`；解析度在 `+0x790` | setter 寫入的未正規化值 | [驗] `C00B5BD8`、`C00B5C28`；區塊的執行期位址 [?] |
| 項目物件 | 位元深度 `0xC31ACBE4`（快取值 `+0x14`、旗標 `+5`）；解析度 `0xC31ACC1C` | — | [推] 由解析度物件的已知位址（`open-gate/notes/STOCK_BASE_DEPENDENCIES.md` §1）與建構式位移（blk_c00.c:84978–84990，每項 7 個字）算出 |

讓位元深度快取失效的只有：位元深度自己被設、**錄影格式、解析度、媒體選擇**變了（三者的 `v1` 都列了 `+0x198`：blk_c00.c:125753、125960、129065），以及開機（旗標初值 0）。格率變了**不會**（`MenuItemMovieFrameRate::v1` `C00A8958` 沒列它）。

## 2. 限制本身

### 2a. 位元深度正規化器 `C00A7EE0` [驗，組語]

```
ssd  = FUN_c0518410(5)                      // 媒體驅動 5（XC_MediaDriverHost，USB）的旗標 +0x1C
if 錄影格式(+0x194) == 0                    // CinemaDNG
   and 解析度(+0x1A0) == 3                  // UHD
   and not (ssd != 0 and 媒體選擇(+0x354) == 1):
       return 4                             // 8-bit
return 請求的值
```

讀的東西就這四個。沒有格率、沒有 SD 匯流排模式 / UHS 等級。

| 錄影格式 | 解析度設定 | 媒體 | 格率 | 讀得到的位元深度 | 被改成 |
|---|---|---|---|---|---|
| CinemaDNG | FHD (2) | SD | 任何 | 8 / 10 / 12（值 4 / 3 / 0；1、2 也原樣通過） | 不改 |
| CinemaDNG | **UHD (3)** | **SD** | **任何** | **只有 8** | **4** |
| CinemaDNG | FHD (2) | SSD | 任何 | 8 / 10 / 12 | 不改 |
| CinemaDNG | UHD (3) | SSD | 任何 | 8 / 10 / 12 | 不改 |
| MOV（≠ 0） | 任何 | 任何 | 任何 | 不改（MOV 不用這個值） | 不改 |

「SD」的精確意思：驅動 5 的旗標為 0，**或**媒體選擇 ≠ 1。旗標 `+0x1C` 代表「SSD 已接上」是 [推]。

### 2b. 反過來：位元深度決定格率上限（格率正規化器 `C00A84E0`）[驗，組語 `C00A8700..C00A87E4`]

CINE 模式、CinemaDNG：

| 媒體 | 解析度設定 | 位元深度 | 格率上限（內部列舉） |
|---|---|---|---|
| SD | FHD | 任何 | 59.94（5） |
| SD | UHD | 8 / 10 | 25（2） |
| SD | UHD | 12 | 23.98（1）—— 原廠到不了這一格，因為 2a 先把深度改成 8 |
| SSD | FHD | 12 | 100（6） |
| SSD | FHD | 8 / 10 | 119.88（7） |
| SSD | UHD | 任何 | 29.97（3） |

清單反灰用的類別（`FUN_c04a1120`，排除類別 0x19）是同一張表的另一份：SD+UHD → 類別 4（12-bit 時 2）、SD+FHD → 3、SSD+UHD → 1、SSD+FHD → 0（12-bit 時 5）[驗 blk_c04.c:120414]。

### 2c. 各軸的列舉值

| 設定 | 值 | 依據 |
|---|---|---|
| SetMovRecSize | 2 = FHD 1920×1080、3 = UHD 3840×2160 | [驗] 表 `0xC0742228` = {2,1920,1080, 3,3840,2160} |
| SetMovFramerate | 0 = 15（隱藏）、1 = 23.98、12 = 24、2 = 25、**3 = 29.97**、13 = 48、4 = 50、5 = 59.94、6 = 100、7 = 119.88 | [驗] 表 `0xC0735F60`（內部, 匯出, fps×100） |
| SetMovCinemaDNGQuality（eRawBitType） | 0 = 12-bit、1 = 14、2 = 16、3 = 10、**4 = 8** | [驗] `FUN_c02da870`；[機] `open-gate/notes/OG3K_8BIT_10BIT_FALLS_BACK_TO_UHD.md` §1a |
| SetMovRecFormat | 0 = CinemaDNG，其他 = MOV | [驗] 2a 的分支；`ap.c` `AP_GET_FMT` |
| SetMediaSelect（eCurrentStorage） | 0 = SD、1 = SSD | [驗] `MenuItemMediaSelect::v8` `C00AB768`：只有 SD 在 → 0，只有 SSD 在 → 1 |
| SetMovQuality | MOV 的品質（`+0x19C`）；位元深度規則不讀它 | [驗] 2a |

shell 的 `menu SetXxx` 無參數讀取走 getter（解析度那支 `FUN_c03fdab0` 呼叫 `C005C058`）[驗]；位元深度那支是同一類 [推]。所以今天讀到的 4 是**正規化後**的值，原始儲存值可能還是 0（12-bit）。

## 3. 對照兩個事實

| 事實 | 規則給的結果 | 符合？ |
|---|---|---|
| 11-19：RecSize 3、SD、CinemaDNG、29.97 → 8-bit，改不動 | UHD + SD → 4 | 符合 |
| 11-18：同一張 SD，OG 4K 23.974 錄到 12-bit | 規則裡沒有格率。UHD + SD 一定是 8 | **格率解釋不了**。只有 RecSize 當時是 2（FHD）才會這樣 [推] |

11-18 那段確實是 12-bit：`validation/20261118-og4k-play/take_s12/out.json/takes/s-12---11-iso100/frames.json` 的 BlackLevel 254.85、像素平均 453、99.9 百分位 708（8-bit 不可能），而且 Lossless（只收 10 / 12-bit）壓了其中幾格。當時的 SetMovRecSize 沒有紀錄。

支持「看解析度設定」的既有紀錄：
- `validation/20261030-takeover/preflight.json`：10-30 這台相機 `menu SetMovRecSize` = **2**。
- `open-gate/notes/STOCK_BASE_DEPENDENCIES.md` 結尾（10-27 上機，SD）：OG4K 用 FHD 底值 → 8 / 10 / 12 bit 都可選；UHD 底值時 10 / 12 反灰。
- Bei 11-19 手測：原廠 FHD 下 SD 可選 12-bit；裝 Sensor Lab 前是 FHD 就一直可以，是 UHD 就鎖 8-bit。

Sensor Lab 的 `H_FRMAX`（`C00A87E4`）/ `H_FRCLASS`（`C04A121C`）只把**格率**上限放寬到載體格率（`ap.c:596–620`），不碰位元深度。位深正規化器看不到它們的結果，也不需要：它不讀格率。
今天 RecSize 3 + SD 還能讀到 SetMovFramerate = 3（29.97），就是 `H_FRMAX` 把原廠的上限 25 放寬的結果。

RecSize 從 2 變成 3 是誰做的 [?]。原廠會自己寫這個值的地方（STOCK_BASE_DEPENDENCIES §2）：`C04B3B24`（設成 3，像是重置）、USB / UVC 還原、自訂模式還原。Sensor Lab 的程式沒有寫它。

## 4. 使用者在哪裡看到限制

| 介面 | 現象 | 機制 |
|---|---|---|
| 原廠選單 BIT 列（沒裝 Sensor Lab） | 10-bit、12-bit 兩列反灰，按下去跳「因以下的狀態無法選擇」 | 清單換成 `B2_5_2_excl`（`EXCL_CinemaDNGQuality` = 1，[機] UHD+SD）。提供者 `C04A13A0` 呼叫設定物件 vtable `+0x490`，內容 [?] |
| Sensor Lab 選單 BIT 列 | 三列都可選（`menu_lists.py` `BIT_ROWS`；兩個原廠變體都換成 `SLM_BIT`），選了之後回到 8 bit | 值寫進去了；讀取時被 2a 改回 4 |
| Sensor Lab QS FORMAT 轉盤 | 轉了沒反應，停在 8bit | `depth_set()` 呼叫 `C04AAE08`（存入 0 或 3）→ 通知清掉快取 → `depth_now()` 經 `ap_raw_bits()` 讀回 4（`slqs.c:542–566`、`2260–2263`） |

轉盤每轉一次，原始儲存值都真的被改了。之後只要條件解除（換 SSD、RecSize 變 FHD），最後一次轉到的值就會生效。

## 5. Sensor Lab 與這個殘留設定

### 5a. 今天 Sensor Lab 對 SetMovRecSize 做了什麼

- `qs/slqs.c`、`apply/ap.c`、`apply/*.h`、`menu/*.h`、`menu/*.py`、`core/*.c`、`qs-container/qsct.c` 裡沒有任何地方呼叫解析度的 getter `C005C058` 或 setter `C005C020`（全文搜尋；`ap.c:42` 只在註解提到）[驗]。
- 選單把 `MV_Resolution` 換成私有變數 `SLM_Res`（`menu/b25_plan.py:40`），所以使用者選不到原廠 FHD / UHD。
- 錄影 picker 的鍵由原廠用 ctx 寬高組成（"UHD…" / "FHD…" + 格率），`ap_key_rate()` 只比對**格率字尾**（`ap.c:585–593`），所以 2 或 3 都接得到 [驗 程式；兩種底值各錄一次的對照沒有紀錄]。
- 新安裝留下的值 = 安裝前的原廠值。原廠重置後是 3（UHD）[推，`C04B3B24`] → 重置過的相機裝上去就是鎖 8-bit 的那一邊。

### 5b. 同一個殘留設定還影響什麼（Sensor Lab 格式啟用時）

來源：`open-gate/notes/STOCK_BASE_DEPENDENCIES.md`（10-27 的離線稽核，RES-Custom 用；picker / 畫布以外的部分對 Sensor Lab 同樣成立 [推]）。

| 讀取點 | 決定什麼 | Sensor Lab 有蓋掉？ |
|---|---|---|
| `C00A7EE0` 位深正規化 | 本文的限制 | **沒有** |
| `C00A84E0` 格率正規化、`C04A1120` 格率類別 | 格率上限 / 清單 | 有（`H_FRMAX`、`H_FRCLASS`） |
| `C04A19B0`（排除類別 0x34） | UHD + CinemaDNG + 非 SSD → 0；用途 [?]，USB 能力回報會用 | 沒有 |
| `MenuItemStillImageSize` v3 / v8 | CINE 模式拍照的尺寸（3840×2160 或 1920×1080） | 沒有 |
| `C058F348` 圖示、PTP / UVC 回報、GUI 模型 `+0xF4` | 顯示與遙控端看到的解析度 | 部分 |
| `MenuItemMovieFrameRate::v3` `C00A83B8` | `+0x204 == 2`（像是 HDMI 狀態）時的衍生格率 | 沒有，[?] |
| AF / AE `C02C0D30` 等 | 3840×2160 時換係數；輸入來源 [?] | 沒有 |
| gyro sup `SETTING_DIMS` | .GYR / profile 的尺寸 | 沒有（已知缺陷） |
| 錄影 RAW 緩衝、LV 緩衝、MRecMgr | 由畫布算，不看這個設定 | 不相關 [驗，同一份筆記 §6] |
| MOV 720p 輸出、UVC 抽幀 | 只在 MOV / UVC | 不相關 |

沒找到依這個設定做的資料率或卡速檢查；剩餘時間估算沒查 [?]。

### 5c. 0.0.3test 之前的行為（Bei：「最早只支援 12-bit」）

比對 `validation/20261105-cpux2-archive/source/sensorlab-imx410/apply/ap.c`（v0.7.37test 時期，11-05）與現行 `apply/ap.c`。git 歷史從 0.0.6test 才開始（`worktrees/fpsup-merged` 最早是 72b4ee2f），所以用這份快照。

| | 0.0.3test 之前 | 現在 |
|---|---|---|
| `H_PICK` | 只回答 `AP_TAB3`（12-bit 表）（舊檔 1358 行） | 回答 TAB1 / TAB2 / TAB3，記下 `pick_bits`（`ap.c:1119–1130`） |
| 原廠設定讀到 8 / 10 時 | picker 問 TAB1 / TAB2，Sensor Lab 不回答 → 原廠自己查表 → 錄出**原廠 UHD / FHD 的 8 / 10-bit**，不是 Sensor Lab 的格式 [推，同 `OG3K_8BIT_10BIT_FALLS_BACK_TO_UHD.md` 的機制] | 用自己的格式錄 8 / 10-bit |
| 畫布 `+0x80 / +0x84` | 一律是配方自己的：7/7（12-bit），真 14-bit 是 7/8 | 8-bit → 10/10、10-bit → 10/9；TAB3 維持 7/7 或 7/8（`ap.c:1174–1176`） |
| BlackLevel hook | `rec14` 就改 14 | 加了「只在 TAB3」的條件 |
| 選單 BIT 列 | 8 / 10 兩列反灰，只剩 RAW bit | 三列可選 |
| QS FORMAT | 只顯示 | 0.0.4test 起可轉，寫原廠設定 |

所以舊版**也沒有**繞過原廠限制：它只在原廠讀到 12-bit 時才是自己的格式。UHD + SD 下原廠讀到 8，舊版會錄成原廠 UHD 8-bit。
「以前可以 12-bit」成立的條件是當時 RecSize = FHD（10-30 的紀錄是 2）或用 SSD。0.0.3test 沒有引入這個限制，只是讓它在介面上看得見。

0.0.3test 之前「SD + 29.97 + 12-bit」的直接證據：**沒找到**同時記了 BitsPerSample、格率、媒體的紀錄。最接近的是 `validation/20261104-first-frame-x0/README.md`：12v2（3024×2020、29.97）10 段 A001_176–185，量的是自己的畫面 → picker 回答了 TAB3 → 當時讀到 12-bit [推]；媒體與 BitsPerSample 沒寫。

### 5d. 三個做法

| | (a) Sensor Lab 把原廠解析度固定成 FHD | (b) hook 位深正規化器 | (c) Sensor Lab 自己存深度，不讀原廠設定 |
|---|---|---|---|
| 位置 | commit 時呼叫 `C005C020(settings, 2, 0)`（和載體格率 `AP_FR_SET` 同一段，LV 停著） | `C00A7FFC`，原廠字 `E1A00003`（`mov r0, r3`；r3 = 結果、r7 = 請求值）。格式啟用時 r3 = r7 | `H_PICK` 不管被問哪張表都回自己的項目；`H_CANVAS` 依自己的選擇寫 `+0x80/+0x84`；`slqs.c` `depth_now / depth_set` 改讀寫自己的紀錄 |
| 先例 | RES-Custom 0.1.6 全部改 FHD 底值，10-27 上機：SD 上 8 / 10 / 12 可選、12-bit 24p 正常 | RES-Custom `bitnorm`（同一個位址，`ogc_layout.py:299`）；UHD 底值下的效果只有離線推論 | 沒有 |
| 使用者看到的其他變化 | 原廠設定被改：移除 Sensor Lab 後原廠解析度是 FHD；CINE 拍照變 1920×1080；圖示 / 遙控回報 FHD；§5b 其餘項目換到 FHD 那一邊 | 沒有。其他 UHD 殘留行為維持今天的樣子 | 原廠設定與實際錄的深度不一致 |
| 風險 | 違反「不亂改原廠設定」；setter 會觸發原廠通知與清單重算（選單事件裡不能做）；原廠之後自己改回 3（重置、自訂模式還原）就又鎖住，要每次 commit 檢查；AF / AE 係數那一項沒追完 | 快取：hook 開關的瞬間快取不會自己失效。進入與離開格式（`ap_commit`、`ap_to_stock`）都要用 setter 重寫一次深度，否則離開後原廠 UHD + SD 會留著 12-bit（原廠有 23.98 上限那一格，但不該靠它）；位深變 12 之後原廠格率上限變 23.98，仍由 `H_FRMAX` 放寬 | DNG 的 BitsPerSample / WhiteLevel / BlackLevel、Lossless、MB/s 各自從哪裡取深度沒有逐一確認（真 14-bit 的經驗：BitsPerSample 跟畫布、BlackLevel 跟描述子另一欄，要另外 hook）；取錯一個就是壞檔。改動最大 |
| TAB1 / TAB2 / TAB3 | 不受影響：三張表是依**深度**分，不是依解析度；每張都有 FHD 與 UHD 的鍵 | 同左；原廠會依放行後的深度問對的表 | 原廠照 8-bit 問 TAB1，要靠 hook 回 12-bit 的項目 |

建議 (b)。理由：只有一個 hook（Sensor Lab 已經用同樣方式處理格率），不改使用者的原廠設定，原廠設定仍是唯一的深度來源，所以 picker、畫布、DNG 標籤、Lossless 全部照現在的路走。
(a) 一次解掉深度，但動了原廠設定，還把 §5b 其他項目一起換邊。(c) 要先回答「錄影路徑上還有誰讀原廠深度」才能做。

三個做法共同的風險（和限制本身無關）：
- **資料量**：3024×2020 未壓縮每格 12-bit 約 9.2 MB、10-bit 約 7.6 MB、8-bit 約 6.1 MB；29.97 fps 是 275 / 229 / 183 MB/s。同一張 SD 11-18 量到讀取 237 MB/s（`validation/20261118-og4k-play/LOG.md`），寫入更低。12-bit 29.97 未壓縮在這張 SD 上大概會掉格或停錄 [推]；Lossless 開著才有機會。原廠把 UHD（12-bit 24p 約 298 MB/s）在 SD 上壓到 8-bit 就是這個原因 [推]。
- 會改變使用者看到的行為（原本鎖 8-bit 變成可選），照規則要 Bei 同意。

## 6. 沒查出來的，以及能確認的唯讀讀取

| 沒確定的事 | 能確認的讀取（都是唯讀；上機前照相機規則廣播） |
|---|---|
| 11-18 當時的 SetMovRecSize，以及誰把它改成 3 | 過去的值讀不到。之後每次錄影前把 `menu SetMovRecSize` 記進紀錄 |
| `menu SetMovCinemaDNGQuality` 讀的是正規化後的值；原始儲存值現在是多少 | `mem get` 項目物件 `0xC31ACBE4` 的 0x1C B（`+5` 旗標、`+0x14` 快取值）；設定區塊 `+0x788`（區塊位址要先從 `FUN_c00897e8` 的來源讀出，[?]） |
| 項目物件位址 `0xC31ACBE4` 是算出來的 | 同上一讀：`+0xC` 應該是 `0xC07420DC` |
| 驅動 5 旗標 `+0x1C` 的意義 | 接 / 不接 SSD 各讀一次 `0xC351ECB8 + 0x1C` |
| `EXCL_CinemaDNGQuality` 提供者 `C04A13A0` 讀什麼（vtable `+0x490`） | 讀 app 變數 `EXCL_CinemaDNGQuality`（fp-native-ui「讀 app 變數」）；今天的狀態應該是 1 |
| 排除類別 0x34 是什麼 | 讀互斥管理器 `0xC3766AEC + 0x2038 + 0x34×4` |
| picker 鍵在 FHD 與 UHD 底值下 Sensor Lab 都接得到 | `sq_test 17` 的 `picks` / `rec_bits`（需要兩種底值各一次；改底值不是唯讀） |
| DNG 的 BitsPerSample、WhiteLevel 取自設定還是畫布（做法 c 需要） | 離線可做：追 `FUN_c06a5290` 的 `puVar3[9]` 來源 |
| 剩餘時間估算、HDMI 輸出是否讀這個設定 | 離線可做，還沒做 |
| (b) 的 hook 在 UHD 底值 + SD 上實際錄 10 / 12-bit 的結果（黑位 = 標籤、逐格穩定、每格都寫得下） | 沒有唯讀方法；要建卡上機 |

沒測：這份筆記全部是離線讀碼，沒有任何一條在相機上重新驗證。
