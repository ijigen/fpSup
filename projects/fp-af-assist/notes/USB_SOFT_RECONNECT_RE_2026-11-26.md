# USB 軟重連（不拔線讓主機重新列舉）— 離線反組譯 2026-11-26

全部是離線讀 `out/MAIN_c0000000.bin` 與 `out/decomp/full/*.c`，**沒有上機**。
標記：【反】= 反組譯確認；【推】= 推論，未驗證。

## 0. 結論（一行）
「usb on」只清掉停用旗標；USB 控制核心算目標功能時用的是**目前**功能物件（已經是 null）的模式 → 還是 null → 不會重新啟用。
要再接上，得有人呼叫「重新選擇」`FUN_c002c2a8(0xC30783D8)`（原廠插線時由 UI 的 `UsbDoConnect1` 呼叫）。
建議 sup 端序列：`C002C420(C30783D8,1)` → 等 ≥1.5 s → `C002C420(C30783D8,0)` → 立刻 `C002C2A8(C30783D8)`。

## 1. 「usb」指令表
- `C0419028`（usb handler）：`det`(C0BC7FA8)→`C0418590`（註冊觀察者、等鍵盤輸入、印狀態；**會卡住 shell**，別用）；`ada`→`C04186B8`（印 adapter 狀態，唯讀）；
  其後 `C0418850`（7 項表）、`C04189D8`（`hmsc`/`hoff` → `C002FB10(1/0)` 寫 UserSetting+0x34C）；`uvcTest`→`C04D81D8(1)`；`c`→`device()` C0418A38（Type-C 角色 d/device、h/host15、r/drp15 → `C01F5138`）；
  `von`/`voff`→ `C0041490()` 物件 vtbl+0xC(1/0)（相機往外供 VBUS；voff 另呼叫 `C0041240(obj,1)`）；`evon`/`evoff`→`C00D14E8(C00D1220(),1/0)`（外接 EVF 供電）。【反】
- `C0418850` 表（C2F20CF8，名字在 .data，映像裡這段是垃圾，名字無法直接讀）函式：
  [0]`C0418938`=C005FEE0(設定,1,1)、[1]`C0418950`=(…,2,1)、[2]`C0418968`=(…,3,1)、[3]`C0418980`→`C04187B0`、[4]`C0418990`=C002C420(x,**1**)、[5]`C04189A8`=(…,4,1)、[6]`C04189C0`=C002C420(x,**0**)。【反】
  字串池 C0BC7B9C：msc uvc ptp cdc off chg on。
  - **off = C002C420(x,1)、on = C002C420(x,0)**：`FUN_c0040320(mode, ?, d8)` 在 d8==1 時強制 mode=0 → 回傳 null 功能物件 `C307ACF4`【反】；原廠 `FUN_c002fb88` 用 0 當「啟用」【反】；live 結果 off 讓裝置消失也吻合。
  - `C04187B0` 寫 2（d8==2 → mode 3 = CDC 物件 `C307ACF8`），所以是 `cdc`【反】。msc/ptp/uvc/chg 對應 C005FEE0 的 1..4 是**改選單設定**（可能持久化）【推】，不要用。

## 2. 狀態物件
- `C002C268()` → `0xC30783D8`（UsbCtrl 外殼），+4 → 核心 `0xC3078434`（`FUN_c002cf40`，`XC_UsbCtrlCore`）。【反】
- 核心 +0x30 → 事件／狀態物件 `vSts` `0xC30783E8`（`FUN_c002c4c0`），word0 = event flag。【反】
  - `C002C850(vSts,v)`：v != +0x40 才寫 +0x40、`C036D758`（=set flag `C0016B9C(flg,1)`）喚醒核心任務。相同值直接不做事。【反】
  - `C002C500(vSts)`：+4 = 1（一次性「重新選擇」旗標）＋喚醒；由 `C002D428(core)` ← `C002C2A8(ctrl)` 呼叫。【反】
  - +0x20..: Type-C/埠狀態（`XC_UsbCtrlPortObserver` → `C002C6F8`，變化時 +7=1）；+0x34..0x3C ← UserSetting+0x348..0x350（`C002C7C0`）。【反】
- 核心任務 `XC_UsbCtrlCore::v1` `C002CF80` 無窮迴圈：`C002C9F8` 等 flag、把 vSts+4..+0x43 拷到 core+0x9C..0xDB 並清一次性旗標 → `C002D050` → `C002D528`（切換功能）→ `C002D9B8` → `C002D1F0`（通知觀察者）→ `C002D310`。【反】
  對照：core+0x9C=重選旗標、+0xB8=線材/埠接上、+0xB9=host 側、+0xCC=UserSetting+0x348（USB 類別）、+0xD8=停用值(vSts+0x40)、+0xE8=目前功能物件。【反】

## 3. 為什麼「usb on」不會重連
- `C002D468`（算目標）：非 host 情況下 `mode = (b8==0) ? 0 : (9C ? [CC] : current->vtbl[0x1C]())`，再 `C0040320(mode, E0, D8)`。【反】
- null 物件（vtbl `C072AC90`）slot 0x1C=`C002FC38` → 呼叫 slot 0x18=`C002FC28` → 回 0。【反】
- 所以 on 之後：D8=0、9C=0、current=null → mode 0 → 目標仍是 null → `C002D528` 不切換（條件：target != current 或 +0x9F）。**核心本身絕不會自己重新啟用**。【反】
- 只有 connect 狀態改變（`C002D1C0`：D8∈{1,2} 回 0，否則回 B8）會透過 `C002ED38` 通知觀察者 → UI 的 `UsbDoConnect1` `C04BBB60`。它在（cable 接著、不是 adaptor（`C002BE80(F0)`）、UI +0x36==0（否則 `UsbReserve` 延後）、`C04BC620(選單USB模式)` 為假）時才呼叫 `C002C2A8` 重選。【反】
- 實機 on 沒回來 → 推測卡在 UI 這段的某個閘門（+0x36 保留、選單模式判斷、或通知沒送到 UI），**哪一個沒查到**【推】。實體拔插時，同一條 UI 路徑有走到（拔插後 EP83 是新形狀）。

## 4. 往下到硬體
- 切換：`C002D528` 經 sequencer（core+0xEC，vtbl+0x10 拆舊、+0x14 起新；`C002EEA0`/`C002EEF8`）【反】；拆=舊物件 v2、起=新物件 v1【推，從 vtbl 命名】。
- `XC_UsbClassDevice::v1` `C002FE20` → … → `C0031910(id)` → `C0031A40`：`C00338A8` 註冊 setup handler（id5=PTP `C04DBC10`）→ `C00336F0`→`C01E86B8`（DWC3 初始化）→ `C0031C10`→`C0032230`（建描述元，內呼叫 `C00327B8`，USBFIX 就在這）→ `C0033738`→`C01E8700`→`C01E7F28`→`C01E33D0`：**DCTL(0x2100C704) |= RUN_STOP**。【反】
- `XC_UsbClassDevice::v2` `C002FE78` → `C00319D0` → `C0033780`→`C01E8788`→`C01E7F68`：`C01E3418`（DCTL &= ~RUN_STOP、輪詢 DSTS 0x2100C70C bit22 DEVCTRLHLT、清 7 個端點啟用位 @C31E3894+0x10n）＋`C01E3318(1)`（`0x300B0000 &= ~0x1C`、`0x30002270 &= ~1`，推測 PHY/時脈閘）＋清 `C31E3748` 初始化旗標＋`C01E4D10`。【反（暫存器）／推（PHY 意義）】
- 結論：off 是正規的軟斷線（RUN_STOP=0 + PHY 關），沒有碰 VBUS；VBUS（von/voff）是相機往外供電，跟偵測無關。【反／推】
- Thumb 驅動層（C01E2E98..）的呼叫 Ghidra 有漏；用 Thumb BL 掃描補上（呼叫點如 C01E7F4E、C01E87A2）。

## 5. 建議測試（sup 任務裡做，因 shell 本身走 USB）
1. 測前唯讀確認（mem get）：`C307841C`（vSts+0x34）== 2（PTP）、`C307851C`（core+0xE8）== `C307AE88`（PTP 物件）、`C3078428`（vSts+0x40）== 0。
2. sup：`C002C420(0xC30783D8,1)`；等 1.5 s（主機看到裝置消失）；`C002C420(0xC30783D8,0)`；**緊接** `C002C2A8(0xC30783D8)`（兩個都在鎖內設旗標＋喚醒，核心下一次快照同時看到 D8=0、9C=1 → 目標 = [CC]=2 → PTP → 起 gadget）。函式都是 ARM 模式，不用 +1。
3. sup 2 s 後把 core+0xE8、vSts+0x40 記進自己的狀態，事後讀回。
- 成功：macOS 重新列舉、`fpsh ping` 通、EP83 描述元是 bulk（MPS 0x200/0x400）；core+0xE8 = C307AE88。
- 失敗：裝置不回來 → core+0xE8 仍 C307ACF4（null，重選沒生效）或 PTP 起動失敗（C0031910 回 -1，+0xE8 已是 PTP 但無 gadget）；恢復＝實體拔插（原廠路徑會再走一次）。
- 風險【推】：UI 若同時又呼叫 C002C2A8 → 第二次重選 target==current → 不做事；不寫 UserSetting（不像 C002FA98/FB10/C005FEE0），不碰設定存檔。若 [CC] 不是 2，會起錯類別（MSC/UVC），要先做第 1 步。
- 沒測／沒查：UI 為何沒呼叫重選；sequencer 拆/起是否非同步、1.5 s 是否足夠；PTP 起動過程有無依賴 UI 狀態；錄影中做這件事（不要）。
