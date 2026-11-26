# 主機端 USB 重新列舉（不拔線），2026-11-27 03:44

卡：不變（AFTAP 0.0.1test＋開發版 USB-Shell）。
- 03:44:30 `ui_drive.py reboot` → up 12.5 s；EP83 `Interrupt/64 bInterval=11`（預期）。
- 03:44:49 `host/usb_reenum.py`：停 fpshd → `usb_reenum --once` rc=0 → 立即回來，EP83 **`Interrupt/1024 bInterval=0`, companion burst 0 / bpi 64**；介面仍 06/01/01；fpshd 重起、ping 正常。**不用拔線，USB 沒斷。**

## 為什麼只改到一半（讀相機 RAM）
- 韌體範本 `C0CF3740..` 已被 shell 改好（ff/ff/ff、EP83 bulk、companion burst 3）。
- 但描述元是從開機初始化時複製到 heap 的一份產生的（這次開機在 `C3774820` 起：介面 `01010603`、EP 表 `C3774860`、companion 表 `C3774878`），複本是 shell 補丁之前抄的。
- `C00327B8` 每次 GET_DESCRIPTOR 都會依速度重寫 MPS，所以只有 MPS（USBFIX）生效。
- 走法：`[C3078BB0+0x714]`＝裝置物件（`C37748C0`）→ +0x20／+0x48 configuration → +0x20 介面 → +0xC EP 表、+0x10 companion 表。heap 位址每次開機可能不同，要照指標走。

## 第二次：改 heap 複本後再列舉（Bei 允許 RAM 寫入），03:48 — **成功**
- 指標重走一次，位址沒變。`mem set`＋讀回：`C3774870` 03830507→**02830507**、`C3774888` 00003006→**00033006**、`C377488C` 00000040→**0**，三個都讀回相符。
- 03:48:08 `usb_reenum.py`：rc=0，立即回來，EP83 **Bulk/1024、companion burst 3 / bpi 0**（EP01、EP82 不變；介面仍 06/01/01，沒改）。fpshd 重起、ping 正常。**不用拔線、USB 沒斷。**
- 推送驗證：AFTAP（0.0.1test，block C505C200）level 3，`push_idle/` 收 5 s：**238 張 FPP1、303 筆紀錄、1.30 MB，seq 缺號 0、torn 0、resync 0**。之後 level 回 1。

## 結論
- 「開機後不拔線拿到 EP83 bulk」可行：改 heap 描述元複本（EP83 attr＋companion）＋主機端重新列舉一次。
- 下一步：讓開發版 shell 或 AFTAP 在載入時照指標（`[C3078BB0+0x714]`→+0x20→+0x20→+0xC／+0x10）改 heap 複本，主機開機後跑 `usb_reenum.py`。heap 位址只量了這一次開機。

## 沒測
- heap 位址跨開機是否固定；介面類別沒改成 ff/ff/ff（ptpcamerad 仍可能搶，ui_drive 已處理）；FS／HS 表沒改；只推了待機 5 s，沒做 AF-S、沒長時間推。
