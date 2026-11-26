# 寬範圍 AF 曲線：先把鏡頭移到遠端，再讓原廠 AF-S 掃回來（2026-11-27，離線）

Bei 選「sup 自己驅動」。審查後的做法：不自己逐步掃，只做**一次**移動到遠端，然後原廠 AF-S 從那裡掃回焦點，結束後 `host/af_history.py` 讀原廠歷史（H[k]/L[k]↔mposm[k]，k=0..n−d）。

## 移動入口
- 原廠 shell `lens setfpos N`（handler `C03F68E0`，ARM 核對）：`C035FFC0(N,0,0)` → `C035FF08`（等完成，15000 韌體單位，逾時走 assert）→ `C035FD48()==N` 印 OK。r1=r2=0 就是 `CONTROL_AUDIT.md` 審過的路線（自動方向、無背隙模式）。
- **handler 沒有範圍檢查，沒參數時目標是 1000**（遠在鏡頭範圍外）→ 工具永遠帶參數、自己用鏡頭的 cnvfpos/getfedge 算範圍、留 margin。
- 9/16 已有實機：20 脈衝位移、完成旗標、RAM 還原（`notes/VALIDATION_2026-09-16.md`）；那次是 callfn 直接呼叫，不是這個 shell 指令。
- 不是停止路徑：shell 卡在 `C035FF08` 就照凍結規則停手回報。abort 鏈 `C035FEE8` 不用。

## 工具 `host/lens_move.py`
ping → 不在錄影／快門閘 `C3033A6C`=0／StillExposing、Saving=0 → getfpos、範圍 → |Δ|≤`--max-delta`（預設 100）→ 一次 `lens setfpos` → 再讀 getfpos。不重試。

## 上機順序（待 Bei 同意）
1. 小步：目前位置 ±100，看回覆 OK、getfpos 相符、時間。
2. 分段移到近端附近（例如每段 ≤1000 脈衝，到 cnvfpos(300)−200），每段都要 OK。
3. S1 AF-S（`aftap_rx.py af`）→ `af_history.py`。
4. 同樣到無限遠端附近再一次。

## 沒做
- 離線沒跑 unicorn（指令是原廠 shell，主機工具只組字串）；沒測其他鏡頭；`C035FF08` 的最壞時間沒量。
