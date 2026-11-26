# AFTAP 0.0.3test 上機（stock-call 軟重連），2026-11-27 02:45 — 失聯，要人手拔插

- 刪 `AFTAP_v0.0.1test.BIN`（再刪回 False＝確認不在）→ put `AFTAP_v0.0.3test.BIN`，讀回 sha b48f7d6b… 相符。開發版 USB-Shell。
- 02:45:00 `ui_drive.py reboot`，02:45:12「up after 12.7 s」，daemon 重起。
- **最後一個動作**：之後 02:45:17–02:45:46 每 2 s `fpsh ping`／`lsdesc`：全 ERR／`device 1003:c432 not found`；ioreg、system_profiler 也沒有 SIGMA。沒做任何恢復嘗試。
- Bei：相機一切正常，拔插線後接回。EP83 Bulk/1024，ping 正常。

## 接回後讀的 state（block C505C200＋4480，LOAD.LOG `0A C505C200 00000002 AFTAP_v0.0.3test.BIN`）
- `ur_state=2`（DONE，四個 precheck 都過了，off → on → re-select 都呼叫了）；`ur_func=C307AE88`（PTP）。
- 現在 tick（callfn `C002B6E0`）＝882.57 s @ 02:59:46 → 開機約 02:45:04。
  - `ur_t0`＝3.74 s（約 02:45:07.5）。
  - `ur_t`＝261.5 s（約 **02:49:25**）：這是 `usb_disable(0)`＋`C002C2A8` re-select **返回**之後寫的。照設計應該是 off 後 1.5 s（約 02:45:12）。
- [推] 從 off 到這行之間 sup task 被擋了約 4 分鐘，時間點跟 Bei 拔插線接近（拔插的確切時間沒記）。也就是 on／re-select 至少有一個是**等到實體插線事件才返回**，或 task 被擋在別處；分不出是哪一個。`ur_func` 是插線之後讀的，所以不能證明 re-select 本身有效。
- 其他：hits_s＝hits_p＝0xCA1D、所有錯誤計數 0、level 1。

## 收尾
- 卡換回 0.0.1test（刪 0.0.3test、確認不在、put、讀回 sha 41c92e52… 相符）。RAM 裡仍是 0.0.3test，已 DONE、不會再動 USB。

## 結論
- 0.0.3test 的軟重連在相機上也不能用；不要部署 0.0.3test。
- 「off 之後不靠插線事件接回」這條路兩次都失敗。下一步若要再試，要先離線查 `C002C420(obj,0)`／`C002C2A8` 裡有沒有等 VBUS／cable 事件的等待點；或者改走不需要斷線的做法（例如讓開發版 shell 在第一次列舉前就生效）。
## 沒測
- 沒分開測 on 與 re-select 哪一個卡住；沒記拔插的確切時間；沒試更長的 off。
