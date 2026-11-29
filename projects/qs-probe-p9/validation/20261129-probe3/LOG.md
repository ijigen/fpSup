# QS-Share 0.0.19probe3（P9：子 QS 回來時 on-visible 事件會不會重跑）2026-11-29
- 部署：讀回 0.0.19test（sha 3d6bcad2，與上機時相同）帶設定建，與離線建 0 B 差；寫入讀回相同（pipefail）；刪 0.0.19test；重開；LOAD.LOG probe3 @C51AB580；ring 0 筆。
- Bei 手開 QS → 我讀 ring：`mem get … incomplete`，之後 ping 連續 ERR（9 次）。Bei：相機完全正常（按鍵有反應）。
- 電腦端：fpshd 在跑（pid 47658），**ptpcamerad 也在跑（pid 47711）**，system_profiler 的 USB 清單看不到相機 → 判斷是 Mac 端連線被搶／斷開，不是相機或 probe 程式。
  fpshd 本身不處理 ptpcamerad（只有 ui_drive reboot／fastreboot／bootmeasure 會 release_ptp）。
- 我的錯：先說「是量測卡造成的」，沒證據；2026-11-28 晚同樣情形我照「可能凍結」處理，Bei 因此重開相機。
- 未做：P9 量測（沒讀到任何 ring）；還原 0.0.19test（卡上仍是 probe3）。
- 未知：為什麼 Bei 開 QS 後相機 USB 會重新列舉／斷開。
