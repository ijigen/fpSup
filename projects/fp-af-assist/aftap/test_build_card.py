#!/usr/bin/env python3
"""build_card.py offline: the files it writes, the manifest, the BIN count.

    python3 -B -m unittest test_build_card
"""
import hashlib, json, pathlib, shutil, struct, sys, tempfile, unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_card as BC                     # noqa: E402
import build as AB                          # noqa: E402


class CardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix='aftap-card-'))
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_files_and_manifest(self):
        out = self.tmp / 'card'
        man = BC.build(out)
        files = sorted(p.relative_to(out).as_posix() for p in out.rglob('*') if p.is_file())
        self.assertEqual(files, ['MANIFEST.json', 'fpSup/AFTAP_v0.0.1test.BIN', 'fpSup/USB-Shell_v3.4.0.BIN'])
        self.assertEqual(json.loads((out / 'MANIFEST.json').read_text()), man)
        for k, v in man['add'].items():
            b = (out / k).read_bytes()
            self.assertEqual((len(b), hashlib.sha256(b).hexdigest()), (v['bytes'], v['sha256']), k)
        sup, info = AB.build(level='count')
        self.assertEqual((out / 'fpSup' / info['file']).read_bytes(), sup)
        shell = (out / 'fpSup/USB-Shell_v3.4.0.BIN').read_bytes()
        ref = json.loads((BC.ROOT / 'projects/isp-lab/cards/devshell.json').read_text())
        self.assertEqual(hashlib.sha256(shell).hexdigest(), ref['sha256'])      # = isp-lab's dev shell
        self.assertNotEqual(hashlib.sha256(shell).hexdigest(), ref['release_sha256'])
        self.assertEqual(struct.unpack_from('<I', sup, 0)[0], 0x34425346)
        self.assertLessEqual(man['bins_after'], 32)
        self.assertEqual(man['bins_after'], len(BC.card_bins(BC.LISTING)) + 1)
        self.assertNotIn('AutoRun.txt', files)

    def test_refuses_a_used_directory(self):
        (self.tmp / 'x').write_text('x')
        with self.assertRaises(SystemExit):
            BC.build(self.tmp)

    def test_an_older_aftap_on_the_card_is_deleted_first(self):
        listing = self.tmp / 'LOAD.LOG'
        text = BC.LISTING.read_text(errors='replace')
        listing.write_text(text.replace('0A C519A880 00000000 SUPMGR.BIN',
                                        '0A C519A880 00000000 SUPMGR.BIN\n0A C5000000 00000002 AFTAP_v0.0.0test.BIN'))
        saved = BC.LISTING
        BC.LISTING = listing
        try:
            man = BC.build(self.tmp / 'card')
        finally:
            BC.LISTING = saved
        self.assertEqual(man['delete_first'], ['fpSup/AFTAP_v0.0.0test.BIN'])
        self.assertEqual(man['bins_after'], len(BC.card_bins(saved)) + 1)

    def test_too_many_bins_refused(self):
        listing = self.tmp / 'LOAD.LOG'
        names = [f'X{i:02d}.BIN' for i in range(30)] + list(BC.EXPECTED)      # 32 on the card, AFTAP makes 33
        listing.write_text(''.join(f'0A C5000000 00000000 {n}\n' for n in names))
        saved = BC.LISTING
        BC.LISTING = listing
        try:
            with self.assertRaisesRegex(SystemExit, '33 BINs'):
                BC.build(self.tmp / 'card')
        finally:
            BC.LISTING = saved


if __name__ == '__main__':
    unittest.main()
