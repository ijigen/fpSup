#!/usr/bin/env python3
"""Sensor Lab MOV v1 (notes/MOV_DESIGN.md §3-§6): the readout of a recipe recorded through the stock MOV (H.264) pipe.
Offline only: unicorn on the real image out/MAIN_c0000000.bin with the real apply unit (core.c + ap.c), and the
host-built core for core_mov_plan.

    cd projects/sensorlab-imx410/apply
    python3 -B -m unittest test_mov
    python3 -B test_mov.py --mutate          # every mutant in MUTANTS must make a test fail

What runs for real (emulated): FUN_c0436b80 (the LV key from the user settings), XC_LiveViewConfiguratorW71c1::v3
(the standby route FUN_c043b408 -> the picker FUN_c043ccf8, the REC route FUN_c043b988 with all five of its tables and
its searchers), ::v5 (the display-parameter block of the entry), the profile gather FUN_c0439d18 between the vpro and
canvas sites, the LV buffer sizer FUN_c0435428 / FUN_c0435588, the gain class getter FUN_c03a6db8, and every hook.
Stubbed: the loader service, the settings getters ap.c already stubs (GET_FMT / FR_GET ...), the logger and the
assert (counted), FUN_c00178d8 (the HDMI object) and the four FUN_c02e4xxx display getters FUN_c0436b80 calls.
Ground truth written out here (not taken from ap.c / core.c): the stock MOV rows of the image, the research rules.
"""
import ctypes, os, pathlib, re, shutil, struct, subprocess, sys, tempfile, unittest
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_argv = list(sys.argv)
import test_apply as T                                      # noqa: E402
sys.argv[:] = _argv
from unicorn import UC_HOOK_CODE                            # noqa: E402
from unicorn.arm_const import UC_ARM_REG_FPEXC, UC_ARM_REG_R0, UC_ARM_REG_PC, UC_ARM_REG_LR   # noqa: E402

CLK = T.CLK
GEN, CFG45, HDMIREC, HDMIRAW, CFG25 = 0xC0BE4D50, 0xC0BE5050, 0xC0BE5150, 0xC0BE5450, 0xC0BE5610
AP_SETTINGS, AP_HDMI_FLAG, HDMI_OBJ = 0xC3075230, 0xC3033A50, 0xC3033834
SETTINGS = 0xC3E40000                         # a settings object (the camera's: *0xC3075230)
KEYO = 0xC375D7D4                             # the LV key (LV manager +4 -> it, as on the camera)
CANV = 0xC3E07000                             # the running LV's canvas holder (+0 = its profile id)
CFGR = 0xC3E50000                             # the configurator object (+8 = the W71c1 vtable)
V3, V5, KEYFILL, ROUTE = 0xC043BE68, 0xC043C090, 0xC0436B80, 0xC043B988
LOGS = (0xC0019DC0, 0xC001A0D8)
ASSERT = 0xC0011100
VPID, VSPID, VMPID = (74, 75), (76, 77), (78, 79)
SDK = {'23_98': 1, '24': 2, '25': 3, '30': 4, '48': 6, '50': 7, '60': 8, '100': 9, '120': 10}   # W71c1 v2 C043CAF0
EN = {'23_98': 1, '24': 12, '25': 2, '30': 3, '48': 13, '50': 4, '60': 5, '100': 6, '120': 7}   # FR_GET's enum
RATE = {'23_98': Fraction(24000, 1001), '24': Fraction(24), '25': Fraction(25), '30': Fraction(30000, 1001),
        '48': Fraction(48), '50': Fraction(50), '60': Fraction(60000, 1001), '100': Fraction(100),
        '120': Fraction(120000, 1001)}
OUT = {1: (3840, 2160), 2: (1920, 1080)}
AP_E_MOV = -12
D = dict(SETTINGS=1, FMT=2, SIZE=3, ROUTE=4, EIS=5, CROP=6, RATE=7, BUILD=8, BASE=9, PLAN=0x100)
APC = dict(PLAN=1, BITS=2, CRCT=3, RATE=4, CARRIER=5, STANDBY=6, R169=7, OUT=8)
MOV_OFFS = (0x0C, 0x10, 0x20, 0x28, 0xD8, 0xE0, 0x60, 0xD0, 0xF4, 0xF8, 0xFC, 0x100)
# the MOV v1 recipes (mov_research candidates C1b, C1, C3b, C2, C2f, C2b): (args, output)
UHD_FULL = ((6048, 3402, 3840, 2160, '1x1', 12), 1)
CASES = {
    'C1b': UHD_FULL,
    'C1': ((6048, 3402, 3840, 2160, '1x1', 11), 1),
    'C3b': ((4032, 2268, 3840, 2160, '1x1', 11), 1),
    'C2': ((6048, 3402, 1920, 1080, '3x3', 12), 2),
    'C2f': ((6048, 3402, 1920, 1080, '3x3', 11), 2),
    'C2b': ((6048, 3402, 1920, 1080, '2x2', 11), 2),
}
UHD_RATES, FHD_RATES = ('23_98', '24', '25', '30'), ('23_98', '24', '25', '30', '48', '50', '60', '100', '120')


def f32(w):
    return struct.unpack('<f', struct.pack('<I', w))[0]


def ceil8(n, d):
    return 8 * -(-n // (8 * d))


def pyround(fr):                                  # Python's round() of an exact rational (half to even)
    return round(fr)


def table(at, n=48):
    out = []
    for i in range(n):
        c, pid, mode, k = struct.unpack_from('<4I', T.image(), at - 0xC0000000 + 16 * i)
        if not 0xC0000000 <= k < 0xC3000000:
            break
        o = k - 0xC0000000
        out.append(dict(at=at + 16 * i, key=T.image()[o:T.image().index(b'\0', o)].decode(), kind=c, pid=pid, mode=mode))
    return out


def sel_at(args, sfx):
    """the selection the UI pushes: the recipe at the carrier's rate (vmax = the UI's own rounding, ap.c redoes it)"""
    return T.recipe(*args, fps=RATE[sfx])[0]


class MovCam(T.Cam):
    """T.Cam + the objects the MOV route reads: the settings, the LV key, the running canvas, the configurator"""

    def __init__(self, size=(3840, 2160), sfx='30', mov=1, **kw):
        super().__init__(**kw)
        mu = self.mu
        mu.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
        self.logs = self.asserts = 0
        for a in LOGS + (ASSERT, 0xC00178D8, 0xC02E4128, 0xC02E4930, 0xC02E4970, 0xC02E4A50):
            mu.mem_write(a, struct.pack('<I', 0xE12FFF1E))
            mu.hook_add(UC_HOOK_CODE, self._fw, begin=a, end=a)
        self.fmt = mov
        self.put(AP_SETTINGS, SETTINGS)
        mu.mem_write(SETTINGS, bytes(0x600))
        self.settings(size=size, sfx=sfx, mov=mov)
        self.put(T.LV_MGR + 4, KEYO)
        self.put(T.LV_MGR + 8, CANV)
        self.put(CANV, 5)                                       # stock MOV standby (pid 5) runs
        mu.mem_write(CFGR, bytes(0x800))
        self.put(CFGR + 8, 0xC0BE44D0)                          # XC_LiveViewConfiguratorW71c1's vtable

    def _fw(self, mu, addr, size, data):
        if addr in LOGS:
            self.logs += addr == LOGS[1]
            r = 0
        elif addr == ASSERT:
            self.asserts += 1
            r = 0
        elif addr == 0xC00178D8:
            r = HDMI_OBJ
        else:
            r = 0
        mu.reg_write(UC_ARM_REG_R0, r)
        mu.reg_write(UC_ARM_REG_PC, mu.reg_read(UC_ARM_REG_LR))

    def settings(self, size=None, sfx=None, mov=None, c25=0, hdmi=0, c45b=0, c45w=0, c47=0, eis=0, crop=0):
        """the user settings FUN_c0436b80 reads (offsets: its decomp, checked by KeyFillTests)"""
        if size:
            self.put(SETTINGS, size[0]); self.put(SETTINGS + 4, size[1])
        if sfx:
            self.put(SETTINGS + 0x14, SDK[sfx])
            self.fr = EN[sfx]
        if mov is not None:
            self.put(SETTINGS + 0x0C, mov)
            self.fmt = mov
        self.mu.mem_write(SETTINGS + 0xAC, bytes([c25]))
        self.put(AP_HDMI_FLAG, hdmi)
        self.mu.mem_write(SETTINGS + 0x184, bytes([c45b]))
        self.put(SETTINGS + 0x180, c45w)
        self.put(SETTINGS + 0x39C, c47)
        self.mu.mem_write(SETTINGS + 0x33D, bytes([eis]))
        self.put(SETTINGS + 0x334, crop)

    def keyfill(self, kind):
        """the firmware's own key refill before a v3 call (FUN_c04369d8): key +0 = kind, then FUN_c0436b80"""
        self.put(KEYO, kind)
        self.put(KEYO + 4, 0)
        self.call(KEYFILL, kind, KEYO + 8, SETTINGS, 0)

    def standby(self):
        """a standby LV build: v3 kind 1 (FUN_c043b408 -> the picker on 0xC0BE4990); the entry's pid becomes the LV's"""
        self.keyfill(1)
        e = self.call(V3, CFGR, KEYO)
        self.put(CANV, self.w(e + 4))
        return e

    def rec(self):
        """REC start: v3 kind 2 (FUN_c043b988 -> one of five tables); the LV still runs the standby's canvas"""
        self.keyfill(2)
        return self.call(V3, CFGR, KEYO)

    def ours(self, e):
        return T.MEM <= e < T.MEM + T.AP_MEM

    def mov_apply(self, args, out=1, sfx='30', **kw):
        return self.apply(sel_at(args, sfx), fmt=out, **kw)

    def detail(self):
        return self.status()['detail']


def live(case='C1b', sfx='30', **kw):
    args, out = CASES[case]
    cam = MovCam(size=OUT[out], sfx=sfx, **kw)
    assert cam.init() == T.AP_OK
    rc = cam.mov_apply(args, out, sfx)
    assert rc == T.AP_OK, (case, sfx, rc, cam.status())
    return cam


class FormulaTests(unittest.TestCase):
    """core_mov_plan against the stock MOV rows of the image (the research's rule M4 'scaled')"""

    @classmethod
    def setUpClass(cls):
        lib = T.host()

        class Mov(ctypes.Structure):
            _fields_ = [('why', ctypes.c_int32), ('z', ctypes.c_int32), ('ras_w', ctypes.c_int32),
                        ('ras_h', ctypes.c_int32), ('vis_w', ctypes.c_int32), ('vis_h', ctypes.c_int32),
                        ('words', ctypes.c_uint32 * 12)]
        cls.Mov, cls.lib = Mov, lib
        lib.core_mov_plan.argtypes = [ctypes.c_int] * 5 + [ctypes.POINTER(Mov)]

    def plan(self, W, H, sx, sy, out):
        m = self.Mov()
        rc = self.lib.core_mov_plan(W, H, sx, sy, out, ctypes.byref(m))
        return rc, m

    def test_offsets(self):
        self.assertEqual([self.lib.core_mov_offset(i) for i in range(12)], list(MOV_OFFS))
        self.assertEqual((self.lib.core_mov_offset(-1), self.lib.core_mov_offset(12)), (-1, -1))

    def test_it_gives_back_every_stock_scaled_row_word_for_word(self):
        cam = T.Cam()
        n = 0
        for e in table(GEN):
            m = re.match(r'(UHD|FHD)(\d+(?:_98)?)(EIS)?(CROP)?$', e['key'])
            if m.group(3):
                continue                                         # EIS: other margins (not v1)
            cv = cam.canvas(e['pid'])
            meta = struct.unpack('<25I', cam.row_via_lookup(1, e['mode']))
            W, H, sx, sy = meta[1], meta[2], meta[0x44 // 4], meta[0x50 // 4]
            ras, cut, z = (cv[3], cv[4]), (cv[0xD8 // 4], cv[0xE0 // 4]), cv[0x60 // 4]
            scaled = cut == (0, 0) and z > 1024 and ras == (ceil8(W * 1024, z), pyround(Fraction(H * 1024, z)))
            rc, p = self.plan(W, H, sx, sy, 0 if m.group(1) == 'UHD' else 1)
            same = rc == 0 and all(p.words[i] == cv[o // 4] for i, o in enumerate(MOV_OFFS))
            if scaled and (cv[0x20 // 4], cv[0x28 // 4]) == OUT[1 if m.group(1) == 'UHD' else 2]:
                self.assertTrue(same, (e['key'], rc, p.why, list(p.words), [cv[o // 4] for o in MOV_OFFS]))
                n += 1
            else:
                self.assertFalse(same, f'{e["key"]}: another stock pattern must not come out of the formula')
        self.assertEqual(n, 6, 'UHD 23.98 / 24 / 25 / 29.97 and FHD 100 / 119.88: the stock scaled rows')

    def test_the_v1_readouts(self):
        want = {(6048, 3402, 1, 0): (1595, 3888, 2184), (4032, 2268, 1, 0): (1064, 3888, 2183),
                (2016, 1134, 3, 1): (1062, 1944, 1093), (3024, 1702, 2, 1): (1594, 1944, 1093)}
        for (W, H, b, out), (z, rw, rh) in want.items():
            rc, p = self.plan(W, H, b, b, out)
            self.assertEqual((rc, p.z, p.ras_w, p.ras_h, p.vis_w, p.vis_h), (0, z, rw, rh) + OUT[out + 1], (W, H))
            self.assertEqual((f32(p.words[10]), f32(p.words[11])), (float(b), float(b)))
            self.assertEqual(list(p.words[4:6]), [0, 0], 'no cut')

    def test_a_grid_against_the_research_tools_formula(self):
        """tools/mov_research.py mov_canvas (float ceil8 / Python round, the design §4), written out here, against the C
        on every window near 16:9 (W step 8 from 1800, H = 9 W / 16 + -12..12), bins 1..3, both outputs"""
        import math

        def py(W, H, b, out):
            vis, R = ((3840, 2160), (3888, 2184)) if out == 0 else ((1920, 1080), (1944, 1093))
            if W > 6064 or H > 3412:
                return 3, None
            if 200 * abs(9 * W - 16 * H) >= 16 * H:
                return 4, None
            for z in range(1025, 1601):
                cw, ch = 8 * math.ceil(W * 1024 / z / 8 - 1e-9), round(H * 1024 / z)
                if cw > R[0] or ch > R[1]:
                    continue
                if cw < vis[0] + 16 or ch < vis[1] + 10:
                    return 6, None
                return 0, (z, cw, ch)
            return 5, None
        n = 0
        for W in range(1800, 6065, 8):
            for dh in range(-12, 13):
                H = 9 * W // 16 + dh
                for b in (1, 2, 3):
                    for out in (0, 1):
                        why, g = py(W, H, b, out)
                        rc, p = self.plan(W, H, b, b, out)
                        got = (p.why, None) if rc else (0, (p.z, p.ras_w, p.ras_h))
                        self.assertEqual(got, (why, g), (W, H, b, out))
                        n += why == 0
        self.assertGreater(n, 1000)

    def test_the_refusals(self):
        for args, why in (((3840, 2160, 1, 1, 0), 6),        # X2: no downscale left for the margin (cut / upscale: not v1)
                          ((6048, 3402, 1, 1, 1), 5),        # X3: FHD from 1:1 needs z 3186 > 1600
                          ((3024, 1134, 2, 3, 1), 2),        # X4: anisotropic
                          ((6048, 4040, 1, 1, 0), 3),        # taller than every stock window
                          ((6048, 3024, 1, 1, 0), 4),        # 2:1
                          ((2016, 1134, 4, 4, 1), 2),
                          ((6048, 3402, 1, 1, 2), 1)):
            rc, p = self.plan(*args)
            self.assertEqual((rc, p.why), (-31, why), args)


class KeyFillTests(unittest.TestCase):
    """the state getter: what ap.c reads from the settings is what FUN_c0436b80 (run here) puts in the LV key, and the
    key bytes ap.c reads are the ones FUN_c043b988 branches on"""

    def test_the_settings_offsets_are_the_firmwares(self):
        cam = MovCam()
        b = lambda o: cam.mu.mem_read(KEYO + o, 1)[0]                                   # noqa: E731
        for kw, off, val in ((dict(c25=1), 0x25, 1), (dict(hdmi=1), 0x26, 1), (dict(hdmi=2), 0x26, 0),
                             (dict(c45b=1), 0x45, 1), (dict(c45w=7), 0x45, 1), (dict(c47=1), 0x47, 1),
                             (dict(eis=1), 0x14, 1), (dict(crop=1), 0x17, 1), (dict(crop=2), 0x17, 0), ({}, 0x25, 0)):
            cam.settings(**kw)
            cam.keyfill(2)
            self.assertEqual(b(off), val, kw)
            for o in (0x25, 0x26, 0x45, 0x14, 0x17):
                if o != off:
                    self.assertEqual(b(o), 0, (kw, hex(o)))
        cam.settings(size=(1920, 1080), sfx='120')
        cam.keyfill(2)
        self.assertEqual((cam.w(KEYO + 8), cam.w(KEYO + 12), cam.w(KEYO + 0x10)), (1920, 1080, 10))
        self.assertEqual(b(0x24), 0, 'MOV: not the CinemaDNG route')
        cam.settings(mov=0)
        cam.keyfill(2)
        self.assertEqual(b(0x24), 1, 'settings +0xC == 0: the CinemaDNG route (+0x24)')
        cam.keyfill(1)
        self.assertEqual(b(0x24), 0, 'only for kind 2')

    def test_the_route_reads_those_bytes(self):
        import capstone
        cs = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
        code = T.image()[ROUTE - 0xC0000000:ROUTE - 0xC0000000 + 0x190]
        reads = [i.op_str for i in cs.disasm(code, ROUTE) if i.mnemonic == 'ldrb']
        self.assertEqual(reads, ['r2, [r6, #0x14]', 'r2, [r6, #0x17]', 'r2, [r6, #0x25]', 'r2, [r6, #0x26]',
                                 'r2, [r6, #0x47]', 'r2, [r6, #0x45]'])
        calls = {i.address: i.op_str for i in cs.disasm(code, ROUTE) if i.mnemonic == 'bl'}
        self.assertEqual({a: calls[a] for a in (0xC043BA54, 0xC043BA90, 0xC043BAB0, 0xC043BADC, 0xC043BB00)},
                         {0xC043BA54: '#0xc043cd58', 0xC043BA90: '#0xc043cdb8', 0xC043BAB0: '#0xc043ce18',
                          0xC043BADC: '#0xc043ce78', 0xC043BB00: '#0xc043cdb8'})


class CommitTests(unittest.TestCase):
    def test_the_mov_profile_is_the_stock_row_of_the_key_with_twelve_words(self):
        for case, rates in (('C1b', UHD_RATES), ('C2', FHD_RATES[:2] + ('60',))):
            for sfx in rates:
                cam = live(case, sfx)
                st = cam.status()
                self.assertEqual((st['mov'], st['active']), (1, 1))
                out = CASES[case][1]
                key = ('UHD' if out == 1 else 'FHD') + sfx
                stock = next(e for e in table(GEN) if e['key'] == key)
                pid = VMPID[st['cur']]
                got, base = cam.canvas(pid), cam.canvas(stock['pid'])
                meta = struct.unpack('<25I', cam.row_via_lookup(1, st['mode_id']))
                W, H, b = meta[1], meta[2], meta[0x44 // 4]
                for i in range(65):
                    if 4 * i not in MOV_OFFS:
                        self.assertEqual(got[i], base[i], f'{case} {key} +{4 * i:#x}: the stock row of the key')
                self.assertEqual((got[0xF4 // 4], got[0xF8 // 4], got[0x20 // 4], got[0x28 // 4]), (W, H) + OUT[out])
                z = got[0x60 // 4]
                R = (3888, 2184) if out == 1 else (1944, 1093)
                self.assertTrue(1024 < z <= 1600 and got[0xD0 // 4] == z)
                self.assertEqual((got[0x0C // 4], got[0x10 // 4]), (ceil8(W * 1024, z), pyround(Fraction(H * 1024, z))))
                self.assertTrue(got[0x0C // 4] <= R[0] and got[0x10 // 4] <= R[1])
                self.assertFalse(ceil8(W * 1024, z - 1) <= R[0] and pyround(Fraction(H * 1024, z - 1)) <= R[1] and z > 1025,
                                 'the smallest zoom')
                self.assertEqual((got[0xD8 // 4], got[0xE0 // 4]), (0, 0))
                self.assertEqual(f32(got[0xFC // 4]), float(b))
                self.assertEqual(got[0x30 // 4], base[0x30 // 4], '+0x30: the stock row (the carrier nominal)')
                self.assertEqual((got[0x80 // 4], got[0x84 // 4], got[0x44 // 4]), (base[0x80 // 4], base[0x84 // 4],
                                                                                      base[0x44 // 4]))
                self.assertGreater(cam.status()['mov_canvases'], 0)

    def test_vmax_is_the_floor_and_the_sensor_is_0_to_491_ppm_fast(self):
        for case, (args, out) in CASES.items():
            for sfx in (UHD_RATES if out == 1 else FHD_RATES):
                sel = sel_at(args, sfx)
                cam = MovCam(size=OUT[out], sfx=sfx)
                cam.init()
                rc = cam.apply(sel, fmt=out)
                r = RATE[sfx]
                vf = CLK * r.denominator // (sel['hm'] * r.numerator)
                if rc != T.AP_OK:
                    self.assertEqual(rc, AP_E_MOV, (case, sfx))
                    continue
                tim = struct.unpack('<I7H', cam.row_via_lookup(0, cam.status()['mode_id'])[:18])
                self.assertEqual(tim[1], sel['hm'])
                self.assertEqual(tim[3], vf, f'{case} {sfx}: VMAX floor, not the CinemaDNG ceiling')
                ppm = (Fraction(CLK, sel['hm'] * vf) / r - 1) * 10 ** 6
                self.assertTrue(0 <= ppm <= Fraction(59000000, 120061), (case, sfx, float(ppm)))   # stock FHD60's

    def test_every_v1_case_is_accepted_at_its_carriers(self):
        acc = {}
        for case, (args, out) in CASES.items():
            for sfx in (UHD_RATES if out == 1 else FHD_RATES):
                cam = MovCam(size=OUT[out], sfx=sfx)
                cam.init()
                acc[(case, sfx)] = cam.mov_apply(args, out, sfx)
        bad = {k: v for k, v in acc.items() if v != T.AP_OK}
        # C2 (3x3, HMAX 445) at 100: the VMAX floor 1617 runs +606 ppm, above the stock maximum (refused, PLAN | RATE);
        # at 119.88 it is FHD60's own VMAX 2698 / 2 (+491.417 ppm, = the stock maximum)
        self.assertEqual(bad, {('C2', '100'): AP_E_MOV}, bad)
        cam = MovCam(size=(1920, 1080), sfx='100')
        cam.init()
        self.assertEqual((cam.mov_apply(CASES['C2'][0], 2, '100'), cam.detail()), (AP_E_MOV, D['PLAN'] | APC['RATE']))

    def gate(self, cam, rc, detail):
        st = cam.status()
        self.assertEqual((st['result'], st['detail'], st['active']), (rc, detail, 0))
        e = cam.standby()
        self.assertTrue(T.TABS <= e < T.TABS + 0x300, 'refused: the stock standby')
        self.assertFalse(cam.ours(cam.rec()), 'refused: the stock REC route')

    def test_the_settings_gates(self):
        args = UHD_FULL[0]
        for kw, d in ((dict(size=(3840, 1608)), D['SIZE']), (dict(size=(3840, 2560)), D['SIZE']),
                      (dict(size=(4096, 2160)), D['SIZE']), (dict(size=(1920, 1080)), D['SIZE']),
                      (dict(c25=1), D['ROUTE']), (dict(hdmi=1), D['ROUTE']), (dict(c45b=1), D['ROUTE']),
                      (dict(c45w=1), D['ROUTE']), (dict(eis=1), D['EIS']), (dict(crop=1), D['CROP'])):
            cam = MovCam()
            cam.init()
            cam.settings(**kw)
            rc = cam.mov_apply(args, 1)
            self.assertEqual(rc, AP_E_MOV, kw)
            self.gate(cam, AP_E_MOV, d)
        cam = MovCam()
        cam.init()
        cam.put(AP_SETTINGS, 0)
        self.assertEqual((cam.mov_apply(args, 1), cam.detail()), (AP_E_MOV, D['SETTINGS']))
        cam = MovCam()
        cam.init()
        cam.put(SETTINGS + 0x0C, 0)                              # GET_FMT says MOV, the key route says CinemaDNG
        self.assertEqual((cam.mov_apply(args, 1), cam.detail()), (AP_E_MOV, D['FMT']))

    def test_the_format_must_be_the_stock_one(self):
        cam = MovCam(mov=0)
        cam.init()
        self.assertEqual(cam.mov_apply(UHD_FULL[0], 1), T.AP_E['FORMAT'])
        cam = MovCam()
        cam.init()
        self.assertEqual(cam.apply(sel_at(UHD_FULL[0], '30'), fmt=0), T.AP_E['FORMAT'], 'CinemaDNG asked, MOV set')
        self.assertEqual(cam.apply(sel_at(UHD_FULL[0], '30'), fmt=3), T.AP_E['FORMAT'])

    def test_the_recipe_gates(self):
        plan = D['PLAN']
        for args, out, sfx, d in (
                ((6048, 3402, 3840, 2160, '1x1', 14), 1, '23_98', D['BUILD']),        # X1: 14-bit tops out at 22.48
                ((4032, 2268, 3840, 2160, '1x1', 14), 1, '30', plan | APC['BITS']),  # C3: no stock 14-bit video mode
                ((6048, 3402, 1920, 1080, '2x3', 12), 2, '30', plan | APC['PLAN'] | 2 << 4),   # X4 anisotropic
                ((6048, 3402, 1920, 1080, '1x1', 12), 2, '30', plan | APC['PLAN'] | 5 << 4),   # X3 zoom > 1600
                ((6048, 3402, 3840, 2160, '1x1', 12), 1, '50', D['BUILD']),                    # tops out at 45.76
                ((4032, 2268, 3840, 2160, '1x1', 11), 1, '50', plan | APC['CARRIER']),         # no UHD 50 MOV row
                ((6048, 4040, 3840, 2560, '1x1', 12), 1, '30', plan | APC['PLAN'] | 3 << 4)):  # 3:2, too tall
            cam = MovCam(size=OUT[out], sfx=sfx)
            cam.init()
            try:
                sel = sel_at(args, sfx)
            except AssertionError:
                continue
            rc = cam.apply(sel, fmt=out)
            self.assertEqual((rc, cam.detail()), (AP_E_MOV, d), (args, sfx))
            self.gate(cam, AP_E_MOV, d)
        # an ISP CRCT bin (hbin 3): a RAW-record feature
        cs = [c for c in T.Q.qualities(6048, 3402, 1920, 1080, None, 0.02, T.Q.VMARGIN) if c['quality'] == '12-h3-v3']
        sel, *_ = T.recipe(6048, 3402, 1920, 1080, '1x1', 12, hbin=3, vbin=3)
        cam = MovCam(size=(1920, 1080), sfx='30')
        cam.init()
        self.assertEqual((cam.apply(sel, fmt=2), cam.detail()), (AP_E_MOV, plan | APC['CRCT']))
        del cs

    def test_a_cinema_dng_commit_is_unchanged(self):
        """the same recipe in CinemaDNG: no MOV slot, the TAB3 entry, no MOV words"""
        cam = MovCam(mov=0)
        cam.init()
        self.assertEqual(cam.apply(sel_at(UHD_FULL[0], '30')), T.AP_OK)
        st = cam.status()
        self.assertEqual((st['mov'], st['active']), (0, 1))
        self.assertTrue(cam.ours(cam.call(T.PICKER, 0, T.TAB3, cam.key('UHD30'))))
        ref = T.Cam()
        self.assertEqual(cam.canvas(VMPID[st['cur']]), ref.canvas(VMPID[st['cur']]), 'the MOV pid stays stock')


class RouteTests(unittest.TestCase):
    """REC never switches the readout: the REC answer is ours exactly when the standby running is ours (F3, F3b)"""

    def test_standby_and_rec_are_ours_through_the_real_configurator(self):
        cam = live()
        st = cam.status()
        e = cam.standby()
        self.assertTrue(cam.ours(e))
        self.assertEqual([cam.w(e + 4 * i) for i in range(3)], [1, VSPID[st['cur']], st['mode_id']])
        r = cam.rec()
        self.assertTrue(cam.ours(r))
        stock = next(x for x in table(GEN) if x['key'] == 'UHD30')
        self.assertEqual([cam.w(r + 4 * i) for i in range(4)], [3, VMPID[st['cur']], st['mode_id'],
                                                                 T.iw(stock['at'] + 12)], 'the stock key string')
        st = cam.status()
        self.assertEqual((st['mov_sby'], st['mov_picks'], st['mov_gap'], st['mov_odd']), (1, 1, 0, 0))
        # during the take the canvas is ours (mpid): a repeated v3 answers the same
        cam.put(CANV, VMPID[st['cur']])
        self.assertEqual(cam.rec(), r)

    GRID = [dict(), dict(c25=1), dict(hdmi=1), dict(hdmi=1, c47=1), dict(c45b=1), dict(c45w=3), dict(eis=1),
            dict(crop=1), dict(size=(1920, 1080)), dict(size=(3840, 1608)), dict(sfx='25'), dict(sfx='60')]

    def test_never_a_switch_for_any_setting_at_standby_and_at_rec(self):
        """every pair (settings at the standby build, settings at REC start): the REC entry's sensor mode is the standby
        entry's, through the real FUN_c043b988 and its five tables -- recording flag up or down (busy never decides)"""
        base = dict(size=(3840, 2160), sfx='30', c25=0, hdmi=0, c45b=0, c45w=0, c47=0, eis=0, crop=0)
        n = ours_n = 0
        for busy in (0, 1):
            for a in self.GRID:
                cam = live()
                cam.settings(**dict(base, **a))
                e = cam.standby()
                for b in self.GRID:
                    cam.put(CANV, cam.w(e + 4))
                    cam.settings(**dict(base, **b))
                    rec = T.MOVREC_DEFAULT & ~3, 1 << (8 * (T.MOVREC_DEFAULT & 3))
                    cam.put(rec[0], rec[1] if busy else 0)
                    r = cam.rec()
                    cam.put(rec[0], 0)
                    if r == 0:
                        continue
                    self.assertEqual(cam.ours(r), cam.ours(e), (a, b, busy))
                    if cam.ours(e):                              # stock -> stock is stock's own 8 -> 7 switch
                        self.assertEqual(cam.w(r + 8), cam.w(e + 8), f'{a} -> {b}: our mode stays at REC start')
                    n += 1
                    ours_n += cam.ours(r)
                self.assertEqual(cam.ours(e), a == {}, f'standby {a}: ours only on the general route with the key')
        self.assertGreater(ours_n, 0)
        self.assertGreater(n, 200)

    def test_another_route_while_ours_runs_is_answered_ours_and_counted(self):
        for kw, fn in ((dict(c25=1), 'cfg25'), (dict(hdmi=1), 'hdmi raw'), (dict(hdmi=1, c47=1), 'hdmi rec'),
                       (dict(c45b=1), 'cfg45')):
            cam = live()
            self.assertTrue(cam.ours(cam.standby()))
            cam.settings(**kw)
            r = cam.rec()
            self.assertTrue(cam.ours(r), fn)
            self.assertEqual(cam.status()['mov_gap'], 1, fn)
        cam = live()
        cam.standby()
        cam.settings(eis=1)
        self.assertTrue(cam.ours(cam.rec()), 'EIS turned on in standby: still ours (no switch), counted')
        self.assertEqual(cam.status()['mov_odd'], 1)

    def test_a_stock_standby_keeps_rec_stock(self):
        for kw in (dict(c25=1), dict(hdmi=1), dict(c45w=1), dict(eis=1), dict(crop=1), dict(sfx='25')):
            cam = live()
            cam.settings(**kw)
            e = cam.standby()
            self.assertFalse(cam.ours(e), kw)
            self.assertGreaterEqual(cam.status()['mov_sby_stock'], 1)
            cam.settings(c25=0, hdmi=0, c45w=0, eis=0, crop=0, sfx='30')
            self.assertFalse(cam.ours(cam.rec()), f'{kw} cleared before REC: the stock standby runs, REC stays stock')

    def test_a_cinema_dng_slot_never_gives_the_mov_standby(self):
        cam = MovCam(mov=0)
        cam.init()
        self.assertEqual(cam.apply(sel_at(UHD_FULL[0], '30')), T.AP_OK)
        cam.settings(mov=1)                                      # the format went MOV without a commit
        self.assertFalse(cam.ours(cam.standby()))
        self.assertFalse(cam.ours(cam.rec()))

    def test_cinema_dng_routes_stay_stock_with_a_mov_slot(self):
        """the format went CinemaDNG without a commit: the kind-1 standby stays stock (H_MOVSBY acts in MOV only) and a
        CinemaDNG REC that FUN_c043b988 takes (+0x25 / +0x26 set: v3 sends CinemaDNG there too) is never ours"""
        cam = live()
        self.assertTrue(cam.ours(cam.standby()))
        cam.settings(mov=0)
        cam.keyfill(1)
        self.assertFalse(cam.ours(cam.call(V3, CFGR, KEYO)), 'CinemaDNG: kind-1 standby stock')
        for kw in (dict(c25=1), dict(hdmi=1)):
            cam.settings(mov=0, **kw)
            cam.put(CANV, VSPID[cam.status()['cur']])        # our MOV standby still runs
            cam.keyfill(2)
            self.assertEqual(cam.mu.mem_read(KEYO + 0x24, 1)[0], 1)
            self.assertFalse(cam.ours(cam.call(V3, CFGR, KEYO)), kw)

    def test_the_magnifier_and_a_stock_lv_stay_stock(self):
        cam = live()
        cam.put(CANV, 29)                                        # MAG4 runs (mode 1 MAG table, not the picker)
        self.assertFalse(cam.ours(cam.rec()), 'REC from a stock LV: stock')

    def test_the_old_slot_after_a_commit(self):
        cam = live()
        e = cam.standby()
        self.assertTrue(cam.ours(e))
        self.assertEqual(cam.mov_apply(CASES['C3b'][0], 1), T.AP_OK)    # the other slot is now live
        self.assertFalse(cam.ours(cam.rec()), 'the LV still shows the old slot until it is rebuilt: stock, not ours')
        e2 = cam.standby()
        self.assertTrue(cam.ours(e2))
        self.assertNotEqual(cam.w(e2 + 8), cam.w(e + 8))
        self.assertTrue(cam.ours(cam.rec()))


class FirmwareTests(unittest.TestCase):
    def test_v5_gives_our_entry_the_stock_display_block_of_its_key(self):
        for case, sfx in (('C1b', '30'), ('C1b', '24'), ('C2', '60'), ('C2f', '120'), ('C2f', '100')):
            out = CASES[case][1]
            ref = MovCam(size=OUT[out], sfx=sfx)                 # stock: no hooks, the ROM entry
            ref.keyfill(2)
            r0 = ref.call(V5, CFGR, KEYO) - CFGR
            cam = live(case, sfx)
            cam.standby()
            cam.keyfill(2)
            cam.logs = 0
            r1 = cam.call(V5, CFGR, KEYO) - CFGR
            self.assertEqual(r1, r0, (case, sfx))
            self.assertEqual(r0, {'30': 0x3F4, '24': 0x3F4, '60': 0x340, '120': 0x388, '100': 0x388}[sfx])
            self.assertEqual(cam.logs, 0, 'no error 0x511')
            self.assertGreater(cam.status()['mov_v5'], 0)

    def test_v5_gives_our_standby_the_stock_movie_standby_block(self):
        ref = MovCam()
        ref.keyfill(1)
        r0 = ref.call(V5, CFGR, KEYO) - CFGR
        cam = live()
        cam.keyfill(1)
        cam.logs = 0
        self.assertEqual(cam.call(V5, CFGR, KEYO) - CFGR, r0)
        self.assertNotEqual(r0, 0x268, 'not the default block')
        self.assertEqual(cam.logs, 0, 'no error 0x511')
        e = cam.standby()
        self.assertTrue(cam.ours(e))
        self.assertEqual(cam.w(e + 12), T.iw(0xC0BE4990 + 12), 'the stock "MOV" key string')
        self.assertEqual(cam.w(e), T.iw(0xC0BE4990), 'the stock entry kind')

    def test_lv_bytes_never_above_the_stock_row_of_the_key(self):
        for case, (args, out) in CASES.items():
            for sfx in (('30', '23_98') if out == 1 else ('60', '120', '30')):
                cam = MovCam(size=OUT[out], sfx=sfx)
                cam.init()
                if cam.mov_apply(args, out, sfx) != T.AP_OK:
                    continue
                key = ('UHD' if out == 1 else 'FHD') + sfx
                stock = next(e for e in table(GEN) if e['key'] == key)
                ours = self.lv_bytes(cam, cam.canvas(VMPID[cam.status()['cur']]), OUT[out])
                theirs = self.lv_bytes(cam, cam.canvas(stock['pid']), OUT[out])
                self.assertLessEqual(ours, theirs, (case, sfx))
                self.assertGreater(ours, 0)
                self.assertEqual(cam.asserts, 0)

    @staticmethod
    def lv_bytes(cam, canvas, size):
        h = T.WORK + 0x30000
        cam.mu.mem_write(h, bytes(0x200))
        cam.mu.mem_write(h + 0x5C, struct.pack('<65I', *canvas[:65]))
        cam.put(h + 4, h + 0x5C)
        cam.put(h + 8, size[0])
        cam.put(h + 12, size[1])
        cam.call(0xC0435428, h)
        return cam.call(0xC0435588, h)

    def test_gs_is_class_0_for_the_mov_pid(self):
        cam = live()
        st = cam.status()
        cam.put(CANV, VMPID[st['cur']])
        self.assertEqual(cam.call(0xC03A6DD8), 0)
        cam.put(CANV, st['pid'])
        self.assertEqual(cam.call(0xC03A6DD8), 1, 'the CinemaDNG record pid is still raw movie')

    def test_cinema_dng_hooks_stay_idle_for_a_mov_pick(self):
        cam = live()
        cam.standby()
        cam.rec()
        native = T.WORK + 0x6000
        cam.stub(native, 'NATIVE_RATE')
        ven = T.MEM + cam.fn('ap_sizes_t', 7)
        cam.put(ven + 16 * 88 + 17 * 4, native)
        out = T.WORK + 0x6100
        cam.call(0xC00C9BD0, out)
        self.assertEqual(struct.unpack('<2I', cam.mu.mem_read(out, 8)), (30000, 1001), 'recrate: native')
        st = cam.status()
        self.assertEqual((st['recrates'], st['rec_bits'], st['first_arms']), (0, 0, 0))
        picked = cam.w(cam.off(11))
        self.assertEqual(picked, 0x200 | (st['cur'] + 1), 'picked = MOV, never the CinemaDNG record')
        # BlackLevel bits: the firmware's own
        obj = 0xC3E09000
        cam.put(obj + 0x24, 0)
        from unicorn.arm_const import UC_ARM_REG_SP
        cam.mu.reg_write(UC_ARM_REG_R0, obj)
        cam.mu.reg_write(UC_ARM_REG_SP, T.STACK - 0x2004)
        cam.mu.emu_start(0xC02CA1BC, 0xC02CA1C4, count=10000)
        self.assertEqual(cam.r(UC_ARM_REG_R0), 12)
        self.assertEqual(cam.status()['blacks'], 0)


class CheckTests(unittest.TestCase):
    """ap_mov_check: the UI's question (is MOV possible for this recipe?) without a commit"""

    def check(self, cam, sel, fmt):
        cam.mu.mem_write(T.WORK + 0x2000, T.sel_bytes(sel, fmt=fmt))
        rc = cam.fn('ap_mov_check', T.MEM, T.WORK + 0x2000, T.WORK + 0x2100)
        return rc, ctypes.c_int32(cam.w(T.WORK + 0x2100)).value

    def test_check_agrees_with_the_commit(self):
        cam = MovCam()
        cam.init()
        for args, out, sfx in ((UHD_FULL[0], 1, '30'), (UHD_FULL[0], 2, '30'), (CASES['C2'][0], 2, '60'),
                               ((4032, 2268, 3840, 2160, '1x1', 14), 1, '30'), (UHD_FULL[0], 1, '50')):
            sel = sel_at(args, sfx)
            rc, d = self.check(cam, sel, out)
            c2 = MovCam(size=OUT[out], sfx=sfx)
            c2.init()
            self.assertEqual((rc, d), (c2.apply(sel, fmt=out), c2.detail()) if rc else (T.AP_OK, 0), (args, out, sfx))
        self.assertEqual(cam.status()['commits'], 0, 'no commit, no LV reload')
        self.assertEqual(self.check(cam, sel_at(UHD_FULL[0], '30'), 0)[0], AP_E_MOV)


# ---- mutation check: each mutant must make a test fail (the tests can fail) ----
# Not listed (equivalent, they cannot fail any test by construction):
#   - round half-up for half-even in core_mov_plan: H * 1024 / z is never k + 1/2 for 1025 <= z <= 1600 (a tie needs
#     2^11 | z), so the two roundings never differ;
#   - dropping `y >= x` in apc_mov_ppm_ok: the VMAX floor makes the sensor never slower than the carrier;
#   - dropping `s->mov` in H_MOVSBY's test: ap_mov_key_ok tests it again.
MUTANTS = [
    ('ap.c', 'if (ap_mov_rec(A, s, f[6])) {', 'if (s && s->mov) {', 'RouteTests'),
    ('ap.c', '    return pid == s->spid || pid == s->mpid;', '    return 1; (void)pid;', 'RouteTests'),
    ('ap.c', '    return pid == s->spid || pid == s->mpid;', '    return pid == s->spid;', 'RouteTests'),
    ('ap.c', "if (!s || !s->mov || !key || (key & 3u) || AP_B8(key + KY_CDNG)) return 0;",
     "if (!s || !s->mov || !key || (key & 3u)) return 0;", 'RouteTests'),
    ('ap.c', '!AP_B8(key + KY_EIS) && !AP_B8(key + KY_CROP) && !AP_B8(key + KY_C25) && !AP_B8(key + KY_C26) &&',
     '!AP_B8(key + KY_EIS) && !AP_B8(key + KY_CROP) && !AP_B8(key + KY_C25) &&', 'RouteTests'),
    ('ap.c', 'AP_W(key + KY_RATE) == s->mrate &&', '', 'RouteTests'),
    ('ap.c', 'if (!key || (key & 3u) || !(AP_B8(key + KY_C25) | AP_B8(key + KY_C26) | AP_B8(key + KY_C45))) return 0;',
     'if (!key || (key & 3u)) return 0;', 'RouteTests'),
    ('ap.c', '        if (!ap_mov_rec(A, s, key)) return 0;                        /* stock readout running: the stock route */\n', '', 'RouteTests'),
    ('ap.c', 'if (s->mov && s->sby && ap_mov_key_ok(s, f[6])) {', 'if (s->mov && s->sby) {', 'RouteTests'),
    ('ap.c', '        if (s && ap_fmt_mov()) {                                     /* the stock format MOV only',
     '        if (s) {                                     /* the stock format MOV only', 'RouteTests'),
    ('ap.c', 'if (s->valid && s->mov && f[1] == (u32)(uintptr_t)s->msentry) r = 1;', '', 'FirmwareTests'),
    ('ap.c', 'if (s->valid && s->mov && f[1] == (u32)(uintptr_t)s->mentry) { r = 1; A->mov_v5++; }',
     'if (s->valid && s->mov && f[1] == (u32)(uintptr_t)s->mentry) { A->mov_v5++; }', 'FirmwareTests'),
    ('ap.c', 'if (m) { f[1] = m->mbase; return 1; }', 'if (m) { f[1] = m->mbase + 4u; return 1; }', 'CommitTests'),
    ('ap.c', 's->mbase = AP_W(AP_MAPPING + 4u * s->mbpid);', 's->mbase = AP_W(AP_MAPPING + 4u * 101u);', 'CommitTests'),
    ('ap.c', 'if (m->mmask[i >> 5] >> (i & 31u) & 1u) AP_W(c + 4u * i) = m->mov_w[i];',
     'if (m->mmask[i >> 5] >> (i & 31u) & 1u) AP_W(c + 4u * i) = m->mov_w[i] + (i == 3u);', 'CommitTests'),
    ('ap.c', 'if (c && ap_slot_mpid(A, AP_W(c))) { f[0] = 0; return 1; }', '', 'FirmwareTests'),
    ('ap.c', '            A->picked = 0x200u | ((A->cur & 1u) + 1u); A->pick_bits = 0; A->mov_picks++;\n            e = (u32)',
     '            A->picked = (A->cur & 1u) + 1u; A->pick_bits = 0; A->mov_picks++;\n            e = (u32)', 'FirmwareTests'),
    ('ap.c', 'if (AP_B8(st + 0xACu) || AP_W(AP_HDMI_FLAG) == 1u || AP_B8(st + 0x184u) || AP_W(st + 0x180u)) return AP_MOV_D_ROUTE;',
     'if (AP_B8(st + 0xACu) || AP_B8(st + 0x184u) || AP_W(st + 0x180u)) return AP_MOV_D_ROUTE;', 'CommitTests'),
    ('ap.c', 'if (AP_B8(st + 0xACu) || AP_W(AP_HDMI_FLAG) == 1u || AP_B8(st + 0x184u) || AP_W(st + 0x180u)) return AP_MOV_D_ROUTE;',
     'if (AP_B8(st + 0xACu) || AP_W(AP_HDMI_FLAG) == 1u || AP_B8(st + 0x184u)) return AP_MOV_D_ROUTE;', 'CommitTests'),
    ('ap.c', 'if (fmt < 1u || fmt > 2u || AP_W(st + 0x00u) != w || AP_W(st + 0x04u) != h) return AP_MOV_D_SIZE;',
     'if (fmt < 1u || fmt > 2u || AP_W(st + 0x00u) != w) return AP_MOV_D_SIZE;', 'CommitTests'),
    ('ap.c', '    if (AP_B8(st + 0x33Du)) return AP_MOV_D_EIS;\n', '', 'CommitTests'),
    ('ap.c', '    if (AP_W(st + 0x334u) == 1u) return AP_MOV_D_CROP;\n', '', 'CommitTests'),
    ('ap_calc.c', '    u64 v = apc_div((u64)CD_CLK * cr->den, (u64)hm * cr->num);',
     '    u64 v = apc_div((u64)CD_CLK * cr->den + (u64)hm * cr->num - 1u, (u64)hm * cr->num);', 'CommitTests'),
    ('ap_calc.c', '    if (bits) return (int)(m->why = APC_MOV_E_BITS);', '', 'CommitTests'),
    ('ap_calc.c', '    if (hbin != 1 || vbin != 1) return (int)(m->why = APC_MOV_E_CRCT);', '', 'CommitTests'),
    ('ap_calc.c', '    if (out == CORE_MOV_UHD && o->rank > 2997u) return (int)(m->why = APC_MOV_E_CARRIER);', '', 'CommitTests'),
    ('ap_calc.c', '(y - x) * APC_MOV_PPM_DEN <= (u64)APC_MOV_PPM_NUM * x;', '(y - x) * APC_MOV_PPM_DEN <= (u64)APC_MOV_PPM_NUM * x / 2u;',
     'CommitTests'),
    ('ap.c', "name[0] = sel->fmt == 2u ? 'F' : 'U';", "name[0] = 'U';", 'CommitTests'),
    ('ap.c', 'if ((sel->fmt != 0u) != (((ap_fw1)AP_GET_FMT)(obj) != 0u) || sel->fmt > 2u) {',
     'if (sel->fmt > 2u) {', 'CommitTests'),
    ('ap.c', '    if (A->picked & 0x200u) return;                          /* 2026-11-30: a MOV take has no RAW first frame */\n',
     '', None),        # documented, not caught offline: no MOV ContSet_Adr1 call is emulated (README 沒測什麼)
    ('../core/core.c', '    for (int z = 1025; z <= 1600; z++) {', '    for (int z = 1025; z <= 3200; z++) {', 'FormulaTests'),
    ('../core/core.c', '        if (cw < o->vis_w + 16 || ch < o->vis_h + 10) { o->why = MOV_WHY_MARGIN; return CORE_E_MOV; }\n', '',
     'FormulaTests'),
    ('../core/core.c', '    if (200 * (d < 0 ? -d : d) >= 16 * (i64)H) { o->why = MOV_WHY_ASPECT; return CORE_E_MOV; }',
     '    if (400 * (d < 0 ? -d : d) >= 16 * (i64)H) { o->why = MOV_WHY_ASPECT; return CORE_E_MOV; }', 'FormulaTests'),
    ('../core/core.c', 'int rw = out == CORE_MOV_FHD ? 1944 : 3888, rh = out == CORE_MOV_FHD ? 1093 : 2184;',
     'int rw = out == CORE_MOV_FHD ? 1944 : 3888, rh = out == CORE_MOV_FHD ? 1093 : 2183;', 'FormulaTests'),
]


def mutate():
    bad = []
    core = HERE.parent / 'core'
    only = [int(x) for a in sys.argv if a.startswith('--only=') for x in a[7:].split(',')]
    for i, (fname, old, new, test) in enumerate(MUTANTS):
        if only and i not in only:
            continue
        if test is None:
            print(f'mutant {i:2d} not run (documented as not caught offline)')
            continue
        t = pathlib.Path(tempfile.mkdtemp(prefix='mov-mut-'))
        (t / 'apply').mkdir()
        shutil.copytree(core, t / 'core', ignore=shutil.ignore_patterns('build', '__pycache__'))
        for f in ('ap.c', 'ap_calc.c', 'ap.h', 'pb_glyph.h', 'pb_glyph.py', 'pb_page.h', 'build_apply.py',
                  'test_apply.py', 'test_mov.py'):
            if (HERE / f).exists():
                shutil.copy(HERE / f, t / 'apply' / f)
        tgt = t / 'apply' / fname
        src = tgt.read_text()
        if src.count(old) != 1:
            print(f'mutant {i:2d} text not found once'); bad.append(i); continue
        tgt.write_text(src.replace(old, new))
        # the copy's core: build_apply reads CORE from SL_ROOT; point a private root at the copied core
        root = t / 'root'
        (root / 'projects' / 'sensorlab-imx410').mkdir(parents=True)
        (root / 'projects' / 'sensorlab-imx410' / 'core').symlink_to(t / 'core')
        for d in ('fpSup', 'out', 'research'):
            (root / d).symlink_to(T.ROOT / d)
        for d in ('imx410-lab', 'isp-lab', 'qs-container', 'open-gate'):
            if (T.ROOT / 'projects' / d).exists():
                (root / 'projects' / d).symlink_to(T.ROOT / 'projects' / d)
        env = dict(os.environ, SL_ROOT=str(root), PYTHONPYCACHEPREFIX=tempfile.mkdtemp(prefix='mov-pyc-'))
        r = subprocess.run([sys.executable, '-B', '-m', 'unittest', f'test_mov.{test}'], cwd=t / 'apply',
                           capture_output=True, text=True, env=env)
        ok = r.returncode != 0 and re.search(r'Ran [1-9]', r.stderr) and 'Error' not in r.stderr.split('Traceback')[0][:0]
        print(f'mutant {i:2d} {test:16s} {"caught" if ok else "SURVIVED"}  {new[:50]!r}')
        if not ok:
            bad.append(i)
        shutil.rmtree(t, ignore_errors=True)
    print('all caught' if not bad else f'survived: {bad}')
    return 1 if bad else 0


if __name__ == '__main__':
    if '--mutate' in sys.argv:
        sys.exit(mutate())
    unittest.main()
