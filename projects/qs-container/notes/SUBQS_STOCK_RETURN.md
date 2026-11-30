# 子 QS 回來：K 空白與 QR 殘影（2026-12-01，QS-Share 0.1.6test＋Sensor Lab 0.1.2test）

全部在 EmuFP 量（沒上機）。證據路徑都在 `projects/emufp-lab/`。等級：**[模擬器]** EmuFP 量到；**[離線]** 反組譯／頁面資料；**[推論]**。

## 症狀（Bei 的記錄＋相機設定，0.1.4test 與 0.0.14test 都有）
走法：QS → DOWN（RECIPE）→ AEL（RECIPE 子 QS）→ RIGHT×4 → AEL（回來）→ QS、QS（重開）。`runs/bug1/sheet.png`、`runs/bug014/sheet.png`。
1. 回來後 K 格只有 K 圖示、沒有 6500K；重開 QS 才回來。
2. 子 QS 右下格（QR 原本的位置，現在是 ISP VBIN / 1）字上有黑色缺口，時有時無。

## 1. K 空白
### 成因 [離線＋模擬器]
- 原廠 K 的值由 QSMENU 上的值事件（`W91C1_26_CM_WhiteBalance`、`…_WBFIX_ColorTemp`，type 由 Icon02 id 群組 clip 68 在 t(26) 打開）播 Icon02 的值群組畫出來；只在**建頁**或**變數改變**時跑。
- 我們的值群組在我們的 id 上把 19 個共用值物件（Digits、Icon、Icon3…）設 is-visible 0。子 QS 在頁面活著時換 id；回到 26 時沒有東西再播 K 的值群組（R27）→ 物件留在隱藏。
- 原廠的子頁怎麼進出 [模擬器 `runs/kael/`]：K 格 AEL = `controlAppState 'B3_1'`（換畫面，QS_QSMode = −1），B3_1 的 MENU = `controlAppState 'QS'` → QS_CINE **整頁重建**（QS_FocusPos 保留，焦點回 K）。原廠從不在活頁上換格子 id。

### 試過、不行：子 QS 用「重建 QS_CINE」進出（0.1.5test，已燒掉，只在模擬器）
- 私有狀態機加 QS_CINE → QS_CINE（請求 `QSC_Reload`），go 物件送出。模擬器：請求有送（go_seq 1），**沒有版面載入**（lay_calls 不動）。
- 韌體 `FUN_c05dd528`：`app+0x84C`（目前畫面）== `app+0x850`（要求的畫面）就直接結束 —— **轉到已經在的畫面會被忽略** [離線]。證據：`validation/20261201-reload-attempt/`。
- 剩下的「經過一個中間頁再回來」會閃一個畫面（使用者看得到的改變），沒做。

### P9 在模擬器量到 [模擬器]
- QS-Share 0.0.19probe3（11-29 建、相機上沒量成）放進模擬器（`cards/p9`，`runs/p9`，`tools/probe_ring.py` 讀環）：
  三次進子 QS，第 7 格成員重新變成看得見時 **E27（type 1，on-visible）每次都觸發**，**E28（type 2，只看變化、變數從沒貼）也每次觸發**。
- 讀法：一個物件被群組**重新設成看得見**時，它自己身上 type ≠ 0 的事件會跑（不只 on-visible 位元）。相機上沒量。

### 修法（0.1.6test，照原廠「Icon02 影格 = id 決定看得見什麼」）
- 每格的 Icon02 id 群組（每次 id 變都播）多一對：**QSMENU is-visible = 1 在原廠 id（0..48）、0 在我們的 id（49..72）**——與它給我們成員的那對同形。
- 回到原廠 id：QSMENU 重新看得見 → 它的值／反灰事件以同一次群組套用後的 type 跑一次（P9）→ 原廠值群組照建頁的方式畫回。
- 我們的兩個事件（QSC_G<k> 反灰、QSC_F<k> 值影格）從 QSMENU 搬到我們的成員（type 3，QS_CINE 45 B 事件形式）：QSMENU 在我們的 id 上看不見，事件不會跑（R10）；成員只在我們的 id 看得見，所以不用 type 閘。
- 我們的值群組不再把 QSMENU 118 / 119 / 150 的 type 關掉（QSMENU 在我們的 id 看不見就不會跑；關掉的話回到原廠 FORMAT 時它自己的事件不會再開）。
- 沒新增物件；QSMENU 多一個 clip，成員多 2 個事件。

## 2. QR 殘影
### 成因 [模擬器＋離線]
- QR 是 Sensor Lab 自己的 DrawingObserver 直接寫 OSD 三個輪替緩衝；收掉時把「UIC 畫在下面的」（shadow）寫回。shadow 只在像素「不是 QR 那格的顏色」時才更新。
- 子 QS 的 ISP VBIN 字是白的；落在 QR 白模組上的白字像素被當成 QR 自己 → 寫回舊 shadow（黑）→ 黑缺口。
  `runs/bug1`：子 QS 第 8 格的缺口 462 px，**462 / 462 都落在 QR 的白像素上**。
- 缺口留在某一個緩衝裡（UIC 只重畫有變的），那個緩衝輪到才看到 → 「時有時無」。
- 第一版修法只信任「這個緩衝紀錄的 rect」，模擬器照樣 462 px：UIC 紀錄 [模擬器讀 0xC37B7060..]：三筆 0x20 B，+4 基底、+8 x、+0xC y、+0x10 w、+0x14 h、+0x18 mode、
  +0x1C 上一個緩衝的紀錄，[0xC37B7054] = 3；自己的 rect **只是最新的變化**，實際重畫的是三筆的聯集（`FUN_c05615e0` 的內圈）[離線]。

### 修法（Sensor Lab 0.1.2test，`qs/slqs.c` qr_uic_rect / qr_square）
- 這一輪 UIC 實際重畫的範圍 = 三筆紀錄 rect 的聯集；範圍內的像素：shadow 直接學 UIC 的、寫回時**不動**（UIC 剛畫的）。範圍外照舊。
- QR 仍是 observer（不是頁面圖）。「QR 做成依 id 的標題圖」沒做：QR 內容隨配方變，圖按名字快取（research/ui/RESOURCE_REPLACEMENT.md），每次內容變要新名字，未量。

## 驗收（模擬器）
- `runs/v116b`（Bei 記錄，0.1.6＋0.1.2 emu 建置）：RECIPE 子 QS 3 輪、DC 子 QS、關、重開。K 格每次回來與第一次開逐像素相同（0 px）；子 QS 第 8 格 0 缺口、與舊的乾淨畫面逐像素相同；DC 子 QS／回來／重開都看過。
- 情境 `scenarios/subqs_return.json`＋`baselines/subqs_return/`（每張基準都看過）；拿舊卡 `cards/bei-v114`（0.1.4＋0.0.19）跑 → FAIL：r*-sub-0/1 差 477 px（殘影）、r*-back／dc-back 差 3499 px（K 值）。
- 回歸 `matrix/`：W1（0.1.2＋0.1.6，預設記錄、MOV 設定）對 J（0.0.19＋0.0.14）主走法 14 步、轉盤走法 12 步逐像素相同；
  對 V1 只差各一張 `qs`（V1 主走法／W1 轉盤走法那一張截到的是還沒開 QS 的待機畫面：第一次開 QS 的截圖時序，之後每步都相同）。
- 測試：`test_qs_page.StockForm.test_sub_qs_return_redraws_the_stock_value`（Play 模型加 P9 規則）；`test_slqs.QR` 兩個新測試（harness 改成韌體的三筆紀錄環）。

## 沒測
相機；錄影中（QSMENU 底下的 RecStatus 在我們的 id 上跟著藏，原本 D 影格也不顯示，推論無差）；AWB 下 K 的反灰回來只在模型裡驗；
非 QS 的頁面；暖重開；Sensor Lab 不在、只有 QS-Share 的子 QS；P9 規則在相機上是否相同。
