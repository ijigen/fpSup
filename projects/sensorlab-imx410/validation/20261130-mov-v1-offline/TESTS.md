# Test run (2026-11-30 / 12-01), offline

`python3 -B tools/test.py prelive` → ran as **full** (no full PASS recorded in this worktree): 982 jobs, wall 52 min,
logs `tools/test-logs/full-20261130-092943/` (not committed). Then the failures below were fixed or classified and the
affected suites rerun one by one.

## Unit tests (after the fixes)
- mov (new) 28 tests OK · slqs 84 OK (incl. the new MOV tile test) · apply 92 OK · core script OK · qsc 45 OK ·
  qsc-page 75 OK (1 skip) · qsc-api5 17 OK · menu / menu-page / menu-lv-page / menu-runtime(+mutations) OK · site 9 OK ·
  af-box, blv, blk-snap, blk-plan, lv-*, hirate-*, dc-steps, qr-present, ui-layers, pb-page, pb-raw14 OK.
- settings-migration 10 OK after adding the frozen default BINs `SensorLab-IMX410_v0.1.1test.BIN` (new version) and
  `QS-Share_v0.1.4test.BIN` (missing since its commit 669c8734).
- pb-entry 5, pb-checked 10, pb-ring 4, apply DefectTests / PlaybackTests: they had failed only because recorded data
  is not in this sparse worktree (DNG clips, media.json, hot_g7.json, the pre-change sources). With symlinks to the main
  tree's copies (not committed) they pass. Not a code change.

## Mutants
- mov (new, `apply/test_mov.py --mutate`): 34 listed, 33 run, all caught (the 34th, the first-frame arm's MOV guard, is listed
  as not run: no MOV ContSet_Adr1 call is emulated). Three equivalent mutants are documented, not listed.
- slqs: 135 + new MOV ones: all caught except three 0.0.4test mutants whose text my FORMAT edit changed ("pattern x0");
  updated to the new text and rerun (see below).
- apply: 165, one "text not found" (the commit's apc_build refusal line changed) — updated, caught.
- core 97, qsc 67, menu, blv, blk-snap, blk-plan, lv-fit: all caught.
- **qsc-page: 17 of 128 not caught — QS-Share's own suite; qsct.c is not changed here.** They are the 0.0.4..0.0.7test
  text-post / retry mutants and two title-image patterns gone since QS-Share 0.1.4test (commit 669c8734 replaced the
  StrBuf hold-back tests and posts no texts). Pre-existing on this branch; left to the QS-Share owner.

## Harness fix (test only)
`qs/test_slqs.py ap_firmware`: the fake UI app's variable registry is empty; the stock lookup C05DB418 sorts an unsorted
map and its quicksort runs away on 0 entries. The empty fake map is marked sorted. Without it test_slqs boot failed
(4 errors in the fast tier at the branch's HEAD, before this work).
