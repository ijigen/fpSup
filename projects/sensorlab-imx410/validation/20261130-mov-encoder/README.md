# 2026-11-30 MOV encoder / muxer limits (offline only)

Question (Bei 11-30): "Is there anything CDNG can select that MOV cannot? CROP, EIS, RES, FPS: whatever CDNG can do,
MOV should do too." `MOV_DESIGN.md` v1 copied the stock limits (UHD / FHD only, stock carriers, no EIS, no RES).
This run checks which of those limits sit in code that runs on every MOV take, and what that code does with values
stock never uses. Design conclusions: `notes/MOV_DESIGN.md` §10.

No camera, USB, card or deploy was used. No product code was changed.

## How it was made

`python3 -B tools/mov_encoder_research.py` (about 1.5 s). Two runs gave the same `mov_encoder.json`
(sha256 `d7107ee8…0d49`). Tool sha256 `5ed3db66…8a28`.

- It runs the **original** routines of `out/MAIN_c0000000.bin` under unicorn. No instruction or table is patched.
  Only the 16 routines in `executed` may run. Every other call must be one of 5 stubs, or the run stops.
- The assert routine `C0011100` is a stub that records the assert and stops the run. On the camera it prints
  "Assertion failed" and then spins forever, so **ASSERT here = a freeze there**.
- The LV-buffer part (`lv_budget`) reuses `tools/mov_research.py`'s `Fw.lv_bytes` (the real `C0435428` + `C0435588`)
  on hand-made canvases.
- The EIS / CROP part reads `validation/20261130-mov-research/mov_profiles.json`. Its sha256 is in `sources`.
- Self-checks:
  - every stock size × rate must match its own row of the quality table, both halves;
  - the driver must give level 5.1 for stock FHD 29.97 ALL-I. That is the `level_idc` 51 in the SPS of the stock
    clips A001_037 / A001_040 (`research/imaging-hw/h264-10bit-audit-20261015`).
- Mutants, to show the checks can fail:
  - `--mutate qtable` sets row 9's H to 1088 in the emulator copy. The run stops: "stock FHD 29.97 did not match".
  - `--mutate level` feeds 20 Mbps to the level routine. The run stops: level 4.1 ≠ 5.1.

## Files

- `mov_encoder.json`: the whole result (addresses and values only, no decomp text).
- `console.txt`: the bounded console summary.

## Key results

### The size chain [驗]

The chain goes like this:

1. **SetMovRecSize** 2 / 3. `MenuItemMovieRecSize::v3` `C00A81E8` reads the table `C0742228` = {2: 1920×1080,
   3: 3840×2160}. With HDMI it copies the HDMI output size instead.
2. The user-setting data `0xC3074BE8` `+0` / `+4` holds that W×H. Two readers use it:
   - **(a) LV key.** `C0436B80` → key `+8` / `+C` → `C0437B48`, which gives `DCI4K` (4096×2160), `UHD` (3840×2160),
     `HD` (1280×720), and **`FHD` for every other size**.
   - **(b) MovClass params.** `C0389CA8` → params [0] / [1] → quality-table lookup `C0388680` (table `C0B9BA08`,
     2 × 13 rows of {W, H, class, rate, rate2, GOP code, -, -, kbps}) → `C06B0AE0` → SDK sizer `C070EED0` and start
     `C070F6D0` → descriptor `C07254E0` (W / H as 16-bit) → `C070B7A0` → codec registers → muxer (`tkhd` 16.16 from
     the config, `avc1` 16-bit `+0x1C` / `+0x20`, `avcC` copied from the encoder's SPS / PPS).

What `C0388680` does with sizes stock never uses:

| Input | Result | Examples |
|---|---|---|
| A stock W with a different H | **ASSERT = freeze** | 3840×1608, 3840×2560, 1920×800 |
| A W that no row has | falls back to row 6 of the half + a log line | 4096, 6048, 3240, 2880 |

- Row 6 is FHD 59.94 (238.5 Mbps ALL-I, 68.5 Mbps GOP). So the second rate field (`rate2` = 8, 59.94) and the
  bitrate no longer match the take.
- UHD 48 / 59.94 and FHD / HD 239.76 also fall back. Their rate has no row.
- The DCI4K key exists in firmware, but only in the HDMI RAW table `C0BE5450` (`DCI4K24`, pid 365 / mode 151).
  The general MOV table has no row for it.

### The rate chain [驗]

- The app rate enum goes to the SDK enum through `C06B1780`:
  - 1..4 → 1..4;
  - 6..11 → 5..10 (48, 50, 59.94, 100, 119.88, 239.76);
  - **5 and ≥ 12 → ASSERT (freeze)**.
- The SDK has exactly 11 rates (`C2EF6AA4`): 14.98, 23.976, 24, 25, 29.97, 48, 50, 59.94, 100, 119.88, 239.76.
  `C0725A38` returns 0 for anything else.
- Muxer timescale (`C0720C78`): 15000 / 24000 / 25000 / 30000 / 48000 / 50000 / 60000 / 100000 / 120000 / 240000.
  The sample delta is 1001 or 1000 (`C071E700`). An unknown enum falls back to 30000.
- So 43.665 fps has no SDK enum and no timescale. This is a firmware-table limit. The MOV container itself takes any
  timescale.

### The codec driver [驗 emulation; what the hardware does: 推]

- **Level** (`C070C098`, 300C020C bits 9..12). Its thresholds are H.264 Table A-1 up to **5.2**. There is no level 6.
  - Any frame ≥ about 3840×1920 with W ≥ 2048 is forced to 5.1 (below 50 fps) or 5.2.
  - So 6048×3402 would be signalled as 5.1, but its 80 514 MB is past the 36 864 MaxFS of every level up to 5.2.
  - FHD 239.76 matches no level and is forced to 3.2.
- **Stock maximum load.** The stock maxima UHD 29.97 and FHD 119.88 both run about 0.98 M macroblocks/s. The
  max over the 26 quality-table rows is 978 221 MB/s, which is about level 5.1's MaxMBPS (983 040).
- **Mode selector** (`C070D858`). It lists the sizes the SDK knows at high load, for example 1280×720 at 239.76 and
  3840×1920 or 2880×1920 at 29.97. Nothing on the list goes above about 1.0 M MB/s.
- **MB budget** (`C070BE68`). The constant behind it is 300 000 000. The value halves as the load doubles: UHD30 36,
  UHD60 18, 6K24 18, 6K30 14.
- Load against the stock maximum:

| Load | Cases |
|---|---|
| ≤ 1.0× | DCI 23.98 / 25 (0.85 / 0.88), 2.39 3840×1608 29.97 (0.74), HD 239.76 (0.88) |
| a little above | DCI 29.97 (1.06), 2.39 at 48 (1.19) |
| far above | UHD 48 (1.59), UHD 59.94 (1.99), 6K 23.98 (1.97), 6K 29.97 (2.47), FHD 239.76 (2.0) |

- **Work memory.** The buffers that depend on W×H (recon + ref + stream + one YUV422 frame):
  - 6K needs 1.42× stock UHD and DCI 1.02×.
  - In mode 5 ALL-I, the 128 MiB stream buffer is the largest part.
  - The pool that must hold them (`C03892D8`: pool 7, size 0xFFFFFFFE) has a size that is only known at run time.
- **SAR** (`C070C7B0`). The VUI aspect-ratio code is set only for 1440×1080 (16:9 flag) and SD sizes.
  - The muxer writes no `pasp` atom: no string, no constant in the code.

### The LV side [驗 emulation of C0435428 / C0435588 on hand-made canvases]

The boot-time kind-3 maximum is 79 100 656 B.

| Case | LV bytes |
|---|---|
| stock UHD30 | 54 710 616 |
| DCI 4096×2160 | 57 880 152 |
| 2.39 3840×1608 | 40 996 708 |
| **6K cut** | **133 589 320 (1.69× the maximum)** |

### EIS and CROP [驗 on the stock MOV rows]

- **EIS** (11 rows). It keeps the same mode and raster. It changes only:
  - visible `0x20` / `0x28` × 0.8 (3840×2160 → 3072×1728; the encoder then scales 1.25);
  - 4 flags `0x48 0x4C 0x54 0xA0` = 1. Through MovSigProcess they become cfg `0x74 0x70 0x78 0x7C`, then the ISP
    state `C31DF5D8 / D4 / DC / E0`, read by `C01D35F8 / C01D35D0 / C01D37C0 / C01D37F0`.
  - EisParamMgr `C042F700` hands the ISP (`C01D20D8`) the lens focal length and fixed constants
    (0.0524, 0.0698, 0.7, 1.0). It takes no pid or mode.
- **CROP** (13 rows). It is a different sensor mode: a 4176×2174 1×1 window for UHD, 2088×1174 2×2 for FHD. It also
  changes only the geometry words (cut raster, zoom 1023). The other words are the same as the non-CROP row.
  - EIS + CROP is different again: the full mode 7 with a 4816×2710 cut.

## 沒測什麼 (not tested)

- Nothing ran on the camera. No non-stock size or rate was encoded, muxed or played back.
- Codec hardware throughput is not measured. "≈ 1 M MB/s" is the stock maximum and the SDK's own lists, not a limit
  measured on the camera. The encoder control program (192 KiB at `C2EB4390`) is not emulated.
- Whether the control program turns the level code into `level_idc`, and the SAR code into `aspect_ratio_idc`, is
  inferred from the one matching stock SPS (FHD 29.97 → 51). Other sizes were not checked against a real SPS.
- The size of pool 7 (the encoder work area) is not known. So whether 6K's or DCI's work buffers fit is unknown.
- Only `C0388680`, `C06B1780` and the listed driver routines were run. `C070EED0` / `C070F6D0` / `C07254E0` were not
  run with non-stock sizes (the 2026-10-24 audit ran `C07254E0` at UHD / FHD only). Register fields that may cap W / H
  were not searched exhaustively.
- Where the muxer config's W / H comes from (past `C070F6D0`) and the runtime source of the LV output size (channel-0
  descriptor, `C0437630`) were not traced to their writers.
- EIS: how the ISP turns gyro angle into a pixel shift for a binned or cropped readout (does it read the canvas
  bin / zoom?) is not known.
- What MOV does when the sensor runs faster than the carrier (drop or encode every frame) is not known.
- The LV canvases for 6K / DCI / 2.39 are hand-made, not output of `core_mov_plan`.
