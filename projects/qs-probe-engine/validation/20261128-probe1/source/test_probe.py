#!/usr/bin/env python3
"""qsprobe-engine (TEST ONLY) tests: the probe events in the QS page data, the C ring under the C harness, the host
decoder.  python3 -B -m unittest -q test_probe ; python3 -B test_probe.py --mutate"""
import os
import pathlib
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / 'tools')]
import test_qsct as Q1                     # noqa: E402
import test_qs_page as T                   # noqa: E402
import qs_page_data as QP                  # noqa: E402
import editor_data as E                    # noqa: E402
import probe_ring as R                     # noqa: E402


@T.SKIP
class ProbePage(unittest.TestCase):
    """the six probe events on QSMode, each writing QSC_Key <- its code; x before y in record order, x's local above y's"""

    @classmethod
    def setUpClass(cls):
        cls.cam = T.ready()
        cls.model = QP.Model(T.stream(T.parse(cls.cam)), T.text_of(cls.cam))

    def test_events(self):
        m = self.model
        qsmode = m.named('QSMode')
        got = []
        for lid, i in sorted(m.events(qsmode, 'appVariableChangeEvent').items(), key=lambda kv: kv[1]):
            acts = [m.values(a) for a in m.actions(qsmode, lid)]
            keys = [a for a in acts if a.get('destination-variable') == 'QSC_Key']
            if not keys:
                continue
            v = m.values(i)
            var = v.get('variable-name') or m.text(E.be(m.recs[i], 20))
            got.append((var, int(keys[0]['value']), lid, 'range-upperlimit-value' in v))
        PC = QP.PROBE_CODES
        self.assertEqual([(g[0], g[1], g[3]) for g in got],
                         [('QS_QSMode', PC['x'], True), ('QS_QSMode', PC['y'], True), ('QS_QSMode', PC['focus'], True),
                          ('QS_QSMode', PC['mask0'], False), ('QSC_PB', PC['pb'], False), ('QSC_PC', PC['pc'], False)])
        self.assertGreater(got[0][2], got[1][2])                 # x: record first, local id above y's
        self.assertEqual(T.texts(self.cam)['QSC_PB'], 1)          # P1 starts from 1


@T.SKIP
class Ring(unittest.TestCase):
    """the C side: the ring at S + probe_ring.PROBE_OFF, the P1 / P3 posts, the page codes logged; the decoder"""

    def ring(self, c):
        return [c.w(c.st() + R.PROBE_OFF + 4 * i) for i in range(4 + 4 * R.N)]

    def test_offset_and_magic(self):
        c = T.ready()
        self.assertEqual(c.w(c.st()), R.ST_MAGIC)
        self.assertEqual(c.w(c.st() + R.PROBE_OFF), R.PROBE_MAGIC)

    def test_codes_and_posts_logged(self):
        c = T.ready()
        c.posts.clear()
        c.guid(54)                                               # focus on QS Test A: P3 post
        self.assertIn(('QSC_PC', 1), c.posts)
        posts = T.press(c, 1, 54)                                # a dial press: P1 posts 2 then 1
        self.assertEqual([v for n, v in posts if n == 'QSC_PB'], [2, 1])
        posts = T.press(c, 1, 54)                                # the next: 1 only
        self.assertEqual([v for n, v in posts if n == 'QSC_PB'], [1])
        for code in (22, 21, 24, 25, 20):                        # page writes of the probe codes
            T.press(c, code, 54)
        es, n = R.entries(self.ring(c))
        self.assertEqual([e[1] for e in es], [31, 30, 30, 22, 21, 24, 26, 25, 20])
        self.assertEqual([e[0] for e in es], list(range(n - len(es), n)))
        self.assertEqual((es[1][2], es[1][3], es[2][3]), (1, 0x21, 0x1))
        self.assertEqual(es[5][2], 54)                           # 24: the internal focus
        text = R.decode(self.ring(c))
        self.assertIn('P2 local id', text)                       # 22 before 21
        self.assertIn('P4 mask-0 fired', text)

    def test_loadlog(self):
        log = '0A C51B1C00 0000000F QS-Share_v0.0.15probe1.BIN\n0A C52CE040 00000038 SensorLab-IMX410_v0.0.19test.BIN\n'
        self.assertEqual(R.block_from_loadlog(log), 0xC51B1C00)
        with self.assertRaises(SystemExit):                      # the product build: refused
            R.block_from_loadlog('0A C51B1C00 0000000F QS-Share_v0.0.15test.BIN\n')

    def test_wraps(self):
        c = T.ready()
        for _ in range(R.N + 5):
            T.press(c, 25, 54)
        es, n = R.entries(self.ring(c))
        self.assertEqual((len(es), es[-1][0]), (R.N, n - 1))


MUTANTS = [
    ('data: no probe events', 'qs', 'noprobe'),
    ('data: x and y in local order', 'qs', 'probeorder'),
    ('C: code not logged', 'qsct.c', '    e[0] = code; e[1] = s->pr_n;', '    e[0] = 20u; e[1] = s->pr_n;'),
    ('C: P1 posts only 1', 'qsct.c', '        if (s->pr_press & 1u) ((fn3)POST_INT)(0, (u32)(uintptr_t)qc_name(s, S_PB), 2u);\n', '\n'),
    ('C: P3 not posted', 'qsct.c', '        ((fn3)POST_INT)(0, (u32)(uintptr_t)qc_name(s, S_PC), s->pr_pc);\n', '\n'),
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
