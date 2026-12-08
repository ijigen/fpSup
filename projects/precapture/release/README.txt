================================================================
 PreCap  fpSup-PreCap v0.2.0
 SIGMA fp Ver.5.02 only -- Loader v4 card
================================================================

WHAT IT IS

  Pre-capture for Still Continuous shooting. Hold the trigger (Shutter
  Half-Press, or optionally the AEL back button) and the camera silently
  buffers recent frames in RAM without writing to the SD card. Press the
  shutter all the way to save those buffered frames ahead of the live
  burst in exact chronological order. Release without pressing full
  shutter and the buffer is discarded cleanly -- zero files written and
  zero file-number skips.

  - Default state: OFF on fresh install. Enable it from the fpSup menu.
  - All settings are saved automatically inside PreCap_v0.2.0.BIN across
    reboots.
  - 100% silent while pre-capturing (no trailing shutter click on release).
  - Reduced screen distraction: suppresses 18 Hz capacity-counter OSD
    flicker while buffering. For the cleanest Live View, also set the
    camera's own "Shutter Blackout" setting to OFF.

SETTINGS (fpSup > PreCap)

  With \fpSup\UI\PRECAP.BIN installed (single-page settings sub-page):
    PreCap     : Off / On                      (default: Off)
    Frames     : 4 / 6 / 8 / 10                (default: 6)
    Rate       : 4 / 6 / 10 / 18 fps           (default: 6 fps)
    Trigger    : Half-Press / AEL              (default: Half-Press)
    Timeout    : 10 s / 30 s / 60 s            (default: 30 s)
    Drive Mode : High Only / All Cont          (default: High Only)

  Without \fpSup\UI\PRECAP.BIN (single-file fallback):
    PreCap automatically adds 4 compact rows directly on the fpSup Home
    page (PreCap, PreCap Frames [4/6/8], PreCap Rate [4/6/10 fps], and
    PreCap Trig [S1/AEL]).

CHOOSING RING DEPTH (Frames)

  The fp has 518 MiB of Still RAW buffer RAM:
    - 14-bit DNG : 6 frames (default) is ideal; 8 is the safe max.
                   Avoid 10 in 14-bit DNG (can stall burst or fall back
                   to uncompressed 51 MB DNG).
    - 12-bit DNG or JPEG-only : 8 to 10 frames are safe.
    - RAW+JPEG uses the same RAW pool budget as RAW-only.
    - If Fill Light or HDR is enabled, stick to 4 frames.

WHAT TO EXPECT

  - Still Continuous only (High Speed by default, or High/Med/Low when
    Drive Mode = All Cont). Single shot and CINE modes are untouched.
  - Discarding pre-capture frames does NOT advance SDIMxxxx file numbers.
  - Pressing PLAY, MENU, or MODE while buffering aborts pre-capture cleanly.
  - Entering and leaving pre-capture still switches the sensor between
    60 fps Live View and 18 fps continuous readout (hardware constraint
    of full-resolution 24 MP capture).

INSTALL

  Full install (recommended -- dedicated settings sub-page):
    1. Copy PreCap_v0.2.0.BIN into \fpSup\ on your Loader v4 card.
    2. Copy UI\PRECAP.BIN into \fpSup\UI\ on your Loader v4 card.

  Minimal single-file install (Home-page fallback rows):
    1. Copy PreCap_v0.2.0.BIN into \fpSup\ on your Loader v4 card.

  Remove the file(s) from the card to return the camera to stock.

VERIFICATION

  Offline: 30 Unicorn emulation tests against Sigma fp Ver.5.02 ROM
  (entry contract, all 7 hooks, ABI/callee-saved register preservation,
  code-integrity & post-capture UI checks, dynamic ring 4/6/8/10 & rates,
  frame-0 defer-drop, 3-state machine, zero-leak silence, 18 Hz flicker
  skip, AEL trigger, All-Cont routing, self-writeback persistence &
  file_is guards, flagship FT_PRECAP + fallback UI, zero-collision audit
  across all 17 official Loader v4 sups, and byte-for-byte build
  reproducibility).
  Hardware: tested on SIGMA fp Ver.5.02 with Loader v4 card (2026-12-08) —
  7/7 hooks loaded cleanly, settings persistence, mode switching, pre-capture
  shooting, and repeated power cycles verified.

REPORTING

  SIGMA fp Discord, https://discord.gg/XeFK5zNZpT -- say PreCap.
  This is unofficial firmware modification. Use at your own risk.
