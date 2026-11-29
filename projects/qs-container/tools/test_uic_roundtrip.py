"""UIC_WAY_PLAN T1: every component / event / action record of every stock page decodes to its exact end and
re-encodes byte-equal with uic_schema.schemas().  Offline.  python3 -B -m unittest tools.test_uic_roundtrip
Prints the coverage (what is NOT round-tripped yet) so the gap stays visible."""
import collections
import json
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import uic_schema as US  # noqa: E402
import uic_codec as UC  # noqa: E402
QP = US.QP
E = QP.E
SETS = QP.ROOT / 'research/ui/nbu_sets.json'
KNOWN_GAP_COMPS = {'controlLayout', 'languageEvent', 'animationEvent'}
KNOWN_BAD_PAGES = set()
OPAQUE = {0x11001, 0x11003, 0x11004, 0x11005, 0x11006, 0x11008, 0x11009, 0xFFFFFFFF}


def page_names():
    s = json.loads(SETS.read_text())
    s = s['sets'] if isinstance(s, dict) and 'sets' in s else s
    return [x['name'] if isinstance(x, dict) else x for x in s]


class RoundTrip(unittest.TestCase):
    def test_all_pages(self):
        sch = US.schemas()
        ok, gap, bad, fails = collections.Counter(), collections.Counter(), [], []
        for n in page_names():
            try:
                _a, data = UC.page_bytes(n)
                P = QP.Page(data, n)
            except Exception as e:  # noqa: BLE001
                fails.append((n, repr(e)[:60]))
                continue
            for o, t, _s in P.recs:
                if t not in QP.BM.MASK_OFFSETS:
                    continue
                r = P.rec(o)
                comp = E.pool_str(QP.be(r, 8))
                if comp not in sch:
                    gap[comp] += 1
                    continue
                try:
                    QP.fields(r)
                    same = QP.encode(r, {}) == r
                except Exception as e:  # noqa: BLE001
                    same = False
                if same:
                    ok[comp] += 1
                else:
                    bad.append((n, hex(o), comp))
        print(f'\nround-trip: {sum(ok.values())} records OK in {len(ok)} plug-ins; no schema: {dict(gap)}; '
              f'pages not parsed: {fails}')
        self.assertEqual(bad, [])
        self.assertLessEqual(set(gap), KNOWN_GAP_COMPS)
        self.assertLessEqual({n for n, _ in fails}, KNOWN_BAD_PAGES)

    def test_whole_pages(self):
        """Every page re-assembles byte-equal from its records: plug-in records through QP.encode, objects / clips /
        animation sets through uic_codec, the rest (OPAQUE) copied.  Reports the opaque share in bytes."""
        US.schemas()
        total = opaque = 0
        bad = []
        for n in page_names():
            _a, data = UC.page_bytes(n)
            P = QP.Page(data, n)
            out = bytearray()
            for o, t, _s in P.recs:
                r = P.rec(o)
                if t in UC.CODECS:
                    dec, enc = UC.CODECS[t]
                    out += enc(dec(r))
                elif t in QP.BM.MASK_OFFSETS and E.pool_str(QP.be(r, 8)) in QP.schemas():
                    out += QP.encode(r, {})
                else:
                    out += r
                    opaque += len(r)
            total += len(data)
            if bytes(out) != data:
                bad.append(n)
        print(f'\nwhole pages: {len(page_names()) - len(bad)} equal; opaque {opaque} of {total} bytes '
              f'({100 * opaque / total:.2f} %)')
        self.assertEqual(bad, [])

    def test_codec_can_fail(self):
        """Mutation: a decoder that drops the last key of a clip must break the round-trip."""
        _a, data = UC.page_bytes('QS_CINE')
        P = QP.Page(data, 'QS_CINE')
        o = next(o for o, t, _s in P.recs if t == UC.T_CLIP and UC.dec_clip(P.rec(o))['props'][0]['keys'])
        d = UC.dec_clip(P.rec(o))
        d['props'][0]['keys'].pop()
        self.assertNotEqual(UC.enc_clip(d), P.rec(o))

    def test_counts_are_the_declared_ones(self):
        """Every table in uic_schema.NEW has exactly the property count its constructor declares
        (FUN_c05d5e30(plugin, count, table) call sites in the firmware)."""
        decl = {t: n for _site, n, t in US.declarations() if t}
        self.assertGreaterEqual(len(decl), 40)
        for comp, (addr, n, _a, _b) in US.NEW.items():
            self.assertEqual(decl.get(addr), n, comp)

    def test_fingerprint_is_checked(self):
        """A wrong address must be refused, not silently produce a schema."""
        saved = dict(US.NEW)
        try:
            US.NEW['toggleVisible'] = (0xC2E02C50, 1, 'select-value', 'select-value')  # appStateEvent's table
            QP._SCH.clear()
            with self.assertRaises(ValueError):
                US.schemas()
        finally:
            US.NEW.clear()
            US.NEW.update(saved)
            QP._SCH.clear()


if __name__ == '__main__':
    unittest.main()
