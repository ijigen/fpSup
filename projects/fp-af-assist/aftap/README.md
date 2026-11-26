# AFTAP 0.0.4test — AF 統計逐幀擷取

## 0.0.4test 改了什麼（相對 0.0.3test）
- **不再從相機端斷開 USB。** 拿掉 `ur_step`（0.0.2test／0.0.3test 兩次上機都要人手拔插）。
- 改成 `dp_step`：開發版 shell 的補丁在 RAM（`C0032808`=`E3A03B01` 且範本 `C0CF3780`=`02830507`）之後，照指標 `[C3078BB0+0x714]`→+0x20→+0x20→ EP 表 +0xC、companion 表 +0x10，找到 USB 初始化時抄到 heap 的描述元複本，只改 EP83 三個字：attr→bulk（`02830507`）、companion→burst 3（`00033006`）、bpi→0。寫完讀回。不呼叫 USB core 任何函式。
- 檢查：指標都要在 `C3000000..C4000000` 且對齊；介面字＝`01010603`；EP83＝原廠 `03830507`；companion＝原廠 `00003006/00000040`。任一不符就不寫（`dp_state`=5，`dp_why`=1..8）；已經是 bulk 的值記 `dp_state`=6；30 s 內沒看到開發版補丁記 3（發行版 shell，不動）。
- 主機開機後跑一次 `../host/usb_reenum.py`（port reset，不掉 VBUS）就拿到 EP83 Bulk/1024。這個做法 2026-11-27 手動上機成功（`../validation/20261127-host-reenum/LOG.md`）；由 sup 自動做還沒上機。
- state：`ur_*` 四格改成 `dp_state, dp_t0, dp_ep, dp_why`（位移不變），layout 4。


**⚠ 0.0.3test 的軟重連上機也失敗（2026-11-27，`../validation/20261127-aftap-v003/LOG.md`）：USB 斷了要人手拔插。不要部署 0.0.3test。**

**⚠ 0.0.2test 的自動重連上機失敗（2026-11-26，`../validation/20261126-aftap-v002/LOG.md`）：`usb off` 之後 `usb on` 沒有讓 USB 接回來，要人手拔插。不要部署 0.0.2test。**

上機紀錄：0.0.1test 第一步（count）`../validation/20261126-aftap-step1/`、第二步（push＋原廠 AF-S）`../validation/20261126-aftap-step2/`。0.0.2test／0.0.3test 上機失敗（見上面警告）。

## 0.0.3test 改了什麼（相對 0.0.2test）
- 重連不再送 shell 指令，改由 AFTAP 自己的 task 直接呼叫原廠函式：`C002C420(obj,1)`（停用）→ 1.5 s → `C002C420(obj,0)`（啟用）→ `C002C2A8(obj)`（重新選擇功能；插線時原廠由 UI 的 UsbDoConnect1 呼叫這支）。obj 用 `C002C268()` 取得。依據 `../notes/USB_SOFT_RECONNECT_RE_2026-11-26.md`（離線反組譯）。
- 前置檢查：類別 `C307841C`==2（PTP）、功能物件 `C307851C`==`C307AE88`（PTP）、停用值 `C3078428`==0、obj==`C30783D8`；任一不符就不做（`ur_state`=5，`ur_func`=是第幾項）。2026-11-26 15:5x 在實機唯讀讀過：四項都符合。
- 重新選擇 2 s 後，把功能物件記在 `ur_func`（成功應為 `C307AE88`）。layout 3。

## 0.0.2test 改了什麼（相對 0.0.1test）
- **開機後自己重連一次 USB**（`ur_step`，照 isp-lab `ix_ur_step`）：task 第一次執行後 3 s，若開發版 shell 的 USBFIX（`C0032808`=`E3A03B01`）在，送 `usb off`、700 ms 後 `usb on`，讓 EP83 以 bulk/1024 重新列舉。發行版 shell 30 s 內沒看到 USBFIX 就放棄、不重連。錄影中或有推送在飛時先等。依據：第二步時開發版補丁已經在 RAM，但 EP83 仍是 Interrupt/64，要 Bei 拔插線一次。**影響**：卡上有 AFTAP＋開發版 shell 時，每次開機約 3 s 後 USB 會斷 0.7 s；主機若已連上，daemon handle 會失效（`ui_drive.py reboot` 本來就會重起 daemon）。
- state：`pad[4]` 改成 `ur_state, ur_t0, ur_t, ur_spare`（其他位移不變），layout 1→2。
- 主機：`aftap_rx.py af OUT`：先開始收，再用 LISTEN83 觸發行送 `key S1ON`，收完補兩次 `S1OFF`。AF-S 鎖定後原廠不再評估，所以 idle 結束就是這次 AF 結束。每筆加 `stale`：收之前就已經在環裡的舊資料（第一個缺號之前、最多 48 筆）。

規劃：[AFTAP_PLAN_2026-11-26](../notes/AFTAP_PLAN_2026-11-26.md)。loader v4 sup，sup_id `AFTP`，檔名 `AFTAP_v0.0.4test.BIN`（版本在 `fpSup/loader-v4/names_v4.py` 與 `VERSION`）。

## hook 接點（兩處，都在原廠 AF 評估 `C023E9D0` 裡）

| 點 | 位址 | 原字 | 原指令 | 做什麼 |
|---|---|---|---|---|
| S | `C023E75C` | `EBFFFE8F` | `bl C023E1A0`（在 `C023E6F8`） | 原廠剛從 DRAM 複製完 slot 0/1/5；我們讀同一張描述子表（`C340474C`，原廠剛重建）、複製同一批緩衝 |
| P | `C023EB74` | `EB00002B` | `bl C023EC28`（在 `C023E9D0`） | H[51]/L[51]、aggregate 已發佈；補上這些、鏡位、e9d0 的參數與呼叫者，提交記錄 |

**為什麼不是 `C022C858`**：`C022C858` 只是 `C023E9D0` 的 11 個呼叫點之一（AfContinuousObserver::v1）。`C023E6F8` 只有 `C023E9D0` 呼叫、`C023E1A0` 只有 `C023E6F8` 呼叫，所以 S、P 兩點涵蓋全部 11 個呼叫者，且每次評估在同一個 task 內固定是「S 再 P」。記錄裡的 `caller`（e9d0 的返回位址，`C022C85C` = 連續觀測）分得出是哪一條路。S、P 用堆疊指標配對（S 的 SP = P 的 SP − 0xD48，由 prologue 算出、建置時核對）。

**安裝與還原**：兩處都 `svc->claim(…, SL_EXCL)`，原字交給 loader journal，關機由 loader 寫回；sup 不自己註冊關機回呼。site 改成 `bl` 到 cave 裡 8 B 的 `ldr pc,[pc,#-4]` veneer，再進 sup 區塊裡的 ARM stub。stub 先用**原本的** r0–r3、SP、堆疊參數呼叫原廠函式，回來後保留原廠的 r0/r1、在同一 SP 呼叫我們的 C，再跳回 site+4。建置會檢查：兩個原字、e9d0/e6f8 的 prologue 與 `str r5,[sp,#0x510]`／`strb r6,[sp,#0x515]`、continuation 在下一個呼叫前不讀 r2/r3/ip。

## 等級（state +8，主機寫；其他值一律當 off）

| 值 | 名稱 | hook 做的事 | task 做的事 |
|---|---|---|---|
| 0 | off | 只呼叫原廠 | 無 |
| 1 | count | `hits_s`/`hits_p` 加一（**開機預設**） | 無；不配置環 |
| 2 | record | 寫環（不推） | 配置環（class 0，預設 32 格 × 4 KiB = 128 KiB） |
| 3 | push | 寫環 | 經 EP83 推（mode 0，忙就等下一輪） |

錄影中（`C30338D0` ≠ 0）：hook 不寫環（`rec_skip`），task 停推並在安全時釋放環。等級降回 0/1 也釋放；釋放前等 hook 標記清除、DMA 做完。配置失敗 → 自己把等級改回 count。重入 → `overlaps` 鎖住，之後只計數。

## 記錄（4096 B，`aftap.h` 的 `R_*`）與推送

一筆 = 一次 `C023E9D0`：序號（= hits_p）、S/P 時間戳、複製耗時、旗標（SLOTS 配對成功／PUBLISHED param3≠1／各 slot 有指標／UNPAIRED）、caller、model、param2/3、三個 slot 的指標與 kind、drops、rec_skip、route、g_afpos、aggregate×4、`C32915A8`、chosen area、mposm 索引＋`mposm[idx-7..idx]`、鏡頭命令 6 字（第二階段，現為 0）、slot0/1/5 各 0x400（slot 5 kind 0 = u16[256]，只複製 0x200，同原廠）、H[51]、L[51]、commit／~commit。magic 最後寫、head 最後前進。

推送：FPP1 source 6、fmt 7，一張 = 連續 1–16 筆，`w` = 筆數、`stride` = 4096、`frame_no` = 第一筆序號、`aux0` = drops、`aux1` = hits_p。引擎是 isp-lab 的 `ix_push.c` 原檔編進來（`aftap.h` 頂替 `ix_wr.h` 的那一小部分，測試比對兩者一致）。

主機：`aftap_rx.py listen OUT`（fpshd 3.3.0 `LISTEN83`，不送其他指令）或 `aftap_rx.py parse stream.raw OUT` → `records.bin`、`records.jsonl`、`images.jsonl`。

## 建置與測試

```sh
python3 -B build.py                 # dist/AFTAP_v0.0.2test.BIN + build.json（state 位移）
python3 -B build_card.py OUT        # 要加到現在那張卡的檔 + MANIFEST.json（不碰卡）
python3 -B -m unittest test_aftap test_aftap_rx test_build_card
python3 -B test_aftap.py --mutate ; python3 -B test_aftap_rx.py --mutate
```

## 沒測什麼

- 全部是 unicorn／主機測試；**沒上機**。原廠 `C023E1A0`／`C023EC28` 是替身，真的 AF 引擎、快取、IRQ、時序都沒模擬。
- S 讀的是原廠第三次重建後的表；若 slot 0/1 的指標在三次重建之間會換（雙緩衝），我們的 slot 0/1 可能不是原廠那次讀的。未知。
- 複製的 3 KiB 是非快取讀、記錄是非快取寫：每幀成本只在模擬裡「有記」（`copy_us`），沒量過。
- 錄影旗標只看 `C30338D0`；CINE／STILL 沒分，STILL 也會記。錄影中行為、回放中、HDMI、休眠都沒測。
- 主機沒在聽時，第一張推送會一直掛著（HWO），之後環滿、記 drops（上機已確認：下一次開始收時，前 32 筆是舊的，主機標成 `stale`）；這時錄影開始，環（128 KiB class 0）要等那張送完才放。沒在相機上看過。
- EP83 要開發版 shell 且相機在 shell 載入後才列舉；0.0.2test 的自動重連只在 unicorn 測過（`ReconnectTests`），沒上機。
- `build_card.py` 只依最後一次 LOAD.LOG 清單算檔數；卡上實際檔案、USB-Shell 是哪個 build（開發版與發行版同檔名 3.4.0）都沒讀。

## 上機第一步（只 count，不推；0.0.1test 時寫的，已做完）

1. 用 `build_card.py` 的輸出：先刪卡上舊的 `AFTAP_*`（若有），加 `AFTAP_v0.0.1test.BIN`；USB-Shell 先比 sha256，是開發版才不動。AutoRun、LOADER 不動。
2. 冷開機。讀 LOAD.LOG：`0A <block> 00000002 AFTAP_v0.0.1test.BIN`（2 = 兩個 claim）。state = block + 4160（`dist/build.json` 的 `state_at`）。
3. CINE 待機、不錄影：`mem get <state>,,12` 兩次、相隔幾秒。看 `magic`=`AFTP`、`level`=1、`hits_s`(+16)、`hits_p`(+20) 有在漲且兩者相等、`overlaps`(+32)=0。半按前後各讀一次。
4. 風險：hook 一旦有錯，是在原廠 AF task 裡出錯（相機可能凍結，要 Bei 拔電池）；count 等級每次只多一次函式呼叫與兩個比較。讀數字的 `mem get` 本身是 USB 指令，錄影／回放中不讀。
