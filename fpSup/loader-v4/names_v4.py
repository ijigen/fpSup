"""The v4 sups' names on the card (the user 2026-10-25): each one's display name
(its header's, SupManager's and the fpSup page row's), its file base and its
version.  The card file is <base>_v<version>.BIN -- the version rides on the
file name; the core loads the newest of one name, SupManager shows
"<display> (<version>)" (sloader4.c cand_cmp, supmgr.c label).

Every builder and the merge page take the names from here.  SUPMGR.BIN,
LOADER.BIN, UI\\*.BIN and the data folders (RESCUS\\, LUT\\) keep their names."""

# sup_id: (display name, file base, version).  2026-10-25 (the user): the last v3
# release's, "test" dropped; the last digit +1 where v4 changed the code (the
# byte-identical ports -- Unlock Writer, Stop-FX, Early Flush, USB-Shell -- keep theirs)
SUPS = {
    'BKLT': ('LCD Backlight', 'Backlight', '0.1.0test'),
    # RCUS 0.1.8test (2026-12-14, Bei): 0.1.7's code; OG3.5K records 3456 wide (was 3464: 10-bit rows of
    # 4330 B, pink frames on a PC, no Lossless); rcd.py refuses non-word-aligned recorded rows
    # RCUS 0.1.9test (2026-12-23, Bei): core 5 -- an ASPECT 9 file carries its own live-view box and ratio (any shape,
    # not only 2:1); the frame-rate list takes the smallest class that covers the format's fastest rate
    # RCUS 0.1.10test (2026-12-23, Bei): the QS FPS row greys what the format's own rate table lacks, with the stock
    # page's ready-made colourings (a 50 fps cap: 59.94 is grey)
    # RCUS 0.1.11test (2026-12-23, Bei): the live view follows every format change at once, also when the stock value
    # under the format changes (OG4K -> S16 waited for the confirm in the QS)
    # RCUS 0.1.12test (2026-12-23, Bei): the S16 / OG4K / OG3.5K files list every half-press profile of their size (S16
    # showed the full frame while focusing); the core is 0.1.11test's
    # RCUS 0.1.14test (2026-12-23, Bei): every format sits on the stock FHD value (OG3.5K / OG4K were on UHD: 10 / 12 bit
    # refused on an SD card at the first try); 2:1 3.5K (OG2A1, Jose Hurtado) is built in.  0.1.13test also entered the
    # settings page again after a switch: a white screen on the camera, as 0.1.6's; out again
    'RCUS': ('RES-Custom', 'RES-Custom', '0.1.14test'),
    # LOSS 0.3.5test (2026-11-17): frames queued before their pixels (Sensor Lab fast AD x V3 1:1) go out uncompressed
    # instead of as stale images; never two tiles exactly across (LibRaw). 0.3.3test / 0.3.4test were diagnostic builds.
    # LOSS 0.3.6test (2026-11-17): rasters under 2 MiB (1024x678, 1024x1024, 1312x874 ...) are compressed -- the
    # engine keeps 1 MiB before the end of its room, so they get an own output of raw + 1 MiB (Bei: do B).
    # LOSS 0.3.7test: that payload copied by the firmware's DMA (0.3.6test, a test build, copied by CPU and lost
    # every third frame at 1312x874 ISO 3200).
    # LOSS 0.3.11test (2026-11-18): playback decodes a frame in ONE engine job with no bulk copy (the player's
    # buffers aligned to 1 KiB, the pixels into a spare buffer that takes the frame's place) and reads the next
    # frame file while the engine runs (C05C0EA0).  0.3.8test .. 0.3.10test: test builds on the way.
    # LOSS 0.3.12test (2026-11-18): a clip whose frames arrive slower than its frame rate (OG 4K from an SD card)
    # starts playing when the player's buffer pool is full, not at the player's own five frames
    'LOSS': ('Lossless', 'Lossless', '0.3.20test'),   # 2026-12-22: playback at another speed -- the file read ahead tells the volume the frame's place in the folder first, as C05C0C38 does (the open took 85 ms a file at 8x without it)   # 0.3.19test, 2026-12-22: counters only -- the file read ahead timed in two parts (open; read and close), the slowest file's number   # 0.3.18test, 2026-12-22: counters only -- a playback frame's time split by speed (engine start, header copy, file read ahead)   # 2026-12-20: playback at another speed -- the file read ahead follows the reader's step, the long start wait is 1x only   # 2026-12-19: room on the card follows the compressed sizes (frame_cap + free-space count)   # + Sensor Lab's 14400000/600661 frame rate read; slow = 1 % over; a held start stays held   # 2026-11-10: 14 bit (Sensor Lab 1:1 true 14)
    'ULWR': ('Unlock Writer', 'UnlockWriter', '0.1.0test'),
    'STFX': ('Stop-FX', 'Stop-FX', '0.1.0'),
    'GYR2': ('Gyro2', 'Gyro2', '0.2.1'),   # last release v0.2.0 (build 6, on main's releases/)
    'RAWV': ('RAW-View', 'RAW-View', '0.4.1test'),   # 2026-11-12: a COL-Share client (build_v4_rawview.py --cols); 0.4.1test (12-11): gain A / B via COL-Share api v4
    'FLIP': ('Screen Flip', 'ScreenFlip', '0.1.2'),   # 2026-11-10: the v4 task's stack 0x2000 (froze while saving on 0x1000)
    # DSQZ / TAPZ: the versions ports_jose.py makes of Jose's Loader v3 0.1.4test / 0.1.0test.  Since 2026-12-23 the
    # merge page offers his own Loader v4 files instead (Desqueeze 0.2.1, Tap to Zoom 0.2.0; tools/merge-v4/import_jose_v4.py,
    # snapshot v4-20261223-jose); those versions are his and are not built here.
    'DSQZ': ('Desqueeze', 'Desqueeze', '0.1.5'),
    'TAPZ': ('Tap To Zoom', 'TapToZoom', '0.1.1'),
    'SHEL': ('USB-Shell', 'USB-Shell', '3.4.0'),
    'FCAP': ('Early Flush', 'EarlyFlush', '0.1.0'),
    # 2026-11-07 (Bei): renamed and restarted at 0.0.1test for the first merge-page release; content =
    # SensorLab-IMX410 v0.7.39test / QS Container v0.3.8 (only the header name changes).  QSCT keeps its sup_id.
    # SL41 0.0.6test (2026-11-10): exact merges, 1x2 / 1x3 presets, first-frame purple fix, CinemaDNG 8 / 10-bit
    # SL41 0.0.7test (2026-11-15): the live view's frame rate drawn from SensorLab's own rate (never published)
    # SL41 0.0.8test (2026-11-16): the DNG BlackLevel value corrected (H_BLV: CRCT pedestal + 12-bit 1:1 truncation, data table)
    # SL41 0.0.9test (2026-11-17): the video clamp on for every recipe (14-bit 3:2 formats: the black stepped frame to frame)
    # SL41 0.0.10test (2026-11-17): the live view's frame-rate text drew only its first digit after MENU (text box lower than the font)
    # SL41 0.0.11test (2026-11-18): in-camera playback admits rasters up to 3968 x 2634 (OG 4K), not only up to stock DCI4K
    # SL41 0.0.12test (2026-11-19): a record within 0.5 % of 3:2 gets the whole LCD as its LV box (1616x1080 pinned the AF window to the top)
    # SL41 0.0.13test (2026-11-19): a pillarbox LV box (records narrower than 3:2: square, 4:3 ...) no longer pins the AF window to the top (hook C0686ACC)
    # SL41 0.0.14test (2026-11-19): the AF-frame hook works in the display's own units (D = 1024x682 measured), 0.0.13test's guard never fired
    # SL41 0.0.15test (2026-11-19, never released): the live view's frame rate has its unit again ("29" + ".97 FPS")
    # SL41 0.0.16test (2026-11-24): the live-view rate drawn like the stock bitmap (integer + point and decimals from
    #   stock digit images, "FPS" as text with a black edge, on the stock rows); no QS dial-guide box (Bei: it hid the picture)
    # SL41 0.0.17test (2026-11-25): its own text posts (menu summaries, the live-view rate) leave half of the GUI's 0x400-byte pending-text arena to whoever posts after them; what is held back is posted in a later GUI cycle
    # SL41 0.0.18test (2026-11-27): the QR tile finds its slot through QS-Share API 10 slot() (QS-Share 0.0.8+ keeps Sensor Lab's slots in its own table; the stock getter read the user's slots: no QR drawn)
    # SL41 0.0.19test (2026-11-27, Bei 2026-11-26: private icons): RECIPE / MB/s / QR name QS-Share's own title images (qss_recipe / qss_mbps / qss_qr; QS-Share 0.0.14test+ draws them, an older one keeps the text titles)
    # SL41 0.1.1test (2026-11-30, MOV v1, commit 32d6a61aa): froze the camera at MOV REC start (Bei 12-01); reverted, never
    # reuse 0.1.0test / 0.1.1test.  Bei 12-01: no MOV for now -- back to 0.0.19test (byte-identical, c226023e).
    # SL41 0.1.2test (2026-12-01, on 0.0.19test; QS-Share notes/SUBQS_STOCK_RETURN.md): the QR observer leaves what UIC drew this cycle (its own record rect) when it puts the shadow back -- no QR residue in the sub-QS tile
    # SL41 0.1.3test (2026-12-02, Bei 12-01/02): DESQUEEZE QS function (OFF / AUTO / CUSTOM WIDTH : HEIGHT in its sub-QS) -- the live view's display shape only; DNG, DefaultScale and playback unchanged; settings record SLQ2 v3 (v2 still loads, DESQUEEZE OFF)
    # SL41 0.1.4test (2026-12-03, Bei 12-03): DESQUEEZE sub-QS WIDTH / HEIGHT step +-1 on both dials (was rear +-10)
    # SL41 0.1.5test (2026-12-03, Bei 12-03): DESQUEEZE renamed ASPECT (non-1:1 formats, not anamorphic); its title is QS-Share's own image qss_aspect (QS-Share 0.1.9test+, an older one keeps the text title)
    'SL41': ('Sensor Lab-IMX410', 'SensorLab-IMX410', '0.1.5test'),
    # QSCT 0.0.4test (2026-11-24): a tile text the GUI would drop (its 0x400-byte pending-text arena full: the FPS value
    #   at the first QS open after boot) is held back and posted again; no blank posts at the first layout.  API 9.
    # QSCT 0.0.5test (2026-11-25): its tile texts leave half of the GUI's 0x400-byte pending-text arena to whoever posts after them in the cycle (stock, other sups)
    # QSCT 0.0.6test (2026-11-25, Bei: the original design): the stock QS page records are passed as they are; our tiles, keys and footer are objects of ours added to the page (no stock tile / key object / footer record edited)
    # QSCT 0.0.7test (2026-11-26, Bei 2026-11-25: our functions added the way stock adds a function -- new ids in the 8 stock tiles, stock-form frames / objects; 0.0.6test's overlay failed on the camera): text retry through a page event, no half-arena reserve, re-enable markers
    # QSCT 0.0.8test (2026-11-26, Bei: Sensor Lab's own CINE 8-slot table): the stock QS slot getter/setter calls (7 reads, 1 editor write) read / write a table of ours in CINE; the stock settings area is never written with our ids (save / QR placeholders removed); QR export/import and reset stay stock
    # QSCT 0.0.9test (2026-11-26, Bei after SS3670): the big value in the member's own drawText (inline font_menu_LB glyphs; Digits hidden: its drawImageLayout has no letters / x), the small line in the plain font, grey, the client's text as written; a development-only small-line probe (state words)
    # QSCT 0.0.10test (2026-11-26, after SS3671/72): small lines grey / yellow (QSC_T_APPROX) by the drawText colour field; the table answers the boot publish (built at the first replaced read); our value group also played on an id change into ours
    # QSCT 0.0.11test (2026-11-26, after SS3673): the tile member's clip ids no longer on its drawText locals (0.0.9's colour clip and 0.0.10's group clip were lost to the collision)
    # QSCT 0.0.12test (2026-11-27, after SS3676): the collection sets the 8 ids at once (app variable setter) so the first QS page is built on ours; our id event also plays the tile's grey at QSC_G (no stock grey left on our tile)
    # QSCT 0.0.13test (2026-11-27, after 0.0.12 MENU check): a stock id a registered function replaces is mapped to it in the table from every source (record, editor), so the collection sets our ids for FORMAT / DC / RES / FPS too; API 10 slot(k): a client reads QS-Share's table (Sensor Lab qr_tile)
    # QSCT 0.0.14test (2026-11-27, Bei 2026-11-26: private icons): own title images (RECIPE / MB/s / QR, cut from the stock title images) in the go file's image pack; a QSC_F_TITLE function that names one (qss_recipe / qss_mbps / qss_qr) shows it in its Icon01 (QS page and editor) instead of the text title
    # QSCT 0.0.15test (2026-11-27, Bei after SS3684): the editor's list strip gets 86x74 list images of ours (qss_recipe in the stock list face, qss_mbps in the title face, as stock menu_audio / menu_cine_resolution); the tiles keep the wide images (qss_recipe_qs / qss_mbps_qs, as stock menu_audio_qs); QR's one image serves both
    # QSCT 0.0.16test (2026-11-27, Bei: no added objects): the custom-QS editor's 8 text title objects (v0.3.6 String, S_TITLE) are no longer added -- title functions show their images; the editor page copy holds only stock records
    # QSCT 0.0.17test (2026-11-28, Bei: footer option B2; folds in the never-deployed 0.0.16test): the QS option strip is drawn in the stock footer's ten slots (our drawTexts in them, our groups / events on QSMode, the stock cursor) -- no object of ours in the strip (168 removed); same geometry as before
    # QSCT 0.0.18test (2026-11-28, camera 0.0.17test SS3689: FPS / RES / sometimes RECIPE lost their strip options): our QS_QSMode event replays the strip's frames after the stock Footer replay at every focus change (the 0.0.17test sentinel was coalesced away); the box's visibility in our Position frame
    # QSCT 0.0.19test (2026-11-28, survey H1 after probe2 measured R23-R26): the strip's frames are per id of ours, set to -1 when the focus leaves the id or QS is left on it (the stock FPS QS_EXCL21 form), so each entry fires its events after the Footer replay; no QS_QSMode replay; a QS_QSMode 0..48 event restores the stock slot / cursor size
    # QSCT 0.0.15..0.0.19test above: the merge-branch line (not released); 0.1.x below is the qs-uic2 line from 0.0.14test and replaces it
    # QSCT 0.1.4test (2026-11-30, branch qs-uic2 from 0.0.14test; 0.1.0..0.1.3test were the qs-uic branch from 0.0.3test):
    # the footer strip's 150 texts by frame (QSC_<role>I<j>, one per text, R28): with 0.0.8's tile frames no QS text is posted
    # QSCT 0.1.5test: burned (2026-12-01, emulator only, never on a card: the sub-QS by rebuilding QS_CINE through the private machine -- the GUI ignores a transition to the screen already up, FUN_c05dd528)
    # QSCT 0.1.6test (2026-12-01, notes/SUBQS_STOCK_RETURN.md): each tile's QSMENU (the stock value / grey events) shown at the stock ids only by the Icon02 id group, our grey / frame events on our member -- a tile back on a stock id after the sub-QS plays its stock value as at a build (the blank K)
    # QSCT 0.1.7test: burned (2026-12-02, emulator only, never on a card: the sub-QS echo -- each tile's frame flipped once more after open / close through the retry event; worse in EmuFP scenario subqs_change_return. sensorlab-imx410/validation/20261202-desqueeze/LOG.md)
    # QSCT 0.1.8test (2026-12-02, sensorlab-imx410/validation/20261202-desqueeze LOG "成因"): a buffer selection per tile text (frames 1..16) -- the GUI keeps a pointer to our buffer and skips an equal string, so 0.0.8..0.1.6test wrote a sub-QS return into the buffer still on screen (title / value residue after a value change in the sub-QS)
    # QSCT 0.1.9test (2026-12-03, Bei 12-03): own title image qss_aspect ('ASPECT', stock title letters) for Sensor Lab's ASPECT (was DESQUEEZE)
    'QSCT': ('QS-Share', 'QS-Share', '0.1.9test'),
    # 2026-11-08 (Bei): Andy_hal9000's rear-wheel decoder v6 (fpSup/dialfix/reference/v6); the v1-based
    # DIALFIX.BIN was never released.  "test" until the sup form has been on the camera.
    'DIAL': ('Dial Fix', 'DialFix', '0.2.1test'),
    # 2026-11-26: AF statistics tap (projects/fp-af-assist/aftap): the AF engine's three planes + H/L per
    # evaluation into a ring, pushed over EP83 by its own task.  Boots at level count; 0.0.2test reconnects USB once after boot (dev shell only).
    'AFTP': ('AFTAP', 'AFTAP', '0.0.4test'),
    # 2026-11-07 (Bei): the native COLOR list's added rows, shared by LUT / RAW-View (fpSup/colshare/DESIGN.md)
    'COLS': ('COL-Share', 'COL-Share', '0.0.2test'),   # 0.0.2test (12-11): api v4, the gain sites A / B
    # 2026-11-12 (Bei): LUT on the merge page (fpSup/lut/build_v4_lut.py)
    # LUT 0.1.2test (2026-11-18): the Blackmagic Design input converts -- sensor RGB with no matrix, Blackmagic Design Film
    # (what Resolve does with a camera that is not Blackmagic's); Extended Video is gone from the list
    # LUT 0.1.3test (2026-11-24): the picture follows the cube's Color matrix -- Off renders camera RGB as Rec.709, as
    # Resolve decodes the Off DNG it writes; until now every setting rendered as Standard (Off looks ~1/5 more saturated)
    # LUT 0.1.5test (2026-11-28): on CinemaDNG 12-bit with a LUT shown, RAW-View's gain rule (standby gain state 7,
    # bank 0 RAW_CORR 1x; sites 0xC0313244 / 0xC032F728, SL_EXCL): sensor saturation = tone 1918 = the cube's 1.0
    # LUT 0.1.6test (2026-11-30, Bei): a cube whose own input range reaches past CMAX (E^-1(top) > 1.067) is converted on
    # the axis z = linear / 8 (.JFT version 2, 8 at +60; others byte-identical); each set holds ten tables T_D (D = 1 .. 8),
    # hook B points the slots at the one for the firmware's own digital gain (RAW_CORR before 1x) and clears the tone key
    # LUT 0.1.7test (2026-11-30, Bei): an axis-8 conversion also fits the black point (weight 300) and 361 dark samples
    # (linear <= 0.1: greys, low-saturation colours) -- the fit had lifted the black ~6 codes; axis-8 .JFT version 3
    # (0.1.6test's version 2 is converted again); axis-1 conversions and files unchanged
    # LUT 0.1.8test (2026-12-02, Bei): per-LUT Input range -- fp latitude (default: a plain 0..1 3D cube is read as
    #   fp_finish_lut.py's file of it) / 0-1; its .JFT is <hex>_fp.JFT (fpSup/lut/fp_range.py, test_fp_range)
    # LUT 0.1.9test (2026-12-03, Bei): Blackmagic Design Film gets the Input range too (fp latitude default: 0..1 ->
    #   bmd-film(noise floor)..bmd-film(16) = 0.0362423..1.1896093); 0.1.8test read BMD as in file
    # LUT 0.1.10test (2026-12-03): settings page -- a list's OK / Right also tell the core (LC_Key 82 + row), which sets
    #   a field still unset: its row 0 could not be chosen (no change event for the current value; Gamma after -> BMD)
    # LUT 0.1.11test (2026-12-04): settings page lists' width -- the width objects follow the page's own LC_PopW (583)
    #   instead of submenu_width, which the firmware rewrites at every row focus from the last stock page's table
    #   (227 Chinese via MainY5: squeezed text, camera 12-04)
    # LUT 0.1.12test (2026-12-04, Bei): "Pocket 6K" mode, LCD side -- Blackmagic Design gets Gamma "Film Gen 4 (Pocket 6K)"
    # (global 8) whose one Color matrix is "Pocket 6K" (Gen 4 at 5600 K); the digital gain's tables follow the Pocket 6K curve
    # LUT 0.1.13test (2026-12-04, Bei): Film Gen 4 fills in its one Color matrix, Pocket 6K (no Setup required)
    # LUT 0.1.14test: void (12-04 white-balance draft card, projects/lut-sup/cards/20261204-lut0114-wbdraft-void) -- never reuse
    # LUT 0.1.15test (2026-12-07, Bei): the axis-8 (fp latitude) conversion's samples cover the mid tones (linear 0.01..1;
    #   validation/20261207-axis8-fit); axis-8 .JFT version 4 (version 3 files are converted again); axis 1 unchanged
    # LUT 0.1.16test (2026-12-07, Bei): the match % and the conversion's chart score shadows, mid tones and highlights
    #   (the ColorChecker at linear -5 -4 / -1 0 +1 / +2 +3 EV, the mean of the band means; validation/20261207-score-bands)
    # LUT 0.1.17test (2026-12-07, Bei "Gen4必須拿掉"): Film Gen 4 (Pocket 6K) gamma and the Pocket 6K matrix removed
    #   (0.1.12/0.1.13test reverted); a record saved with them reads as unset; 0.1.14..0.1.16test kept
    # LUT 0.1.18test (2026-12-09, Bei: stills LV darker than the JPEG): the gain rule (site A/B) decides CINE standby +
    #   CinemaDNG 12-bit from the camera's runtime state (CameraMgr applied copy, LiveViewModeMgr key), not the menu
    #   settings bank -- in STILL it ran and the JPEG got the digital gain twice (validation/20261209-lv-vs-jpg)
    # LUT 0.1.19test (2026-12-09, Bei "照初衷把所有模式的高光收回做完"): the gain rule in every CINE format (MOV,
    #   CinemaDNG 8 / 10 / 12-bit) with a LUT shown, standby -- step 1 of HIGHLIGHT_GAIN_PLAN (recording, stills: later)
    # LUT 0.1.20test (2026-12-09): step 2 -- a CINE recording with the rule on (LUT shown at standby) takes the 12-bit
    #   rule too (the firmware's 3 / 5 / 6 -> 7): the recorded MOV keeps what the standby showed
    # LUT 0.1.21test (2026-12-09, Bei "修照相吧" / "本來就不該改變RAW"): step 3 -- STILL with a LUT shown takes the
    #   stills rule (1) at standby, RAW_CORR bank 0 1x + T_k, and the capture's bank-1 JPEG pass 1x; DNG untouched.
    #   On the camera its JPG still topped out early (~98 vs the LV's 161 at ISO 160 1/6 s) -> dropped, never committed
    # LUT 0.1.22test (2026-12-09): step 3 again -- gain states stock in STILL; the LV's bank-0 D picks T_k, 1x; the
    #   capture's two bank-1 JPEG writes pick T_k from the capture's D, 1x, ctx1 tone key cleared; DNG pass untouched
    # LUT 0.1.23test (2026-12-09, Bei "原廠增益本來就不可以亂改 那不是LUT該做的事"): the gain state is never changed
    #   (no CINE standby 7, no recording 3 / 5 / 6 -> 7); only the digital gain -> 1x + T_k (LV, MOV, stills' JPEG passes)
    # LUT 0.2.0test (2026-12-10, Bei: 0.1.1test is the new starting point): 0.1.1test + the colour space / Gamma fixes
    #   (0.1.3test Color matrix in the picture, 0.1.4test Rec.709 model, 0.1.10test unset row 0 choosable) + Blackmagic
    #   Design Film (0.1.2test) + hot_update.py; none of 0.1.5..0.1.23test's gain / table / Input range / Gen 4 work
    # LUT 0.2.1test (2026-12-10, Bei: highlight window step 1 of 4, WINDOW_DESIGN_20261210.md): 0.2.0test + 0.1.23test's
    #   gain machinery (digital gain 1x + T_k: LV, MOV, stills' JPEG passes; DNG pass untouched) + axis-8 conversions
    #   (0.1.6 / 0.1.7 / 0.1.15) + CINE standby on CinemaDNG 12-bit -> gain state 7 (0.1.18's narrow rule, Bei allowed);
    #   = the window's setting 0.  No Input range, Gen 4, score bands
    'LUT4': ('LUT', 'LUT', '0.2.8test'),
}

DISPLAY_MAX = 23      # sloader4.c struct sup disp[24]
FILE_MAX = 39         # sloader4.c NAME_MAX - 1


def display(sup_id):
    return SUPS[sup_id][0]


def version(sup_id):
    return SUPS[sup_id][2]


def file_name(sup_id):
    """'Gyro2_v0.1.0.BIN'."""
    _d, base, ver = SUPS[sup_id]
    return f'{base}_v{ver}.BIN'


for _k, (_d, _b, _v) in SUPS.items():
    assert len(_d) <= DISPLAY_MAX and len(file_name(_k)) <= FILE_MAX, _k
