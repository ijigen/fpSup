# 不拔線讓 EP83 變 Bulk/1024：主機端重新列舉（2026-11-27，離線）

## 問題
開發版 USB-Shell 的 USBFIX（`C0032808`：`mov r3,#0x40`→`#0x400`）在 loader 載入時才寫進 RAM，相機那時已經跟主機列舉完，主機手上是原廠描述元（EP83 Interrupt/64）。相機端斷開再接回（0.0.2test shell `usb off/on`、0.0.3test 原廠 `C002C420`＋re-select）兩次都要人手拔插（`validation/20261126-aftap-v002`、`20261127-aftap-v003`）。

## 離線讀到的（【反】＝反組譯）
- `C00327B8(speed, ep_tbl)`：依速度把端點表的 MPS 寫進去：SS(2)：ep1/ep2＝0x400、**ep3＝0x40（USBFIX 改成 0x400）**、ep3 interval byte＝0x0B；HS(1)：0x200/0x200/0x40/0x0B；FS：0x40/0x40/0x40/0x64。【反】
- 呼叫者：`C00328B8`（初始化，速度 0 與 2 各跑一次）、**`C0032BE0`**（組 configuration 描述元，在序列化每個介面時用目前速度呼叫 `C00327B8`）。【反】
- `C0032BE0` 唯一呼叫者是 `C0033158`＝GET_DESCRIPTOR 處理：wValue 高位元組 1＝device、**2＝configuration、7＝other-speed → `C0032BE0`**、3＝string（`C0032B28`）、6＝qualifier、0xF＝BOS（`C0032F70`，USB ≥3.0）。【反】
- 所以**每次主機要 configuration 描述元，相機都重新用（已被 USBFIX 改過的）程式產生**，端點表也在這時被改成 0x400。拔插能修好，就是因為拔插後主機重新要了描述元。

## 做法
主機端 `libusb_reset_device`（macOS＝`USBDeviceReEnumerate`：port reset、重讀所有描述元，VBUS 不掉、相機的 USB core 不關）。相機看到的是一般的 bus reset → SET_ADDRESS → GET_DESCRIPTOR → SET_CONFIGURATION，跟拔插後走同一段。
- 工具：`host/usb_reenum.c`（只呼叫一次、不重試；改自 isp-lab `usb_reenumerate_once.c`，那支**沒有上機紀錄**），`host/usb_reenum.py`（先 ping、確認 USBFIX 在、不在錄影 → 停 fpshd → 呼叫一次 → 等 20 s 看 EP83 → 放 ptpcamerad、起 fpshd、ping）。

## 風險、沒驗證的
- 沒上機。相機對 SS port reset 的處理沒讀（DWC3 reset 事件路徑）；若它在 reset 時走 disconnect 路徑而不回來，結果會跟前兩次一樣要拔插一次。
- fpshd 不准用 reset_device 是為了不殺掉傳輸中的端點（README §No clear-halt），這裡只在 idle、daemon 停掉時用一次。
- 沒確認 SET_CONFIGURATION 時 DWC3 端點設定（DEPCFG）取的是同一張端點表；拔插成功間接支持這點。
- 若成功，AFTAP 不必再自己斷 USB；sup 裡的 `ur_step` 可以拿掉（0.0.4test），主機在開機後跑一次 `usb_reenum.py`。
