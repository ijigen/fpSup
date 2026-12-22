#!/usr/bin/env python3
"""Build the Loader v4 product snapshot the Merge v4 page reads.

    python3 -B tools/merge-v4/build_inputs_v4.py --out tools/merge-v4/inputs/v4-YYYYMMDD
    python3 -B tools/merge-v4/build_inputs_v4.py --out ... --only sensor-lab,qs-share   # some products only

Runs each product's own v4 builder (nothing is rebuilt by hand), copies the
outputs into a NEW directory and writes manifest.json in the format
build_catalogue_v4.input_products() checks (the same as merge-v3's snapshots):
every file's size and sha256, each product's sup and data files, and the
sha256 of every builder source.  Refuses to overwrite a snapshot.
"""
import argparse, datetime, hashlib, json, pathlib, shutil, subprocess, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent
FPSUP = HERE.parent.parent
ROOT = FPSUP.parent
sys.path.insert(0, str(FPSUP / 'loader-v4'))
import names_v4 as N                                     # noqa: E402  (file names, versions)

# product id -> (builder, its output relative to the builder's --out, extra args)
BUILDS = {
    'ports': ([FPSUP / 'loader-v4/ports.py'], 'fpSup'),
    'jose': ([FPSUP / 'loader-v4/ports_jose.py'], 'fpSup'),
    'loss': ([FPSUP / 'lossless/build_v4_lossless.py'], '.'),
    'flip': ([FPSUP / 'screenflip/build_v4_flip.py'], '.'),
    'rawv': ([ROOT / 'projects/rawview/build/build_v4_rawview.py', '--cols'], '.'),   # 0.4.0test: a COL-Share client
    'rescus': ([ROOT / 'projects/open-gate/build/res-custom-v4/build_v4_rescustom.py'], '.'),
    'slqs': ([ROOT / 'projects/sensorlab-imx410/qs/build_slqs.py'], 'fpSup'),
    'qsct': ([ROOT / 'projects/qs-container/build_qsct.py'], 'fpSup'),
    'dial': ([FPSUP / 'dialfix/build_dialfix.py'], 'fpSup'),
    'lut': ([FPSUP / 'lut/build_v4_lut.py'], 'fpSup'),
    'cols': ([FPSUP / 'colshare/build_colshare.py'], '.'),
}
# builders whose --out is the file itself, not a folder (build_colshare.py)
OUT_IS_FILE = {'cols': 'COLS'}
# product id -> files beside the sup it always needs (not a choice), relative to the builder's output
SUPPORT = {'lut': ['UI/COLOR.BIN']}
# product id -> (build, sup_id, data dir or None); the file is names_v4's
# <base>_v<version>.BIN (the user 2026-10-25)
PRODUCTS = {
    'res-custom': ('rescus', 'RCUS', 'RESCUS'),
    'lossless': ('loss', 'LOSS', None),
    'fcap': ('ports', 'FCAP', None),
    'unlocked-writer': ('ports', 'ULWR', None),
    'stopfx': ('ports', 'STFX', None),
    'gyro2': ('ports', 'GYR2', None),
    'raw-view': ('rawv', 'RAWV', None),
    'screenflip': ('flip', 'FLIP', None),
    'desqueeze': ('jose', 'DSQZ', None),
    'tap-to-zoom': ('jose', 'TAPZ', None),
    'usbshell': ('ports', 'SHEL', None),
    # 2026-11-07 (Bei): Sensor Lab-IMX410 and the QS container it needs, renamed QS-Share (sup_id QSCT)
    'sensor-lab': ('slqs', 'SL41', None),
    'qs-share': ('qsct', 'QSCT', None),
    # 2026-11-08 (Bei): Andy_hal9000's rear-wheel decoder v6 as a v4 sup
    'dial-fix': ('dial', 'DIAL', None),
    # 2026-11-12 (Bei): LUT, the COL-Share it needs (the COLOR list's rows; RAW-View 0.4 needs it too), and its looks
    'lut': ('lut', 'LUT4', 'LUT'),
    'col-share': ('cols', 'COLS', None),
}
SOURCES = [
    'fpSup/loader-v4/ports.py', 'fpSup/loader-v4/ports_jose.py', 'fpSup/loader-v4/build_v4.py',
    'fpSup/loader-v4/names_v4.py',
    'fpSup/fpsup-ui/fpui_stock.c', 'fpSup/fpsup-ui/fpsup_ui.c', 'fpSup/fpsup-ui/build_stock_section.py',
    'fpSup/lossless/build_v4_lossless.py', 'fpSup/lossless/native/menu_row4.c',
    'fpSup/screenflip/build_v4_flip.py', 'fpSup/screenflip/native/flip.c',
    'projects/rawview/build/build_v4_rawview.py', 'projects/rawview/build/build_v3_rawview.py',
    'projects/open-gate/build/res-custom-v4/build_v4_rescustom.py',
    'projects/open-gate/build/res-custom-v4/build_v3_rescustom.py',
    'projects/open-gate/build/res-custom-v4/ogc.c', 'projects/open-gate/build/res-custom-v4/ogc_files.c',
    'projects/sensorlab-imx410/qs/build_slqs.py', 'projects/sensorlab-imx410/qs/slqs.c', 'projects/sensorlab-imx410/qs/qrdec.c',
    'projects/sensorlab-imx410/core/core.c', 'projects/sensorlab-imx410/apply/ap.c', 'projects/sensorlab-imx410/apply/ap_calc.c',
    'projects/qs-container/build_qsct.py', 'projects/qs-container/qsct.c', 'projects/qs-container/qsc.h',
    'projects/qs-container/editor_data.py', 'projects/qs-container/editor_title.py', 'projects/qs-container/qs_page_data.py',
    'fpSup/dialfix/build_dialfix.py', 'fpSup/dialfix/dialfix.c', 'fpSup/dialfix/reference/v6/dial2_fast.S',
    'fpSup/dialfix/reference/v6/AutoRun.txt',
    'fpSup/lut/build_v4_lut.py', 'fpSup/lut/build_sup.py', 'fpSup/lut/checker_q20.bin', 'fpSup/lut/looks/make_looks.py',
    'fpSup/lut/native/lut4.c', 'fpSup/lut/native/lvb.c', 'fpSup/lut/native/jfit.c', 'fpSup/lut/native/conv.c',
    'fpSup/lut/native/import.c', 'fpSup/lut/native/cols.c', 'fpSup/lut/color_ui.py',
    'fpSup/colshare/build_colshare.py', 'fpSup/colshare/colshare.c', 'fpSup/colshare/colshare_ui.py',
]
VALIDATION = ('fpSup/loader-v4/README.md "已上線 sup 的 v4 第一次上機(2026-10-24)": all eleven load, '
              'menus and saving checked on the camera; recording (ULWR, Gyro2, Lossless compression) not yet.')
VALIDATION_OF = {
    'res-custom': ("projects/open-gate/build/res-custom-v4 2026-12-23: test_v4_rescustom.py 78 tests OK, 3 skipped (private raw-profiles.json / Jose's packages absent in the worktree); test_rcd_rowalign.py 8 OK; test_rcd_bitdepth.py does not run (its setUpClass fails on a missing NAME, in files this version does not touch). 0.1.8test = 0.1.7's sup file, byte for byte, under the new name, with OG35K.RCD recording 3456 wide (was 3464: 10-bit rows of 4330 B are not whole 32-bit words; the writer spaces rows 4332 B apart while the DNG header implies 4330 -- pink, slanted frames on a computer -- and Lossless refuses the raster). Changed in the file: canvas_rec +0x00 / +0xDC 3456, +0xF4 6048; canvas_pb +0x0C / +0xD8 / +0xF4 3456; nothing else. rcd.encode now refuses a recorded width whose rows are not 4-byte aligned at an offered depth (test_rcd_rowalign.py). The other four .RCD files are 0.1.5's bytes. OG35K.RCD is byte for byte the file of Jose Hurtado's 0.1.8j, which he recorded with on his camera 2026-12-16 with his own core (a patched 0.1.5): 8 / 10 / 12 bit, Crop Mode off and on, 29.97 fps to SD, read on a computer, Lossless compressing the 10 and 12 bit takes; three users reported the new file working on their cards (Discord 2026-12-17..21). Not checked: a take on Bei's camera with these bytes (this core + this file), black level per channel against the DNG tag, 30 frames, compressed = uncompressed, blank rows inside the crop, SSD, the other rates."),
    # 2026-12-14: LUT 0.2.8test + COL-Share 0.0.2test + RAW-View 0.4.1test go together (COL-Share api v4 owns the gain sites)
    'lut': ('fpSup/lut: 21 of 22 modules OK, each in its own process with nothing loaded from the root fpSup (2026-12-12, '
            'projects/lut-sup/validation/20261212-colshare-gain); test_jfit_two first_steps fails as in earlier runs (host fit, '
            'loads the root modules). mutate_gain.py: every mutant caught. 0.2.8test = 0.1.1test + colour space / Gamma / matrix '
            'applied, Blackmagic Design Film, curve-table axis 8 with exact window tables, the COLOR box as the brightness window '
            '0..-5 (live while the list is open), Strength on the settings page, axis-8 match % scored at its exposure, axis-8 '
            'highlight samples x 0.1, the gain stubs handed to COL-Share. On Bei\'s camera: 0.2.0..0.2.7test 2026-12-10/11 '
            '(settings lists, conversions, match % within 1 % of the host); these bytes 2026-12-13/14 with COL-Share 0.0.2test '
            'and RAW-View 0.4.1test: loaded (19 claims), its gain stubs registered with COL-Share. Not checked: the gain '
            'counters in live view with these bytes, the window measured on the LCD / in MOV / JPG, SSD, HDMI.'),
    'col-share': ('fpSup/colshare test_colshare 27 OK (2026-12-12; two stale tests updated: the box is the window since LUT '
                  '0.2.3test, LUT file-size bound dropped); mutate_colshare gain-* 9/9 caught. 0.0.2test = api v4: COL-Share claims '
                  'gain sites A 0xC0313244 / B 0xC032F728 (claim, then check), r0 veneers; A runs every client\'s gs in order, B goes '
                  'to the shown row\'s client. On Bei\'s camera 2026-12-13/14 with LUT 0.2.8test and RAW-View 0.4.1test: 26 claims, '
                  'both sites bl to its veneers, gain_held 0, LUT and RAW-View registered, row map rows 2..12 LUT / 1 RAW-View. '
                  'Not checked: each row\'s picture measured on the LCD, recordings, the old RAW-View 0.4.0test case on the camera.'),
    'raw-view': ('projects/rawview/build test_v4_cols_rawview 19 OK (incl. LUT + RAW-View on one card, each row its own gain '
                 'rule); mutate_cols_rawview 25/25 caught (2026-12-12). 0.4.1test = 0.4.0test without its own A/B claims (18 '
                 'left), stub_gs / stub_dg handed in through COL-Share api->gain. On Bei\'s camera 2026-12-13/14: loaded (18 '
                 'claims), registered with COL-Share. Not checked: the picture measured on the LCD with these bytes.'),
    'sensor-lab': ("projects/sensorlab-imx410 qs/test_slqs 90 OK with 9/9 ASPECT mutants caught (2026-12-03); QS-Share test_qsct 45 + test_qs_page 77 OK; EmuFP (QEMU, stock 5.02): sub-QS change-then-back scenarios, tile 7 ASPECT image and sub-QS names (validation/20261202-desqueeze/LOG.md). 0.1.5test = 0.0.12test + live-view box for formats narrower than 3:2 (AF window no longer pinned to the top), stock-font LV rate, first-QS-open texts, QR tile through QS-Share's table, own title images (RECIPE / MB/s / QR / ASPECT), no QR residue in the sub-QS, the ASPECT QS function (LCD only; settings record SLQ2 v3, v2 loads as ASPECT OFF). MOV recipes (0.1.0 / 0.1.1test) froze the camera and are not in it. On Bei's camera 2026-12-01..03, SD, with QS-Share 0.1.6..0.1.9test: loaded, ASPECT function checked by hand, Bei: 'no problems seen' (0.1.4test) and 'looks fine overall' (0.1.5test; whole-look, not item by item). Not checked: recording with ASPECT on, QS in recording, the QS editor page, AF in every narrower-than-3:2 shape, HDMI, the recording acceptance repeated with these bytes, an upgrade from 0.0.12test read on the camera (offline only)."),
    'lossless': ("fpSup/lossless tests 2026-12-22: test_play_decode 89, test_card_emulation 36, test_v4_lossless 17. 0.3.20test = 0.3.15test + (1) recording: a compressed take is no longer stopped by the firmware's uncompressed-size frame limit and space ledger (the whole clusters compression saved are given back), (2) playback at another speed: the file read ahead follows the reader's step, the long start wait is 1x only, and the read ahead tells the volume the frame's place in the folder before it opens, as the player's own read does; counters for these stay in. On Bei's camera, SD: 0.3.16test recorded a 2016x1320 12-bit take to 11589 frames until the card was full, 0 frames lost (2026-12-19, projects/lossless-sup/validation/20261219-vcnt-stop); these bytes (sha256 7ea8772f...) 2026-12-22: two new takes recorded, 2426 frames played at 1x and up to 64x, the open of a file read ahead 1.2 ms (85 ms in 0.3.19test), no engine refusal, playback judged much smoother by Bei (projects/lossless-sup/validation/20261222-play-speed-timing). Not checked: fetched clips of the long take decoded frame by frame, bright scenes, SSD, other formats, 14-bit, the two-hour limit, reverse playback, above 64x, stock uncompressed clips at speed, the on-screen remaining time (still counts uncompressed frames)."),
    'qs-share': ("projects/qs-container test_qsct 45 + test_qs_page 77 OK (2026-12-03); test_qs_page --mutate 110/129 (every 0.1.8test change caught; the survivors are dead code of the 0.0.4..0.0.7test retry, footer binding unused since 0.1.4test, API 2 tables, and three patterns that no longer match; projects/sensorlab-imx410/validation/20261202-desqueeze/LOG.md); EmuFP scenarios subqs_change_return / subqs_dc_change_return with baselines (rule R31). 0.1.9test = the tiles rebuilt the stock (UI Conductor) way: functions added to the 8 tiles without editing stock tiles, Sensor Lab's functions in QS-Share's own CINE table, stock text / grey / yellow drawing, own title images, footer strip texts by frame, the stock K value back after a sub-QS, no title / value residue after a value change in a sub-QS. On Bei's camera 2026-12-01..03, SD, with Sensor Lab 0.1.2..0.1.5test: loaded, sub-QS residue gone (0.1.8test), Bei: 'looks fine overall' (0.1.9test; whole-look). Not checked: QS in recording, QS-Share without Sensor Lab, the custom-QS editor thumbnail on the camera, a 0.0.3test record upgraded on the camera (offline only), the page's +8000 B on QS open time."),
    'screenflip': ("fpSup/screenflip/test_v4_flip.py + test_v3_flip.py (the task is created with stksz 0x2000; v3's 40FLIP.BIN keeps 0x1000 and its bytes). On the camera 2026-11-11, loaded under Loader v4: 19 value changes from the TOOLS row (19 saves, 0 failed, file = table each time), 25 STILL/CINE switches (25 applies; 0x30190044 = 0x00333000 at 180, 0 at Off), no freeze; DISP switching checked by hand by Bei. Not checked: a non-Off value across a restart; the old 0x1000 stack's depth was never measured."),
    'dial-fix': ('fpSup/dialfix/test_dialfix.py: 9 unicorn tests (his v6 words = his AutoRun = clang of his .S; '
                 'sup copy and his in-place code reached through the stock edge handlers agree over 600 random steps; '
                 'one click per detent, clockwise +1; the edge register is the one his installer writes) and 12 mutations '
                 'caught (2026-11-10). 0.2.1test on the camera 2026-11-10: loads (LOAD.LOG 0A), the three vtable '
                 'slots and 0x301502E4 read back as expected, one step per click by hand (Bei). 0.2.0test wrote the '
                 'wrong register address and froze on load; it was never offered.'),
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=pathlib.Path, required=True)
    ap.add_argument('--only', default='', help='comma-separated product ids (default: all)')
    a = ap.parse_args()
    only = [x for x in a.only.split(',') if x]
    if any(x not in PRODUCTS for x in only):
        raise SystemExit(f'--only: unknown product in {only}; known: {", ".join(PRODUCTS)}')
    chosen = {k: v for k, v in PRODUCTS.items() if not only or k in only}
    builds = {k: v for k, v in BUILDS.items() if any(b == k for b, _s, _d in chosen.values())}
    out = a.out.resolve()
    if out.exists():
        raise SystemExit(f'{out} exists: a snapshot is never overwritten')
    files, products = {}, {}
    with tempfile.TemporaryDirectory(prefix='mergev4-') as t:
        t = pathlib.Path(t)
        for key, (cmd, sub) in builds.items():
            dest = t / key / N.file_name(OUT_IS_FILE[key]) if key in OUT_IS_FILE else t / key
            r = subprocess.run([sys.executable, '-B', *map(str, cmd), '--out', str(dest)],
                               capture_output=True, text=True, cwd=FPSUP)
            if r.returncode:
                raise SystemExit(f'{key}: builder failed\n{r.stderr[-3000:]}')
        out.mkdir(parents=True)
        for pid, (build, sid, data) in chosen.items():
            name = N.file_name(sid)
            src = t / build / BUILDS[build][1]
            b = (src / name).read_bytes()
            (out / name).write_bytes(b)
            files[name] = dict(size=len(b), sha256=sha(b))
            entry = dict(file=name, version=N.version(sid), name=N.display(sid),
                         release=f'fpsup-{pid}-v{N.version(sid)}',
                         build_label=dict(en='Loader v4 test build', zh='Loader v4 測試版'))
            if data:
                (out / data).mkdir()
                entry['data_files'] = []
                for f in sorted((src / data).iterdir()):
                    rel = f'{data}/{f.name}'
                    (out / rel).write_bytes(f.read_bytes())
                    files[rel] = dict(size=f.stat().st_size, sha256=sha(f.read_bytes()))
                    entry['data_files'].append(rel)
            for rel in SUPPORT.get(pid, []):
                (out / rel).parent.mkdir(parents=True, exist_ok=True)
                b = (src / rel).read_bytes()
                (out / rel).write_bytes(b)
                files[rel] = dict(size=len(b), sha256=sha(b))
                entry.setdefault('support_files', []).append(rel)
            products[pid] = entry
    meta = dict(date=f'{datetime.date.today():%Y-%m-%d}',
                source_sha256={s: sha((ROOT / s).read_bytes()) for s in SOURCES},
                files=files, products=products, loader='v4',
                validation=' '.join(VALIDATION_OF[k] for k in chosen if k in VALIDATION_OF)
                if all(k in VALIDATION_OF for k in chosen) else VALIDATION)
    (out / 'manifest.json').write_text(json.dumps(meta, indent=1, ensure_ascii=False) + '\n')
    for name, f in files.items():
        print(f'{name:28s} {f["size"]:8,d} B  {f["sha256"][:12]}')


if __name__ == '__main__':
    main()
