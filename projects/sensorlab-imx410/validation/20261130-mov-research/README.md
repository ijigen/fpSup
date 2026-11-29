# 2026-11-30 MOV research (offline only)

Design: `notes/MOV_DESIGN.md`. Prior study: `notes/MOV_FEASIBILITY.md` (this run does its §4 steps 1 and 2).
No camera, USB, card or deploy was used. No product code was changed.

## How it was made

`python3 -B tools/mov_research.py` (about 10 s, deterministic: two runs gave the same sha256).
It runs the real image `out/MAIN_c0000000.bin` under unicorn through `apply/test_apply.Cam`
(the real canvas gather, the real mode lookups, the Sensor Lab apply unit) and reads `out/decomp/full/*.c` as text.

- `mov_profiles.json` (sha256 `ad8ed7f2…19f7`): every stock MOV-side route table
  (general 0xC0BE4D50 non-EIS first, cfg[0x45] 0xC0BE5050, HdmiRec 0xC0BE5150, cfg[0x25] 0xC0BE5610, standby 0xC0BE4990).
  Per entry: key, pid, mode, the mode's TIM and META rows, the true rate and its ppm from the carrier, all 65 canvas words.
- `mov_research.json` (sha256 `815ceb53…1b7a`):
  - `rules`: M1–M13 checked on 144 stock MOV-side profiles. All hold as written. Envelope of each geometry word.
  - `formula_reproduces_stock`: the proposed MOV formula, fed each stock window, gives back 19 of the 26 non-EIS general
    rows word for word (UHD and FHD100/120 "scaled", all CROP rows "cut"). The 7 FHD ≤ 60 full rows use a third pattern
    (unity zoom, visible 3000x1687, the encoder scales 0.64) that the formula does not make.
    Two hand mutations of the formula dropped this to 13 and 6: the check can fail.
  - `consumers`: canvas → MovSigProcess cfg (FUN_c0434ef8) → ISP state 0xC31DF564 (FUN_c01d1630) → getter → callers,
    for +0x44, +0xF0, +0x80, +0x84, +0xA4. The pid class FUN_c043a1c8 run on 12 pids, and the callers of its 7 predicates.
  - `route`: hook-site words (C043BB00, C043BADC, C043C290 …), nobody in `ap.c` claims them, hdmi-raw-lab's sites.
  - `lv_budget`: FUN_c0435428 + FUN_c0435588 (LV buffer bytes) run on every general / HdmiRec entry. Kind-3 max
    79 100 656 B (UHD EIS CROP).
  - `display_param`: XC_LiveViewConfiguratorW71c1::v5 run on ROM entries, RAM clones, and RAM clones with the
    C043C290 adapter.
  - `candidates`: 7 readouts and 4 expected failures. For each: the virtual mode the apply unit builds, the rates per
    carrier (VMAX rounded up as today and down as stock), two MOV canvas patterns, LV bytes, every limit hit.
- `console.txt`: the bounded console summary.

## Key results

- [驗] All 144 stock MOV-side profiles fit two geometry patterns (M4). `+F4/F8` = the mode's META W×H, `+FC/100` = its bin.
  `+60 = +D0`, zoom 1023..1600. Visible + (16, 10) ≤ raster. Raster ≤ 4816×2710, source ≤ 6064×3412 rows.
- [驗] `+44` = 2 when the output pixel rate is above 150 Mpx/s (UHD, FHD100/120), else 1 (cfg45 always 1).
  `+F0` = 4 (general / HdmiRec). `+80/84` = 9/10. `+30` = the mode's nominal rate.
- [驗] Every stock MOV mode runs at or above its carrier: 0 to +491 ppm.
  Sensor Lab today rounds VMAX up, which gives −7 to −135 ppm on C1. For MOV, VMAX must round down.
- The candidates' FHD rows were computed on the FHD60 base (pid 105). On the FHD120 base (pid 113) the LV bytes equal
  stock (13 795 384; checked by hand with the tool's `Fw.lv_bytes`, not written to the JSON).
- [驗] A RAM route entry makes v5 pick the default display block +0x268 and log error 0x511. A ROM general entry picks
  +0x3F4 (UHD), +0x340 (FHD) or +0x388 (FHD100/120). An adapter at C043C290 gives the RAM clone the stock block.
  (Sensor Lab's CDNG entry today also lands on +0x268 instead of +0x460. It works live, but it is a fact to keep in mind.)
- [驗] Class: 101 / 115 → 4 (MOV), 171 → 8, 74..79 / 130 / 199 / 361 → 0. Bit 4's only reader is FUN_c03a6db8 →
  FUN_c039dde8 → `FUN_c030c980(ctrl, 3)`. Class 0 reaches the same 3 (decomp). The free mapping id 115 is in the MOV range.
- [驗] Candidates with no broken rule and inside the stock MOV envelope: C1/C1b UHD full width (z 1595, raster 3888×2184,
  the same as stock UHD), C2/C2f FHD from 3×3 (z 1062), C2b FHD from 2×2fast (z 1594), C3b UHD from a 4032×2268 crop at
  12fast. C3 (the same crop at 14-bit AD) breaks no rule, but it is outside the envelope: no stock video mode is 14-bit.
  Expected failures were caught: X1 (14-bit full width tops out at 22.48 fps), X2 (window 3840×2160 < cut raster
  3856×2170), X4 (anisotropic 2×3). X3 (FHD from 1×1, z 3186) breaks no rule, but its zoom is past every stock `+60`.

## 沒測什麼 (not tested)

- Nothing ran on the camera. No MOV canvas from this tool was ever fed to MovSigProcess, the ISP, the encoder or the
  recorder. The rules are what stock does; they are not limits that were measured.
- The LV budget is FUN_c0435588's sum only. Which allocator uses the per-kind max, and when, was not traced.
- v5 was run with an empty cfg (+0x16 / +0x46 / +0x50 = 0). EIS and the +0x50 branch were not run.
- Consumers come from the decomp text (the regex parse of FUN_c0434ef8 / FUN_c01d1630 and grep for callers).
  Calls through function pointers and Thumb code that the decomp missed are not covered. Other code that tests pid
  numbers (not through FUN_c043a1c8) was not searched exhaustively.
- The encoder size: the decomp shows FUN_c043d368 passes 3840×2160 for "UHD" keys, else 1920×1080, into the LV mode
  at the ctor. The runtime path that passes the size for the current entry was not traced.
- The meaning of cfg[0x25] / [0x26] / [0x45] (HDMI out, HDMI rec, the FHD 60p-read table) is only guessed.
- The candidate rates use isp-lab's quality.py and the apply unit's VMAX range. No frame cadence was measured.
