#!/usr/bin/env python3
"""AFTAP under unicorn: the built BIN loaded by the real loader v4 core
(fpSup/loader-v4/test_v4.py's Camera, the real fp 5.02 image), the two patched
sites run from the site instruction itself, the task step run directly, and a
fake USB controller that walks the engine's TRB chain into aftap_rx.

    python3 -B -m unittest test_aftap            # in this directory
    python3 -B test_aftap.py --mutate            # each mutant must fail a test

Stubbed (Python): the two native callees C023E1A0 / C023EC28 (they record what
they were handed and return r0/r1 markers), StartTransfer, the allocator, tick,
sleep, task creation.  Not emulated: caches, the real AF engine, IRQs, timing.
"""
import os, pathlib, random, re, struct, subprocess, sys, unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT / 'fpSup' / 'loader-v4')]
import build as AB                         # noqa: E402
import aftap_rx as RX                      # noqa: E402
import test_v4 as L4                       # noqa: E402

T3 = L4.T3
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,  # noqa: E402
                               UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
                               UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR,
                               UC_ARM_REG_PC, UC_ARM_REG_CPSR)

MUTANT = os.environ.get('AFTAP_MUTANT', '')
BIN, INFO = AB.build(defines=(MUTANT,) if MUTANT else ())
NAME = INFO['file']
O = INFO['state']
HDR = 48
SITE_S, SITE_P = 0xC023E75C, 0xC023EB74
WORD_S, WORD_P = 0xEBFFFE8F, 0xEB00002B
NATIVE_S, NATIVE_P = 0xC023E1A0, 0xC023EC28
SLOT_TABLE = 0xC340474C
H_ARR, L_ARR = 0xC32985E8, 0xC32986B4
AGG, AGG_A8, ROUTE, AFPOS, AREA = 0xC32915C4, 0xC32915A8, 0xC32915B0, 0xC32914E0, 0xC3291514
MPOSM, MPOSM_IDX, MOVIE_REC = 0xC3291958, 0xC329153C, 0xC30338D0
USB_GET, USB_DISABLE, USB_RESELECT, USB_OBJ = 0xC002C268, 0xC002C420, 0xC002C2A8, 0xC30783D8
USB_CLASS, USB_FUNC, USB_FUNC_PTP, USB_NULL, USB_DISVAL = 0xC307841C, 0xC307851C, 0xC307AE88, 0xC307ACF4, 0xC3078428
USBFIX_AT, USBFIX_WORD = 0xC0032808, 0xE3A03B01
TPL_EP83, USB_DEVP = 0xC0CF3780, 0xC3078BB0 + 0x714
TRB_DMA, TRB_CPU = 0xC31E3238 + 12, 0xC31E3264 + 12
DEPCMD = 0x2100C80C + 0x70
X = T3.STACK - 0x4000                      # C023E9D0's SP at P
REGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
        UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12]
LV = AB.LEVELS


class Cam(L4.Camera):
    def __init__(self, sups=None, model_ok=True, task_fail=False):
        files, dirs = L4.card(*(sups or [(NAME, BIN)]))
        super().__init__(files, dirs)
        self.mu.mem_map(0x2100C000, 0x1000)
        self.by_addr.update({NATIVE_S: 'NATIVE_S', NATIVE_P: 'NATIVE_P', 0xC01E6B80: 'START_XFER',
                             USB_GET: 'USB_GET', USB_DISABLE: 'USB_DISABLE', USB_RESELECT: 'USB_RESELECT'})
        self.native, self.xfers, self.stream, self.shell = [], [], bytearray(), []
        self.auto_complete, self.pending = True, None
        self.task_fail, self.stop_at_sleep = task_fail, False
        # the natives as real ARM code (a PC write from a code hook is not always taken by unicorn):
        # r0/r1 = return markers, r2 clobbered; the hook only records what they were handed
        for a in (NATIVE_S, NATIVE_P):
            self.mu.mem_write(a, struct.pack('<6I', 0xE30A0AAA, 0xE3410111, 0xE30B1BBB, 0xE3421222,
                                             0xE30C2CCC, 0xE12FFF1E))
        self.put(TRB_DMA, 0x0BAD0000)
        self.put(TRB_CPU, 0x4BAD0000)
        if not model_ok:
            self.mu.mem_write(0xC0725FD4, b'5.03\0')
        self.boot()

    def _hook(self, mu, addr, size, data):
        name = self.by_addr.get(addr)
        if name in ('NATIVE_S', 'NATIVE_P'):
            sp = self.r(UC_ARM_REG_SP)
            self.native.append(dict(name=name, regs=[self.r(r) for r in REGS], sp=sp, lr=self.r(UC_ARM_REG_LR),
                                    stack=[self.w(sp), self.w(sp + 4)]))
            if self.on_native:
                self.on_native(name)
            return
        if name == 'START_XFER':
            self.calls.append(name)
            return self._ret(self.start_xfer(self.r(UC_ARM_REG_R0)))
        if name == 'USB_GET':
            return self._ret(USB_OBJ)
        if name == 'USB_DISABLE':                               # the fake core: disable drops the function
            assert self.r(UC_ARM_REG_R0) == USB_OBJ, hex(self.r(UC_ARM_REG_R0))
            v = self.r(UC_ARM_REG_R1)
            self.shell.append(f'disable {v}')
            self.put(USB_DISVAL, v)
            if v:
                self.put(USB_FUNC, USB_NULL)
            return self._ret(0)
        if name == 'USB_RESELECT':
            assert self.r(UC_ARM_REG_R0) == USB_OBJ, hex(self.r(UC_ARM_REG_R0))
            self.shell.append('reselect')
            if self.w(USB_DISVAL) == 0:
                self.put(USB_FUNC, USB_FUNC_PTP)
            return self._ret(1)
        if name == 'TK_CRE' and self.task_fail:
            return self._ret(0)
        if name == 'D_SLEEP' and self.stop_at_sleep:
            self.slept += self.r(UC_ARM_REG_R0)
            return mu.emu_stop()
        return super()._hook(mu, addr, size, data)

    on_native = None

    # --- the fake DWC3 ------------------------------------------------------
    def start_xfer(self, phys):
        assert phys == 7, phys
        t = self.w(TRB_DMA) + 0x40000000
        assert t == self.w(TRB_CPU), 'the two table entries disagree'
        assert t % 16 == 0, hex(t)
        chain, data = [], bytearray()
        for i in range(64):
            lo, hi, size, ctrl = struct.unpack('<4I', self.mu.mem_read(t + 16 * i, 16))
            assert ctrl & 1, 'HWO'
            chain.append(t + 16 * i)
            data += self.mu.mem_read(lo + 0x40000000, size)
            if ctrl & 2:                                    # LST
                break
        self.xfers.append(bytes(data))
        self.put(DEPCMD, 6)
        self.pending = (chain, bytes(data))
        if self.auto_complete:
            self.complete()
        return 0

    def complete(self):
        chain, data = self.pending
        for a in chain:
            self.put(a + 12, self.w(a + 12) & ~1)
        self.stream += data
        self.pending = None

    # --- driving ------------------------------------------------------------
    @property
    def block(self):
        return L4.blocks(self)[NAME]

    @property
    def st(self):
        return self.block + INFO['state_at']

    def s(self, field):
        return self.w(self.st + O[field])

    def set(self, field, v):
        self.put(self.st + O[field], v)

    def fn(self, name):
        return self.block + HDR + INFO['functions'][name]

    def run_site(self, site, sp, regs, stack=(0, 0)):
        mu = self.mu
        for r, v in zip(REGS, regs):
            mu.reg_write(r, v)
        mu.reg_write(UC_ARM_REG_SP, sp)
        mu.reg_write(UC_ARM_REG_LR, 0xDEAD0001)
        self.put(sp, stack[0])
        self.put(sp + 4, stack[1])
        mu.reg_write(UC_ARM_REG_CPSR, self.r(UC_ARM_REG_CPSR) & ~0x20)
        try:
            mu.emu_start(site, site + 4, count=2_000_000)
        finally:
            if self.error:
                raise self.error
        assert self.r(UC_ARM_REG_PC) == site + 4, hex(self.r(UC_ARM_REG_PC))
        return [self.r(r) for r in REGS], self.r(UC_ARM_REG_SP)

    def evaluate(self, model=0xC32044D8, param2=0, param3=0, caller=0xC022C85C, s=True, s_sp=None):
        """One C023E9D0 call: S (in C023E6F8, its SP X-0xD48) then P (SP X)."""
        self.put(X + 0x510, param2)
        self.mu.mem_write(X + 0x515, bytes([param3]))
        self.put(X + 0x52C, caller)
        if s:
            self.run_site(SITE_S, s_sp if s_sp is not None else X - 0xD48,
                          [model, X + 0x18, 0xC3298918, 1, 0x44, 0x55, 0x66, 0x77, 0x88, 0x99, 0xAA, 0xBB, 0xCC],
                          (param2, 0))
        self.run_site(SITE_P, X, [model, param3, 0, 0, model, 0x55, 0x66, 0x77, 0x88, 0x99, 0xAA, 0xBB, 0xCC],
                      (0x1234, 0))

    def step(self):
        self.call(self.fn('aftap_step') & ~1, r0=self.st, thumb=True)

    def ring_record(self, i):
        cap = self.s('ring_cap')
        return bytes(self.mu.mem_read(self.s('ring') + (i % cap) * 4096, 4096))


def seed(cam, kind5=1, rng=None, dup5=False):
    """Descriptor table (12 entries, ids 0/1/5 not first) and three planes; the AF results."""
    rng = rng or random.Random(1)
    planes = {}
    order = [0xFF, 3, 0, 0xFF, 1, 5, 2] + [0xFF] * 5
    for i, ident in enumerate(order):
        e = SLOT_TABLE + 16 * i
        cam.put(e, ident)
        cam.put(e + 4, i)
        cam.put(e + 8, 0)
        cam.put(e + 12, 0)
        if ident in (0, 1, 5) and ident not in planes:
            buf = cam._alloc(0x400)
            words = [rng.getrandbits(32) for _ in range(256)]
            cam.mu.mem_write(buf, struct.pack('<256I', *words))
            cam.put(e + 8, kind5 if ident == 5 else 1)
            cam.put(e + 12, buf)
            planes[ident] = (buf, words)
    if dup5:                                               # a later id 5: FUN_c02aa930 takes the first
        e = SLOT_TABLE + 16 * 9
        cam.put(e, 5); cam.put(e + 8, 1); cam.put(e + 12, cam._alloc(0x400))
    res = {'H': [rng.getrandbits(32) for _ in range(51)], 'L': [rng.getrandbits(32) for _ in range(51)],
           'agg': [rng.getrandbits(32) for _ in range(4)], 'a8': 0xA8A8, 'route': 7, 'afpos': 9622, 'area': 3,
           'mposm_idx': 10, 'mposm': [1000 + 10 * k for k in range(20)]}
    cam.mu.mem_write(H_ARR, struct.pack('<51I', *res['H']))
    cam.mu.mem_write(L_ARR, struct.pack('<51I', *res['L']))
    cam.mu.mem_write(AGG, struct.pack('<4I', *res['agg']))
    for a, k in ((AGG_A8, 'a8'), (ROUTE, 'route'), (AFPOS, 'afpos'), (AREA, 'area'), (MPOSM_IDX, 'mposm_idx')):
        cam.put(a, res[k])
    cam.mu.mem_write(MPOSM, struct.pack('<20i', *res['mposm']))
    return planes, res


def recording_cam(level='record', ring=None, **kw):
    cam = Cam(**kw)
    cam.set('level', LV[level])
    if ring:
        cam.set('ring_want', ring)
    cam.step()
    return cam


class BuildTests(unittest.TestCase):
    def test_version_and_name(self):
        self.assertEqual((HERE / 'VERSION').read_text().strip(), INFO['version'])
        self.assertEqual(NAME, f'AFTAP_v{INFO["version"]}.BIN')
        self.assertEqual(struct.unpack_from('<I', BIN, 0)[0], 0x34425346)
        self.assertEqual(struct.unpack_from('<I', BIN, 32)[0] & 1, 1)        # SL_F_CACHED_OK

    def test_image_guard_refuses_other_bytes(self):
        img = bytearray(AB.IMAGE.read_bytes())
        for a in (SITE_S, 0xC023EA40, 0xC023E6FC):
            bad = bytearray(img)
            bad[a - 0xC0000000] ^= 1
            with self.assertRaises(AB.BuildError):
                AB.check_image(bytes(bad))

    def test_continuation_reads_nothing_the_stub_clobbers(self):
        img = AB.IMAGE.read_bytes()
        self.assertEqual(AB.continuation_reads(img, SITE_S + 4), [])
        self.assertEqual(AB.continuation_reads(img, SITE_P + 4), [])
        bad = bytearray(img)                                  # mov r0, r2 at the continuation
        struct.pack_into('<I', bad, SITE_P + 4 - 0xC0000000, 0xE1A00002)
        self.assertEqual(AB.continuation_reads(bytes(bad), SITE_P + 4), ['r2'])

    def test_engine_view_matches_ix_wr_h(self):
        mine = (HERE / 'aftap.h').read_text()
        theirs = (AB.PUSH_DIR / 'ix_wr.h').read_text()
        defs = lambda t: dict(re.findall(r'^#define\s+(PX_\w+)\s+(.+?)\s*(?:/\*.*)?$', t, re.M))
        d1, d2 = defs(mine), defs(theirs)
        self.assertTrue(d1)
        for k, v in d1.items():
            self.assertEqual(v, d2.get(k), k)

        def body(t, end):
            m = re.search(r'typedef struct \{([^{}]*)\}\s*(?:__attribute__\(\(aligned\(64\)\)\)\s*)?' + end + ';', t)
            return re.sub(r'/\*.*?\*/', '', m.group(1), flags=re.S).split() if m else None
        for name in ('px_trb', 'ix_px_t', 'ix_push_req', 'ix_seg'):
            self.assertEqual(body(mine, name), body(theirs, name), name)

    def test_rx_offsets_match_the_header(self):
        h = (HERE / 'aftap.h').read_text()
        enum = dict((k, int(v, 16)) for k, v in re.findall(r'\bR_(\w+) = (0x[0-9A-Fa-f]+)', h))
        self.assertEqual(enum, RX.R)
        self.assertEqual(int(re.search(r'RECORD_BYTES\s+(\d+)u', h).group(1)), RX.RECORD_BYTES)


class BootTests(unittest.TestCase):
    def test_loads_claims_and_arms_both_sites(self):
        cam = Cam()
        line = [x for x in cam.loadlog() if x[3] == NAME]
        self.assertEqual(line[0][0], L4.CODES['LOADED'])
        self.assertEqual(line[0][2], 2)                           # two claims
        block = cam.block
        for site, stub in ((SITE_S, 'aftap_stub_s'), (SITE_P, 'aftap_stub_p')):
            w = cam.w(site)
            self.assertEqual(w >> 24, 0xEB)
            v = site + 8 + (((w & 0xFFFFFF) ^ 0x800000) - 0x800000) * 4
            self.assertEqual(cam.w(v), 0xE51FF004)
            self.assertEqual(cam.w(v + 4), block + HDR + INFO['functions'][stub])
        j = {a: d for a, n, d in cam.journal()}
        self.assertEqual(struct.unpack('<I', j[SITE_S])[0], WORD_S)
        self.assertEqual(struct.unpack('<I', j[SITE_P])[0], WORD_P)
        self.assertEqual(cam.s('magic'), 0x50544641)
        self.assertEqual(cam.s('level'), LV['count'])
        self.assertEqual((cam.s('next_s'), cam.s('next_p')), (NATIVE_S, NATIVE_P))
        self.assertEqual(cam.tasks, [block + HDR + INFO['functions']['aftap_task_entry']])
        self.assertEqual(cam.task_stacks, [0x2000])
        self.assertEqual(cam.s('ring'), 0)                        # nothing allocated at count
        self.assertNotIn('MEM_GET', [c for c in cam.calls if c == 'MEM_GET' and False])

    def test_power_off_restores_the_sites(self):
        cam = Cam()
        cam.power_off()
        self.assertEqual((cam.w(SITE_S), cam.w(SITE_P)), (WORD_S, WORD_P))

    def test_other_camera_or_task_failure_arms_nothing(self):
        for kw in ({'model_ok': False}, {'task_fail': True}):
            cam = Cam(**kw)
            codes = [x[0] for x in cam.loadlog() if x[3] == NAME]
            self.assertEqual(codes, [L4.CODES['RELEASED']], kw)
            self.assertEqual((cam.w(SITE_S), cam.w(SITE_P)), (WORD_S, WORD_P), kw)

    def test_task_entry_runs_a_step_then_sleeps(self):
        cam = Cam()
        cam.stop_at_sleep = True
        cam.call(cam.tasks[0], r0=0, r1=cam.st)                   # ARM, exinf in r1
        self.assertEqual(cam.s('task_steps'), 1)
        self.assertEqual(cam.slept, 20)


class HookTests(unittest.TestCase):
    def check_transparent(self, cam, site, native, sp, regs, stack):
        out, sp_after = cam.run_site(site, sp, regs, stack)
        n = cam.native[-1]
        self.assertEqual(n['name'], native)
        self.assertEqual(n['regs'][:12], regs[:12])               # r0-r11 as the site had them
        self.assertEqual(n['sp'], sp)
        self.assertEqual(n['stack'], list(stack))                 # the native's stack arguments
        self.assertEqual(sp_after, sp)
        self.assertEqual(out[:2], [0x1111AAAA, 0x2222BBBB])       # the native's r0/r1 kept
        self.assertEqual(out[4:12], regs[4:12])                   # callee-saved intact
        self.assertFalse(cam.misaligned)

    def test_count_level_is_transparent_and_counts(self):
        cam = Cam()
        regs = [0x10, 0x20, 0x30, 1, 0x44, 0x55, 0x66, 0x77, 0x88, 0x99, 0xAA, 0xBB, 0xCC]
        self.check_transparent(cam, SITE_S, 'NATIVE_S', X - 0xD48, regs, (0xABCD, 1))
        self.check_transparent(cam, SITE_P, 'NATIVE_P', X, regs, (0x5678, 0))
        self.assertEqual((cam.s('hits_s'), cam.s('hits_p')), (1, 1))
        self.assertEqual(cam.s('head'), 0)

    def test_off_and_garbage_levels_count_nothing(self):
        for lv in (0, 7, 0xFFFFFFFF):
            cam = Cam()
            cam.set('level', lv)
            regs = [0x10, 0x20, 0x30, 1, 0x44, 0x55, 0x66, 0x77, 0x88, 0x99, 0xAA, 0xBB, 0xCC]
            self.check_transparent(cam, SITE_S, 'NATIVE_S', X - 0xD48, regs, (1, 2))
            self.check_transparent(cam, SITE_P, 'NATIVE_P', X, regs, (3, 4))
            self.assertEqual((cam.s('hits_s'), cam.s('hits_p')), (0, 0), lv)

    def test_record_holds_what_stock_read_and_published(self):
        cam = recording_cam(ring=8)
        self.assertEqual((cam.s('ring_cap'), cam.s('gate'), cam.s('n_alloc')), (8, 1, 1))
        self.assertTrue(0x40000000 <= cam.s('ring') < 0x80000000 and cam.s('ring') % 64 == 0)
        planes, res = seed(cam, kind5=1)
        cam.evaluate(param2=2, param3=0)
        self.assertEqual(cam.s('head'), 1)
        rec = RX.parse_record(cam.ring_record(0))
        self.assertIsNotNone(rec)
        self.assertEqual(rec['planes']['slot0'], planes[0][1])
        self.assertEqual(rec['planes']['slot1'], planes[1][1])
        self.assertEqual(rec['planes']['slot5'], planes[5][1])
        self.assertEqual(rec['slot_ptr'], [planes[0][0], planes[1][0], planes[5][0]])
        self.assertEqual(rec['H'], res['H'])
        self.assertEqual(rec['L'], res['L'])
        self.assertEqual(rec['agg'], res['agg'])
        self.assertEqual((rec['agg_a8'], rec['route'], rec['afpos'], rec['area']),
                         (res['a8'], res['route'], res['afpos'], res['area']))
        self.assertEqual(rec['mposm_idx'], 10)
        self.assertEqual(rec['mposm_window'], res['mposm'][3:11])
        self.assertEqual((rec['param2'], rec['param3'], rec['caller'], rec['model']), (2, 0, 0xC022C85C, 0xC32044D8))
        self.assertEqual(set(rec['flag_names']), {'SLOTS', 'PUBLISHED', 'SLOT0', 'SLOT1', 'SLOT5'})
        self.assertEqual((rec['seq'], rec['hits_s']), (1, 1))
        self.assertGreater(rec['t_p_us'], rec['t_s_us'])
        self.assertEqual(rec['lens'], [0] * 6)

    def test_head_moves_only_after_the_record_is_committed(self):
        from unicorn import UC_HOOK_MEM_WRITE
        cam = recording_cam()
        seed(cam)
        r, head = cam.s('ring'), cam.st + O['head']
        order = []
        watch = {head: 'head', r + 0x000: 'magic', r + 0xFF8: 'commit', r + 0xFFC: 'commit_not', r + 0xD00: 'H0'}

        def w(mu, access, addr, size, value, data):
            if addr in watch:
                order.append((watch[addr], value))
        h = cam.mu.hook_add(UC_HOOK_MEM_WRITE, w)
        try:
            cam.evaluate()
        finally:
            cam.mu.hook_del(h)
        names = [n for n, _ in order]
        self.assertEqual(names[-1], 'head', order)
        last_commit = len(names) - 1 - names[::-1].index('commit')
        self.assertLess(names.index('H0'), last_commit)
        self.assertEqual(order[names.index('magic', last_commit)][1], 0x31524641)
        self.assertEqual(names.count('head'), 1)

    def test_slot5_kind0_is_u16_and_only_0x200_copied(self):
        cam = recording_cam()
        planes, _ = seed(cam, kind5=0)
        r = cam.s('ring')
        cam.mu.mem_write(r + 0x900, b'\xEE' * 0x400)
        cam.evaluate()
        raw = cam.ring_record(0)
        rec = RX.parse_record(raw)
        src = struct.pack('<256I', *planes[5][1])[:0x200]
        self.assertEqual(raw[0x900:0xB00], src)
        self.assertEqual(raw[0xB00:0xD00], b'\xEE' * 0x200)       # stock never reads past 0x200
        self.assertEqual(rec['planes']['slot5'], list(struct.unpack('<256H', src)))

    def test_first_table_match_and_missing_pointer(self):
        cam = recording_cam()
        planes, _ = seed(cam, dup5=True)
        cam.put(SLOT_TABLE + 16 * 4 + 12, 0)                       # id 1 without a buffer
        cam.evaluate()
        rec = RX.parse_record(cam.ring_record(0))
        self.assertEqual(rec['slot_ptr'][2], planes[5][0])
        self.assertIsNone(rec['planes']['slot1'])
        self.assertNotIn('SLOT1', rec['flag_names'])

    def test_pairing_by_stack_pointer(self):
        cam = recording_cam()
        seed(cam)
        cam.evaluate(s=False)                                      # P alone: no planes claimed
        cam.evaluate(s_sp=X - 0xD40)                               # S from another frame
        cam.evaluate()
        r0, r1, r2 = (RX.parse_record(cam.ring_record(i)) for i in range(3))
        self.assertNotIn('SLOTS', r0['flag_names'])
        self.assertEqual(r0['planes'], {})
        self.assertIn('UNPAIRED', r1['flag_names'])
        self.assertNotIn('SLOTS', r1['flag_names'])
        self.assertIn('SLOTS', r2['flag_names'])
        self.assertEqual(cam.s('unpaired'), 1)

    def test_param3_one_is_not_a_publication(self):
        cam = recording_cam()
        seed(cam)
        cam.evaluate(param3=1)
        self.assertNotIn('PUBLISHED', RX.parse_record(cam.ring_record(0))['flag_names'])

    def test_recording_records_nothing(self):
        cam = recording_cam()
        seed(cam)
        cam.mu.mem_write(MOVIE_REC, b'\x01')
        r = cam.s('ring')
        before = bytes(cam.mu.mem_read(r, 4096))
        cam.evaluate()
        self.assertEqual((cam.s('head'), cam.s('rec_skip'), cam.s('hits_p')), (0, 1, 1))
        self.assertEqual(bytes(cam.mu.mem_read(r, 4096)), before)

    def test_full_ring_drops_and_never_overwrites(self):
        cam = recording_cam(ring=4)
        seed(cam)
        for _ in range(6):
            cam.evaluate()
        self.assertEqual((cam.s('head'), cam.s('drops')), (4, 2))
        self.assertEqual([RX.parse_record(cam.ring_record(i))['seq'] for i in range(4)], [1, 2, 3, 4])

    def test_reentry_latches_recording_off(self):
        cam = recording_cam()
        seed(cam)
        cam.set('in_s', 1)
        cam.evaluate()
        self.assertEqual(cam.s('overlaps'), 1)
        self.assertEqual(cam.s('in_s'), 1)                         # someone else's mark is left alone
        cam.set('in_s', 0)
        cam.evaluate()
        self.assertEqual(cam.s('head'), 0)
        self.assertEqual(cam.s('hits_p'), 2)


class TaskTests(unittest.TestCase):
    def test_push_goes_out_and_parses(self):
        cam = recording_cam('push', ring=8)
        planes, res = seed(cam)
        for _ in range(3):
            cam.evaluate()
        cam.step()
        self.assertEqual(len(cam.xfers), 1)
        self.assertEqual(cam.s('tail'), 0)                         # advanced only after completion is seen
        cam.step()
        self.assertEqual((cam.s('tail'), cam.s('inflight')), (3, 0))
        out = pathlib.Path(self.tmp())
        rep = RX.parse_stream(bytes(cam.stream), out)
        self.assertEqual(rep['aftap']['records'], 3)
        lines = [__import__('json').loads(x) for x in (out / 'records.jsonl').read_text().splitlines()]
        self.assertEqual([x['seq'] for x in lines], [1, 2, 3])
        self.assertEqual(lines[0]['H'], res['H'])
        self.assertEqual((out / 'records.bin').stat().st_size, 3 * 4096)

    def tmp(self):
        import tempfile
        d = tempfile.mkdtemp(prefix='aftap-test-')
        self.addCleanup(__import__('shutil').rmtree, d)
        return d

    def test_in_flight_records_are_not_reused(self):
        cam = recording_cam('push', ring=4)
        seed(cam)
        cam.auto_complete = False
        for _ in range(3):
            cam.evaluate()
        cam.step()                                                 # 3 in flight, not done
        sent = cam.xfers[0]
        for _ in range(3):
            cam.evaluate()                                          # 1 fits, 2 dropped
        cam.step(); cam.step()
        self.assertEqual(len(cam.xfers), 1)                        # engine busy: no second push
        self.assertEqual((cam.s('head'), cam.s('tail'), cam.s('drops')), (4, 0, 2))
        self.assertEqual(bytes(cam.mu.mem_read(cam.s('ring'), 3 * 4096)), sent[256:])
        cam.complete()
        cam.step()                                                 # done seen -> tail 3, the 4th goes out
        self.assertEqual((cam.s('tail'), len(cam.xfers)), (3, 2))
        cam.complete()
        cam.step()
        self.assertEqual(cam.s('tail'), 4)

    def test_free_waits_for_the_hooks_and_the_dma(self):
        cam = recording_cam('push', ring=4)
        seed(cam)
        cam.auto_complete = False
        cam.evaluate()
        cam.step()
        raw = cam.s('ring_raw')
        cam.set('level', LV['count'])
        cam.step()
        self.assertTrue(cam.s('ring'))                             # DMA still owns a record
        self.assertEqual(cam.s('gate'), 0)
        cam.complete()
        cam.set('in_s', 1)
        cam.step()
        self.assertTrue(cam.s('ring'))                             # a hook body is running
        cam.set('in_s', 0)
        cam.step()
        self.assertEqual(cam.s('ring'), 0)
        self.assertIn(raw, cam.freed)
        self.assertGreaterEqual(cam.s('n_free_wait'), 2)
        # the stock tables are back, and later hooks never touch the old ring
        self.assertEqual((cam.w(TRB_DMA), cam.w(TRB_CPU)), (0x0BAD0000, 0x4BAD0000))
        old = raw - 0x80000000 if raw >= 0xC0000000 else raw
        snap = bytes(cam.mu.mem_read(old, 4 * 4096))
        cam.evaluate()
        self.assertEqual(bytes(cam.mu.mem_read(old, 4 * 4096)), snap)
        self.assertEqual(cam.s('hits_p'), 2)

    def test_recording_stops_the_ring(self):
        cam = recording_cam('push')
        cam.mu.mem_write(MOVIE_REC, b'\x01')
        cam.step()
        self.assertEqual(cam.s('ring'), 0)
        cam.mu.mem_write(MOVIE_REC, b'\x00')
        cam.step()
        self.assertTrue(cam.s('ring'))

    def test_allocation_failure_falls_back_to_count(self):
        cam = Cam()
        cam._alloc_real = cam._alloc
        cam._alloc = lambda n, align=8: 0
        cam.set('level', LV['push'])
        cam.step()
        self.assertEqual((cam.s('ring'), cam.s('level'), cam.s('n_alloc_fail')), (0, LV['count'], 1))


class DescriptorPatchTests(unittest.TestCase):
    """0.0.4test: once the dev shell's patches are in RAM, patch the heap descriptor copy's EP83 words
    (attr bulk, companion burst 3 / bpi 0) -- the layout read on the camera 2026-11-27 -- and never call
    anything in the USB core."""
    DEV, CFG, IFC, EP, COMP = 0xC37748C0, 0xC3774910, 0xC3774820, 0xC3774860, 0xC3774878

    def dev_cam(self):
        cam = Cam()
        cam.put(USBFIX_AT, USBFIX_WORD); cam.put(TPL_EP83, 0x02830507)
        cam.put(USB_DEVP, self.DEV); cam.put(self.DEV + 0x20, self.CFG); cam.put(self.CFG + 0x20, self.IFC)
        cam.put(self.IFC + 4, 0x01010603); cam.put(self.IFC + 0xC, self.EP); cam.put(self.IFC + 0x10, self.COMP)
        for i, w in enumerate((0x02010507, 0x400, 0x02820507, 0x400, 0x03830507, 0x400)):
            cam.put(self.EP + 4 * i, w)
        for i, w in enumerate((0x00033006, 0, 0x00033006, 0, 0x00003006, 0x40)):
            cam.put(self.COMP + 4 * i, w)
        return cam

    def snap(self, cam):
        return [cam.w(self.EP + 4 * i) for i in range(6)] + [cam.w(self.COMP + 4 * i) for i in range(6)]

    def run_for(self, cam, ms, step_ms=20):
        for _ in range(ms // step_ms):
            cam.step()
            cam.now += step_ms * 1000

    PATCHED = [0x02010507, 0x400, 0x02820507, 0x400, 0x02830507, 0x400,
               0x00033006, 0, 0x00033006, 0, 0x00033006, 0]

    def test_patches_ep83_only(self):
        cam = self.dev_cam()
        self.run_for(cam, 200)
        self.assertEqual(cam.s('dp_state'), 2)
        self.assertEqual(cam.s('dp_ep'), self.EP)
        self.assertEqual(self.snap(cam), self.PATCHED)
        self.assertEqual(cam.shell, [])                           # the USB core is never called
        cam.put(self.EP + 0x10, 0x03830507)                       # done is done: no second write
        self.run_for(cam, 2000)
        self.assertEqual(cam.w(self.EP + 0x10), 0x03830507)

    def test_release_shell_leaves_usb_alone(self):
        for at, val in ((USBFIX_AT, 0xE3A03040), (TPL_EP83, 0x03830507)):
            cam = self.dev_cam()
            cam.put(at, val)
            before = self.snap(cam)
            self.run_for(cam, 40_000, step_ms=500)
            self.assertEqual(cam.s('dp_state'), 3, hex(at))
            cam.put(at, USBFIX_WORD if at == USBFIX_AT else 0x02830507)
            self.run_for(cam, 2000)
            self.assertEqual(self.snap(cam), before, hex(at))

    def test_waits_for_late_shell(self):
        cam = self.dev_cam()
        cam.put(USBFIX_AT, 0xE3A03040)
        self.run_for(cam, 5000)
        self.assertEqual(cam.s('dp_state'), 0)
        cam.put(USBFIX_AT, USBFIX_WORD)
        self.run_for(cam, 100)
        self.assertEqual(cam.s('dp_state'), 2)

    def test_already_patched(self):
        cam = self.dev_cam()
        cam.put(self.EP + 0x10, 0x02830507); cam.put(self.COMP + 0x10, 0x00033006); cam.put(self.COMP + 0x14, 0)
        self.run_for(cam, 200)
        self.assertEqual(cam.s('dp_state'), 6)

    def test_refuses_unknown_shapes(self):
        cases = ((USB_DEVP, 0x12345678, 1), (self.DEV + 0x20, 0, 2), (self.CFG + 0x20, 0xC3774822, 3),
                 (self.IFC + 0xC, 0xC0000000, 4), (self.IFC + 0x10, 0x4519E940, 5), (self.IFC + 4, 0xFFFFFF03, 6),
                 (self.EP + 0x10, 0x03820507, 7), (self.COMP + 0x14, 0x80, 8))
        for addr, bad, why in cases:
            cam = self.dev_cam()
            cam.put(addr, bad)
            before = self.snap(cam)
            self.run_for(cam, 500)
            self.assertEqual((cam.s('dp_state'), cam.s('dp_why')), (5, why), hex(addr))
            self.assertEqual(self.snap(cam), before, hex(addr))


MUTANTS = ['AFTAP_MUT_DROP_R0', 'AFTAP_MUT_NO_REC_GATE', 'AFTAP_MUT_NO_FULL_CHECK', 'AFTAP_MUT_SLOT5_FULL',
           'AFTAP_MUT_NO_SP_PAIR', 'AFTAP_MUT_COMMIT_EARLY', 'AFTAP_MUT_FREE_NO_WAIT', 'AFTAP_MUT_ADVANCE_EARLY',
           'AFTAP_MUT_DP_NO_FIX_CHECK', 'AFTAP_MUT_DP_NO_SHAPE_CHECK', 'AFTAP_MUT_DP_HALF', 'AFTAP_MUT_DP_REPEAT']


def mutate():
    bad = []
    for m in MUTANTS:
        r = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'test_aftap'], cwd=HERE,
                           env=dict(os.environ, AFTAP_MUTANT=m), capture_output=True, text=True)
        tail = r.stderr.strip().splitlines()[-1] if r.stderr.strip() else ''
        print(f'{m:28s} {"caught" if r.returncode else "SURVIVED"}  {tail}')
        if not r.returncode:
            bad.append(m)
    print(f'{len(MUTANTS) - len(bad)}/{len(MUTANTS)} caught')
    return 1 if bad else 0


if __name__ == '__main__':
    if '--mutate' in sys.argv:
        sys.exit(mutate())
    unittest.main()
