# 2026-11-30 Sensor Lab 0.1.1test — MOV v1, offline only

Bei 11-30「直接做 B」: the recipe's readout really used for MOV (H.264) recording. Design: `notes/MOV_DESIGN.md`
(§11 = what was built and where it differs from the design). **Nothing here ran on the camera.** No USB, no deploy.

## What was built

- BIN: `qs/out/fpSup/SensorLab-IMX410_v0.1.1test.BIN` (empty settings record; the live session rebuilds it with
  `--settings-from` the card's own BIN). sha256 in `build.txt`. QS-Share stays 0.1.4test (unchanged code).
- `core/core.c` `core_mov_plan`: the 12 YUV-pipe words of a MOV profile ("scaled" pattern).
- `apply/ap_calc.c` `apc_mov`: the recipe gates. `apply/ap.c`: five new hooks, the MOV slot, the commit gates,
  `ap_mov_fmt / ap_mov_size / ap_mov_rate / ap_mov_check` for the UI.
- `qs/slqs.c`: FORMAT's MOV option, the RES / FPS / MB/s / FORMAT tiles in MOV.

### Hooks (5 new: 56 apply hooks + the clock gate = 57 claims; +40 B of the shared hook cave)

| Hook | Site / stock word | What |
|---|---|---|
| H_MOV | `C043BB00` `EB0004AC` K_BL | the general MOV REC route (bl FUN_c043cdb8, r6 = key): ours iff the running LV is this slot's MOV standby / record pid and key +0x24 = 0 |
| H_MOVX | `C043B988` `E92D4070` K_ENTRY | FUN_c043b988 itself: when key +0x25 / +0x26 / +0x45 send REC to cfg25 / HDMI RAW / HdmiRec / cfg45, the same rule (ours if ours runs, counted `mov_gap`) |
| H_V5GEN | `C043C290` `EB0003C0` K_BL | v5's general-table test answers 1 for our REC entry (stock display block, no 0x511) |
| H_MOVSBY | `C043B598` `EB00067E` K_BL | the movie standby (FUN_c043b408 → FUN_c043cf98 on 0xC0BE4990): ours in MOV only when the key matches what REC will build |
| H_V5SBY | `C043C0F8` `EB0003E6` K_BL | v5's movie-standby-table test answers 1 for our standby entry |
| H_VPRO / H_CANVAS / H_GS (extended) | — | mpid 78 / 79 → the stock MOV row of the key; only the 12 MOV words written; gain class 0 |

CinemaDNG-only hooks stay idle for a MOV pick (`picked` = 0x200 | slot, `pick_bits` = 0; the first-frame arm returns).

### Gates at commit (refuse = all stock, `AP_E_MOV` -12, detail `AP_MOV_D_*` in `ap.h`)
stock format MOV and settings +0xC ≠ 0; the stock movie size exactly 3840 × 2160 / 1920 × 1080 (quality-row guard: no
other size reaches C0388680); key +0x25 / +0x26 / +0x45 (HDMI / cfg45 / cfg25 routes) off; EIS off; CROP off; then the
recipe: 12-bit AD, ISP 1 × 1, isotropic sensor bin 1..3, 16:9 ± 0.5 %, window ≤ 6064 × 3412, zoom ≤ 1600, raster ≥
visible + (16, 10), the output's stock carriers (UHD ≤ 29.97, FHD ≤ 119.88), the VMAX floor at 0..+491.417 ppm over the
carrier, the MOV standby gate (`sok`), a 16:9 record, a stock general row for the key.

### HDMI / cfg45 / cfg25 (risk F3b) — solved offline, two ways at once
1. Standby is ours only when the LV key (refilled by FUN_c0436b80 from the settings for that very v3 call) says REC
   will take the general route with this slot's key; otherwise the standby is stock and REC is stock.
2. If a setting changes during standby without a new standby build (e.g. an HDMI cable), REC still follows the
   running readout on every one of the five routes (H_MOVX): never a switch ours ↔ stock. That take then records our
   readout as a general MOV take (HDMI / HDR state ignored for it) — counted in `mov_gap` / `mov_odd`.
The state getter is the firmware's own: FUN_c0436b80 run under unicorn maps settings +0xAC / `*0xC3033A50` / +0x180 /
+0x184 / +0x39C / +0x33D / +0x334 to the key bytes (KeyFillTests).

## User-visible changes (Bei must see these)
1. QS FORMAT: the fourth option **MOV** is no longer always grey. It is selectable when the current recipe passes the
   MOV gates at the stock movie size (UHD when the stock size is neither). Picking it switches the camera to MOV through
   the stock format setter (as the stock FMT tile does); dialling back from MOV switches to DNG and the RAW-bit depth.
2. In MOV the FORMAT tile reads **MOV**, small line **recipe** (our readout is live) or **stock** (refused: stock MOV).
3. In MOV the **RES** tile shows the stock movie size (**UHD** / **FHD**, small line 3840×2160 / 1920×1080) and does not
   dial (its strip shows only that size). The size is changed in the stock menu, not here.
4. In MOV the **FPS** tile shows the carrier the take records at (e.g. 29.97, small line **MOV**); its strip lists the
   output's stock rates (UHD 23.98 / 24 / 25 / 29.97, FHD the nine) and the dial steps through them (this also changes
   the CinemaDNG FPS selection to that rate). FPS FINE does nothing in MOV.
5. In MOV the **MB/s** tile shows "-" with small line MOV (the CinemaDNG data rate does not apply).
6. The live view in MOV: when the commit is accepted, standby shows our readout (as CinemaDNG standby does) instead of
   stock MOV's 3×3 standby; the half-press AF keeps our readout too (stock switches to a faster AF mode).
7. Not changed: the menu (Sensor Lab's rows stay locked in MOV, as before), the recipe tiles, QR, playback.

## Tests (offline)
See `TESTS.md` in this folder for the counts of the last run and the mutants.

- `apply/test_mov.py` (new, 28 tests): FormulaTests (the 6 stock scaled rows word for word, a 26 000-window grid against
  the research tool's formula, the v1 readouts, the refusals), KeyFillTests (FUN_c0436b80's offsets, FUN_c043b988's reads),
  CommitTests (the MOV profile = the stock row of the key + 12 words for every carrier, VMAX floor + ppm, every v1 case ×
  carrier accepted / C2 @ 100 refused, every settings gate, every recipe gate, CinemaDNG unchanged), RouteTests (the
  never-a-switch grid, other routes, stock standby keeps REC stock, CinemaDNG slot, CinemaDNG routes, magnifier, the old
  slot after a commit), FirmwareTests (v5 for REC and standby, LV bytes ≤ stock, gain class, CinemaDNG hooks idle),
  CheckTests (`ap_mov_check` = the commit's answer).
- `qs/test_slqs.py` `Tiles.test_mov_option_tiles_and_the_apply_selection` (new) + 8 slqs mutants.
- Harness fix (test only): `test_slqs.ap_firmware` marks the fake UI app's empty variable registry sorted — the stock
  quicksort runs away on 0 entries; QS-Share 0.1.4test's boot reached it (4 test_slqs errors at the branch's HEAD).
- Site: `wasm_info.json` regenerated (core.c changed; the wasm binary did not).

## EmuFP (looked at myself; `emu/walk*/`, script `emu_walk.py`, settings read `emu_settings.py`)
Kept: every step's `walk.json` (screen, QS focus, MV_* variables, the settings words); screenshots of walk2 and walk7 in
full, walk1 09..11, walk4 26..27, walk6 29 (the rest were looked at and dropped for size).
QS-Share 0.1.4test (Bei's record from `projects/qs-container/validation/20261130-v012-live/backup`), Sensor Lab
0.1.1test `--emu-no-lv` with Bei's record, Bei's camera settings + `camera-store-mov.bin` (FORMAT MOV, FHD, 29.97).
- walk2 `02-qs.png`: MOV / stock, RES FHD 1920×1080, FPS 29.97 MOV, MB/s "?" (the em dash is not in the value font →
  changed to "-" in this build), FORMAT strip 8bit 10bit 12bit MOV with MOV grey (Bei's 12B 1×1 at FHD needs zoom 3186).
  The F5 "one empty box" strip is gone.
- walk2 / walk3: FORMAT dialled out of MOV → settings format 1 → 0 through the stock setter (a post alone did not change
  it: walk1); the tiles return to DNG 12bit / RES 6K / FPS recipes.
- walk4: EmuFP's rear dial steps QS values down the list for RDIAL+ (not a Sensor Lab change).
- walk6 / walk7: in DNG, RES → FHD, RECIPE → 12B 3×3: MOV un-greys; MOV picked → settings format 0 → 1; FPS strip
  24..119.88, dial 29.97 → 48 → 50; RES does not dial; back to DNG works. walk6 showed FORMAT "stock" in MOV: the tile
  read an unstamped status struct (bug, fixed). walk7 (fixed build): FORMAT "recipe" = the MOV commit accepted in EmuFP
  (`27-to-mov.png`, `29-fmt.png`, `32-fps-dial2.png`); LOAD.LOG Sensor Lab 0x3D claims.
- walk7 finding: during MOV the FPS dial changed the stock rate (MV_FrameRate 3 → 4 → 5) but the settings object word
  +0x14 (what FUN_c0436b80 copies into the LV key) stayed 4 until the format went back to DNG. In the --emu-no-lv build no
  LV restarts, so the key's copy may only follow at an LV rebuild [推]. Standby and REC both read that same copy (the
  design reads what the firmware's route reads), so a stale copy gives a stock standby and a stock REC, never a switch;
  but whether our standby comes up after an FPS change in MOV is open (L1 / L5 check it).
- Not possible in EmuFP: the LV restart on our virtual mode (F4), the MOV standby picture, recording.

## 沒測什麼 (not tested)
- **Nothing on the camera.** No MOV take, no MOV standby with our readout, no encoder / muxer / player with our canvas.
- Whether a MOV take's sensor mode really stays the standby's (the REC-start mode switch of MOV is inferred from the
  tables and code order; L0 / L3 check it). The LV canvas pid read at REC start (`LV_MGR + 8`) is the standby's [推:
  c04368f8 runs v3 before c0437630 installs the new canvas].
- Whether settings changes during standby (HDMI plug, the stock menu) rebuild the standby (then the gap path H_MOVX is
  never needed) — not traced. The meaning of +0x25 / +0x45 / +0x47 is [推].
- The LV display path in MOV standby with our readout (profile 5 base + our preview words: the CinemaDNG standby design,
  never run in MOV), AF on our readout during half-press, the LV frame-rate text.
- Image quality (gain / NR / colour of the stock MOV row on a binned / fast readout), FOV match standby vs record
  (gated only by is169), audio / timecode, file sizes.
- The stock FMT tile's own behaviour when it is not replaced; the menu's format row; STILL ↔ CINE; boot straight into MOV
  with a MOV slot (the boot apply path in MOV).
- The format setter is called from the QS change event (as depth_set's setter is); its effect on the LV / encoder
  reconfiguration timing on the camera.
- Coexistence with LUT (bakes into MOV) and hdmi-raw-lab (H_MOVX runs before its C043BAB0 hook when ours runs).
- 14-bit AD, anisotropic bins, DCI / 2.39 / 6K, rates outside the stock carriers, EIS, CROP (all refused in v1).

## Live test plan (main session; each step only after the previous one is clean)
Every step: ListAgents broadcast "camera in use"; no USB during REC or playback; wait 12 s after a stop; `host/fpsh ping`
decides; on a freeze stop and report (no recovery loop). Deploy: read back the card's BINs, rebuild 0.1.1test with
`--settings-from`, delete the old SensorLab BIN, full read-back write, `ui_drive.py reboot`.
- **L0** stock, read only (Sensor Lab slot off or format DNG): MOV standby `LV_MGR+8` → pid (expect 5) and
  `IMAGER+4` → mode (expect 8). One stock MOV take via `rec_take.sh`; +12 s read again; LOAD.LOG claims (expect Sensor
  Lab 0x39 = 57).
- **L1** MOV standby only: DC HD, RES UHD, RECIPE 12B 1×1, FPS 29.97 (C1b), stock size UHD; FORMAT → MOV (QS, Bei's
  hand). Check: FORMAT small "recipe", sq_test 17 `mov` = 1 / `mov_sby` ≥ 1 / `mov_sby_stock` 0, `LV_MGR+8` pid = 76 or
  77, ping loop, LV picture and FOV. No REC.
- **L2** hooks armed, stock answer: format MOV with a recipe that is refused (FORMAT "stock"); one stock MOV take;
  `mov_picks` 0, `mov_gap` 0, clip normal. Proves the five veneers on the stock path.
- **L3** first real take: C1b UHD 29.97, `rec_take.sh` 10 s. Check ping; `mov_picks` 1, `mov_v5` ≥ 1, `mov_gap` 0,
  `mov_odd` 0; the clip 3840×2160, frames = duration × 29.97, ffprobe pts no dup / drop; FOV against a stock UHD take;
  the firmware log for 0x511 / 0x480.
- **L4** C1 (11b 1×1), C3b (S35 crop 11b), C2 (FHD 3×3) at their default carriers, one take each.
- **L5** every carrier of one UHD and one FHD case (incl. FHD 119.88 on C2f); C2 @ 100 must show "stock".
- **L6** edges: HDMI connected before standby (expect standby stock, FORMAT still "recipe"? — see open risk 3), EIS on,
  stock CROP on, boot straight into MOV, STILL ↔ CINE, the menu during standby, HDMI plugged during standby then REC
  (`mov_gap` 1 expected, no freeze).
- **L7** 30 takes of the default case (stability, not a single sample).
