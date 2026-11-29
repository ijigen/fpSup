# QS 照原廠（UI Conductor）方式重做：設計（2026-11-30，Bei：「要啊」）

起點：Sensor Lab 0.0.12test + QS-Share 0.0.3test（最後發布、模擬器逐版對照乾淨，emufp-lab/matrix/VERSIONS.md）。
保留：QS-Share 的記錄層換頁機制（C05E6400 攔截原廠記錄 → 換成建置時算好的記錄）。
改掉：換進去的「內容」——不再自創物件、不再由 C 貼顯示文字、不藏共用物件、不用哨兵／重播。

## 1. 原廠一格怎麼做（QS_CINE 第 4 格，`tools/page_dump.py QS_CINE`；[離線]）
| 層 | 原廠做法 | 位址例 |
|---|---|---|
| 格子 | `QS_CINE4`：focusEvent → `QS_QSMode := MV_QSMENU_QS4`；方向鍵 controlFocus；OK／Menu → controlAppState | +0x577a9 |
| 標題 | `Icon01`：`MV_QSMENU_QS4` 變 → 播 `Icon01_CINE`，影格 = id（每個 id 一張標題圖） | +0x58021 |
| 數值物件選擇 | `Icon02`：`MV_QSMENU_QS4` 變 → 播 `Icon02` 群組，影格 = id（決定哪些數值物件可見：Digits／Digits3／aperture／Icon…） | +0x58506 |
| 數值 | 每個功能一個群組，例 `21_MV_FrameRate`（影格 0..266）；`Digits3.text` 是**關鍵影格常數**（0→"23.98"、100→"29.97"…） | +0x58a94 |
| 數值事件 | 掛在 `QSMENU`：inst `21_1` `appVariableChangeEvent(MV_FrameRate)` → `controlAnimation('21_MV_FrameRate', apply-frame=MV_FrameRate)` | +0x5ccf6 |
| 只在本功能啟用 | `QSMENU` clip 68：每個數值事件的 `type` 依格子 id 在 0／3 間切（`Icon02` 群組播它） | +0x5a327 |
| 反灰 | `Color` 群組＋`QS_ACTDEACT_*`／`QS_ColorBk*` 變數（controlAppVariable 轉送） | |
| 數值由誰算 | 變數本身由韌體 C 寫（整數）；字串型的由 NBV Lua 規則從整數算（例 `LV_ColorTemp` 色溫） | NBV |

## 2. 我們一個功能（例 FPS，id 51）照抄後的樣子
1. 變數：私有整數 `SL_FpsIdx`（C 只寫這個；**不貼字串**）。
2. `Icon02` 新群組 `51_SL_Fps`：pairs 照 `21_MV_FrameRate`（同一批可見性），`Digits3.text` 關鍵影格 = 建置時產生的 FPS 字串表
   （產品配方表 fps_data 的所有幀率，索引 = `SL_FpsIdx`；字串進私有字串池）。
3. `QSMENU` 新事件 `appVariableChangeEvent(SL_FpsIdx)` → `controlAnimation('51_SL_Fps', apply-frame=SL_FpsIdx)`，
   並在 clip 68 加一個 `type` 屬性：t(51) = 3、其餘 0（照 `21_1` 的 c 值形式）。
4. `Icon01_CINE` t(51)：標題圖（沿用 0.0.19 的自有標題圖或原廠 FPS 標題）。
5. `Icon02` t(51)：可見性照 t(21)（FPS 用 Digits3）。
6. 配置表頭 0x10002：照 uic_codec 的規則加（類別數、Σkeys、群組 (e,x,p)、n3）。
- 小字（「14 recipes」）：同法另一個 drawImageLayout／drawText 物件綁群組關鍵影格；或 NBV 規則（若 M2 可行）。
- 數字（MB/s 0..9999）：數值宇宙有限 → 關鍵影格表；或拆位數各一變數（原廠 Digits 的做法）。

## 3. 底部選項列
原廠：Footer 群組在 `QS_QSMode` 變時重播；選項字也是關鍵影格常數；捲動視窗由 NBV 規則算（`QS_SCROLL_*`）。
我們：照 FPS（原廠 holder `QS_EXCL21`）的形式，每個功能一組 Footer 群組＋私有整數（選中項、視窗起點），字串表建置時產生。
細節另寫（STOCK_PATTERNS 的 Footer 節），先做數值格。

## 4. 驗證（每一步都在 emufp-lab）
- 單格：我們的 FPS 格與原廠 FPS 格（`21_MV_FrameRate`）同字串時**逐像素相同**（位置、字型、顏色）。
- 回歸：emufp-lab scenarios（qs_walk 等）＋ matrix 對 0.0.12+0.0.3 基準；只有預期的格子不同。
- 不再出現：開機後第一次開 QS 的空白值（D 組）、疊字（E/F）、亂碼（G）、選項列空框（K）。

## 5. 步驟
1. [本文件] 原廠模式寫清楚 ✅（數值格）；Footer 模式 ⏳。
2. 建置工具：用 tools/uic_codec.py 與 uic_schema 產生「照抄群組＋事件＋clip type 屬性＋表頭」的記錄（離線、還原測試）。
3. 原型：QS-Share 從 0.0.3test 開分支（新版本號 0.1.0test），只換 FPS 一格的數值顯示；Sensor Lab 0.0.12 + 一個寫 `SL_FpsIdx` 的小改。
4. 模擬器逐像素比對 → 通過才做下一格。
5. 其他格、Footer、Sensor Lab 0.0.13/14 的 AF 修正（非 UI）照順序加回。
沒涵蓋：子 QS、編輯頁、選單頁（之後同法）；DNG 下模擬器卡住（emufp-lab F4）——原型先在 MOV 設定下驗。
