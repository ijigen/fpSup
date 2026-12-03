# 模擬器與預期不一致的項目（每筆都要分類：模擬器／預期錯／產品 bug／未定）

## F1 第一次開 QS 停在 FORMAT，底部是原廠 ISO 列（2026-11-30）
- 預期：我們的 8bit／10bit／12bit／MOV（相機 SS3704）。
- 模擬器：`cards/v019`，開機後第一次按 QS → 底部原廠 ISO 列；`QS_QSMode = 4`（原廠 ISO）。按右再按左回 FORMAT → 我們的列，`QS_QSMode = 53`。
- 原因（模擬器證據）：probe1 ring 開頭：焦點 hook 先拿到 58（我們的 FORMAT 53+5），緊接著 9（= 原廠 4+5，ISO），
  QSC_PB／QSC_PC 在 9 上變化；原廠頁的焦點事件 `QS_QSMode := MV_QSMENU_QS1` 在開 QS 時讀到的是原廠第 1 格的 id。
  模擬器設定區空 → 原廠第 1 格預設 ISO（無卡開機的 QS 第 1 格就是 ISO）。
- 分類：**[未定，偏產品 bug]**。相機上 Bei 的原廠第 1 格是 FORMAT（會被對應成我們的 53），所以看不到；
  原廠第 1 格不是被我們取代的功能的使用者，第一次開 QS 可能就是這樣。需要：(a) 上機把原廠第 1 格改成 ISO 重現，或 (b) 設定區灌相機的值後在模擬器比。
- 產品修法屬行為改動，先問 Bei。

## F2 底部選項列：QR 格多一個「AWB」、K 格是「————」（2026-11-30，scenarios/qs_walk）
- 預期（相機 SS3708／SS3709）：QR 底部空白；K 底部原廠 ◀6500K▶。
- 模擬器：QR 底部左側一個「AWB」；K 底部「————」，沒有 AEL 提示。MB/s（UHS-II …／A0 B0）與相機 SS3710 同版面。
- 差別：模擬器白平衡是 AWB（設定區空），相機是固定色溫 6500K。K 格的底部原廠依白平衡模式換內容，所以這可能是設定差異。
- 2026-11-30 追加（runs/wb/）：模擬器原廠選單 SHOOT → MainB3 → 白平衡 → Color Temperature（`CM_WhiteBalance` 0 → 8）。
  K 模式下 K 格聚焦有 ◀▶；AWB 下 K 格聚焦沒有箭頭、底部「AWB」＋「----」= 原廠「K 不適用」狀態。
- 分類：**設定差異（原廠行為）**。QR 格左下的「AWB」是 K 格底部的殘留字，K 模式下不會出現；相機 K 模式，所以沒有。

## F3 關 QS 再開，K 格變灰「----」（2026-11-30，scenarios/qs_walk 的 reopen）
- 預期：K 格照常顯示色溫（相機 SS3716 重開後 K = 6500K）。
- 模擬器：第一次開 QS K = 5000K 白字；關掉再開，K 灰、值「----」。
- 相機上有相似的未解問題：AGENT_BRIEF「開機後第一次開 QS，原廠 K 格灰且沒有值（NOT explained）」。
- 2026-11-30 追加（runs/k_tile/、runs/wb/）：AWB 下第一次開 QS K 白字、重開灰，兩次的白平衡與 QS 變數完全相同 → 差在 GUI 頁面狀態；
  切成 K 模式（WB 8）後開、重開都白字 → **AWB 下的灰才是對的，第一次開的白字錯**。
- 相機（K 模式）第一次開是灰、之後正常 —— 方向相反、同一件事：**開機後第一次開 QS，K 格的可用／反灰狀態沒有照當下白平衡算**。
- 分類：**[真 bug，原廠或我們的未定]**。下一步：無卡原廠韌體用原廠 QS 編輯器把 K 放進格子，走同一流程；原廠也錯 → 原廠行為，我們不修；
  原廠對 → 我們（QS-Share 0.0.8 起的值群組／0.0.12 的灰）造成。

### F3 追加（2026-11-30，設定區塊注入）
- 用 `EMUFP_SETTINGS_STORE` 灌入模擬器自己存的 WB=K 設定（settings/wbK-v019.bin）開機：第一次開 QS，K 格白字 ◀5000K▶、
  底部 ◀5000K▶（= 相機 SS3709 版面）；重開相同，只多了「AEL Adjust WB」提示（第一次開沒有，F3b）。
- 所以：**AWB 下第一次開白字是錯的**；K 模式第一次開是對的。相機上「K 模式第一次開灰」在模擬器沒重現 —— 相機與模擬器在第一次建頁
  的時序（0x400 文字區 R17 等）可能不同，留待相機設定灌入（PLAN E5）後再比。

## F4 用相機的設定開機：LOAD_DONE_US 一直是 0，fpSup 進度列停在 3/4 格（2026-11-30）
- 相機設定區塊 private/camera-20261130.bin（`mem get 0xC31B32BC 0x9C0`，只讀，2026-11-30）＋ cards/v019。
- 模擬器：待機畫面是 Bei 的設定（FHD、DNG 12bit、29.97、6500K、ISO 20000），左上「fpSup ■■■□」一直不消失；
  `LOAD_DONE_US`（0xC072F6F8）一直 0；但 LOAD.LOG 完整（QS-Share 0x0F、Sensor Lab **0x38**＝相機同數、SUPMGR、USB-Shell）。
  設定區空或 WB=K 的設定時，同一張卡 LOAD_DONE_US 正常寫入、進度列消失。
- 相機上的對照：qs-probe-engine 11-28 LOG「未解：probe 階段後 LOAD_DONE_US 讀 0 的原因」。
- 分類：**[未定]**。可能是 Bei 設定裡的 Fast Start（設定區塊快速路徑／loader hook）走了另一條開機路，不寫 LOAD_DONE_US、不收進度列。

## F4 更新（2026-11-30）
- 相機 128 KiB 設定區（private/camera-savearea-20261130.bin，IPL 路徑 EMUFP_SAVE_AREA_IMAGE）：原廠韌體正常；只放 QS-Share 正常；
  **有 Sensor Lab 且格式 DNG → GUI 全部按鍵無反應**；同設定改 MOV（private/camera-store-mov.bin）→ 正常、QS_QSMode 第一次就是 53。
- LOAD.LOG 最後一筆 0E（L_DONE）有寫，之後 LOAD_START_US / LOAD_DONE_US 都變 0（相機 11-28 也見過 LOAD_DONE_US=0）。
- CPU 大多在 0xC00112A0（閒置），是任務在等事件、不是忙迴圈。
- 分類：**[偏模擬器限制]** —— 相機上同卡同設定正常；推測 Sensor Lab 套用虛擬感光模式後，EmuFP 的感光／時序模型不給事件。未證實。
- 影響：DNG 下的 Sensor Lab UI 目前不能在模擬器測；先用 MOV 設定。

## F5 MOV 設定下，FORMAT 底部選項列只剩一個空框（2026-11-30，runs/cam/movcard-qs.png）
- 相機設定＋MOV、cards/v019：FORMAT 格顯示 DNG 12bit（Sensor Lab 自己的記錄），底部只有一個空的選框。分類 **[未定]**。

## F6 左下 (56..98, 586..608) 偶發的半個圖示（2026-11-30；**更正**：原先寫的「轉盤提示」沒有證據）
- U1（Sensor Lab 0.0.14 + QS-Share 0.1.0test）對 B（0.0.14 + 0.0.3）：8 格數值逐像素相同；唯一差在左下 (56..98, 586..608)：
  U1 多了半個轉盤圖示。兩邊 `QSC_DHB` 都 = 1（提示框開）。
- 解讀：0.0.3 開 QS 時 8 格數值字串（含字形標記）先塞滿 0x400 待送文字區，轉盤提示文字（POST_STR）被丟 → 只剩框
  = 相機上「轉盤提示是黑框」（0.0.4 commit 5a8d90fb6 因此關掉 QSC_F_DIAL_HINT）。0.1.0 數值改走整數，提示文字就送到了，但位置被裁。
- **更正（同日）**：U2（Sensor Lab 0.1.0test 不設 QSC_F_DIAL_HINT + QS-Share 0.1.0test）在出現圖示的步驟讀到 `QSC_DHB = 0`、
  `QSC_DH` 空白 → 那個圖示**不是**轉盤提示；同一步重跑又不出現、連拍 12 張也沒有 → 偶發的暫態圖形，來源未知。
  上面「文字區丟掉轉盤提示」的解讀沒有證據，作廢（Bei 選的 a：不設轉盤提示，照 0.0.16，仍照做）。
- 統計（matrix/glyph_count.py，各 3 次）：**B（0.0.3）t1 3/3、reopen 3/3；U2（0.1.0）0 次**。舊版本來就有、時序相關；不是 0.1.0 造成。
- 分類：**[未定，原有暫態]**。比對時遮掉這塊（matrix/compare.py MASKS）；來源待查。

## F7 QS-Share 0.1.3test（共用影格）在模擬器壞掉；0.1.2test（每段文字一個影格）正確（2026-11-30）
- 0.1.3test：一格的四段文字共用 `QSC_TI<k>`、一個底部格的十段共用 `QSC_FI<j>`。matrix U5 對 B：10/14 步不同 ——
  DC 底部列只剩空框；重開 QS 時格子顯示原始字形標記碼（`<!font_menu_LB_D,CENTER>…`）。
- 成因：同一次更新裡幾段文字依序改，共用影格在一個 GUI cycle 內翻了不只一次（0→1→0），R3 合併成「沒變」不觸發，而正在顯示的緩衝已被改寫。
- 分類：**我們的設計錯**。改回 0.1.2test（每段文字一個影格變數）；規則寫進 GUI_ENGINE_RULES R28。
- 改 0.1.3 的理由（「變數太多撐爆離線 harness」）也是錯的：那 4 項 Sensor Lab 測試錯誤在基準 0.0.14+0.0.3 就有（這個 worktree 的環境問題）。

## F4 結案（2026-11-30）：成因 = 用虛擬感光模式重啟 LV；模擬器的對策 = 測試建置 --emu-no-lv
- Sensor Lab 0.1.0test 的模擬器測試建置（`build_slqs.py --emu-no-lv --out out-emu`，ap_lv_stop/start 不動 LV；
  產品建置逐位元組不變 cbc5a82f…）＋ 相機設定區（DNG）：開機 LOAD_DONE_US 正常、QS 開得起來、記錄設定頁四列
  （CinemaDNG／RAW／2K／59.94）、三個清單、FPS 清單最後一項 CUSTOM → 子 QS（SL FPS／FINE 59.940、轉盤列）、
  MENU 回選單、再開 QS 原廠 K／WB 值都在（runs/dng/）。
- 分類：**模擬器限制**（EmuFP 不支援我們的虛擬模式重啟 LV；相機上同設定正常）。
- 沒測（因此）：LV 真的換成虛擬模式後的畫面與時序、錄影。

## F8 子 QS 回來 K 空白、子 QS 第 8 格 QR 殘影（2026-12-01，runs/bug1、runs/bug014 → runs/v116b）
- Bei 的記錄＋相機設定；RECIPE 子 QS 進出。0.0.14／0.1.4 都有 → 原有 bug。
- K：原廠值只在建頁／變數變時重畫，子 QS 在活頁上換 id（R27）。P9 在模擬器量到（GUI_ENGINE_RULES）；修法 QS-Share 0.1.6test（QSMENU 依 id 看得見）。
- QR：Sensor Lab observer 寫回 shadow 時蓋掉 UIC 剛畫、顏色剛好與 QR 相同的像素（462/462 在白模組上）；R30；修法 Sensor Lab 0.1.2test。
- 分類：**產品 bug，已修（模擬器）**。情境 `scenarios/subqs_return.json`（舊卡 bei-v114 跑會在 r*-sub-0/1 差 477 px、r*-back／dc-back 差 3499 px）。
- 相機未驗。細節 projects/qs-container/notes/SUBQS_STOCK_RETURN.md。

## F9 LUT 設定頁：「Gamma 未設定 → 直接選 Film Gen 4 → DOWN」焦點跳到 Color space（2026-12-04，LUT 0.1.12test）
- 看到兩次：`runs/lut_p6k_matrix-20261204-052119`、`-052319`（matrix_popup.png：焦點在 Color space；從 Gamma 往下 4 格繞回）。兩次旁邊都有 8 個單元測試平行跑（CPU 滿載）。
- 重跑同一路徑：0.1.12test 卡 **0/13**（閒置 5＋滿載 5＋其他 3；`runs/zz_p6k_orig-20261204-0647..0722`、`zz_p6k_direct-063906`、`-064532`），
  沒有 SetList 終點修正（R34）的對照版 **0/7**（`zz_p6k_orig-0701..0706`、`zz_p6k_direct-064250/064411`）——每次 DOWN 後 LC_Focus 5111 → 5154（Color matrix）。
- 同一段時間模擬器的按鍵本身也會錯：MainB1 按一次 LEFT 到了 MainY5（`runs/zz_p6k_orig-20261204-071217`、`lut_p6k_autofill-20261204-072744`；正確是 FT_Y6），開機約一半按鍵全失靈（0.1.11test 也一樣）。
- 結論：**沒能重現，成因沒量到**。不是 R34（對照版也正常），頁面與核心沒有找到會換焦點的路徑（核心不在這裡貼 LC_Focus）。最可能是模擬器按鍵投遞（多送／重複），未證實。GDB 沒上（沒有可重現的情況可下斷點）。
- 分類：**未定（傾向模擬器按鍵）**。情境 `scenarios/lut_p6k_autofill.json` 每次都檢查這一步（LC_Focus 5111 → 5154）。相機上沒試。
