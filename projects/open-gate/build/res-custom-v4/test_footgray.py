#!/usr/bin/env python3
"""The Quick Set's FPS row greys what the format's own rate table lacks (RES-Custom 0.1.10test, Bei 2026-12-23).

    python3 -B test_footgray.py            the tests
    python3 -B test_footgray.py mutants    each mutant must make a test fail

The colourings (which cell is white) and their names are read from the stock Quick Set page; the core runs in unicorn
on the stock image, entered at the hooked instruction.  Not tested here: the screen.
"""
import pathlib, struct, sys, unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / 'qs-container')]
import ogc_layout as L                                    # noqa: E402
import test_rcd_display as D                              # noqa: E402
V3R, T = D.V3R, D.T
SITE, PLAY = 0xC05E37F8, V3R.KEYBUF + 0x1800
BY = {n: (at, on) for n, at, on in L.GRAYS}


class StockPage(unittest.TestCase):
    def test_the_table_is_the_stock_page(self):
        import qs_page_data as Q
        P = Q.Page()
        g = next(g for g in P.groups_of(339) if g['group'] == 'FooterColor')
        name = {o: int(P.objs[o][0]) for o, _ in g['pairs']}          # the footer's cells are called '1'..'10'
        got = {}
        for e in g['entries']:
            white = 0
            for o, cid in g['pairs']:
                red = Q.prop_value_at(P.clip(o, cid).props[0], e['a'])
                self.assertTrue(red == 1.0 or abs(red - 0.5334) < 1e-3, red)
                if name[o] <= 9 and red == 1.0:
                    white |= 1 << name[o] - 1
            got[e['name']] = white
        for n, at, on in L.GRAYS:
            self.assertEqual(got[n], on, n)
        img = T.IMAGE.read_bytes()
        for n, at, on in L.GRAYS:
            self.assertEqual(img[at - 0xC0000000:][:len(n) + 1], n.encode() + b'\0')
        self.assertLessEqual(L.S['GRAYS'] + 4 * len(L.GRAYS), 0x7D0)

    def test_only_the_fps_tile_asks_for_the_first_five(self):
        import qs_page_data as Q
        P, be = Q.Page(), Q.be
        users = {}
        for i in P.objs:
            for o in P.records_of(i, 'controlAnimation'):
                if 'interval' in Q.fields(P.rec(o))[1]:
                    try:
                        n = Q.E.pool_str(be(P.data, P.field(o, 'interval')[0]))
                    except Exception:
                        continue
                    users.setdefault(n, set()).add(i)
        for n, _, _ in L.GRAYS[:L.GRAY_FPS]:
            self.assertEqual(users[n], {10043}, n)


@unittest.skipIf(T.Uc is None or not T.IMAGE.exists(), 'needs unicorn and the image')
class Core(D.Core):
    def play(self, cam, name, at=None):
        """Enter the hooked C05E37F8 with every argument; the name the firmware's own body gets"""
        if at is None:
            at = PLAY
            cam.mu.mem_write(at, name.encode() + b'\0')
        seen = []
        from unicorn import UC_HOOK_CODE, arm_const as A
        regs = [A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3, A.UC_ARM_REG_S0, A.UC_ARM_REG_SP]
        def hook(uc, a, n, d):
            seen.append([uc.reg_read(r) for r in regs]); uc.emu_stop()
        h = cam.mu.hook_add(UC_HOOK_CODE, hook, begin=0xC05E37FC, end=0xC05E37FC)
        cam.mu.reg_write(A.UC_ARM_REG_S0, 0x40490FDB)
        sp, lr = V3R.KEYBUF + 0x1700, 0xC0001235
        for i in range(8):
            cam.mu.reg_write(A.UC_ARM_REG_R4 + i, 0x100 + i)
        for r, v in zip(regs, (0x11, at, 0x22, 0x33)):
            cam.mu.reg_write(r, v)
        cam.mu.reg_write(A.UC_ARM_REG_SP, sp); cam.mu.reg_write(A.UC_ARM_REG_LR, lr)
        cam.mu.emu_start(SITE | 1, T.DONE, count=2_000_000)
        cam.mu.hook_del(h)
        r0, r1, r2, r3, s0, now = seen[0]
        self.assertEqual((r0, r2, r3, s0, now), (0x11, 0x22, 0x33, 0x40490FDB, sp - 36))
        self.assertEqual(struct.unpack('<9I', cam.mu.mem_read(now, 36)), tuple(0x100 + i for i in range(8)) + (lr,))
        if not r1:
            return None
        return bytes(cam.mu.mem_read(r1, 16)).split(b'\0')[0].decode()

    def one(self, maxrate, drop=()):
        f = D.reshape(self.all_rcds['OG2K.RCD'], (3552, 1776), 'A21', maxrate=maxrate)
        cam = self.boot(rcds={'A21.RCD': f}); rows = self.decoded({'A21.RCD': f})
        self.choose(cam, rows, 'A21')
        for i, e in enumerate(rows[0]['entries']):                    # rates taken out of the core's table
            if e['rank'] in drop:
                cam.put(cam.S + self.S(cam, L.S['ENTS']) + L.ENT['SIZE'] * i + L.ENT['ROW'], 99)
        return cam

    def test_each_cap_gets_its_own_row(self):
        for mx, asked, want in ((5000, 'Gray7_9', 'Gray5_8'), (4800, 'Gray7_9', 'Gray5_8'), (5994, 'Gray7_9', 'Gray7_9'),
                                (2997, 'Gray4_9', 'Gray4_9'), (2500, 'Gray3_9', 'Gray3_9'), (2400, 'Gray2_9', 'Gray2_9'),
                                (10000, 'Gray8_9', 'Gray8_9'), (5000, 'Gray8_9', 'Gray5_8'),
                                (5000, 'Gray4_9', 'Gray4_9')):       # the camera itself allows less: never whiter
            self.assertEqual(self.play(self.one(mx), asked), want, (mx, asked))

    def test_a_gap_hides_no_selectable_rate(self):
        # 24 and 50 only -> no such stock colouring: white up to 50
        cam = self.one(5000, drop=(2398, 2500, 2997, 4800))
        self.assertEqual(self.play(cam, 'Gray7_9'), 'Gray5_8')
        # only 24
        cam = self.one(5000, drop=(2398, 2500, 2997, 4800, 5000))
        self.assertEqual(self.play(cam, 'Gray7_9'), 'Gray1_10_2')
        # nothing left: the firmware's own
        cam = self.one(5000, drop=(2398, 2400, 2500, 2997, 4800, 5000))
        self.assertEqual(self.play(cam, 'Gray7_9'), 'Gray7_9')

    def test_everything_else_is_left_alone(self):
        cam = self.one(5000)
        for n in ('White', 'Gray', 'Gray5_7', 'Gray2_10', 'Gray9_10', 'Gray7_9x', 'Gray7_', 'Gr_1_3_Hi', 'ON', '', 'Cursor9'):
            self.assertEqual(self.play(cam, n), n)
        self.assertIsNone(self.play(cam, None, at=0))
        cam.call(V3R.FMTSET, r0=0, r1=V3R.MOV, r2=1)                  # MOV: our format is not live
        self.assertEqual(self.play(cam, 'Gray7_9'), 'Gray7_9')

    def test_the_bundled_formats(self):
        cam = self.boot(rcds=self.all_rcds); rows = self.decoded(self.all_rcds)
        asked = {0: 'White', 5: 'Gray8_9', 3: 'Gray7_9', 1: 'Gray4_9', 4: 'Gray3_9', 2: 'Gray2_9'}   # core class -> page
        self.stub_gates(cam)
        for r in rows:
            self.choose(cam, rows, r['label'])
            a = asked[self.frclass(cam, 0)]
            # 2:1 3.5K stops at 50: its own row, 59.94 grey too (Bei saw it so on the camera, 2026-12-23)
            self.assertEqual(self.play(cam, a), 'Gray5_8' if r['label'] == 'OG2A1' else a, r['label'])


def load_tests(loader, tests, pattern):
    s = unittest.TestSuite(loader.loadTestsFromTestCase(StockPage))
    for n in sorted(k for k in Core.__dict__ if k.startswith('test_')):
        s.addTest(Core(n))
    return s


MUTANTS = [
    ('ogc.c', 'on &= gray(S, k);', 'on &= 0x1FFu;'),
    ('ogc.c', 'if (on & ~white) continue;', ''),
    ('ogc.c', 'if (n < extra)', 'if (n <= extra && i < 5)'),
    ('ogc.c', "if (rate_row_ok(S, j)) on |= 1u << j;", 'on |= 1u << j;'),
    ('ogc.c', 'if (k == GRAY_FPS) return name;', 'if (k == GRAY_FPS) k = 3;'),
    ('ogc.c', '    if (!on) return name;\n', ''),
    ('ogc_layout.py', '0xC18D4100, 0x03F', '0xC18D4100, 0x01F'),
    ('ogc_shims.S', '    CALLC   FN_FOOTGRAY\n    str     r0, [sp, #4]', '    CALLC   FN_FOOTGRAY\n    str     r0, [sp, #8]'),
]

if __name__ == '__main__':
    if sys.argv[1:2] == ['mutants']:
        D.MUTANTS, D.__file__ = MUTANTS, __file__
        sys.exit(D.mutants())
    unittest.main()
