#!/usr/bin/env python3
"""RCD producer rule: recorded rows are whole 32-bit words at every offered bit depth.

2026-12-14 (Bei; RES-Custom 0.1.8test): OG3.5K recorded 3464 px wide; at 10 bit a row is
4330 B, the writer's rows are 4332 B apart (a user clip, discord 12-13: StripByteCounts /
rows = 4332) while the DNG header implies 4330 -> pink frames on a PC; fpSup Lossless refuses
such widths (fpSup/lossless/control.c).  rcd.encode now refuses them; OG3.5K is 3456.

    python3 -B test_rcd_rowalign.py           the tests
    python3 -B test_rcd_rowalign.py mutants   each mutant must make a test fail

Not tested here: anything on the camera (centring, the DNG on a PC, Lossless, playback).
"""
import copy
import pathlib
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_v3_rescustom as B          # noqa: E402
import rcd                               # noqa: E402

SHIPPED = HERE.parents[3] / 'fpSup' / 'tools' / 'merge-v4' / 'inputs' / 'v4-20261115' / 'RESCUS'
# the six words Bei approved changing (offset, 0.1.7, 0.1.8test); everything else stays
OG35K_REC = {0x00: (3464, 3456), 0xDC: (3464, 3456), 0xF4: (6062, 6048)}
OG35K_PB = {0x0C: (3464, 3456), 0xD8: (3464, 3456), 0xF4: (3464, 3456)}


class RowAlignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='rowalign-')
        cls.files, cls.rows = B.build_rcd(B.FORMATS, pathlib.Path(cls.tmp.name))
        cls.raw = {t: B.row_data(t, pathlib.Path(cls.tmp.name)) for t in B.FORMATS if t not in B.JOSE_FILES}   # his files carry no source row

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_bundled_format_has_word_aligned_rows(self):
        for r in self.rows:
            rec = dict(r['canvas_rec'])
            for b in r['bit_depths']:
                for off in (0x00, 0xDC):
                    if off in rec:
                        self.assertEqual(rec[off] * b % 32, 0, f'{r["label"]} +0x{off:X} {rec[off]} @ {b} bit')

    def test_og35k_is_3456_and_only_the_six_words_changed(self):
        new = next(r for r in self.rows if r['label'] == 'OG35K')
        if not (SHIPPED / 'OG35K.RCD').exists():
            self.skipTest('the shipped 0.1.7 files are not in this checkout')
        image = B.img()                              # decoded as build_rcd decodes the new one
        stock = {B.word(B.TT + 0x20 * i, image) for i in range(70)}
        old = rcd.decode((SHIPPED / 'OG35K.RCD').read_bytes(), image, stock)
        for key, want in (('canvas_rec', OG35K_REC), ('canvas_pb', OG35K_PB)):
            o, n = dict(old[key]), dict(new[key])
            self.assertEqual(sorted(o), sorted(n), key)
            diff = {k: (o[k], n[k]) for k in o if o[k] != n[k]}
            self.assertEqual(diff, want, key)
        for k in old:
            if k == 'standby':                       # 0.1.12test: the half-press profiles added, nothing else
                self.assertEqual([tuple(g) for g in rcd.standby_af(old[k])], [tuple(g) for g in new[k]], k)
            elif k == 'stock_value':                 # 0.1.13test (Bei): on FHD, UHD refused 10 / 12 bit on an SD card
                self.assertEqual((old[k], new[k]), (3, 2), k)
            elif k not in ('canvas_rec', 'canvas_pb', 'target', 'pack'):
                self.assertEqual(old[k], new[k], k)

    def test_the_other_four_files_are_0_1_7s_with_the_half_press_profiles(self):
        if not SHIPPED.exists():
            self.skipTest('the shipped 0.1.7 files are not in this checkout')
        for n, d in self.files.items():
            if n not in ('OG35K.RCD', 'OG2A1.RCD'):          # OG2A1: not in 0.1.7
                b = (SHIPPED / n).read_bytes()
                image = B.img()
                r = rcd.decode(b, image, {B.word(B.TT + 0x20 * i, image) for i in range(70)})
                o, ln = r['pack']
                if n == 'OG4K.RCD':                                   # 0.1.13test: on FHD, as OG3.5K
                    self.assertEqual(r['stock_value'], 3)
                    r['stock_value'] = 2
                self.assertEqual(d, rcd.encode(r, b[o:o + ln]), n)     # the shipped file through today's encoder
                self.assertEqual(d == b, not r['standby'] and n != 'OG4K.RCD', n)   # only files with a standby list changed

    def test_the_old_width_is_refused_by_the_producer(self):
        row = copy.deepcopy(self.raw['og35k'])
        row['canvas_rec'] = [(o, 3464 if o in (0x00, 0xDC) else v) for o, v in row['canvas_rec']]
        with self.assertRaises(rcd.RcdError) as e:
            rcd.encode(row, row['pack'])
        self.assertEqual(e.exception.why, 'CANVAS')

    def test_only_the_offered_depths_count(self):
        row = copy.deepcopy(self.raw['og35k'])
        row['canvas_rec'] = [(o, 3464 if o == 0x00 else v) for o, v in row['canvas_rec']]
        row['bit_depths'] = (8, 12)                    # 3464 is word-aligned at 8 and 12 bit
        rcd.encode(row, row['pack'])
        row['bit_depths'] = (8, 10, 12)
        with self.assertRaises(rcd.RcdError):
            rcd.encode(row, row['pack'])

    def test_a_rate_canvas_width_is_checked_too(self):
        row = copy.deepcopy(self.raw['s16'])
        rc = row['rate_canvas'][0]
        rc['pairs'] = [(o, 2116 if o == 0xDC else v) for o, v in rc['pairs']]   # 2116 x 10 / 8 = 2645
        with self.assertRaises(rcd.RcdError):
            rcd.encode(row, row['pack'])

    def test_without_a_bitdepth_section_the_native_three_count(self):
        row = copy.deepcopy(self.raw['og35k'])
        row.pop('bit_depths')
        row['canvas_rec'] = [(o, 3464 if o == 0x00 else v) for o, v in row['canvas_rec']]
        with self.assertRaises(rcd.RcdError):
            rcd.encode(row, row['pack'])

    def test_the_core_still_accepts_an_old_file(self):
        """Bei 2026-12-14: old user files must still load -- only the producer refuses."""
        if not (SHIPPED / 'OG35K.RCD').exists():
            self.skipTest('the shipped 0.1.7 files are not in this checkout')
        d = rcd.decode((SHIPPED / 'OG35K.RCD').read_bytes())
        self.assertEqual(dict(d['canvas_rec'])[0x00], 3464)


# (file, old text, new text, the test that must fail)
MUTANTS = [
    ('rcd.py', '    row_align_check(row)\n    cv =', '    cv =', 'test_the_old_width_is_refused_by_the_producer'),
    ('rcd.py', 'bad = [b for b in depths if (w * b) % 32]', 'bad = [b for b in depths if (w * b) % 8]',
     'test_the_old_width_is_refused_by_the_producer'),
    ('rcd.py', "REC_WIDTH_OFFS = (0x00, 0xDC)", "REC_WIDTH_OFFS = (0x00,)", 'test_a_rate_canvas_width_is_checked_too'),
    ('rcd.py', "depths = tuple(row.get('bit_depths') or L.BIT_DEPTHS)", "depths = tuple(row.get('bit_depths') or (8, 12))",
     'test_without_a_bitdepth_section_the_native_three_count'),
    ('jose_formats.py', "(244, 6048), (248, 4032)", "(244, 6062), (248, 4032)",
     'test_og35k_is_3456_and_only_the_six_words_changed'),
]


def mutants():
    """In place, one at a time, the original always written back (finally)."""
    import os
    bad = []
    for i, (fname, old, new, test) in enumerate(MUTANTS):
        path = HERE / fname
        src = path.read_text()
        if src.count(old) != 1:
            print(f'mutant {i}: text not found once'); bad.append(i); continue
        try:
            path.write_text(src.replace(old, new))
            r = subprocess.run([sys.executable, '-B', str(HERE / 'test_rcd_rowalign.py'), f'RowAlignTests.{test}'],
                               cwd=HERE, capture_output=True, text=True,
                               env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
        finally:
            path.write_text(src)
        ok = r.returncode != 0
        print(f'mutant {i} {test[:52]:52s} {"caught" if ok else "SURVIVED"}')
        if not ok:
            bad.append(i)
    print('all caught' if not bad else f'survived / broken: {bad}')
    return 1 if bad else 0


if __name__ == '__main__':
    if sys.argv[1:] == ['mutants']:
        sys.exit(mutants())
    unittest.main()
