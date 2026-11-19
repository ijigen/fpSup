# 2026-11-19 standby autofocus misses in Sensor Lab formats a hair narrower than 3:2 — Sensor Lab 0.0.12test

## What Bei saw (by hand, standby only)
- With Sensor Lab loaded, half-press AF misses in OG 3.5K / 4K / 5K / 6K; right in OG 1K / 2K / 3K. Card out: right.
- Same with 0.0.10test and 0.0.11test (they differ in 5 bytes of the playback limit).
- OG 3K "12b 1x1": wrong. OG 3K "12b 1x2": right. OG 3.5K "14b 1x1" <= 19 fps: wrong. Wrong right after power-on too.
- RES-Custom's 3.5K / 4K: right.

## Cause (firmware read offline, numbers reproduced; D = 1620x1080 and the AF frame position are inferred from the fit)
`apc_box` (apply/ap_calc.c, ported from isp-lab `isp_custom.py lv_box`, Bei 2026-10-27: the LV fits the record's shape,
one side touching) gave a record narrower than 3:2 the box `floor16(1080 a) x 1080`. OG 3.5K is 3584x2394 = 1.497, so
its box was 1616x1080. The firmware's AF-frame conversion (`FUN_c0686800`, writer `FUN_c06862b0` -> 0x30050010/18)
takes the picture to fill the LCD's width: imgH = 1080 * 1620 / 1616 = 1082 > 1080, the unsigned letterbox term
`(D_h - imgH + 1) >> 1` wraps, and the 16 x (60x60) evaluation window is pinned to the top of the frame.
The floor to 16 has no recorded basis (the nearest rule is about the ISP's visible raster; the LCD's 1620 is not a
multiple of 16). The split is the record's aspect, not the readout: OG 3K 1x1 is 1.497 too; 1x2 is 1.509, 2x2 1.5015,
RES-Custom's formats are exactly 3:2.

## Measured on the camera (read-only `mem get`; af_read.py, af_grid.py; *.json here)
Standby, pid 5, raster 2016x1344, `imager mode_now` MONIT1_60 in every case.

| state | visible | window (cell w, h, y0, x0) |
|---|---|---|
| 0.0.11test OG 3.5K 12b 1x1 (AF wrong) | 2000x1334 | 60, 60, **2**, 473 |
| 0.0.11test, same, visible still stock | 2000x1125 | 60, 52, **54**, 473 |
| 0.0.11test OG 3K 12b 1x2 (AF right) | 2000x1322 | 60, 60, **304**, 473 |
| 0.0.12test OG 3.5K 12b 1x1 | 2000x1125 | 60, 52, **309**, 473 |

The same arithmetic gives 304 for stock CINE standby. At a half-press the registers flip for ~70 ms to a 6x6 grid
(112x90 at 112, 20), identical in good and bad. 0x30050500 / 0x30050540.. stay 0.

## Fix: 0.0.12test
A record within 0.5 % of 3:2 gets the whole LCD, 1620x1080 (the 16:9 rule's tolerance). The LV is drawn up to 0.5 %
wider than the record's true shape (4 px of 1620 for 1.497). In `apc_box` and its reference `isp_custom.py lv_box`,
each with name / purpose / basis / cost; the narrower branch's floor-16 is marked "no recorded basis".
Bei 2026-11-19, 0.0.12test on the camera (sha256 910a3bf4..., his settings record): standby AF right ("準").

Tests: `tools/test.py full` PASS (all suites and all mutation runs); new asserts in test_apply
(`apc_display_host` swept +-0.5 % around 3:2 against isp_custom, and 3584x2394, 6032x4030, 3008x2010 -> 1620x1080,
3024x2004 -> 1620x1074, 2016x2016 -> 1072x1080). No new mutant was added for the snap.

## Prediction for AF WHILE RECORDING (not tested by anyone)
Same conversion, same box. Expected with 0.0.12test: OG 1K..6K and 16:9-class formats focus; square / 4:3-like formats
miss as in standby. Lower confidence for 4040-row 1:1 recipes: while recording the firmware uses the recipe's raw size
and Sensor Lab's record canvas words (preview bins, zoom, the x3 rule), not checked numerically.

## Not fixed / not tested
- Formats really narrower than 3:2 (square, 4:3-like DC): box still narrower than 1620, AF expected to miss.
- AF while recording; AF-C; face detection; the magnifier; HDMI; which formats Bei tried on 0.0.12test beyond his "準".
- The window after an LV restart on 0.0.12test (visible 1334) was not read back; 304 is computed.
- D, the picker pair and the AF frame coordinates were not read on the camera.

## 2026-11-19 H_AFBOX (offline only; not on the camera, version not bumped)
For boxes really narrower than 1620 (square, 4:3, 5:4, tall): a K_MID hook at C0686ACC (after FUN_c0686800 stores
imgH) writes the box into imgW / imgH ([sp+0x9C] / [sp+0xA0]) when the LV pair is the live slot's box, box_w < D_w and
box_h = D_h; not for 16:9 slots, playback, an inactive Sensor Lab. Design and basis beside the site in `apply/ap.c`.
`apply/test_af_box.py` runs the ROM's FUN_c0686800 (8 callees stubbed, listed in the file) hooked and unhooked against
`apply/af_model.py` (the model above, copied into the project): pillarbox windows land within 1 count of the true
position on both axes (square centre: stock y0 3 -> 305, true 305); letterbox / 1620-wide results are the ROM's bit
for bit. NOT tested: the camera; the callers (C06861B8, C0686364, C0686500) and the writer FUN_c06862b0 (the window is
the Python model's); S, D, the pair and the snapshot are test inputs; recording, AF-C, face detection, the magnifier,
HDMI; the inlined copy at 0xC022E7F4.

## 2026-11-19 0.0.13test on the camera: the hook was armed and did nothing
Deployed 0.0.13test (the section above). Square stayed pinned: SQ 2016x2016 12b 1x1, standby, window y0 = 4.
Read back: the pair (0xC375D85C / 60) = 1072 x 1080 as expected, but D = [[0xC3075230] + 0xC0] / + 0xC4 = **1024 x 682**,
not 1620 x 1080. The model's D had been inferred; it fitted the first three rows only because 1024 / 682 = 1.5015.
The handler's guard `box_w >= D_w || box_h != D_h` compared LV-buffer pixels with display units, so it always returned.
`base13.sweep.json` / `s1.sweep.json`: eight more unhooked rows (pair, D, raster 2016x1344, visible 1992x1328 read back
in each): OG 3584x2394 304, OG 3024x2020 1x2 304, HD 1920x1080 299, SQ 4032 / 2016 / 1344 4, S16 2096x412 230,
OG 6048x1346 243 (cw = ch = 60, x0 = 473 in all).

## 2026-11-19 0.0.14test (offline only): the hook in the display's own units
Rule (apply/ap.c, basis beside it): live slot, not 16:9, not playback, the pair is our box, [sp+0x9C] = D_w, D_h != 0,
and the firmware's own imgH >= D_h + 2 (its `(D_h - imgH + 1) >> 1` is right up to D_h + 1) -> imgH = D_h,
imgW = max(1, (box_w * D_h + box_h / 2) / box_h), the mirror of the firmware's imgH formula. Neither D nor the box's
pixel size is assumed. 1620x1080 on 1024x682 gives imgH 683: stock, bit for bit; 1616x1080 gives 684: corrected.
`apply/af_model.py`: D = 1024x682; ONE AF frame (945, 608) 124x124 on the 2016x1344 grid reproduces all eleven
measured rows (the three earlier ones and the eight above); nothing was varied per row. The frame is still fitted
(y 608 / 609 and sizes 122..125 fit equally), as are nx = ny = 0 and the divisor 2.
Predicted for the camera (standby, mode 8, raster 2016x1344, visible 1992x1328, D 1024x682), (cw, ch, y0, x0):
SQ 4032 / 2016 / 1344 (pair 1072x1080): unhooked (60, 60, 4, 473) -> hooked **(62, 60, 305, 456)**;
OG 3584x2394 (1620x1080): (60, 60, 304, 473) unchanged; HD 1920x1080 (1620x911): (60, 60, 299, 473) unchanged.
`apply/test_af_box.py` (12 tests): the ROM's FUN_c0686800 at D = 1024x682, 1620x1080 and 1920x1080 for eight boxes;
corrected windows land within 1 count of the frame's true corner; the rest is the ROM's; the eleven measured rows
through the unhooked ROM; `test_0_0_13_regression_...` fails on 0.0.13test's guard (mutant in test_apply's list).
Known and NOT fixed: the firmware places the frame's top-left by the display but sizes it by the image, so with a
narrower picture the window is not centred on the frame -- hooked SQ: one 124-px cell centred at x = 974 of 2016
instead of 1008 (-1.7 % of the width). Stock letterboxes have the same trait vertically (HD measured 299, not 304;
S16 230). Not tested: this build on the camera; the callers and the writer FUN_c06862b0; recording; AF-C; face
detection; the magnifier; D on HDMI; the inlined copy at 0xC022E7F4.

## Incidents during this work
- Shell stopped after `key MENU` over USB in OG 3.5K 12b 1x1 (camera normal; Bei power-cycled). Not reproduced, cause unknown.
- 2026-11-18: `\fpSup` held 33 BINs, Loader v4 takes 32, USB-Shell was dropped (see 20261118-og4k-play/LOG.md).

## 0.0.14test on the camera (2026-11-19)
Deployed (sha256 5124c087..., Bei's settings record), LOAD.LOG 0x38 claims, armed. Hook cave before 0.0.13test:
bump 0xC072E480 (2868 B free); after a boot with 0.0.13test 0xC072EB30 (1156 B free) -- the 1.7 KB difference
between two boots is not explained (not this hook's 8 B).
Standby window read with af_sweep.py (recipe set over USB, no half-press; canvas visible 2000x1125 on this boot):

| recipe | pair | window (ch, cw, y0, x0) 0.0.13test (hook inert) | 0.0.14test |
|---|---|---|---|
| SQ 4032 / 2016 / 1344 12b 1x1 | 1072x1080 | 60, 60, 4, 473 (visible 1992x1328) | 52, 62, **309**, 456 |
| OG 3584x2394 12b 1x1 | 1620x1080 | 60, 60, 304, 473 | 52, 60, 309, 473 |
| OG 3024x2020 12b 1x2 | 1620x1074 | 60, 60, 304, 473 | 52, 60, 309, 473 |
| HD 1920x1080 12b 1x1 | 1620x911 | 60, 60, 299, 473 | 52, 60, 304, 473 |
| S16 2096x412 12b 1x1 | 1620x316 | 60, 60, 230, 473 | 50, 60, 246, 473 |

(The two columns were read on boots with different standby visible sizes, 1992x1328 and 2000x1125; within a column the
controls keep their relation: HD 5 below OG.)  The copy at 0xC37CF974 is {cell h, cell w, y0, x0}.
Bei, by hand: square standby AF right ("正方形對焦是ok的").

NOT tested: the AF frame drawn on the LCD beyond Bei's use; an AF point moved to an edge; AF while recording; AF-C;
face detection; HDMI (another D); 4:3-like and tall custom DC on the camera (model and ROM emulation only); the
inlined copy at 0xC022E7F4 (flag byte 0xC3207200 read 0 in standby).  Known: a corrected pillarbox window is
~1.7 % of the width left of centre (the firmware places by the display and sizes by the picture).
