"""Host execution of the actual C accounting policy against an independent byte ledger."""
import ctypes as C
from pathlib import Path
import random
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


class Capacity(C.Structure):
    _fields_ = [(x, C.c_uint32) for x in (
        'active', 'initial', 'limit', 'ceiling', 'price', 'cluster',
        'reserve', 'remainder', 'credited_files', 'extra_frames')] + [
        ('pending', C.c_uint64), ('credited', C.c_uint64)]


class PolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='space-policy-')
        source = Path(cls.tmp.name) / 'fixture.c'
        source.write_text('#include "capacity.h"\n'
            'void begin(struct capacity*s,unsigned n,unsigned p,unsigned c,unsigned t){capacity_begin(s,n,p,c,t);}\n'
            'void credit(struct capacity*s,unsigned r,unsigned a){capacity_credit(s,r,a);}\n'
            'unsigned debit(struct capacity*s,unsigned p){return capacity_debit(s,p);}\n'
            'void debited(struct capacity*s,unsigned p,unsigned c,unsigned ok){capacity_debited(s,p,c,ok);}\n')
        out = Path(cls.tmp.name) / 'policy.dylib'
        subprocess.run(['clang', '-shared', '-fPIC', '-O2', '-Wall', '-Wextra', '-Werror',
                        '-I', str(HERE), str(source), '-o', str(out)], check=True)
        cls.lib = C.CDLL(str(out))
        for fn, n in [('begin', 4), ('credit', 2), ('debit', 1), ('debited', 3)]:
            getattr(cls.lib, fn).argtypes = [C.POINTER(Capacity)] + [C.c_uint32] * n
        cls.lib.debit.restype = C.c_uint32

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def simulate(self, price, cluster, sizes, initial=1000, ceiling=20000):
        s = Capacity()
        self.lib.begin(C.byref(s), initial, price, cluster, ceiling)
        self.assertTrue(s.active)
        stock_budget = initial * price + 847724
        available = stock_budget
        recorded = 0
        raw = price - (price % cluster)  # independent raw allocation baseline
        for n in range(ceiling + 1):
            charged = self.lib.debit(C.byref(s), price)
            ok = available > charged
            self.lib.debited(C.byref(s), price, charged, ok)
            if not ok or n >= s.limit:
                break
            available -= charged
            actual = sizes(n, raw)
            rounded = (actual + cluster - 1) // cluster * cluster
            stock_budget -= price - raw + rounded
            self.assertGreaterEqual(stock_budget, 0, 'admitted more physical bytes than available')
            self.lib.credit(C.byref(s), raw, actual)
            self.assertLessEqual(s.limit, ceiling)
            self.assertEqual(s.limit, initial + s.credited // price)
            recorded += 1
        return recorded, stock_budget, s

    def test_no_savings_preserves_stock_allowance(self):
        n, _, s = self.simulate(7741056, 131072, lambda i, raw: raw)
        self.assertEqual((n, s.limit, s.credited), (1000, 1000, 0))

    def test_compression_extends_recording_and_keeps_reserve(self):
        n, free, s = self.simulate(7741056, 131072, lambda i, raw: raw if i == 0 else raw // 3)
        self.assertGreater(n, 2400)
        self.assertGreater(free, 0x10000000)
        self.assertGreater(s.credited_files, 0)

    def test_change_to_raw_cannot_spend_unearned_future_savings(self):
        n, free, _ = self.simulate(7741056, 131072, lambda i, raw: raw // 5 if 0 < i < 500 else raw)
        self.assertGreater(n, 1200)
        self.assertLess(n, 1500)
        self.assertGreater(free, 0x10000000)

    def test_variable_formats_and_cluster_rounding(self):
        rng = random.Random(502)
        for cluster in (512, 32768, 131072, 524288, 1048576):
            for raw in (1500000, 7597800, 36000000, 90000000):
                price = ((raw + 87040 + cluster - 1) // cluster) * cluster + 8128
                with self.subTest(cluster=cluster, raw=raw):
                    n, free, _ = self.simulate(price, cluster,
                        lambda i, r: r if i % 17 == 0 else max(1, int(r * rng.uniform(.15, .95))))
                    self.assertGreaterEqual(n, 1000)
                    self.assertGreater(free, 0)

    def test_time_ceiling(self):
        n, _, s = self.simulate(7741056, 131072, lambda i, raw: raw // 20, ceiling=1100)
        self.assertEqual((n, s.limit), (1100, 1100))

    def test_failed_reservation_does_not_consume_credit(self):
        s = Capacity()
        self.lib.begin(C.byref(s), 1000, 7741056, 131072, 180001)
        for _ in range(200): self.lib.credit(C.byref(s), 7678976, 2500000)
        old = s.pending
        charge = self.lib.debit(C.byref(s), s.price)
        self.assertLess(charge, s.price)
        self.lib.debited(C.byref(s), s.price, charge, 0)
        self.assertEqual(s.pending, old)

    def test_bad_inputs_and_equal_cluster_sizes_receive_no_credit(self):
        for cluster in (0, 1, 1000, 0x4000000):
            s = Capacity()
            self.lib.begin(C.byref(s), 100, 7741056, cluster, 180001)
            self.assertFalse(s.active)
        s = Capacity()
        self.lib.begin(C.byref(s), 100, 7741056, 131072, 180001)
        old = bytes(s)
        for raw, actual in [(2000, 1000), (2000, 0), (1000, 2000), (9999999, 1000)]:
            self.lib.credit(C.byref(s), raw, actual)
        self.assertEqual(bytes(s), old)

    def test_next_take_resets_all_credits(self):
        _, _, s = self.simulate(7741056, 131072, lambda i, raw: raw // 3)
        self.lib.begin(C.byref(s), 200, 2000000, 131072, 180001)
        self.assertEqual((s.limit, s.pending, s.credited, s.remainder), (200, 0, 0, 0))


if __name__ == '__main__': unittest.main()
