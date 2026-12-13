"""native/lvb.c under unicorn: the active LUT on the ISP (user 2026-11-04: Live View,
MOV and JPG; DNG tags stay stock), the real ARM bytes against the real image.

The root struct (0xC2F1A064) is seg1's stock bytes.  Which tone table the ISP
gets is asked of the firmware's own FUN_c02d2f40 (with FUN_c02cf490 and
FUN_c02d25e8 under it, all real); the fit is compared with
projects/lut-sup/probes/lv_fit.py's float algorithm on the same samples and
weights (the oracle), and its result is scored with lv_fit.predict_isp, the
model the camera matched on 2026-11-03 (validation/20261103-lv-isp-05).

    cd fpSup/lut && python3 -B -m unittest test_lvb_native
"""
from pathlib import Path
import struct
import sys
import unittest

import numpy as np

import library as L
import build_sup as P
import test_library_native as LN
import test_clist_native as CN
import test_dng_native as DN
import test_sup_ui as U
import test_sup_native as NS
from test_lut import make_cube

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / 'projects/lut-sup/probes'))
import lv_fit as F                                          # noqa: E402

SEG1 = ROOT_DIR / 'out/seg1_c2ef6e00.bin'
ROOT = 0xC2F1A064
P08, P10, P48, P70 = ROOT + 8, ROOT + 0x10, ROOT + 0x48, ROOT + 0x70
STOCK = {P08: (0xC0B39CC8, 35), P10: (0xC0B3A010, 34), P48: (0xC0B3AAEC, 12), P70: (0xC0B3D670, 36)}
S124, S12D, S34, LIVE = 0xC02C5450, 0xC02C5E18, 0xC02CC1A0, 0xC02D3A90
GETTONE, CURVES, OFF = 0xC02D2F40, 0xC0971114, 0x24
MAGIC = 0x3142564C
WHITE, N = 1918, 2048
import os as _os
if _os.environ.get('LUT_MUTANT_SOURCE'):                   # mutate_gain.py: every class here builds the mutated native/
    LN.MUTANT_SOURCE = _os.environ['LUT_MUTANT_SOURCE']


def is_set_size(m):
    """an area the size of an ISP set (lvb.c struct lvb_set, ~26 KB; 0.1.6test: + its nine tables, 110 592 B, when
    the big area was there)"""
    extra = 9 * 3 * 2048 * 2
    return 25984 <= m < 32768 or 25984 + extra <= m < 32768 + extra


class Camera(DN.Camera):
    """+ the firmware's tone-slot lookup as Python (decomp blk_c02.c FUN_c02d2f40, FUN_c02cf490,
    FUN_c02d25e8; the same model lv_backend_probe.Fake used, camera-confirmed 2026-11-03)."""
    CACHE_MODE, CACHE_HIT = 0xC3414D14, 0xC3414D10
    CONTRAST = 0xC02D25E8

    def page_entries(self):
        super().page_entries()
        seg = SEG1.read_bytes()
        self.mu.mem_write(ROOT, seg[ROOT - 0xC2EF6E00:][:0x100])   # the stock root, before the sup's entry
        ycm = 0xC2F1AAE8                                          # root+0x28's YCMAT table (RAM .data) as after boot:
        tab = bytearray(seg[ycm - 0xC2EF6E00:][:35 * 0x14])       # FUN_c02d5e00 fills Y = 1224/2403/469
        for k in range(35):
            struct.pack_into('<3h', tab, k * 0x14 + 4, 1224, 2403, 469)
        self.mu.mem_write(ycm, bytes(tab))
        self.put(self.CACHE_MODE, 0x24); self.put(0xC2F19D44, 0x5555)   # a past boot's caches
        self.by_addr[GETTONE] = 'LVB_GETTONE'; self.by_addr[self.CONTRAST] = 'LVB_CONTRAST'
        self.by_addr[LIVE] = 'LVB_LIVE'
        self.by_addr[PR_ISO] = 'LVB_PR_ISO'; self.by_addr[PR_REL] = 'LVB_PR_REL'; self.by_addr[PR_DIG] = 'LVB_PR_DIG'
        if self.color_setting is not None:                 # the saved COLOR mode (bank A)
            self.put(0xC31B32BC + 0x12C, self.color_setting)

    color_setting = None

    def contrast(self, key, table, n):
        return next((self.w(table + 8 * i + 4) for i in range(n) if self.w(table + 8 * i) == key), 0x7FFFFFFF)

    def three(self, root, mode):                        # FUN_c02cf490, with its one-entry cache
        if mode == self.w(self.CACHE_MODE):
            return self.mu.mem_read(self.CACHE_HIT, 1)[0]
        hit = int(mode in [self.w(self.w(root + 0x48) + 4 * k) for k in range(self.w(root + 0x4C))])
        self.mu.mem_write(self.CACHE_HIT, bytes([hit])); self.put(self.CACHE_MODE, mode)
        return hit

    def gettone(self, p1, mode, p3):
        root = self.w(p1)
        base = next((self.w(self.w(root + 0x70) + 8 * i + 4) for i in range(self.w(root + 0x74))
                     if self.w(self.w(root + 0x70) + 8 * i) == mode), 5)
        c = self.contrast(p3, self.w(root + 0x78), self.w(root + 0x7C))
        if self.three(p1 and root, mode):
            c *= 3
        return (c + base) & 0xFFFFFFFF

    # 0.2.5test: the firmware's D_out prediction (lvb.c lvb_predict).  ISO -> rel is the ROM table's x 1.17 at its
    # nodes; D % of (rel, state) as the camera gave it 2026-12-11 (WINDOW_DOUT_PREDICT_RE.md 上機), else 100.
    pr_iso = 800
    PR_D = {(936, 1): 125, (3744, 1): 200, (936, 3): 125, (3744, 3): 200, (936, 7): 800}

    def _hook(self, mu, addr, size, data):
        name = self.by_addr.get(addr)
        if name in ('LVB_PR_ISO', 'LVB_PR_REL', 'LVB_PR_DIG'):
            r = [self.r(getattr(U.N.T3, f'UC_ARM_REG_R{k}')) for k in range(3)]
            self.lvb_fw.append((name, *r))
            if name == 'LVB_PR_ISO':
                return self._ret(self.pr_iso)
            if name == 'LVB_PR_REL':
                return self._ret(r[0] * 117 // 100)
            return self._ret(self.PR_D.get((r[1], r[2]), 100))
        if name == 'LVB_LIVE':                             # FUN_c02d3a90: obj + 0x1C, or + 0x110
            r0, r1 = self.r(U.N.T3.UC_ARM_REG_R0), self.r(U.N.T3.UC_ARM_REG_R1)
            return self._ret(r0 + (0x1C if not (r1 & 0xFF) else 0x110))
        if name in ('LVB_GETTONE', 'LVB_CONTRAST'):
            r = [self.r(getattr(U.N.T3, f'UC_ARM_REG_R{k}')) for k in range(3)] + [self.r(U.N.T4.UC_ARM_REG_R3)]
            self.lvb_fw.append((name, *r))
            if name == 'LVB_GETTONE':
                return self._ret(self.gettone(*r[:3]))
            return self._ret(self.contrast(r[1], r[2], r[3]))
        return super()._hook(mu, addr, size, data)

    lvb_fw = []

    def lvb(self):
        """lut4_state.lvb, found by its magic."""
        _api, state = self.lut()
        blob = bytes(self.mu.mem_read(state, 4096))
        at = next(i for i in range(0, 4096, 4) if struct.unpack_from('<I', blob, i)[0] == MAGIC)
        w = struct.unpack_from('<77I', blob, at)
        return dict(ready=w[1], installed=w[2], keyed=w[3], result=w[4], fits=w[5], shift=w[11],
                    previews=w[61], lives=w[76],                       # lut4.c: the struct's words 61, 76
                    calls124=w[12], calls12d=w[13], mat=[x - (1 << 32) if x >> 31 else x for x in w[14:23]])

    def roots(self):
        return {p: (self.w(p), self.w(p + 4)) for p in STOCK}

    def entry(self, table, n, mode=OFF):
        for i in range(n):
            if self.w(table + 0x18 * i) == mode:
                return struct.unpack('<9h', bytes(self.mu.mem_read(table + 0x18 * i + 4, 18)))

    HOLDER = U.U.F6.FAKE + 0xF800

    def tone_tables(self, key=0):
        """FUN_c02d2f40(&root, OFF, key) -> slot -> the table(s) the ISP gets."""
        self.put(self.HOLDER, ROOT); self.put(self.CACHE_MODE, 0xFFFFFFFF)
        idx = self.gettone(self.HOLDER, OFF, key)
        n = 3 if self.three(ROOT, OFF) else 1
        return [self.w((CURVES + ((idx + c) & 0xFFFFFFFF) * 8 + 4) & 0xFFFFFFFF) for c in range(n)]

    def tone_at(self, addr):
        return np.frombuffer(bytes(self.mu.mem_read(addr, 2 * N)), '<u2')

    def arm(self, pc, *args):
        """An ARM call through a veneer; r0."""
        return self.call(pc, *args)[0]


def oracle(target, strength):
    """lv_fit's float fit on lvb.c's samples and weights."""
    t = np.arange(N) / WHITE
    curves = np.maximum.accumulate(target(np.repeat(t[:, None], 3, 1), strength), axis=0)
    k = np.stack(np.meshgrid(*[np.arange(11)] * 3, indexing='ij'), -1).reshape(-1, 3)
    xs = (2047 / WHITE) * (k / 10.) ** 2
    base = target(xs, 0)
    sat = F.saturation(base)
    w = (1 - 2.5 * sat / 8) ** 8
    M = F.fit_rows(xs, target(xs, strength), t, curves, w)
    q = F.quantise_rows(M, F.Q9)
    tone = np.round(F.TONE_MAX * np.clip(curves, 0, 1)).T.astype(np.uint16)
    return dict(M=M, q=q, tone=tone)


@unittest.skipIf(U.N.T4.Uc is None or not U.N.T3.IMAGE.exists() or not SEG1.exists(),
                 'requires Unicorn, firmware and seg1; skipped is unverified')
class LvbMatrixTests(unittest.TestCase):
    """2026-11-24: the render's camera -> XYZ follows the entry's Color matrix (lvb.c lvb_c2x).  One look, three
    entries: Off (no author line), Standard, Custom -- each fit equals lv_fit's for that matrix, and no two agree."""
    CM2 = (0.9, -0.25, -0.1, -0.45, 1.3, 0.1, -0.1, 0.2, 0.45)

    @classmethod
    def setUpClass(cls):
        LN.LibraryNativeTests.setUpClass.__func__(cls)
        root = cls.root / 'lvbm'; root.mkdir()
        tags = b'# FPSUP_INPUT_COLOR_SPACE rec709\n# FPSUP_INPUT_GAMMA gamma24\n'
        look = lambda k: (lambda r, g, b: (r ** 1.25, 0.1 + (0.85 - 0.01 * k) * g, b ** 0.8))   # a hair apart: the library keys by table
        lines = {'O.cube': b'', 'S.cube': b'# FPSUP_COLOR_MATRIX standard\n',
                 'C.cube': ('# FPSUP_COLOR_MATRIX2 ' + ' '.join(map(str, cls.CM2)) + '\n').encode()}
        paths = []
        for k, (name, extra) in enumerate(lines.items()):
            p = root / name; p.write_bytes(tags + extra + make_cube(9, fn=look(k))); paths.append(p)
        doc = L.import_cubes(L.blank(), paths)
        for ident in [e['id'] for e in doc['luts']]:             # by content ID: the three share a title
            doc = L.configure(doc, ident, enabled=True)
        cls.ldoc = cls.ddoc = doc
        cls.lfiles = LN.with_library(cls.files, doc)
        cls.cubes = {name: (root / name) for name in lines}
        cls.kinds = {'O.cube': dict(matrix=1), 'S.cube': dict(matrix=0), 'C.cube': dict(matrix=2, cm2=cls.CM2)}

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()
    setter = CN.ClistNativeTests.setter

    def test_each_matrix_setting_fits_its_own_target(self):
        from cube import Cube
        self.assertEqual([L.resolved(e)['color_matrix'] for e in self.ldoc['luts']], ['off', 'standard', 'custom'])
        mats = {}
        for name, kind in self.kinds.items():
            c = LvbNativeTests.cam(self)
            LvbNativeTests.pick(self, c, name)
            want = oracle(F.make_target(Cube.read(self.cubes[name]), 'rec709', 'gamma24', **kind), 100)
            tabs = c.tone_tables()
            for ch in range(3):
                d = c.tone_at(tabs[ch]).astype(int) - want['tone'][ch].astype(int)
                self.assertLessEqual(np.abs(d).max(), 2, (name, ch))
            q = np.array(F.table_order(want['q']))
            mats[name] = np.array(c.lvb()['mat'])
            self.assertLessEqual(np.abs(mats[name] - q).max(), 3, (name, mats[name].tolist(), q.tolist()))
        for a, b in (('O.cube', 'S.cube'), ('O.cube', 'C.cube'), ('S.cube', 'C.cube')):
            self.assertGreater(np.abs(mats[a] - mats[b]).max(), 40, (a, b))     # Q9: the settings are far apart


@unittest.skipIf(U.N.T4.Uc is None or not U.N.T3.IMAGE.exists() or not SEG1.exists(),
                 'requires Unicorn, firmware and seg1; skipped is unverified')
class LvbNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        LN.LibraryNativeTests.setUpClass.__func__(cls)
        root = cls.root / 'lvb'; root.mkdir()
        tags = b'# FPSUP_INPUT_COLOR_SPACE rec709\n# FPSUP_INPUT_GAMMA gamma24\n'
        # a per-channel look (matrix + three curves holds it exactly) and one that mixes in code
        # space (it does not: lv_fit itself scores dE ~12 on it)
        look = lambda r, g, b: (r ** 1.25, 0.1 + 0.85 * g, b ** 0.8)
        twist = lambda r, g, b: (0.9 * r + 0.1 * g, 0.85 * g + 0.15 * b, 0.2 * r + 0.8 * b)
        cubes = [('M.cube', look), ('T.cube', twist)]
        paths = []
        for name, fn in cubes:
            p = root / name; p.write_bytes(tags + make_cube(9, fn=fn)); paths.append(p)
        doc = L.import_cubes(L.blank(), paths)
        for name, _ in cubes:
            doc = L.configure(doc, name, enabled=True)
        cls.ldoc = cls.ddoc = doc
        cls.lfiles = LN.with_library(cls.files, doc)           # the folder: these cubes alone
        cls.cubes = {name: (root / name) for name, _ in cubes}

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    def cam(self):
        c = Camera(self.lfiles, self.ar); c.lvb_fw = []
        return c

    def pick(self, c, cube):
        """What the COLOR list's close does with a LUT row (clist_closed -> library_pick = api.pick)."""
        DN.DngNativeTests.pick(self, c, cube)
        index = [e['filename'] for e in self.ldoc['luts']].index(cube)
        self.assertEqual(c.invoke(8, index), 0)

    def unpick(self, c):
        """A stock row: clist_closed picks none."""
        CN.ClistNativeTests.pick_row(self, c, 6)
        self.assertEqual(c.invoke(8, 0xFFFFFFFF), 0)
    setter = CN.ClistNativeTests.setter

    def target(self, name):
        from cube import Cube
        return F.make_target(Cube.read(self.cubes[name]), 'rec709', 'gamma24', matrix=1)   # no author line: Color matrix Off

    def test_installed_at_the_entry_and_stock_until_a_lut_row(self):
        c = self.cam()
        v = c.lvb()
        self.assertEqual((v['ready'], v['installed']), (1, 0))
        self.assertEqual(c.roots(), STOCK)
        for site in (S124, S12D, S34):
            self.assertTrue(c.veneer_ok(c.stub_at(site)), hex(site))

    def test_a_lut_row_points_all_four_roots_at_copies_with_our_off_entries(self):
        c = self.cam()
        self.pick(c, 'M.cube')
        v = c.lvb()
        self.assertEqual((v['installed'], v['result'], v['fits']), (1, 1, 1))     # only the picked row's set (Bei 11-10)
        r = c.roots()
        self.assertTrue(all(r[p][0] != STOCK[p][0] for p in STOCK))
        self.assertEqual([r[p][1] for p in (P08, P10, P70)], [35, 34, 36])
        self.assertEqual(r[P48][1], 13)
        for p, (table, n) in ((P08, STOCK[P08]), (P10, STOCK[P10])):
            self.assertEqual(list(c.entry(r[p][0], n)), v['mat'], hex(p))       # both groups: the same M
            for mode in (0x00, 0x01, 0x23, 0x09):                             # every other mode: stock
                self.assertEqual(c.entry(r[p][0], n, mode), c.entry(table, n, mode), (hex(p), mode))

    def test_the_firmware_finds_our_three_tables_at_every_contrast(self):
        c = self.cam()
        stock = c.tone_tables()
        self.assertEqual(len(stock), 1)
        self.pick(c, 'M.cube')
        got = c.tone_tables()
        self.assertEqual(len(got), 3)
        keys = [c.w(0xC0B3D790 + 8 * i) for i in range(11)]                    # the contrast table's keys
        for k in keys:
            self.assertEqual(c.tone_tables(k), got, k)
        self.assertEqual(len(set(got)), 3)

    def test_the_fit_matches_lv_fit_on_the_same_samples(self):
        c = self.cam()
        self.pick(c, 'M.cube')
        tabs = c.tone_tables()
        want = oracle(self.target('M.cube'), 100)
        for ch in range(3):
            d = c.tone_at(tabs[ch]).astype(int) - want['tone'][ch].astype(int)
            self.assertLessEqual(np.abs(d).max(), 2, ch)
            self.assertLess(abs(d.mean()), 0.2, ch)            # rounded, not truncated (bias -0.5)
        q = np.array(F.table_order(want['q']))
        self.assertLessEqual(np.abs(np.array(c.lvb()['mat']) - q).max(), 3, (c.lvb()['mat'], q.tolist()))

    def test_the_fitted_backend_shows_the_cube_as_well_as_the_oracle(self):
        """dE76 of lv_fit.predict_isp(camera's M and tables) vs the cube, against the oracle's."""
        for name in ('M.cube', 'T.cube'):
            c = self.cam()
            self.pick(c, name)
            tabs = c.tone_tables()
            v = c.lvb()
            mat = np.array(v['mat'])
            q = np.array([[mat[0], mat[1], mat[2]], [mat[4], mat[3], mat[5]], [mat[7], mat[8], mat[6]]])
            fit = dict(q=q, tone=np.stack([c.tone_at(t) for t in tabs]).astype(float))
            target = self.target(name)
            _xs, hold = F.samples()
            y, base = target(hold, 100), target(hold, 0)
            got = F.report(y, F.predict_isp(fit, hold), base)['dE76_mean']
            o = oracle(target, 100)
            ref = F.report(y, F.predict_isp(dict(q=o['q'], tone=o['tone'].astype(float)), hold), base)['dE76_mean']
            self.assertLessEqual(got, ref + 0.1, (name, got, ref))
            if name == 'M.cube':
                self.assertLess(got, 0.6, got)

    @staticmethod
    def mapped(c, p):
        try:
            c.mu.mem_read(p, 4); return True
        except Exception:
            return False

    def test_the_saved_active_lut_is_on_the_isp_from_the_entry(self):
        doc = L.configure(self.ldoc, 'M.cube', active=True)
        files = dict(self.lfiles)
        files[LN.BIN], _ = P.build_sup(collection=doc)
        c = Camera.__new__(Camera); c.color_setting = 0xC        # a saved LUT row: COLOR (menu enum) is OFF
        Camera.__init__(c, files, self.ar); c.lvb_fw = []
        v = c.lvb()
        self.assertEqual((v['installed'], v['result'], v['fits']), (1, 1, 1))     # the saved row alone (Bei 11-10)
        self.assertEqual(len(c.tone_tables()), 3)
        # the row fitted from its cube, loaded into the borrowed asset area (native/borrow.c), which went back
        # with the fit's samples: no asset is kept; the one ISP set (borrowed too) is what the root shows
        _api, state = c.lut()
        words = struct.unpack('<1024I', bytes(c.mu.mem_read(state, 4096)))
        asset = [p for p in words if p > 0xC0000000 and not p & 3 and self.mapped(c, p) and c.w(p) == 0x31554C46]   # s->asset (FLU1)
        self.assertEqual(asset, [])
        gets, frees, out = NS.borrows(c)
        self.assertEqual(gets, frees + 1)
        self.assertEqual(self.sets(out), list(out))
        self.assertEqual(len(out), 1)
        self.assertEqual(NS.dangling(c, self.kept(c)), [])
        loaded = [snap for _q, m, snap in c.borrow_freed if m >= P.CAPACITY]
        self.assertTrue(loaded)
        ids = {L.record_identity(e) for e in doc['luts']}
        for snap in loaded:                                                # each a cube of the library, keyed as its record
            a = next(k for k in range(0, 128, 8) if snap[k:k + 4] == b'FLU1')
            self.assertIn(snap[a + 136:a + 168], ids)

    @staticmethod
    def sets(out):
        """The borrowed areas outstanding that are an ISP set (lvb.c struct lvb_set, ~26 KB; 0.1.6test: + its nine
        tables, 110 592 B more, when the big area was there)."""
        return [q for q, m in out.items() if is_set_size(m)]

    def kept(self, c):
        """What stays in the block and could point anywhere: lvb's region, and the ISP's root words."""
        blob = c.files[LN.BIN]
        _api, state = c.lut()
        block = state - struct.unpack_from('<I', blob, 48 + 4)[0]
        return [(block + struct.unpack_from('<I', blob, 48 + 44)[0], P.LVB_CAP), (ROOT, 0x90)]

    def test_the_cursor_shows_the_picked_row_and_stock_on_the_others(self):
        """Bei 2026-11-10: the cursor previews a row from its .JFT (lvb_preview; test_capacity covers that).  Here the
        rows have no current .JFT (the harness's header-only files): no fit at the cursor (seconds), so T shows the
        stock look until it is picked; the picked row M keeps its set and shows it at once."""
        c = self.cam()
        self.pick(c, 'M.cube')
        fits, mine = c.lvb()['fits'], c.roots()
        for gui, want in ((17, None), (16, mine), (17, None)):          # T (not picked), M, T
            c.put(0xC2F19D44, 0x1234); c.put(0xC2F19D48, 0x1234); c.put(c.CACHE_MODE, OFF)
            CN.ClistNativeTests.pick_row(self, c, gui, site='MJ')   # the COLOR key's preview path
            self.assertEqual(c.roots(), want or STOCK, gui)
            self.assertEqual((c.w(0xC2F19D44), c.w(0xC2F19D48), c.w(c.CACHE_MODE)), (0xFFFFFFFF,) * 3)   # PQ re-reads
            self.assertEqual(c.arm(c.stub_at(S124)) != ROOT, want is not None)   # DNG: ours only while it shows
        self.assertEqual(c.lvb()['fits'], fits)                         # nothing fitted on the way
        self.assertEqual(len(self.sets(NS.borrows(c)[2])), 1)
        self.pick(c, 'T.cube')                                          # picked: T's set, M's given back
        self.assertEqual(len(self.sets(NS.borrows(c)[2])), 1)
        self.assertNotEqual(c.roots(), STOCK)
        self.assertNotEqual(c.roots()[P08][0], mine[P08][0])
        CN.ClistNativeTests.pick_row(self, c, 6, site='MJ')            # a stock mode: stock at once
        self.assertEqual(c.roots(), STOCK)
        self.assertEqual(c.arm(c.stub_at(S124)), ROOT)

    def test_off_or_another_mode_puts_everything_back(self):
        c = self.cam()
        self.pick(c, 'M.cube')
        self.assertEqual(c.lvb()['installed'], 1)
        self.unpick(c)                                           # a stock mode in the COLOR list
        self.assertEqual(c.roots(), STOCK)
        self.assertEqual(c.lvb()['installed'], 0)

    def test_same_settings_do_not_refit_another_strength_does(self):
        c = self.cam()
        self.pick(c, 'M.cube')
        t100 = c.tone_at(c.tone_tables()[0]).copy()
        self.pick(c, 'M.cube')
        self.assertEqual(c.lvb()['fits'], 1)                     # the picked row only; the same again: no more
        rc = c.invoke(4, 50)                                     # api.strength(50): the active one
        self.assertEqual(rc, 0)
        v = c.lvb()
        self.assertEqual((v['fits'], v['installed']), (2, 1))
        self.assertGreater(np.abs(c.tone_at(c.tone_tables()[0]).astype(int) - t100).max(), 50)   # a per-channel look: the curves move

    # ---- native/borrow.c (2026-11-07): the cube and the fit's samples are borrowed for a fit, not resident
    def test_a_strength_fit_borrows_its_areas_and_returns_them(self):
        """A row whose .JFT is not current (the strength moved) is fitted from its cube: the asset area and
        the samples are borrowed for it and back before the refresh returns; no pointer into them stays."""
        c = self.cam()
        self.pick(c, 'M.cube')
        g0, f0, out = NS.borrows(c)
        self.assertEqual((g0, len(out), self.sets(out)), (f0 + 1, 1, list(out)))   # the shown row's set alone
        self.assertEqual(c.invoke(4, 50), 0)                               # api.strength: M fitted again
        v = c.lvb()
        self.assertEqual((v['fits'], v['installed']), (2, 1))
        g1, f1, out = NS.borrows(c)
        self.assertEqual((g1 - g0, f1 - f0), (4, 4))                       # the new set, a .JFT buffer, the asset area, the samples; the old set back
        self.assertEqual((len(out), self.sets(out)), (1, list(out)))
        sizes = sorted(n for k, _q, n in c.borrow_log[-8:] if k == 'get')
        self.assertGreaterEqual(sizes[-1], P.CAPACITY)
        self.assertEqual(NS.dangling(c, self.kept(c)), [])
        rc, _ = c.render([[.1, .2, .3]])                                  # the API's render: one load, given back
        self.assertEqual(rc, 0)
        g2, f2, out = NS.borrows(c)
        self.assertEqual((g2 - g1, f2 - f1, len(out)), (1, 1, 1))
        self.assertEqual(NS.dangling(c, self.kept(c)), [])

    def test_nothing_is_borrowed_while_recording(self):
        """library_busy(): no fit, no load, no render (the allocator model raises on any ask while recording)."""
        c = self.cam()
        self.pick(c, 'M.cube')
        g0, fits = NS.borrows(c)[0], c.lvb()['fits']
        NS.recording(c)
        self.assertEqual(c.invoke(4, 50), 0)                               # taken; the refit waits
        self.assertEqual(c.lvb()['fits'], fits)
        self.assertEqual(c.render([[.1, .2, .3]])[0], -17)                 # RECORD_BUSY
        index = [e['filename'] for e in self.ldoc['luts']].index('T.cube')
        self.assertEqual(c.invoke(8, index), -17)                          # library_pick refuses first
        self.assertEqual(NS.borrows(c)[0], g0)
        NS.recording(c, False)
        self.assertEqual(c.render([[.1, .2, .3]])[0], 0)
        g, f, out = NS.borrows(c)
        self.assertEqual((g - g0, g, len(self.sets(out)), len(out)), (1, f + 1, 1, 1))

    def test_a_refused_borrow_fails_cleanly_and_is_tried_again(self):
        """The allocator says no: the fit fails (0x500, its row stock), the load says NO_MEMORY (-18) and changes
        nothing, nothing stays borrowed; the next refresh fits it."""
        c = LN.without_jft(self.cam, 'T.cube')                             # T not converted: its pick checks the cube
        self.pick(c, 'M.cube')
        fits, before = c.lvb()['fits'], c.status()
        c.borrow_fail = lambda n: n >= P.CAPACITY                          # the asset area
        self.assertEqual(c.invoke(4, 50), 0)
        v = c.lvb()
        self.assertEqual((v['fits'], v['result']), (fits, 0x500))
        self.assertEqual(NS.borrows(c)[2], {})                             # the new set and the samples went back; the 100 % set too
        self.assertEqual(c.roots(), STOCK)                                 # (it no longer matches): the row is stock
        self.assertEqual(c.render([[.1, .2, .3]])[0], -18)                 # NO_MEMORY
        index = [e['filename'] for e in self.ldoc['luts']].index('T.cube')
        self.assertEqual(c.invoke(8, index), -18)
        after = c.status()
        self.assertEqual((after['asset'], after['color'], after['gamma']), (before['asset'], before['color'], before['gamma']))
        self.assertEqual(NS.borrows(c)[2], {})
        c.borrow_fail = None
        self.assertEqual(c.invoke(4, 50), 0)                               # the same strength: fitted now
        self.assertEqual(c.lvb()['fits'], fits + 1)
        out = NS.borrows(c)[2]
        self.assertEqual((len(out), self.sets(out)), (1, list(out)))
        self.assertEqual(NS.dangling(c, self.kept(c)), [])

    def test_dng_makernote_sees_stock_roots_while_ours_are_in(self):
        c = self.cam()
        H = c.HOLDER; c.put(H, ROOT)
        stock_slot = c.gettone(H, OFF, 0)
        self.assertEqual(c.arm(c.stub_at(S124)), ROOT)              # not installed: the real root
        self.pick(c, 'M.cube')
        self.assertNotEqual(c.gettone(H, OFF, 0), stock_slot)      # the ISP's answer is ours now
        r124 = c.arm(c.stub_at(S124))
        self.assertNotEqual(r124, ROOT)
        self.assertEqual((c.w(r124 + 8), c.w(r124 + 12)), STOCK[P08])
        before = c.w(c.CACHE_MODE)
        self.assertEqual(c.arm(c.stub_at(S12D), H, OFF, 0), stock_slot)
        self.assertEqual(c.w(c.CACHE_MODE), before)                # FUN_c02cf490's cache untouched
        for mode in (0x00, 0x01, 0x23):                            # other modes: the firmware's own answer
            c.put(c.CACHE_MODE, 0xFFFFFFFF)
            self.assertEqual(c.arm(c.stub_at(S12D), H, mode, 0), c.gettone(H, mode, 0), mode)
        self.unpick(c)
        self.assertEqual(c.arm(c.stub_at(S124)), ROOT)
        v = c.lvb()
        self.assertGreaterEqual(v['calls124'], 3); self.assertGreaterEqual(v['calls12d'], 4)

    def test_makernote_0x34_sees_the_stock_matrix_in_the_live_block(self):
        """Camera 2026-11-04 (validation/20261104-lvb-sup-01): 0x34 carried the LUT's matrix."""
        c = self.cam()
        obj = U.U.F6.FAKE + 0xF000
        self.assertEqual(c.arm(c.stub_at(S34), obj, 0), obj + 0x1C)          # not installed: the real block
        self.pick(c, 'M.cube')
        mat = [x & 0x7FF for x in c.lvb()['mat']]
        words = [0x11111111] + mat + mat + list(range(100, 100 + 0x3D - 19))     # as the camera held it
        c.mu.mem_write(obj + 0x1C, struct.pack('<61I', *words))
        got = c.arm(c.stub_at(S34), obj, 0)
        self.assertNotEqual(got, obj + 0x1C)
        out = list(struct.unpack('<61I', bytes(c.mu.mem_read(got, 244))))
        ident = [512, 0, 0, 512, 0, 0, 512, 0, 0]
        self.assertEqual(out, [0x11111111] + ident + ident + words[19:])
        self.assertEqual(struct.unpack('<61I', bytes(c.mu.mem_read(obj + 0x1C, 244))), tuple(words))   # untouched
        self.unpick(c)
        self.assertEqual(c.arm(c.stub_at(S34), obj, 0), obj + 0x1C)


    def test_power_off_puts_everything_back_and_clears_the_pq_caches(self):
        """Camera 2026-11-04: a warm restart with a LUT row on froze (validation/20261104-lvb-sup-01)."""
        c = self.cam()
        self.pick(c, 'M.cube')
        self.assertEqual(c.lvb()['installed'], 1)
        c.put(0xC2F19D44, 0x1234); c.put(0xC2F19D48, 0x1234); c.put(c.CACHE_MODE, OFF)
        # since 2026-11-08 one object in both lists, COL-Share's (the root and the PQ caches, moved from LUT's
        # lvb_poweroff with the root words); LUT registers none (camera: the lists were full, lvb never ready)
        ours = [o for o, _ in c.registered if c.w(o + 4) & 1 == 0 and c.w(o + 12) & 1]
        self.assertEqual(len(ours), 2)
        self.assertEqual(len(set(ours)), 1)
        _api, state = c.lut()
        self.assertFalse(any(state <= o < state + 4096 for o in ours))   # not LUT's
        from unicorn import UC_HOOK_CODE
        import test_sup_native as SN
        for o in sorted(set(ours)):
            self.assertEqual(c.w(o), o - 8)
            at, sps = c.w(o + 12) & ~1, []
            SN.ORIGINAL_HOOK(c.mu, UC_HOOK_CODE, lambda mu, a, n, d: sps.append(mu.reg_read(U.N.T3.UC_ARM_REG_SP)),
                             None, at, at)
            sp4 = (U.N.T3.STACK - 0x1000) & ~7 | 4                     # sp = 4 (mod 8), as the firmware may
            c.call(c.w(c.w(o) + 12), r0=o, r1=4, sp=sp4)
            self.assertTrue(sps and all(sp % 8 == 0 for sp in sps), [hex(x) for x in sps])   # AAPCS at the C routine
        self.assertEqual(c.roots(), STOCK)
        self.assertEqual((c.w(0xC2F19D44), c.w(0xC2F19D48), c.w(c.CACHE_MODE)), (0xFFFFFFFF,) * 3)   # ctx1 too (11-05)
        for o in sorted(set(ours)):
            c.call(c.w(c.w(o) + 12), r0=o, r1=4)                         # the second list: harmless
        self.assertEqual(c.roots(), STOCK)
        self.assertEqual(c.invoke(4, 50), 0)                             # after power-off: no refit
        self.assertEqual((c.lvb()['installed'], c.roots()), (0, STOCK))

    def test_the_entry_clears_the_pq_caches(self):
        c = self.cam()
        self.assertEqual((c.w(0xC2F19D44), c.w(0xC2F19D48), c.w(c.CACHE_MODE)), (0xFFFFFFFF,) * 3)   # ctx1 too (11-05)


if __name__ == '__main__':
    unittest.main()


# ---------------------------------------------------------------- the joint-fit file (.JFT, jft.py) path
P28, P50 = ROOT + 0x28, ROOT + 0x50
STOCK28, STOCK50 = (0xC2F1AAE8, 35), (0xC0B3AB1C, 36)
S129, YGW, YG_SHADOW = 0xC02C55B4, 0xC010A160, 0x30212140


@unittest.skipIf(U.N.T4.Uc is None or not U.N.T3.IMAGE.exists() or not SEG1.exists(),
                 'requires Unicorn, firmware and seg1; skipped is unverified')
class JftNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        LvbNativeTests.setUpClass.__func__(cls)
        import jft
        cls.jft = jft
        e = next(x for x in cls.ldoc['luts'] if x['filename'] == 'M.cube')
        sha = L.record_identity(e)                                         # the record's key (the file, by name)
        data, cls.stats = jft.convert(cls.cubes['M.cube'], 6, 1, 100, sha, 1)       # rec709 / gamma24, as the tags; matrix off (no author line, 11-05)
        cls.u = jft.unpack(data)
        cls.jpath = '\\' + jft.path_for(sha.hex()).replace('/', '\\')
        cls.jfiles = dict(cls.lfiles); cls.jfiles[cls.jpath] = data
        stale = bytearray(data); struct.pack_into('<I', stale, 32, 50)                 # another strength in the key
        cls.stale = dict(cls.lfiles); cls.stale[cls.jpath] = bytes(stale)

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    cam_of = lambda self, files: Camera(files, self.ar)
    pick = LvbNativeTests.pick
    setter = CN.ClistNativeTests.setter

    def setUp(self):
        Camera.lvb_fw = []

    def cursor_to_m(self, c):
        """M picked in the COLOR menu (open, the row, close: on_pick -> its set from the file; Bei 11-10: a row's
        set is made when it is picked, not ahead)."""
        rows = [e['filename'] for e in self.ldoc['luts'] if e['enabled']]
        c.run(c.w(0xC0D119FC), r0=0)
        CN.ClistNativeTests.pick_row(self, c, 16 + rows.index('M.cube'))
        c.run(c.w(0xC0D11A00), r0=0)

    def lvb_extra(self, c):
        _api, state = c.lut()
        blob = bytes(c.mu.mem_read(state, 4096))
        at = next(i for i in range(0, 4096, 4) if struct.unpack_from('<I', blob, i)[0] == MAGIC)
        w = struct.unpack_from('<64I', blob, at)
        # magic..mat (23), calls34, poffs, ctx 4 x 4, poff 4 -> jfts, ygam_posts, why[4]
        return dict(jfts=w[23 + 2 + 16 + 4], ygam_posts=w[23 + 2 + 16 + 5], why=list(w[23 + 2 + 16 + 6:23 + 2 + 16 + 10]))

    def off_record(self, c, holder, rec, n, mode=OFF):
        ptr, cnt = c.w(holder), c.w(holder + 4)
        raw = bytes(c.mu.mem_read(ptr, cnt * rec))
        i = [struct.unpack_from('<I', raw, k * rec)[0] for k in range(cnt)].index(mode)
        return ptr, raw[i * rec + 4:i * rec + 4 + n]

    def test_a_converted_row_puts_the_files_tables_on_the_isp(self):
        c = self.cam_of(self.jfiles)
        self.assertEqual(self.lvb_extra(c)['jfts'], 0)                       # nothing picked: no set made
        self.assertEqual((c.w(P28), c.w(P28 + 4)), STOCK28)                  # still stock until the row shows
        self.cursor_to_m(c)
        self.assertEqual(self.lvb_extra(c)['jfts'], 1)                       # picked: M's set from the file
        hw = self.u['hw']
        ptr, rec = self.off_record(c, P28, 0x14, 14)
        self.assertNotEqual(ptr, STOCK28[0])
        self.assertEqual(list(struct.unpack('<4hHHh', rec)), hw['ycmat'])
        ptr, rec = self.off_record(c, P50, 0x124, 288)
        self.assertNotEqual(ptr, STOCK50[0])
        self.assertEqual(list(struct.unpack('<72H', rec[144:])), [v for p in hw['ceq'] for v in p])
        self.assertEqual(list(struct.unpack('<72H', rec[:144])),                # ORG untouched
                         list(struct.unpack('<72H', bytes(c.mu.mem_read(STOCK50[0] + [struct.unpack_from('<I', bytes(c.mu.mem_read(STOCK50[0] + k * 0x124, 4)))[0] for k in range(36)].index(OFF) * 0x124 + 4, 144)))))
        self.assertEqual(list(c.entry(c.w(P08), c.w(P08 + 4))), hw['m2'])          # set 2: the chroma
        self.assertEqual(list(c.entry(c.w(P10), c.w(P10 + 4))), hw['m1'])          # set 1: the luma (JFIT v5)
        tabs = c.tone_tables()
        self.assertEqual(len(tabs), 3)
        for k in range(3):
            self.assertTrue((c.tone_at(tabs[k]) == hw['tone'][k]).all(), k)
        # back to a stock mode: everything stock at once
        CN.ClistNativeTests.pick_row(self, c, 6, site='MJ')
        self.assertEqual((c.w(P28), c.w(P28 + 4)), STOCK28)
        self.assertEqual((c.w(P50), c.w(P50 + 4)), STOCK50)

    def test_makernote_0x129_sees_the_stock_root(self):
        c = self.cam_of(self.jfiles)
        self.cursor_to_m(c)
        got = c.arm(c.stub_at(S129))
        self.assertNotEqual(got, ROOT)
        self.assertEqual((c.w(got + 0x28), c.w(got + 0x2C)), STOCK28)
        self.assertEqual((c.w(got + 0x08), c.w(got + 0x0C)), STOCK[P08])
        self.assertEqual((c.w(got + 0x50), c.w(got + 0x54)), STOCK50)
        CN.ClistNativeTests.pick_row(self, c, 6, site='MJ')
        self.assertEqual(c.arm(c.stub_at(S129)), ROOT)                      # stock row: the real root

    def ygam_call(self, c, ctx):
        try:
            c.mu.mem_map(0x30200000, 0x100000)
        except Exception:
            pass
        buf = U.U.F6.FAKE + 0xA000
        c.mu.mem_write(buf, bytes(0x544))
        c.call(YGW, r0=buf, r1=ctx, thumb=True)
        base = c.w(0xC07D4360 + 4 * ctx)
        return list(struct.unpack('<18I', bytes(c.mu.mem_read((base + YG_SHADOW) & 0xFFFFFFFF, 72))))

    def test_ygam_after_the_stock_write_on_ctx0_and_ctx1(self):
        """ctx 0 (LV) and ctx 1 (stills: 11-05 JPEGs came out red without it) take the file's YGAM."""
        c = self.cam_of(self.jfiles)
        w = c.w(YGW)
        self.assertTrue((w & 0xF800) == 0xF000 and (w >> 16) & 0xD000 == 0x9000, hex(w))   # the entry is a B.W now
        stock0 = self.ygam_call(c, 0)                                          # stock row: the firmware's own words
        self.assertNotEqual(stock0, self.u['hw']['ygam'])
        self.cursor_to_m(c)
        self.assertEqual(self.ygam_call(c, 0), self.u['hw']['ygam'])
        self.assertEqual(self.ygam_call(c, 1), self.u['hw']['ygam'])          # stills context too (11-05)
        base0 = (c.w(0xC07D4360) + YG_SHADOW) & 0xFFFFFFFF
        c.mu.mem_write(base0, struct.pack('<18I', *([0x5A5A5A5A] * 18)))
        self.ygam_call(c, 1)                                                  # a ctx 1 write must not touch ctx 0
        self.assertEqual(list(struct.unpack('<18I', bytes(c.mu.mem_read(base0, 72)))), [0x5A5A5A5A] * 18)
        self.assertGreaterEqual(self.lvb_extra(c)['ygam_posts'], 1)
        CN.ClistNativeTests.pick_row(self, c, 6, site='MJ')
        self.assertEqual(self.ygam_call(c, 0), stock0)

    def test_a_stale_file_falls_back_to_the_fit(self):
        c = self.cam_of(self.stale)
        self.assertEqual(self.lvb_extra(c)['jfts'], 0)
        self.cursor_to_m(c)
        self.assertEqual((c.w(P28), c.w(P28 + 4)), STOCK28)                  # the fit's set: YCMAT / CEQ stock
        self.assertNotEqual(c.w(P08), STOCK[P08][0])                         # but its matrix and tones are in

    def with_m1(self, m1):
        """M's file with its set-1 table replaced (and its checksums)"""
        b = bytearray(self.jfiles[self.jpath])
        struct.pack_into('<9h', b, 64 + 12544, *m1)
        struct.pack_into('<I', b, 56, self.jft.fnv(bytes(b[64:64 + self.jft.PAYLOAD])))
        u = self.jft.unpack(bytes(b[:64 + self.jft.PAYLOAD]))
        return self.jft.pack(u['key'], u['hw'], u['stats'], self.jft.read_chart(self.jfiles[self.jpath]))

    def test_set_1_and_set_2_come_from_the_file_apart(self):
        """JFIT v5 (2026-11-11): root+0x10 (set 1, the luma) gets the file's m1, root+0x08 (set 2) its m2, each in its own
        OFF record; MakerNote 0x34's copy shows both as the stock identity."""
        m2 = self.u['hw']['m2']
        m1 = [m2[0] + 37, m2[1] - 11, m2[2] + 5, m2[3] - 21, m2[4] + 9, m2[5], m2[6] + 13, m2[7] - 4, m2[8] + 2]
        c = self.cam_of(dict(self.jfiles, **{self.jpath: self.with_m1(m1)}))
        self.cursor_to_m(c)
        self.assertEqual(self.lvb_extra(c)['jfts'], 1)
        self.assertEqual(list(c.entry(c.w(P10), c.w(P10 + 4))), m1)
        self.assertEqual(list(c.entry(c.w(P08), c.w(P08 + 4))), m2)
        self.assertNotEqual(c.w(P10), c.w(P08))
        obj = U.U.F6.FAKE + 0xF000
        words = [0x11111111] + [x & 0x7FF for x in m1] + [x & 0x7FF for x in m2] + list(range(100, 100 + 0x3D - 19))
        c.mu.mem_write(obj + 0x1C, struct.pack('<61I', *words))
        out = list(struct.unpack('<61I', bytes(c.mu.mem_read(c.arm(c.stub_at(S34), obj, 0), 244))))
        ident = [512, 0, 0, 512, 0, 0, 512, 0, 0]
        self.assertEqual(out, [0x11111111] + ident + ident + words[19:])
        CN.ClistNativeTests.pick_row(self, c, 6, site='MJ')                  # a stock mode: both stock again
        self.assertEqual((c.w(P10), c.w(P08)), (STOCK[P10][0], STOCK[P08][0]))

    def test_0x34_finds_the_sets_the_hardware_holds_divided_by_2_to_the_shift(self):
        """Camera 2026-11-11 (validation/20261111-untie-live): a v5 Fuji 3513 (shift 1) -- records 441 / 364, the live
        block 220 / 182 (toward zero: -109 -> -54); the exact-match scrub missed them, 0x34 carried the LUT."""
        m2 = self.u['hw']['m2']
        m1 = [m2[0] + 37, m2[1] - 11, m2[2] + 5, m2[3] - 21, m2[4] + 9, m2[5], m2[6] + 13, m2[7] - 4, m2[8] + 2]
        u = self.jft.unpack(self.with_m1(m1)[:64 + self.jft.PAYLOAD])
        hw = dict(u['hw'], shift=1)
        data = self.jft.pack(u['key'], hw, u['stats'], self.jft.read_chart(self.jfiles[self.jpath]))
        c = self.cam_of(dict(self.jfiles, **{self.jpath: data}))
        self.cursor_to_m(c)
        self.assertEqual(self.lvb_extra(c)['jfts'], 1)
        half = lambda m: [(-((-v) >> 1) if v < 0 else v >> 1) & 0x7FF for v in m]
        obj = U.U.F6.FAKE + 0xF000
        ident = [512, 0, 0, 512, 0, 0, 512, 0, 0]
        for a, b in ((half(m1), half(m2)), (m1, m2)):
            words = [0x11111111] + [x & 0x7FF for x in a] + [x & 0x7FF for x in b] + list(range(100, 100 + 0x3D - 19))
            c.mu.mem_write(obj + 0x1C, struct.pack('<61I', *words))
            out = list(struct.unpack('<61I', bytes(c.mu.mem_read(c.arm(c.stub_at(S34), obj, 0), 244))))
            self.assertEqual(out, [0x11111111] + ident + ident + words[19:])
        other = [0x11111111] + [x & 0x7FF for x in half([v + 9 for v in m2])] + [0] * (0x3D - 10)   # not ours: kept
        c.mu.mem_write(obj + 0x1C, struct.pack('<61I', *other))
        out = list(struct.unpack('<61I', bytes(c.mu.mem_read(c.arm(c.stub_at(S34), obj, 0), 244))))
        self.assertEqual(out, other)

    def test_an_older_jfit_file_falls_back_to_the_fit(self):
        """JFIT_VERSION 8 (2026-11-24, the target follows the Color matrix): a file an older fit made (+40 = 1 .. 7) is
        stale -- not read (why 4); a v4-sized one (no m1) or a v5-sized one (no CKNEE block) is refused by its size too (why 2)."""
        self.assertEqual((self.u['jfit_version'], self.jft.JFIT_VERSION), (8, 8))
        for n in (12544, 12564):
            short = bytearray(self.jfiles[self.jpath][:64 + n]); struct.pack_into('<I', short, 12, 64 + n)
            c = self.cam_of(dict(self.lfiles, **{self.jpath: bytes(short)}))
            self.cursor_to_m(c)
            self.assertEqual(self.lvb_extra(c)['jfts'], 0, n)
        for v in (1, 2, 3, 4, 5, 6, 7):
            old = bytearray(self.jfiles[self.jpath]); struct.pack_into('<I', old, 40, v)
            c = self.cam_of(dict(self.lfiles, **{self.jpath: bytes(old)}))
            self.cursor_to_m(c)
            self.assertEqual(self.lvb_extra(c)['jfts'], 0, v)                # (the same bytes with +40 = 5: 1, above)
            lc = c.lut_cols()                                                  # stale = not converted: M is no row (11-10:
            self.assertEqual((lc['n'], lc['map'][0]), (1, 1), v)              # only rows' files are read, at their pick)

    def test_power_off_puts_the_new_roots_back(self):
        c = self.cam_of(self.jfiles)
        self.cursor_to_m(c)
        ours = [o for o, _ in c.registered if c.w(o + 4) & 1 == 0 and c.w(o + 12) & 1]
        for o in sorted(set(ours)):                                      # LUT's and COL-Share's
            c.call(c.w(c.w(o) + 12), r0=o, r1=4)
        self.assertEqual((c.w(P28), c.w(P28 + 4)), STOCK28)
        self.assertEqual((c.w(P50), c.w(P50 + 4)), STOCK50)
        before = self.lvb_extra(c)['ygam_posts']
        self.ygam_call(c, 0)
        self.assertEqual(self.lvb_extra(c)['ygam_posts'], before)             # the hook is inert after power-off


# ---------------------------------------------------------------- JFIT v6 (2026-11-11): the CKNEE through the PQ tables
KN_PTR = (0xC0B38B84, 0xC0B3F094, 0xC0B3F8F4)                  # Acq, Monit, Movie {table, count}
KN_STOCK = (0xC0B39078, 0xC3424E48, 0xC34251F0)
KN_DESC = (0xC0B39B04, 0xC0B3F6C0, 0xC0B3FEF8)                  # desc 0x1F +4 en, +5 up (+6, +7: 0)
KN_MAGIC = 0x31454E4B
KNEE_CODES = [157, 14, 30, 21, 227, 9, 400, 0]                 # knee, slope for +Cb, -Cb, +Cr, -Cr


@unittest.skipIf(U.N.T4.Uc is None or not U.N.T3.IMAGE.exists() or not SEG1.exists(),
                 'requires Unicorn, firmware and seg1; skipped is unverified')
class KneeNativeTests(unittest.TestCase):
    """research/imaging-hw/isp-colour-blocks-20260927/blocks-20261104/cknee-write-point.md §4.1 (candidate A): a v6 .JFT's
    CKNEE goes to the ISP through the three PQ parameter objects' table {pointer, count} and desc 0x1F's en / up -- no
    hook.  On: our record (resident) -> the pointers -> en, up.  Off: en 0 first (up stays 1: the periodic post writes
    the stock knee), the stock pointers and up 0 only at a later call, LVB_KN_HOLD (2 s) on.  Power-off: the loader's
    journal, en before the pointers.  Never en 1 on the stock (zero) record."""

    @classmethod
    def setUpClass(cls):
        JftNativeTests.setUpClass.__func__(cls)
        u = cls.jft.unpack(cls.jfiles[cls.jpath])
        cls.knee = cls.repack(u, KNEE_CODES)
        cls.plain = cls.repack(u, None)

    @classmethod
    def repack(cls, u, codes):
        hw = dict(u['hw'], knee=codes)
        return cls.jft.pack(u['key'], hw, u['stats'], u['chart'])

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    cam_of = JftNativeTests.cam_of
    cursor_to_m = JftNativeTests.cursor_to_m
    pick = LvbNativeTests.pick
    unpick = LvbNativeTests.unpick
    setter = CN.ClistNativeTests.setter

    def setUp(self):
        Camera.lvb_fw = []

    def cam(self, data):
        return self.cam_of(dict(self.jfiles, **{self.jpath: data}))

    def words(self, c):
        """the nine: three {table, count}, three desc words (en | up << 8 | ...)"""
        return [(c.w(a), c.w(a + 4)) for a in KN_PTR], [c.w(a) for a in KN_DESC]

    STOCK9 = ([(a, 1) for a in KN_STOCK], [0, 0, 0])

    def kn(self, c):
        """lvb_mem.kn (lvb.c), by its magic in the lvb region"""
        block, n = LvbNativeTests.kept(self, c)[0]
        raw = bytes(c.mu.mem_read(block, n))
        at = next(i for i in range(0, n, 4) if struct.unpack_from('<I', raw, i)[0] == KN_MAGIC)
        w = struct.unpack_from('<18I', raw, at)
        return dict(claimed=w[1], on=w[2], pend=w[3], buf=w[4], rec=[w[6:10], w[10:14]], enables=w[14], switches=w[15],
                    offs=w[16], restores=w[17], at=block + at)

    def watch(self, c):
        """every write to the nine words and lvb's region, in order: (address, size)"""
        from unicorn import UC_HOOK_MEM_WRITE
        log = []
        block, n = LvbNativeTests.kept(self, c)[0]
        h = [c.mu.hook_add(UC_HOOK_MEM_WRITE, lambda mu, acc, a, sz, v, d: log.append((a, sz, v)), None, lo, hi)
             for lo, hi in ((0xC0B38B80, 0xC0B3FF00), (block, block + n))]
        return log, lambda: [c.mu.hook_del(x) for x in h]

    @staticmethod
    def first(log, addrs):
        return min((i for i, (a, sz, _v) in enumerate(log) for b, m in addrs if b <= a < b + m), default=None)

    @staticmethod
    def last(log, addrs):
        return max((i for i, (a, sz, _v) in enumerate(log) for b, m in addrs if b <= a < b + m), default=None)

    def test_a_knee_file_points_the_three_tables_at_our_record_then_turns_en_up_on(self):
        c = self.cam(self.knee)
        self.assertEqual(self.words(c), self.STOCK9)                          # nothing until the row shows
        self.assertEqual(self.kn(c)['claimed'], 1)
        log, done = self.watch(c)
        self.cursor_to_m(c)
        done()
        ptrs, desc = self.words(c)
        rec = ptrs[0][0]
        self.assertEqual(ptrs, [(rec, 1)] * 3)                                 # all three classes: JPG, STILL LV, CINE LV / MOV
        want = self.jft.knee_record(self.jft.unpack(self.knee)['hw'])
        self.assertEqual(bytes(c.mu.mem_read(rec, 16)), want)
        self.assertEqual(want[:4], b'\0' * 4)                                  # thr 0
        self.assertEqual(struct.unpack('<2H2B2H2B', want[4:]), (157, 30, 14, 21, 227, 400, 9, 0))   # A, C, B, D halves
        self.assertEqual(desc, [0x0001, 0x0101, 0x0101])                       # en 1; up 1 Monit / Movie, Acq's 0
        k = self.kn(c)
        self.assertEqual((k['on'], k['enables']), (1, 1))
        self.assertTrue(k['at'] <= rec < k['at'] + 72)                         # resident (lvb_mem), not in a borrowed set
        for q, m in NS.borrows(c)[2].items():
            self.assertFalse(q <= rec < q + m)
        # the order: the record, then the pointers, then en / up
        r_last = self.last(log, [(rec, 16)])
        p_first, p_last = self.first(log, [(a, 8) for a in KN_PTR]), self.last(log, [(a, 8) for a in KN_PTR])
        e_first = self.first(log, [(a, 2) for a in KN_DESC])
        self.assertIsNotNone(r_last); self.assertIsNotNone(e_first)
        self.assertLess(r_last, p_first); self.assertLess(p_last, e_first)
        self.assertFalse([x for x in log if any(a + 2 <= x[0] < a + 4 for a in KN_DESC)])   # +6 / +7 never written

    def test_the_saved_knee_row_is_on_from_the_entry(self):
        """a saved active row with a knee file (COLOR on the LUT row): lc_attached -> lvb_refresh puts the knee on with
        the roots -- no menu, no cursor"""
        doc = L.configure(self.ldoc, 'M.cube', active=True)
        files = dict(self.jfiles, **{self.jpath: self.knee})
        files[LN.BIN], _ = P.build_sup(LN.MUTANT_SOURCE or P.SOURCE, collection=doc)
        c = Camera.__new__(Camera); c.color_setting = 0xC
        Camera.__init__(c, files, self.ar); c.lvb_fw = []
        self.assertEqual(c.lvb()['installed'], 1)
        ptrs, desc = self.words(c)
        self.assertEqual(desc, [0x0001, 0x0101, 0x0101])
        self.assertEqual(bytes(c.mu.mem_read(ptrs[0][0], 16)), self.jft.knee_record(self.jft.unpack(self.knee)['hw']))

    def test_off_en_first_then_after_the_hold_the_stock_tables_and_up(self):
        c = self.cam(self.knee)
        self.cursor_to_m(c)
        rec = self.words(c)[0][0][0]
        log, done = self.watch(c)
        self.unpick(c)                                                         # a stock mode: the menu's close
        done()
        ptrs, desc = self.words(c)
        self.assertEqual(ptrs, [(rec, 1)] * 3)                                 # the pointers stay on our record ...
        self.assertEqual(desc, [0x0000, 0x0100, 0x0100])                       # ... en 0; up still 1 (the stock knee via
        self.assertFalse([x for x in log if any(a <= x[0] < a + 8 for a in KN_PTR)])   # the periodic post)
        self.assertEqual((self.kn(c)['on'], self.kn(c)['pend']), (0, 1))
        self.assertEqual(bytes(c.mu.mem_read(rec, 16)), self.jft.knee_record(self.jft.unpack(self.knee)['hw']))
        c.invoke(8, 0xFFFFFFFF)                                                # another call at once: still held
        self.assertEqual(self.words(c)[1], [0x0000, 0x0100, 0x0100])
        c.ms = getattr(c, 'ms', 0) + 2500                                     # LVB_KN_HOLD later
        log, done = self.watch(c)
        c.invoke(8, 0xFFFFFFFF)
        done()
        self.assertEqual(self.words(c), self.STOCK9)
        self.assertEqual((self.kn(c)['pend'], self.kn(c)['restores']), (0, 1))
        self.assertLess(self.last(log, [(a, 8) for a in KN_PTR]), self.first(log, [(a + 1, 1) for a in KN_DESC]))   # pointers, then up

    def test_power_off_puts_the_nine_back_en_before_the_pointers(self):
        c = self.cam(self.knee)
        self.cursor_to_m(c)
        self.assertNotEqual(self.words(c), self.STOCK9)
        log, done = self.watch(c)
        for o in [o for o, _ in c.registered]:                                 # COL-Share's routine and the loader's journal
            c.call(c.w(c.w(o) + 12), r0=o, r1=4)
        done()
        self.assertEqual(self.words(c), self.STOCK9)
        self.assertLess(self.first(log, [(a, 4) for a in KN_DESC]), self.first(log, [(a, 8) for a in KN_PTR]))
        c.invoke(4, 50); c.ms = getattr(c, 'ms', 0) + 5000; c.invoke(8, 0xFFFFFFFF)   # late calls: nothing comes back
        self.assertEqual(self.words(c), self.STOCK9)

    def test_a_file_without_a_knee_never_touches_them(self):
        c = self.cam(self.plain)
        self.assertIsNone(self.jft.unpack(self.plain)['hw']['knee'])
        log, done = self.watch(c)
        self.cursor_to_m(c)
        self.unpick(c)
        self.cursor_to_m(c)
        done()
        self.assertEqual(self.words(c), self.STOCK9)
        self.assertFalse([x for x in log if any(a <= x[0] < a + 8 for a in KN_PTR + KN_DESC)])
        self.assertEqual(self.lvb_extra(c)['jfts'], 2)                          # the file was used (twice), its other tables in
        self.assertNotEqual(c.w(P28), STOCK28[0])
        k = self.kn(c)
        self.assertEqual((k['on'], k['enables']), (0, 0))

    lvb_extra = JftNativeTests.lvb_extra

    def test_the_cursor_shows_each_rows_knee_at_once(self):
        """menu open, the COLOR cursor (COL-Share's v3 preview, lvb_preview): M on -- its knee; a stock mode -- en 0; M
        again -- on with the same record (no new one); closed on the stock mode -- off, the hold, then stock."""
        c = self.cam(self.knee)
        c.run(c.w(0xC0D119FC), r0=0)                                           # the COLOR menu opens
        CN.ClistNativeTests.pick_row(self, c, 16)
        ptrs, desc = self.words(c)
        self.assertEqual(desc, [0x0001, 0x0101, 0x0101])
        rec = ptrs[0][0]
        CN.ClistNativeTests.pick_row(self, c, 6)
        self.assertEqual(self.words(c)[1], [0x0000, 0x0100, 0x0100])
        CN.ClistNativeTests.pick_row(self, c, 16)
        self.assertEqual(self.words(c), ([(rec, 1)] * 3, [0x0001, 0x0101, 0x0101]))
        self.assertEqual((self.kn(c)['switches'], self.kn(c)['enables']), (1, 2))
        CN.ClistNativeTests.pick_row(self, c, 6)
        c.run(c.w(0xC0D11A00), r0=0)                                           # closed on the stock mode
        self.assertEqual(self.words(c)[1], [0x0000, 0x0100, 0x0100])
        c.ms = getattr(c, 'ms', 0) + 2500
        c.invoke(8, 0xFFFFFFFF)
        self.assertEqual(self.words(c), self.STOCK9)

    def test_a_second_knee_goes_into_the_other_record(self):
        """two rows with a knee each, the cursor between them while on: the new record is written into the one the ISP
        is not reading, then the pointers move, en stays 1"""
        e = next(x for x in self.ldoc['luts'] if x['filename'] == 'T.cube')
        sha = L.record_identity(e)
        u = self.jft.unpack(self.knee)
        alt = [100, 19, 100, 19, 100, 19, 100, 19]
        tfile = self.jft.pack((sha, *u['key'][1:]), dict(u['hw'], knee=alt), u['stats'], u['chart'])
        tpath = '\\' + self.jft.path_for(sha.hex()).replace('/', '\\')
        c = self.cam_of(dict(self.jfiles, **{self.jpath: self.knee, tpath: tfile}))
        self.assertEqual(c.lut_cols()['n'], 2)
        c.run(c.w(0xC0D119FC), r0=0)
        CN.ClistNativeTests.pick_row(self, c, 16); a = self.words(c)
        log, done = self.watch(c)
        CN.ClistNativeTests.pick_row(self, c, 17); b = self.words(c)
        done()
        recs = {bytes(c.mu.mem_read(x[0][0][0], 16)) for x in (a, b)}
        self.assertEqual(recs, {self.jft.knee_record(u['hw']), self.jft.knee_record(dict(knee=alt))})
        self.assertNotEqual(a[0][0][0], b[0][0][0])
        self.assertEqual((a[1], b[1]), ([0x0001, 0x0101, 0x0101],) * 2)
        self.assertFalse([x for x in log if any(d <= x[0] < d + 4 for d in KN_DESC)])   # en / up never dropped
        self.assertLess(self.last(log, [(b[0][0][0], 16)]), self.first(log, [(p_, 8) for p_ in KN_PTR]))
        self.assertFalse([x for x in log if a[0][0][0] <= x[0] < a[0][0][0] + 16])       # the one being read: untouched
        CN.ClistNativeTests.pick_row(self, c, 16)
        self.assertEqual(self.words(c), a)                                     # back: the first record again
        c.run(c.w(0xC0D11A00), r0=0)


# ---------------------------------------------------------------- 0.1.5test: RAW-View's gain rule on CinemaDNG 12-bit
GS_SITE, GS_WORD = 0xC0313244, 0xE595200C          # ldr r2, [r5, #0xc]   (FUN_c03131e0: gain_state)
DG_SITE, DG_WORD = 0xC032F728, 0xE59C6000          # ldr r6, [ip]         (the final RAW_CORR digital gain, Q10)
GN_MAGIC = 0x314E4147
# 0.1.18test: the camera's runtime state (research/imaging-hw/notes/GAIN_STATE_RUNTIME_VARS.md; camera 2026-12-09)
PR_ISO, PR_REL, PR_DIG = 0xC0208370, 0xC00B8860, 0xC030C930                                 # 0.2.5test: the prediction
PR_GUARDS, PR_OV_ON, PR_OV, PR_FREL = (0xC343B664, 0xC31CC040, 0xC343A6B8), 0xC343A920, 0xC343A790, 0xC343A6B0
CAM_GUARD, CAM_MODE, CAM_FMT, CAM_BITS = 0xC31F8C90, 0xC31F86E0, 0xC31F86A8, 0xC31F86A4   # CameraMgr applied copy
LVM_GUARD, LVM_MODE = 0xC375D838, 0xC375D7D4                                             # LiveViewModeMgr key
PQ_LASTCMD = 0xC3413CF4
CS_LAY = CN.CS.layout(CN.CU.ROWS_PRODUCT)                  # colshare.c struct cols (build_colshare.layout; 0.2.8test)


@unittest.skipIf(U.N.T4.Uc is None or not U.N.T3.IMAGE.exists() or not SEG1.exists(),
                 'requires Unicorn, firmware and seg1; skipped is unverified')
class GainNativeTests(unittest.TestCase):
    """lvb.c lvb_gs_stub / lvb_dg_stub (RAW-View rv_resident.S stub_gs / stub_dg, COLS): run through the real veneers
    and stub bytes, the firmware's state as memory words.  On = a LUT set shown (root+0x08) && the camera's runtime
    state is CINE / STILL standby (0.1.18test: CameraMgr's applied copy + LiveViewModeMgr's key, not the menu settings
    bank) && not playback; then bank 0's RAW_CORR -> 0x400 (+ stills' JPEG passes); 0.2.1test: CINE standby on
    CinemaDNG 12-bit alone also takes gain state 7 (0 -> 7), every other state the firmware's.  What this does NOT
    show: that the camera runs FUN_c03131e0 again soon after a change (RAW-View's camera run says it does), the
    picture, AE, the recorded DNG."""

    @classmethod
    def setUpClass(cls):
        import os
        if os.environ.get('LUT_MUTANT_SOURCE'):                    # mutate_gain.py: a mutated native/ copy
            LN.MUTANT_SOURCE = os.environ['LUT_MUTANT_SOURCE']
        JftNativeTests.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    cam_of = JftNativeTests.cam_of
    cursor_to_m = JftNativeTests.cursor_to_m
    unpick = LvbNativeTests.unpick
    setter = CN.ClistNativeTests.setter
    HELPER = U.U.F6.FAKE + 0xA800                     # r5 at site A: [r5 + 0xc] = gain_state
    GAINW = U.U.F6.FAKE + 0xA900                      # ip at site B: the clamped gain word

    def setUp(self):
        Camera.lvb_fw = []

    def cam(self, files=None, before=None):
        class C(Camera):
            def page_entries(cam):
                super().page_entries()
                if before:
                    before(cam)
        c = C(files or self.jfiles, self.ar)
        self.fmt(c)
        return c

    def fmt(self, c, mode=1, fmt=0, bits=0, lv=1, guard=1, lv_guard=1, last=2):
        """mode / lv: CameraMgr +0x44 / LiveViewModeMgr key.mode (CINE standby 1, STILL 0, recording 2)"""
        c.put(CAM_GUARD, guard); c.put(CAM_MODE, mode); c.put(CAM_FMT, fmt); c.put(CAM_BITS, bits)
        c.put(LVM_GUARD, lv_guard); c.put(LVM_MODE, lv)
        c.put(PQ_LASTCMD, last)

    def veneer(self, c, site):
        """0.2.8test: the site is COL-Share's (api v4) -- a bl to its veneer (r0 = its struct cols); returns the veneer
        and LUT's gain block (&M->gn: the ctx LUT handed in with gain(), COL-Share's gent table)."""
        w = c.w(site)
        self.assertEqual(w >> 24, 0xEB, hex(w))
        v = c.stub_at(site)
        self.assertEqual((c.w(v), c.w(v + 4)), (0xE59F0000, 0xE59FF000))   # ldr r0, [pc]; ldr pc, [pc]
        L = c.w(v + 8)
        self.assertEqual(L, c.stub_ctx())                                  # COL-Share's, as every list site's
        n = c.w(L + CS_LAY['ngent'])
        ents = [struct.unpack('<4I', bytes(c.mu.mem_read(L + CS_LAY['gent'] + 16 * i, 16))) for i in range(n)]
        lut = [e for e in ents if e[3] == 0x3454554C]
        self.assertEqual(len(lut), 1, ents)
        return v, lut[0][0]

    def gn(self, c):
        _v, g = self.veneer(c, GS_SITE)
        w = struct.unpack('<6I', bytes(c.mu.mem_read(g, 24)))
        return dict(magic=w[0], eff=w[1], p08=list(w[2:4]), na=w[4], nb=w[5])

    def gain_result(self, c):
        _api, state = c.lut()
        blob = bytes(c.mu.mem_read(state, 4096))
        at = next(i for i in range(0, 4096, 4) if struct.unpack_from('<I', blob, i)[0] == MAGIC)
        return struct.unpack_from('<I', blob, at + 4 * 72)[0]       # lut4.c: after c2x[9] (words 63..71)

    def regs(self, c, **kw):
        from unicorn import arm_const as A
        names = dict(r3=A.UC_ARM_REG_R3, r4=A.UC_ARM_REG_R4, r5=A.UC_ARM_REG_R5, r6=A.UC_ARM_REG_R6,
                     r7=A.UC_ARM_REG_R7, r8=A.UC_ARM_REG_R8, r9=A.UC_ARM_REG_R9, r10=A.UC_ARM_REG_R10,
                     r11=A.UC_ARM_REG_R11, ip=A.UC_ARM_REG_R12)
        for k, v in kw.items():
            c.mu.reg_write(names[k], v & 0xFFFFFFFF)
        return {k: c.mu.reg_read(r) for k, r in names.items()}

    KEEP = dict(r4=0x44444444, r7=0x77777777, r8=0x88888888, r9=0x99999999, r10=0xAAAAAAAA, r11=0xBBBBBBBB)

    def watch_writes(self, c):
        from unicorn import UC_HOOK_MEM_WRITE
        log = []
        h = c.mu.hook_add(UC_HOOK_MEM_WRITE, lambda mu, acc, a, sz, v, d: log.append(a))
        return log, lambda: c.mu.hook_del(h)

    def site_a(self, c, state=0, sp=None):
        """FUN_c03131e0 at 0xC0313244 (through its bl's veneer): the r2 it goes on with"""
        v, _g = self.veneer(c, GS_SITE)
        c.put(self.HELPER + 0xC, state)
        self.regs(c, r5=self.HELPER, r6=936, **self.KEEP)
        kw = {} if sp is None else dict(sp=sp)
        c.call(v, r0=0x0BADF00D, r2=0x12345678, **kw)
        after = self.regs(c)
        self.assertEqual({k: after[k] for k in self.KEEP}, self.KEEP)           # r4..r11 kept
        self.assertEqual((after['r5'], after['r6']), (self.HELPER, 936))
        return c.r(U.N.T3.UC_ARM_REG_R2)

    JPEG1, JPEG2, DNGPASS = 0xC039AF50, 0xC02C0978, 0xC02C0A08              # [sp, #0x58] at site B: bank 1's callers

    def site_b(self, c, gain=0x2000, bank=0, sp=None, caller=JPEG1):
        """0xC032F728 (through its bl's veneer): the r6 the RAW_CORR write goes on with"""
        v, g = self.veneer(c, DG_SITE)
        c.put(self.GAINW, gain)
        self.regs(c, r5=bank, ip=self.GAINW, r6=0x5A5A5A5A, **self.KEEP)
        sp = sp if sp is not None else (U.N.T3.STACK - 0x1000) & ~7 | 4          # sp = 4 (mod 8) there
        c.put(sp + 0x58, caller)
        log, done = self.watch_writes(c)
        r0, sp_after = c.call(v, r0=0x0BADF00D, sp=sp)
        done()
        self.assertEqual(sp_after, sp)
        self.assertFalse([a for a in log if sp - 0x400 <= a < sp + 0x400], [hex(a) for a in log])   # leaf: no stack
        sel = {c.w(g + 24), c.w(g + 28)} - {0}
        ok = lambda a: g <= a < g + 92 or a in (0xC2F19D44, 0xC2F19D48) or any(s <= a < s + 4 for s in sel) or \
            any(s + 92 <= a < s + 132 for s in sel) or \
            any(c.w(s + 8) <= a < c.w(s + 8) + 33 * 8 for s in sel)   # gn (0.2.2test: to +92), the keys, a set's cur / used / slots
        self.assertTrue(all(ok(a) for a in log), [hex(a) for a in log])
        after = self.regs(c)
        self.assertEqual({k: after[k] for k in self.KEEP}, self.KEEP)
        self.assertEqual(after['r5'], bank)
        return after['r6']

    # ---------------------------------------------------------------- install
    def test_both_sites_are_bl_to_veneers_with_the_gain_block(self):
        c = self.cam()
        self.assertEqual(self.gain_result(c), 0)
        g = self.gn(c)
        self.assertEqual((g['magic'], g['eff'], g['p08']), (GN_MAGIC, 0, [0, 0]))
        (va, ga), (vb, gb) = self.veneer(c, GS_SITE), self.veneer(c, DG_SITE)
        self.assertEqual(ga, gb)
        self.assertEqual(vb, va + 16)
        self.assertTrue(U.N.T3.CAVE_LOW <= va < 0xC0730000, hex(va))
        self.assertEqual(c.lvb()['ready'], 1)

    def test_stock_until_a_lut_is_shown(self):
        c = self.cam()
        self.assertEqual(self.site_a(c, 0), 0)
        self.assertEqual(self.site_b(c, 0x2000), 0x2000)
        self.assertEqual(self.gn(c)['eff'], 0)

    # ---------------------------------------------------------------- on
    def test_a_picked_lut_keeps_the_firmware_gain_state_and_1x(self):
        c = self.cam()
        self.cursor_to_m(c)
        self.assertEqual(c.lvb()['installed'], 1)
        g = self.gn(c)
        self.assertEqual(g['p08'][0], c.w(P08))                       # the held set is what root+0x08 shows
        self.assertEqual(self.site_a(c, 0), 7)                         # 0.2.1test: CINE standby, CinemaDNG 12-bit -> 7
        self.assertEqual(self.gn(c)['eff'], 1)
        self.assertEqual(self.gn(c)['na'], 1)
        self.assertEqual(self.site_b(c, 0x2000, bank=0), 0x400)
        self.assertEqual(self.site_b(c, 0x2000, bank=1), 0x2000)       # stills (bank 1): stock
        self.assertEqual(self.site_b(c, 0x400 * 5, bank=2), 0x400 * 5)
        self.assertEqual(self.site_a(c, 1), 1)                         # not standby: the firmware's own state ...
        self.assertEqual(self.site_a(c, 7), 7)
        for other in (2, 3, 4, 5, 6, 8, 9):                            # 0.1.23test: every state the firmware's own
            self.assertEqual(self.site_a(c, other), other, other)
        self.assertEqual(self.gn(c)['eff'], 1)                         # ... and eff kept (recording: B stays 1x)
        self.assertEqual(self.site_b(c, 0x2000), 0x400)
        self.assertEqual(self.gn(c)['na'], 1); self.assertGreaterEqual(self.gn(c)['nb'], 1)   # 0.2.1test: A rewrites standby alone

    def test_recording_rules_untouched_when_the_rule_is_off(self):
        """0.1.20test: eff 0 (no LUT shown) -> a recording's 3 / 5 / 6 stay the firmware's; 0.1.21test: STILL's eff 2
        leaves the capture's own rule (1) and every other state alone"""
        c = self.cam()
        for rec in (3, 5, 6, 7):
            self.assertEqual(self.site_a(c, rec), rec, rec)
        self.cursor_to_m(c)
        self.fmt(c, mode=0, lv=0)
        self.assertEqual(self.site_a(c, 0), 0)                         # STILL standby: stock, eff 2
        self.assertEqual(self.gn(c)['eff'], 2)
        for rec in (1, 3, 5, 6, 7):
            self.assertEqual(self.site_a(c, rec), rec, rec)

    def test_still_mode_is_stock_whatever_the_menu_settings_say(self):
        """0.1.18test (validation/20261209-lv-vs-jpg): in STILL the menu bank still says CinemaDNG 12-bit; the camera's
        runtime state says STILL (0 / 0, read on the camera) -- stock, so the JPEG does not get the gain twice"""
        c = self.cam()
        self.cursor_to_m(c)
        self.assertEqual(self.site_a(c, 0), 7)                         # CINE CinemaDNG 12-bit standby (0.2.1test)
        self.fmt(c, mode=0, lv=0)                                      # STILL LV, as read on the camera
        self.assertEqual(self.site_a(c, 0), 0)                         # 0.1.21test: STILL's standby stays stock (its
        self.assertEqual(self.gn(c)['eff'], 2)                         # LV RAW_CORR follows the ISO), eff 2
        self.assertEqual(self.site_a(c, 1), 1)                         # the capture's stills rule untouched
        self.assertEqual(self.site_b(c, 0x2000, bank=0), 0x400)       # LV 1x, T_k does the gain
        self.assertEqual(self.site_b(c, 0x500, bank=1), 0x400)        # the capture's JPEG passes 1x
        self.assertEqual(self.site_b(c, 0x500, bank=1, caller=self.JPEG2), 0x400)
        self.assertEqual(self.site_b(c, 0x500, bank=1, caller=self.DNGPASS), 0x500)   # not the DNG pass (0x400 there)
        self.assertEqual(self.site_b(c, 0x500, bank=1, caller=0xC0000000), 0x500)    # other bank-1 users untouched
        self.assertEqual(self.site_b(c, 0x500, bank=2), 0x500)        # other banks untouched
        c.put(PQ_LASTCMD, 0xC)
        self.assertEqual(self.site_b(c, 0x500, bank=1), 0x500)        # playback / develop: untouched
        c.put(PQ_LASTCMD, 2)
        for kw in (dict(mode=0), dict(lv=0), dict(guard=0), dict(lv_guard=0), dict(mode=2), dict(lv=5),
                   dict(mode=2, lv=0), dict(mode=3, lv=0)):   # recording / other with the STILL key: not STILL
            self.fmt(c, **kw)                                          # CINE / STILL disagree, guards off, recording
            self.assertEqual(self.site_a(c, 0), 0, kw)
            self.assertEqual(self.gn(c)['eff'], 0, kw)
            self.assertEqual(self.site_b(c, 0x500, bank=1), 0x500, kw)
            self.assertEqual(self.site_b(c, 0x500, bank=0), 0x500, kw)   # 0.2.8test: B reaches dg only while the
            # LUT's row is shown (COL-Share), so eff 0 with the row shown is where the stock gain must survive
        self.fmt(c)
        self.assertEqual(self.site_a(c, 0), 7)
        self.assertEqual(self.site_b(c, 0x500, bank=1), 0x500)        # CINE: bank 1 untouched

    # ---------------------------------------------------------------- off: every other case is stock
    def test_every_cine_format_takes_the_rule(self):
        """0.1.19test (Bei 11-24 "切 cdng 切 mov 都不該變化"): MOV and CinemaDNG 8 / 10 / 12-bit alike take digital 1x;
        0.2.1test: only CinemaDNG 12-bit's standby takes state 7 (fmt 0 && bits 0), every other format keeps 0"""
        c = self.cam()
        self.cursor_to_m(c)
        for kw in (dict(fmt=1), dict(bits=3), dict(bits=4), dict(bits=1), dict(fmt=1, bits=3), dict()):
            self.fmt(c, **kw)
            self.assertEqual(self.site_a(c, 0), 7 if not kw else 0, kw)
            self.assertEqual(self.gn(c)['eff'], 1, kw)
            self.assertEqual(self.site_b(c, 0x2000), 0x400, kw)

    def test_playback_keeps_the_clips_gain_and_live_view_takes_it_again(self):
        c = self.cam()
        self.cursor_to_m(c)
        self.assertEqual(self.site_a(c, 0), 7)                         # CinemaDNG 12-bit standby (0.2.1test)
        c.put(PQ_LASTCMD, 0xC)                                         # CinemaDNG playback, no standby run yet
        self.assertEqual(self.site_b(c, 0x2000), 0x2000)               # B itself: the clip's ISO gain
        for last in (0xB, 0xC, 0xD):
            c.put(PQ_LASTCMD, last)
            self.assertEqual(self.site_a(c, 0), 0, hex(last))
            self.assertEqual(self.gn(c)['eff'], 0, hex(last))          # 0.1.23test: A's own playback check
            self.assertEqual(self.site_b(c, 0x2000), 0x2000, hex(last))
        for last in (0xA, 0xE, 2):                                     # live / anything else: on again
            c.put(PQ_LASTCMD, last)
            self.assertEqual(self.site_a(c, 0), 7, hex(last))   # CinemaDNG 12-bit standby (0.2.1test)
            self.assertEqual(self.gn(c)['eff'], 1, hex(last))
            self.assertEqual(self.site_b(c, 0x2000), 0x400, hex(last))

    def test_a_stock_mode_turns_it_off(self):
        c = self.cam()
        self.cursor_to_m(c)
        self.assertEqual(self.site_a(c, 0), 7)   # CinemaDNG 12-bit standby (0.2.1test)
        self.unpick(c)
        self.assertEqual(c.roots(), STOCK)
        self.assertEqual(self.gn(c)['p08'], [0, 0])
        self.assertEqual(self.site_a(c, 0), 0)
        self.assertEqual(self.site_b(c, 0x2000), 0x2000)

    def test_the_cursors_preview_is_on_while_it_shows(self):
        """menu open, nothing picked: the cursor on M (COL-Share's preview, lvb_preview) -- the shown set; on a stock
        mode -- off"""
        c = self.cam()
        self.assertEqual(self.site_a(c, 0), 0)
        c.run(c.w(0xC0D119FC), r0=0)
        CN.ClistNativeTests.pick_row(self, c, 16)
        self.assertNotEqual(c.roots(), STOCK)
        self.assertIn(c.w(P08), self.gn(c)['p08'])
        self.assertEqual(self.site_a(c, 0), 7)   # CinemaDNG 12-bit standby (0.2.1test)
        self.assertEqual(self.gn(c)['eff'], 1)                         # 0.1.23test: the preview set (either slot) on
        CN.ClistNativeTests.pick_row(self, c, 6)
        self.assertEqual(c.roots(), STOCK)
        self.assertEqual(self.site_a(c, 0), 0)
        c.run(c.w(0xC0D11A00), r0=0)
        self.assertEqual(self.site_a(c, 0), 0)

    # ---------------------------------------------------------------- refused / not stock: only this is off
    def test_a_refused_claim_leaves_both_sites_stock_and_the_lut_working(self):
        src = Path(self.temp.name) / 'gainhold.c'
        src.write_text('#include "sloader4.h"\nint sup_entry(void *b, const struct sl_svc *svc, const char *p) {\n'
                       '    (void)b; (void)p; uint32_t w = 0xE59C6000u;\n'
                       '    return svc->claim(svc, 0xC032F728u, 4u, &w, SL_EXCL) == SL_OK ? SL_KEEP : SL_RELEASE; }\n')
        files = dict(self.jfiles); files['\\fpSup\\AAHOLD.BIN'] = P.B.c_sup(src, 'HOLD', name='Holder')
        c = self.cam(files)
        self.assertEqual(self.gain_result(c), 5)
        self.assertEqual((c.w(GS_SITE), c.w(DG_SITE)), (GS_WORD, DG_WORD))
        self.assertEqual(c.lvb()['ready'], 1)
        self.cursor_to_m(c)
        self.assertEqual(c.lvb()['installed'], 1)                      # the LUT itself as before
        self.assertNotEqual(c.roots(), STOCK)
        self.assertEqual((c.w(GS_SITE), c.w(DG_SITE)), (GS_WORD, DG_WORD))

    def test_a_site_that_is_not_stock_is_repaired_by_col_shares_claim_and_armed(self):
        """0.2.8test: COL-Share claims A / B (the loader writes a past boot's residue back, L_REPAIRED) before it arms
        them -- LUT 0.2.7's own check-then-claim turned the gain rule off after a warm restart (4)."""
        c = self.cam(before=lambda cam: cam.put(GS_SITE, 0xE1A00000))
        self.assertEqual(self.gain_result(c), 0)
        self.assertEqual(c.w(GS_SITE) >> 24, 0xEB)
        self.cursor_to_m(c)
        self.assertEqual(c.lvb()['installed'], 1)
        self.assertEqual(self.site_a(c, 0), 7)                         # the rule runs (CinemaDNG 12-bit standby)

    def test_power_off_puts_both_sites_back(self):
        c = self.cam()
        self.cursor_to_m(c)
        self.assertEqual(self.site_a(c, 0), 7)   # CinemaDNG 12-bit standby (0.2.1test)
        for o in [o for o, _ in c.registered]:                         # COL-Share's routine and the loader's journal
            c.call(c.w(c.w(o) + 12), r0=o, r1=4)
        self.assertEqual((c.w(GS_SITE), c.w(DG_SITE)), (GS_WORD, DG_WORD))


# ---------------------------------------------------------------- 0.1.6test: the curve-table axis and the ten tables
KEY_CTX0 = 0xC2F19D44


@unittest.skipIf(U.N.T4.Uc is None or not U.N.T3.IMAGE.exists() or not SEG1.exists(),
                 'requires Unicorn, firmware and seg1; skipped is unverified')
class TablesNativeTests(unittest.TestCase):
    """lvb.c lvb_tables / lvb_borrow_set / lvb_dg_stub's choice: each set's ten tables T_k[i] = G(min(i D_k / axis,
    2047)) equal jft.range_tables; B points the 33 slots at T_k for the firmware's digital gain while the gain rule is on,
    T_0 otherwise, clears the ctx0 tone key; a refused big area -> G alone, never switched.  NOT shown here: that the
    firmware reloads the slots after the key (RAW-View's camera run says it does), the ISO -> gain values on a camera."""

    @classmethod
    def setUpClass(cls):
        GainNativeTests.setUpClass.__func__(cls)
        u = cls.jft.unpack(cls.jfiles[cls.jpath])
        cls.G = np.asarray(u['hw']['tone'])
        cls.wide = dict(cls.jfiles)
        cls.wide[cls.jpath] = cls.jft.pack(u['key'], dict(u['hw'], shift=max(1, u['hw']['shift'])), u['stats'], u['chart'],
                                           axis=8)                       # 0.2.2test: axis 8 has shift >= 1

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    cam = GainNativeTests.cam
    fmt = GainNativeTests.fmt
    veneer = GainNativeTests.veneer
    regs = GainNativeTests.regs
    watch_writes = GainNativeTests.watch_writes
    site_a = GainNativeTests.site_a
    site_b = GainNativeTests.site_b
    gn = GainNativeTests.gn
    cursor_to_m = JftNativeTests.cursor_to_m
    unpick = LvbNativeTests.unpick
    setter = CN.ClistNativeTests.setter
    KEEP = GainNativeTests.KEEP
    HELPER, GAINW = GainNativeTests.HELPER, GainNativeTests.GAINW

    def setUp(self):
        Camera.lvb_fw = []

    def sel(self, c, i=0):
        _v, g = self.veneer(c, GS_SITE)
        p = c.w(g + 24 + 4 * i)
        self.assertNotEqual(p, 0)
        w = struct.unpack('<43I', bytes(c.mu.mem_read(p, 172)))
        return dict(at=p, cur=w[0], ntab=w[1], slots=w[2], tab=list(w[3:13]), tag=list(w[13:23]), used=list(w[23:33]),
                    mq=list(w[33:43]))

    def table(self, c, a):
        return np.frombuffer(bytes(c.mu.mem_read(a, 3 * 2048 * 2)), '<u2').reshape(3, 2048)

    def slot_tables(self, c, slots):
        return [c.w(slots + 8 * j + 4) for j in range(33)]

    def shown(self, c, sel, k):
        t = sel['tab'][k]
        self.assertEqual(self.slot_tables(c, sel['slots']), [t + 0x1000 * (j % 3) for j in range(33)])

    def test_axis_1_the_ten_tables_are_range_tables_and_t0_is_g(self):
        c = self.cam(); self.cursor_to_m(c)
        s = self.sel(c)
        self.assertEqual((s['ntab'], s['cur']), (10, 0))
        want = self.jft.range_tables(self.G, 1)
        for k in range(10):
            self.assertTrue((self.table(c, s['tab'][k]) == want[k]).all(), k)
        self.assertTrue((want[0] == self.G).all())
        self.shown(c, s, 0)
        self.assertEqual(len(set(s['tab'])), 10)

    def test_axis_8_file_the_tables_scale_down_and_t9_is_g(self):
        c = self.cam(self.wide); self.cursor_to_m(c)
        self.assertEqual(c.lvb()['installed'], 1)
        s = self.sel(c)
        want = self.jft.range_tables(self.G, 8)
        for k in range(10):
            self.assertTrue((self.table(c, s['tab'][k]) == want[k]).all(), k)
        self.assertTrue((want[9] == self.G).all())
        self.assertFalse((want[0] == self.G).all())
        self.shown(c, s, 0)                                            # T_0 until B says otherwise (no hook: D 1)

    def test_an_older_file_is_stale_whatever_its_axis(self):
        """0.2.2test (camera 12-10, validation/20261210-lut021-cam 4): only version 5 with its axis (1 / 8) at +60 is read;
        version 1 / 0 (every pre-0.2.2 axis-1 file -- a wide cube's 0.2.0-line file looked the same and clipped at x D =
        1.067), 4 / 8 (0.1.15 .. 0.2.1test), 3 / 8, 2 / 8 are not -- not converted, so no COLOR row (conv_score); a
        version-5 axis-8 file at shift 0 (never packed) is a row but its tables are refused (why 6): the set is fitted"""
        self.assertEqual(struct.unpack_from('<I', self.wide[self.jpath], 4)[0], 5)
        narrow = self.jfiles[self.jpath]
        self.assertEqual(struct.unpack_from('<I', narrow, 60)[0], 1)
        olds = [(self.wide, 2, 8), (self.wide, 3, 8), (self.wide, 4, 8), (self.wide, 1, 0), (self.jfiles, 1, 0), (self.wide, 5, 0)]
        for files, v, ax in olds:
            old = bytearray(files[self.jpath]); struct.pack_into('<I', old, 4, v); struct.pack_into('<I', old, 60, ax)
            c = self.cam(dict(files, **{self.jpath: bytes(old)})); self.cursor_to_m(c)
            lc = c.lut_cols()                                                  # stale = not converted: M is no row
            self.assertEqual((lc['n'], lc['map'][0], v, ax), (1, 1, v, ax))   # (T's harness header is: the row picked)
            self.assertEqual(JftNativeTests.lvb_extra(self, c)['jfts'], 0, (v, ax))
        u = self.jft.unpack(self.wide[self.jpath])
        flat = self.jft.pack(u['key'], u['hw'], u['stats'], u['chart'], axis=1)
        z = bytearray(flat); struct.pack_into('<I', z, 60, 8)                  # axis 8 at shift 0: never packed
        hw0 = dict(u['hw'], shift=0); pay = self.jft.payload(hw0); z[64:64 + len(pay)] = pay
        struct.pack_into('<I', z, 56, self.jft.fnv(pay))
        c = self.cam(dict(self.wide, **{self.jpath: bytes(z)})); self.cursor_to_m(c)
        x = JftNativeTests.lvb_extra(self, c)
        self.assertEqual((x['jfts'], x['why'][0]), (0, 6))
        for files in (self.wide, self.jfiles):
            c = self.cam(files); self.cursor_to_m(c)
            self.assertEqual((c.lvb()['fits'], JftNativeTests.lvb_extra(self, c)['jfts']), (0, 1))

    @staticmethod
    def nearest(tags, d):
        """lvb_dg_stub's choice without an exact slot: the first slot of the smallest |tag's D - D| (D's 16 bits)"""
        d = min(d, 0xFFFF)
        best = min(range(len(tags)), key=lambda k: (abs((tags[k] & 0xFFFF) - d) if tags[k] else 1 << 40, k))
        return best

    def test_b_picks_the_table_of_the_firmwares_gain_and_clears_the_key(self):
        """0.2.2test: the slot tagged D (every role at the start: the ten of 0.2.1test), else the nearest D -- each midpoint
        both sides; a miss records D | role (LV at standby) and the set for the writer"""
        c = self.cam(self.wide); self.cursor_to_m(c)
        self.assertEqual(self.site_a(c, 0), 7)   # CinemaDNG 12-bit standby (0.2.1test)
        s = self.sel(c)
        self.assertEqual(s['tag'], [d | 0x30000 for d in self.jft.DGRID_Q10])
        cases = [(0x2000, 9), (5120, 7), (1024, 0), (2048, 3), (0x40000, 9), (100, 0)]
        D = self.jft.DGRID_Q10
        for j in range(9):                                               # every midpoint, both sides
            mid = (D[j] + D[j + 1]) // 2
            cases += [(mid - 1, j), (mid + 1, j + 1), (mid, self.nearest(s['tag'], mid))]
        _v, g = self.veneer(c, GS_SITE)
        for q10, k in cases:
            nmiss = c.w(g + 68)
            c.put(KEY_CTX0, 0x1234)
            _v, g = self.veneer(c, GS_SITE)
            nsw = c.w(g + 36)
            self.assertEqual(self.site_b(c, q10), 0x400)
            s2 = self.sel(c)
            self.assertEqual(s2['cur'], k, q10)
            self.shown(c, s, k)
            moved = k != s['cur']
            self.assertEqual(c.w(KEY_CTX0), 0xFFFFFFFF if moved else 0x1234, q10)
            self.assertEqual(c.w(g + 32), q10)                          # draw: the firmware's own value
            self.assertEqual(c.w(g + 36), nsw + int(moved))
            self.assertEqual(c.w(g + 40), q10)                          # sb: the standby's D (role LV)
            exact = min(q10, 0xFFFF) in D
            self.assertEqual(c.w(g + 68), nmiss + int(not exact), q10)
            if not exact:
                self.assertEqual((c.w(g + 60), c.w(g + 64)), (0x10000 | min(q10, 0xFFFF), s['at']), q10)
            self.assertEqual(s2['used'][k], c.w(g + 80))                # the slot's stamp: this pick
            s = s2

    def test_still_picks_the_table_too(self):
        """0.1.21test: STILL (eff 2) chooses T_k from the firmware's bank-0 gain like CINE, the LV at 1x"""
        c = self.cam(self.wide); self.cursor_to_m(c)
        self.fmt(c, mode=0, lv=0)
        self.assertEqual(self.site_a(c, 0), 0)
        s = self.sel(c)
        for q10, k in ((2048, 3), (0x2000, 9), (1024, 0)):
            self.assertEqual(self.site_b(c, q10), 0x400)
            self.assertEqual(self.sel(c)['cur'], k, q10)
            self.shown(c, s, k)
        self.site_b(c, 2048)                                           # LV T_3; the capture's JPEG pass D 1.25: T_1,
        for key in (KEY_CTX0, KEY_CTX0 + 4):                           # both tone keys cleared (ctx1 develops the JPG)
            c.put(key, 0x1234)
        self.assertEqual(self.site_b(c, 0x500, bank=1), 0x400)
        self.assertEqual(self.sel(c)['cur'], 1)
        self.shown(c, s, 1)
        self.assertEqual((c.w(KEY_CTX0), c.w(KEY_CTX0 + 4)), (0xFFFFFFFF, 0xFFFFFFFF))
        c.put(KEY_CTX0 + 4, 0x1234)
        self.assertEqual(self.site_b(c, 0x400, bank=1, caller=GainNativeTests.DNGPASS), 0x400)   # the DNG pass: no switch
        self.assertEqual(self.sel(c)['cur'], 1)
        self.assertEqual(c.w(KEY_CTX0 + 4), 0x1234)

    def test_the_rule_off_shows_t0_and_leaves_the_gain(self):
        c = self.cam(self.wide); self.cursor_to_m(c)
        self.site_a(c, 0); self.site_b(c, 0x2000)
        self.assertEqual(self.sel(c)['cur'], 9)
        self.fmt(c, guard=0)                                           # rule off (0.1.21test: STILL is on now): the firmware's RAW_CORR does the gain
        self.assertEqual(self.site_a(c, 0), 0)
        self.assertEqual(self.site_b(c, 0x2000), 0x2000)
        s = self.sel(c); self.assertEqual(s['cur'], 0); self.shown(c, s, 0)

    def test_playback_switches_nothing(self):
        c = self.cam(self.wide); self.cursor_to_m(c)
        self.site_a(c, 0); self.site_b(c, 0x2000)
        c.put(PQ_LASTCMD, 0xC); c.put(KEY_CTX0, 0x1234)
        self.assertEqual(self.site_b(c, 1024), 1024)
        self.assertEqual((self.sel(c)['cur'], c.w(KEY_CTX0)), (9, 0x1234))
        _v, g = self.veneer(c, GS_SITE)
        self.assertEqual(c.w(g + 32), 1024)

    def test_bank_1_switches_nothing_and_is_not_recorded(self):
        c = self.cam(self.wide); self.cursor_to_m(c)
        self.site_a(c, 0); self.site_b(c, 0x2000)
        _v, g = self.veneer(c, GS_SITE)
        self.assertEqual(self.site_b(c, 1024, bank=1), 1024)
        self.assertEqual((self.sel(c)['cur'], c.w(g + 32)), (9, 0x2000))

    def test_a_stock_row_no_set_nothing_switched(self):
        c = self.cam(self.wide); self.cursor_to_m(c)
        self.unpick(c)
        _v, g = self.veneer(c, GS_SITE)
        self.assertEqual((c.w(g + 24), c.w(g + 28)), (0, 0))
        c.put(KEY_CTX0, 0x1234)
        self.assertEqual(self.site_b(c, 0x2000), 0x2000)
        self.assertEqual(c.w(KEY_CTX0), 0x1234)

    def test_the_preview_set_is_switched_too(self):
        c = self.cam(self.wide)
        c.run(c.w(0xC0D119FC), r0=0)
        CN.ClistNativeTests.pick_row(self, c, 16)                    # the cursor's preview: sel[1]
        self.assertEqual(self.site_a(c, 0), 7)   # CinemaDNG 12-bit standby (0.2.1test)
        self.site_b(c, 5120)
        s = self.sel(c, 1)
        self.assertEqual(s['cur'], 7); self.shown(c, s, 7)
        c.run(c.w(0xC0D11A00), r0=0)

    def test_a_refused_big_area_borrows_g_alone_and_never_switches(self):
        extra = 9 * 3 * 2048 * 2
        c = self.cam(self.wide)
        c.borrow_fail = lambda n: n > extra                            # only the set with the nine is too big
        self.cursor_to_m(c)
        self.assertEqual(c.lvb()['installed'], 1)                      # the LUT shows
        s = self.sel(c)
        self.assertEqual(s['ntab'], 1)
        self.assertEqual(set(s['tab']), {s['tab'][0]})
        self.assertTrue((self.table(c, s['tab'][0]) == self.G).all())  # axis 8: G = D 8's table
        self.site_a(c, 0)
        c.put(KEY_CTX0, 0x1234)
        g = self.veneer(c, GS_SITE)[1]
        self.assertEqual(self.site_b(c, 0x2000), 0x400)
        self.assertEqual((self.sel(c)['cur'], c.w(KEY_CTX0)), (0, 0x1234))
        self.assertEqual((c.w(g + 68), self.sel(c)['used'][0]), (0, 0))   # G alone: B looks no further (no miss, no stamp)
        self.shown(c, s, 0)
        self.assertTrue(any(k == 'fail' for k, _q, _n in c.borrow_log))


@unittest.skipIf(U.N.T4.Uc is None or not U.N.T3.IMAGE.exists() or not SEG1.exists(),
                 'requires Unicorn, firmware and seg1; skipped is unverified')
class WindowNativeTests(unittest.TestCase):
    """0.2.2test (WINDOW_STAGE2_PLAN.md): the writer (lvb_win_tick, on the worker every LVB_WIN_MS) makes the exact table of
    the D B missed, the standby's (capped at the output's saturation once an output pass told it D_out for this D_lv) and
    the output's; B then takes them.  Not while recording; lvb_retire holds a set the writer is in.  NOT shown here: the
    worker's timing on the camera (the harness runs one look), two cores, the ISP reading a slot while it is rewritten."""

    @classmethod
    def setUpClass(cls):
        TablesNativeTests.setUpClass.__func__(cls)
        import build_sup as P
        _blob, facts = P.build_sup(LN.MUTANT_SOURCE or P.SOURCE, collection=cls.ldoc)   # (a mutant's: its own offsets)
        cls.tick_off = facts['entries']['lut4_win_tick']

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    cam = GainNativeTests.cam
    fmt = GainNativeTests.fmt
    veneer = GainNativeTests.veneer
    regs = GainNativeTests.regs
    watch_writes = GainNativeTests.watch_writes
    site_a = GainNativeTests.site_a
    site_b = GainNativeTests.site_b
    cursor_to_m = JftNativeTests.cursor_to_m
    unpick = LvbNativeTests.unpick
    setter = CN.ClistNativeTests.setter
    sel = TablesNativeTests.sel
    table = TablesNativeTests.table
    shown = TablesNativeTests.shown
    slot_tables = TablesNativeTests.slot_tables
    KEEP = GainNativeTests.KEEP
    HELPER, GAINW, JPEG1, JPEG2 = GainNativeTests.HELPER, GainNativeTests.GAINW, GainNativeTests.JPEG1, GainNativeTests.JPEG2
    LV, OUT = 0x10000, 0x20000

    def setUp(self):
        Camera.lvb_fw = []

    def tick(self, c):
        _api, state = c.lut()
        block = state - struct.unpack_from('<I', c.files[LN.BIN], 48 + 4)[0]
        c.call((block + self.tick_off) & ~1, r0=state, thumb=bool((block + self.tick_off) & 1))

    def g(self, c):
        return self.veneer(c, GS_SITE)[1]

    def meta(self, c, s):
        w = struct.unpack('<25I', bytes(c.mu.mem_read(s['at'] + 132, 100)))
        return dict(mq=list(w[:10]), cap=list(w[10:20]), pin=w[20], shift=w[21], axis=w[22])

    def ready(self, files=None):
        c = self.cam(files or self.jfiles); self.cursor_to_m(c)
        self.assertEqual(self.site_a(c, 0), 7)                           # CINE CDNG-12 standby: the rule on (eff 1)
        return c

    def test_the_worker_starts_with_the_first_shown_set(self):
        c = self.cam(self.jfiles)
        made = getattr(c, 'tasks_made', 0)
        self.cursor_to_m(c)
        self.assertGreater(getattr(c, 'tasks_made', 0), made)

    def test_a_missed_standby_d_gets_its_exact_table(self):
        for files, axis in ((self.jfiles, 1), (self.wide, 8)):
            c = self.ready(files)
            g = self.g(c)
            self.assertEqual(self.site_b(c, 1300), 0x400)
            s = self.sel(c)
            self.assertEqual(s['cur'], 1)                                # 1.25 nearest
            self.assertEqual((c.w(g + 60), c.w(g + 64)), (self.LV | 1300, s['at']))
            nwin = c.w(g + 92)
            self.tick(c)
            s = self.sel(c)
            k = [t & 0xFFFF for t in s['tag']].index(1300)
            self.assertEqual(s['tag'][k], 1300 | self.LV | self.OUT)     # no calibration, window 0: one table for both
            self.assertNotEqual(k, s['cur'])                              # never the one shown
            self.assertEqual(c.w(g + 92), nwin + 1)
            m = self.meta(c, s)
            pin = 0 if axis == 1 else 9                                   # G's own slot: pinned, never rewritten
            self.assertEqual(m['pin'], 1 | (1 << 9 if axis == 8 else 0))
            G = self.jft.unpack(files[self.jpath])['hw']['tone']
            self.assertTrue((self.table(c, s['tab'][pin]) == np.asarray(G)).all())
            self.assertEqual(s['tag'][pin] & 0xFFFF, 1024 if axis == 1 else 8192)
            self.assertEqual((m['mq'][k], m['cap'][k], m['axis']), (1300 << 6, 2047, axis))
            want = self.jft.window_table(G, axis, 1300 << 6)
            self.assertTrue((self.table(c, s['tab'][k]) == want).all(), axis)
            nmiss = c.w(g + 68)
            self.site_b(c, 1300)
            s2 = self.sel(c)
            self.assertEqual((s2['cur'], c.w(g + 68)), (k, nmiss))         # exact now: no miss
            self.shown(c, s2, k)
            self.tick(c)
            self.assertEqual(c.w(g + 92), nwin + 1, axis)                 # nothing more to make

    def check_cap(self, c, cal, out, axis=1):
        """standby D 4 seen, then an output pass at D_out 1.27 (`out`: B's call for it): the writer's standby table capped"""
        g = self.g(c)
        self.site_b(c, 4096)                                               # standby D 4 (a grid table: exact)
        self.assertEqual((c.w(g + 40), c.w(g + 84)), (4096, self.LV))
        out(1300)
        self.assertEqual(c.w(g + 84), self.OUT)
        self.assertEqual((c.w(g + cal), c.w(g + cal + 4)), (4096, 1300))   # cal[eff - 1] = {D_lv, D_out}
        self.assertEqual(c.w(g + 40), 4096)                                # an output pass leaves sb
        self.tick(c)
        s = self.sel(c); m = self.meta(c, s)
        cap = self.jft.window_cap(1300, 4096, m['shift'])
        self.assertLess(cap, 2047)
        self.assertEqual(m['axis'], axis)
        G = self.G if axis == 1 else np.asarray(self.jft.unpack(self.wide[self.jpath])['hw']['tone'])
        lv = [k for k, t in enumerate(s['tag']) if t & 0xFFFF == 4096 and t & self.LV]
        outs = [k for k, t in enumerate(s['tag']) if t & 0xFFFF == 1300 and t & self.OUT]
        self.assertEqual((len(lv), len(outs)), (1, 1), [hex(t) for t in s['tag']])
        k = lv[0]
        self.assertEqual(s['tag'][k], 4096 | self.LV)                     # the standby's alone
        self.assertEqual((m['mq'][k], m['cap'][k]), (4096 << 6, cap))
        t = self.table(c, s['tab'][k])
        self.assertTrue((t == self.jft.window_table(G, axis, 4096 << 6, cap)).all())
        if axis == 8:                                                      # (axis 1: G's top is reached before the cap)
            self.assertFalse((t == self.jft.window_table(G, axis, 4096 << 6)).all())
        grid = self.jft.DGRID_Q10.index(4096)
        self.assertEqual(s['tag'][grid], 4096 | self.OUT)                 # the grid's 4096 keeps the output's role
        return k, grid, outs[0]

    def test_the_output_d_caps_the_standby_table_cine(self):
        """CINE: the output pass is bank 0 while recording (CameraMgr +0x44 = 2); a wide cube (axis 8: the cap bites)"""
        c = self.ready(self.wide)
        def out(d):
            self.fmt(c, mode=2); self.site_b(c, d); self.fmt(c)
        k, grid, o = self.check_cap(c, 44, out, 8)
        self.site_b(c, 4096)
        self.assertEqual(self.sel(c)['cur'], k)                            # standby: the capped table
        self.fmt(c, mode=2)
        self.site_b(c, 4096)
        self.assertEqual(self.sel(c)['cur'], grid)                         # a 4096 take: uncapped
        self.site_b(c, 1300)
        self.assertEqual(self.sel(c)['cur'], o)

    def test_the_output_d_caps_the_standby_table_still(self):
        """STILL (eff 2): the output pass is bank 1's JPEG passes; the calibration its own pair (cal[1])"""
        c = self.ready()
        self.fmt(c, mode=0, lv=0)
        self.assertEqual(self.site_a(c, 0), 0)
        k, grid, o = self.check_cap(c, 52, lambda d: self.site_b(c, d, bank=1))
        self.assertEqual((c.w(self.g(c) + 44), c.w(self.g(c) + 48)), (0, 0))   # CINE's pair untouched
        self.site_b(c, 4096)
        self.assertEqual(self.sel(c)['cur'], k)
        self.site_b(c, 4096, bank=1)
        self.assertEqual(self.sel(c)['cur'], grid)
        self.site_b(c, 1300, bank=1, caller=self.JPEG2)
        self.assertEqual(self.sel(c)['cur'], o)

    def box(self, c, v):
        """the COLOR list open on M, its box to v, closed (COL-Share: strength_set at the close)"""
        rows = [e['filename'] for e in self.ldoc['luts'] if e['enabled']]
        c.run(c.w(0xC0D119FC), r0=0)
        CN.ClistNativeTests.pick_row(self, c, 16 + rows.index('M.cube'))
        c.run(c.stub_at(CN.SITES['EF']), r1=v & 0xFFFFFFFF)
        c.run(c.w(0xC0D11A00), r0=0)

    def test_the_box_is_the_window_and_moves_only_the_tables(self):
        """0.2.3test: the box -3 -> the set's win -3 (no new set, no fit); the writer's standby table m = D D_ref^(-3/5)
        (D_ref the standby's while no output D is known), then the output's own once known; the box 0 -> m = D again"""
        for files, axis in ((self.jfiles, 1), (self.wide, 8)):
            c = self.ready(files)
            G = np.asarray(self.jft.unpack(files[self.jpath])['hw']['tone'])
            self.site_b(c, 2900)
            at, fits = self.sel(c)['at'], c.lvb()['fits']
            self.box(c, -3)
            s = self.sel(c)
            self.assertEqual((s['at'], c.lvb()['fits']), (at, fits))            # the same set: no rebuild, no fit
            self.assertEqual(c.w(at + 228), -3 & 0xFFFFFFFF)
            self.tick(c)
            s = self.sel(c); m = self.meta(c, s)
            k = [j for j, t in enumerate(s['tag']) if t & 0xFFFF == 2900 and t & self.LV]
            self.assertEqual(len(k), 1, [hex(t) for t in s['tag']]); k = k[0]
            self.assertEqual(s['tag'][k], 2900 | self.LV)                    # window: the roles apart
            mq = self.jft.window_mq(2900, 2900, -3)
            self.assertLessEqual(abs(m['mq'][k] - mq), 1, axis)
            self.assertTrue((self.table(c, s['tab'][k]) == self.jft.window_table(G, axis, m['mq'][k])).all())
            self.site_b(c, 2900)
            self.assertEqual(self.sel(c)['cur'], k)
            again = self.ready(dict(c.files, **c.written))                 # saved: the next boot's set has it from the start
            self.assertEqual(again.w(self.sel(again)['at'] + 228), -3 & 0xFFFFFFFF)
            self.box(c, 0)
            self.assertEqual(c.w(at + 228), 0)
            self.tick(c)
            s = self.sel(c); m = self.meta(c, s)
            k = [j for j, t in enumerate(s['tag']) if t & 0xFFFF == 2900 and t & self.LV]
            self.assertEqual(len(k), 1); self.assertEqual(m['mq'][k[0]], 2900 << 6)

    def lives(self, c):
        return c.lvb()['lives']

    def test_the_box_moves_the_tables_while_the_menu_is_open(self):
        """0.2.4test (Bei 2026-12-11: the box live): a step of the box with the COLOR list still open reaches the set at the
        worker's next look (COL-Share's live word, cols.c lc_box) -- its win and its tables, no new set, no fit, nothing
        saved; the close saves the last value (strength_set, as 0.2.3test)"""
        rows = [e['filename'] for e in self.ldoc['luts'] if e['enabled']]
        for files, axis in ((self.jfiles, 1), (self.wide, 8)):
            c = self.ready(files)
            self.site_b(c, 2900)
            at, fits, lives = self.sel(c)['at'], c.lvb()['fits'], self.lives(c)
            written = dict(c.written)
            c.run(c.w(0xC0D119FC), r0=0)
            CN.ClistNativeTests.pick_row(self, c, 16 + rows.index('M.cube'))
            c.run(c.stub_at(CN.SITES['EF']), r1=-3 & 0xFFFFFFFF)
            self.assertEqual(c.w(at + 228), 0)                                   # the stub writes data only
            self.tick(c)
            s = self.sel(c)
            self.assertEqual((s['at'], c.lvb()['fits']), (at, fits))            # the same set: no rebuild, no fit
            self.assertEqual(c.w(at + 228), -3 & 0xFFFFFFFF, axis)              # the menu still open
            self.assertEqual(self.lives(c), lives + 1)
            m = self.meta(c, s)
            k = [j for j, t in enumerate(s['tag']) if t & 0xFFFF == 2900 and t & self.LV]
            self.assertEqual(len(k), 1); self.assertLessEqual(abs(m['mq'][k[0]] - self.jft.window_mq(2900, 2900, -3)), 1)
            self.assertEqual(c.written, written)                                 # nothing saved while the menu is open
            self.tick(c)
            self.assertEqual(self.lives(c), lives + 1)                           # the same value: no step
            c.run(c.stub_at(CN.SITES['EF']), r1=0)
            self.tick(c)
            self.assertEqual(c.w(at + 228), 0)
            c.run(c.stub_at(CN.SITES['EF']), r1=-2 & 0xFFFFFFFF)
            self.tick(c)
            self.assertEqual(c.w(at + 228), -2 & 0xFFFFFFFF)
            c.run(c.w(0xC0D11A00), r0=0)                                          # the close saves the last value
            again = self.ready(dict(c.files, **c.written))
            self.tick(again)                                                     # the live word starts at the saved value
            self.assertEqual(again.w(self.sel(again)['at'] + 228), -2 & 0xFFFFFFFF)

    def test_a_live_step_reaches_only_its_own_rows_set(self):
        """0.2.4test: the box on another LUT row (its preview set) leaves the active row's set alone, and back on M the
        box value is M's again (each row has its own live word)"""
        rows = [e['filename'] for e in self.ldoc['luts'] if e['enabled']]
        other = [r for r in rows if r != 'M.cube']
        if not other:
            self.skipTest('one LUT row')
        e = next(x for x in self.ldoc['luts'] if x['filename'] == other[0])
        sha = L.record_identity(e)
        data, _ = self.jft.convert(self.cubes[other[0]], 6, 1, 100, sha, 1)
        files = dict(self.jfiles); files['\\' + self.jft.path_for(sha.hex()).replace('/', '\\')] = data
        c = self.ready(files)
        self.site_b(c, 2900)
        c.run(c.w(0xC0D119FC), r0=0)
        CN.ClistNativeTests.pick_row(self, c, 16 + rows.index('M.cube'))
        c.run(c.stub_at(CN.SITES['EF']), r1=-1 & 0xFFFFFFFF)
        self.tick(c)
        m_at = self.sel(c)['at']
        self.assertEqual(c.w(m_at + 228), -1 & 0xFFFFFFFF)
        previews = c.lvb()['previews']
        CN.ClistNativeTests.pick_row(self, c, 16 + rows.index(other[0]))
        self.assertEqual(c.lvb()['previews'], previews + 1)                   # the other row's set: the preview
        held, prev = self.sel(c, 0)['at'], self.sel(c, 1)['at']
        self.assertEqual(held, m_at)
        self.assertEqual(c.w(prev + 228), 0)                                   # its own saved window
        c.run(c.stub_at(CN.SITES['EF']), r1=-4 & 0xFFFFFFFF)
        self.tick(c)
        self.assertEqual((c.w(held + 228), c.w(prev + 228)), (-1 & 0xFFFFFFFF, -4 & 0xFFFFFFFF))
        CN.ClistNativeTests.pick_row(self, c, 16 + rows.index('M.cube'))
        self.tick(c)
        self.assertEqual(c.w(held + 228), -1 & 0xFFFFFFFF)

    def test_the_window_sets_the_output_at_x_1_at_minus_5(self):
        """STILL, the box -5: the output's table at m = 1 (the firmware's gain left out: every highlight the sensor kept);
        the standby's D_lv / D_out, capped"""
        c = self.ready()
        self.fmt(c, mode=0, lv=0); self.site_a(c, 0)
        self.box(c, -5)
        self.site_b(c, 4096); self.site_b(c, 2048, bank=1)
        self.tick(c)
        s = self.sel(c); m = self.meta(c, s)
        out = [j for j, t in enumerate(s['tag']) if t & 0xFFFF == 2048 and t & self.OUT]
        lv = [j for j, t in enumerate(s['tag']) if t & 0xFFFF == 4096 and t & self.LV]
        self.assertEqual((len(out), len(lv)), (1, 1))
        self.assertLessEqual(abs(m['mq'][out[0]] - (1 << 16)), 1)
        self.assertLessEqual(abs(m['mq'][lv[0]] - (2 << 16)), 1)
        self.assertEqual(m['cap'][lv[0]], self.jft.window_cap(2048, 4096, m['shift']))

    # ---------------------------------------------------------------- 0.2.5test: D_out predicted in standby
    def arm(self, c, iso=800):
        """the firmware objects built, no override, no forced rel: what lvb_predict needs to ask the firmware"""
        for a in PR_GUARDS:
            c.put(a, 1)
        c.put(PR_OV_ON, 0); c.put(PR_OV, 0); c.put(PR_FREL, 0xFFFFFFFF)
        c.pr_iso = iso

    def pr(self, c):
        w = struct.unpack('<10I', bytes(c.mu.mem_read(self.g(c) + 104, 40)))
        return dict(pst=w[0], pd=w[1], piso=w[2], pseen=w[3], calls=w[4], adopt=w[5], mis=w[6], mis_cal=w[7], mis_pred=w[8],
                    skip=w[9])

    def pr_calls(self, c):
        return [x for x in c.lvb_fw if x[0].startswith('LVB_PR_')]

    def still(self, c):
        self.fmt(c, mode=0, lv=0); self.site_a(c, 0)
        self.assertEqual(c.w(self.g(c) + 4), 2)                         # eff 2: STILL

    def lv_table(self, c, d):
        s = self.sel(c); m = self.meta(c, s)
        k = [j for j, t in enumerate(s['tag']) if t & 0xFFFF == d and t & self.LV]
        self.assertEqual(len(k), 1, [hex(t) for t in s['tag']])
        return m['mq'][k[0]], m['cap'][k[0]], m['shift']

    def test_still_standby_takes_the_predicted_output_d(self):
        """STILL standby, ISO 800, box -3: the firmware's calls (state 1) give 125 % -> D_out 1280, used for the standby
        table's reference and cap before any shot; the first read alone is not taken"""
        c = self.ready(); self.still(c); self.arm(c, 800)
        self.box(c, -3)
        self.site_b(c, 4096)
        self.tick(c)
        p = self.pr(c)
        self.assertEqual((p['pd'], p['skip'], p['piso']), (0, 5, 800))     # one read: not yet
        mq, cap, sh = self.lv_table(c, 4096)
        self.assertLessEqual(abs(mq - self.jft.window_mq(4096, 4096, -3)), 1)
        c.lvb_fw.clear()
        self.tick(c)
        p = self.pr(c)
        self.assertEqual((p['pst'], p['pd'], p['skip']), (1, 1280, 0))
        self.assertIn(('LVB_PR_DIG', 0, 936, 1), [x[:4] for x in self.pr_calls(c)])
        mq, cap, sh = self.lv_table(c, 4096)
        self.assertLessEqual(abs(mq - self.jft.window_mq(4096, 1280, -3)), 1)
        self.assertEqual(cap, self.jft.window_cap(1280, 4096, sh))
        self.assertGreaterEqual(p['adopt'], 1)

    def test_iso_3200_and_a_changed_iso_waits_for_two_reads(self):
        c = self.ready(); self.still(c); self.arm(c, 800)
        self.site_b(c, 4096)
        self.tick(c); self.tick(c)
        self.assertEqual(self.pr(c)['pd'], 1280)
        c.pr_iso = 3200
        self.tick(c)
        self.assertEqual((self.pr(c)['pd'], self.pr(c)['skip']), (0, 5))   # changed: dropped until it settles
        self.tick(c)
        self.assertEqual(self.pr(c)['pd'], 2048)                           # 200 %

    def test_mov_standby_predicts_with_state_3_and_cinemadng_not_at_all(self):
        c = self.ready()
        self.fmt(c, mode=1, fmt=1, lv=1)                                   # CINE standby, MOV
        self.assertEqual(self.site_a(c, 0), 0)                             # MOV: the firmware's standby state stays 0
        self.arm(c, 800); self.site_b(c, 4096)
        self.tick(c); self.tick(c)
        p = self.pr(c)
        self.assertEqual((p['pst'], p['pd']), (3, 1280))
        self.assertTrue(all(x[3] == 3 for x in self.pr_calls(c) if x[0] == 'LVB_PR_DIG'))
        for bits in (0, 1, 2):                                             # CinemaDNG 12 / 10 / 8-bit: no prediction
            c = self.ready(); self.fmt(c, mode=1, fmt=0, bits=bits, lv=1); self.site_a(c, 0)
            self.arm(c, 800); self.site_b(c, 4096); c.lvb_fw.clear()
            self.tick(c); self.tick(c)
            self.assertEqual((self.pr(c)['pd'], self.pr(c)['skip'], self.pr_calls(c)), (0, 1, []), bits)

    def test_no_prediction_when_the_firmware_would_not_use_iso_and_state(self):
        cases = [('guard G', PR_GUARDS[0], 0, 2), ('guard remap', PR_GUARDS[1], 0, 2), ('guard H', PR_GUARDS[2], 0, 2),
                 ('forced rel', PR_FREL, 936, 4)]
        for name, a, v, why in cases:
            c = self.ready(); self.still(c); self.arm(c); c.put(a, v); self.site_b(c, 4096); c.lvb_fw.clear()
            self.tick(c); self.tick(c)
            self.assertEqual((self.pr(c)['pd'], self.pr(c)['skip'], self.pr_calls(c)), (0, why, []), name)
        c = self.ready(); self.still(c); self.arm(c); c.put(PR_OV_ON, 1); c.put(PR_OV, 8); self.site_b(c, 4096)
        c.lvb_fw.clear(); self.tick(c); self.tick(c)
        self.assertEqual((self.pr(c)['pd'], self.pr(c)['skip'], self.pr_calls(c)), (0, 3, []))
        c = self.ready(); self.still(c); self.arm(c); c.put(PR_OV_ON, 1); c.put(PR_OV, 0); self.site_b(c, 4096)
        self.tick(c); self.tick(c)
        self.assertEqual(self.pr(c)['pd'], 1280)                            # the override object built but not set: fine

    def test_the_self_calibration_wins_and_a_disagreement_is_noted(self):
        """a shot told the real D_out for this standby D: it is used; the prediction that differs is counted"""
        c = self.ready(); self.still(c); self.arm(c, 800)
        self.box(c, -3)
        self.site_b(c, 4096); self.site_b(c, 2048, bank=1)                 # the shot's real D: 2.0
        self.tick(c); self.tick(c)
        p = self.pr(c)
        self.assertEqual((p['pd'], p['mis'], p['mis_cal'], p['mis_pred']), (1280, p['mis'], 2048, 1280))
        self.assertGreaterEqual(p['mis'], 1)
        mq, cap, sh = self.lv_table(c, 4096)
        self.assertEqual(cap, self.jft.window_cap(2048, 4096, sh))

    def test_no_prediction_while_recording(self):
        c = self.ready(); self.still(c); self.arm(c); self.site_b(c, 4096)
        NS.recording(c); c.lvb_fw.clear()
        self.tick(c); self.tick(c)
        self.assertEqual(self.pr_calls(c), [])
        NS.recording(c, False)

    def test_recording_is_an_output_pass_and_no_table_moves(self):
        c = self.ready()
        g = self.g(c)
        self.site_b(c, 2048)
        self.fmt(c, mode=2)                                                # recording: bank 0 is the output
        self.site_b(c, 1300)
        self.assertEqual((c.w(g + 84), c.w(g + 40), c.w(g + 48)), (self.OUT, 2048, 1300))
        NS.recording(c)
        before = self.sel(c); nwin = c.w(g + 92)
        self.tick(c)
        self.assertEqual((self.sel(c)['tag'], c.w(g + 92)), (before['tag'], nwin))
        NS.recording(c, False)
        self.tick(c)
        self.assertGreater(c.w(g + 92), nwin)

    def test_a_set_the_writer_is_in_is_not_given_back(self):
        c = self.ready()
        g = self.g(c)
        at = self.sel(c)['at']
        before = getattr(c, 'dly', 0)
        sets = lambda cam: len([n for n in NS.borrows(cam)[2].values() if is_set_size(n)])
        held = sets(c)
        c.put(g + 88, at)                                                  # busy: the writer in this set
        self.unpick(c)
        self.assertEqual((c.w(g + 24), c.w(g + 28)), (0, 0))               # B's pointers off it first
        self.assertEqual(c.w(g + 100), 1)                                  # nstuck: kept, not freed
        self.assertEqual(sets(c), held)
        self.assertEqual(getattr(c, 'dly', 0) - before, 50)
        c2 = self.ready()
        before, held = getattr(c2, 'dly', 0), sets(c2)
        self.unpick(c2)
        self.assertEqual((c2.w(self.g(c2) + 100), getattr(c2, 'dly', 0) - before), (0, 0))
        self.assertEqual(sets(c2), held - 1)                               # not busy: given back at once


class WideFitNativeTests(unittest.TestCase):
    """0.1.6test lvb_axis + lvb_render on the fit path (no current .JFT): a cube whose LUT_3D_INPUT_RANGE reaches past the
    Gamma's value at CMAX (0 .. 2 at Gamma 2.4 > 1.027) is fitted on the axis z = linear / 8 -- its G is lv_fit's
    oracle on target(8 z); a 0..1 cube keeps today's axis.  NOT shown: a 1D shaper's range (the same branch on n1)."""

    @classmethod
    def setUpClass(cls):
        LvbNativeTests.setUpClass.__func__(cls)
        w = cls.root / 'lvb' / 'W.cube'
        look = lambda r, g, b: (r ** 1.25, 0.1 + 0.85 * g, b ** 0.8)
        w.write_bytes(b'# FPSUP_INPUT_COLOR_SPACE rec709\n# FPSUP_INPUT_GAMMA gamma24\nLUT_3D_INPUT_RANGE 0 2\n' +
                      make_cube(9, fn=lambda r, g, b: look(r / 2, g / 2, b / 2)))
        cls.ldoc = cls.ddoc = L.configure(L.import_cubes(cls.ldoc, [w]), 'W.cube', enabled=True)
        cls.lfiles = LN.with_library(cls.files, cls.ldoc)
        cls.cubes = dict(cls.cubes, **{'W.cube': w})

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    cam = LvbNativeTests.cam
    pick = LvbNativeTests.pick
    unpick = LvbNativeTests.unpick
    setter = CN.ClistNativeTests.setter
    sel = TablesNativeTests.sel
    table = TablesNativeTests.table
    veneer = GainNativeTests.veneer

    def target(self, name, axis):
        from cube import Cube
        t = F.make_target(Cube.read(self.cubes[name]), 'rec709', 'gamma24', matrix=1)
        return lambda x, s: t(axis * np.asarray(x, float), s)

    def test_a_wide_range_cube_is_fitted_on_the_axis_of_8(self):
        c = self.cam()
        self.pick(c, 'W.cube')
        self.assertEqual(c.lvb()['installed'], 1)
        s = self.sel(c)
        self.assertEqual(s['ntab'], 10)
        G = self.table(c, s['tab'][9])                                 # axis 8: G is T_9
        want = oracle(self.target('W.cube', 8), 100)
        shift = c.lvb()['shift']
        self.assertGreaterEqual(shift, 1)                                # 0.2.2test: axis 8 from shift 1 (index to M x 2.13)
        at = np.minimum(np.arange(N) << shift, N - 1)                    # G in hardware index units: the curve at i << shift
        for ch in range(3):
            d = G[ch].astype(int) - want['tone'][ch][at].astype(int)
            self.assertLessEqual(np.abs(d).max(), 2, ch)
        import jft
        self.assertTrue((self.table(c, s['tab'][0]) == jft.range_tables(G, 8)[0]).all())
        self.assertGreater(np.abs(G[1].astype(int) - oracle(self.target('W.cube', 1), 100)['tone'][1].astype(int)).max(), 50)

    def test_a_0_to_1_cube_keeps_todays_axis(self):
        c = self.cam()
        self.pick(c, 'M.cube')
        s = self.sel(c)
        G = self.table(c, s['tab'][0])
        want = oracle(self.target('M.cube', 1), 100)
        self.assertLessEqual(np.abs(G.astype(int) - want['tone'].astype(int)).max(), 2)

