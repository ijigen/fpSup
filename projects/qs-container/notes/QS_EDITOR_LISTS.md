# QS 設定（編輯頁）的可選清單：STILL／CINE 怎麼不同、原廠怎麼「不給選」

2026-11-26，離線。韌體 Ver.5.02。工具：`research/ui/tools/nbr_stock.py show ../MenuY12/data/Y2_3_<模式>.cvm`。
起因：Bei 11-26——QS 設定中把原廠 FMT／RES／FPS 等禁用，讓用戶只能挑新的；CINE 與 STILL 可選的圖磚本來就不同。

標記：**[驗]** 資料裡看到；**[推]** 推論。

## 1. 原廠的做法：每個模式一份清單，「不給選」＝清單裡沒有那一列

- 編輯頁的清單是原生 `list` 元件讀 CSV（`Y2_3_<模式>.cvm`，欄位 `NO,ID,IMAGE,KEY,memo`），每個拍攝風格一份 [驗，research/ui/CUSTOM_QS.md]：
  STILL 38 列、STILL_W91C1 37、SLIKE／SSLIKE 42、SLIKE_W91C1 42、CINE／CINE_angle 32、CINE_W91C1／CINE_angle_W91C1 32 [驗]。
- 模式不支援的功能**原廠沒有反灰，就是不列**（例：CINE 沒有 9–14 驅動／BKT、30 Fill Light、40–43 閃燈；STILL 沒有 23／24 音訊、44 DVF、45 時間碼、48 耳機）[驗]。
- **同一個 UI ID 在不同模式是不同功能**：ID 20／21／22 在 STILL 是 画質／画像サイズ／アスペクト比，在 CINE 是 フォーマット／解像度／フレームレート（圖示 `menu_cine_format/resolution/fps`）[驗]。
  所以「禁用原廠 FMT／RES／FPS」只動 CINE 那幾份清單。

## 2. 各模式可選 ID（o＝有）[驗]

```
ID  STILL SLIKE SSLIKE CINE CINE_a   圖示 / 用途
0     o     o     o     o     o     menu_mode 撮影モード
1     o     o     o     o     o     shutter
2     o     o     o     o     o     iris
3     o     o     o     o     o     exposure
4     o     o     o     o     o     iso
8     o     o     o     o     o     ae 測光
9-14  o     o     o     -     -     drive / BKT ×5
15    o     o     o     o     o     hdr
17    o     o     o     o     o     crop DC
20    o     o     o     o     o     STILL 画質 / CINE フォーマット
21    o     o     o     o     o     STILL 画像サイズ / CINE 解像度
22    o     o     o     o     o     STILL アスペクト比 / CINE フレームレート
23-24 -     o     o     o     o     audio / audioGain
25-29 o     o     o     o     o     wb / colorTemp / color / colorEffect / toneCtrl
30    o     o     o     -     -     fillLight
31-39 o     o     o     o     o     colorShading / focus / focusFrame / preAF / face_eye / macro / peak / OIS / EIS
40-43 o     o     o     -     -     flash ×4
44    -     -     -     o     o     dvf
45    -     o     o     o     o     timeCode
46-47 o     o     o     o     o     lock / lcd
48    -     o     o     o     o     headPhone
```

## 3. 照原廠形式「禁用」我們取代的原廠功能 [推，未做]

- Sensor Lab 啟用時，CINE 的四份清單（CINE、CINE_W91C1、CINE_angle、CINE_angle_W91C1）**不列**被取代的原廠列，
  只列 Sensor Lab 的新列。機制已有：QS-Share 經共用取檔處理器 `C05E5BEC` 改 CSV（README C1、fp-ui-add add_option）；
  v0.3.0 取代模式也做過「藏重複列」（README-api5.txt，沒上機）。
- 停用 Sensor Lab → 清單回原廠（取檔處理器不改）。
- 用戶的原廠 8 格不受影響：編輯頁寫入攔到 Sensor Lab 的表（QS_SLOT_TABLE_ACCESS.md §5）。

## 4. 決定（Bei 11-26）

1. 禁用的原廠列＝Sensor Lab 取代的四個，照它自己的註冊（`sensorlab-imx410/qs/slqs.c` 2584–2587 `QSC_F_REPLACE`）：
   DC internal 12 → UI 17、FORMAT internal 21 → UI 20、RES internal 23 → UI 21、FPS internal 25 → UI 22。
   CINE 四份清單不列 UI 17／20／21／22；其他原廠列照舊。（internal↔UI：韌體轉換表 C2E431A4〔CINE，推〕每對是 (internal, UI)，
   (12,17)、(21,20)、(23,21)、(25,22) [驗：從 out/MAIN_c0000000.bin 讀出]；internal 12 另有 (12,18)，UI 18 不在任何清單裡。）
2. Sensor Lab 的表第一次建立：照用戶目前的 CINE 8 格擺法（「學我放」），被取代的四個原廠功能換成對應的 Sensor Lab 圖磚，其餘照抄。
3. STILL 不攔：讀寫用戶原本的 STILL 8 格。
