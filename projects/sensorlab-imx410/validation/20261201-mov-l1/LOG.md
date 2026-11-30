# Sensor Lab 0.1.1test MOV L1（2026-12-01，sigmafp-re-a5）— 未完成，Bei 借走相機

- 部署：SL 0.1.1test eb607e85（--settings-from 卡上 0.1.0test 記錄）、QS-Share 0.1.4test 0bcb0e95（Bei 0.0.19probe3 記錄）；整檔讀回 OK；刪 SL 0.1.0test、QS-Share 0.1.2test；ui_drive reboot 11.9 s。
- LOAD-after：SL 0x3D claims（0.1.0：0x38，+5 = 新 hook），QS-Share 0x0F；RES-Custom 狀態 13 與之前相同。
- DNG 基準：LV pid 5。
- 第一次 Bei 切 MOV：MOV 灰。原因（sq_test 18）：DC = OG 6048×4040、RES 2016×1346 非 16:9 → MOV 閘門擋（UI 沒說原因，待改）。
- Bei 改 DC HD → FORMAT 小字 "recipe"。sq_test 17：mov 1、mode 231、pid 75、mov_sby 7044、mov_sby_stock 30、mov_picks 0。
  當時畫面 QS_CINE（QS 還開著），LV_MGR+8 pid = 5（尚未看到我們的待機 pid 76/77；QS 關閉後的 LV 未量）。
- 最後一個動作：`fpsh mem get 0xC375D848,,4`（第二支讀 script 的第一個 mem get）→ 無回應；ping ERR（LIBUSB_ERROR_TIMEOUT）。
  Mac 端：USB 清單有 SIGMA fp；ptpcamerad pid 81991 在跑（reboot 時殺掉的是 81924 → 已重生）；fpshd 81935 在跑。
  判斷：先懷疑 Mac 端 ptpcamerad 搶介面（未證實）；沒做任何恢復。
- Bei 要借相機（2026-12-01），停手。

## Bei 實測（2026-12-01）
- Bei：「經過我的測試 錄製直接凍結」——MOV + 配方（DC HD、RES FHD、12B 3×3、29.97，FORMAT 小字 recipe）按錄影即凍結。
- 已知的錄影前狀態（我最後一次讀到、QS 還開著時）：mov 1、mov_sby 7044、mov_picks 0、LV_MGR+8 pid 5。
- 細節（按錄影前畫面、何時凍結、是否已拔電池）待 Bei 回答。
- 結論：0.1.1test 的 MOV 錄影路徑在相機上會凍結。修好前 MOV+配方 不可再錄。

## 退回（Bei：「mov 這麼難做就先不要做 退回沒有 mov 的版本」）
- ping ERR 的原因：Mac 端 ptpcamerad 81991 佔住介面（daemon_restart_log.ptp_claimant）；釋放＋重啟 fpshd 一次 → pong。相機本身沒凍結（Bei 拔電池重開後）。
- 程式：qs-uic2 `cc9558baa` revert 32d6a61aa；重建的 Sensor Lab 與 0.0.19test 逐位元組相同（c226023e）。0.1.0test／0.1.1test 號碼作廢。
- 卡：讀回 0.1.1test（fa91d9fb，Bei 最新記錄）→ 0.0.19test `--settings-from` → 489237e4；寫入讀回 OK；刪 0.1.1test；ui_drive reboot 11.7 s。
- LOAD.LOG：SensorLab 0.0.19test 0x38 claims、QS-Share 0.1.4test 0x0F；畫面 LV_CINE_MEDIUM，ping 正常。
- 沒測：退回後的 QS 畫面（沒開 QS）、錄影。卡上 QS-Share 仍是 0.1.4test（Bei 沒要求退）。
