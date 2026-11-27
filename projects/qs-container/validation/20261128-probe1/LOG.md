# QS-Share 0.0.15probe1（引擎規則量測）上機 2026-11-28
- 部署：讀回 0.0.15test 帶設定建（115 B 差），寫入讀回相同，刪 0.0.15test；LOAD.LOG probe1 @C51B1C00；ring 起始 0 筆。
- 步驟 2（Bei 手按 QS、換格子，實際換了約 30 次）：ring-step2.txt（180 筆，留最後 64）。
- 步驟 3（RECIPE 轉撥盤）：ring-step3.txt（198 筆）；P1 press 30..33 全部 0 個 code 20。
- 沒做：步驟 4 重複（步驟 2 已重複多次且結果一致）、步驟 5 關 QS 後讀。
- 還原：第一次 putfile 失敗（cave.CaveError: LOAD_DONE_US reads zero），但腳本用 `| tail` 吃掉了錯誤碼、照樣刪 probe1 並重開 → 卡上一度沒有 QS-Share（重開後 ping 正常、Sensor Lab 0.0.19test 載入）。
  重開後 putfile 正常；放回 0.0.15test（sha ebba0967…，讀回相同），再重開，LOAD.LOG QS-Share 0.0.15test @C51B1C00。
  教訓：部署鏈要 `set -o pipefail`，或每步單獨確認，刪舊版前必須先確認新檔讀回相同。
  未解：probe 階段後 LOAD_DONE_US 讀 0 的原因（重開前一刻）。
