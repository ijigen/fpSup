# 2026-12-03 上機：QS-Share 0.1.9test＋Sensor Lab 0.1.5test（ASPECT 改名＋自有標題圖）

- 讀回：QS-Share 0.1.8test 09c878f7（= 部署那份）、Sensor Lab 0.1.4test 463418c6（≠ 部署的 2862d903：Bei 改過設定）→ backup/。
- 建置（qs-uic2 9d91dc4b2，`--settings-from` 讀回檔）：QS-Share 0.1.9test ec6c2292、Sensor Lab 0.1.5test 7c7b1e17（產品版）。
- deploy_v3 兩檔 OK；刪 0.1.8test、0.1.4test；ui_drive reboot 12.4 s；ping 正常。
- LOAD.LOG：LUT 0.1.8test 0x15、QS-Share 0.1.9test 0x0F、SensorLab 0.1.5test 0x38、USB-Shell 3.4.0 0x11。
  卡上另有 `Desqueeze_v0.1.5.BIN`（狀態 13、沒載入，部署前就在；不是這個 session 放的）。
- 驗收：Bei 手按看自訂 QS 縮圖、QS 格 ASPECT 圖。結果（Bei 12-03）：「感覺這個版本大致上沒有問題，可以推了」——整體目視；縮圖、QS 格 ASPECT 圖、子 QS／底部列名稱沒有逐項回報。
- 之後：同一份原始碼併進 fpsup-merged（f158b2706），預設建置進合併頁快照 `inputs/v4-20261203`：與 qs-uic 的預設建置逐位元組相同；與這張卡上的只差設定紀錄（QS-Share 121 B 在 0x50ED8..0x51023、Sensor Lab 43 B 在 0x41200..0x4130F）。
