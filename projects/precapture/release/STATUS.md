# PreCap release status — v0.2.0

For the Loader v4 release path (`fpSup/tools/merge-v4/build_catalogue_v4.py`).

**Product row:**

```python
'precap': dict(name='PreCap', sup_id='PCAP', file='PreCap_v0.2.0.BIN',
               summary=dict(en='Pre-capture for Still Continuous shooting: silent ring buffer (4-10 frames, 4-18 fps), dedicated single-page settings UI, persistent config.',
                            zh='靜態連拍預錄：靜音環形緩衝（4–10 張、4–18 fps）、專屬單頁設定選單與斷電保存。'),
               category='monitor', excl=[], author=AUTHOR, credits=[]),
```

`excl=[]` is verified against all 17 official Loader v4 sups (`LOADER`, `EarlyFlush`, `Stop-FX`, `UnlockWriter`, `Gyro2`, `DialFix`, `ScreenFlip`, `USB-Shell`, `Lossless`, `Desqueeze`, `TapToZoom`, `QS-Share`, `COL-Share`, `RAW-View`, `LUT`, `RES-Custom`, `SensorLab`): **zero hook collisions**.

| | |
|---|---|
| builder | `projects/precapture/build/build_precap_sup.py --out ../release --with-ui --write-build-json` |
| sup | `PreCap_v0.2.0.BIN`: **13,064 B**, `sup_id='PCAP'`, header `version=2`, `min_svc=5` (flagship UI uses `svc >= 6`, `ui_go` uses `svc >= 7`), `flags=SL_F_CACHED_OK`, `block=13,064 B` |
| sup sha256 | `055a7b9c9af9b5c6c15c7e12ad62e074e5a56b6839a1c93652cc3c9eb0369cbf` |
| UI pack (optional) | `UI/PRECAP.BIN`: **136,175 B** (`FT_PRECAP`, `Y5_1` single-page template, 16 vars, 21 texts) |
| UI sha256 | `67c41d5c32300e9833c82486dfd4e47cb043dac3ce04986db134832e3bc19ecf` |
| cave usage | **56 B** (7 × 8-byte `ldr pc, [pc, #-4]` veneers) |
| claims (`SL_EXCL`) | `0xC038F0E8`, `0xC038F174`, `0xC02DC108`, `0xC0381824`, `0xC0452754`, `0xC038F738`, `0xC03881E8` |
| offline tests | **30/30 Unicorn emulation tests pass** (`build/test_precap_sup.py`), byte-for-byte reproducible |
| hardware status | **v0.2.0 verified on SIGMA fp Ver.5.02 (2026-12-08)** — 7/7 hooks loaded, settings UI & persistence, shooting modes, power cycles |

## Packager Notes

1. **Returns `SL_KEEP (0)`**: the fpSup Home row(s), `FT_PRECAP` watchers, and hooks all live inside the sup block.
2. **Default OFF + In-Place Persistence**: fresh installs ship with `enabled = 0` (`OFF`) in the 32-byte checksummed `pc_cfg` at fixed file offset `0x38`. Settings save back into `PreCap_v0.2.0.BIN` only after verifying `svc->file_is(svc, path, block, 48) == SL_OK` while idle.
3. **Optional `UI/PRECAP.BIN`**: if `UI/PRECAP.BIN` is installed at `\fpSup\UI\PRECAP.BIN` (on Loader `svc >= 6`), PreCap registers a single `SL_ROW_JUMP` row (`"PreCap"`) with dynamic summary text opening the single-page `FT_PRECAP` settings UI (all 6 rows on one screen). If absent (or on `svc v5`), PreCap falls back automatically to 4 compact rows on the fpSup Home page.

## What v0.2.0 Changed (from v0.1.4)

### Critical Bug Fixes (v0.1.4 Audit Findings)
- **Fixed `OFFS_STATE` missing `OFFS_CODE (+0x30)`**: in v0.1.4, `P_KEEP[0..2]` mapped 48 bytes early and overwrote `row_set()` Thumb code on the very first pre-cap frame. Now `OFFS_STATE = OFFS_CODE + (precap_state - precap_entry)` and enforced at build time + verified by post-capture UI tests.
- **Fixed callee-saved register clobbers (`r5`/`r7`/`r9`)**: in v0.1.4, `stub_a`/`stub_b` clobbered `r5` (live `job*` at `0xC038F198`, causing an out-of-bounds heap write at `BLOCK + 0x1340` on every HIGHCONT frame even when OFF!) and `disp_stub` clobbered `r7`/`r9`. All 7 hooks now preserve every callee-saved register (`r4..r11, sp, lr`).
- **Fixed `PC_ROW_OFF = 0xA0` self-overwrite**: UI/OSD context and file I/O scratch now live in a dedicated 2,048-byte `c_workspace` region at the end of the block.
- **Fixed frame-0 `0xC038F1D0` NULL dereference**: when `[r4, #0x16] == 0` (frame 0), `stub_a`/`stub_b` defer drop into `P_DEFER_DROP` instead of freeing `JobDB` synchronously, flushing on frame 1+, `HIGHCONT_end`, or next trigger.
- **Replaced single-core `SWP` spinlock**: short CPSR IRQ/FIQ masks strictly around pure-RAM ring swaps; all firmware calls run unmasked (zero priority-inversion deadlock risk).

### Major UX Upgrades
- **100% Silent Pre-Capture**: moved sound hook from `0xC03817D4` to `0xC0381824` (`SRec_post_0x2C`), eliminating the trailing shutter click.
- **18 Hz OSD Flicker Suppression**: added `0xC0452754` (`RecCapacityOsdUpdater::Update`) skip while pre-capturing.
- **3-State Machine + `COMMITTING`**: replaced sticky `P_SWALLOW` with `IDLE / PRE_ACTIVE / PRE_DRAINING / COMMITTING` + `HIGHCONT_end` (`0xC038F738`) + `XC_MovRecFunc::GetState()` check — eliminates lost first frame after AF-never-locked release and prevents post-S2 frames from overtaking the ring.
- **Configurable Ring (4/6/8/10 frames), Rate (4/6/10/18 fps), Timeout (10/30/60 s), Trigger (S1 / AEL), OSD Badge, and All Continuous Drive Mode (`0xC03881E8`)** with latched per-session `P_SESS_KEEP_N`.
- **Safety Guards**: restored all StillRec singleton + `SSTACK` checks, added `!is_cine` guard, and auto-abort on `PLAY` / `MENU` / `MODE`.

## Prior Releases (Superseded)
- **v0.1.4**: fixed `P_SWALLOW`/`P_T0` overlap from v0.1.3; superseded by v0.2.0 (contains the 3 critical memory/ABI bugs above).
- **v0.1.3**: withdrawn (`P_SWALLOW` overlapped `P_T0` at `0x54`).
- **v0.1.1 / v0.1.2**: withdrawn (freeze bugs).
- **v0.1.0**: initial on-camera Loader v4 port (2026-10-27).
