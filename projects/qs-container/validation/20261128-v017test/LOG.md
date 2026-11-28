# QS-Share 0.0.17test 上機 2026-11-28（失敗，已退回 0.0.15test）
- 部署：讀回 0.0.15test 帶設定建（115 B 差），寫入讀回相同，刪 0.0.15；LOAD.LOG 0.0.17test @C51B1C00。
- SS3687：RECIPE 底下那排與 SS3683 相同（7 項、128 間距、120 框）。
- SS3688：RECIPE 轉撥盤兩格，框跟著、整排捲動正常。
- SS3689：FPS 格底下那排空白，只剩空框（x≈452）。gui geti：QSC_FW 2、QSC_FK 7、QSC_FB 12、QSC_Arw 1、QS_QSMode 50。
- Bei：RES 也會不見；RECIPE 有時也會。
- 推測原因（未實測）：換格子時原廠 Footer 群組把 10 格全收起；我們只靠 QSC_FK/FW/FB 的變化事件打開；同一 cycle 內 7→99→7 被合併成沒變 → 不觸發。
- 退回：卡上 0.0.17test 讀回與部署時相同（0 B 差）→ 放回 validation/20261127-v015test 的讀回 0.0.15test（sha ebba0967…），讀回相同，刪 0.0.17test，重開，LOAD.LOG 0.0.15test @C51B1C00。
- 教訓（Bei 11-28）：測試用的是我們自己猜的 GUI 規則模型，猜錯測試抓不到 → 先實測引擎規則再寫程式；新功能照抄原廠最像的功能。
