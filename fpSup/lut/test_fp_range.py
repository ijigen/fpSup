#!/usr/bin/env python3
"""0.1.8test (Bei 2026-12-02): the per-LUT Input range setting -- "fp latitude" (default) reads a plain 0..1 3D cube
(DaVinci Generate LUT with the fp range node on node 1) as projects/lut-sup/assets/davinci-range-nodes/fp_finish_lut.py
would have rewritten it; "0-1" reads it as written; a cube with its own range / 1D stage is read as written whatever the
setting.  0.1.9test (Bei 2026-12-03): Blackmagic Design Film too (it was "As in file" in 0.1.8test).

The acceptance (Bei): the same plain export with the setting on gives the .JFT that fp_finish_lut.py's file of it gives
converted as an ordinary cube, byte for byte, every gamma; with the setting off the .JFT is today's (0.1.7test's) bytes.

Host: fp_range.py against fp_finish_lut.py and fp_range_ends.json, library.py's layer, jft.py's names.
Native (ARM under unicorn, the real firmware image): the camera's asset, the shaper's 4096 values, the .JFT bytes
(conversions at conv.iters 1, as test_conv_native), the settings row and the saved record.
Not here: the camera itself, EmuFP (the page's look: projects/lut-sup/validation/20261202-input-range/), a full-length
conversion (iters 1 only), a cube whose header lines sit past its first 4 KiB (imp_author's head; documented)."""
import json
import re
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

import fp_range as FR
import library as L
from cube import Cube

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
NODES = ROOT / 'projects/lut-sup/assets/davinci-range-nodes'
FINISH = NODES / 'fp_finish_lut.py'
REF = ROOT / 'projects/lut-sup/validation/20261202-input-range/old017'   # 0.1.7test's .JFT of the same cubes
REF_BMD = ROOT / 'projects/lut-sup/validation/20261203-bmd-range/old018'  # 0.1.8test's, Blackmagic Design (ref_old018.py)
REF_0115 = ROOT / 'projects/lut-sup/validation/20261207-score-bands/ref0115'  # 0.1.15test's, every cube here (ref0115.py)
GAMMAS = ('adobe-rgb', 'gamma24', 'gamma26', 'linear', 'rec709', 'srgb', 'blackmagic-film',
          'blackmagic-p6k-film-gen4')   # global 0..6, then 8 (0.1.12test; 7 is the retired Extended Video)
GEN4 = 'blackmagic-p6k-film-gen4'
FINISH_NAME = {'linear': 'Linear', 'gamma24': 'Gamma2.4', 'gamma26': 'Gamma2.6', 'srgb': 'sRGB', 'rec709': 'Rec709',
               'adobe-rgb': 'AdobeRGB', 'blackmagic-film': 'BMDFilm', 'blackmagic-p6k-film-gen4': 'P6KFilmGen4'}
SPACE = 'p3-d60'
BMD = 'blackmagic-film'


def space_of(gamma):
    """Blackmagic Design Film is Blackmagic Design's only gamma; the others go with P3 D60"""
    return 'blackmagic-design' if gamma in (BMD, GEN4) else SPACE


def look(r, g, b):
    return (0.05 + 0.9 * r ** 1.2, 0.02 + 0.95 * g ** 0.9, 0.1 + 0.8 * b)


def pure(gamma, n=5):
    """A plain 0..1 3D export as Generate LUT writes it, the camera's two settings as FPSUP lines first."""
    from test_lut import make_cube
    mat = '# FPSUP_COLOR_MATRIX pocket6k\n' if gamma == GEN4 else ''           # 0.1.12test: Film Gen 4's one matrix
    return f'# FPSUP_INPUT_COLOR_SPACE {space_of(gamma)}\n# FPSUP_INPUT_GAMMA {gamma}\n{mat}'.encode() + make_cube(n, fn=look)


def finished(gamma, data):
    """fp_finish_lut.py's file of `data` (run as Bei's authors would)."""
    with tempfile.TemporaryDirectory() as td:
        a, b = Path(td) / f'in_{gamma}.cube', Path(td) / f'out_{gamma}.cube'   # its TITLE names the input
        a.write_bytes(data)
        subprocess.run([sys.executable, str(FINISH), FINISH_NAME[gamma], str(a), str(b), space_of(gamma)], check=True,
                       capture_output=True)
        return b.read_bytes()


def pad(data, size):
    """comment lines at the end (each <= 201 bytes: imp_asset's 255-byte line) up to `size` bytes -- the camera's
    identity (and the .JFT's header) carries the file's size, so the two files compared are made the same size"""
    need, out = size - len(data), bytearray(data)
    assert need >= 2 or need == 0, (len(data), size)
    while need:
        k = need if need <= 201 else min(200, need - 3)
        out += b'#' + b'x' * (k - 2) + b'\n'
        need -= k
    assert len(out) == size
    return bytes(out)


@unittest.skipIf(not FINISH.exists(), 'needs projects/lut-sup (fp_finish_lut.py); skipped is unverified')
class FpRangeHostTests(unittest.TestCase):
    def test_the_ends_are_fp_range_ends_json(self):
        ends = json.loads((NODES / 'fp_range_ends.json').read_text())
        self.assertEqual({k: tuple(v) for k, v in ends.items()}, FR.ENDS)

    def test_the_camera_constants_are_the_ends_as_printed(self):
        """native/import.c imp_fp_ends: Q20 of fp_finish_lut.py's %.7f text, global Gamma 0..6 (3 Linear: the shaper;
        6 Blackmagic Design Film, 0.1.9test)"""
        src = (HERE / 'native/import.c').read_text()
        body = src[src.index('static void imp_fp_ends'):src.index('#define IMP_FP_N')]
        cases = {int(k): (int(a), int(b)) for k, a, b in re.findall(r'case (\d): \*lo=(\d+);\*hi=(\d+);', body)}
        cases[5] = tuple(map(int, re.search(r'default: \*lo=(\d+);\*hi=(\d+);', body).groups()))
        gname = lambda g: GAMMAS[g] if g < 7 else GEN4                        # the global index
        self.assertEqual(sorted(cases), [0, 1, 2, 4, 5, 6, 8])                   # 8: Film Gen 4 (0.1.12test)
        for g, v in cases.items():
            self.assertEqual(v, FR.ends_q20(gname(g)), gname(g))
            lo, hi = FR.ENDS[FINISH_NAME[gname(g)]]
            self.assertLess(abs(v[0] / 2 ** 20 - lo), 6e-7); self.assertLess(abs(v[1] / 2 ** 20 - hi), 6e-7)

    def test_the_camera_shaper_constants_are_the_json_doubles(self):
        """imp_fp_shaper's lo / hi / 16/4095 / 1e8 / 2^20 bit patterns"""
        src = (HERE / 'native/import.c').read_text()
        body = src[src.index('static i32 imp_fp_shaper'):src.index('/* Linear\'s asset')]
        pairs = re.findall(r'imp_d\((0x[0-9A-F]+u|0u),(0x[0-9A-F]+u|0u)\)', body)
        bits = {int(h[:-1], 16) << 32 | int(l[:-1], 16) for h, l in pairs if h != '0u'}
        want = {struct.unpack('<Q', struct.pack('<d', v))[0] for v in (16 / 4095, *FR.ENDS['Gamma2.4'], 1e8, 2.0 ** 20)}
        self.assertEqual(bits, want)

    def test_finish_is_fp_finish_lut_s_file(self):
        """fp_range.finish (the host twin) = fp_finish_lut.py's file, but its TITLE / FPSUP lines, line for line"""
        for g in GAMMAS:
            with self.subTest(g):
                p = pure(g)
                ref = [l for l in finished(g, p).decode().splitlines() if l and not l.startswith(('TITLE', '#'))]
                ours = [l for l in FR.finish(p, g).splitlines() if l]
                bad = next((i for i, (a, b) in enumerate(zip(ours, ref)) if a != b), None)   # (no difflib on 4100 lines)
                self.assertTrue(ours == ref, f'line {bad}: {ours[bad] if bad is not None else len(ours)} / '
                                             f'{ref[bad] if bad is not None else len(ref)}')
                a, b = Cube.parse(FR.finish(p, g).encode()), Cube.parse(finished(g, p))
                self.assertEqual((a.range1d, a.range3d), (b.range1d, b.range3d))
                np.testing.assert_array_equal(a.table3d, b.table3d)
                if g == 'linear':
                    np.testing.assert_array_equal(a.table1d, b.table1d)
                    col = [FR.q20(l.split()[0]) for l in ref[4:4 + 4096]]
                    self.assertTrue(col == FR.shaper_q20(), 'shaper column')
                else:
                    self.assertIsNone(b.table1d)
                    self.assertEqual(FR.ends_q20(g), tuple(FR.q20(t) for t in ref[1].split()[1:]))

    def test_a_finished_file_is_refused_again(self):
        f = finished('gamma24', pure('gamma24'))
        with self.assertRaises(ValueError):
            FR.finish(f, 'gamma24')
        r = subprocess.run([sys.executable, str(FINISH), 'Gamma2.4', '/dev/stdin', '/dev/null'], input=f, capture_output=True)
        self.assertNotEqual(r.returncode, 0)                          # fp_finish_lut.py's own rule, the same

    def test_the_head_word(self):
        K, P = FR.KNOWN, FR.PLAIN
        body = b'0 0 0\n1 1 1\n' * 4
        cases = {
            b'LUT_3D_SIZE 2\n': K | P,
            b'TITLE "x"\r\n  LUT_3D_SIZE 2\r\nLUT_3D_INPUT_RANGE 0.0 1.000\r\n': K | P,
            b'DOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\nLUT_3D_SIZE 2\n': K | P,
            b'\xef\xbb\xbfLUT_3D_SIZE 2\n': K | P,
            b'LUT_3D_SIZE 2\nLUT_3D_INPUT_RANGE 0.0270480 3.1748021\n': K,
            b'DOMAIN_MAX 1 2 1\nLUT_3D_SIZE 2\n': K,
            b'LUT_1D_SIZE 2\nLUT_3D_SIZE 2\n': K,
            b'LUT_1D_SIZE 2\n': K,
            b'# nothing\n': K,
            b'# FPSUP_INPUT_RANGE unit\nLUT_3D_SIZE 2\n': K | P | FR.A_SET | FR.A_UNIT,
            b'# FPSUP_INPUT_RANGE fp\r\nLUT_3D_SIZE 2\n': K | P | FR.A_SET,
            b'# FPSUP_INPUT_RANGE wide\nLUT_3D_SIZE 2\n': K | P,
        }
        for head, word in cases.items():
            with self.subTest(head):
                self.assertEqual(FR.head_word(head + body), word)
        self.assertEqual(FR.head_word(b'#' + b'x' * 4200 + b'\nLUT_1D_SIZE 2\nLUT_3D_SIZE 2\n'), K)   # past 4 KiB: unseen

    def test_the_library_layer(self):
        with tempfile.TemporaryDirectory() as td:
            paths = []
            for name, head in (('P.cube', b''), ('U.cube', b'# FPSUP_INPUT_RANGE unit\n'),
                               ('F.cube', None)):
                p = Path(td) / name
                p.write_bytes(finished('gamma24', pure('gamma24')) if head is None else head + pure('gamma24'))
                paths.append(p)
            doc = L.import_cubes(L.blank(), paths)
            got = {e['filename']: L.resolved(e)['input_range'] for e in doc['luts']}
            self.assertEqual(got, {'P.cube': 'fp', 'U.cube': 'unit', 'F.cube': 'fp'})
            doc = L.configure(doc, 'P.cube', input_range='unit')
            doc = L.configure(doc, 'U.cube', input_range='unit')          # the author's own value: no override
            self.assertEqual([e['overrides'].get('input_range') for e in doc['luts']], ['unit', None, None])
            blob = L.binary(doc)
            words = [struct.unpack_from('<I', blob, 64 + 256 * i + 116)[0] for i in range(3)]
            K, P = FR.KNOWN, FR.PLAIN
            self.assertEqual(words, [K | P | FR.U_SET | FR.U_UNIT, K | P | FR.A_SET | FR.A_UNIT, K])
            self.assertEqual([FR.fp(w, 6) for w in words], [False, False, False])
            doc2 = L.configure(doc, 'P.cube', input_range='fp')                # back: the default, no override
            self.assertNotIn('input_range', doc2['luts'][0]['overrides'])
            self.assertTrue(FR.fp(struct.unpack_from('<I', L.binary(doc2), 64 + 116)[0], 6))
            self.assertTrue(FR.fp(K | P, 2))                                    # Blackmagic Design: too (0.1.9test)
            self.assertFalse(FR.fp(K | P | FR.U_SET | FR.U_UNIT, 2))
            with self.assertRaises(ValueError):
                L.configure(doc, 'P.cube', input_range='wide')

    def test_jft_names(self):
        import jft
        sha = L.camera_identity('P.cube', 1234).hex()
        self.assertEqual(jft.path_for(sha, True), jft.path_for(sha)[:-4] + '_fp.JFT')
        self.assertEqual(len('\\fpSup\\LUTDATA\\' + Path(jft.path_for(sha, True)).name) + 1, 39)   # lvb_jpath: >= 39 bytes


def _native_ready():
    try:
        import test_sup_ui as U
        return U.N.T4.Uc is not None and U.N.T3.IMAGE.exists() and FINISH.exists()
    except Exception:
        return False


@unittest.skipIf(not _native_ready(), 'needs Unicorn, the firmware image and projects/lut-sup; skipped is unverified')
class FpRangeNativeTests(unittest.TestCase):
    """the camera's asset (native/import.c imp_asset) and settings row"""

    @classmethod
    def setUpClass(cls):
        import test_import_native as I
        I.ImportNativeTests.setUpClass.__func__(cls)
        cls.I = I
        import os
        if os.environ.get('LUT_MUTANT_SOURCE'):                       # mutate_fp_range.py: the mutated native/ copy
            import build_sup as P
            cls.files[I.LN.BIN], _facts = P.build_sup(os.environ['LUT_MUTANT_SOURCE'], collection=L.blank())

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    cam = property(lambda self: (lambda cubes: self.I.ImportNativeTests.cam(self, cubes)))

    def asset_of(self, files, name):
        """the asset the camera builds for `name` (picked alone: COLOR's room)"""
        c = self.cam(files)
        c.open_color()
        names = [e['name'] for e in c.library()]
        c.choose(name, 1)
        return self.I.ImportNativeTests.camera_asset(self, c, names.index(name))

    @staticmethod
    def strip(b):
        """but its identity (+136, the file's size and name), the checksum over it (+16) and the title (+168)"""
        b = bytearray(b); b[16:20] = bytes(4); b[136:168] = bytes(32); b[168:232] = bytes(64); return bytes(b)

    def same(self, a, b, what):
        self.assertEqual(len(a), len(b), what)
        if self.strip(a) != self.strip(b):
            d = next(i for i in range(len(a)) if self.strip(a)[i] != self.strip(b)[i])
            self.fail(f'{what}: asset differs at {d}: {a[d - 4:d + 8].hex()} / {b[d - 4:d + 8].hex()}')

    def test_a_plain_export_reads_as_fp_finish_lut_s_file_every_gamma(self):
        for g in GAMMAS:
            with self.subTest(g):
                p = pure(g); f = finished(g, p)
                on = self.asset_of({'P.cube': p, 'F.cube': f}, 'P.cube')
                ref = self.asset_of({'P.cube': p, 'F.cube': f}, 'F.cube')
                self.same(on, ref, g)
                n1, n3 = struct.unpack_from('<2I', on, 20)
                self.assertEqual((n1, n3), (4096 if g == 'linear' else 0, 5))
                r1, r3 = struct.unpack_from('<6i', on, 64), struct.unpack_from('<6i', on, 100)
                if g == 'linear':
                    self.assertEqual((r1, r3), ((0,) * 3 + (16 << 20,) * 3, (0,) * 3 + (1 << 20,) * 3))
                    one = struct.unpack_from('<I', on, 40)[0]
                    shaper = np.frombuffer(on[one:one + 12 * 4096], '<i4').reshape(4096, 3)
                    self.assertTrue(shaper[:, 0].tolist() == FR.shaper_q20(), 'shaper')   # numpy's to the last entry
                    self.assertTrue((shaper == shaper[:, :1]).all())
                else:
                    lo, hi = FR.ends_q20(g)
                    self.assertEqual(r3, (lo,) * 3 + (hi,) * 3)

    def test_0_1_and_where_it_does_not_apply_read_as_written(self):
        import build_sup as P
        unit = b'# FPSUP_INPUT_RANGE unit\n' + pure('gamma24')
        f = finished('linear', pure('linear'))
        # 0.1.9test: Blackmagic Design is read with the fp range by default (test above); "0-1" and its finished file
        # as written
        bmd = b'# FPSUP_INPUT_RANGE unit\n' + pure(BMD)
        fb = finished(BMD, pure(BMD))
        host = lambda data, sp, gm: P.asset(Cube.parse(data), sp, gm, 100)
        self.same(self.asset_of({'U.cube': unit}, 'U.cube'), host(unit, SPACE, 'gamma24'), '0-1')
        self.same(self.asset_of({'F.cube': f}, 'F.cube'), host(f, SPACE, 'linear'), 'finished')
        self.same(self.asset_of({'B.cube': bmd}, 'B.cube'), host(bmd, 'blackmagic-design', BMD), 'Blackmagic 0-1')
        self.same(self.asset_of({'G.cube': fb}, 'G.cube'), host(fb, 'blackmagic-design', BMD), 'Blackmagic finished')
        # an explicit 0..1 range / domain is plain too
        for head in (b'LUT_3D_INPUT_RANGE 0 1\n', b'DOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n'):
            with self.subTest(head):
                data = pure('gamma26').replace(b'LUT_3D_SIZE', head + b'LUT_3D_SIZE')
                a = self.asset_of({'E.cube': data}, 'E.cube')
                self.assertEqual(struct.unpack_from('<6i', a, 100), (FR.ends_q20('gamma26')[0],) * 3 + (FR.ends_q20('gamma26')[1],) * 3)

    def test_what_the_head_says_and_a_range_past_it(self):
        """imp_author's word from the first 4 KiB (a 1D stage, a 3D range other than 0..1: not plain); a cube whose head
        looks plain but whose range line sits past 4 KiB is read as written all the same (imp_asset's own check)"""
        import build_sup as P
        lin = finished('linear', pure('linear'))
        rng = pure('gamma24').replace(b'LUT_3D_SIZE', b'LUT_3D_INPUT_RANGE 0 2\nLUT_3D_SIZE')
        late = pure('gamma24').replace(b'LUT_3D_SIZE 5\n', b'LUT_3D_SIZE 5\n' + (b'#' + b'x' * 99 + b'\n') * 45 +
                                       b'LUT_3D_INPUT_RANGE 0 2\n')
        files = {'Lin.cube': lin, 'Rng.cube': rng, 'Late.cube': late}
        c = self.cam(files)
        c.open_color()
        d = c.written.get(self.I.LN.BIN, c.files[self.I.LN.BIN]); off = struct.unpack_from('<I', d, 76)[0]
        words = {d[p + 32:p + 96].split(b'\0')[0].decode(): struct.unpack_from('<I', d, p + 116)[0]
                 for i in range(struct.unpack_from('<I', d, off + 16)[0]) for p in [off + 64 + 256 * i]}
        self.assertEqual(words, {'Lin.cube': FR.KNOWN, 'Rng.cube': FR.KNOWN, 'Late.cube': FR.KNOWN | FR.PLAIN})
        self.same(self.asset_of({'Late.cube': late}, 'Late.cube'), P.asset(Cube.parse(late), SPACE, 'gamma24', 100), 'late')
        self.same(self.asset_of({'Rng.cube': rng}, 'Rng.cube'), P.asset(Cube.parse(rng), SPACE, 'gamma24', 100), 'range')

    def test_the_settings_row(self):
        """Input range: fp latitude / 0-1 where it applies (the author's value marked), "As in file" with a one-row
        list where it does not; a choice is the user's layer in LUT.BIN (lib_entry.range +116), the cube never written"""
        files = {'P.cube': pure('gamma24'), 'U.cube': b'# FPSUP_INPUT_RANGE unit\n' + pure('gamma24'),
                 'F.cube': finished('gamma24', pure('gamma24')), 'B.cube': pure(BMD), 'G.cube': finished(BMD, pure(BMD))}
        c = self.cam(files)
        c.open_color()
        rec = lambda name: next(struct.unpack_from('<I', d, p + 116)[0] for d in [c.written.get(self.I.LN.BIN, c.files[self.I.LN.BIN])]
                                for off in [struct.unpack_from('<I', d, 76)[0]]
                                for i in range(struct.unpack_from('<I', d, off + 16)[0]) for p in [off + 64 + 256 * i]
                                if d[p + 32:p + 96].split(b'\0')[0].decode() == name)
        K, P = FR.KNOWN, FR.PLAIN
        self.assertEqual([rec(n) for n in files], [K | P, K | P | FR.A_SET | FR.A_UNIT, K, K | P, K])
        c.edit('P.cube')
        self.assertEqual(c.setting('Input range'), {'A': 'fp latitude', 'V': 0, 'Max': 1})
        self.assertEqual(c.vars['LC_RangeX'][1], 0)
        c.choose('Input range', 1)
        self.assertEqual(c.setting('Input range'), {'A': '0-1', 'V': 1, 'Max': 1})
        self.assertEqual(rec('P.cube'), K | P | FR.U_SET | FR.U_UNIT)
        c.choose('Input range', 0)
        self.assertEqual(rec('P.cube'), K | P)                       # the default again: no override
        c.press(70)
        c.edit('U.cube')
        self.assertEqual(c.setting('Input range'), {'A': '0-1', 'V': 1, 'Max': 1})
        c.choose('Input range', 0)
        self.assertEqual(rec('U.cube'), K | P | FR.A_SET | FR.A_UNIT | FR.U_SET)
        c.press(70)
        c.edit('F.cube')
        self.assertEqual(c.setting('Input range'), {'A': 'As in file', 'V': 0, 'Max': 0})
        self.assertEqual(c.vars['LC_RangeX'][1], 1)
        c.choose('Input range', 1)                                   # refused: nothing written
        self.assertEqual(rec('F.cube'), K)
        self.assertEqual(c.setting('Input range')['A'], 'As in file')
        # 0.1.9test: Blackmagic Design -- its Gamma row is the one-row Film list, Input range as the others
        c.press(70)
        c.edit('B.cube')
        self.assertEqual(c.setting('Gamma'), {'A': 'Blackmagic Design Film', 'V': 0, 'Max': 1})
        self.assertEqual(c.vars['LC_GammaX'][1], 1)
        self.assertEqual(c.setting('Input range'), {'A': 'fp latitude', 'V': 0, 'Max': 1})
        self.assertEqual(c.vars['LC_RangeX'][1], 0)
        c.choose('Input range', 1)
        self.assertEqual(c.setting('Input range'), {'A': '0-1', 'V': 1, 'Max': 1})
        self.assertEqual(rec('B.cube'), K | P | FR.U_SET | FR.U_UNIT)
        c.choose('Input range', 0)
        self.assertEqual(rec('B.cube'), K | P)
        c.press(70)
        c.edit('G.cube')                                             # its fp_finish_lut.py file: As in file
        self.assertEqual(c.setting('Input range'), {'A': 'As in file', 'V': 0, 'Max': 0})
        self.assertFalse([p for p in c.written if p.startswith(self.I.FOLDER)])   # the cubes: never written

    def test_an_unset_field_s_first_row_can_be_chosen(self):
        """0.1.10test (EmuFP 2026-12-03): P3 D60 / Gamma 2.4 cube, Color space -> Blackmagic Design on the page: the Gamma
        is unset ("Setup required", value 0) and its one row (0) must be choosable: the stock popup fires no change for the
        current value (R4; the harness's choose() skips it the same way), the list's OK notice (LC_Key 82 + row) does it;
        a cube with no author lines: Adobe RGB, ACES (row 0 of each)"""
        c = self.cam({'P.cube': pure('gamma24'), 'N.cube': pure('gamma24').split(b'\n', 2)[2]})
        c.open_color()
        c.edit('P.cube')
        c.choose('Color space', 2)
        self.assertEqual((c.setting('Gamma')['A'], c.vars['LC_GammaV'][1]), ('Setup required', 0))
        c.choose('Gamma', 0)
        self.assertEqual(c.setting('Gamma'), {'A': 'Blackmagic Design Film', 'V': 0, 'Max': 1})
        self.assertEqual(c.setting('Input range')['A'], 'fp latitude')
        c.press(70)
        c.edit('N.cube')
        self.assertEqual((c.vars['LC_SpaceV'][1], c.vars['LC_GammaV'][1]), (6, 0))     # unset: 6 and 0 (the list's rows)
        c.choose('Gamma', 0)
        self.assertEqual(c.setting('Gamma')['A'], 'Adobe RGB')
        c.choose('Color space', 0)
        self.assertEqual(c.setting('Color space')['A'], 'ACES')

    def test_a_record_saved_before_0_1_8_is_looked_at_once(self):
        """LUT.BIN from 0.1.7test (+116 = 0): the boot reads each present cube's head and saves the word"""
        files = {'P.cube': pure('gamma24')}
        c = self.cam(files)
        c.open_color()
        data = bytearray(c.written[self.I.LN.BIN])
        off = struct.unpack_from('<I', data, 76)[0]
        self.assertEqual(struct.unpack_from('<I', data, off + 64 + 116)[0], FR.KNOWN | FR.PLAIN)
        struct.pack_into('<I', data, off + 64 + 116, 0)
        struct.pack_into('<I', data, off + 24, L.checksum(bytes(data[off:off + 64 + 256])))
        again = {self.I.FOLDER + k: v for k, v in files.items()}; again.update({k: v for k, v in c.written.items()}); again[self.I.LN.BIN] = bytes(data)
        d = self.I.Camera({**self.files, **again}, self.ar)
        d.open_color()                                               # (the folder is listed by then at the latest)
        saved = d.written[self.I.LN.BIN]
        self.assertEqual(struct.unpack_from('<I', saved, off + 64 + 116)[0], FR.KNOWN | FR.PLAIN)


@unittest.skipIf(not _native_ready(), 'needs Unicorn, the firmware image and projects/lut-sup; skipped is unverified')
class FpRangeJftTests(unittest.TestCase):
    """Bei's acceptance on the .JFT itself: native conv.c converts (iters 1) on a fresh camera per cube."""

    @classmethod
    def setUpClass(cls):
        cls.cubes = {}
        for g in GAMMAS:
            p = pure(g); f = finished(g, p)
            cls.cubes[f'P_{g}.cube'] = pad(p, len(f))                      # the plain export, the setting at fp (default)
            cls.cubes[f'F_{g}.cube'] = f                                   # fp_finish_lut.py's file, as an ordinary cube
            cls.cubes[f'U_{g}.cube'] = b'# FPSUP_INPUT_RANGE unit\n' + p    # the plain export at 0-1
        with tempfile.TemporaryDirectory() as td:
            cls.got = convert_all(cls.cubes, td)

    def test_on_is_fp_finish_lut_s_file_byte_for_byte_every_gamma(self):
        for g in GAMMAS:
            with self.subTest(g):
                (pp, pj), (fp, fj) = self.got[f'P_{g}.cube'], self.got[f'F_{g}.cube']
                self.assertTrue(pp.endswith('_fp.JFT') and not fp.endswith('_fp.JFT'), (pp, fp))
                self.assertEqual(len(pj), len(fj))
                self.assertEqual(pj, fj, f'{g}: first difference at {next((i for i in range(len(pj)) if pj[i] != fj[i]), None)}')
                self.assertEqual(struct.unpack_from('<I', pj, 60)[0], 8)    # the wide axis, as the finished file

    def test_the_tables_are_0_1_15test_s_and_axis_1_still_0_1_7test_s(self):
        """0.1.16test (validation/20261207-score-bands): the header's stats (+44 .. +55) and the chart block changed, the
        tables did not -- every file's header otherwise and payload are 0.1.15test's (REF_0115, all 24 cubes); the 0-1
        files of the six common gammas (axis 1) are still 0.1.7test's (REF) there.  (Until 0.1.14test this test compared
        whole files with 0.1.7test / 0.1.8test; 0.1.15test changed the axis-8 tables (F_, Blackmagic Film) by design and
        its own run of this test failed on those 8 -- found 12-07, the reference here replaces that.)"""
        import jft
        for ref in (REF, REF_0115):
            if not ref.exists():
                self.skipTest(f'no reference ({ref}); skipped is unverified')
        core = lambda d: d[:44] + d[56:jft.HEADER + jft.PAYLOAD]          # all but the stats and the chart block
        paths = json.loads((REF_0115 / 'paths.json').read_text())
        self.assertEqual(set(paths), set(self.got))
        for name in sorted(self.got):
            with self.subTest(name):
                self.assertEqual((REF_0115 / (name + '.cube')).read_bytes(), self.cubes[name])   # the same input file
                path, data = self.got[name]
                ref = (REF_0115 / (name + '.jft')).read_bytes()
                self.assertEqual(path, paths[name])
                self.assertEqual(core(data), core(ref))
                self.assertEqual(len(data), len(ref))
        p017 = json.loads((REF / 'paths.json').read_text())
        for g in GAMMAS:
            if g in (BMD, GEN4):
                continue
            name = f'U_{g}.cube'
            with self.subTest(name + ' 0.1.7test'):
                self.assertEqual(self.got[name][0], p017[name])
                self.assertEqual(core(self.got[name][1]), core((REF / (name + '.jft')).read_bytes()))

def convert_all(cubes, workdir):
    """{name: bytes} -> {name: (card path, .JFT bytes)}: each cube alone on a fresh camera (converted rows would fill
    COLOR), On converts it (native conv.c, conv.iters 1).  The same as the 0.1.7test reference run (REF/README.md)."""
    import test_lvb_native as V
    import test_library_native as LN
    import test_conv_native as CN

    class K:
        pass
    V.LvbNativeTests.setUpClass.__func__(K)
    out = {}
    try:
        for name, data in cubes.items():
            p = Path(workdir) / name; p.write_bytes(data)
            doc = L.configure(L.import_cubes(L.blank(), [p]), name, enabled=True)
            c = CN.Camera(LN.with_library(K.files, doc), K.ar)
            c.stubs_on = True
            st = c.conv(); c.put(st['at'] + 4 * 11, 1)
            c.manager(); c.choose(name, 1)
            c.run_worker()
            c.notify('LC_Key', 90)
            got = [(q, c.files[q]) for q in c.files if q.startswith('\\fpSup\\LUTDATA\\') and q.endswith('.JFT')
                   and len(c.files[q]) > 1000]
            assert len(got) == 1, (name, [q for q, _ in got])
            out[name] = got[0]
    finally:
        K.temp.cleanup()
    return out


if __name__ == '__main__':
    unittest.main()
