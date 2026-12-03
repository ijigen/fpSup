"""LUT 0.1.12test (Bei 2026-12-04): the "Pocket 6K" mode, LCD side, offline.

Colour space Blackmagic Design -> Gamma "Film Gen 4 (Pocket 6K)" (global 8; Blackmagic's list row 1) -> its one Color
matrix "Pocket 6K" (MAT_P6K, 'pocket6k').  The cube's input is bmd_p6k's Pocket 6K Film Gen 4 at D 8 (curve c 5) on
M5600 @ linear (bmd_p6k.gen4_matrix(5600)), axis 8 always; at the firmware's digital gain D_k the set's table is the
Film remap T_k(i) = G(phi_k(i D_k / 8)) instead of the stretch (jft.film_positions; validation/20261204-p6k-gen4).

  host   the curve and its inverse; the menu, the global index and the appended strings; the asset's eighth curve and
         its header; the library's rules (Film Gen 4 takes Pocket 6K alone, no other gamma takes it); the constants the
         C holds (c2x, M5600 in table order, FILM_C as bits); the remap against perd2.py's interpolated phi; the
         settings page data (the matrix row's third model at frame 0x42); the fp range ends and the DaVinci node.
  ARM    supported() over (colour, gamma); the render with the eighth curve; the camera's import of the author tags and
         its asset; the settings page walk (BMD -> two Gamma rows -> Film Gen 4 -> "Pocket 6K" alone, chosen by the
         list's OK notice); a conversion on the camera and its targets; the ten tables of a Film Gen 4 set = jft's twin.

Not here: the camera; EmuFP (projects/emufp-lab scenario lut_p6k_matrix); DaVinci (the model is bmd_p6k's fit); the
white-balance-dependent matrix (not this version); the DNG (stock with Pocket 6K: dng.c).
"""
import math
import re
import struct
import tempfile
import unittest
from pathlib import Path

import numpy as np

import bmd_p6k as P6
import build_sup as P
import color as C
import jft
import library as L
import settings_y51 as Y
import test_import_native as IN
import test_library_native as LN
import test_sup_native as N
import test_sup_ui as U
from cinemadng import BLACKMAGIC_GAMMAS, COLOR_SPACES, GAMMAS, GLOBAL_GAMMAS, Selection
from cube import Cube
from monitor import Monitor
from test_lut import make_cube

import os
if os.environ.get('LUT_MUTANT_SOURCE'):                    # mutate_p6k.py: a mutated native/ copy for every class here
    LN.MUTANT_SOURCE = N.MUTANT_SOURCE = os.environ['LUT_MUTANT_SOURCE']
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BMD, FILM, GEN4 = 'blackmagic-design', 'blackmagic-film', 'blackmagic-p6k-film-gen4'
NATIVE = U.N.T4.Uc is not None and U.N.T3.IMAGE.exists()
M5600 = P6.gen4_matrix(5600)
RGB = np.array([[-.01, .002, .004], [.0046, .005, .02], [.18] * 3, [1.] * 3, [.3, .15, .05], [.05, .25, .4],
                [2.5, 1.2, .6], [4., 4., 4.], [.9, .01, .02], [.0, .7, .0]])
LOOK = lambda r, g, b: (r * g + .03 * b, .2 * r + .6 * g + .2 * b, b * b - .04 * r)   # noqa: E731
P6K_AUTHOR = ('# FPSUP_INPUT_COLOR_SPACE blackmagic-design\n# FPSUP_INPUT_GAMMA blackmagic-p6k-film-gen4\n'
              '# FPSUP_COLOR_MATRIX pocket6k\n# FPSUP_INPUT_RANGE unit\n')


def gen4(x):
    return P6.film(np.asarray(x, float), c=5)


def lvb_source():
    return (HERE / 'native/lvb.c').read_text()


def imp_bits(text):
    """imp_d(0xHI, 0xLO) -> the double"""
    hi, lo = (int(v, 16) for v in re.fullmatch(r'imp_d\(0x([0-9A-F]+)u,0x([0-9A-F]+)u\)', text).groups())
    return struct.unpack('<d', struct.pack('<Q', hi << 32 | lo))[0]


class CurveAndMenuTests(unittest.TestCase):
    def test_the_curve_is_bmd_p6k_c5_and_its_inverse(self):
        x = np.r_[np.linspace(-2, 0, 41), np.geomspace(1e-6, 128, 2000), P6.FILM_C[5][3]]
        np.testing.assert_array_equal(C.transfer(x, 'p6k-film-gen4'), gen4(x))
        self.assertAlmostEqual(float(C.transfer(.18, 'p6k-film-gen4')), .3831, delta=2e-4)   # validation: y(.18) ~ .383
        self.assertAlmostEqual(float(C.transfer(0., 'p6k-film-gen4')), P6.Y0, delta=1e-12)
        np.testing.assert_allclose(C.transfer(C.transfer(x, 'p6k-film-gen4'), 'p6k-film-gen4', inverse=True), x,
                                   atol=1e-12, rtol=1e-12)

    def test_the_menu_the_global_index_and_the_strings(self):
        self.assertEqual(BLACKMAGIC_GAMMAS, (FILM, GEN4))
        self.assertEqual(GAMMAS[GEN4].label, 'Film Gen 4 (Pocket 6K)')
        self.assertEqual((GLOBAL_GAMMAS.index(FILM), GLOBAL_GAMMAS[7], GLOBAL_GAMMAS.index(GEN4)), (6, None, 8))
        self.assertEqual(L.GAMMAS_ALL, GLOBAL_GAMMAS)
        self.assertEqual(L.MATRICES, ('standard', 'off', 'custom', 'pocket6k'))
        Selection(BMD, GEN4)
        for color in COLOR_SPACES:
            if color != BMD:
                self.assertRaises(ValueError, Selection, color, GEN4)
        w = P.strings()
        self.assertEqual(len(w), 135)                                       # lut4.c sup_entry: strings_n
        # the indices native code names stay where they were; the new ones are appended
        self.assertEqual((w[20], w[21], w[91], w[92], w[111:114], w[115:118], w[128:131]),
                         ('Blackmagic Design Film', '', FILM, 'blackmagic-extended-video', ['standard', 'off', 'custom'],
                          ['Standard', 'OFF', 'Custom'], ['fp latitude', '0-1', 'As in file']))
        self.assertEqual(w[131:], ['Film Gen 4 (Pocket 6K)', GEN4, 'pocket6k', 'Pocket 6K'])
        src = (HERE / 'native/lut4.c').read_text()
        self.assertIn('cfg->strings_n!=135', src)
        self.assertIn('s->blackmagic[1]=string(s,131);', src)
        imp = (HERE / 'native/import.c').read_text()
        self.assertIn('if(imp_is(v,string(s,132))){e->author_gamma=8u;', imp)
        self.assertIn('if(imp_is(v,string(s,133)))mode=MAT_P6K;', imp)

    def test_the_asset_has_an_eighth_curve_and_a_global_header(self):
        a = P.asset(P.identity())
        curves = P.HEADER + 8 * 9 * 4
        one = 2 * P.CURVE_N * 4
        self.assertEqual((P.CURVES, struct.unpack_from('<I', a, 44)[0]), (8, curves + 8 * one))
        grid = np.r_[[(1 << e) * (1 + np.arange(256) / 256) / P.Q for e in range(27)]].reshape(-1)
        grid = np.r_[grid, 128.]
        eighth = np.frombuffer(a, '<i4', 2 * P.CURVE_N, curves + 7 * one).reshape(2, -1)
        np.testing.assert_array_equal(eighth[0], np.rint(gen4(grid) * P.Q))
        np.testing.assert_array_equal(eighth[1], np.rint(gen4(-grid) * P.Q))
        b = P.asset(P.identity(), BMD, GEN4)
        self.assertEqual(struct.unpack_from('<2I', b, 48), (2, 8))         # the global index; its table is slot 7
        self.assertEqual(a[P.HEADER:], b[P.HEADER:])
        self.assertEqual([P.curve_slot(g) for g in (0, 5, 6, 8)], [0, 5, 6, 7])
        self.assertIn('(gamma>7u?gamma-1u:gamma)*2u*CURVE_N', (HERE / 'native/lut4.c').read_text())


class LibraryRuleTests(unittest.TestCase):
    def entry(self, author=None, overrides=None):
        return dict(author=author or {}, overrides=overrides or {})

    def test_film_gen_4_takes_pocket_6k_alone(self):
        r = L.resolved(self.entry(dict(input_space=BMD, input_gamma=GEN4, color_matrix='pocket6k')))
        self.assertEqual((r['input_gamma'], r['color_matrix'], r['configured']), (GEN4, 'pocket6k', True))
        # 0.1.13test (Bei 12-04): no matrix, or one Film Gen 4 does not take -> Pocket 6K filled in (was unset)
        r = L.resolved(self.entry(dict(input_space=BMD, input_gamma=GEN4)))
        self.assertEqual((r['color_matrix'], r['configured']), ('pocket6k', True))
        r = L.resolved(self.entry(dict(input_space=BMD, input_gamma=GEN4, color_matrix='standard')))
        self.assertEqual((r['color_matrix'], r['configured']), ('pocket6k', True))
        r = L.resolved(self.entry(dict(input_space=BMD, input_gamma=GEN4), dict(color_matrix='off')))
        self.assertEqual((r['color_matrix'], r['configured']), ('pocket6k', True))
        r = L.resolved(self.entry(dict(input_space=BMD, input_gamma=GEN4), dict(color_matrix='pocket6k')))
        self.assertEqual((r['color_matrix'], r['configured']), ('pocket6k', True))
        # no other gamma takes it: the user's Pocket 6K with Film is passed over (Off: no author line)
        r = L.resolved(self.entry(dict(input_space=BMD, input_gamma=FILM), dict(color_matrix='pocket6k')))
        self.assertEqual((r['color_matrix'], r['configured']), ('off', True))
        r = L.resolved(self.entry(dict(input_space=BMD, input_gamma=FILM, color_matrix='pocket6k')))
        self.assertEqual(r['color_matrix'], 'off')

    def test_the_author_tags_and_the_record(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'Gen4.cube'
            path.write_bytes(P6K_AUTHOR.encode() + make_cube(2))
            a = L.author_settings(Cube.read(path))
            self.assertEqual((a['input_space'], a['input_gamma'], a['color_matrix']), (BMD, GEN4, 'pocket6k'))
            doc = L.import_cubes(L.blank(), [path])
            layers, _ = L.layer_fields(doc['luts'][0])
            self.assertEqual(layers[:4], (L.SPACE_SET | L.GAMMA_SET | L.MATRIX_SET, 2, 8, 3))   # global 8, MAT_P6K
            data = L.binary(doc)
            flags, color, gamma, _amount = struct.unpack_from('<4I', data, L.HEADER + 96)
            self.assertEqual((flags & L.READY, color, gamma), (L.READY, 2, 1))              # Blackmagic's row 1
            self.assertEqual(struct.unpack_from('<I', data, L.HEADER + 128)[0], 3)
            path.write_bytes(P6K_AUTHOR.replace('# FPSUP_COLOR_MATRIX pocket6k\n', '').encode() + make_cube(2))
            doc = L.refresh(doc)
            flags = struct.unpack_from('<I', L.binary(doc), L.HEADER + 96)[0]
            self.assertEqual(flags & L.READY, L.READY)                                       # 0.1.13test: Pocket 6K filled in
            self.assertEqual(struct.unpack_from('<I', L.binary(doc), L.HEADER + 128)[0], 3)


class ConstantTests(unittest.TestCase):
    def test_the_c_holds_lvb_xyz_at_m5600(self):
        body = lvb_source()[lvb_source().index('static void lvb_c2x_p6k('):]
        m = [int(v) for v in re.findall(r'm\[\d\] = (-?\d+);', body)[:9]]
        self.assertEqual(tuple(tuple(m[3 * r:3 * r + 3]) for r in range(3)), C.P6K_C2X_Q20)
        self.assertEqual(C.P6K_C2X_Q20, tuple(tuple(int(v) for v in r) for r in np.rint(C.FP_SENSOR_XYZ @ M5600 * 2 ** 20)))
        # Blackmagic Design's XYZ -> RGB (the asset's, Q20) leaves M5600 @ camera RGB
        asset = P.asset(P.identity())
        stored = np.frombuffer(asset, '<i4', 9, P.HEADER + 9 * 4 * 2).reshape(3, 3) / P.Q
        self.assertLess(np.abs(stored @ (np.array(C.P6K_C2X_Q20) / 2 ** 20) - M5600).max(), 3e-6)
        self.assertIn('if (e->color == 2u && e->matrix == MAT_P6K) lvb_c2x_p6k(s->lvb.c2x);', lvb_source())

    def test_the_c_holds_m5600_in_table_order_and_film_c_bit_for_bit(self):
        src = lvb_source()
        body = src[src.index('static i32 lvb_p6k_m('):]
        body = body[:body.index('\n}\n')]
        got = [int(v) for v in re.findall(r'return (-?\d+);', body)]
        self.assertEqual(tuple(got), jft.P6K_M5600_Q20)
        q = np.rint(M5600 * 2 ** 20).astype(int)
        self.assertEqual(jft.P6K_M5600_Q20[:3], tuple(q[0])); self.assertEqual(jft.P6K_M5600_Q20[3:6], (q[1, 1], q[1, 0], q[1, 2]))
        body = src[src.index('static void lvb_film_c('):]
        body = body[:body.index('\n}\n')]
        cases = re.findall(r'(case (-?\d)|default): \*a = (imp_d\([^)]*\)); \*b = (imp_d\([^)]*\));\s*\*cc = (imp_d\([^)]*\)); '
                           r'\*xt = (imp_d\([^)]*\));', body)
        self.assertEqual(len(cases), 10)
        for _lab, c, a, b, cc, xt in cases:
            c = int(c) if c else 5
            self.assertEqual(tuple(imp_bits(v) for v in (a, b, cc, xt)), P6.FILM_C[c], c)
        init = src[src.index('static void lvb_fk_init('):]
        init = init[:init.index('\n}\n')]
        k = dict((n, imp_bits(v)) for n, v in re.findall(r'K->(ln2|invln2|sqrt2|y0|two19|q16|k2048|white|top) = (imp_d\([^)]*\));', init))
        self.assertEqual(k, dict(ln2=jft.LN2, invln2=jft.INV_LN2, sqrt2=jft.SQRT2, y0=P6.Y0, two19=2. ** -19, q16=65536.,
                                 k2048=2048., white=1918., top=float(2047 << 16)))
        inv = [imp_bits(v) for v in re.findall(r'K->inv\[\d\] = (imp_d\([^)]*\));', init)]
        self.assertEqual(inv, [1.0 / n for n in (19., 17., 15., 13., 11., 9., 7., 5., 3.)])
        fact = [imp_bits(v) for v in re.findall(r'K->fact\[\d+\] = (imp_d\([^)]*\));', init)]
        self.assertEqual(fact, [1.0 / jft._FACT[k] for k in range(13, 2, -1)])


class RemapHostTests(unittest.TestCase):
    """jft.film_positions / range_tables(film=...): the twin native lvb_tables computes (RemapNativeTests)."""
    def m2(self, kappa, mat=M5600):
        q = np.rint(kappa * mat * 512).astype(int)
        (rr, rg, rb), (gr, gg, gb), (br, bg, bb) = q.tolist()
        return [rr, rg, rb, gg, gr, gb, bb, br, bg]

    def test_ln_and_exp(self):
        for x in np.r_[np.geomspace(1e-7, 200, 400), 1.0, 2.0, math.sqrt(2)]:
            self.assertAlmostEqual(jft.film_ln(float(x)), math.log(x), delta=4e-16 * max(1., abs(math.log(x))))
        for y in np.linspace(-12, 6, 400):
            self.assertAlmostEqual(jft.film_exp(float(y)) / math.exp(y), 1., delta=1e-15)

    def test_the_remap_is_perd2s_phi(self):
        """the positions against perd2.py's phi (interpolated inverse on a 6000-point grid): within 0.005 of an entry"""
        for kappa in (.55, .8, 1.3):
            m2 = self.m2(kappa)
            k2 = jft.film_kappa(m2)
            self.assertAlmostEqual(k2, kappa, delta=2e-3)
            pos = jft.film_positions(m2)
            lo = np.geomspace(1e-6, 80, 6000); y5 = P6.film(lo, c=5)
            i = np.arange(2048)
            for k, d in enumerate([1, 1.25, 1.6, 2, 2.5, 3.2, 4, 5, 6.4]):
                with self.subTest(kappa=kappa, k=k):
                    c = P6.curve_index(d)
                    self.assertEqual(c, k - 4)
                    lin = 8 * (i * d / 8) / (1918 * k2)
                    ref = np.minimum(np.interp(P6.film(lin, c=c), y5, lo, left=0.) / 8 * 1918 * k2, 2047)
                    self.assertLess(np.abs(pos[k] / 65536 - ref).max(), .005)
                    self.assertTrue((np.diff(pos[k]) >= 0).all())

    def test_range_tables_film_vs_stretch(self):
        rng = np.random.default_rng(3)
        G = np.sort(rng.integers(0, 8190, (3, 2048)), axis=1)
        m2 = self.m2(.8)
        film, plain = jft.range_tables(G, 8, film=m2), jft.range_tables(G, 8)
        self.assertTrue((film[9] == G).all() and (plain[9] == G).all())       # D 8: G itself (c 5 = the fit's curve)
        for k in range(9):
            self.assertFalse((film[k] == plain[k]).all(), k)
        self.assertTrue((jft.range_tables(G, 1, film=m2) == jft.range_tables(G, 1)).all())   # axis 1: never the remap
        neg = [-v for v in m2]
        self.assertTrue((jft.range_tables(G, 8, film=neg) == plain).all())  # kappa <= 0: the stretch

    def test_the_remapped_tables_show_the_curve_of_each_d(self):
        """perd2's model, exactly where it holds: a pre-matrix kappa M5600 and a G that is Gen 4 c5 itself on the
        M-channel linear (the identity cube on Film) -> T_k(i) = Gen 4 of D_k's curve at linear D_k v, within the
        tables' quantisation; the stretch shows c5 at D_k v instead"""
        kappa = .8
        m2 = self.m2(kappa)
        k2 = jft.film_kappa(m2)
        i = np.arange(2048)
        lin8 = 8 * i / (1918 * k2)                                   # the M-channel linear at index i (D 8)
        G = np.rint(np.clip(gen4(lin8), 0, 1) * 8190).astype(int)
        G = np.stack([G] * 3)
        film, plain = jft.range_tables(G, 8, film=m2), jft.range_tables(G, 8)
        for k, d in enumerate([1, 1.25, 1.6, 2, 2.5, 3.2, 4, 5, 6.4]):
            with self.subTest(k=k):
                lin = 8 * (i * d / 8) / (1918 * k2)
                want = np.clip(P6.film(lin, c=k - 4), 0, 1) * 8190
                ok = want < 8190 * .999
                self.assertLess(np.abs(film[k][0] - want)[ok].max(), 5.0)            # 5 of 8190 (0.16 of an 8-bit code): G is interpolated
                self.assertGreater(np.abs(plain[k][0] - want)[ok].max(), 40.0)       # the stretch is c5's curve
class PageDataTests(unittest.TestCase):
    def test_the_matrix_row_has_a_third_model_pocket_6k(self):
        models = dict(Y.models())
        self.assertEqual(models['LC_MATRIX_P'].decode('utf-8-sig').split('\r\n')[1:-1], ['1,Pocket 6K,Popup,blank,1,3'])
        self.assertEqual(models['LC_GAMMA_BMD'].decode('utf-8-sig').split('\r\n')[1:-1],
                         ['1,Blackmagic Design Film,Popup,blank,1,3', '2,Film Gen 4 (Pocket 6K),Popup,blank,1,3'])
        self.assertEqual(Y.MATRIX['models'], ('LC_MATRIX', 'LC_MATRIX_C', 'LC_MATRIX_P'))
        self.assertEqual(Y.VARIANT_FRAMES, (0, 0x21, 0x42))                 # one value per 33 ms (research/ui/CUSTOM_QS.md)
        self.assertLessEqual(len('LC_MATRIX_P'), 11)                         # color_ui.c mark_lists: three words
        page, refs, _row0 = Y.build()
        clips = [r for r in Y.N.split(page) if r.tag == 0x1000A]
        keys = []
        for r in clips:
            d = r.to_bytes()
            if len(d) == 28 + 20 + 10 * 3:
                keys.append([struct.unpack_from('>HII', d, 48 + 10 * k)[1] for k in range(3)])
        self.assertIn([0, 0x21, 0x42], keys)
        # its List's SetList group runs to 66 (EmuFP 12-04: ending at 33, ApplyFrame 66 left LC_MATRIX up)
        ends = []
        for r in Y.N.split(page):
            d = r.to_bytes()
            if r.tag == 0x1000B and struct.unpack_from('>3I', d, 8) == (1, 0, 1):
                ends.append(struct.unpack_from('>I', d, 36)[0])
        self.assertEqual(sorted(e for e in ends if e != 2000).count(66), 1)
        names = {t for _o, t in refs}
        self.assertTrue({'LC_MATRIX', 'LC_MATRIX_C', 'LC_MATRIX_P'} <= names)


class RangeTests(unittest.TestCase):
    def test_the_ends_and_the_davinci_node(self):
        import fp_range as FR
        import json
        lo, hi = FR.ENDS['P6KFilmGen4']
        self.assertEqual((lo, hi), (float(gen4(FR.ENDS['Linear'][0])), float(gen4(16.))))
        self.assertEqual(FR.NODE[GEN4], 'P6KFilmGen4')
        self.assertEqual(FR.ends_q20(GEN4), (77285, 1133099))
        self.assertIn('case 8: *lo=77285;*hi=1133099;break;', (HERE / 'native/import.c').read_text())
        nodes = ROOT / 'projects/lut-sup/assets/davinci-range-nodes'
        if nodes.exists():
            self.assertEqual(json.loads((nodes / 'fp_range_ends.json').read_text())['P6KFilmGen4'], [lo, hi])
            cube = Cube.read(nodes / 'fp_range_P6KFilmGen4.cube')
            np.testing.assert_allclose(cube.apply(np.array([[0, .5, 1.]])), [[float(f'{lo:.7f}'), (float(f'{lo:.7f}') +
                                       float(f'{hi:.7f}')) / 2, float(f'{hi:.7f}')]], atol=1e-12)


@unittest.skipUnless(NATIVE, 'requires Unicorn and firmware image; skipped is unverified')
class NativeModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sup, cls.facts = P.build_sup(N.MUTANT_SOURCE or P.SOURCE)
        cls.boot = P.B.boot_card(slim=True)
        cls.cube = Cube.parse(make_cube(n=5, fn=LOOK))

    def cam(self, asset):
        return N.Camera(self.sup, asset, boot=self.boot)

    def test_supported_takes_blackmagic_with_film_or_film_gen_4(self):
        import test_bmd_film as BF
        base = P.asset(P.identity())
        for color in range(9):
            for gamma in range(10):
                want = color < 8 and (gamma in (6, 8) if color == 2 else gamma < 6)
                with self.subTest(color=color, gamma=gamma):
                    c = self.cam(BF.forged(base, color, gamma))
                    self.assertEqual(c.status()['asset'], 0 if want else -11)
                    if want:
                        self.assertEqual((c.status()['color'], c.status()['gamma']),
                                         (color, (gamma - 6) // 2 if color == 2 else gamma))

    def test_the_arm_render_is_gen_4_on_m5600(self):
        c = self.cam(P.asset(self.cube, BMD, GEN4))
        self.assertEqual((c.status()['asset'], c.status()['color'], c.status()['gamma']), (0, 2, 1))
        rgb = RGB @ M5600.T                                        # what Blackmagic Design's matrix leaves (the c2x's part)
        rc, actual = c.render(rgb @ C.FP_SENSOR_XYZ.T)
        self.assertEqual(rc, 0)
        np.testing.assert_allclose(actual, self.cube.apply(gen4(rgb)), atol=4e-5, rtol=0)
        self.assertEqual(c.invoke(3, 2, 0), 0)                    # Film on the same asset: its own curve
        rc, actual = c.render(RGB @ C.FP_SENSOR_XYZ.T)
        self.assertEqual(rc, 0)
        import test_bmd_film as BF
        np.testing.assert_allclose(actual, self.cube.apply(BF.film(RGB)), atol=4e-5, rtol=0)
        self.assertEqual(c.invoke(3, 2, 2), -3)                   # no third Blackmagic Gamma


@unittest.skipUnless(NATIVE, 'requires Unicorn and firmware; skipped is unverified')
class NativeImportTests(IN.ImportNativeTests):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if N.MUTANT_SOURCE:
            cls.files[LN.BIN], _facts = P.build_sup(N.MUTANT_SOURCE, collection=L.blank())
    def test_the_author_tags_and_the_cameras_asset(self):
        it = iter(np.random.default_rng(5).uniform(-.25, 1.25, (5 ** 3, 3)))
        files = {'Gen4.cube': P6K_AUTHOR.encode() + IN.cube_text(5, lambda r, g, b: next(it), fmt='{:.9f}'),
                 'NoMat.cube': P6K_AUTHOR.replace('# FPSUP_COLOR_MATRIX pocket6k\n', '').encode() + IN.cube_text(3),
                 # each gamma's own: Film does not take the author's pocket6k (-> OFF), Film Gen 4 not his standard (-> Pocket 6K)
                 'FilmP6K.cube': P6K_AUTHOR.replace('blackmagic-p6k-film-gen4', 'blackmagic-film').encode() + IN.cube_text(3),
                 'Gen4Std.cube': P6K_AUTHOR.replace('pocket6k', 'standard').encode() + IN.cube_text(3)}
        c = self.cam(files)
        lib = {e['name']: e for e in c.library()}
        g = lib['Gen4.cube']
        self.assertEqual((g['color'], g['gamma'], g['matrix'], g['author'], g['flags'] & L.READY),
                         (2, 1, 3, (L.SPACE_SET | L.GAMMA_SET | L.MATRIX_SET, 2, 8, 3), L.READY))
        n = lib['NoMat.cube']
        self.assertEqual((n['color'], n['gamma'], n['matrix'], n['flags'] & L.READY), (2, 1, 3, L.READY))   # 0.1.13test: filled in
        f = lib['FilmP6K.cube']
        self.assertEqual((f['color'], f['gamma'], f['matrix'], f['author'][3], f['flags'] & L.READY), (2, 0, 1, 3, L.READY))
        g = lib['Gen4Std.cube']
        self.assertEqual((g['color'], g['gamma'], g['matrix'], g['author'][3], g['flags'] & L.READY), (2, 1, 3, 0, L.READY))
        c.open_color()
        c.choose('Gen4.cube', 1)
        i = [e['name'] for e in c.library()].index('Gen4.cube')
        host = self.host_asset(files['Gen4.cube'], BMD, GEN4)
        self.assertEqual(struct.unpack_from('<2I', host, 48), (2, 8))
        self.same_asset(self.camera_asset(c, i), host)

    def test_the_settings_page_film_gen_4_and_its_one_matrix(self):
        c = self.cam({'Plain.cube': IN.cube_text(2)})
        c.open_color(); c.edit('Plain.cube')
        self.assertEqual((c.vars['LC_MatrixX'][1], c.vars['LC_MatrixM'][1]), (0, 1))     # Standard / OFF
        c.choose('Color space', 2)
        self.assertEqual((c.vars['LC_GammaX'][1], c.vars['LC_GammaM'][1]), (1, 1))      # two Blackmagic rows
        c.choose('Gamma', 0)
        self.assertEqual(c.find_row('Gamma')[1]['A'], 'Blackmagic Design Film')
        self.assertEqual((c.vars['LC_MatrixX'][1], c.vars['LC_MatrixM'][1]), (0, 1))     # Film: the matrix lists as before
        c.choose('Gamma', 1)
        self.assertEqual(c.find_row('Gamma')[1]['A'], 'Film Gen 4 (Pocket 6K)')
        self.assertEqual((c.vars['LC_MatrixX'][1], c.vars['LC_MatrixM'][1], c.vars['LC_MatrixV'][1]), (2, 0, 0))
        # 0.1.13test (Bei 12-04): Pocket 6K is filled in at once -- no Setup required (0.1.12test: unset until chosen)
        self.assertEqual(c.find_row('Color matrix')[1]['A'], 'Pocket 6K')
        self.assertEqual(c.library()[0]['flags'] & L.READY, L.READY)
        before = getattr(c, 'same_value_choices', 0)
        c.choose('Color matrix', 0)                    # its one row = the value already there: no event (R4); set already
        self.assertEqual(getattr(c, 'same_value_choices', 0), before + 1)
        self.assertEqual(c.find_row('Color matrix')[1]['A'], 'Pocket 6K')
        c.press(70)
        e = c.library()[0]
        self.assertEqual((e['color'], e['gamma'], e['matrix'], e['flags'] & L.READY), (2, 1, 3, L.READY))
        self.assertEqual(e['user'][:3], (L.SPACE_SET | L.GAMMA_SET, 2, 8))    # the matrix is the default, not the user's
        rows = c.csv_models['LC_MATRIX_P'].decode('utf-8-sig').split('\r\n')[1:-1]
        self.assertEqual([r.split(',')[1] for r in rows], ['Pocket 6K'])
        # back to Film: Pocket 6K is not Film's -- the matrix lists as before and reads Off (no author line)
        c.edit('Plain.cube'); c.choose('Gamma', 0)
        self.assertEqual((c.vars['LC_MatrixX'][1], c.vars['LC_MatrixM'][1]), (0, 1))
        self.assertEqual(c.find_row('Color matrix')[1]['A'], 'OFF')
        self.assertEqual(c.vars['LC_MatrixV'][1], 1)
        # a common gamma: unchanged lists
        c.choose('Color space', 6); c.choose('Gamma', 1)
        self.assertEqual((c.vars['LC_GammaX'][1], c.vars['LC_GammaM'][1], c.vars['LC_MatrixX'][1], c.vars['LC_MatrixM'][1]),
                         (0, 5, 0, 1))

    def test_pocket_6k_is_refused_for_other_gammas(self):
        c = self.cam({'Plain.cube': IN.cube_text(2)})
        c.open_color(); c.edit('Plain.cube')
        c.choose('Color space', 2); c.choose('Gamma', 0)
        c.choose('Color matrix', 0)
        self.assertEqual(c.find_row('Color matrix')[1]['A'], 'Standard')              # row 0 of Film's list: Standard
        c.notify('LC_MatrixV', 3)                                                        # never a row there; refused
        self.assertEqual(c.library()[0]['matrix'], 0)


@unittest.skipUnless(NATIVE, 'requires Unicorn and firmware; skipped is unverified')
class NativeConversionTests(unittest.TestCase):
    """A Film Gen 4 / Pocket 6K cube converts on the camera; its targets are cube(Gen4_c5(M5600 @ 8 z))."""
    @classmethod
    def setUpClass(cls):
        import test_conv_native as CV
        cls.CV = CV
        cls.base = type('Base', (CV.ConvNativeTests,), {})
        cls.base.setUpClass()
        hard = lambda r, g, b: (r * (0.7 + 0.3 * g), g * (0.9 + 0.1 * b) + 0.05 * r * b, b * (0.5 + 0.5 * r))   # noqa: E731
        cls.path = cls.base.root / 'lvb' / 'G.cube'
        cls.path.write_bytes(P6K_AUTHOR.encode() + make_cube(9, fn=hard))
        cls.doc = L.configure(L.import_cubes(cls.base.ldoc, [cls.path]), 'G.cube', enabled=True)
        cls.files = LN.with_library(cls.base.files, cls.doc)

    @classmethod
    def tearDownClass(cls): cls.base.tearDownClass()

    def test_it_converts_to_axis_8_and_its_targets_are_gen_4_on_m5600(self):
        CV = self.CV
        c = CV.Camera(self.files, self.base.ar)
        c.stubs_on = True
        st = c.conv(); c.put(st['at'] + 4 * 11, 1)
        i = [e['filename'] for e in self.doc['luts']].index('G.cube'); e = self.doc['luts'][i]
        c.manager()
        c.choose('G.cube', 1)
        st = c.conv()
        self.assertEqual((st['state'], st['index'], st['err']), (1, i, 0))
        c.run_worker()
        self.assertEqual((c.conv()['state'], c.conv()['pct'], c.conv()['err']), (2, 100, 0))
        c.notify('LC_Key', 90)
        key = L.record_identity(e)
        u = jft.unpack(c.files['\\' + jft.path_for(key.hex()).replace('/', '\\')])
        self.assertEqual(u['key'], (key[:8], 2, 1, 100, 3))                 # Blackmagic Design, Film Gen 4, Pocket 6K
        self.assertEqual(u['axis'], 8)
        cube = Cube.read(self.path)
        for name, n in (('want', CV.N), ('chkw', CV.NCHK)):
            xs = c.floats('xs' if name == 'want' else 'chk', 3 * n).reshape(-1, 3)
            host = CV.F.lab709(np.clip(cube.apply(np.clip(gen4(8 * xs @ M5600.T), 0, 1)), 0, 1))
            d = np.linalg.norm(c.floats(name, 3 * n).reshape(-1, 3) - host, axis=1)
            self.assertLess(d.mean(), .05, name); self.assertLess(d.max(), .5, name)
        self.assertEqual(c.invoke(8, i), 0)
        self.assertEqual((c.status()['color'], c.status()['gamma'], c.status()['model']), (2, 1, 0))


if NATIVE:
    import test_lvb_native as V

    @unittest.skipIf(not V.SEG1.exists(), 'requires seg1; skipped is unverified')
    class RemapNativeTests(V.TablesNativeTests):
        """lvb.c lvb_tables on a Film Gen 4 set (from its .JFT, made by jft.convert): the ten tables = jft.range_tables(G,
        8, film=m2) exactly (u16), not the stretch."""
        @classmethod
        def setUpClass(cls):
            import os
            if os.environ.get('LUT_MUTANT_SOURCE'):
                LN.MUTANT_SOURCE = os.environ['LUT_MUTANT_SOURCE']
            LN.LibraryNativeTests.setUpClass.__func__(cls)
            root = cls.root / 'lvb'; root.mkdir()
            look = lambda r, g, b: (r ** 1.25, 0.1 + 0.85 * g, b ** 0.8)       # noqa: E731
            twist = lambda r, g, b: (0.9 * r + 0.1 * g, 0.85 * g + 0.15 * b, 0.2 * r + 0.8 * b)   # noqa: E731
            cubes = [('M.cube', look), ('T.cube', twist)]
            paths = []
            for name, fn in cubes:
                p = root / name; p.write_bytes(P6K_AUTHOR.encode() + make_cube(9, fn=fn)); paths.append(p)
            doc = L.import_cubes(L.blank(), paths)
            for name, _ in cubes:
                doc = L.configure(doc, name, enabled=True)
            cls.ldoc = cls.ddoc = doc
            cls.lfiles = LN.with_library(cls.files, doc)
            cls.cubes = {name: (root / name) for name, _ in cubes}
            cls.jft = jft
            e = next(x for x in doc['luts'] if x['filename'] == 'M.cube')
            sha = L.record_identity(e)
            data, cls.stats = jft.convert(cls.cubes['M.cube'], 2, 1, 100, sha, 3)
            cls.u = jft.unpack(data)
            cls.jpath = '\\' + jft.path_for(sha.hex()).replace('/', '\\')
            cls.jfiles = dict(cls.lfiles); cls.jfiles[cls.jpath] = data
            cls.G = np.asarray(cls.u['hw']['tone'])
            cls.wide = cls.jfiles

        def test_the_ten_tables_are_the_film_remap(self):
            self.assertEqual((self.u['key'][1:], self.u['axis']), ((2, 1, 100, 3), 8))
            c = self.cam(self.jfiles); self.cursor_to_m(c)
            self.assertEqual(c.lvb()['installed'], 1)
            self.assertEqual(V.JftNativeTests.lvb_extra(self, c)['jfts'], 1)   # from the file, no fit
            s = self.sel(c)
            self.assertEqual(s['ntab'], 10)
            m2 = self.u['hw']['m2']
            want = jft.range_tables(self.G, 8, film=m2)
            plain = jft.range_tables(self.G, 8)
            for k in range(10):
                self.assertTrue((self.table(c, s['tab'][k]) == want[k]).all(), k)
            self.assertTrue((want[9] == self.G).all())
            self.assertFalse(all((want[k] == plain[k]).all() for k in range(9)))

    # TablesNativeTests' own tests run in test_lvb_native; here only the one above
    for _name in [n for n in vars(V.TablesNativeTests) if n.startswith('test_')]:
        setattr(RemapNativeTests, _name, None)


# the parent's own tests run in test_import_native; here only the ones above
for _name in [n for n in vars(IN.ImportNativeTests) if n.startswith('test_')]:
    setattr(NativeImportTests, _name, None)


if __name__ == '__main__':
    unittest.main()
