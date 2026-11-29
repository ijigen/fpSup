# EmuFP 試用紀錄（2026-11-30）

外部專案 `projects/emufp`（github AIRE-droid/EmuFP @9b4ab50，GPL；QEMU 10.2.0 + emufp-fp 機器，跑未改的 5.02 韌體）。
我們的工具在這裡：`emu_drive.py`（QMP：按鍵、截圖、`x` 讀記憶體）、`cards/`、`shots/`。不碰相機。

## 安裝（已做）
- `brew install python@3.11`；venv `~/.venvs/emufp`；`extract_firmware.py ../../firmware/FP__V502.bin`（主區段 sha aaa5208a… = 我們的 out/seg0）。
- QEMU 原始碼 `projects/emufp/.qemu-src/`，`build_qemu.py --configure` 約 10 分鐘，產物 `boot-lab/firmware-ui/qemu-build/qemu-system-arm`。

## 開機
    cd projects/emufp
    ~/.venvs/emufp/bin/python launch.py --headless --keep-running --mode CINE --no-usb \
        --sd-folder ../emufp-lab/cards/v019 --no-mic --label v019-cine --seconds 60
    python3 ../emufp-lab/emu_drive.py boot-lab/runs/v019-cine-cortex-a7 keys QS RIGHT:2
    python3 ../emufp-lab/emu_drive.py boot-lab/runs/v019-cine-cortex-a7 shot ../emufp-lab/shots/x.png
    ~/.venvs/emufp/bin/python boot-lab/firmware-ui/session.py boot-lab/runs/v019-cine-cortex-a7 --stop   # SD 寫回同步
開到待機約 30 秒。

## 結果
1. 原廠（無卡）：CINE 待機、QS、方向鍵都正常（shots/stock-cine-*.png）。設定區空（作者沒釋出原廠基準），
   原廠 QS 8 格是 ISO／測光／？／WB／MODE×3／色調，兩格的數值疊字 —— 未初始化的格位，與相機不同。
2. 卡 `cards/v019`（build_v4 --card + QS-Share 0.0.19test sha 3d6bcad2 = 上機那份 + Sensor Lab 0.0.19test 預設建置 c226023e）：
   - **loader 完整跑完**：LOAD.LOG 有 QS-Share 0x0F claims、Sensor Lab 0x37、SUPMGR、USB-Shell；BIN 沒被改。
   - **QS 8 格與相機 SS3704 同一套畫法**（FORMAT／DC／RES／FPS／RECIPE／MB/s／K／QR），數值不同只因設定不同。
   - DC／RES／FPS／RECIPE 的底部選項列都出現（0.0.19 的 H1 設計）。
   - 待機開機直接進 CINE 顯示原廠幀率 —— 與相機已知行為一致（AGENT_BRIEF「Boot state」）。
3. 與相機不同、待查（可能是模擬器，也可能是真 bug、相機上沒走過的路）：
   - 第一次開 QS 停在 FORMAT 時，底部是原廠 ISO 列，不是我們的 8bit/10bit/12bit/MOV（相機 SS3704 是我們的）。
   - K 格的底部只有「AWB」、QR 格底部是「———」（相機 SS3709 K 是原廠 ◀6500K▶）。
   - MB/s 底部「UHS-II 91%/42%」。

## 沒測
錄影（模擬器自己說沒完成）、子 QS（AEL）、轉盤、MENU、暖重開、STILL、設定存檔；模擬器時序與相機的差異（GUI cycle、0x400 文字區）。
4. QS 停 FPS 按 AEL：進入原地微調（59.94 → 59.940，◀▶），與規格（0.0.2test 起「主 QS FPS AEL = 原地微調」）一致；
   之後按 MENU 是離開 QS 進主選單（shots/sub-walk.png）。SS3717 的子 QS 是從選單 CUSTOM 進的，這次沒走到，下次照那條路走。
