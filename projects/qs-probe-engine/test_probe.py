#!/usr/bin/env python3
"""qsprobe-engine probe2 (TEST ONLY) tests: the probe records in the QS page data as the camera code builds them, the C
posts and the ring under the C harness, the host decoder.  (probe1's: validation/20261128-probe1/source/test_probe.py)
python3 -B -m unittest -q test_probe ; python3 -B test_probe.py --mutate"""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / 'tools')]
import test_qsct as Q1                     # noqa: E402
import test_qs_page as T                   # noqa: E402
import qs_page_data as QP                  # noqa: E402
import editor_data as E                    # noqa: E402
import probe_ring as R                     # noqa: E402

M1 = 0xFFFFFFFF
SLOTS = (21, 54, 23, 25, 39, 9, 55, 19)    # internal ids: tile 2 = QS Test A (54), tile 7 = QS Test B (55), others stock


def t_of(ui):
    return Fraction(ui * 100, 3)


@T.SKIP
class ProbePage(unittest.TestCase):
    """the probe records in the page stream the camera code builds (T.parse of the C harness's layer output)"""

    @classmethod
    def setUpClass(cls):
        cls.cam = T.ready()
        cls.model = QP.Model(T.stream(T.parse(cls.cam)), T.text_of(cls.cam))

    def qsmode_events(self):
        m = self.model
        qsmode = m.named('QSMode')
        out = []
        for lid, i in sorted(m.events(qsmode, 'appVariableChangeEvent').items(), key=lambda kv: kv[1]):
            v = m.values(i)
            acts = [(m.comp(a), m.values(a)) for a in m.actions(qsmode, lid)]
            keys = [a for c, a in acts if c == 'controlAppVariable' and a.get('destination-variable') == 'QSC_Key']
            if keys:
                out.append((v.get('variable-name'), v.get('range-lowerlimit-value'), v.get('range-upperlimit-value'),
                            int(keys[0]['value']), [a for c, a in acts if c == 'controlAnimation']))
        return out

    def test_events(self):
        got = self.qsmode_events()
        want = [(f'QSC_T{k}', 0.0, 31.0, 40 + k) for k in range(1, 9)] + [('QS_QSMode', 0.0, 48.0, 50)]
        self.assertEqual([g[:4] for g in got], want)                    # probe1's 20..25 events are gone
        for k in range(1, 9):
            plays = got[k - 1][4]
            self.assertEqual([(p['animationset'], p['interval'], p['apply-frame']) for p in plays],
                             [(QP.PROBE_GROUP, QP.PROBE_GROUP, f'QSC_T{k}')])
        self.assertEqual(got[8][4], [])

    def test_group_shows_the_awb_icon_where_the_footer_hides(self):
        """the test group: 9148 shown, slot '1' not collapsed, its image set_wb_01; and on our ids the Footer (held at D
        by footer()) has 9148 hidden and slot '1' collapsed -- so the icon on screen can only be our group, applied after
        the Footer replay (U1)"""
        m = self.model
        qsmode = m.named('QSMode')
        g = m.group(qsmode, QP.PROBE_GROUP)
        notes = QP.Design().notes['probe']
        img, slot1 = notes['image9148'], notes['slot1']
        self.assertEqual((m.objs[img]['name'], m.objs[img]['parent'], m.objs[slot1]['name']), ('Image', qsmode, '1'))
        self.assertEqual(sorted(o for o, _c in g['pairs']), sorted([img, slot1]))
        cid = dict(g['pairs'])
        t = t_of(5)
        self.assertEqual(m.prop_at(img, cid[img], 'is-visible', 0, t), 1)
        self.assertEqual(m.prop_at(slot1, cid[slot1], 'collapse', 0, t), 0)
        self.assertEqual(E.pool_str(m.prop_at(slot1, cid[slot1], 'image', 0, t)), QP.PROBE_IMAGE)
        foot = dict(m.group(qsmode, 'Footer')['pairs'])
        for ui in (QP.UI_FN0, 55, 56, 63):                               # FORMAT..QR's ids are in 49..64
            self.assertEqual(m.prop_at(img, foot[img], 'is-visible', 0, t_of(ui)), 0, ui)
            self.assertEqual(m.prop_at(slot1, foot[slot1], 'collapse', 0, t_of(ui)), 1, ui)

    def test_no_object_added_by_the_probe(self):
        self.assertEqual(QP.Design().added['objects'], QP.Design(mutate='noprobe').added['objects'])

    def test_variables_are_ints_starting_at_minus_one(self):
        for k in range(1, 9):
            self.assertIn(QP.S_T0 + k - 1, QP.INT_NAMES)
            self.assertEqual(QP.NAMES[QP.S_T0 + k - 1], f'QSC_T{k}')
            self.assertEqual(self.cam.vars[f'QSC_T{k}'][1], M1)


@T.SKIP
class Ring(unittest.TestCase):
    """the C side: the focus hook's and the layout load's posts, the ring at S + probe_ring.PROBE_OFF; the decoder"""

    def boot(self):
        c = T.ready()
        T.set_cine(c, SLOTS)
        c.posts.clear()
        c.layout()                                                       # QS opens
        return c

    def ring(self, c):
        return [c.w(c.st() + R.PROBE_OFF + 4 * i) for i in range(4 + 4 * R.N)]

    def tposts(self, c):
        out = [(n, v) for n, v in c.posts if n.startswith('QSC_T')]
        c.posts.clear()
        return out

    def test_offset_and_magic(self):
        c = T.ready()
        self.assertEqual(c.w(c.st()), R.ST_MAGIC)
        self.assertEqual(c.w(c.st() + R.PROBE_OFF), R.PROBE_MAGIC)

    def test_posts_per_focus_and_close(self):
        c = self.boot()
        self.tposts(c)
        c.guid(54)
        self.assertEqual(self.tposts(c), [('QSC_T2', 5)])                # P8a: entering our tile 2
        c.guid(55)
        self.assertEqual(self.tposts(c), [('QSC_T2', M1), ('QSC_T7', 5)])   # our -> our: two variables
        c.guid(55)
        self.assertEqual(self.tposts(c), [])                             # the same tile again: nothing
        c.guid(25)
        self.assertEqual(self.tposts(c), [('QSC_T7', M1)])               # P8d: to a stock tile
        c.guid(23)
        self.assertEqual(self.tposts(c), [])                             # stock -> stock
        c.guid(55)
        self.assertEqual(self.tposts(c), [('QSC_T7', 5)])
        c.layout()                                                       # P8c: QS left on tile 7
        self.assertEqual(self.tposts(c), [('QSC_T7', M1)])
        c.layout()
        self.assertEqual(self.tposts(c), [])
        c.guid(55)                                                       # QS opened again on tile 7
        self.assertEqual(self.tposts(c), [('QSC_T7', 5)])

    def test_ring_and_decoder(self):
        c = self.boot()
        c.guid(54)
        T.press(c, 42, 54)                                               # the page's T2 event
        c.guid(55)
        T.press(c, 47, 55)
        c.guid(25)
        T.press(c, 50, 25)
        c.guid(55)
        T.press(c, 47, 55)
        c.layout()
        c.guid(55)
        T.press(c, 47, 55)
        c.guid(54)                                                       # this one's event never comes: a FAIL line
        es, n = R.entries(self.ring(c))
        self.assertEqual([(e[1], e[2], e[3]) for e in es],
                         [(33, 2, 54), (42, 54, 2), (34, 2, 0), (33, 7, 55), (47, 55, 7), (34, 7, 0), (50, 25, 0),
                          (33, 7, 55), (47, 55, 7), (34, 7, 1), (33, 7, 55), (47, 55, 7), (34, 7, 0), (33, 2, 54)])
        self.assertEqual([e[0] for e in es], list(range(n - len(es), n)))
        R.TILE_NAMES.update({2: 'DC', 7: 'K'})
        text = R.decode(self.ring(c))
        for line in ('P8a first entry', 'P8a our tile -> our tile         tile 7 K', 'P8d our tile -> stock tile',
                     'P8a back from a stock tile', 'P8c reopen after QS was left', 'QS left on tile 7 K',
                     'FAIL: no event', 'P8a our tile -> our tile: 1/2 OK'):
            self.assertIn(line, text)

    def test_loadlog(self):
        log = '0A C51B1C00 0000000F QS-Share_v0.0.15probe2.BIN\n0A C52CE040 00000038 SensorLab-IMX410_v0.0.19test.BIN\n'
        self.assertEqual(R.block_from_loadlog(log), 0xC51B1C00)
        for other in ('QS-Share_v0.0.15test.BIN', 'QS-Share_v0.0.15probe1.BIN'):
            with self.assertRaises(SystemExit):                          # the product build / probe1: refused
                R.block_from_loadlog(f'0A C51B1C00 0000000F {other}\n')

    def test_wraps(self):
        c = self.boot()
        for _ in range(R.N + 5):
            T.press(c, 45, 54)
        es, n = R.entries(self.ring(c))
        self.assertEqual((len(es), es[-1][0]), (R.N, n - 1))


MUTANTS = [
    ('data: no probe records', 'qs', 'noprobe'),
    ('data: the T events without the test group', 'qs', 'probenogroup'),
    ('data: the T range excludes 5', 'qs', 'proberange'),
    ('data: no QS_QSMode 0..48 event', 'qs', 'probenostock'),
    ('C: the tile left keeps 5', 'qsct.c', '    if (s->pr_tile) pr_post(s, s->pr_tile, PR_RESET, PR_LEAVE, 0);\n', '\n'),
    ('C: no reset when QS is left', 'qsct.c', '            pr_post(s, s->pr_tile, PR_RESET, PR_LEAVE, 1u);\n', '\n'),
    ('C: page code not logged', 'qsct.c', '    e[0] = code; e[1] = s->pr_n;', '    e[0] = 41u; e[1] = s->pr_n;'),
    ('C: the hook does not post', 'qsct.c', '        pr_focus(s, id);                                            /* probe2: P8a / P8b */\n', '\n'),
    ('C: T starts at 0', 'qsct.c', 'k - S_T0 < 8u ? PR_RESET : 0u;', 'k - S_T0 < 8u ? 0u : 0u;'),
]


def mutate():
    src = (HERE / 'qsct.c').read_text()
    bad = []
    for label, where, a, *b in MUTANTS:
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', SL_TESTCACHE='0')
        with tempfile.TemporaryDirectory() as t:
            env['PYTHONPYCACHEPREFIX'] = t
            if where == 'qs':
                env['QSCT_QS_MUTATE'] = a
            else:
                assert src.count(a) == 1, label
                pth = pathlib.Path(t) / 'qsct.c'
                pth.write_text(src.replace(a, b[0]))
                env['QSCT_SRC'] = str(pth)
            r = subprocess.run([sys.executable, '-B', '-m', 'unittest', '-q', 'test_probe'], cwd=HERE, env=env,
                               capture_output=True, text=True)
        caught = r.returncode != 0
        print(f'  {"caught " if caught else "SURVIVED"}  {label}', flush=True)
        if not caught:
            bad.append(label)
    print(f'{len(MUTANTS) - len(bad)}/{len(MUTANTS)} mutants caught')
    return 1 if bad else 0


if __name__ == '__main__':
    if '--mutate' in sys.argv:
        sys.exit(mutate())
    unittest.main()
