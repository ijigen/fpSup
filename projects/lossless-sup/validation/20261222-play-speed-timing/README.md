# Lossless 0.3.18test：回放每格時間依速度分開記（只加計數）

起因：0.3.17test 上機（`../20261220-play-speed/README.md`）量到最後一片每格掛點平均
594 ms（1× 是 11 ms），時間幾乎全在「解碼同時讀下一檔」那段，但計數不分速度，也分不出
是讀卡慢還是讀檔執行緒搶不到 CPU。

## 改了什麼

行為不變，只多兩組計數（`play.at_1x.*`、`play.at_other.*`，重開才歸零）：

| 欄位 | 用途 | 依據 |
|---|---|---|
| `n` | 這個速度下解碼的格數 | 進掛點時讀檔物件的步距／倒轉旗標（同 `one_speed`） |
| `sum_start_us` | 送工作給晶片花的時間 | `band_start` 前後時間差 |
| `sum_head_us`／`max_head_us` | 複製檔頭（每格同樣的 CPU 工作，約 0.6 ms） | 當 CPU 基準：這段也變長＝執行緒被搶走，不是卡慢 |
| `sum_file_us`／`max_file_us` | 預讀下一檔花的時間 | `read_ahead` 前後時間差 |
| `files`／`sum_kib` | 預讀到的檔數與大小 | 算每 MB 讀多久 |
| `sum_wait_us` | 讀完後還要等晶片多久 | |
| `sum_hook_us`／`max_hook_us` | 整個掛點 | |
| `gaps`／`sum_gap_us` | 掛點之間（播放器自己的讀檔與其他），只計 1 秒內的 | 與既有 `sum_gap_us` 同規則 |
| `step_last`／`step_max` | 讀檔物件的步距（10＝1×） | 看到底按到哪個速度 |

`card_status.py` 多印兩行「playback at 1x／another speed」。

## 測了什麼（離線）

- `native/test_play_decode.py`：88 項通過（新增 1 項：1× 與 2× 的格各記在自己那組）。
- `test_card_emulation.py`：36 項通過。
- `test_v4_lossless.py`：17 項通過。

## 沒測什麼

- 新計數沒有做變異測試（只是計數，不影響畫面）。
- 上機前：計數欄位在相機上的位移只靠建置腳本的 layout，沒有另外驗。

建置：`build0318/Lossless_v0.3.18test.BIN` 39872 B，
sha256 eeda829abd57636839b4fada1edc50ea4548ce3a57fa4a192d3098c3de7a8844。
