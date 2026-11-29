# QS-Share 0.0.15probe2（P8a–P8d）上機 2026-11-28
- 部署：讀回 0.0.15test（sha ebba0967，與 probe1 前相同）帶設定建，與離線建 0 B 差；寫入讀回相同（pipefail）、刪 0.0.15test；LOAD.LOG probe2 @C51B1C00，ring 0 筆。
- Bei 手按開 QS 到 QR；之後換格由 USB UP/DOWN/LEFT/RIGHT（ring 照常記錄 → USB 方向鍵在手開的 QS 裡與手按同路徑 [實機]）；關 QS 用 USB QS 鍵；重開由 Bei 手按。
- 截圖：SS3694 A1（QR：AWB）、SS3695 A2（FPS：AWB 夾在選項間）、SS3696 A3（QR：AWB）、SS3697 B1（K：原廠 ◀6500K▶，無 AWB）、SS3698 B2（QR：AWB）、SS3699 C1（重開 QR：AWB）。
- ring-final.txt：P8a 第一次 1/1、our→our 8/8、從原廠格回來 3/3；P8d our→原廠 3/3；P8c 關 QS 後重開 1/1。
- 結論 [實機]：U2 離開貼 −1、進來貼 5 → 每次進入恰 1 個事件；U1 我們的群組在 Footer 重播之後套用；U3 關 QS 時貼 −1 撐到下次開；U4 QS_QSMode 0..48 事件在換到原廠格時觸發；我們的群組不漏到原廠格。
- 事件：USB QS 鍵關 QS 後 ping 連續 ERR 1–2 次後恢復（兩次都這樣），沒有凍結。
- 還原：放回 0.0.15test（讀回相同）、刪 probe2、重開，LOAD.LOG 0.0.15test @C51B1C00。
- 沒測：子 QS／AEL（U5）、熱重開、錄影中。
