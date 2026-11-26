# 主機端 USB 重新列舉（不拔線），2026-11-27 03:44

卡：不變（AFTAP 0.0.1test＋開發版 USB-Shell）。
- 03:44:30 `ui_drive.py reboot` → up 12.5 s；EP83 `Interrupt/64 bInterval=11`（預期）。
- 03:44:49 `host/usb_reenum.py`：停 fpshd → `usb_reenum --once` rc=0 → 立即回來，EP83 **`Interrupt/1024 bInterval=0`, companion burst 0 / bpi 64**；介面仍 06/01/01；fpshd 重起、ping 正常。**不用拔線，USB 沒斷。**

## 為什麼只改到一半（讀相機 RAM）
- 韌體範本 `C0CF3740..` 已被 shell 改好（ff/ff/ff、EP83 bulk、companion burst 3）。
- 但描述元是從開機初始化時複製到 heap 的一份產生的（這次開機在 `C3774820` 起：介面 `01010603`、EP 表 `C3774860`、companion 表 `C3774878`），複本是 shell 補丁之前抄的。
- `C00327B8` 每次 GET_DESCRIPTOR 都會依速度重寫 MPS，所以只有 MPS（USBFIX）生效。
- 走法：`[C3078BB0+0x714]`＝裝置物件（`C37748C0`）→ +0x20／+0x48 configuration → +0x20 介面 → +0xC EP 表、+0x10 companion 表。heap 位址每次開機可能不同，要照指標走。

## 下一步（還沒做）
- 改 heap 複本三個字：EP83 attr `C3774870` 03830507→02830507、companion `C3774888` 00003006→00033006、`C377488C` 00000040→0，再重新列舉一次。auto mode 擋下了這個 RAM 寫入，等 Bei 決定。
- 長期：讓 sup（或開發版 shell 本身）在載入時改 heap 複本，主機開機後跑一次 usb_reenum.py。
