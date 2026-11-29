#!/usr/bin/env python3
"""qsprobe P9 (TEST ONLY) tests: the probe records in the QS page stream the camera code builds, QSC_PV, the C ring
under the C harness, the host decoder.  python3 -B -m unittest -q test_probe ; python3 -B test_probe.py --mutate"""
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

SLOTS = (21, 54, 23, 25, 39, 9, 55, 19)    # Keys' layout: tile 2 = QS Test A (54, three sub-items)


@T.SKIP
class ProbePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cam = T.ready()
        cls.model = QP.Model(T.stream(T.parse(cls.cam)), T.text_of(cls.cam))

    def probe_events(self, owner):
        m = self.model
        out = []
        for lid, i in sorted(m.events(owner, 'appVariableChangeEvent').items()):
            v = m.values(i)
            if v.get('variable-name') != 'QSC_PV':
                continue
            acts = [(m.comp(a), m.values(a)) for a in m.actions(owner, lid)]
            out.append((lid, v.get('type'), acts))
        return out

    def member(self, k):
        m = self.model
        i2 = m.named('Icon02', m.named(f'QS_CINE{k}'))
        mine, = [o for o in m.children(i2) if o >= QP.OBJ_BASE]
        return i2, mine

    def test_events_on_the_members_and_the_root_object(self):
        """E27 (type 1) and E28 (type 2) on tile 7's member, E29 (type 1) on tile 1's, E26 (type 1) on the retry
        object; each one action QSC_Key <- its code; no other tile member has one"""
        m = self.model
        want = {7: [(1, 27), (2, 28)], 1: [(1, 29)]}
        for k in range(1, 9):
            _i2, mine = self.member(k)
            got = [(ty, int(acts[0][1]['value'])) for _l, ty, acts in self.probe_events(mine)]
            self.assertEqual(got, want.get(k, []), k)
            for _l, _ty, acts in self.probe_events(mine):
                self.assertEqual([(c, a['destination-variable']) for c, a in acts], [('controlAppVariable', 'QSC_Key')])
        retry = T.info()['qs_notes']['retry']
        self.assertEqual([(ty, int(a[0][1]['value'])) for _l, ty, a in self.probe_events(retry)], [(1, 26)])

    def test_locals_do_not_collide(self):
        """R11: a probe event's local is no drawText / clip / event local of its object, and within its n_local"""
        m = self.model
        for k in (1, 7):
            _i2, mine = self.member(k)
            evl = [l for l, _t, _a in self.probe_events(mine)]
            others = set(m.events(mine)) - set(evl)
            used = {E.be(m.recs[i], 24) for i in m.comps(mine) if E.be(m.recs[i], 0) != QP.T_EVENT
                    and m.comp(i) != 'controlAppVariable'} | {c for (o, c) in m.clips if o == mine} | others
            self.assertFalse(set(evl) & used, (k, evl))
            self.assertEqual(len(set(evl)), len(evl))
            n_local = E.be(m.recs[m.objs[mine]['rec']], 8)
            self.assertTrue(all(l < n_local for l in evl), (k, evl, n_local))
        retry = T.info()['qs_notes']['retry']
        self.assertEqual(sorted(m.events(retry)), [1, 2])
        self.assertEqual(E.be(m.recs[m.objs[retry]['rec']], 8), 3)

    def test_the_toggle_p9_rides_on(self):
        """the members' is-visible in the id group: 0 at every stock id, 1 at ours (the hide / show E27 sees)"""
        m = self.model
        for k in (1, 7):
            i2, mine = self.member(k)
            (pair,) = [p for p in m.group(i2, 'Icon02')['pairs'] if p[0] == mine]
            vis = m.clips[pair].props[0]
            self.assertEqual(QP.prop_value_at(vis, Fraction(26 * 100, 3)), 0)
            for ui in (52, 65, 71, 72):
                self.assertEqual(QP.prop_value_at(vis, Fraction(ui * 100, 3)), 1, ui)

    def test_no_object_added(self):
        self.assertEqual(QP.Design().added['objects'], QP.Design(mutate='noprobe').added['objects'])

    def test_qsc_pv_is_an_int_at_zero(self):
        self.assertEqual(QP.NAMES[QP.S_PV], 'QSC_PV')
        self.assertIn(QP.S_PV, QP.INT_NAMES)
        self.assertEqual(self.cam.vars['QSC_PV'][1], 0)


@T.SKIP
class Ring(unittest.TestCase):
    def boot(self):
        c = T.ready()
        T.set_cine(c, SLOTS)
        c.layout()                                                       # QS opens
        return c

    def ring(self, c):
        return [c.w(c.st() + R.PROBE_OFF + 4 * i) for i in range(4 + 4 * R.N)]

    def test_offset_and_magic(self):
        c = T.ready()
        self.assertEqual(c.w(c.st()), R.ST_MAGIC)
        self.assertEqual(c.w(c.st() + R.PROBE_OFF), R.PROBE_MAGIC)

    def test_ring_and_decoder(self):
        """QS open (26, 29 from the page), the sub-QS from tile 2 (31, tile 7 -> 72; E27 = P9 yes), back (32, tile 7 ->
        QS Test B's UI 50), the sub-QS again without E27 (P9 no), back; then QS left (33, a = 1)"""
        c = self.boot()
        n0 = R.entries(self.ring(c))[1]
        T.press(c, 26, 54)
        T.press(c, 29, 54)
        T.press(c, 5, 54)                                                # AEL: the sub-QS
        T.press(c, 27, 70)
        T.press(c, 5, 70)                                                # AEL: back
        T.press(c, 5, 54)
        T.press(c, 5, 70)
        c.guid(54)
        c.layout()
        es, n = R.entries(self.ring(c))
        tail = [(e[1], e[2], e[3]) for e in es if e[0] >= n0 - 1]
        self.assertEqual(tail, [(33, 0, 0), (26, 54, 0), (29, 54, 0), (31, 0, 72), (27, 70, 1), (32, 1, c.to_ui(55)),
                                (31, 0, 72), (32, 1, c.to_ui(55)), (33, 1, 0)])
        text = R.decode(self.ring(c))
        for line in ('build baseline OK; E29 fired at the build', 'P9 YES (shown again -> fired)',
                     'P9 NO (shown again, no event)', 'sub-QS close (tile 7 -> UI 50)      26x0 27x0 28x0 29x0   OK',
                     'P9: 1/2 sub-QS opens fired E27, 1/2 none  => mixed: not a rule, STOP', 'layout load leaving QS'):
            self.assertIn(line, text)

    def test_e28_stops_everything(self):
        c = self.boot()
        T.press(c, 28, 54)
        self.assertIn('E28 fired', R.decode(self.ring(c)))

    def test_loadlog(self):
        log = '0A C51B1C00 0000000F QS-Share_v0.0.19probe3.BIN\n0A C52CE040 00000038 SensorLab-IMX410_v0.0.19test.BIN\n'
        self.assertEqual(R.block_from_loadlog(log), 0xC51B1C00)
        for other in ('QS-Share_v0.0.19test.BIN', 'QS-Share_v0.0.15probe2.BIN'):
            with self.assertRaises(SystemExit):
                R.block_from_loadlog(f'0A C51B1C00 0000000F {other}\n')

    def test_wraps(self):
        c = self.boot()
        for _ in range(R.N + 5):
            T.press(c, 29, 54)
        es, n = R.entries(self.ring(c))
        self.assertEqual((len(es), es[-1][0]), (R.N, n - 1))


MUTANTS = [
    ('data: no probe records', 'qs', 'noprobe'),
    ('data: E27 also on change', 'qs', 'probetype'),
    ('data: E29 on tile 2', 'qs', 'probetile'),
    ('data: probe locals on the member clips', 'qs', 'probelocal'),
    ('C: page code not logged', 'qsct.c', '        pr_log(s, code, W(((fn0)QS_STATE)() + QS_FOCUS), (u32)(s->sub_open + 1));\n', '\n'),
    ('C: E26 outside the range', 'qsct.c', '#define PR_FIRST    26u', '#define PR_FIRST    27u'),
    ('C: sub-QS open not logged', 'qsct.c', '    pr_log(s, PR_OPEN, i, s->sub_tile[6]);', '    (void)0;'),
    ('C: close logs tile 7 wrong', 'qsct.c', 'cine ? qc_slot_ui(s, 6u) : 0u', 'cine ? qc_slot_ui(s, 5u) : 0u'),
    ('C: QSC_PV not an int', 'qsct.c', 'k - S_IDW < 3u * N_IDS || k == S_PV), def[3];', 'k - S_IDW < 3u * N_IDS), def[3];'),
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
