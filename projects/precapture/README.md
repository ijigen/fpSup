# PreCap — Pre-Capture for Sigma fp (Loader v4 sup)

`release/PreCap_v0.2.0.BIN` (plus optional `release/UI/PRECAP.BIN` for the dedicated settings sub-page) is a Loader v4 fpSup for **SIGMA fp Ver.5.02**.

## What it does

In Still Continuous drive mode, holding the trigger (Shutter Half-Press or optional `AEL` back button) pre-buffers frames into a configurable ring instead of writing them to the card. Pressing the shutter all the way (`S2`) commits the buffered frames to the firmware enqueue ahead of the live burst in strict chronological (FIFO) order. Releasing the trigger without pressing `S2` discards the ring cleanly — **0 files written and 0 DCF file-number skips**.

### Highlights in v0.2.0
- **100% Silent Pre-Capture (Zero Trailing Click)**: Hooks `SRec_post_0x2C` (`0xC0381824`) instead of the async consumer, suppressing shutter-sound messages throughout both `PRE_ACTIVE` and `PRE_DRAINING`.
- **18 Hz OSD Flicker Suppression**: Hooks `RecCapacityOsdUpdater::Update` (`0xC0452754`) while pre-capturing to eliminate per-frame OSD capacity-counter redraw churn. *(Tip: also set the camera's stock **Shutter Blackout** menu item to **OFF** for the cleanest Live View.)*
- **Configurable Settings & Safe Self-Writeback Persistence**: Ships **OFF by default** on fresh install. Settings persist in-place inside a checksummed 32-byte `pc_cfg` block at file offset `0x38` (guarded by `svc->file_is(..., 48)` + idle/busy checks + uncached alias + `dcache()` + read-back verification).
  - **Flagship UI (`\fpSup\UI\PRECAP.BIN`, `svc >= 6`)**: One clean `SL_ROW_JUMP` row (`"PreCap"`) on the fpSup Home page with live summary (e.g. `OFF`, `ON 6f/6fps`, `ON 8f/10f AEL`), opening a single-page `Y5_1` settings menu (`FT_PRECAP`) for all 6 options:
    1. **PreCap**: `Off` / `On` (default `Off`)
    2. **Frames**: `4` / `6` / `8` / `10` (default `6`)
    3. **Rate**: `4 fps (250 ms)` / `6 fps (167 ms)` / `10 fps (100 ms)` / `18 fps (55 ms)` (default `6 fps`)
    4. **Trigger**: `Half-Press` / `AEL` (default `Half-Press`)
    5. **Timeout**: `10 s` / `30 s` / `60 s` (default `30 s`)
    6. **Drive Mode**: `High Only` / `All Cont` (default `High Only`)
  - **Graceful Single-File Fallback (`PreCap_v0.2.0.BIN` alone or `svc v5`)**: Automatically registers 4 compact Home page rows (`PreCap`, `PreCap Frames`, `PreCap Rate`, `PreCap Trig`) with zero extra UI file required.
- **3-State Machine + Frame-0 Safety + Zero-Deadlock Locking**:
  - Replaces v0.1.4's sticky `P_SWALLOW` with `IDLE / PRE_ACTIVE / PRE_DRAINING / COMMITTING` + `HIGHCONT_end` (`0xC038F738`) + `XC_MovRecFunc::GetState()` check — zero lost first frame after AF-never-locked release and zero leaked trailing frames.
  - Defers frame-0 drops (`[r4, #0x16] == 0`) to prevent the stock `0xC038F1D0` NULL dereference.
  - Replaces the single-core `SWP` spinlock with short CPSR IRQ/FIQ masks strictly around pure-RAM ring swaps (zero firmware calls under mask).
  - Auto-aborts cleanly on `PLAY` / `MENU` / `MODE` and refuses CINE mode (`is_cine != 0`) or uninitialized singletons.
- **Fixes 3 Critical v0.1.4 Memory/ABI Bugs**: Fixed `OFFS_STATE` missing `OFFS_CODE (+0x30)` (which let `P_KEEP` overwrite `row_set()`), fixed `r5`/`r7`/`r9` callee-saved clobbering across `stub_a`/`stub_b`/`disp_stub`, and moved UI/OSD workspace to dedicated `c_workspace` (2,048 B) instead of overwriting `precap_entry`.

## Safe Ring-Depth & DCF File-Numbering Guidance

Verified from Sigma fp v5.02 firmware disassembly (`MAIN_c0000000.bin`):
- **DCF File Numbering (`SDIMxxxx`)**: For `HIGHCONT` (`kind == 9`), `SRecRaw_next_frame` skips `FilePathMgrDcf`; file numbers are only allocated inside `XC_StillCreateYuv::Exec` (`0xC037C580`) — **strictly after** PreCap intercepts and discards buffered frames. Discarding a pre-capture ring **never advances `SDIMxxxx`**.
- **Class 10 RAW Pool Budget (518.12 MiB in STILL)**:
  - **14-bit DNG (~43.0 MB/slot)**: 9-frame hard ceiling (reserving 2 in-flight DMA slots + 1 lossless DNG compression scratch slot). **Default `6`** leaves 3 slots of post-S2 burst headroom; **`8`** is the safe maximum. Setting **`10`** in 14-bit DNG can stall the burst or fall back to uncompressed 51 MB DNG.
  - **12-bit DNG (~36.9 MB/slot) or JPEG-only**: **`8`–`10`** frames are safe (YUV allocates from Memory Class 9, so RAW+JPEG shares the same Class 10 budget as RAW-only).
  - *(Note: Fill Light / HDR / Tone settings allocate a second Class 10 buffer per frame, halving headroom — stick to `4` frames when those are active.)*

## Hooks (7 `SL_EXCL`, Zero Collisions with All 17 Official Loader v4 Sups)

| Site | Address | Stock Word | Patch | Purpose |
|---|---|---|---|---|
| A | `0xC038F0E8` | `0xE12FFF33` | `bl` | HIGHCONT sub-frame hand-off → YUV |
| B | `0xC038F174` | `0xE12FFF33` | `bl` | HIGHCONT main-frame hand-off → YUV |
| D | `0xC02DC108` | `0xEB00000A` | `bl` | KeyMon dispatch (S1/S2/AEL/abort) |
| S | `0xC0381824` | `0xEB009F55` | `bl` | `SRec_post_0x2C` enqueue (100% silent) |
| F | `0xC0452754` | `0xEB00F139` | `bl` | `RecCapacityOsdUpdater::Update` (18 Hz flicker skip) |
| E | `0xC038F738` | `0xEBFF9FB8` | `bl` | `RawStop` in `HIGHCONT_end` (drain close + defer flush) |
| C | `0xC03881E8` | `0xE92D4010` | `b` | `ContSpeedIsHigh` prologue (optional Med/Low Cont routing) |

## Layout

| Path | Description |
|---|---|
| `precap_abi.h` | Shared ABI: `pc_cfg` (`file+0x38`, 32 B), `pc_state` (304 B), hook addresses & constants |
| `precap.S` | ARM32 entry, 7 hooks, 10-slot dynamic ring, 3-state machine, IRQ-mask critical sections |
| `precap_ui.c` | Thumb `-fropi` UI (flagship `FT_PRECAP` + 4-row Home fallback) & safe self-writeback persistence |
| `build/build_precap_ui.py` | Builds `release/UI/PRECAP.BIN` (`Y5_1`-based single-page FT4S settings pack) |
| `build/build_precap_sup.py` | Compiles C, assembles ARM, runs stock/collision/layout checks, writes `PreCap_v0.2.0.BIN` + `build.json` |
| `build/test_precap_sup.py` | 30 Unicorn emulation tests covering ABI, hooks, ring, states, UI, persistence, reproducibility |
| `release/` | Shipped `PreCap_v0.2.0.BIN`, `UI/PRECAP.BIN`, `README.txt`, `ABOUT.txt`, `build.json`, `STATUS.md` |

## Build & Test

Requires `/opt/sigma/out/MAIN_c0000000.bin` (or `<repo>/out/MAIN_c0000000.bin`):

```sh
cd projects/precapture/build
python3 -B build_precap_sup.py --out ../release --with-ui --write-build-json
python3 -B -m unittest test_precap_sup -v
```
