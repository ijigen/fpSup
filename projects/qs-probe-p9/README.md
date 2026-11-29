# qsprobe P9 —— QS-Share 0.0.19probe3（只給測試，不發布、不 commit、不改 names_v4）

問題（projects/qs-container/notes/GUI_ENGINE_RULES.md「P9」）：on-visible 事件在物件**再次變成看得見**時會不會觸發？
成立 → G1（回原廠 id 時讓 QSMENU 重新看得見，原廠值事件照建頁的方式重跑）；不成立 → G2（回來時重建 QS 頁，Bei 決定）。

## 內容（= 0.0.19test ＋ 下面這些，其他位元組的來源同 0.0.19test）
- 私有 int `QSC_PV`（登記為 0，從不貼）。
- 頁面 4 個事件，都只寫 `QSC_Key ← 代碼`（qsct.c 把 26..29 記進環，不做別的事）：
  - E26：retry 物件（Root 下、建頁起就看得見、沒有群組管它）type 0x01 → 26（基準：建頁時 on-visible 會發）
  - E27：第 7 格成員（Icon02 id 群組：原廠 id 藏、我們的 id 顯示）type 0x01 → 27 **（P9 的答案）**
  - E28：第 7 格成員 type 0x02（只看變化；QSC_PV 不變）→ 28（對照：永遠不該出現）
  - E29：第 1 格成員 type 0x01 → 29（建頁時由 id 群組打開的那種顯示）
- 環（struct st 尾端，S+68744，magic "PRB3"）：上面的頁面代碼＋C 端的 31 子 QS 開、32 子 QS 關、33 版面載入。
- 物件數不變（page_audit 同 0.0.19test）。

## 建置
    cd projects/qs-probe-p9
    python3 -B build_qsct.py --out out --settings-from <卡上 QS-Share_v0.0.19test.BIN 的讀回>
→ `out/fpSup/QS-Share_v0.0.19probe3.BIN`、`out/build-0.0.19probe3.json`。
用 validation/20261128-v019test/rb-QS-Share_v0.0.19test.BIN 建：269,720 B、sha256 cb8bd093…bcc1（卡上設定變了就會不同）。

## 測試
    python3 -B -m unittest -q test_probe        # 10 項
    python3 -B test_probe.py --mutate           # 9/9
沒測：GUI 真的怎麼派送（這就是要量的）；這棵樹裡複製來的 test_qsct／test_qs_page 沒為探針改（retry 物件多一個事件會讓 test_retry_object 失敗，預期）。

## 解讀
    python3 -B projects/qs-probe-p9/tools/probe_ring.py --loadlog <讀回的 LOAD.LOG>
印出每筆環與每一步的判讀、最後一行 P9 結論。
