# QS-Share 0.0.10test 上機 2026-11-26
- 部署：讀回 0.0.9test 帶設定建（89 B 差），寫入讀回相同，刪 0.0.9test。LOAD.LOG：QS-Share 0.0.10test @C51A80C0 0x0F、Sensor Lab 0.0.16test @C52C2C40、AFTAP 0.0.1test。
- 重開後（還沒開 QS）MV_QSMENU_QS1..8 = 20 17 21 22 39 46 26 25（原廠 UI id）→ 開機發佈時表仍未接手（qc_early 沒生效或發佈早於 entry）。
- SS3673（Bei 手按開 QS，什麼都沒調）：id = 53 49 50 51 52 54 26 55；原廠區 21 12 23 25 39 41 50 19 不變。
  沒有原廠內容（好），但我們的成員全空：FORMAT/DC/RES/FPS 只剩標題（原廠 Icon01 標題），沒有值；RECIPE/MB/s/QR 整格空白連標題都沒有。K 正常。
- SS3674（等 5 秒）：一樣空。
- SS3675（Bei 游標下移一格到 RECIPE）：格子還是空；選項列正常，灰/黃顏色正確（12b 1x2 12.6ms H1994 黃）。
- 狀態 S=0xC51EBC00：magic QRUN、result 0、phase 2 (READY)、n 7、offered 7（state-head.txt）。
- 計數（0.0.10，重開後開過 QS）：site_ours[6]=0 site_stock[6]=0（C04CB864 從未經過 veneer → 開機發佈早於 sup entry [驗]）、site_ours[0]=8 [1]=1、early_done=0 early_built=0 dropped=0、collected=1、tbl_from=3。
