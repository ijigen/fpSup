# 模擬器 ↔ 相機 校正表（每列都要有兩邊的證據）

| # | 項目 | 相機 | 模擬器 | 結論 |
|---|---|---|---|---|
| C0 | 卡載入 | LOAD.LOG 各 sup 載入 | `cards/v019` LOAD.LOG：QS-Share 0x0F、Sensor Lab 0x37、SUPMGR、USB-Shell，BIN 未改 | 一致 |
| C1 | 引擎規則 R5／R6／R21／R22（probe 0.0.15probe1，同一 BIN） | `qs-probe-engine/validation/20261128-probe1/ring-step2.txt` | `calib/probe1-emu-ring.txt`：每次換到我們的格 31→21,22,24→23；mask-0（25）0 次；原廠格 id 50 只有 31→23；MV ids [53,49,50,51][52,54,26,55] 與相機相同 | **一致**（2026-11-30） |
| C2 | QS 8 格畫法 | SS3704（0.0.19test） | shots/v019-qs.png | 一致（數值因設定不同） |
| C3 | 開機直進 CINE 時待機畫面顯示原廠幀率 | AGENT_BRIEF「Boot state」SS3588 | shots/v019-lv.png | 一致 |
| C5 | MB/s 底部列版面 | SS3710 UHS-II 118%/57%、A0 B0 | baselines/qs_walk/t6-mbps.png UHS-II 91%/42%、A0 B0 | 一致（百分比因設定） |
| C4 | 主 QS FPS 按 AEL = 原地微調 | 規格 0.0.2test | shots/sub-walk.png | 一致 |

## 模擬器限制（已知，不在模擬器驗收）
- 設定區空（EmuFP 不附原廠基準）→ 原廠 QS 格位未初始化（3 格 MODE P、數值疊字）。
- 錄影、ISP、影格時序（33 ms）為作者自訂近似。
- QMP 按鍵沒有轉盤、S1、S2。
