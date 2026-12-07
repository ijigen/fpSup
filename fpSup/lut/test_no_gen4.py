#!/usr/bin/env python3
"""LUT 0.1.17test (Bei 2026-12-07 "Gen4必須拿掉"): Film Gen 4 (Pocket 6K) and the Pocket 6K matrix are gone again
(0.1.12test 69ca47d6c and 0.1.13test 64ac47fc9 reverted; 0.1.14..0.1.16test kept).  These tests fail if any of it
comes back, and pin what a library saved by 0.1.12..0.1.16test with them does now.

  host   Blackmagic Design lists Film alone; the matrices are Standard / OFF / Custom; no Gen 4 curve, range ends,
         strings or settings-page model; jft.convert refuses matrix 3; library.recover reads a saved user layer with
         Film Gen 4 (global 8) / Pocket 6K (3) as unset, not an invalid library.
  ARM    supported() takes Blackmagic with Film (6) alone; a library record saved with Film Gen 4 / Pocket 6K (both
         layers) boots: the library stands, the Gamma is "Setup required" with its one row (Film), the matrix list
         Standard / OFF; Film can be chosen again; a .JFT made for Film Gen 4 / Pocket 6K (key gamma 1, matrix 3) is
         stale: no row until converted, On converts.

Not here: the camera; EmuFP (validation/20261207-remove-gen4); the author tags on the host (an unknown
FPSUP_INPUT_GAMMA / FPSUP_COLOR_MATRIX value raises there, as any unknown one did before 0.1.12test).
"""
import struct
import unittest

import numpy as np

import build_sup as P
import library as L
import test_conv_native as CN
import test_import_native as IN
import test_library_native as LN
import test_sup_native as N
import test_sup_ui as U

import os
if os.environ.get('LUT_MUTANT_SOURCE'):                    # mutate_no_gen4.py: a mutated native/ copy for every class here
    LN.MUTANT_SOURCE = N.MUTANT_SOURCE = os.environ['LUT_MUTANT_SOURCE']
NATIVE = U.N.T4.Uc is not None and U.N.T3.IMAGE.exists()
GEN4 = 'blackmagic-p6k-film-gen4'
BMD_HEAD = '# FPSUP_INPUT_COLOR_SPACE blackmagic-design\n# FPSUP_INPUT_GAMMA blackmagic-film\n'


class HostTests(unittest.TestCase):
    def test_blackmagic_lists_film_alone_and_three_matrices(self):
        import cinemadng as D
        self.assertEqual(D.BLACKMAGIC_GAMMAS, ('blackmagic-film',))
        self.assertNotIn(GEN4, D.GAMMAS)
        self.assertFalse(hasattr(D, 'GLOBAL_GAMMAS'))              # 0.1.12test's global index list (8 = Film Gen 4)
        self.assertEqual(L.MATRICES, ('standard', 'off', 'custom'))
        self.assertEqual(L.GAMMAS_ALL[-1], 'blackmagic-film')

    def test_no_gen4_curve_ends_or_strings(self):
        import color as C
        import fp_range as FR
        with self.assertRaises(ValueError):
            C.transfer(np.array([0.5]), 'p6k-film-gen4')
        self.assertNotIn('P6KFilmGen4', FR.ENDS)
        self.assertNotIn(GEN4, FR.NODE)
        text = ' '.join(P.strings())
        for word in ('Pocket 6K', 'Film Gen 4', 'pocket6k', GEN4):
            self.assertNotIn(word, text)
        self.assertEqual(len(P.strings()), 131)                    # lut4.c cfg->strings_n (0.1.12test: 135)

    def test_the_settings_page_has_no_pocket_6k_model(self):
        blob, _facts = P.build_sup(collection=L.blank())
        for word in (b'LC_MATRIX_P', b'Pocket 6K', b'Film Gen 4'):
            self.assertNotIn(word, blob)

    def test_jft_refuses_the_pocket_6k_matrix(self):
        import jft
        from test_lut import make_cube
        import tempfile, pathlib
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / 'a.cube'; p.write_bytes(make_cube(3))
            with self.assertRaises(ValueError):
                jft.convert(p, 2, 0, 100, matrix=3, iters=1)
            with self.assertRaises((ValueError, IndexError)):
                jft.convert(p, 2, 1, 100, matrix=1, iters=1)      # Blackmagic has one Gamma (index 0)
        self.assertFalse(hasattr(jft, 'film_positions'))

    def test_a_saved_film_gen_4_user_layer_is_read_as_unset(self):
        from test_lut import make_cube
        import tempfile, pathlib
        with tempfile.TemporaryDirectory() as td:
            cube = pathlib.Path(td) / 'G24Plain.cube'; cube.write_bytes(make_cube(3))
            doc = L.import_cubes(L.blank(), [cube])
            doc = L.configure(doc, 'G24Plain.cube', input_space='blackmagic-design', input_gamma='blackmagic-film',
                              color_matrix='off', enabled=True)
            blob, _facts = P.build_sup(collection=doc)
            data = bytearray(blob)
            off = struct.unpack_from('<I', data, 76)[0]; p = off + L.HEADER
            layers = list(struct.unpack_from('<9I', data, p + 128))
            layers[7], layers[8] = 8, 3                               # the user's gamma Film Gen 4, matrix Pocket 6K
            struct.pack_into('<9I', data, p + 128, *layers)
            count = struct.unpack_from('<I', data, off + 16)[0]
            struct.pack_into('<I', data, off + 24, L.checksum(bytes(data[off:off + L.HEADER + L.RECORD * count])))
            got = L.recover(doc, bytes(data))                         # 0.1.16test: ValueError('invalid saved user layer')
            e = got['luts'][0]['overrides']
            self.assertEqual(e.get('input_space'), 'blackmagic-design')
            self.assertNotIn('input_gamma', e)
            self.assertNotIn('color_matrix', e)


@unittest.skipUnless(NATIVE, 'requires Unicorn and firmware; skipped is unverified')
class NativeModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sup, cls.facts = P.build_sup(N.MUTANT_SOURCE or P.SOURCE)
        cls.boot = P.B.boot_card(slim=True)

    def test_supported_takes_blackmagic_with_film_alone(self):
        import test_bmd_film as BF
        base = P.asset(P.identity())
        for color in (0, 2, 6):
            for gamma in (5, 6, 7, 8):
                want = color < 8 and (gamma == 6 if color == 2 else gamma < 6)
                with self.subTest(color=color, gamma=gamma):
                    c = N.Camera(self.sup, BF.forged(base, color, gamma), boot=self.boot)
                    self.assertEqual(c.status()['asset'], 0 if want else -11)


@unittest.skipUnless(NATIVE, 'requires Unicorn and firmware; skipped is unverified')
class NativeSavedRecordTests(unittest.TestCase):
    """A LUT.BIN saved by 0.1.12..0.1.16test whose record names Film Gen 4 / Pocket 6K (the card's G24Plain, 12-07)."""

    @classmethod
    def setUpClass(cls):
        IN.ImportNativeTests.setUpClass.__func__(cls)
        if N.MUTANT_SOURCE:
            cls.files[LN.BIN], _facts = P.build_sup(N.MUTANT_SOURCE, collection=L.blank())

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    cam = IN.ImportNativeTests.cam

    def saved_gen4(self, author=False):
        files = {'G24Plain.cube': IN.cube_text(3)}
        c = self.cam(files)
        c.open_color(); c.edit('G24Plain.cube')
        c.choose('Color space', 2); c.choose('Gamma', 0); c.choose('Color matrix', 1)
        c.press(70)
        data = bytearray(c.written[LN.BIN])
        off = struct.unpack_from('<I', data, 76)[0]; p = off + 64
        self.assertEqual(data[p + 32:p + 45], b'G24Plain.cube')
        flags, color, gamma, amount = struct.unpack_from('<4I', data, p + 96)
        layers = list(struct.unpack_from('<9I', data, p + 128))   # matrix, author flags/color/gamma/matrix, user x4
        self.assertEqual((color, gamma, layers[0], layers[5], layers[6], layers[7]), (2, 0, 1, 6, 2, 6))   # Off: no author line
        struct.pack_into('<2I', data, p + 100, 2, 1)              # effective: Blackmagic, its row 1 (Film Gen 4)
        layers[0], layers[7], layers[8] = 3, 8, 3                 # effective matrix, the user's gamma and matrix
        layers[5] |= L.MATRIX_SET
        if author:
            layers[1] |= L.SPACE_SET | L.GAMMA_SET | L.MATRIX_SET     # the author's too (FPSUP lines of 0.1.12test)
            layers[2], layers[3], layers[4] = 2, 8, 3
        struct.pack_into('<9I', data, p + 128, *layers)
        struct.pack_into('<I', data, off + 24, L.checksum(bytes(data[off:off + 64 + 256])))
        again = {IN.FOLDER + k: v for k, v in files.items()}; again.update(c.written); again[LN.BIN] = bytes(data)
        return IN.Camera({**self.files, **again}, self.ar)

    def check_unset(self, d):
        d.open_color()
        lib = d.library()
        self.assertEqual([e['name'] for e in lib], ['G24Plain.cube'])     # the library stands (not refused: empty manager)
        d.edit('G24Plain.cube')
        self.assertEqual(d.setting('Color space')['A'], 'Blackmagic Design')
        self.assertEqual(d.setting('Gamma'), {'A': 'Setup required', 'V': 0, 'Max': 0})   # Film's one row
        m = d.setting('Color matrix')
        self.assertEqual(m['Max'], 1)                                 # Standard / OFF (no Pocket 6K row)
        self.assertIn(m['A'], ('OFF', 'Standard', 'Setup required'))
        print(f"\n  saved Film Gen 4 / Pocket 6K record: Gamma {d.setting('Gamma')['A']!r}, Color matrix {m['A']!r}")
        rows = d.csv_models['LC_MATRIX'].decode('utf-8-sig').split('\r\n')[1:-1]
        self.assertEqual([r.split(',')[1] for r in rows], ['Standard', 'OFF'])
        self.assertNotIn('LC_MATRIX_P', d.csv_models)
        d.choose('Gamma', 0)                                          # Film can be chosen again
        self.assertEqual(d.setting('Gamma')['A'], 'Blackmagic Design Film')
        d.press(70)
        e = d.library()[0]
        self.assertEqual((e['color'], e['gamma']), (2, 0))
        self.assertNotEqual(e['matrix'], 3)
        self.assertNotIn(8, (e['author'][2], e['user'][2]))
        self.assertNotIn(3, (e['author'][3], e['user'][3]))

    def test_a_saved_film_gen_4_user_layer_reads_as_unset(self):
        self.check_unset(self.saved_gen4())

    def test_a_saved_film_gen_4_author_layer_reads_as_unset_too(self):
        self.check_unset(self.saved_gen4(author=True))


class Gen4Jft(CN.Converted):
    """every cube's file there, but keyed Film Gen 4 / Pocket 6K (+28 gamma 1, +36 matrix 3), as 0.1.12..0.1.16test
    wrote a Blackmagic cube's"""
    def synth_jft(self, path):
        super().synth_jft(path)
        if path in self.files:
            b = bytearray(self.files[path]); struct.pack_into('<I', b, 28, 1); struct.pack_into('<I', b, 36, 3)
            self.files[path] = bytes(b)


@unittest.skipUnless(NATIVE, 'requires Unicorn and firmware; skipped is unverified')
class NativeStaleJftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        CN.ConvNativeTests.setUpClass.__func__(cls)
        from test_lut import make_cube
        b = cls.root / 'lvb' / 'B.cube'
        b.write_bytes(BMD_HEAD.encode() + b'# FPSUP_COLOR_MATRIX off\n' + make_cube(5))
        cls.ldoc = L.configure(L.import_cubes(cls.ldoc, [b]), 'B.cube', enabled=False)
        cls.lfiles = LN.with_library(cls.files, cls.ldoc)

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    def test_a_film_gen_4_jft_is_stale(self):
        c = Gen4Jft(self.lfiles, self.ar); c.stubs_on = True
        c.manager(); c.choose('B.cube', 0); c.choose('B.cube', 1)
        self.assertEqual(len(c.cv_tasks), 1)                           # not taken: On converts
        self.assertEqual(c.conv()['state'], 1)
        ok = CN.Converted(self.lfiles, self.ar); ok.stubs_on = True     # the same file keyed Film / OFF: taken as is
        ok.manager(); ok.choose('B.cube', 0); ok.choose('B.cube', 1)
        self.assertEqual(ok.cv_tasks, [])


if __name__ == '__main__':
    unittest.main()
