# 2026-12-19 — OG2K + Lossless 長錄自己停：原廠格數上限（vcnt）

Bei 回報 2K open gate lossless 錄到一半中斷。相機接上後只讀（沒重開、沒錄影）：

- `rec log-out`（rec-log-A001_004.txt，回覆在 16 KB 截斷，只有前 53 秒的批次列）：
  `file-size=4075008`，`req_cnt=6792, fin_cnt=6792, vcnt/6792/6792, raw1`，sdb 全程 82–87，卡 119 GB 剩 14%。
- `card_status.py`（Lossless 0.3.15test）：2016×1320 12-bit，arrivals 6791、compressed 6791、faults 0、stalls 0、refused 0。
- 停錄字串 `vcnt` = frames_done 到了 frame_cap（HSW_240FPS_MODE12.md §53.1）；
  frame_cap = min(剩餘空間 ÷ 每格大小, 7200 × fps)（同檔 §54），每格大小用的是未壓縮的 4,075,008 B。
  6792 × 4,075,008 = 27.7 GB ≈ 開錄時的剩餘空間；停錄後卡還剩約 16.7 GB。

結論：這一段（A001_004，29.97p，3 分 46 秒）是原廠照「未壓縮大小」算的可錄格數用完而停，不是寫卡跟不上，也不是 Lossless 出錯。

沒測／沒證實：Bei 說的那段 6 分多鐘（紀錄只留最後一段）；開錄時的實際剩餘空間沒有直接讀到（由 6792 × 檔案大小反推）；
把上限改掉之後卡真的寫滿時的行為（預期 vmed 乾淨停止）沒上機驗。

## 預測實驗（同日 04:03，A001_005）

開錄前螢幕剩餘時間 0h02m（free 14%）。預測：不按停，2～3 分鐘內自己停、原因是到上限、卡還有空間。
開錄一次 MOV 脈衝，225 秒內零 USB，之後 `is_recording -> 0`（沒送停止）。

- `rec log-out`（rec-log-A001_005.txt）：`req_cnt=4449, fin_cnt=4449, cnt/4449/4449, raw3`，停錄後 free=9%。
  4449 格 ÷ 29.97 = 148.4 秒。前 257 批（16 KB 截斷）sdb 最低 82、單批寫入最長 81 ms。
- per_frame（§46.4 公式，128 KiB 叢集＋音訊）= 4,200,838 B；4449 × per_frame = 17.4 GB ≈ 開錄時剩餘（14% ≈ 16.7 GB，百分比取整）。
  實際每格只用掉約 1.44 MB（(14%−9%) × 卡容量 ÷ 4449，粗估）。
- Lossless：arrivals 4447、compressed 4446、refused 1、stalls 1、faults 0（那 1 格 stall 沒追）。

預測成立。字串這次是 `cnt`、上一段是 `vcnt`，兩個都是 frame_cap <= frames_done 的分支。
沒測：未開 Lossless 的對照段（卡空間不夠再錄一段寫滿）；Bei 原本 6 分多鐘那段；那 1 格 stall 的原因。

## 修法 0.3.16test（同日，離線通過、上機卡在重開）

做法（card.c `room`、card.S dir_shim／room_shim，兩個新掛點）：
- `C0378B1C`（bl C03A4D00，建片段資料夾）：被接受的 Lossless 段，資料夾預配置格數放大到 8 倍，不超過原廠自己的上限（用原廠 C03A48E8 對「空間無限」算出來）。`ctx+0x9C` 的 frame_cap 當下不動。
- `C0374A38`（bl C03A4660，每格從原廠空間帳本 0xC359BE2C 扣未壓縮大小）：扣之前，把寫檔勾子記下的「壓縮省下的整叢集」補回帳本，每補滿一格未壓縮大小就把 frame_cap 加 1（不超過資料夾預配置數）。停錄仍由原廠自己的兩個檢查做。
- 離線：test_v4_lossless 17 項過（新增 7 項，實際執行被改寫的呼叫點、兩種堆疊對齊、原廠 C03A4660 真跑）；3 個變異（不補帳本／不看 hold_live／不寫 frame_cap）各被 2 項抓到。
  test_card_emulation 過；test_v3_lossless 1 項失敗、native discover 26 個錯誤，未改動的版本也一樣。
- 沒測（離線）：寫檔勾子 → pending 的那一段（room_saved）只有編譯，沒有模擬；C03A48E8 用假帳本呼叫的回傳值是推論。

上機（04:55–04:57）：
1. `fl del \fpSup\Lossless_v0.3.15test.BIN` → OK；putfile `Lossless_v0.3.16test.BIN` 39232 B，讀回逐位元組相同（build0316/，sha256 50737fd6c399267d…）。
2. **最後一個動作：`ui_drive.py reboot`（04:56:37 記錄）。120 秒沒有 pong；之後 Mac 的 USB 樹上沒有相機（ioreg -p IOUSB 沒有 SIGMA fp），沒有 fpshd、沒有 ptpcamerad 佔用。**
3. 停手，沒有再送任何東西。相機狀態未知（關機／開機卡住／正常但 USB 沒出現）。

還原：卡上刪掉 `\fpSup\Lossless_v0.3.16test.BIN`，放回 0.3.15test（`fpSup/tools/merge-v4/inputs/v4-20261118c/Lossless_v0.3.15test.BIN`）。

## 0.3.16test 上機（同日 08:39，A001_006）

04:56 的失聯：相機其實開機並載入了新版（LOAD.LOG：`Lossless_v0.3.16test.BIN`，14 個 claim），只是沒回到 USB；原因沒查。Bei 處理後 08:3x 接回，ping 正常。

開錄前寫下的預測：帳本 11.4 GB → 原廠上限約 2900 格；新版應錄過這個數、約 8000 多格由原廠自己停、卡接近全滿。
開錄一次 MOV 脈衝，540 秒零 USB，之後 `is_recording -> 0`（沒送停止）。OG2K 2016×1320 12-bit 29.97p，SD UHS-II。

- `rec log-out`（rec-log-A001_006-0316.txt）：`req_cnt=11589, fin_cnt=11589, cnt/11589/11589, raw3`，free=0%。
  前 251 批（16 KB 截斷）sdb 最低 83、單批寫入最長 85 ms。
- room：stock_cap 2914、limit 215785（= 7200 × 29.97，用假帳本呼叫 C03A48E8 的推論成立）、dir_cap 23312、
  extra 8675（2914 + 8675 = 11589 = 停錄格數）、files 11587、saved_kib 35,595,264（每檔 3072 KiB = 24 個叢集）、lost 0、per_frame 4,200,839。
- 停錄後原廠帳本 12,451,840 B、媒體剩餘 12,713,984 B：沒有走到真的寫滿，仍是原廠的格數檢查停的。
- Lossless：arrivals 11587、compressed 11586+1、refused 1、stalls 1、faults 0。
- 檔案抽查（getfile 用錯的 --size 只回報長度、沒存檔）：000001 = 4,075,008 B（首格照設計不壓縮）、000002 = 998,400、002915 = 995,328、
  011587 = 987,136、011588 = 988,160。之後 getfile 全部 LIBUSB_ERROR_TIMEOUT（ping 正常），002914／005800／011589／011590／WAV 沒讀到；
  我對 WAV 要了 80 MB，超過 32 MiB 的上限（規則裡有，我犯的錯），可能是這個卡住相機端配置器。

沒測：片段完整性（11589 個檔是否都在、能否解碼、WAV 長度）要把卡插到電腦上看；結尾幾格；亮／細節多的場景（壓縮差時回補少，行為應接近原廠）；
SSD；其他格式與格率；14-bit；錄到一半按停；卡在錄影中途才快滿以外的情況（例如空卡長錄到原廠 2 小時上限）；與 Gyro2 同錄時 gcsv 的空間；04:56 重開後 USB 沒回來的原因。

## 回放換速度時沙漏很久（12-19，只讀原始碼，未上機量）

Bei：回放中按左右換速度，沙漏轉很久。以下全部來自 `out/decomp/full/blk_c05.c` 與 `fpSup/lossless/native/play_decode.c`，沒有上機量測。

原廠機制（XC_CinemaDngPlay）：
- 速度表 `0xC2DFD47C`（每筆 0x14：倒轉旗標、音訊檔位、步距、命令號、UI 檔位）；步距 10=1×，12/15/20/40…5120。讀檔執行緒位置 `reader+0x78` 是十分之一格，每格加 `reader+0x70`（`C05C0F40`）。加速＝跳著讀檔，每個顯示格仍讀一檔。
- 每次換速度 `C05BDE28 → C05BE080 → C05BE610`：停讀檔執行緒、清空整個緩衝池（`C05C2F58`）、狀態回 0→1（重新緩衝）。`C05BD8C8` 在狀態 1 問閘門 `C05C3168`（原廠：就緒 ≥5 格就起播）。
- 播放中（狀態 3）顯示端要不到格（事件 2）→ `C05BCD10`：狀態 4、通知 8（推定為沙漏）；`C05BCFF0` 要等到緩衝池空位 ≤1（整池填滿）或讀到片尾才 `C05BCD70` 解除。
- 資料夾索引 `DposPreReader`（`C05C39E8`）每片只掃一次，換速度不重掃。

Lossless 加上去的：
- `fpl_play_gate`（掛在 `C05BD984`）：狀態 1 時若 `slow()`（到達間隔平均 > 格距 ×1.01）就改成要 64 格（或整池滿）才起播，原廠是 5 格。換速度每次都回狀態 1，所以每次都會過這個閘門。
- `read_ahead` 只預讀編號 +1；跳格時這份預讀作廢（`ahead_missed`），每格多一次開檔＋讀檔。

未知：跳格讀時每格實際花多久（開檔走不走索引提示、卡的隨機讀），所以分不出是「閘門 64 格」還是「播放中抽乾後等整池填滿」。分辨方法：換速度重現一次、退出回放後讀 `play.gate_held / gate_let / ahead_missed / sum_gap_us`。

`play-counters-after-bei-ff.txt` 的那次回放是單一連續鏈（decoded 11323 = ahead_used + 1），沒有任何跳格讀到達勾子，不能當換速度的證據。
