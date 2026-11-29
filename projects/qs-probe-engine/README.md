# qs-probe-engine — QS-Share 量測用測試建置（不是發布版）

- QS-Share_v0.0.15probe1（2026-11-28）：P1–P5，同變數連寫合併、同值不觸發、事件依記錄順序、hook 貼文在換格事件之後 → GUI_ENGINE_RULES R3–R6、R21、R22 [實機]。來源存在 validation/20261128-probe1/source/。
- QS-Share_v0.0.15probe2（2026-11-28）：P8a–P8d，離開貼 −1 每次進入都觸發、我們的群組在 Footer 重播之後套用、關 QS 的 −1 撐到下次開、QS_QSMode 0..48 事件 → R23–R26 [實機]。
- 以 0.0.15test 匯出（commit 6d9ce0fa）為底；版本字串在 build_qsct.py 內覆寫，names_v4.py 不動；BIN 不進 git。
