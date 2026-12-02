# 2026-12-02 上機：QS-Share 0.1.8test（子 QS 改值回來疊字修法，R31）

- 讀回卡上 QS-Share 0.1.6test = eccc97f4（= 上一輪部署、第 7 格 DSQ，Bei 沒再改）→ backup/。
- 建置（qs-uic2 23c467326）：`build_qsct.py --out out-018 --settings-from live/card/…0.1.6test`（同一份 eccc97f4）→ 09c878f7，330472 B。
- deploy_v3 OK；刪 0.1.6test；ui_drive reboot 12.3 s；ping 正常。
- LOAD.LOG：LUT 0.1.8test 0x15（sigmafp-re-24 的，保留）、QS-Share 0.1.8test 0x0F、SensorLab 0.1.3test 0x38。
- 驗收：Bei 手按（子 QS 改值 → AEL 回來；轉盤改 FPS／DC 看小字）。結果見 12-03 段（和 0.1.4test 一起看）。

## 12-03：Sensor Lab 0.1.4test（DESQUEEZE 子 QS 前後轉盤都 ±1，Bei 12-03）
- 一開始 ping ERR（claim iface 0 ACCESS）。查 Mac 端：fpshd 從 12-02 14:11 起沒換，ptpcamerad 拿著介面。
  `ptp_claimant()` 說沒人搶：舊判斷是「clients 裡有 fpshd 就算 fpshd 的」，實際 ptpcamerad 先開、重生的 fpshd 排在後面。
  → `fpSup/fp_usb_shell/daemon_restart_log.py` 改成「最舊的 client（registry id 最小）才是持有者」（本機工具，不在 git；備份在 scratchpad）。
  Bei 手動重開相機；kill 那個 ptpcamerad 後 ping 通。
- 讀回 Sensor Lab 0.1.3test = 334da703（Bei 改過設定，≠ 部署的 8fa2e15f）→ backup/。
- 建置（qs-uic2 806cd7f90）：`build_slqs.py --out out-live014 --settings-from backup/…0.1.3test` → 2862d903，267044 B（產品版）。
- deploy_v3 OK；刪 0.1.3test；ui_drive reboot 14.1 s；ping 正常。
- LOAD.LOG：LUT 0.1.8test 0x15、QS-Share 0.1.8test 0x0F、SensorLab 0.1.4test 0x38、USB-Shell 3.4.0 0x11。
- **Bei 12-03（手按，0.1.8test＋0.1.4test）：「看起來沒什麼問題」**。Bei 沒逐條回報（子 QS 改值回來、FPS／DC 小字、DSQ ±1 各自的結果）。
