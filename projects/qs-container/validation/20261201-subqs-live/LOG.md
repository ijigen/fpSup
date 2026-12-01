# 2026-12-01 上機：QS-Share 0.1.6test + Sensor Lab 0.1.2test（子 QS 回來 K 空白、QR 殘留）

- 讀回卡上：QS-Share 0.1.4test 0bcb0e95（與部署時同）、Sensor Lab 0.0.19test ad7e0000（≠ 部署時 489237e4：Bei 之後改過設定）→ backup/。
- 建置（qs-uic2 48ecb4f32，`--settings-from` 讀回檔）：QS-Share 0.1.6test 94da5a57（= 模擬器卡 bei-v116 同一份）、Sensor Lab 0.1.2test 5fccefd0（產品，不是 --emu-no-lv）。
- deploy_v3 寫入讀回 OK；刪 0.0.19test、0.1.4test；ui_drive reboot 12.6 s；ping 正常。
- LOAD.LOG：QS-Share 0.1.6test 0x0F claims、SensorLab 0.1.2test 0x38，舊版沒載入。
- 截圖鍵會關掉 QS，主機截不到 QS 畫面 → 子 QS 驗收由 Bei 手按、目視。
