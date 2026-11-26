# QS-Share 0.0.13test + Sensor Lab 0.0.18test 上機 2026-11-27
- 部署：讀回 QS-Share 0.0.12test、Sensor Lab 0.0.16test 帶設定建（89 B／40 B 差），寫入讀回相同，刪舊版；
  LOAD.LOG QS-Share 0.0.13test @C51A80C0 0x0F、Sensor Lab 0.0.18test @C52C3040。
- 重開後 USB MENU、MENU 回 LV_CINE_MEDIUM：MV_QSMENU_QS1..8 = 53 49 50 51 52 54 26 55（前四格已是我們的；0.0.12 是 20 17 21 22）。
- SS3678（Bei 手按開 QS）：8 格全對，**QR 格畫出 QR 碼**（0.0.8–0.0.12 不畫）；api_slots = 48（Sensor Lab 經 API 10 讀表）；原廠區 21 12 23 25 39 41 50 19 不變。
- 沒測：QR 碼內容沒解碼核對（主機沒有解碼工具）；AEL 開讀 QR 頁；Sensor Lab 0.0.17 的文字暫存區改動（含在 0.0.18）沒專門測；
  子 QS 回原廠格的灰、編輯頁、錄影中、HDMI、觸控、fp L。
- Sensor Lab 單元測試：test_slqs.Preview.test_00／test_12 失敗——網頁規格是「12b 3x3」，QS-Share 0.0.9 起大值顯示成「12B 3×3」（Bei 11-26 定的大寫）；
  0.0.9 起就會失敗，不是 0.0.18 的改動造成；規格要不要跟著改待 Bei。
