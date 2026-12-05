# Lossless recording stops at the uncompressed capacity estimate

Investigation: 2026-12-05. Repository baseline:
`1a85a997bbbbc9869207fbcbfcc62b8a9373ed96` (AngusOfStockholm/fpSup).

**The stock firmware contains the hard frame-count stop described in the report.**
It calculates an allowance at clip setup, stores it in the recorder, and stops
accepting frames once its counter reaches that allowance. The inspected lossless
module does not replace that calculation or refresh the allowance as compression
saves space. Three long takes from the correct card match this uncompressed-capacity
formula to within one frame each (0.04 seconds). This strongly supports the
reported cause with both firmware and recorded-file evidence. A direct stop
log for those original stops remains unavailable.

**SpaceFix 0.1.1test has now extended recording beyond the original allowance
in three camera tests at OG3K, 10-bit, 25 fps.** The longest saved take is
8:02.80, versus an original allowance of approximately 5:27. All requested
frames completed, the first frame remained uncompressed, and Drew confirmed
normal Resolve playback. RecLog 0.1.0test successfully enables the native
post-recording text log. Neither module changes the remaining-time display.

The implementation remains experimental. Version 0.1.0 failed its capacity
test; 0.1.1 fixes a reproduced initialization-order bug, but its first long
test stopped before the predicted stock limit for an unresolved reason.
Later successes do not explain that stop. Automatic near-full stopping,
other resolutions and broader stability remain unverified. See Tests C–G.

## Reported symptom

With lossless enabled, the camera stops at the original uncompressed recording
estimate although roughly two-thirds of the card is still empty. Drew reports
the issue across resolutions. The supplied baseline is OG3K, 10-bit, 25 fps.
Drew identifies the installed module as **Lossless 0.3.15test**. A mounted
128 GB card's modules and three reported automatically stopped takes were
inspected below; its brand/model and a direct stop log remain pending.

For illustration, ignoring overhead: 90 GB free divided by 9 MB per raw frame
allows 10,000 frames. At 3 MB per compressed frame, that same count consumes
only 30 GB. A frame-count stop therefore leaves approximately 60 GB unused.
The compression ratio varies, so a fixed multiplier is not a robust remedy.

## Supplied clip: A001_309

Inspected the complete clip in `~/Desktop/A001_309` read-only.
**Drew stopped this take manually. It does not reproduce the automatic-stop
failure and its 260-frame length is not evidence of a firmware limit.**

| Measurement | Result |
| --- | --- |
| Frames | 260, filenames numbered consecutively 1–260 |
| Visible image / stored raster | 3008 × 2000 / 3024 × 2010 (OG3K) |
| Bit depth / frame-rate tag | 10-bit / 25000:1000 = 25 fps, consistent in all frames |
| Image duration from count/rate | 10.4 seconds |
| Audio | 48 kHz, stereo, 16-bit PCM; 10.448438 seconds |
| Firmware Software tag | SIGMA fp Ver.5.02.0.V91; does not identify the fpSup Lossless module version |
| First DNG | Uncompressed, 7,678,976 bytes |
| Remaining DNGs | 259 compressed; mean 2,918,028 bytes, range 2,690,048–3,141,632 |
| Actual DNG total | 763,448,320 bytes (763.45 MB, decimal) |
| Same count at first-frame size | 1,996,533,760 bytes (1.997 GB, decimal) |
| File-size ratio | 2.615×, including the uncompressed first frame; 61.76% fewer bytes |

All 6,216 compressed tiles have JPEG SOF3 markers (lossless sequential JPEG).
The recorded strip/tile byte ranges fit within every file. This is a structural
inspection, not pixel decoding or a guarantee of visual/frame integrity. File
sizes also exclude filesystem cluster padding and camera free-space reserves.

An independent accounting clue: `SPP_metadata.xmp` reports `TotalSize=1949740`.
Multiplying this value by 1024 gives **exactly 260 × the uncompressed first-frame
file size**, rather than the actual compressed total. This establishes that
the sidecar retains an uncompressed-equivalent size for this take. It does not
establish that the stop decision reads that sidecar field.

**Compatibility requirement:** Drew's Resolve workflow requires the first frame
to remain uncompressed. Preserve that existing behavior. Any capacity repair
must count its full allocation and support subsequent RAW fallbacks, rather
than assuming every frame is compressed. Do not rewrite the supplied files.

Reproduce the metadata audit (no serial-number or image-pixel extraction):

```sh
python3 -B projects/lossless-capacity/inspect_clip.py /path/to/A001_309 > projects/lossless-capacity/private/A001_309-audit.json
```

The per-frame audit is local under ignored `private/`. The recording date in
the files is 2025-12-05; it is recorded metadata, not the investigation date.

## Correct card: three successively shorter takes

Drew corrected the initial card identification and supplied the replacement at
`/Volumes/Untitled/CINEMA`. The earlier empty CINEMA directory was on the
**wrong card** and is not evidence that automatically stopped takes disappear.
The correct card contains all three long takes below. Drew believes these takes
stopped automatically. All operations on the card were read-only.

| Take | Saved frames | Duration at 25 fps | DNG file-size ratio | Predicted stock frame cap | Reconstructed free space after take |
| --- | ---: | ---: | ---: | ---: | ---: |
| A001_311 | 16,509 | 11:00.36 | 3.210× | 16,510 | 86.87 GB |
| A001_312 | 11,221 | 7:28.84 | 3.813× | 11,222 | 63.24 GB |
| A001_313 | 8,168 | 5:26.72 | 3.767× | 8,169 | 46.04 GB |

GB is decimal. Filesystem capacity is 127,832,031,232 bytes; measured free
space at the audit snapshot is 46,036,287,488 bytes. File-size ratios compare
DNG totals with the same frame counts at the uncompressed first-frame size;
they exclude cluster padding, directory allocation, audio and sidecars.

Every DNG filename, file size and allocated size was inventoried; all three
sequences are contiguous from frame 1. Six frames per take were sampled for
TIFF metadata and segment/JPEG headers: first, second, quarter, middle,
three-quarter and last. Samples agree on 3024×2010 raster, 10-bit, 25 fps;
first frames are uncompressed and the later samples contain 24 SOF3 tiles.
Audio durations are 660.411104, 448.891104 and 326.779104 seconds. This is a
file inventory plus sampled structural inspection, not full-frame decoding
or a claim that every compressed header/pixel was checked.

### Reconstructing the stock allowance

The common allocation unit inferred from DNG allocated sizes is 131,072 bytes.
Using the independently inspected stock instructions with this format:

```text
raw raster bytes = 3024 × 2010 × 10 / 8 = 7,597,800
per-frame estimate = round_up(round_up(raw raster bytes, 512) + 87,040,
                              131,072) + 128 + 192,000 / 25
                   = 7,741,056 bytes
fixed reserve = round_up(298, 131,072) + 128 + 3 × 131,072 + 64
                + 192,000 + 44 + 131,072 + 128
              = 847,724 bytes
predicted cap = floor((free space before take − 847,724) / 7,741,056)
```

The separate two-hour ceiling is higher than these space-derived caps.
Starting free space is reconstructed backwards from measured final free space,
adding each take's allocated DNG, WAV, sidecar and directory bytes. Total clip
allocations are 40,938,504,192; 23,633,199,104; and 17,204,117,504 bytes.
This assumes numerical recording order and no material unrelated additions or
deletions between/after takes. An earlier free-space read differed by one
131,072-byte cluster; its cause is unknown and it is far smaller than one
estimated frame.

**All three predicted limits differ from the saved frame counts by just one
frame (0.04 seconds).** The systematic one-frame difference may reflect
capture/closing bookkeeping or reconstruction; it does not independently prove
an off-by-one defect. Without a stop log, the precise branch actually executed
is inferred from this close agreement, not directly observed on the camera.

Take 312 is 67.969% as long as 311, versus 67.970% of reconstructed space left
after 311. Take 313 is 72.792% as long as 312, versus 72.796% of reconstructed
space left after 312. The shortening therefore closely follows remaining
space and repeated use of the initial uncompressed allowance.

Ignoring overhead and assuming stable compression ratio R, the next allowance
is approximately `(1 − 1/R)` times the previous allowance. At 3:1 that is
about two-thirds, not one-third. Measured ratios vary, and allocation padding
and audio explain why file-size ratios alone are not the exact predictor.

### Installed software and evidence scope

The correct card's `Lossless_v0.3.15test.BIN` matches the published 38,080-byte
artifact exactly (SHA-256 below). Its loader log shows loaded entries for
EarlyFlush 0.1.0, Lossless 0.3.15test, RES-Custom 0.1.7, Stop-FX 0.1.0,
SUPMGR, TapToZoom 0.1.1 and UnlockWriter 0.1.0test. No recording stop logs
were found in these take directories. Installed UnlockWriter is relevant to
reproducing the writer path, not evidence that it caused the symptom.

The three saved sequences provide no evidence of whole-take deletion at these
stops. Earlier speculation about failed metadata finalization is not needed
to explain the wrong-card observation. The upstream filesystem error-path
research describes a separate possible failure, not an observed event here.

Local evidence is stored under ignored `private/`: `correct-card-audit.json`,
three `A001_31x-file-inventory.json` inventories and copies of the XMP sidecars.
It contains the allocation model, assumptions, sampled headers, audio metadata
and module hashes. Source recordings and firmware remain local.

## Evidence verified directly in firmware 5.02

The supplied `FP__V502.bin` is 25,692,160 bytes, SHA-256
`c9fa76f32f523bb2dc9a3fbda39418c31573cab6a1aa5c56d28c371862066ed8`.
The existing pinned extractor passed both compressed-section checksums and four
address cross-checks. Extracted MAIN SHA-256:
`aaa5208a028d9c4aebb9cc8614add723d456e96b2a95914f433079954320e622`.

| Address | Observed behavior | Significance |
| --- | --- | --- |
| `C0378AE8` | Clip setup calls `C03A48E8` with argument 3 equal to 1. | Calculates the clip-mode capacity limit before recording frames. |
| `C0378AF0`, `C0378AF8` | Stores the return at recorder `+0x9C`; clears `+0x98`. | The frame allowance and counter are separate stored integers. |
| `C03A4A60` | Calls `C03A4B00` for estimated storage per frame. | Uses the format-size path, not measured compressed output sizes. |
| `C03A4A7C` | Calls the 64-bit division helper with available-byte budget and per-frame estimate. | Converts space into a frame allowance. The preceding code subtracts reserves from the media-space result. |
| `C03A4AB4`–`C03A4AEC` | Multiplies the constant at `C0BA0354` (7200) by native FPS, truncates, adds one, and selects the smaller allowance. | The two-hour/native-rate ceiling is separate from the space estimate. Exact frame arithmetic is `floor(7200 * native_fps) + 1`. |
| `C037A144`–`C037A150` | Compares recorder `+0x98` with `+0x9C`; continues past the limit block only if the counter is lower. | This is an actual recording gate, not merely the remaining-time display. |
| `C037A194`–`C037A1C4` | Logs the count/cap, clears the success flag and marks the count-limit condition. | The subsequent normal stop path receives the limit result. |
| `C037A4D0`–`C037A4FC` | Sets recorder stop flag `+0x78`; count-limit case supplies result 4 to `C0377210`. | Matches the existing lossless diagnostics' separate capture-limit classification. |
| `C037A578`–`C037A580` | Increments recorder `+0x98` by one on the normal non-kind-9 path. | The counter represents frames admitted by this producer path; it is not proof of durable files on the card. |
| `C0378B14`–`C0378B1C` | Passes the same stored cap into `C03A4D00`. | The allowance also enters clip setup; changing only the comparison is incomplete without auditing that consumer. |

`C03A4B00` rounds the format-size result from `C02DA770` to 512 bytes,
adds 87,040 bytes of header allowance, rounds to media allocation size, adds
128 bytes per file, and conditionally adds a rounded audio-per-frame term.
Constants at `C0BA0348` include 192,000 bytes/second of audio, 7200 seconds,
and the 128-byte entry allowance. This estimate precedes compression.

The upstream notes supply the wider context for directory preallocation:
the cap determines approximately `round_up(frame_cap * 128, cluster_size)`
bytes of clip-directory storage. Subsequent inspection of the exact 5.02 MAIN
found native directory extension: Thumb `C064E980` calls `C06507F8` when the
entry search needs another cluster. `C06507F8 -> C064F550` allocates and zeroes
one cluster, links it and flushes allocation metadata. Focused emulation executes
those last two native functions, including contiguous/noncontiguous extension,
no-space failure and failure propagation from their storage helpers. The
underlying media operations are stubbed; actual card durability is untested.

## Existing fixes address different limits

### Exact version match: Lossless 0.3.15test

The release is present in
`fpSup/tools/merge-v4/inputs/v4-20261118c/Lossless_v0.3.15test.BIN`:
38,080 bytes, SHA-256
`280f513395fad9a86ea85bc410f17b274e847d95b335f9bc89df7f42ab4ea61b`.
The repository artifact matches its release manifest. Subsequent readback from
Drew's mounted card also matches the artifact byte for byte.

The release README identifies source commit
`60ac49aa86b4879f37d2bcf3fb96bd6ceec8a02c`. Its entire `fpSup/lossless` Git tree
and the current baseline's tree are identical:
`5ad61eaeeaa5d2d81d67fab7813a800131da4fb2`. Both lossless source hashes listed
in the manifest also match the local files. The source inspected in this
investigation therefore corresponds to the documented release source, rather
than merely a similar or older implementation. A local baseline rebuild was
performed for offline checks; its bytes differ with this Mac's compiler. The
companion tests use the exact published Lossless binary, and the test package
does not replace it.

The 0.3.15test manifest and version notes say that the change buffers slow
in-camera playback before starting; recording is unchanged from 0.3.7test.
The recording hook list does not include the capacity estimator, cap storage,
or count-limit comparison identified above.

`fpSup/lossless/native/card.c`, `fpl_card_arrive`, explicitly sends the first
frame through the original enqueue path before compression, with a comment
explaining the reported Resolve compatibility requirement. Preserve this
existing branch when addressing capacity accounting.

### Separate buffer and cleanup fixes

- `fpSup/stopfix/`: releases discarded frame resources; it does not change the
  clip's capacity estimate.
- `projects/rec-core/fcap/`: FCAP, subsequently named Early Flush, changes the
  batch flush threshold from 128 files to 40. It prevents small compressed
  frames exhausting the roughly 94 available frame descriptors while waiting
  to fill a 64 MiB batch. It does not extend the clip's total frame allowance.
- The current lossless source uses the original recording preparation path.
  Searches of its C, assembly and builders found no replacement of the cap
  calculation or the identified count-limit comparison. Historical README
  sections describe superseded implementations; use code and the actual card
  version when designing the change.

## Camera Test C: 0.1.0test did not extend the allowance

Drew reported normal early boot/shutdown and short-take tests. The long take
then stopped spontaneously at 3:48, played correctly in Resolve and retained
the RAW first frame. The camera showed 3 minutes before, 2 minutes after.
Read-only inspection of the mounted card confirmed:

| Measurement | Result |
| --- | ---: |
| Take | A001_316 |
| Contiguous saved frames | 5,702 |
| Image duration at 25 fps | 228.08 s |
| Audio duration | 228.133771 s |
| Reconstructed starting free space | 44,154,093,568 B |
| Measured free space after take | 25,481,314,304 B |
| Stock predicted cap before take | 5,703 frames / 228.12 s |
| Stock predicted cap after take | 3,291 frames / 131.64 s |

The same one-frame difference as the original three takes means **this was
still the old cap**, not a successful extension. The minute-only display was
not a precise threshold: passing 3:00 did not establish that the fix worked.
The loader log lists all three SpaceFix hooks and its installed SHA-256 exactly
matches the delivered 0.1.0test. Six frame headers/segments were sampled, plus
all filenames/sizes inventoried; this is not full pixel decoding.

A definite implementation bug explains why the accounting could remain off:
constructor instructions at `C03772F8..FC` set recorder `+0xA0` to **13**.
The estimator hook runs at `C0378AE8`; only later, at `C0379150..54`, does the
firmware set that recorder field to **1** (CinemaDNG). Version 0.1.0test wrongly
required it to equal 1 during the earlier setup hook and disabled itself.
The original emulator fixture prefilled 1, hiding this ordering bug.

Version 0.1.1test authenticates the current request's kind instead: the native
caller checks frame `+4` at `C0377C90`, passes that frame into setup, and the
estimator receives its descriptor at frame `+0x10`. It checks the request at
`format-0x0C`. The recorder-kind check now belongs in the live write/debit guard,
after native initialization. It never writes the recorder-kind field itself.

The corrected regression executes the exact native constructor and late-kind
store. It failed against the old implementation (`active=0`, expected 1), then
passed with the fix. Tests also refuse credits before native setup completes,
for a non-CDNG request, or after a later mode change. This fixes a reproduced
bug; camera confirmation of the extended recording remains required.

Evidence and the copied small card files are local under
`private/test-c-20261205/`. No card files were changed.

## Test D: A001_317 with SpaceFix 0.1.1test

Drew reports another spontaneous stop and confirms normal Resolve playback,
duration **1:36:11**. Read-only inspection finds 2,411 contiguous DNGs at 25 fps:
96.44 seconds, exactly that timecode. WAV duration is 96.507104 seconds.
Six sampled headers retain OG3K 3024×2010, 10-bit, 25 fps; first RAW, subsequent
samples 24 lossless JPEG tiles with valid boundaries. All file sizes were
inventoried; only the first equals the RAW size. No full pixel decoding was done.

| Measurement | Result |
| --- | ---: |
| Free after | 16,925,589,504 bytes |
| Clip allocation including directory | 8,555,855,872 bytes |
| Reconstructed free before | 25,481,445,376 bytes |
| Predicted original allowance | 3,291 frames / 131.64 seconds |
| Actual saved count | 2,411 frames / 96.44 seconds |
| Average allocated bytes per second | 88.72 MB/s |

The before-space reconstruction differs from Test C's final snapshot by one
131,072-byte cluster, immaterial to the predicted frame count. It assumes no
material unrelated additions/deletions. The directory allocated 524,288 bytes.

The card contains only SpaceFix 0.1.1 (2,072 bytes, SHA-256
`324352671d71a5625bef71bacb30fdadbdf9c42b55aced8d334fcee300e949a4`);
LOAD.LOG confirms its three hooks. Installation alone does not establish that
runtime credits were accepted. Unlike Test C, this stop is 35.20 seconds BEFORE
the predicted stock limit. Capacity accounting, buffers, native allocation and
write errors remain alternatives; playback success does not distinguish them.
The higher write rate than Test C is a possible load difference, not proof of
a card-speed fault. Camera warning/error observations have not been supplied.
Evidence: ignored `private/test-d-20261205/`.

### Diagnostic handover: RecLog 0.1.0test

`reclog.S` calls the verified native `rec log-on` handler C04073C8, whose bounded
configuration copy C06B05D8 sets the post-recording log-file flag. There are no
new hooks, tasks, per-frame callbacks, capacity changes or AutoRun changes.
It declines if the expected native entry is absent or streaming/UART logging
callbacks are already configured. The native firmware writes the text file
after a completed take, normally `CINEMA/<clip>/<clip>_<date>.txt`.

The native end dispatcher C06B03A0 checks this flag before calling the file
writer. Existing project camera evidence for this command and file naming is
in `projects/open-gate/notes/HSW_240FPS_MODE12.md` sections 46, 51 and 53.1.
Native stop strings distinguish `cnt` (count allowance), `vmed` (media-side
reservation refusal), `vbuf` (frame descriptor exhaustion), and `mem` (failed
frame memory allocation), among others. This is diagnostic evidence, not a
request to bypass these safeguards. An increased cap in a stop log would also
show that SpaceFix actually credited frames on-camera.

Fresh build: `python3 -B projects/lossless-capacity/build_reclog.py --out <new-local-dir>`.
RecLog BIN is 164 bytes, SHA-256
`66b2652e04e425325a60edcfdf9870996bc493515288d1fe0c118f2f205a3bbd`.
Six `RecLogTests` pass (7.390s): real native enable/config-copy/end-dispatch,
file-on versus file-off and no UART, installed loader core, repeat entry/ABI,
conflicting callback and native-entry guards, deliberate broken-enable negative
control, and coexistence with SpaceFix plus the six installed modules other
than RES-Custom. File formatting/storage and scheduling are stubbed. Full
RES-Custom GUI/AutoRun envelope remains unverified. Camera log creation was
unverified at this handover and was subsequently confirmed in Tests E–G.

Next camera test: add only RecLog to `fpSup/`, keep existing SpaceFix 0.1.1 and
Lossless; normal restart, five-second manually stopped take, then unchanged
OG3K10bit25fps until spontaneous stop or TWO MINUTES, whichever comes first.
Let writing finish before power-off/card removal. Mount the card for log
inspection. With current free space the old allowance is approximately87.44s
before the short take; deleting files or changing settings invalidates it.
No need to fill the card. If the short take produces no text log, diagnose the
logger before more capacity trials. Roll back by removing RecLog and restarting;
a cold power cycle clears any native logging flag retained in RAM.

## Test E: A001_318 and A001_319 — first confirmed extension

Drew reports both new clips play normally in Resolve. Both native recording
logs are present and say `ui factor : Button` and stop reason `key`. All four
temperature statuses and battery status are `OK`. LOAD.LOG and exact BIN hashes
confirm RecLog0.1.0, SpaceFix0.1.1 and the unchanged Lossless0.3.15test loaded.
RecLog's on-camera file creation is now verified.

| Take | Saved frames | Duration at25fps | Predicted original allowance | Native requested/completed |
| --- | ---: | ---: | ---: | ---: |
| A001_318 | 142 | 5.68s | 2186 frames /87.44s | 142/142 |
| A001_319 | 3016 | 120.64s | 2123 frames /84.92s | 3016/3016 |

The longer take exceeded the original allowance by893 frames, or35.72s
(42.06%). This is positive evidence of capacity extension in this configuration,
not just recording past the rounded minutes displayed by the camera.
The manual-stop log does not print the final dynamic allowance or SpaceFix's
internal credit counters, so those values were not directly observed.

Measured final free space is6,132,334,592 bytes. Clip319 allocated10,303,832,064
bytes including its directory, audio, log and sidecar, reconstructing its start
space as16,436,166,656 bytes. Clip318 allocated489,160,704 bytes. The backwards
reconstruction assumes no material unrelated changes between takes. Its start
space is only two131,072-byte clusters below the preceding card snapshot,
consistent in scale with adding the diagnostic module and incidental metadata;
the exact source of those two clusters was not established.

All filenames/sizes were inventoried; both sequences are contiguous. Six
headers per clip were sampled: OG3K3024×2010,10bit25fps, first RAW and later
samples24 SOF3 tiles with valid boundaries. WAV durations5.755104s/120.720438s.
This is structural sampling plus Drew's playback confirmation, not pixel decoding.

Native logs identify UHS-I/exFAT. Clip319 averaged85.41MB/s of allocated data.
Its saved600 detail rows (1221 generated,600-row bounded log) show at least84
free descriptors and at most7 unfinished requests. These are bounds over the
SAVED rows only, not a complete per-frame trace; the native MB/s column should
not be treated as measured physical SD throughput under UnlockWriter.
The final summary confirms all3016 requests completed despite the last detail
row preceding final completion. Neither new log explains the earlier317 stop,
whose native log was never recorded. Do not retroactively label it a speed,
thermal, memory or patch failure without evidence.

Read-only evidence is in ignored `private/test-e-20261205/` (module hashes,
loader log, original native clip logs, file inventories and sampled audit).
No code change or card write was made. Next bounded low-space test can use the
remaining6.13GB, unchanged settings/modules, until spontaneous stop or60seconds;
the predicted stock allowance is31.68s before further space changes. Check the
native log if it self-stops. Graceful automatic low-space stopping remains
unverified; a manual stop does not establish that behavior.

## Test F: A001_320 — second confirmed extension

Drew stopped this take manually and confirms normal Resolve playback. The
card was inspected read-only:1533 consecutive DNGs at25fps=61.32s, versus
stockcap792frames/31.68s. It exceeded that allowance by741frames/29.64s
(93.56%). Native log says Button/key, req_cnt=fin_cnt=1533. Battery and all
four temperature statuses areOK. This is a second confirmed extension using
unchanged SpaceFix0.1.1, Lossless0.3.15test and RecLog0.1.0 (hashes and loader
entries verified), not a demonstration of automatic low-space stopping.

Final free space1,546,387,456 bytes plus clip allocation4,585,947,136 bytes
reconstructs starting space6,132,334,592 bytes, exactly the previous snapshot.
WAV duration61.371104s. Six sampled headers retain3024×2010/10bit/25fps,
firstRAW, subsequent24SOF3tiles with valid boundaries. All filenames/sizes
inventoried; no full pixel decoding. Native detail log546/600rows, minimum85
free descriptors and maximum6 unfinished requests among logged observations;
last row shows1533/1533 and zero unfinished. No exhaustion is indicated in
these observations. Clip317's unexplained early stop remains unresolved.
Evidence: ignored `private/test-f-20261205/`. No code changes/card writes.
Remaining validation: automatic near-full stopping and playback of that take;
keep RecLog installed to capture the reason. Current stock allowance is about
7.96s; compression savings may extend it, with duration dependent on the scene.

## Test G: A001_321 — long-take extension and playback pass

After Drew deleted313–320 himself, the preflight snapshot measured
63,123,095,552 bytes free and predicted8154frames/326.16s (5:26.16). Drew
reported5minutes displayed initially, no warnings seen so far (including prior
stops), then a manual stop at approximately8:08 with2minutes displayed after.
He confirms the clip plays and looks fine in Resolve.

Read-only audit finds **12,070 consecutive DNGs at25fps =482.80s (8:02.80)**.
The saved duration, shorter than Drew's reported elapsed time, is independently
supported by482.875104s of WAV audio and the native log's approximately483s
end timestamp. The report-time discrepancy is not explained; no missing
requested frame is indicated: native `req_cnt=12070, fin_cnt=12070, key`,
`ui factor : Button`, final detail row12070/12070,0unfinished. Do not equate
these counts with proof that no sensor capture could ever have been skipped.
Battery and four temperature statuses areOK.

Final free space29,375,856,640 bytes plus clip allocation33,864,417,280 bytes
reconstructs63,240,273,920 bytes at start,117,178,368 bytes above preflight.
The cause of this small difference was not established; use original allowance
range326.16–326.76s (8154–8169frames). Either value establishes an extension
of at least156.04s/3901frames, about47.75%, well beyond rounding uncertainty.
The current native RAW estimate is151.76s (2:31.76), consistent with the
reported2-minute display. Display correction is outside the present patch.

The clip directory allocated1,572,864 bytes, enough for this extended take;
this exceeds the1,048,576 bytes predicted for original8154–8169-frame directory
preallocation, consistent with the previously inspected native extension path.
Six sampled headers retain3024×2010/10bit25fps, first RAW and later24SOF3tiles
with valid boundaries. All filenames/sizes inventoried; no full pixel decoding.
The600 saved detail rows from4042 log events show min86 free descriptors and
max6 unfinished requests among saved observations only, not a whole-take bound.

SpaceFix0.1.1, Lossless0.3.15test and RecLog0.1.0 hashes and loader entries are
unchanged. Evidence: ignored `private/test-g-20261205/`. No code changes/card
writes. This is the third confirmed extension and first eight-minute test.
The premature-stop317 cause and automatic near-full stopping remain unresolved;
other resolutions and broader stability have not been camera-validated. Keep
RecLog installed for any future spontaneous stop; do not infer its cause from
successful later recordings alone.

## Experimental companion: SpaceFix 0.1.1test

**Power-cycle acceptance, 2026-12-05:** Drew confirms completing the ten-cycle
boot/power-off test discussed against section 6 of the project build rules.
Recorded as a user-reported camera pass for the current SpaceFix 0.1.1test
setup; the agent did not operate or observe the camera. This closes the
previously undocumented ten-cycle check. The separate older-build/other-card
transition check has not been explicitly confirmed by this report.

The implementation is a separate Loader v4 module. Keep the existing published
Lossless 0.3.15test and load `SpaceFix_v0.1.1test.BIN` alongside it. Remove the old
`SpaceFix_v0.1.0test.BIN`: both versions have the same module ID, so leaving
both files can select the old build. Its name
sorts after Lossless. No AutoRun or loader replacement is required for Drew's
existing Loader v4 setup. There is no separate recording menu control; it earns
no capacity when files remain uncompressed.

The companion changes three call sites, all claimed and journaled through the
existing loader:

| Site | Purpose |
| --- | --- |
| `C0378AE8` | Run the original setup estimate, then capture its native per-frame price, allocation unit and separate time ceiling. Return the original initial allowance. |
| `C03A5490` | Chain around Lossless and the final native writer. Observe the original and shortened file lengths; credit a reduction only after a matching successful byte-count result. |
| `C0374A38` | Apply already earned credits to the native byte-budget debit at `C03A4660`. This is a second limiting budget; changing only the frame cap would not suffice. |

The count gate itself remains intact. Every whole native frame-price earned
adds one frame to the cap, up to `floor(7200 * native_fps) + 1`. The initial
clip-directory preallocation remains stock; the native filesystem can extend
it as additional files arrive. Normal failure results and stop paths remain.

### Drew's 7/10 conservative policy

No resolution-specific compression ratio is guessed. The module reads the
firmware's own format price and actual card allocation size, and rounds BOTH
observed file lengths to that allocation unit before computing savings.

- Keep 5% of each measured saving.
- First withhold an additional **max(256 MiB, eight native frame prices)**.
- Credit only past successful submissions, never predicted future compression.
- Pending captures retain their original full-price allowance. The first RAW
  frame, later RAW fallbacks, unchanged lengths, errors, partial results and
  unexpected writer layouts earn no credit.
- Reset all credits for a new take. Preserve the native two-hour ceiling.
- Reject unsupported accounting inputs instead of inventing a substitute price.

The reserve comes out of recovered savings; it is not subtracted from the stock
initial allowance and is not a guaranteed free-space floor for RAW recordings.
These margins are an engineering interpretation of 7/10, not a calibrated
safety score or guaranteed free-space percentage. They deliberately leave some
capacity unused. This patch changes the stopping allowance; it does not promise
an accurate remaining-time display or correct the XMP raw-equivalent TotalSize.

### Offline evidence and remaining limits

`test_capacity.py` executes the actual C accounting policy against an independent
physical-byte ledger: eight tests cover variable sizes, 20 format/allocation
combinations, RAW fallback, failed reservation, reset and the time ceiling.
`test_space.py` executes the compiled companion, exact published Lossless BIN,
Loader v4 and selected exact 5.02 instructions under Unicorn. It covers entry,
claims, stock estimates matching the three real takes, both limits, a complete
small-budget take crossing its old limit, fractional frame rates, writer return
values, stack alignment, directory extension, error paths and hook restoration.
A deliberately removed debit hook is detected by the positive test assertion.
The final package's validation receipt records the exact results and hash.
The copied installed loader core and six modules are also exercised together.
The RCD profiles and AutoRun were captured at Test C, but the complete
RES-Custom/UI configuration still is not modeled: its profiles parse, then it
rejects the absent camera GUI state. That full-configuration test is retained as
an explicit expected failure, not counted as passed. Packaged AutoRun boot is
also unverified; the core is entered at its declared container entry.

This is instruction-level testing, not a full Sigma fp simulator. Compression
hardware output, media I/O, task scheduling and caches are not reproduced.
Even the native writer's successful return establishes submission, not durable
storage. Camera evidence now includes an eight-minute take, extended directory
allocation and Drew's reported ten-cycle power-switch test. Broader recording
and thermal behavior, automatic near-full stopping and the separate older-card
transition check remain unverified. The complete upstream UI
integration test is separately blocked by missing sparse-checkout dependencies;
the companion introduces no UI changes.

Source: `capacity.h`, `space.c`, `space.S`, `build_space.py` and the two tests.
Build from the repository root into a NEW local directory:

```sh
python3 -B projects/lossless-capacity/build_space.py --out projects/lossless-capacity/private/my-space-build
python3 -B -m unittest discover -s projects/lossless-capacity -p test_capacity.py -v
projects/lossless-capacity/private/venv/bin/python -X faulthandler -B -m unittest discover -s projects/lossless-capacity -p test_space.py -v
```

The builder requires the locally extracted, hash-verified fp 5.02 MAIN and the
repository's existing build helpers. Emulator requirements: Unicorn 2.1.4 and
the upstream Loader v4/Lossless test dependencies. On this Mac Unicorn fails
with SIGILL during memory mapping inside the sandbox; run the emulator outside
it. No firmware is bundled in the experimental package.

The staged camera test and rollback instructions accompany the locally built
package. These are RAM patches inside the running firmware, not isolated apps;
a bug can freeze the camera or damage an in-progress recording. Camera tests
are incomplete: Test C failed with 0.1.0; Test D stopped early with 0.1.1;
Tests E–G confirmed extension, including the eight-minute take. The agent did
not write the card or operate the camera. This source commit is not a release.

## Reproduce the offline inspection

From the repository root, use the existing pinned extractor:

```sh
python3 -B research/other/external/FP3K-technical-handoff-2026-09-10/tools/unpack_fp.py /path/to/FP__V502.bin --output projects/lossless-capacity/private/firmware
python3 -B projects/lossless-capacity/disassemble.py projects/lossless-capacity/private/firmware/MAIN_c0000000.bin 0xc03a48e8 0x318
python3 -B projects/lossless-capacity/disassemble.py projects/lossless-capacity/private/firmware/MAIN_c0000000.bin 0xc0378ad4 0x58
python3 -B projects/lossless-capacity/disassemble.py projects/lossless-capacity/private/firmware/MAIN_c0000000.bin 0xc037a13c 0x454
```

The helper uses Python's standard library and Apple command-line `clang` and
`objdump`. It validates the MAIN hash, checks that the generated executable
section exactly matches the selected bytes, and saves local disassembly and a
hash receipt. This is static disassembly, not ARM execution or camera testing.
Firmware, generated assembly, objects and disassembly stay in the git-ignored
`private/` directory. The analysis, inspection helpers, companion source and tests are new
public-tree files; firmware and recording evidence remain local.

## Upstream references

- [Recorder/audio audit](../res-lab/validation/20261004-raw14/RAW14_18P_RECORDER_AUDIO_AUDIT.md): cap storage and comparison.
- [High-rate research, sections 46.4, 52.1, 53.1 and 54](../open-gate/notes/HSW_240FPS_MODE12.md): estimate, directory preallocation and stop-reason strings.
- [Lossless diagnostics](../../fpSup/lossless/native/record_diag.c): event 5, result 4 classification.
- [FCAP](../rec-core/fcap/README.md) and [Stop Fix](../../fpSup/stopfix/README.md): separate fixes.

Some older codec notes call recorder `+0x98` a byte total. The count increment
and cap comparison inspected here show why that description must not be used
for this recorder path.
