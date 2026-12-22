#!/usr/bin/env python3
"""Formats of any shape (core 5, RES-Custom 0.1.9test, Bei 2026-12-23): an ASPECT 9 data file carries its
live-view box and ratio (SEC_DISPLAY); the frame-rate list takes the smallest class covering the fastest rate.

    python3 -B test_rcd_display.py            the tests
    python3 -B test_rcd_display.py mutants    each mutant must make a test fail

The box rule is compared with Sensor Lab's own C (apply/ap_calc.c apc_box, compiled on the host); the core
runs in unicorn on the stock image.  Not tested here: the picture on an LCD, AF, the order in which the camera
builds the playback canvas and asks for the descriptor (taken from Sensor Lab, which does the same).
"""
import pathlib, shutil, struct, subprocess, sys, tempfile, unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ogc_layout as L                                    # noqa: E402
import rcd                                                # noqa: E402
import test_v4_rescustom as V4                            # noqa: E402
V3R, T = V4.V3R, V4.T
APPLY = HERE.parents[2] / 'sensorlab-imx410' / 'apply'
SHAPES = [(3552, 1776), (2880, 1620), (3456, 2304), (6048, 2196), (2048, 2048), (2880, 2160), (3584, 2394),
          (2096, 1238), (5760, 2412), (4000, 1000), (3008, 2000), (1920, 1080), (3840, 1608), (1624, 1080)]
OUTOBJ, DESC0, DESC2 = V3R.CANVAS_IN + 0x400, V3R.CANVAS_IN + 0x500, V3R.CANVAS_IN + 0x600


def reshape(data, act, label=None, display='auto', maxrate=None):
    """A shipped file with another active size and ASPECT 9."""
    row = rcd.decode(data)
    off, ln = row['pack']
    row.update(aspect=9, act=act)
    if label:
        row['label'] = label
    if maxrate:
        row['modes'] = [(m[0], maxrate) + tuple(m[2:]) for m in row['modes']]
        keep = {e['rank'] for e in L.gen_entries(row['label'], row['modes'], row['flags'])}
        row['capture_timing'] = [t for t in row['capture_timing'] if t[0] in keep]
    if display != 'auto':
        row['display'] = display
    return rcd.encode(row, data[off:off + ln])


class BoxRule(unittest.TestCase):
    def test_known_shapes(self):
        self.assertEqual(rcd.display_box(3552, 1776), (2, 1, 1620, 810, 160))      # = Jose's 810 / 160
        self.assertEqual(rcd.display_box(3456, 2304), (3, 2, 1620, 1080, 213))     # = ogc_out's 3:2
        self.assertIsNone(rcd.display_box(2880, 1620))                             # 16:9: stock
        self.assertEqual(rcd.display_box(3552, 1776), L.DISPLAY_LEGACY)

    def test_the_same_numbers_as_sensor_lab(self):
        src = ('#include "ap_calc.c"\n#include <stdio.h>\n#include <stdlib.h>\nint main(int c,char**v){for(int i=1;i+1<c;i+=2)'
               '{u32 b[6];apc_box(atoi(v[i]),atoi(v[i+1]),b);printf("%u %u %u %u %u %u\\n",b[0],b[1],b[2],b[3],b[4],b[5]);}}')
        shapes = SHAPES + [(w, h) for w in range(1000, 6100, 136) for h in range(700, 4000, 274)]
        with tempfile.TemporaryDirectory() as t:
            (pathlib.Path(t) / 'm.c').write_text(src)
            r = subprocess.run(['cc', '-w', '-I', str(APPLY), '-I', str(APPLY.parent / 'core'), '-o', f'{t}/m',
                                f'{t}/m.c'], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr[-1500:])
            out = subprocess.run([f'{t}/m', *[str(x) for s in shapes for x in s]], capture_output=True, text=True).stdout
        for s, line in zip(shapes, out.splitlines()):
            b = [int(x) for x in line.split()]
            self.assertEqual(rcd.display_box(*s), None if b[0] else tuple(b[1:]), s)
        self.assertEqual(len(out.splitlines()), len(shapes))


@unittest.skipIf(T.Uc is None or not T.IMAGE.exists(), 'needs unicorn and the image')
class Core(V4.CoreV4Tests):
    """CoreV4Tests' harness; its own tests are not run again here."""
    def descriptors(self, cam):
        for at, w, h in ((DESC0, 1620, 911), (DESC2, 320, 180)):
            cam.mu.mem_write(at, struct.pack('<11I', w, h, 7, 8, w, h, 1, 2, 3, 4, 5))
        cam.mu.mem_write(OUTOBJ, struct.pack('<6I', DESC0, 0, 0, 0, DESC2, 0))

    def out(self, cam, idx):
        """(w, h, w, h) handed out for descriptor idx, or None when the stock path runs"""
        fn = cam.w(cam.S + L.S['FN'] + 4 * L.FNS.index('OUT'))
        p = cam.callr(fn, r0=cam.S, r1=OUTOBJ, r2=idx)['r0']
        if not p:
            return None
        self.assertEqual([cam.w(p + 4 * i) for i in (2, 3, 6, 7, 8, 9, 10)], [7, 8, 1, 2, 3, 4, 5], 'the rest is stock')
        return tuple(cam.w(p + o) for o in (0, 4, 16, 20))

    def ratio(self, cam):
        p, _ = cam.call(0xC02DAFA0, r0=9)
        return cam.w(p), cam.w(p + 4)

    def canvas_flag(self, cam, playback):
        """a canvas of a profile that is not ours, movie playback or not"""
        cam.mu.mem_write(V3R.CANVAS_IN, bytes(0x200))
        cam.mu.mem_write(V3R.CANVAS_IN + 0x5C + 0x80, struct.pack('<I', 0x10000 if playback else 0))
        cam.callr(self.shim_base(cam) + self.f['shims']['canvas'], r4=V3R.CANVAS_IN, r5=1)

    def choose(self, cam, rows, label):
        r = [x['label'] for x in rows].index(label)
        cam.call(V3R.FMTSET, r0=0, r1=V3R.CINEMADNG, r2=1)
        self.commit(cam, self.row(cam, r, L.ROW['MROW']))
        cam.call(V3R.SETTER, r0=0, r1=rows[r]['stock_value'], r2=1)
        self.assertNotEqual(self.pick(cam, rows[r]['entries'][0]['key']), 0)
        return r

    def card(self):
        a = self.all_rcds
        return {'A21.RCD': reshape(a['OG4K.RCD'], (3552, 1776), 'A21'),
                'B239.RCD': reshape(a['OG4K.RCD'], (5760, 2412), 'B239'),
                'C11.RCD': reshape(a['OG4K.RCD'], (2048, 2048), 'C11'),
                'OG3K.RCD': a['OG3K.RCD'], 'S16.RCD': a['S16.RCD']}

    def test_each_format_has_its_own_box(self):
        cam = self.boot(rcds=self.card()); rows = self.decoded(self.card()); self.descriptors(cam)
        self.assertEqual(self.S(cam, L.S['NROWS']), 5)
        for _ in range(2):                                # the second round: templates already built
            for label, act in (('A21', (3552, 1776)), ('B239', (5760, 2412)), ('C11', (2048, 2048))):
                self.choose(cam, rows, label)
                self.canvas_flag(cam, False)
                n, d, w, h, det = rcd.display_box(*act)
                self.assertEqual(self.out(cam, 0), (w, h, w, h), label)
                self.assertEqual(self.out(cam, 2), (320, det, 320, det) if det else None, label)
                self.assertEqual(self.out(cam, 1), None)
                self.assertEqual(self.ratio(cam), (n, d), label)
                self.assertEqual(self.S(cam, L.S['ASPECT']), 9)
            self.choose(cam, rows, 'OG3K'); self.canvas_flag(cam, False)
            self.assertEqual(self.out(cam, 0), (1620, 1080, 1620, 1080), 'the 3:2 path as it was')
            self.assertEqual(self.S(cam, L.S['ASPECT']), 2)
            self.choose(cam, rows, 'S16'); self.canvas_flag(cam, False)
            self.assertIsNone(self.out(cam, 0), '16:9: stock')

    def test_playback_uses_the_clips_shape(self):
        cam = self.boot(rcds=self.card()); rows = self.decoded(self.card()); self.descriptors(cam)
        self.choose(cam, rows, 'A21')
        cam.put(cam.S + L.S['PBROW'], 2)                  # a B239 clip while A21 is live
        self.canvas_flag(cam, True)
        n, d, w, h, _ = rcd.display_box(5760, 2412)
        self.assertEqual(self.out(cam, 0)[:2], (w, h))
        self.assertEqual(self.ratio(cam), (n, d))
        cam.put(cam.S + L.S['PBROW'], 0)                  # a stock clip
        self.canvas_flag(cam, True)
        self.assertIsNone(self.out(cam, 0))
        self.assertEqual(self.S(cam, L.S['ASPECT']), 0)
        self.assertEqual(self.ratio(cam), (2, 1), 'never the stock getter with a 9 of ours')
        cam.put(cam.S + L.S['PBROW'], 2)                  # back to live view, the clip's row still noted
        self.canvas_flag(cam, False)
        self.assertEqual(self.out(cam, 0)[:2], (1620, 810))
        self.assertEqual((self.ratio(cam), self.S(cam, L.S['ASPECT'])), ((2, 1), 9))

    def test_a_file_from_before_the_section_is_2_to_1(self):
        old = reshape(self.all_rcds['OG4K.RCD'], (3552, 1776), 'A21', display=None)
        self.assertEqual(struct.unpack_from('<I', old, L.RCD['MINCORE'])[0], 4)
        cam = self.boot(rcds={'A21.RCD': old}); rows = self.decoded({'A21.RCD': old}); self.descriptors(cam)
        self.choose(cam, rows, 'A21')
        self.assertEqual(self.out(cam, 0), (1620, 810, 1620, 810))
        self.assertEqual(self.out(cam, 2), (320, 160, 320, 160))
        self.assertEqual(self.ratio(cam), (2, 1))

    def test_bad_sections_are_refused_by_both(self):
        good = reshape(self.all_rcds['OG4K.RCD'], (3552, 1776), 'A21')
        so = struct.unpack_from('<I', good, L.RCD['SECOFF'])[0]
        at = next(so + 16 * i for i in range(16) if struct.unpack_from('<I', good, so + 16 * i)[0] == L.SEC_DISPLAY)
        off = struct.unpack_from('<I', good, at + 4)[0]
        def put(o, v):
            b = bytearray(good); struct.pack_into('<I', b, o, v); return rcd.reseal(bytes(b))
        for o, v in ((off, 0), (off + 4, 1001), (off + 8, 1622), (off + 8, 1619), (off + 12, 1082), (off + 12, 0),
                     (off + 16, 241), (at + 12, 0), (at + 8, 16), (L.RCD['MINCORE'], 4), (L.RCD['ASPECT'], 3)):
            bad = put(o, v)
            with self.assertRaises(rcd.RcdError) as e:
                rcd.decode(bad)
            self.assertEqual(e.exception.why, 'DISPLAY', (hex(o), v))
            cam = self.boot(rcds={'A21.RCD': bad, 'OG3K.RCD': self.all_rcds['OG3K.RCD']})
            self.assertEqual(self.S(cam, L.S['RCD_WHY']) & 0xFFFF, L.RCD_WHY['DISPLAY'], (hex(o), v))
            self.assertEqual(self.S(cam, L.S['NROWS']), 1)

    def frclass(self, cam, v):
        cam.mu.mem_write(V3R.KEYBUF + 0x1000, struct.pack('<4I', 4, 5, 6, T.DONE))
        return cam.callr(0xC04A121C, r1=v, sp=V3R.KEYBUF + 0x1000)['r0']

    def test_the_class_covers_the_fastest_rate(self):
        # class -> its fastest: 0 119.88, 5 100, 3 59.94, 1 29.97, 4 25, 2 23.98
        a = self.all_rcds
        for bits in (True, False):                        # both branches of the gate
            for mx, want in ((5000, 3), (4800, 3), (2997, 1), (2500, 4), (2400, 4), (5994, 3), (10000, 5), (11204, 5)):
                src = a['OG2K.RCD']
                f = reshape(src, (3552, 1776), 'A21', maxrate=mx)
                cam = self.boot(rcds={'A21.RCD': f}); rows = self.decoded({'A21.RCD': f}); self.stub_gates(cam)
                self.choose(cam, rows, 'A21')
                if not bits:
                    cam.put(self.rowa(cam, 0) + L.ROW['BITMASK'], 0)
                self.assertEqual(self.frclass(cam, 0), want, (mx, bits))


def load_tests(loader, tests, pattern):
    s = unittest.TestSuite(loader.loadTestsFromTestCase(BoxRule))
    for n in sorted(k for k in Core.__dict__ if k.startswith('test_')):
        s.addTest(Core(n))
    return s


MUTANTS = [
    ('ogc.c', 'if (cr >= rk && cr < br) { best = c; br = cr; }', 'if (cr <= rk && (br == 0xFFFFFFFFu || cr > br)) { best = c; br = cr; }'),
    ('ogc.c', 'if (rk <= mx && rk >= br) { en = W(RATE_TABLE + 12 * e); br = rk; }', 'if (rk >= mx && !br) { en = W(RATE_TABLE + 12 * e); br = rk; }'),
    ('ogc.c', 'if (SW(S, S_PBCANVAS)) return pb', 'if (0) return pb'),
    ('ogc.c', 'if (live9 || SW(S, S_ASPECT) == 9', 'if ((live9 && 0) || (SW(S, S_ASPECT) == 9 && 0)'),
    ('ogc.c', 'nw = idx ? DET_W : W(row + ROW_BOXW)', 'nw = idx ? DET_W : LCD_W'),
    ('ogc.c', 'nh = W(row + ROW_DETH)', 'nh = 213'),
    ('ogc.c', 'dp ? W(dp + 12) : DISPLAY_LEGACY3', 'DISPLAY_LEGACY3'),
    ('ogc.c', '&& W(a + 16) <= DET_HMAX', ''),
    ('ogc.c', "if (cur && cur <= SW(S, S_NROWS) && W(rowp(S, cur - 1) + ROW_ASPECT) == 9) return", 'if (0) return'),
    ('rcd.py', '// 2 * 2', ''),
    ('rcd.py', 'if 200 * abs(2 * w - 3 * h) < 3 * h:', 'if 2 * w == 3 * h:'),
]


def clone(root):
    """This directory copied under `root`, everything around it (up to the repository root) as symlinks."""
    repo = HERE.parents[3]
    src, dst = repo, pathlib.Path(root)
    for part in HERE.relative_to(repo).parts:
        for x in src.iterdir():
            if x.name not in (part, '.git'):
                (dst / x.name).symlink_to(x)
        src, dst = src / part, dst / part
        if src != HERE:
            dst.mkdir()
    shutil.copytree(HERE, dst, ignore=shutil.ignore_patterns('__pycache__'))
    return dst


def mutant(m):
    """In its own copy: the working tree is never written."""
    fn, a, b = m
    with tempfile.TemporaryDirectory(prefix='rcd-mutant-') as t:
        d = clone(pathlib.Path(t).resolve())
        text = (d / fn).read_text(encoding='utf-8')
        if a:
            assert text.count(a) == 1, (fn, text.count(a), a)
            (d / fn).write_text(text.replace(a, b), encoding='utf-8')
        r = subprocess.run([sys.executable, '-B', str(d / pathlib.Path(__file__).name), '-f'], capture_output=True, text=True)
    failed = r.returncode != 0 and ('FAIL:' in r.stderr or 'ERROR: test_' in r.stderr)     # not: does not build
    which = [x for x in r.stderr.splitlines() if x.startswith(('FAIL:', 'ERROR:'))][:1]
    return m, failed, which, r.stderr[-800:]


def mutants():
    from concurrent.futures import ThreadPoolExecutor
    bad = 0
    only = sys.argv[2:]
    with ThreadPoolExecutor(6) as ex:                     # the first job: the unchanged copy must pass
        for (fn, a, _), failed, which, tail in ex.map(mutant, [('ogc.c', '', '')] + [m for i, m in enumerate(MUTANTS) if not only or str(i) in only]):
            ok = failed if a else not failed
            bad += not ok
            print(f'{("caught" if ok else "SURVIVED") if a else ("clean copy passes" if ok else "CLEAN COPY FAILS " + tail)}'
                  f'  {fn}: {a[:60]}  {which}', flush=True)
    return bad


if __name__ == '__main__':
    if sys.argv[1:2] == ['mutants']:
        sys.exit(mutants())
    unittest.main()
