---
name: fp-ui-emulator
description: Check a SIGMA fp UI change in EmuFP (QEMU running the stock 5.02 firmware) before the camera — boot a card with Bei's own settings, press keys, wait for the screen, read the screen name and app variables, run scenario / version-matrix walks and compare screenshots pixel by pixel with known-flaky regions masked. Use for any QS / menu / footer / page-data change of QS-Share, Sensor Lab or another UI sup, when a camera result needs reproducing offline, or when deciding which version introduced a UI bug. Covers the emulator's limits (no LV restart on our virtual modes, no recording, fixed 33 ms frames) and the rules learnt there.
---

# EmuFP：改 UI 先在模擬器過（2026-11-30 起）

> **第一段（反覆出錯的）**：模擬器畫面只有你看得到（Bei 看不到）→ 驗收要自己看截圖＋逐像素比對，回報附路徑；
> 「和基準相同」不等於「對」，要親眼看一遍內容；一個影格變數一個 GUI cycle 只能變一次（R28）；
> 同一時間只能有一個 session（SD 鎖）；DNG＋Sensor Lab 要用 `--emu-no-lv` 測試建置（F4）。
> **模擬器量到 UI 問題、還沒修之前，先拿相機上用過的舊版跑同一情境**；舊版也有 → 先問 Bei 相機上有沒有（別自己推「只在模擬器」：12-02 子 QS 改值疊字三版模擬器都有，我推成模擬器才有，Bei 一看相機也有）。
> **畫面留舊字／不更新：先用 GDB 斷點量物件的字串槽，不要先猜修法**（2026-12-02：猜了 5 個修法都錯；斷點在 `FUN_c05d6990` 一次量到 R31：UIC 指著我們的緩衝、strcmp 相同就不重畫）。
> **上機驗 QS 不准用 USB `key QS`／`QSON` 開或關 QS**（開出來的不是同一個 QS；11-30 用它關 QS 後 shell 斷線）→ 請 Bei 手按，或只截圖。

## 在哪
- 外部模擬器：`projects/emufp`（github AIRE-droid/EmuFP @9b4ab50，不進我們的 git；venv `~/.venvs/emufp`；QEMU 10.2.0 自編在
  `boot-lab/firmware-ui/qemu-build/`）。
- 我們的工具：`projects/emufp-lab/`（git：fpsup-merged）。`PLAN.md`（工作循環）、`CALIBRATION.md`（與相機對照）、
  `FINDINGS.md`（每個不一致的分類）、`matrix/VERSIONS.md`（版本對照）。
- 相機的設定（私人）：`projects/emufp-lab/private/camera-savearea-20261130.bin`（IPL 128 KiB，VA 0xFFFE0000，只讀讀出）、
  `camera-store-mov.bin`（同設定、格式改 MOV）。

## 用法
```python
import emu                                    # projects/emufp-lab/emu.py
e = emu.Emu.boot('cards/v019', label='x', env={'EMUFP_SAVE_AREA_IMAGE': SA})   # 等 LV＋loader（LOAD_DONE_US）
e.key('QS'); e.keys('RIGHT:3', 'DOWN')        # 每鍵：等畫面變、再等穩定（閃爍欄位算穩定）
e.where()                                     # 畫面名（app+0x84C）、MENU_Level1..3、QS_QSMode
e.var('QSC_VI1'); e.words(addr, n)            # app 變數（名稱 FNV）、虛擬位址記憶體
e.shot('runs/x/a.png'); e.menu_tab('MainB2')  # 截圖；選單分頁（MENU_Level1 55 = 分頁列）
e.stop()                                      # 一定要停：SD 同時只能一個 session
```
- 按鍵：MENU QS AEL 方向 PLAY DISPLAY TONE MODE COLOR、OK、FDIAL±／RDIAL±（RDIAL 改 QS 值）、POWER（ESC）、STILLCINE（V）。
  **S1／S2／REC 刻意不提供。**
- 卡：`cards/<名>/`＝`build_v4.py --card` 的 AutoRun＋fpSup，再放要測的 BIN。LOAD.LOG 在 `stop()` 後同步回卡資料夾。
- 設定：開機前塞 `EMUFP_SAVE_AREA_IMAGE`（emu.py 自動繞過 launch.py 的清除）；開機後改的設定可 `pmemsave PA 0x431B32BC 0x9C0`
  存下、下次 `EMUFP_SETTINGS_STORE` 灌回。**QS 格位在 128 KiB 區、不在 2496 B 區塊。**
- 版本對照：`matrix/combos.json` 加一組 → `python3 matrix/run_matrix.py [--walk=dial] ID` → `python3 matrix/compare.py A B [all]`
  （MASKS：F6 偶發半個圖示；待機畫面的閃爍欄位只在 lv/closed 遮）。
- 情境＋基準：`scenario.py scenarios/x.json [--accept]`（expect 畫面名／變數值、shot 與 baselines/ 逐像素）。

## GDB（2026-12-02）
- 執行中開：`e.hmp('gdbserver unix:/tmp/x.sock,server=on,wait=off')`（路徑 < 104 字元），用 `projects/emufp-lab/tools/rsp.py` 連（`?` 先問狀態；連上時 VM 會停）。
- **斷點（Z0）可用；觀察點（Z2/Z3）一觸發 QEMU 就卡死**（多核 TCG）——要找「誰讀／寫這塊」改用斷點在候選函式、過濾暫存器。
- 斷點命中後一定要「`z0` 拔掉 → `s` 單步 → `Z0` 裝回 → `c`」，否則永遠停在同一點（看起來像幾十萬次命中）。
- 腳本結束前 `gdbserver none`＋QMP `cont`，`e.stop()` 之後確認 qemu 行程已死（被 GDB 停住時 SIGTERM 收不掉 → `kill -9`）；
  `pgrep -f 'qemu-system-arm -M emufp'` 會比對到自己的命令列——命令字串裡別放這串。
- 範例：`sensorlab-imx410/validation/20261202-desqueeze/emu/emu_setlog.py`（UIC 文字 setter 的每次呼叫：新字串、目前字串、SET/SKIP）。

## 模擬器限制（不在這裡驗收）
- **F4**：Sensor Lab 用虛擬模式重啟 LV 時 GUI 停住 → DNG 下用 `build_slqs.py --emu-no-lv --out out-emu`（產品位元組不變）。
  因此 LV 真的換模式後的畫面、時序、錄影都要上機。
- 錄影、ISP、HDMI 沒模擬；影格固定 33 ms（GUI cycle 時序可能與相機不同 → 0x400 文字區類問題的嚴重程度不一定一樣）。
- 設定區空（沒灌相機設定）時原廠 QS 格位未初始化 → 一律用相機設定開機。

## 已校正（與相機一致）
引擎規則 R5／R6／R21／R22（同一個 probe BIN 的 ring）、QS 8 格畫法、底部列版面、開機直進 CINE 的原廠幀率、0.0.17 的 FPS 選項列空框（SS3689）。

## 學到的規則
- **R28**：雙緩衝的影格變數一個 GUI cycle 只能變一次；多段文字共用一個影格會 0→1→0 被合併、事件不觸發、顯示的緩衝已被改寫
  （QS-Share 0.1.3test 失敗）。每段文字一個影格變數；`test_qs_page.test_one_frame_variable_per_text` 檢查。
- 0x400 待送文字區（R17）：照原廠「C 寫整數、字在頁面（關鍵影格）」就完全不經過它（QS-Share 0.1.x）。
- 用「和舊版逐像素相同」當回歸、用眼睛看內容當驗收；兩個都要。
- **頁面引擎的問題先在模擬器量，不要先設計**（2026-12-01）：P9（物件重新看得見時它的事件會跑）在相機上兩天沒量成，模擬器 10 分鐘量到；
  探針 BIN 直接放進 `cards/`，用 `e.words()` 讀環。同一天也量到「轉到同一個畫面不重建」（R29）——先量再選修法，省掉一版。
- **自己畫進 OSD 緩衝的東西（Sensor Lab QR observer）要以 UIC 實際重畫的範圍為準**：紀錄 rect 只是最新變化，重畫的是三筆輪替紀錄的聯集（R30）；
  殘影類 bug 用「殘影像素 vs 舊圖」逐像素對照找成因（F8：462/462）。
- 修好的 bug 要有情境＋基準，並**拿舊卡跑一次確定會失敗**（`scenario.py … --card 舊卡`）。
- **子 QS 的走法一定要有「在子 QS 裡改值再回來」**（2026-12-02）：12-01 的 `subqs_return` 只移動不改值，漏掉 QS-Share 0.1.6test
  回來後標題殘影（改值的格子 `QSC_F<k>` 多翻一次，回來落在另一個影格）。只移動＝乾淨，改值＝殘影
  （`projects/sensorlab-imx410/validation/20261202-desqueeze/emu/`）。
- 模擬器轉盤沒校正：`FDIAL+`／`RDIAL+` 在 QS 裡是我們的 −，前轉盤一按跳 2～3 階；斷言值時要讀畫面或變數，不要假設步數。
- **情境跑完卡上的紀錄會變**（Sensor Lab／QS-Share 改值會寫回自己的 BIN，2026-12-02）：同一張卡連跑兩次起點不同、基準對不上 → 每次用固定的 BIN（`private/fixtures-*`）組新卡再跑（例：`sensorlab-imx410/validation/20261202-desqueeze/emu/runcard.sh`）。
- **R31**（2026-12-02）：drawText 的字串槽指著我們的緩衝、新字串 strcmp 相同就跳過 → 被指著的緩衝不能改寫；雙緩衝要「每段字自己選」（QS-Share 0.1.8test）。子 QS 情境 `subqs_change_return`／`subqs_dc_change_return` 有基準。
