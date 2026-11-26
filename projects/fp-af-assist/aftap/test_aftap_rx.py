#!/usr/bin/env python3
"""aftap_rx on synthetic streams (no camera, no fpshd).

    python3 -B -m unittest test_aftap_rx
    python3 -B test_aftap_rx.py --mutate     # source mutants of aftap_rx.py must each fail a test
"""
import importlib.util, json, os, pathlib, random, shutil, struct, subprocess, sys, tempfile, unittest, zlib

HERE = pathlib.Path(__file__).resolve().parent
SRC = pathlib.Path(os.environ.get('AFTAP_RX_SRC', HERE / 'aftap_rx.py'))
spec = importlib.util.spec_from_file_location('aftap_rx_under_test', SRC)
RX = importlib.util.module_from_spec(spec)
sys.path.insert(0, str(HERE.parents[1] / 'isp-lab' / 'host'))
spec.loader.exec_module(RX)
push_rx = RX.push_rx


def make_record(seq, flags=0x1F, kind5=1, rng=None, commit_ok=True):
    """Reference encoder written from aftap.h's table, independent of the decoder."""
    rng = rng or random.Random(seq)
    b = bytearray(4096)
    put = lambda o, v: struct.pack_into('<I', b, o, v & 0xFFFFFFFF)
    put(0x000, 0x31524641); put(0x004, seq); put(0x008, seq); put(0x00C, seq); put(0x010, 1000 * seq)
    put(0x014, 1000 * seq + 50); put(0x018, 7); put(0x01C, flags); put(0x020, 0xC022C85C); put(0x024, 0xC32044D8)
    put(0x03C + 8, kind5)
    for j in range(3):
        put(0x030 + 4 * j, 0x45000000 + 0x400 * j)
    H = [rng.getrandbits(32) for _ in range(51)]
    L = [rng.getrandbits(32) for _ in range(51)]
    struct.pack_into('<51I', b, 0xD00, *H)
    struct.pack_into('<51I', b, 0xDCC, *L)
    for o in (0x100, 0x500, 0x900):
        b[o:o + 0x400] = bytes(rng.getrandbits(8) for _ in range(0x400))
    put(0xFF8, seq); put(0xFFC, ~seq if commit_ok else seq)
    return bytes(b), H, L


def image(seq_img, recs, first_seq):
    payload = b''.join(recs)
    h = push_rx.make_header(6, seq_img, [len(payload)], frame_no=first_seq, w=len(recs), fmt=7, stride=4096)
    return h + payload


class RxTests(unittest.TestCase):
    def setUp(self):
        self.out = pathlib.Path(tempfile.mkdtemp(prefix='aftap-rx-'))
        self.addCleanup(shutil.rmtree, self.out)

    def lines(self):
        return [json.loads(x) for x in (self.out / 'records.jsonl').read_text().splitlines()]

    def test_any_chunking_gives_every_record(self):
        recs = [make_record(s) for s in range(1, 8)]
        stream = image(0, [r[0] for r in recs[:3]], 1) + image(1, [r[0] for r in recs[3:]], 4)
        sink = RX.Sink(self.out)
        sp = push_rx.Splitter(sink)
        rng = random.Random(5)
        i = 0
        while i < len(stream):
            n = rng.randint(1, 5000)
            sp.feed(stream[i:i + n])
            i += n
        sink.close()
        got = self.lines()
        self.assertEqual([g['seq'] for g in got], list(range(1, 8)))
        self.assertEqual(got[2]['H'], recs[2][1])
        self.assertEqual(got[6]['L'], recs[6][2])
        self.assertEqual(got[0]['caller_name'], 'AfContinuousObserver::v1')
        data = (self.out / 'records.bin').read_bytes()
        self.assertEqual(data, b''.join(r[0] for r in recs))
        self.assertEqual(got[4]['planes_crc32']['slot1'], zlib.crc32(recs[4][0][0x500:0x900]))

    def test_uncommitted_record_rejected_neighbours_kept(self):
        recs = [make_record(1)[0], make_record(2, commit_ok=False)[0], make_record(3)[0]]
        rep = RX.parse_stream(image(0, recs, 1), self.out)
        self.assertEqual(rep['aftap']['records'], 2)
        self.assertEqual(rep['aftap']['rejected_records'], 1)
        self.assertEqual(rep['aftap']['record_seq_gaps'], 1)

    def test_bad_magic_record_rejected(self):
        bad = bytearray(make_record(2)[0]); bad[0] ^= 1
        rep = RX.parse_stream(image(0, [make_record(1)[0], bytes(bad)], 1), self.out)
        self.assertEqual((rep['aftap']['records'], rep['aftap']['rejected_records']), (1, 1))

    def test_torn_image_dropped_next_kept(self):
        a = image(0, [make_record(1)[0], make_record(2)[0]], 1)
        b = image(1, [make_record(3)[0]], 3)
        rep = RX.parse_stream(a[:5000] + b, self.out)
        self.assertEqual(rep['fpp1']['torn'], 1)
        self.assertEqual([g['seq'] for g in self.lines()], [3])

    def test_planes_decoded_by_kind_and_flags(self):
        r0, _, _ = make_record(1, flags=0x1 | 0x4 | 0x10, kind5=0)
        rec = RX.parse_record(r0)
        self.assertEqual(len(rec['planes']['slot5']), 256)
        self.assertEqual(rec['planes']['slot5'][:2], list(struct.unpack_from('<2H', r0, 0x900)))
        self.assertIsNone(rec['planes']['slot1'])
        r1, _, _ = make_record(2, flags=0x1C)                       # no SLOTS: planes not claimed
        self.assertEqual(RX.parse_record(r1)['planes'], {})

    def test_other_sources_kept_apart(self):
        lv = push_rx.make_header(1, 0, [16], fmt=1) + bytes(16)
        rep = RX.parse_stream(lv + image(0, [make_record(1)[0]], 1), self.out)
        self.assertEqual((rep['aftap']['records'], rep['aftap']['other_images']), (1, 1))
        self.assertTrue((self.out / 'other' / 'lv_000000.bin').exists())

    def test_wrong_stride_is_not_aftap(self):
        payload = make_record(1)[0]
        h = push_rx.make_header(6, 0, [4096], w=1, fmt=7, stride=2048)
        rep = RX.parse_stream(h + payload, self.out)
        self.assertEqual((rep['aftap']['records'], rep['aftap']['other_images']), (0, 1))


class StaleTests(unittest.TestCase):
    def recs(self, seqs):
        return [{'seq': q} for q in seqs]

    def test_old_head_then_gap_is_stale(self):
        r = self.recs(list(range(100, 132)) + list(range(900, 950)))      # b_s1's shape
        self.assertEqual(RX.mark_stale(r), 32)
        self.assertTrue(all(x['stale'] for x in r[:32]))
        self.assertFalse(any(x['stale'] for x in r[32:]))

    def test_no_gap_nothing_stale(self):
        r = self.recs(range(5, 200))
        self.assertEqual(RX.mark_stale(r), 0)
        self.assertFalse(any(x['stale'] for x in r))

    def test_late_gap_is_not_staleness(self):
        r = self.recs(list(range(0, RX.STALE_MAX + 10)) + [500, 501])     # a drop mid-listen
        self.assertEqual(RX.mark_stale(r), 0)

    def test_wraps_without_a_gap(self):
        r = self.recs([0xFFFFFFFE, 0xFFFFFFFF, 0, 1])
        self.assertEqual(RX.mark_stale(r), 0)


MUTANTS = [
    ("u32(b, R['COMMIT_NOT']) != (~seq & 0xFFFFFFFF)", "False"),
    ("u32(b, R['MAGIC']) != REC_MAGIC", "False"),
    ("h['stride'] != RECORD_BYTES or ", ""),
    ("if name == 'slot5' and kinds[2] == 0:", "if False:"),
    ("if flags & F['SLOTS']:", "if True:"),
    ("self.seq_gaps += (r['seq'] - self.last_seq - 1) & 0xFFFFFFFF", "pass"),
    ("H=0xD00, L=0xDCC", "H=0xD00, L=0xDC8"),
    ("range(1, min(len(recs), STALE_MAX + 1))", "range(1, len(recs))"),
    ("(recs[i - 1]['seq'] + 1) & 0xFFFFFFFF", "recs[i - 1]['seq'] + 1"),
]


def mutate():
    text = (HERE / 'aftap_rx.py').read_text()
    survived = 0
    for old, new in MUTANTS:
        assert text.count(old) == 1, old
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'aftap_rx.py'
            p.write_text(text.replace(old, new))
            r = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'test_aftap_rx'], cwd=HERE,
                               env=dict(os.environ, AFTAP_RX_SRC=str(p)), capture_output=True, text=True)
        print(f'{"caught" if r.returncode else "SURVIVED"}  {old[:60]!r}')
        survived += not r.returncode
    print(f'{len(MUTANTS) - survived}/{len(MUTANTS)} caught')
    return 1 if survived else 0


if __name__ == '__main__':
    if '--mutate' in sys.argv:
        sys.exit(mutate())
    unittest.main()
