# QS-Share 0.0.12test 上機 2026-11-27
- 部署：讀回 0.0.11test 帶設定建（89 B 差），寫入讀回相同，刪 0.0.11test；LOAD.LOG QS-Share 0.0.12test @C51A80C0 0x0F、Sensor Lab 0.0.16test @C52C2F80。
- 重開後不換畫面：MV_QSMENU_QS1..8 = 20 17 21 22 39 46 26 25（原廠，預期的限制）。
- USB MENU、MENU 回 LV_CINE_MEDIUM 後：= 20 17 21 22 52 54 26 55，emit_sets = 1。**前四格仍是原廠 FORMAT/DC/RES/FPS 的 UI id**（第 5、6、8 格已換成我們的）——不符合報告的預期。
- SS3677（Bei 手按開 QS）：id = 53 49 50 51 52 54 26 55；原廠區 21 12 23 25 39 41 50 19 不變。
  8 格全對；RECIPE 不再暗（白）；小字灰、警告黃（RES、RECIPE）。
- 沒測：子 QS 回原廠格的灰、編輯頁、錄影中、HDMI、觸控、fp L。
