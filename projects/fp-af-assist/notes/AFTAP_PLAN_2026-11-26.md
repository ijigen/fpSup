# AFTAP：對焦事件＋簡化 Bayer 經 EP83 推回主機（規劃，2026-11-26）

目的：替 LUMIX 0xCC00 疑似 DFD 表（`research/lens/notes/LUMIX_RAW_1000_1FFF_2026-11-26.md`）與之後所有 DFD／AF 研究，提供**逐幀、對齊的**對焦資料，主機不輪詢、不 read_mem。

## 要錄什麼（每個 AF 評估幀一筆）
| 欄位 | 來源 | 依據 |
|---|---|---|
| H[51]、L[51] | 原廠發佈 `C023E9D0` 寫進 `0xC32985E8`／`0xC32986B4` 的那一刻；hook 點 `C022C858`（AfContinuousObserver::v1 內 `bl C023E9D0`） | fpAF 0.2 實作同一點（`RUARI_FPAF_V02_INTEGRATION_REVIEW_2026-11-07.md`、10-29 摘要） |
| 鏡位 mposm、g_afpos、peak now/max/min | `0xC3291958`、`0xC32914E0`、`0xC32915C4/C8/CC` | `AF_LIVE_STATE_MAP.md`、`DFD_VIA_AF_STATS.md` |
| 鏡頭命令（目標、送出、完成） | CmdFocus `0xC0356328` 進出 | 本日反組譯的命令表（命令 7＝對焦） |
| 曝光／增益、AF 階段 | 待從 `AF_STREAM_HOOK_CATALOG_2026-09-27.md` 選 | 舊 hook catalog |
| 時間戳 | 每筆一個 tick | 同上平台計畫 |

## ★ 原廠 AF 專用通道（主要資料，Bei 11-26 指定）
- SIG AF 統計引擎 `0x30050000` 在 debayer 前接 raw 流、挑 Bayer 綠（GAFPICK／GAF_ID），過 HIGH／LOW IIR 高通，逐列累加後寫進 DRAM 三個 source-plane 緩衝（slot 0／1／5，各 256×u32＝1 KiB：HIGH、LOW、第三統計）。描述子表 `0xC340474C`，每 slot 0x10 B，指標在 +0xC（`DFD_VIA_AF_STATS.md` §2）。
- 原廠每個 AF 評估幀由 `FUN_c023e1a0` 讀這三塊（`memcpy` 0x400 進堆疊，再沿 ROI 累加成 H/L）。**hook 這支函式就能在原廠讀的同一刻拿到逐列頻帶能量**，每幀 3 KiB。
- 這條通道輸出的是**逐列、濾波後的能量，不是像素**。引擎輸入的 Bayer 綠像素沒看到寫進 DRAM 的路徑（未證實；要像素得另查引擎有沒有直通／除錯輸出）。
- 第一版：每幀推 slot 0/1/5 原始 3 KiB ＋ 下表的 H/L、鏡位。

## 簡化 Bayer（第二版，選配，每 N 幀一次）
- 來源：**BUFA1（RWZM 輸出）**，待機時在 DRAM 固定一格，8-bit Bayer 2016×1344（`isp-lab/validation/20261024-bufa1-01`）。
- 做法：只複製 AF ROI 周圍一塊（例 256×256 = 64 KiB），跟同一幀的 H/L 放同一筆推出去。
- 已知問題：待機這格不輪替，讀取可能撕裂；8-bit 由 12-bit 怎麼來的未知。全幀 2.7 MB／幀要 CPU 複製，受 `cpu-pixel-pass-too-slow` 的頻寬限制，先不做。
- 不做：真正全解析 Bayer（待機時不在 DRAM，`bayer-not-in-dram-liveview`）。

## 傳輸
- 沿用 isp-lab 的 `ix_push.c`（FPP1 over EP83，10-26 上機 LV 8/8 張、88.5 MB CRC 全對），主機 fpshd 3.3.0 `LISTEN83`。
- 需要開發版 shell（`patches.py PUSH`，`isp-lab/cards/build_devshell.py`）；發行版沒有。
- 卡：Bei 11-26 定「加進現在這張卡」（Sensor Lab 0.0.16test＋QS-Share 0.0.7test 那張）。部署時刪舊版、BIN 數 ≤ 32（`loader-v4-32-file-limit`）。
- 鏡頭驅動：Bei 11-26 定用原廠驅動入口。
- hook 只寫環；推送在 sup 自己的 task 做，原廠 AF 不等 USB。錄影中不推（第一版只做待機）。

## 鏡頭驅動（密集掃焦用）
- 原廠驅動入口 `focus_drive_gated 0xC04EF7D0`（`0x2001`＝受理不是完成）；完成要看命令完成事件，不是時間到。
- `fp_af_assist.py` 目前 `HARDWARE_MOTION_VERIFIED = False`。先離線審停止路徑（Ruari 審查已有「停止已受理但馬達仍忙就放控制權」的反例），再上機做一次小範圍移動。

## 階段
1. 離線：sup 骨架（loader v4）、hook＋環＋推送；unicorn 跑真 hook 位元組；突變測試。
2. 上機 A：只 count（hook 計數遞增），不推。
3. 上機 B：推 H/L＋鏡位，原廠半按 AF 一次，主機收完整序列。
4. 上機 C：加 BUFA1 ROI。
5. 上機 D：自驅掃焦（另審）。

## 沒涵蓋
- 錄影中的行為；AAT／face 資料；多 ROI 的 ROI 幾何對照；BUFA1 與 H/L 的時間對齊精度（要量）。
