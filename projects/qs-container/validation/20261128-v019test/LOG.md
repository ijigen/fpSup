# QS-Share 0.0.19test 上機 2026-11-28（底下那排：原廠 10 格＋離開貼 −1）
- 部署：讀回 0.0.15test（ebba0967）帶設定建，與離線建 0 B 差；寫入讀回相同（pipefail）；刪 0.0.15test；LOAD.LOG 0.0.19test @C51B1C00。
- Bei 手開 QS；換格由 USB 方向鍵。
- 第一輪一次送多鍵多截圖：前 5 張 ui_drive 報 no new screenshot，之後檔名對不上步驟（SS3699 是先前 probe2 的舊檔、SS3700 是即時畫面）→ 作廢，不當證據。原因未查（疑 dir 截斷／截圖鍵與 QS 互動）。
- 改一鍵一截圖：SS3704 FORMAT（8bit/10bit/12bit/MOV）、SS3705 DC（6 項）、SS3706 RES（7 項）、SS3707 FPS（RES 之後，即 0.0.17 SS3689 失敗路徑：7 項正常）、SS3708 QR（空、無框）、SS3709 K（原廠 ◀6500K▶）、SS3710 MB/s（2 項置中）、SS3711 RECIPE（7 項兩行、黃/灰）。
- 來回：SS3712 FPS、SS3713 RECIPE、SS3714 K、SS3715 RECIPE 都正常。
- USB QS 鍵在 RECIPE 關 QS（ping ERR 4 次後恢復）→ Bei 手開 SS3716：RECIPE 那排正常。
- 沒測：轉撥盤框跟隨（為不改配方沒做）、子 QS／AEL（U5）、在原廠格關 QS 後重開、熱重開、錄影中、HDMI、觸控、fp L；長字縮寫待 Bei 選（notes/footer-strip/wording_0019.png）。

## Bei 手動：子 QS 回到 QS 後 K 空白（2026-11-28 晚）
- Bei：「從子QS回到QS中 K又變空白了」；之後 Bei 重開相機（我 21:07 後沒碰相機；23:4x ping 連續 ERR，等 Bei 回報）。
- 相機重開後 fpshd 舊連線失效（getfile 報 LOAD_DONE_US 0）；手動重啟 fpshd＋release_ptp 一次 → pong。
- SS3717（Bei 用相機截圖鍵）：焦點 RECIPE；K 格只剩圖示，值「6500K」不見；其他格與底下那排正常。
- 未知：是否 0.0.19 才有（0.0.15 上 Bei 沒回報過）；重開前相機是否凍結（待 Bei）。

## 離線分析（2026-11-29，沒上機）
- 成因：R27（GUI_ENGINE_RULES）——回原廠 id 時原廠值事件只被開回 type，不重跑；0.0.8 起的值群組藏了共用值物件。不是 0.0.19 的選項列。詳見 README「0.0.19test 上機後」。
- 沒修；下一步是探針 P9 或 Bei 決定 G2（回來時重建頁面）。
