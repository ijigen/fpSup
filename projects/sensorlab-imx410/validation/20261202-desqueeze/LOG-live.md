# 2026-12-02 上機：Sensor Lab 0.1.3test（DESQUEEZE）＋QS-Share 0.1.6test（第 7 格 K → DSQ）

- 讀回卡上：QS-Share 0.1.6test（= 12-01 部署那份 1a1bae5b）、Sensor Lab 0.1.2test 8a5d1ef1（≠ 12-01 部署：Bei 之後改過設定）→ backup/。
- 建置（qs-uic2 d242b660d）：Sensor Lab 0.1.3test 產品版（不是 --emu-no-lv）`--settings-from backup/…0.1.2test` → 8fa2e15f（sha256 前 16）。
  QS-Share：讀回檔只改紀錄第 7 格（原廠 K id 50 → DSQ，重算 FNV），Bei 12-02「可以」→ eccc97f4。前後格：FORMAT DC RES FPS RECIPE MBPS [50→DSQ] QR。
- deploy_v3 兩檔 OK；刪 0.1.2test；ui_drive reboot 12.0 s；ping 正常。
- LOAD.LOG：QS-Share 0.1.6test 0x0F、SensorLab 0.1.3test 0x38。
- 驗收由 Bei 手按、目視（截圖鍵會關 QS）。
- **Bei 12-02（手按）：「功能看起來是對的」**（DESQUEEZE 格、選項、子 QS、LCD 框）。細項（轉盤方向／階數、各形狀的框）Bei 沒逐條回報。子 QS 改值回來疊字仍在（已知）→ Bei：「請把ui錯誤修正吧」。
