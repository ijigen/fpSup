# 照原廠（UI Conductor）方式重做 UI 的計畫（2026-11-29，草案，待 Bei 決定）

背景：`research/ui/STOCK_UI_TOOLCHAIN.md`（工具是 Candera UI Conductor；原廠 C 只寫整數；字與狀態在頁面資料：
關鍵影格常數、NBV Lua 規則）。起因：QS-Share 0.0.5–0.0.19、Sensor Lab 0.0.7–0.0.19 修一壞一。

## 目標（驗收看行為，不看程式照設計跑）
1. 我們的 C 不再貼顯示用文字、不藏／不重播原廠物件；只寫整數（與少數使用者輸入字串）。
2. 每個新功能都對應一個「原廠同類功能」，結構逐項相同，只換內容；對不上就不做。
3. 離線測試跑原廠的規則（真 Lua 5.3 跑 NBV 算式）與原廠的頁面資料，不跑我們的猜測模型。
4. 每版上機跑固定的回歸流程，截圖與上一個接受版比對。

## 第 0 階段：離線工具（不上機）
| # | 工作 | 產出 | 完成條件 |
|---|---|---|---|
| T1 | **UIC 樹反組譯器**：NBU 一頁 → scene／object／plugin／event→action／animation（含 apply-frame、關鍵影格）＋用到的變數 | `tools/uic_tree.py`，每頁一份文字＋JSON | 221 頁全部能印；重組回位元組 = 原檔（round-trip） |
| T2 | **變數圖**：每個變數誰寫（C 碼裡的名稱 xref／NBV 規則／頁面 controlAppVariable）、誰讀（事件、規則） | `tools/var_graph.py` | 2198 個變數都分類；列出「只有 C 寫」的清單 |
| T3 | **原廠功能目錄**：原廠的每種顯示手法各找代表（列舉格＝影格常數、動態字＝Lua 規則、捲動清單、反灰、子選單、游標） | `notes/STOCK_PATTERNS.md` | 每一種寫出完整子樹與量測狀態 |
| T4 | **離線規則執行器**：host 上用真 Lua 5.3.3 執行 NBV 規則（同樣的包裝字串），餵 C 寫的整數，得到頁面看到的值 | `tools/nbv_run.py` ＋ 測試 | 原廠 877 條全部編譯過；挑 10 條與相機讀回值比對（M0） |

T1 先做：T2–T4 和之後的設計檢查都靠它。

### T1 進度（2026-11-29）
- `tools/uic_schema.py`：原本 18 個外掛屬性表＋新找到 10 個（flexBoxItem、toggleVisible、fill、scrollEvent、testRandomColor、
  appStateEvent、drawScrollbar、drawArc、drawImageLayout、resetObject；後四個 drawable 帶共用 rect／layout）。
- `tools/test_uic_roundtrip.py`：全部頁面的元件／事件／動作記錄 **206,351 / 206,359 筆**逐位元組還原（之前 202,320）。
  反向測試：位址填錯會被指紋擋下。
- 還沒做：controlLayout／languageEvent／animationEvent（8 筆）的表；'still' 頁解析失敗；
  物件（0x10003）、群組（0x1000A）、clip（0x1000B）、0x10002／0x10007／0x10008／0x11xxx 的欄位級編解碼；UIC 樹輸出。
- ~~未證實：新表的長度~~ → 已證實：每個外掛建構子都呼叫 `FUN_c05d5e30(plugin, 屬性數, 表)`；掃 BL 呼叫點得 42 筆宣告，
  新表的屬性數全部等於宣告數（`uic_schema.declarations()`、測試 `test_counts_are_the_declared_ones`）。
  「哪個外掛對哪張表」仍是用欄位名＋還原比對的。

### T1 進度（2026-11-29 第二輪）
- `tools/uic_codec.py`：物件 0x10003、clip 0x1000A、動畫組 0x1000B、配置表頭 0x10002、layoutFlexBox 0x10007 的欄位級編解碼；
  `page_bytes()` 補上最後一個資源集 `still`（原本因為沒有下一個集合的位址而失敗）。
- **221 頁整頁逐位元組重組相等**；還沒拆成欄位的位元組只剩 **0.85 %**（0x110xx 表、結束記錄；list 已拆）。
- 配置表頭（0x10002）＝解譯器 case 1：`objects, second, n1×{類別, 數量}, n2×{a,b,c}, n3×{w}, n4×{w}, n5×{w}`，只用來算 arena 大小。
  221 頁都成立：objects＝物件數；類別數量＝各外掛元件數（animationClip 另計＝n3）；n2＝動畫組數，每組 (entries, extras, pairs)
  前兩項相等、pairs ≥ 實際；Σpairs＝n3 ≥ clip 數；Σs4＝全部 key 數。**→ 我們往頁面加東西時，這張表要照這些規則加。**
- `tools/uic_tokens.py`：在 unicorn 跑原廠解譯器、記下它對每筆記錄讀了哪些位元組（MainB2 1392 筆全覆蓋）；
  解譯器對元件／clip／動畫組只讀表頭然後跳過（本體之後才由各外掛解析）。
- 韌體交叉驗證（`tools/uic_tokens_sweep.py`，unicorn 跑原廠解譯器）：**221 頁、303,597 筆記錄，每一筆的讀取都剛好鋪滿整筆、沒有缺口**（QS 等 7 個大頁要 64 MB 的模擬堆）。表頭欄位的切法因此來自韌體本身；元件、clip、動畫組、layout、list 的本體是解譯器跳過、之後才解析的，那部分的切法只由 Python 還原相等支撐。
- list（0x10008）：`77 + 20n + 12` 位元組，164/164（版面依 fp-native-ui skill 的 LUT 筆記）。
- 仍缺：controlLayout（4 筆）、animationEvent（2 筆，候選表 0xC2E00438 animationset/interval/speed）、languageEvent（2 筆，沒有設任何欄位，無法判定）；
  layoutFlexBox／list 前面 37 位元組的意義；0x110xx 各表的意義。

## 第 1 階段：上機量測（各用一個測試建置，不上產品；不寫設定、不送 S1/S2、不 menu save）
| # | 問題 | 怎麼量 | 影響 |
|---|---|---|---|
| M0 | 規則算出的值和 T4 一樣嗎？ | 讀 10 個規則目標變數的描述子 +8 | T4 可信度 |
| M1 | 「整數 → 影格常數字」會不會撞 0x400 文字區？ | 開機第一次開 QS 時，原廠 FPS 格在文字區滿的情況下是否照樣有字（讀文字區用量＋截圖） | 確認原廠路不受 R17 影響 |
| M2 | 能不能在執行期加一條規則？ | 註冊一個私有整數變數（`C05DB308`，已有離線 probe）＋把一條規則掛到它的依賴表 +0x1C，目標是私有字串變數，綁到一個 drawText | 決定 Sensor Lab 動態字（幀率、MB/s）能不能走原廠路 |
| M3 | 規則目標變了，頁面事件何時觸發？（與 R3 合併規則的關係） | 一個 GUI cycle 內連寫兩次來源變數，看目標事件次數 | 寫 C 端時序規則 |

每項先離線模擬（unicorn 跑原廠碼）再上機；一次只量一件事。

## 第 2 階段：產品改法（M1–M3 結果出來才定）
- **列舉型的值**（DC、RES、FORMAT、RECIPE 名稱）：建置工具把清單編成**關鍵影格常數**（像 `21_MV_FrameRate`），C 只寫索引。
- **自由數值**（Sensor Lab 任意幀率、MB/s）：若 M2 可行 → 私有整數＋一條 Lua 規則組字形串（照原廠快門角度、色溫那幾條規則的寫法）；
  不可行 → 改成拆位數的整數變數，每一位用影格選字形（原廠 `Digits` 的做法）。
- **要拿掉的機制**：文字重試（CODE_RETRY／SLM_Again）、讓一半文字區、哨兵、QS_QSMode 重播、藏共用物件的值群組。
- 套用端不放公式（CLAUDE.md）：Lua 算式只做「整數 → 字」的排版，不放 RES／幀率等計算。

## 第 3 階段：每版的檢查（教訓變成工具）
- 建置時：`page_audit.py` 加一條——每筆加進頁面的記錄都要有 T3 目錄裡的原廠對應；C 碼不得呼叫 POST_STR，除非變數在允許清單上。
- 離線：T4＋原廠頁面資料跑完整 QS 操作序列。
- 上機：固定回歸流程（8 格 × 從原廠格／我們的格進入、子 QS 進出、關掉 QS 再開、MENU 來回、開機後第一次開 QS、暖重開），截圖與上一個接受版逐像素比對；有不在預期清單上的變化就不通過。

## 要 Bei 決定
1. 方向：C 只寫整數、字在頁面資料。這會改 QS-Share 的架構（使用者看到的行為不變）。
2. 第 2 階段完成前，0.0.19test 凍結（只修會凍結相機的 bug）？
3. ~~手冊~~ **2026-11-29 Bei：廠商不會給，只能自己逆向。** 不聯絡外部；以下保留作紀錄。公開網路上沒有。可能的取得路：加賀FEI 詢問表單（商業授權）、Armadillo-640 開發套件附的 3 個月評估版（2018 起，現在是否還有未確認）。
   兩條都要以 Bei 的名義接觸外部，由 Bei 決定；沒有手冊，計畫照樣能做（第 0 階段全靠韌體本身）。

## 沒涵蓋
- 編輯器（自訂 QS 設定頁）、選單列（.cvm）、待機畫面 LV 頁：先做 QS 頁，方法相同但沒逐頁查。
- HDMI 輸出畫面、觸控、fp L：沒看。
- 規則引擎的 Lua heap 容量、編譯失敗的處理：沒讀。
