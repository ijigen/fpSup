"""Execute the built companion with Loader v4 and the published Lossless BIN.

Real: module instructions, loader claims/journal, stock estimate/price/debit
arithmetic, stock counter check. Stubbed: hardware/media facts, file I/O,
compression result and task scheduling. No camera timing/durability claim.
Run outside the macOS sandbox if Unicorn memory mapping fails with SIGILL.
"""
import hashlib
from pathlib import Path
import struct
import sys
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / 'fpSup/lossless'), str(ROOT / 'fpSup/loader-v4')]
import build_space as B
import test_v4_lossless as L
import test_v4 as T
from unicorn import arm_const as R
from unicorn.arm_const import UC_CPU_ARM_CORTEX_A15

CTX, REC, FORMAT, SETTINGS, MEDIA, WRITER, FRAME = (
    0xc359be2c, 0xc3e00000, 0xc3e01000, 0xc3e02000, 0xc3e03000, 0xc3e04000, 0xc3e05000)
RAW, PRICE, CLUSTER = 7678976, 7741056, 131072
LOSS = ROOT / 'fpSup/tools/merge-v4/inputs/v4-20261118c/Lossless_v0.3.15test.BIN'


class Camera(L.LosslessCamera):
    def __init__(self, *a, **kw):
        factory = T.Uc
        def configured(*args):
            mu = factory(*args)
            mu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
            return mu
        T.Uc = configured
        try:
            super().__init__(*a, **kw)
        finally:
            T.Uc = factory
        self.stop_at = None
        self.fps = 25.0
        self.raster = 7597800
        self.actual = RAW
        self.fail_write = False
        self.high_write = 0
        self.irq_depth = 0
        self.runtime = False
        self.partial = False
        self.native_writer = False
        self.fs_calls = []
        self.fs_free = 1
        self.fs_cluster = 103
        self.fs_fail = None
        self.mu.reg_write(R.UC_ARM_REG_FPEXC, 1 << 30)
        for at, name in [(0xc03a43b8, 'MEDIA_TABLE'), (0xc0206e98, 'SETTINGS'),
                         (0xc0207088, 'SETTINGS'), (0xc02da770, 'RASTER'),
                         (0xc02db1d8, 'FPS'), (0xc01f761c, 'CEIL'),
                         (0xc069ade0, 'WRITE')]:
            self.by_addr[at] = name
            self.mu.mem_write(at, struct.pack('<I', 0xe12fff1e))

    def _hook(self, mu, addr, size, data):
        if hasattr(self, 'trace'): self.trace.append(addr)
        if addr == self.stop_at:
            mu.emu_stop()
            return
        name = self.by_addr.get(addr)
        if name == 'IRQ_OFF':
            self.irq_depth += 1
            return self._ret(0x13)
        if name == 'IRQ_ON':
            self.irq_depth -= 1
            assert self.irq_depth >= 0
            return self._ret(0)
        if name == 'MEDIA_TABLE': return self._ret(MEDIA)
        if name == 'SETTINGS': return self._ret(SETTINGS)
        if name == 'RASTER': return self._ret(self.raster)
        if name == 'FPS':
            mu.reg_write(R.UC_ARM_REG_D0, struct.unpack('<Q', struct.pack('<d', self.fps))[0])
            return self._ret()
        if name == 'CEIL':
            import math
            v = struct.unpack('<d', struct.pack('<Q', self.r(R.UC_ARM_REG_D0)))[0]
            mu.reg_write(R.UC_ARM_REG_D0, struct.unpack('<Q', struct.pack('<d', float(math.ceil(v))))[0])
            return self._ret()
        if name == 'WRITE':
            assert self.irq_depth == 0, 'no I/O with IRQs held'
            writer = self.r(R.UC_ARM_REG_R0)
            self.put(writer + 0x14, self.actual)
            if self.native_writer:
                return  # execute the verified native writer instructions
            mu.reg_write(R.UC_ARM_REG_R1, self.high_write)
            return self._ret(0 if self.fail_write else self.actual - int(self.partial))
        if name in ('W_INIT', 'W_OPEN', 'W_QUEUE', 'W_CLOSE', 'W_DONE'):
            assert self.irq_depth == 0
            return self._ret(0 if self.fail_write and name == 'W_QUEUE' else 1)
        if name == 'FLAG_CREATE': return self._ret(17)  # scheduler is not emulated
        if name and name.startswith('FS_'):
            self.fs_calls.append((name, self.r(R.UC_ARM_REG_R1)))
            if self.fs_fail == name: return self._ret(0xfffffff9)
            if name == 'FS_FREE': self.put(self.r(R.UC_ARM_REG_R2), self.fs_free)
            if name == 'FS_ALLOC': self.put(self.r(R.UC_ARM_REG_R3), self.fs_cluster)
            return self._ret(0)
        return super()._hook(mu, addr, size, data)

    def use_native_writer(self):
        self.native_writer = True
        at = 0xc069ade0
        self.mu.mem_write(at, self.img[at - 0xc0000000:at - 0xc0000000 + 4])
        for at, name in [(0xc0365e90, 'W_INIT'), (0xc0365fb0, 'W_OPEN'),
                         (0xc0366168, 'W_QUEUE'), (0xc0366020, 'W_CLOSE'),
                         (0xc0365ed0, 'W_DONE')]:
            self.by_addr[at] = name

    def extend_directory(self, cluster=103, free=1, fail=None):
        self.fs_cluster, self.fs_free, self.fs_fail = cluster, free, fail
        self.fs_calls = []
        for at, name in [(0xc0649900, 'FS_FREE'), (0xc064b5f0, 'FS_INIT'),
                         (0xc064b610, 'FS_BEGIN'), (0xc064b858, 'FS_ALLOC'),
                         (0xc064e5d0, 'FS_ZERO'), (0xc064bb48, 'FS_LINK'),
                         (0xc0646bd0, 'FS_FLUSH')]:
            self.by_addr[at] = name
        self.put(REC + 0x1c, 100)
        self.put(REC + 0x20, 3)
        self.put(REC + 0x24, 0)
        self.put(REC + 0x2c, 0)
        return self.call(0xc06507f8, r0=CTX, r1=REC, thumb=True)[0]

    def site(self, at, stop, r0, r1=0, r2=0, sp=None):
        self.stop_at = stop
        try:
            result = self.call(at, r0=r0, r1=r1, r2=r2,
                               sp=T.T3.STACK - (0x1004 if sp is None else sp))
            assert self.r(R.UC_ARM_REG_PC) == stop, 'execution did not reach expected continuation'
            assert self.irq_depth == 0
            return result
        finally:
            self.stop_at = None

    def finish_setup(self):
        # Exact native instructions: kind becomes 1 only AFTER the estimator.
        self.mu.reg_write(R.UC_ARM_REG_R6, REC)
        self.site(0xc0379150, 0xc0379158, 0)

    def start(self, free=127812108288, kind=1, cluster=CLUSTER, finish=True):
        self.mu.mem_write(CTX, struct.pack('<QQII', free, 0, 1, 0))
        # Exact constructor instructions initialise recorder kind to 13.
        self.mu.reg_write(R.UC_ARM_REG_R4, REC)
        self.site(0xc03772f8, 0xc0377300, 0)
        self.put(FORMAT - 0xc, kind)  # frame+4; format is frame+0x10
        self.put(REC + 0x78, 0)
        self.put(SETTINGS + 0xe0, 1)
        self.mu.mem_write(MEDIA + 40, struct.pack('<10I', 0, 0, 0, 0, cluster, 0, 0, 0, 0, 0))
        self.mu.reg_write(R.UC_ARM_REG_R6, REC)
        cap, _ = self.site(0xc0378ae8, 0xc0378afc, CTX, FORMAT, 1)
        if finish: self.finish_setup()
        return cap

    def write(self, actual, raw=RAW, fail=False, high=0, sp=None):
        self.actual, self.fail_write, self.high_write = actual, fail, high
        self.put(FRAME + 4, 1)
        self.put(WRITER + 0x90, 1)
        self.put(WRITER + 0x8c, WRITER + 0xc)
        self.put(WRITER + 0x10, 0x41000000)
        self.put(WRITER + 0x14, raw)
        return self.site(0xc03a5490, 0xc03a5494, WRITER, FRAME, sp=sp)


class SpaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binary, cls.facts = B.build()
        cls.lossless = LOSS.read_bytes()
        assert hashlib.sha256(cls.lossless).hexdigest() == '280f513395fad9a86ea85bc410f17b274e847d95b335f9bc89df7f42ab4ea61b'
        cls.loader = T.B.loader_bin()[0]

    def boot(self, *, lossless=True, stale=None):
        sups = [(LOSS.name, self.lossless)] if lossless else []
        cam = Camera(*T.card(*sups, (B.NAME, self.binary), loader=self.loader), stale=stale)
        cam.boot()
        self.assertIsNone(cam.error)
        if lossless:
            self.assertIn(B.NAME, T.blocks(cam), cam.loadlog())
            cam.space = T.blocks(cam)[B.NAME]
            cam.space_state = cam.space + self.facts['state_off']
        return cam

    def test_three_sites_journaled_and_poweroff_restores_stock(self):
        c = self.boot()
        journal = {a for a, _, _ in c.journal()}
        for at in B.SITES:
            self.assertIn(at, journal)
            self.assertNotEqual(c.w(at), B.SITES[at])
        c.power_off()
        for at, stock in B.SITES.items(): self.assertEqual(c.w(at), stock)

    def test_without_lossless_it_declines_to_install(self):
        c = self.boot(lossless=False)
        self.assertNotIn(B.NAME, T.blocks(c))
        for at, stock in B.SITES.items(): self.assertEqual(c.w(at), stock)

    def test_conflicting_reservation_owner_leaves_no_partial_install(self):
        at = 0xc0374a38
        other = T.B.test_sup(T.cfg(claims=[(at, B.SITES[at], 2, T.NOP)]), 'TEST')
        c = Camera(*T.card(('A-Conflict.BIN', other), (LOSS.name, self.lossless),
                           (B.NAME, self.binary), loader=self.loader))
        c.boot()
        self.assertNotIn(B.NAME, T.blocks(c))
        self.assertEqual(c.w(at), T.NOP)
        self.assertEqual(c.w(0xc0378ae8), B.SITES[0xc0378ae8])
        # Lossless still owns its existing writer hook; it was not overwritten.
        self.assertNotEqual(c.w(0xc03a5490), B.SITES[0xc03a5490])
        c.power_off()
        for at, stock in B.SITES.items(): self.assertEqual(c.w(at), stock)

    @unittest.skipUnless((HERE / 'private/card-fixture/LOADER.BIN').exists(),
                         'optional read-only copy of Drew\'s card modules is absent')
    def test_installed_loader_and_six_modules_except_rescustom(self):
        self.installed_combination(include_rescustom=False)

    @unittest.expectedFailure  # Profiles parse, but full camera GUI/NBR state is not modeled.
    def test_complete_installed_card_configuration(self):
        fixture = HERE / 'private/card-fixture'
        if not list(fixture.glob('RESCUS/*.RCD')):
            self.skipTest('RES-Custom RCD profiles were not copied before card ejection; full configuration is unverified')
        self.installed_combination(include_rescustom=True)

    def installed_combination(self, include_rescustom, extra=()):
        fixture = HERE / 'private/card-fixture'
        sups = [(p.name, p.read_bytes()) for p in sorted(fixture.glob('*.BIN'))
                if p.name != 'LOADER.BIN' and (include_rescustom or not p.name.startswith('RES-Custom'))]
        c = Camera(*T.card(*sups, (B.NAME, self.binary), *extra,
                           loader=(fixture / 'LOADER.BIN').read_bytes()))
        c.dirs['\\fpSup\\RESCUS'] = []
        c.dirs['\\fpSup\\UI'] = []
        for folder in ('RESCUS', 'UI'):
            for p in (fixture / folder).glob('*'):
                if not p.is_file(): continue
                data = p.read_bytes()
                c.files['\\fpSup\\' + folder + '\\' + p.name] = data
                c.dirs['\\fpSup\\' + folder].append((p.name, 0x20, len(data)))
        from collections import deque
        from unicorn import UC_HOOK_MEM_WRITE
        c.trace = deque(maxlen=32)
        c.writer_changes = []
        def watch(mu, access, addr, size, value, data):
            c.writer_changes.append((hex(c.r(R.UC_ARM_REG_PC)), size, hex(value), c.opened[-1:]))
        c.mu.hook_add(UC_HOOK_MEM_WRITE, watch, begin=0xc03a5490, end=0xc03a5493)
        # Installed modules create an RTOS event flag. The basic upstream
        # fixture models tasks but not this syscall (TASK_ABI_VERIFIED.md).
        c.by_addr[0xc00169ec] = 'FLAG_CREATE'
        c.mu.mem_write(0xc00169ec, struct.pack('<I', 0xe12fff1e))
        try:
            # The installed file has a shared stage2 envelope. The basic
            # upstream fixture's bootstrap is for a bare core: feeding it
            # this envelope loops through repeated boots until its instruction
            # budget expires. Exercise the exact installed CORE at the entry
            # specified by the outer header; the card's AutoRun was not copied.
            blob = (fixture / 'LOADER.BIN').read_bytes()
            magic, sections, entry, length = struct.unpack_from('<4sIII', blob)
            self.assertEqual(magic, b'VBIN')
            self.assertGreater(sections, 0)
            self.assertLess(entry, len(blob))
            base = c._alloc(len(blob))
            c.mu.mem_write(base, blob)
            c.call(base + entry, r0=base + entry)
            self.assertEqual(c.r(R.UC_ARM_REG_PC), T.T3.DONE, 'loader core did not return')
        except Exception as e:
            raise AssertionError(f'card fixture boot: PC={c.r(R.UC_ARM_REG_PC):08x} '
                                 f'LR={c.r(R.UC_ARM_REG_LR):08x}; log={c.loadlog()}; '
                                 f'trace={[hex(x) for x in c.trace]}') from e
        self.assertIsNone(c.error)
        loaded = T.blocks(c)
        for name, _ in sups: self.assertIn(name, loaded, c.loadlog())
        self.assertIn(B.NAME, loaded, c.loadlog())
        for name, _ in extra: self.assertIn(name, loaded, c.loadlog())
        if extra:
            self.assertEqual(bytes(c.mu.mem_read(0xc38d05bc, 16)), b'\1' + bytes(15))
        c.space = loaded[B.NAME]
        c.space_state = c.space + self.facts['state_off']
        self.assertNotEqual(c.w(0xc03a5490), B.SITES[0xc03a5490], c.writer_changes)
        initial = c.start()
        self.assertNotEqual(c.w(0xc03a5490), B.SITES[0xc03a5490], 'writer hook lost during setup')
        for _ in range(100): c.write(2500000)
        self.assertGreater(c.w(REC + 0x9c), initial,
            {'state': [c.w(c.space_state + 4*i) for i in range(22)],
             'sites': {hex(at): hex(c.w(at)) for at in B.SITES},
             'bridge': [hex(c.w(c.space + self.facts['bridge_off'] + 4*i)) for i in range(10)]})
        c.power_off()
        for at, stock in B.SITES.items(): self.assertEqual(c.w(at), stock)

    def test_actual_stock_setup_matches_measured_card_counts(self):
        c = self.boot()
        for free, cap in [(127812108288, 16510), (86873604096, 11222), (63240404992, 8169),
                          (44154093568, 5703), (25481314304, 3291)]:
            self.assertEqual(c.start(free), cap)
            self.assertEqual(c.w(REC + 0x9c), cap)
            self.assertEqual(c.w(c.space_state + 16 + 4 * 4), PRICE)
            self.assertEqual(c.w(c.space_state + 16 + 3 * 4), 180001)

    def test_native_initialization_order_keeps_capacity_accounting_active(self):
        c = self.boot()
        initial = c.start(finish=False)
        self.assertEqual(c.w(REC + 0xa0), 13)
        self.assertEqual(c.w(c.space_state + 16), 1,
                         'estimator runs before recorder kind becomes CinemaDNG')
        for _ in range(100): c.write(2500000)
        self.assertEqual(c.w(REC + 0x9c), initial, 'no credits before native setup completes')
        c.finish_setup()
        for _ in range(100): c.write(2500000)
        self.assertGreater(c.w(REC + 0x9c), initial)

    def test_non_cdng_request_and_later_mode_change_receive_no_credit(self):
        c = self.boot()
        initial = c.start(kind=4)
        for _ in range(100): c.write(2500000)
        self.assertEqual(c.w(REC + 0x9c), initial)
        self.assertEqual(c.w(c.space_state + 16), 0)
        initial = c.start()
        c.put(REC + 0xa0, 9)
        for _ in range(100): c.write(2500000)
        self.assertEqual(c.w(REC + 0x9c), initial)

    def test_compressed_writes_extend_limit_and_reduce_native_reservation(self):
        c = self.boot()
        initial = c.start()
        for _ in range(100): c.write(2500000)
        self.assertGreater(c.w(REC + 0x9c), initial)
        before = struct.unpack('<Q', c.mu.mem_read(CTX, 8))[0]
        result, _ = c.site(0xc0374a38, 0xc0374a3c, CTX, PRICE)
        after = struct.unpack('<Q', c.mu.mem_read(CTX, 8))[0]
        self.assertEqual(result, 1)
        self.assertLess(before - after, PRICE)
        self.assertGreater(before - after, 0)

    def test_native_format_prices_and_fractional_time_ceiling(self):
        import math
        c = self.boot()
        for raster, fps, cluster in [(2592000, 60000/1001, 32768),
                                      (36000000, 24000/1001, 131072),
                                      (15677568, 50, 524288)]:
            with self.subTest(raster=raster, fps=fps, cluster=cluster):
                c.raster, c.fps = raster, fps
                c.start(free=10000000000, cluster=cluster)
                raw = (raster + 511) // 512 * 512 + 87040
                expected = (raw + cluster - 1) // cluster * cluster + 128 + math.ceil(192000/fps)
                self.assertEqual(c.w(c.space_state + 32), expected)
                self.assertEqual(c.w(c.space_state + 28), int(7200*fps) + 1)

    def test_complete_small_budget_take_crosses_old_limit_then_stops(self):
        c = self.boot()
        free = 100 * PRICE + 847724
        initial = c.start(free)
        self.assertEqual(initial, 100)
        physical, n = free, 0
        while n < c.w(REC + 0x9c):
            self.assertLess(n, 1000, 'unbounded allowance')
            self.assertEqual(c.site(0xc0374a38, 0xc0374a3c, CTX, PRICE)[0], 1)
            actual = RAW if n % 17 == 0 else 2500000
            physical -= PRICE - ((RAW + CLUSTER - 1) // CLUSTER * CLUSTER) + ((actual + CLUSTER - 1) // CLUSTER * CLUSTER)
            self.assertGreater(physical, 0)
            c.write(actual)
            n += 1
            c.put(REC + 0x98, n)
        self.assertGreater(n, initial)
        self.assertGreater(physical, 0x10000000)
        c.mu.reg_write(R.UC_ARM_REG_R4, REC)
        c.site(0xc037a144, 0xc037a154, 0)

    def test_raw_failed_partial_and_64bit_writes_receive_no_credit(self):
        c = self.boot()
        initial = c.start()
        for i in range(100):
            c.write(RAW)
            c.write(2500000, fail=True)
            c.write(2500000, high=1)
            c.partial = True
            c.write(2500000)
            c.partial = False
        self.assertEqual(c.w(REC + 0x9c), initial)
        self.assertEqual(c.w(c.space_state + 16 + 6 * 4), 0x10000000)

    def test_native_writer_keeps_observed_lengths_and_returns_byte_count(self):
        c = self.boot()
        initial = c.start()
        c.use_native_writer()
        for _ in range(100):
            result, _ = c.write(2500000)
            self.assertEqual((result, c.r(R.UC_ARM_REG_R1)), (2500000, 0))
        self.assertGreater(c.w(REC + 0x9c), initial)
        limit = c.w(REC + 0x9c)
        for _ in range(10): self.assertEqual(c.write(2500000, fail=True)[0], 0)
        self.assertEqual(c.w(REC + 0x9c), limit)

    def test_directory_extension_and_native_allocation_failures(self):
        c = self.boot()
        self.assertEqual(c.extend_directory(), 1)
        self.assertEqual(c.w(REC + 0x20), 4)
        self.assertEqual([x for x in c.fs_calls if x[0] == 'FS_FLUSH'],
                         [('FS_FLUSH', 2), ('FS_FLUSH', 1)])
        self.assertEqual(c.extend_directory(cluster=200), 1)
        self.assertEqual((c.w(REC + 0x20), c.w(REC + 0x24)), (3, 200))
        self.assertEqual(c.extend_directory(free=0), 0xfffffffa)
        for failure in ('FS_FREE', 'FS_BEGIN', 'FS_ALLOC', 'FS_ZERO', 'FS_LINK', 'FS_FLUSH'):
            with self.subTest(failure=failure):
                self.assertEqual(c.extend_directory(fail=failure), 0xfffffff9)
                self.assertEqual(c.w(REC + 0x20), 3)

    def test_failed_native_reservation_does_not_consume_credit(self):
        c = self.boot()
        c.start()
        for _ in range(100): c.write(2500000)
        pending = bytes(c.mu.mem_read(c.space_state + 56, 8))
        self.assertNotEqual(pending, bytes(8))
        c.mu.mem_write(CTX, bytes(8))
        self.assertEqual(c.site(0xc0374a38, 0xc0374a3c, CTX, PRICE)[0], 0)
        self.assertEqual(bytes(c.mu.mem_read(c.space_state + 56, 8)), pending)

    def test_negative_control_missing_debit_hook_is_detected(self):
        c = self.boot()
        c.start()
        for _ in range(100): c.write(2500000)
        # Deliberately break the built module in emulated RAM. The exact
        # assertion used by the positive integration test MUST reject it.
        c.put(0xc0374a38, B.SITES[0xc0374a38])
        c.mu.ctl_remove_cache(0xc0374a38, 0xc0374a3c)
        before = struct.unpack('<Q', c.mu.mem_read(CTX, 8))[0]
        c.site(0xc0374a38, 0xc0374a3c, CTX, PRICE)
        after = struct.unpack('<Q', c.mu.mem_read(CTX, 8))[0]
        with self.assertRaises(AssertionError): self.assertLess(before - after, PRICE)

    def test_stale_journal_repair_then_clean_shutdown(self):
        c = self.boot(stale={at: 0xeb0dead0 for at in B.SITES})
        c.start()
        for _ in range(100): c.write(2500000)
        c.power_off()
        for at, stock in B.SITES.items(): self.assertEqual(c.w(at), stock)

    def test_internal_stack_alignment_and_native_result_preserved(self):
        c = self.boot()
        c.start()
        for sp in (0x1000, 0x1004):
            for i in range(4, 12): c.mu.reg_write(getattr(R, f'UC_ARM_REG_R{i}'), 0xa000 + i)
            result, stack = c.write(2500000, high=0x1234, sp=sp)
            self.assertEqual((result, c.r(R.UC_ARM_REG_R1)), (2500000, 0x1234))
            self.assertEqual(stack, T.T3.STACK - sp)
            for i in range(4, 12): self.assertEqual(c.r(getattr(R, f'UC_ARM_REG_R{i}')), 0xa000 + i)

    def test_stop_and_next_take_cannot_reuse_credit(self):
        c = self.boot()
        c.start()
        for _ in range(100): c.write(2500000)
        cap = c.w(REC + 0x9c)
        c.put(REC + 0x78, 1)
        for _ in range(10): c.write(2500000)
        self.assertEqual(c.w(REC + 0x9c), cap)
        self.assertEqual(c.start(63240404992), 8169)
        self.assertEqual(bytes(c.mu.mem_read(c.space_state + 16 + 40, 16)), bytes(16))

    def test_native_counter_gate_still_stops_at_extended_limit(self):
        c = self.boot()
        initial = c.start()
        for _ in range(100): c.write(2500000)
        limit = c.w(REC + 0x9c)
        self.assertGreater(limit, initial)
        c.mu.reg_write(R.UC_ARM_REG_R4, REC)
        c.put(REC + 0x98, initial)
        c.site(0xc037a144, 0xc037a1c8, 0)
        c.put(REC + 0x98, limit)
        c.site(0xc037a144, 0xc037a154, 0)


class RecLogTests(unittest.TestCase):
    """Real native log-on/copy/end-dispatch; file formatting and I/O stubbed."""
    @classmethod
    def setUpClass(cls):
        import build_reclog
        cls.rb = build_reclog
        cls.binary, cls.facts = build_reclog.build()
        cls.loader = T.B.loader_bin()[0]

    def camera(self, installed=False):
        loader = ((HERE / 'private/card-fixture/LOADER.BIN').read_bytes()
                  if installed else self.loader)
        c = Camera(*T.card((self.rb.NAME, self.binary), loader=loader))
        c.mu.mem_write(0xc3757f08, bytes(16))
        c.mu.mem_write(0xc38d05bc, bytes(16))
        return c, loader

    def enabled(self, c):
        self.assertEqual(bytes(c.mu.mem_read(0xc3757f08, 16)), b'\1' + bytes(15))
        self.assertEqual(bytes(c.mu.mem_read(0xc38d05bc, 16)), b'\1' + bytes(15))

    def end_record(self, c):
        from unicorn import UC_HOOK_CODE
        seen = []
        # Native status formatting and actual file I/O are separate from the
        # switch being tested. Keep C06B03A0 and its C06B05C8 wrapper REAL.
        stubs = (0xc06afdd0, 0xc06b00b0, 0xc06b0298, 0xc06b0480)
        def hook(mu, addr, size, data):
            if addr in stubs:
                seen.append(addr)
                c._ret(0)
        h = c.mu.hook_add(UC_HOOK_CODE, hook)
        try:
            c.call(0xc06b03a0, sp=T.T3.STACK - 0x1000)
            self.assertEqual(c.r(R.UC_ARM_REG_PC), T.T3.DONE)
        finally:
            c.mu.hook_del(h)
        return seen

    def test_native_enable_and_post_record_file_dispatch(self):
        c, _ = self.camera()
        self.assertNotIn(0xc06b0298, self.end_record(c))
        c.boot()
        self.assertEqual(c.r(R.UC_ARM_REG_PC), T.T3.DONE)
        self.assertIn(self.rb.NAME, T.blocks(c), c.loadlog())
        self.enabled(c)
        self.assertEqual(c.journal(), [])  # no code patches to restore
        for _ in range(2):
            seen = self.end_record(c)
            self.assertEqual(seen.count(0xc06b0298), 1)
            self.assertNotIn(0xc06b0480, seen)
        c.power_off()
        self.assertIsNone(c.error)

    def test_installed_loader_core_and_repeat_entry_abi(self):
        c, loader = self.camera(installed=True)
        entry = struct.unpack_from('<I', loader, 8)[0]
        base = c._alloc(len(loader))
        c.mu.mem_write(base, loader)
        c.call(base + entry, r0=base + entry)
        self.assertEqual(c.r(R.UC_ARM_REG_PC), T.T3.DONE)
        self.enabled(c)
        block = T.blocks(c)[self.rb.NAME]
        for delta in (0x1000, 0x1004):
            for i in range(4, 12):
                c.mu.reg_write(getattr(R, f'UC_ARM_REG_R{i}'), 0xa000 + i)
            result, sp = c.call(block + 48, sp=T.T3.STACK - delta)
            self.assertEqual((result, sp), (0, T.T3.STACK - delta))
            self.assertEqual(c.r(R.UC_ARM_REG_PC), T.T3.DONE)
            for i in range(4, 12):
                self.assertEqual(c.r(getattr(R, f'UC_ARM_REG_R{i}')), 0xa000 + i)
            self.enabled(c)

    def test_existing_streaming_callbacks_decline_without_change(self):
        for offset in (8, 12):
            c, _ = self.camera()
            c.put(0xc3757f08 + offset, 0x12345678)
            before = bytes(c.mu.mem_read(0xc3757f08, 16))
            c.boot()
            self.assertNotIn(self.rb.NAME, T.blocks(c))
            self.assertEqual(bytes(c.mu.mem_read(0xc3757f08, 16)), before)
            self.assertEqual(bytes(c.mu.mem_read(0xc38d05bc, 16)), bytes(16))

    def test_wrong_native_entry_declines(self):
        c, _ = self.camera()
        c.put(0xc04073c8, T.NOP)
        c.boot()
        self.assertNotIn(self.rb.NAME, T.blocks(c))
        self.assertEqual(c.w(0xc3757f08), 0)

    def test_existing_spacefix_lossless_and_six_module_configuration(self):
        s = SpaceTests()
        s.binary, s.facts = B.build()
        s.installed_combination(False, extra=((self.rb.NAME, self.binary),))

    def test_negative_control_native_enable_zero_is_detected(self):
        c, _ = self.camera()
        # Break the native `mov r0,#1` on purpose: same test oracle must fail.
        c.put(0xc04073e0, 0xe3a00000)
        c.boot()
        with self.assertRaises(AssertionError): self.enabled(c)
        self.assertNotIn(0xc06b0298, self.end_record(c))


if __name__ == '__main__': unittest.main()
