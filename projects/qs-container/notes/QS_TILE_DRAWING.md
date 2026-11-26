# 原廠 QS 格子怎麼畫一個功能的「值」—— 給「hook 換 id、原廠照畫」的設計

2026-11-26，離線，只讀原廠頁面資料 `QS_CINE`（韌體 Ver.5.02）。工具：`tools/stock_tile_dump.py`、`tools/stock_group_dump.py`
（`python3 -B tools/stock_group_dump.py <格> <群組名>`）。標記 **[驗]** 頁面資料裡看到；**[推]** 推論。

## 1. 原廠的形式（以第 1 格為例，8 格同構）[驗]

- 每格的值區 `Icon02` 底下有一組**共用的值物件**：`Icon`（drawImage，一張圖）、`Digits`、`Digits3`
  （drawImageLayout：把一段**文字**用字型圖排出來）、`TC`、`aperture`、`Icon3` 等。
- 每個原廠功能是 `Icon02` 上的一個**群組**，名字是「編號_變數」：`20_MV_Resolution`、`21_MV_FrameRate`、
  `19_MV_RecordingFormat`、`11_CM_DCCrop`、`18_CM_WhiteBalance_Value`…
- 群組由那個功能的**設定變數的整數值**當影格播（`apply-frame = MV_Resolution` 等）；每一格影格設定：
  哪些共用物件顯示、`Icon` 用哪張圖、`Digits3` 的 `text` 是哪段字，以及 `QSMENU` 的 `type`（這個功能的事件／按鍵開關）。

| 功能 | 播放變數 | 值怎麼畫 |
|---|---|---|
| RES | `MV_Resolution` | `Icon` 換圖（FHD／4K…各一張圖）|
| DC | `CM_DCCrop` | `Icon` 換圖 |
| FPS | `MV_FrameRate` | `Digits3.text` = "23.98"、"24"…（頁面裡的固定字串）|
| FORMAT | `MV_DNGQuality`（DNG 區段）| `Icon` 圖＋`Digits3.text`（"D"…）|
| K 色溫 | `CM_WBFIX_ColorTemp` | `Digits.text` = "2500K"… |

- **原廠也有「文字由變數給」的形式**：`C1..C6`（drawImageLayout）用 `appVariableEvent MBM_C1Icon → text` 綁字串變數 [驗]。

## 2. 這對設計的意思

- 原廠的值**全部是「整數 → 預先做好的圖或固定字串」**。Sensor Lab 的值（3K、3008×1994·1x2+RW、12b 1x2、275、QR 碼）
  不在原廠的圖或字串裡，所以**光換 id、不給任何資料，原廠畫不出 Sensor Lab 的值**。這點換 id 的做法改變不了。
- 照原廠形式加一個功能＝在 `Icon02` 上加一個**我們的群組**（跟 `21_MV_FrameRate` 同形），影格設定共用物件的顯示與
  `Digits3` 等的內容；**不加新物件、不藏原廠物件**——原廠群組本來就用同一套共用物件，誰的 id 就是誰的群組在播。
- 動態文字的原廠形式就是 `C1..C6`：drawImageLayout 的 `text` 綁一個字串變數。

## 3. 可選的做法（要 Bei 選）

A. **共用物件 + 我們的群組 + 綁字串變數**：我們的群組在我們的 id 讓 `Digits3`（或 `Icon`）顯示；值文字由一個我們的字串變數
   經 `appVariableEvent → text` 給（C1..C6 的形式），事件只在我們的 id 開（原廠用 `QSMENU` 的 `type` 依 id 開關事件，同一招）。
   要加的是：群組與影格（資料）、每格一個綁定事件；格子裡**不加物件**。
B. **原廠字串查表時換字**：值用原廠的 `Digits3.text` 固定字串路徑，在韌體取字串的地方 hook，遇到我們指定的字串鍵換成我們的文字。
   頁面資料改最少，但每種值要先占一個字串鍵，而且 hook 在所有頁共用的取字串路徑上 [推]。
C. QR 碼、MB/s 這類不是文字的：A 的 `Icon` 圖由我們提供圖資料（原廠 `Icon` 本來就是換圖）。

## 4. 說明書怎麼被叫起來、怎麼依 id 開關（第 1 格，8 格同構）[驗]

1. **id → 開關表**：`Icon02` 上一個事件 `MV_QSMENU_QS1`（type 0x23，**range 0..48**）把群組 `Icon02` 播到影格 t(id)。
   這個群組的每一格影格只做一件事：把 `QSMENU` 上**屬於那個功能的事件**的 `type` 打開，其他關掉。
   例：t(20)=666 開 lid 115（`MV_RecordingFormat`）、t(21)=700 開 lid 120／153（`MV_Resolution`／`MV_FrameRate`）、
   t(22)=733 開 lid 122／123（`MV_FrameRate`／`MV_Resolution`）。
2. **功能的事件 → 說明書**：`QSMENU` 上那些事件聽的是**原廠設定變數**（`MV_Resolution`…），觸發時把該功能的說明書
   （`20_MV_Resolution` 等）用變數值當影格播出來 → 共用物件擺成那個值。
3. **標題**：`Icon01` 上同形的事件（`MV_QSMENU_QS1`，**range 0..48**）把 `Icon01_CINE` 播到 t(id)：換標題圖。
4. 每份說明書的每一格影格都**把所有共用物件的顯示重設一次**（例：RES 的影格把 Digits／Digits3／TC／aperture… 設 0、Icon 設 1），
   所以從別的功能換過來不會殘留。

→ **「原廠解析 id」在資料裡就是第 1、3 步那兩個事件**；它們的 range 上限 48 是 Sensor Lab 的 id（49 起）畫不出來的直接原因
（10-29 已記，README「QS 頁」節）。

## 4b. 0.0.7test FORMAT 疊字的原因（頁面資料證明，上機症狀吻合）[驗資料；因果為推]

- `QSMENU` 上大多數功能事件的開關（type）由 id 群組 `Icon02` 管；**例外**：lid 118（`MV_DNGQuality`）、119（`MV_MOVQuality`）
  ——播 `19_MV_RecordingFormat`——的開關**不歸 id 群組管**，而是由**每一份原廠說明書自己設**（21 份說明書的影格都把 118／119
  設成關，只有 FORMAT 的設成開）；lid 150（`CM_WBFIX_ColorTemp`）同理由 `18_*` 兩份管。
- 0.0.7test：第 1 格建頁時是占位的原廠 FORMAT（設定區 21）→ FORMAT 說明書播過 → 118 開著；C7 之後 id 換成我們的 53，
  id 群組關掉它管的事件，**118 沒人關**；Sensor Lab 的 FORMAT 轉盤會經原廠 setter 貼 `MV_DNGQuality` → 原廠 FORMAT 說明書又播一次
  → 原廠 "DNG／12bit" 畫在我們的字上（SS3666／SS3668）。DC 等格的占位原廠功能沒有這種「說明書自己開的事件」，所以沒疊。
- 修法（原廠形式）：我們的說明書跟每一份原廠說明書一樣，把 118／119 設成關。另外 Bei 的「自己的 8 格表」讓建頁時就是我們的 id，
  沒有「建頁後換 id」這一步，這類殘留整個不會發生；子 QS 仍會在頁面活著時換 id（150 也要一起關，原廠說明書沒這樣做——原廠從不活著換 id）。

## 4c. 原廠格子畫不出的東西（決定步驟 3 前必看）[驗]

- 整個 `QS_CINE` 只有 6 個 drawText，**全在頁尾**（耳機音量、鎖定訊息、`Option`）；8 個格子裡**沒有任何 drawText**。
  格子的值全是 drawImage／drawImageLayout（字型**圖**：`font_menu_LB_*`、`font_menu_S_*`…），顏色只有整格的 `Color` 群組（白／灰）。
- Sensor Lab 現在的樣子有：黃色小字（RS 12.6 ms）、灰色小字、一般字型的字串（35.9 × 24.0 mm、3008×1994 · 1x2+RW）——
  0.0.4 起是 drawText 物件畫的（`qsct.c` 1652：字型圖不能上色，一般字型才能灰／黃）。**原廠格子裡沒有物件能畫這些。**
- 原廠自己的形式：共用值物件裡有好幾個是**只給一個功能用的**（`TC` 時間碼、`HeadphoneVol`、`aperture`、`AutoGain…`），
  其他每一份說明書都把它設成不顯示（例：`20_MV_Resolution` 的影格把 `HeadphoneVol` 設 0）。也就是說，原廠要加一種新的顯示方式時，
  是**把一個新物件加進共用組，並在每一份說明書裡寫上它的顯示狀態**。0.0.7test 加了物件，但原廠說明書沒提到它們
  （改由我們貼空白、再把原廠物件藏起來）——這是和原廠形式不同的地方。
- **Bei 11-26 決定：(a) 為主，不得已的部分才用 (b)。** 兩條路：
  (a) 只用原廠字型圖：值只能是字型圖有的字（數字、英文字母…），小字只有白／灰，沒有黃色、沒有一般字型——**外觀會變**；
  (b) 原廠形式加共用成員：把我們的文字物件加進每格的共用值組，**每一份原廠說明書都加一行「它不顯示」**，我們的說明書顯示它、
      隱藏其他；外觀照現在。原廠物件不藏、不被蓋；改到的原廠資料是「每份說明書多一行」。

## 4d. (a) 原廠字型圖能畫什麼、Sensor Lab 的字怎麼對（SS3666 為準）[驗：字型圖從韌體解出，`glyphs/unit_symbol_glyphs.png`]

可用：大字 `font_menu_LB`（0–9、A–Z、`. : ; - / + × # % ∞ °`）、小字 `font_S`／`font_menu_S`／`SB`（0–9、A–Z、`. : - / + × ± ° ′ ″`）、
單位字圖：`mm cm m`（長度）、`MB GB TB`、`h m s min`、`F T K`、`AM PM`、`DNG MOV`、`FHD UHD`、`AUTO`、`dB`。顏色只有整格白／灰。
沒有：其他小寫字母、`·`、`~`、黃色。鎖頭用圖示標記（`<!menu_select_lock,CENTER>`）在 drawImageLayout 裡可畫 [推，容器 0.0.4 起這樣用]。

| 格 | 現在 | (a) 可以畫成 | 變了什麼 |
|---|---|---|---|
| FORMAT | DNG / 12bit | DNG / 12BIT | bit → BIT |
| DC | OG / 35.9 × 24.0 mm | 同（**更正**：小字列原廠沒有文字物件，見下） | 無 |
| RES | 3K / 3008×1994 · 1x2+RW（黃） | 3K / 3008×1994 1×2+RW（白） | 拿掉 `·`；黃 → 白 |
| FPS | 29.97 / 9 recipes | 29.97 / 9 RECIPES | 大寫 |
| RECIPE | 標題 RECIPE / 12b 1x2（灰）/ RS 12.6 ms（黃） | RECIPE / 12B 1×2 / RS 12.6ms | 大寫；黃 → 白／灰 |
| MB/s | 標題 MB/s / 275 / LL ~132 | MB/s / 275 / LL 132 | 拿掉 `~` |
| QR | Sensor Lab 自己畫在畫面上（不是格子物件） | — | 另議：這也是疊在格子上 |

**更正（11-26 開發代理查證）**：原廠小字列（RES 的 29.97p、FORMAT 的 12bit）是 `Icon3/Icon` 換**整張做好的圖**，不是文字；能排字的 drawImageLayout 只在值列，字數上限＝自己的 drawImage 數（Digits 13、Digits3 11、font_menu_LB 5、ManualGain 4）。→ Sensor Lab 的小字原廠格子畫不出來。**Bei 11-26 選 (b)：每格加一個小字共用成員，每份原廠說明書加一行「不顯示」。**

**Bei 11-26：表中改法 OK（小寫→大寫、拿掉 `·` `~`）；黃色改成灰色。** → 這些格全部用 (a)，目前沒有要用 (b) 的地方。標題文字（RECIPE、MB/s）用格子裡原有的 drawImageLayout 移到標題列 [推，未驗大小是否合]。

## 5. 實作計畫（A，照原廠形式加功能）[推，未做]

每格、每個 Sensor Lab 功能，只加資料、用原廠的形式：
1. 第 1、3 步兩個事件的 range 上限 48 → 我們最後一個 id（原廠加功能也得改這個數）。
2. 群組 `Icon02` 在 t(我們的 id) 加影格：打開我們的功能事件、關掉所有原廠功能事件（原廠每格影格本來就這樣）。
3. `QSMENU` 上加我們的功能事件（同原廠形式：聽我們的變數，播我們的說明書），預設 type 0，由第 2 點依 id 開。
4. 每個功能一份說明書（`Icon02` 擁有的群組，同 `21_MV_FrameRate` 形）：設定所有共用物件的顯示；值文字用 `Digits3` 等
   drawImageLayout，`text` 綁我們的字串變數（原廠 C1..C6 的形式）——這一點要確認共用物件能不能同時有原廠影格設 text、又有變數事件設 text
   （由誰最後寫為準）[未查]。
5. 標題：`Icon01_CINE` 在 t(我們的 id) 加影格，換成我們的標題圖（私有圖，fp-ui-add 的圖示機制）。
6. 不加物件、不藏物件。驗收清單（Bei 可自查）：從產生的頁面列出「新增物件數」= 0、改到的原廠記錄只有上面 1–5 類。

## 6. 沒做／沒驗

## 7. 0.0.8test 上機（SS3670）後的訂正與 Bei 11-26 決定
- 訂正 [驗]：drawImageLayout 的字元表是韌體固定名單（seg0 0xC2E061A0..），`menu_LB` 只有 0–9 `. - ± + — s ° K /`；
  格子裡原有的排字物件都**沒有字母與 ×**。§4d 說的 A–Z 是字圖檔存在，只能給 drawText 當 inline 圖。inline 字圖不能上色。
- Bei 決定：大值＝在每格那個共用成員裡加大值 drawText（inline `font_menu_LB` 字圖），我們的說明書把 `Digits` 設不顯示；
  小字＝一般字型、灰色（大小寫照原樣）。原廠說明書只多「成員不顯示」那一行（同 §4d 的 (b) 選項 1）。
- 未解 [推]：DC、RES 的小字沒畫出來，懷疑 drawText 字串長度或寬度上限；上機用長度可控的字串確認。
