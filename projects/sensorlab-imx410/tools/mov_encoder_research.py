#!/usr/bin/env python3
"""MOV encoder / muxer limits for Sensor Lab (notes/MOV_DESIGN.md section 10).  OFFLINE ONLY.

Question (Bei 11-30): whatever CDNG can select (DC crop, RES, FPS, bits, EIS, CROP), can MOV do it too?
MOV_DESIGN v1 copied stock limits (UHD / FHD only, stock carriers, no EIS).  This tool checks which of those limits are
in code that runs for every MOV take, and what that code does with non-stock values.

It runs ORIGINAL firmware routines from out/MAIN_c0000000.bin under unicorn (no patched instruction or table).
Every routine that may execute is listed in RUN; every routine it calls that is not in RUN must be in STUBS, or the
run stops with an error.  The assert routine C0011100 is a stub that records the assert and stops: on the camera it
prints "Assertion failed" and spins forever (a freeze).  Nothing here builds for the camera or touches USB.

  a. the size chain:   movie-size table C0742228 (SetMovRecSize -> W x H, read by MenuItemMovieRecSize::v3 C00A81E8)
                       -> LV size key C0437B48 (DCI4K / UHD / HD / else FHD)
                       -> MOV quality table C0B9BA08, looked up by C0388680 (W, rate, ALL-I / GOP)
  b. the rate chain:   app rate enum -> SDK enum C06B1780 -> SDK rate C0725A38 (table C2EF6AA4)
                       -> muxer timescale C0720C78, 1000 / 1001 C071E700, mvhd / mdhd duration C071E728 (C2EF5050)
  c. the codec driver: mode selector C070D858, H.264 level code C070C098 (register 300C020C bits 9..12),
                       per-MB budget C070BE68 (300C0208 bits 8..15), SAR code C070C7B0 (300C020C bits 13..15),
                       W/H-dependent work buffers C070E8D8 (recon / ref) and C070E988 (stream)
  d. EIS and CROP:     what the stock EIS / CROP keys change in the MOV canvas (from the pinned mov_profiles.json of
                       validation/20261130-mov-research, which was made by tools/mov_research.py)

  python3 -B tools/mov_encoder_research.py [--out validation/20261130-mov-encoder]
"""
import argparse
import hashlib
import json
import pathlib
import re
import struct
from fractions import Fraction

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm_const as R

HERE = pathlib.Path(__file__).resolve().parent
PROJ = HERE.parent
ROOT = PROJ.parents[1]
IMAGE = ROOT / 'out' / 'MAIN_c0000000.bin'
DECOMP = ROOT / 'out' / 'decomp' / 'full'
PROFILES = PROJ / 'validation' / '20261130-mov-research' / 'mov_profiles.json'
PROFILES_SHA = None                       # filled at run time, written to the JSON
B = 0xC0000000

# ------------------------------------------------------------------------------------------------ what may execute
# address: (thumb, what it is).  Only these run as firmware code.
RUN = {
    0xC0388680: (False, 'MOV quality-table lookup (W, rate, ALL-I/GOP) -> row of C0B9BA08'),
    0xC06B1780: (False, 'XC_MovClass: app rate enum -> SDK rate enum (asserts on 5 and > 11)'),
    0xC0437B48: (False, 'XC_LiveViewConfigurator::v1: size part of the LV key from key W x H'),
    0xC043CAF0: (False, 'XC_LiveViewConfiguratorW71c1::v2: rate part of the LV key'),
    0xC0725A38: (True, 'SDK rate enum -> rate x 100 (table C2EF6AA4)'),
    0xC0720C78: (True, 'muxer: SDK rate enum -> timescale'),
    0xC071E700: (True, 'muxer: SDK rate enum -> 1 = integer rate (x1000), 0 = NTSC (x1001)'),
    0xC071E728: (True, 'muxer: SDK rate enum -> rate x 1000 (table C2EF5050)'),
    0xC070D858: (True, 'codec mode selector (0 or 5) by W, H, rate'),
    0xC0709158: (True, 'wrapper -> C070D858'),
    0xC07092C8: (True, 'rate x 100 -> rate x 1000'),
    0xC070C098: (True, 'H.264 level code -> 300C020C bits 9..12'),
    0xC070BE68: (True, 'per-MB budget -> 300C0208 bits 8..15'),
    0xC070C7B0: (True, 'VUI SAR code -> 300C020C bits 13..15'),
    0xC070E8D8: (True, 'work buffer: recon / reference tiles by W, H'),
    0xC070E988: (True, 'work buffer: stream buffer by W, H, rate, GOP'),
}
STUBS = {
    0xC0011100: 'assert (camera: "Assertion failed" then spins forever) -> recorded, run stopped',
    0xC0019DC0: 'logger instance -> 0',
    0xC0019FD8: 'log line -> recorded',
    0xC01F578C: 'strncpy(dst, src, n) -> done in Python, src string recorded',
    0xC0015A00: '64-bit unsigned divide (r0:r1 / r2:r3) -> done in Python',
}
STOP = 0x10010000
STACK = 0x1000FF00
SCR = 0x20000000


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def function_starts():
    """function start addresses from the Ghidra export (only the addresses are used: to bound each RUN routine)"""
    starts = set()
    for f in sorted(DECOMP.glob('blk_*.c')):
        for m in re.finditer(r'^/\* ==== \S+ @ ([0-9a-f]{8}) ==== \*/', f.read_text(errors='replace'), re.M):
            starts.add(int(m.group(1), 16))
    return sorted(starts)


class Fw:
    def __init__(self):
        self.img = IMAGE.read_bytes()
        starts = function_starts()
        self.ranges = []
        for a in RUN:
            i = starts.index(a)
            self.ranges.append((a, starts[i + 1]))
        self.uc = uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        size = (len(self.img) + 0xFFFF) & ~0xFFFF
        uc.mem_map(B, size)
        uc.mem_write(B, self.img)
        uc.mem_map(B + size, 0xC4000000 - (B + size))          # RAM above the image (globals such as C38D610C)
        uc.mem_map(0x300C0000, 0x1000)                          # codec MMIO
        uc.mem_map(0x10000000, 0x11000)                         # stack + STOP
        uc.mem_map(SCR, 0x10000)
        uc.hook_add(UC_HOOK_CODE, self._code)
        self.reset()

    def reset(self):
        self.uc.mem_write(0x300C0000, bytes(0x1000))
        self.uc.mem_write(SCR, bytes(0x10000))
        self.events, self.asserted, self.done = [], None, False

    def u32(self, a):
        return struct.unpack('<I', self.uc.mem_read(a, 4))[0]

    def put(self, a, *v):
        self.uc.mem_write(a, struct.pack(f'<{len(v)}I', *[x & 0xFFFFFFFF for x in v]))

    def cstr(self, a):
        o = a - B
        return self.img[o:self.img.index(b'\0', o)].decode()

    def _code(self, uc, a, size, _):
        if a == STOP:
            self.done = True
            uc.emu_stop()
            return
        a &= ~1
        if any(lo <= a < hi for lo, hi in self.ranges):
            return
        if a not in STUBS:
            raise AssertionError(f'unlisted firmware code at {a:08x}')
        r = [uc.reg_read(getattr(R, f'UC_ARM_REG_R{i}')) for i in range(4)]
        res0, res1 = 0, None
        if a == 0xC0011100:
            self.asserted = dict(file=self.cstr(r[0]), line=r[1])
            self.done = True
            uc.emu_stop()
            return
        if a == 0xC0019FD8:
            self.events.append(dict(log=[f'{x:#x}' for x in r]))
        elif a == 0xC01F578C:
            s = self.cstr(r[1]) if B <= r[1] < 0xC3000000 else ''
            uc.mem_write(r[0], s.encode()[:max(r[2] - 1, 0)] + b'\0')
            self.events.append(dict(strncpy=s))
            res0 = r[0]
        elif a == 0xC0015A00:
            n, d = r[0] | r[1] << 32, r[2] | r[3] << 32
            q = n // d
            res0, res1 = q & 0xFFFFFFFF, q >> 32
        uc.reg_write(R.UC_ARM_REG_R0, res0)
        if res1 is not None:
            uc.reg_write(R.UC_ARM_REG_R1, res1)
        uc.reg_write(R.UC_ARM_REG_PC, uc.reg_read(R.UC_ARM_REG_LR))

    def call(self, fn, *args):
        thumb = RUN[fn][0]
        self.done = False
        for n in range(13):
            self.uc.reg_write(getattr(R, f'UC_ARM_REG_R{n}'), 0x55550000 + n if 4 <= n <= 11 else 0)
        self.uc.reg_write(R.UC_ARM_REG_SP, STACK)
        self.uc.reg_write(R.UC_ARM_REG_LR, STOP)
        self.uc.reg_write(R.UC_ARM_REG_CPSR, 0x13)
        for i, v in enumerate(args):
            if i < 4:
                self.uc.reg_write(getattr(R, f'UC_ARM_REG_R{i}'), v & 0xFFFFFFFF)
            else:
                self.put(STACK + 4 * (i - 4), v)
        self.uc.emu_start(fn | (1 if thumb else 0), STOP + 4, count=200000)
        assert self.done, f'instruction limit in {fn:08x} at {self.uc.reg_read(R.UC_ARM_REG_PC):08x}'
        if self.asserted:
            return None
        assert self.uc.reg_read(R.UC_ARM_REG_SP) == STACK, f'{fn:08x}: stack not restored'
        for n in range(4, 12):
            assert self.uc.reg_read(getattr(R, f'UC_ARM_REG_R{n}')) == 0x55550000 + n, f'{fn:08x}: r{n} clobbered'
        return self.uc.reg_read(R.UC_ARM_REG_R0)


# ------------------------------------------------------------------------------------------------ constants
APP_RATE = {1: Fraction(24000, 1001), 2: Fraction(24), 3: Fraction(25), 4: Fraction(30000, 1001), 6: Fraction(48),
            7: Fraction(50), 8: Fraction(60000, 1001), 9: Fraction(100), 10: Fraction(120000, 1001),
            11: Fraction(240000, 1001)}           # app enum -> rate, from the LV-key strings and the SDK table (both checked below)
H264_LEVEL = {1: '1.1', 2: '1.2', 3: '1.3', 4: '2', 5: '2.1', 6: '2.2', 7: '3', 8: '3.1', 9: '3.2', 10: '4', 11: '4.1',
              12: '4.2', 13: '5', 14: '5.1', 15: '5.2'}   # the code's MaxFS / MaxMBPS / MaxBR thresholds = ITU-T H.264 Table A-1
LEVEL_LIMITS = {'5.1': (36864, 983040), '5.2': (36864, 2073600), '6': (139264, 4177920)}   # (MaxFS MBs, MaxMBPS), Table A-1
LEVEL_TEST_BITRATE = None                 # --mutate level only
STOCK_MAX_MBPS = None                     # computed: max over the stock quality-table rows


def mbs(w, h):
    return ((w + 15) // 16) * ((h + 15) // 16)


# ------------------------------------------------------------------------------------------------ a. size chain
def size_chain(fw):
    img = fw.img
    t = struct.unpack_from('<6I', img, 0xC0742228 - B)
    movsize = [dict(set_mov_rec_size=t[0], W=t[1], H=t[2]), dict(set_mov_rec_size=t[3], W=t[4], H=t[5])]
    assert fw.cstr(0xC0742240) == 'Invalid MovSize'
    keys = {}
    for w, h in SIZES:
        fw.reset()
        fw.put(SCR + 0x100, 0, 0, w, h)               # p3 + 8 = W, p3 + 0xC = H
        fw.call(0xC0437B48, 0, SCR, SCR + 0x100)
        keys[f'{w}x{h}'] = fw.uc.mem_read(SCR, 8).split(b'\0')[0].decode()
    rate_key = {}
    for e in range(0, 14):
        fw.reset()
        fw.put(SCR + 0x100, 0, 0, 0, 0, e)            # p3 + 0x10 = rate enum
        r = fw.call(0xC043CAF0, 0, SCR, SCR + 0x100)
        rate_key[e] = 'ASSERT' if fw.asserted else fw.uc.mem_read(SCR, 8).split(b'\0')[0].decode()
    rows = []
    for i in range(26):
        w = struct.unpack_from('<9I', img, 0xC0B9BA08 - B + 36 * i)
        rows.append(dict(row=i, W=w[0], H=w[1], cls=w[2], rate_enum=w[3], rate_enum_2=w[4], gop_code=w[5],
                         w6=w[6], w7=w[7], bitrate_kbps=w[8], half='ALL-I' if i < 13 else 'GOP'))
    return dict(movie_size_table=dict(address='0xC0742228', reader='MenuItemMovieRecSize::v3 C00A81E8 (HDMI: copies '
                                      'user setting [0xE8]/[0xE9] instead)', rows=movsize),
                lv_size_key=keys, lv_rate_key=rate_key, quality_table=dict(address='0xC0B9BA08', rows=rows))


def quality_lookup(fw, w, h, q, rate):
    fw.reset()
    fw.put(SCR + 0x200, w, h, 0, 0, q, rate)
    r = fw.call(0xC0388680, 0, SCR + 0x200)
    if fw.asserted:
        return dict(result='ASSERT (freeze)', at=f"{fw.asserted['file']}:{fw.asserted['line']}")
    row = (r - 0xC0B9BA08) // 36
    w9 = struct.unpack_from('<9I', fw.img, r - B)
    return dict(result='fallback row 6 + log' if fw.events else 'match', row=row, row_W=w9[0], row_H=w9[1],
                row_rate_enum=w9[3], row_rate_enum_2=w9[4], bitrate_kbps=w9[8], logged=bool(fw.events))


# ------------------------------------------------------------------------------------------------ b. rate chain
def rate_chain(fw):
    app = {}
    for e in range(0, 14):
        fw.reset()
        r = fw.call(0xC06B1780, e)
        app[e] = 'ASSERT (freeze)' if fw.asserted else r
    sdk = {}
    for s in range(0, 12):
        fw.reset()
        r100 = fw.call(0xC0725A38, s)
        ts = fw.call(0xC0720C78, s)
        integer = fw.call(0xC071E700, s)
        r1000 = fw.call(0xC071E728, s)
        sdk[s] = dict(rate_x100=r100, timescale=ts, sample_delta=1000 if integer else 1001,
                      mux_rate_x1000=r1000, mux_fps=round(ts / (1000 if integer else 1001), 5))
    # cross-checks: app enum -> SDK enum -> rate equals the LV-key string's rate
    for e, f in APP_RATE.items():
        s = app[e]
        assert abs(sdk[s]['rate_x100'] / 100 - float(f)) < 0.01, (e, s)
        assert abs(sdk[s]['mux_fps'] - float(f)) < 1e-3, (e, s, sdk[s])
    return dict(app_to_sdk=app, sdk=sdk,
                note='the SDK has exactly these 11 rates; C0725A38 returns 0 for anything else; the muxer timescale '
                     'switch C0720C78 falls back to 30000')


# ------------------------------------------------------------------------------------------------ c. codec driver
def codec(fw, w, h, rate100, bitrate_kbps, gop_code):
    fw.reset()
    mode = fw.call(0xC070D858, w, h, rate100)
    fw.reset()
    fw.call(0xC070C098, w, h, rate100, bitrate_kbps)
    lvl = (fw.u32(0x300C020C) >> 9) & 0xF
    fw.reset()
    fw.call(0xC070BE68, w, h, rate100, mode)
    budget = (fw.u32(0x300C0208) >> 8) & 0xFF
    fw.reset()
    fw.put(SCR + 0x300, 0, 0)
    fw.call(0xC070E8D8, 0, w, h, 0, 0, SCR + 0x300, SCR + 0x304)
    recon, ref = fw.u32(SCR + 0x300), fw.u32(SCR + 0x304)
    sdk_rate = SDK_OF_RATE100.get(rate100, 0)
    fw.reset()
    fw.call(0xC070E988, 0, w, h, 0, 0, sdk_rate, gop_code, SCR + 0x308)
    stream = fw.u32(SCR + 0x308)
    return dict(codec_mode=mode, level_code=lvl, level=H264_LEVEL.get(lvl, 'none (code 0)'), mb_budget=budget,
                recon_bytes=recon, ref_bytes=ref, stream_buffer_bytes=stream, frame_bytes_yuv422=w * h * 2,
                wh_dependent_bytes=recon + ref + stream + w * h * 2)


def sar(fw):
    out = []
    for w, h in [(1440, 1080), (640, 480), (720, 576), (720, 480), (640, 576), (2880, 2160), (3840, 2160),
                 (1920, 1080)]:
        for flag in (0, 1):
            fw.reset()
            fw.call(0xC070C7B0, w, h, flag)
            c = (fw.u32(0x300C020C) >> 13) & 7
            if c or (w, h) in ((2880, 2160), (3840, 2160)):
                out.append(dict(W=w, H=h, flag_16x9=flag, sar_code=c))
    return out


# ------------------------------------------------------------------------------------------------ d. EIS / CROP
def eis_crop():
    d = json.loads(PROFILES.read_text())['profiles']['general']['entries']
    g = {e['key']: e for e in d}
    eis, crop = [], []
    for k, e in g.items():
        m = re.match(r'(UHD|FHD)(\d+(?:_98)?)(EIS)?(CROP)?$', k)
        if not m:
            continue
        base = m.group(1) + m.group(2)
        if m.group(3) and not m.group(4):
            a = g[base]
            ch = {o: (a['canvas'][o], e['canvas'][o]) for o in a['canvas'] if a['canvas'][o] != e['canvas'][o]}
            eis.append(dict(key=k, base=base, same_mode=a['mode'] == e['mode'], changed=sorted(ch),
                            visible=(e['canvas']['0x20'], e['canvas']['0x28']),
                            ratio=(round(e['canvas']['0x20'] / a['canvas']['0x20'], 4),
                                   round(e['canvas']['0x28'] / a['canvas']['0x28'], 4)),
                            flags={o: e['canvas'][o] for o in ('0x48', '0x4c', '0x54', '0xa0')}))
        if m.group(4) and not m.group(3):
            a = g[base]
            ch = sorted(o for o in a['canvas'] if a['canvas'][o] != e['canvas'][o])
            crop.append(dict(key=k, base=base, base_mode=a['mode'], crop_mode=e['mode'],
                             crop_window=(e['mode_row']['W'], e['mode_row']['H'], e['mode_row']['hbin']),
                             crop_flag=e['mode_row']['crop'], changed=ch))
    geo = {'0x0c', '0x10', '0x20', '0x28', '0x60', '0xd0', '0xd8', '0xe0', '0xf4', '0xf8', '0xfc', '0x100'}
    return dict(eis=eis, crop=crop,
                eis_rule=all(x['same_mode'] and set(x['changed']) <= {'0x20', '0x28', '0x48', '0x4c', '0x54', '0xa0'}
                             and x['ratio'][0] == 0.8 for x in eis),
                crop_rule=all(set(x['changed']) <= geo for x in crop))


# ------------------------------------------------------------------------------------------------ e. LV budget
LV_CASES = {   # name: (window W, H, raster W, H, visible W, H, zoom, cut, output W, H); base canvas = stock UHD30 (pid 101)
    'stock UHD30 (pid 101 as is)': None,
    '6K 6048x3402: window 6064x3412, cut raster 6064x3412': (6064, 3412, 6064, 3412, 6048, 3402, 1023, 1, 6048, 3402),
    'DCI 4096x2160: window 6064x3198, z 1508, raster 4120x2172': (6064, 3198, 4120, 2172, 4096, 2160, 1508, 0, 4096,
                                                                   2160),
    '2.39 3840x1608: window 6064x2538, z 1595, raster 3896x1629': (6064, 2538, 3896, 1629, 3840, 1608, 1595, 0, 3840,
                                                                    1608),
}


def lv_budget():
    """FUN_c0435428 + FUN_c0435588 (LV buffer bytes for a canvas and an output size), through mov_research.Fw, on
    hand-made canvases.  The kind-3 maximum (79 100 656 B) is what the LV configurator ctor stores at boot."""
    import sys
    sys.path.insert(0, str(HERE))
    import mov_research as M                                  # noqa: E402  (builds the apply unit: about 1 s)
    fw = M.Fw()
    g = {e['key']: e for e in json.loads(PROFILES.read_text())['profiles']['general']['entries']}
    cv0 = [g['UHD30']['canvas'][f'{4 * i:#04x}'] for i in range(65)]
    cv0 = [M.fbits(v) if 4 * i in M.FLOATS else v for i, v in enumerate(cv0)]
    out = {}
    for name, c in LV_CASES.items():
        cv = list(cv0)
        size = (3840, 2160)
        if c:
            ww, wh, rw, rh, vw, vh, z, cut, ow, oh = c
            for off, v in ((0xF4, ww), (0xF8, wh), (0x0C, rw), (0x10, rh), (0x20, vw), (0x28, vh), (0x60, z),
                           (0xD0, z), (0xD8, rw if cut else 0), (0xE0, rh if cut else 0)):
                cv[off // 4] = v
            size = (ow, oh)
        out[name] = fw.lv_bytes(cv, 101, size)['total']
    return dict(bytes=out, kind3_max_at_boot=79100656,
                over_kind3_max={k: v > 79100656 for k, v in out.items()})


# ------------------------------------------------------------------------------------------------ cases
SIZES = [(3840, 2160), (1920, 1080), (4096, 2160), (1280, 720), (6048, 3402), (3840, 1608), (4096, 1716),
         (3240, 2160), (3840, 2560), (2880, 2160), (1920, 800)]
SDK_OF_RATE100 = {1498: 0, 2397: 1, 2400: 2, 2500: 3, 2997: 4, 4800: 5, 5000: 6, 5994: 7, 10000: 8, 11988: 9,
                  23976: 10}
# (W, H, app rate enum or a non-enum rate, quality half 0 = ALL-I / 1 = GOP)
CASES = [
    ('stock UHD 29.97', 3840, 2160, 4), ('stock UHD 23.98', 3840, 2160, 1), ('stock FHD 29.97', 1920, 1080, 4),
    ('stock FHD 59.94', 1920, 1080, 8), ('stock FHD 119.88', 1920, 1080, 10),
    ('UHD 48', 3840, 2160, 6), ('UHD 59.94', 3840, 2160, 8),
    ('FHD 239.76', 1920, 1080, 11), ('HD 239.76', 1280, 720, 11),
    ('DCI 4096x2160 23.98', 4096, 2160, 1), ('DCI 4096x2160 25', 4096, 2160, 3), ('DCI 4096x2160 29.97', 4096, 2160, 4),
    ('6K 6048x3402 23.98', 6048, 3402, 1), ('6K 6048x3402 29.97', 6048, 3402, 4),
    ('2.39 3840x1608 29.97', 3840, 1608, 4), ('2.39 3840x1608 48', 3840, 1608, 6),
    ('2.39 4096x1716 23.98', 4096, 1716, 1),
    ('3:2 3240x2160 29.97', 3240, 2160, 4), ('3:2 3840x2560 23.98', 3840, 2560, 1),
    ('4:3 anamorphic 2880x2160 29.97', 2880, 2160, 4), ('2.4 FHD 1920x800 59.94', 1920, 800, 8),
    ('FHD 43.665 (not an SDK rate)', 1920, 1080, None),
]


def run_cases(fw, sdkmap, appmap):
    global STOCK_MAX_MBPS
    rows = [struct.unpack_from('<9I', fw.img, 0xC0B9BA08 - B + 36 * i) for i in range(26)]
    stock_mbps = []
    for r in rows:
        s = appmap[r[3]]
        stock_mbps.append(mbs(r[0], r[1]) * sdkmap[s]['rate_x100'] / 100)
    STOCK_MAX_MBPS = max(stock_mbps)
    stock_uhd = None
    out = []
    for name, w, h, e in CASES:
        c = dict(case=name, W=w, H=h, app_rate_enum=e)
        if e is None:
            c['rate'] = 43.665
            fw.reset()
            c['sdk_rate_of_43665'] = 'no SDK enum; C0725A38 returns 0 for an unknown enum, C0720C78 falls back to 30000'
            out.append(c)
            continue
        s = appmap[e]
        r100 = sdkmap[s]['rate_x100']
        c.update(rate=r100 / 100, sdk_rate_enum=s, timescale=sdkmap[s]['timescale'],
                 sample_delta=sdkmap[s]['sample_delta'])
        fw.reset()
        fw.put(SCR + 0x100, 0, 0, w, h)
        fw.call(0xC0437B48, 0, SCR, SCR + 0x100)
        c['lv_size_key'] = fw.uc.mem_read(SCR, 8).split(b'\0')[0].decode()
        c['quality_lookup'] = {q: quality_lookup(fw, w, h, qi, e) for qi, q in ((0, 'ALL-I'), (1, 'GOP'))}
        br = LEVEL_TEST_BITRATE or c['quality_lookup']['ALL-I'].get('bitrate_kbps', 438500)
        same = [r for r in rows[:13] if r[0] == w and r[1] == h and r[3] == e]
        gop5 = same[0][5] if same else 5
        c['codec_all_i'] = codec(fw, w, h, r100, br, gop5)
        c['mb_per_frame'] = mbs(w, h)
        c['mb_per_s'] = round(mbs(w, h) * r100 / 100)
        c['mb_per_s_vs_stock_max'] = round(c['mb_per_s'] / STOCK_MAX_MBPS, 3)
        c['level_5_1_maxfs_ok'] = mbs(w, h) <= LEVEL_LIMITS['5.1'][0]
        c['level_5_1_maxmbps_ok'] = c['mb_per_s'] <= LEVEL_LIMITS['5.1'][1]
        if name == 'stock UHD 29.97':
            stock_uhd = c['codec_all_i']['wh_dependent_bytes']
        out.append(c)
    for c in out:
        if 'codec_all_i' in c:
            c['wh_bytes_vs_stock_uhd'] = round(c['codec_all_i']['wh_dependent_bytes'] / stock_uhd, 3)
    return out, round(STOCK_MAX_MBPS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(PROJ / 'validation' / '20261130-mov-encoder'))
    ap.add_argument('--mutate', choices=('qtable', 'level'), help='prove the self-checks can fail: qtable = row 9 '
                    '(FHD 29.97 ALL-I) H 1080 -> 1088 in the emulator copy; level = C070C098 sees bitrate 20 Mbps')
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fw = Fw()
    if a.mutate == 'qtable':
        fw.uc.mem_write(0xC0B9BA08 + 36 * 9 + 4, struct.pack('<I', 1088))
    if a.mutate == 'level':
        global LEVEL_TEST_BITRATE
        LEVEL_TEST_BITRATE = 20000
    sc = size_chain(fw)
    rc = rate_chain(fw)
    # the LV-key rate strings agree with APP_RATE (e.g. 4 -> "30", 10 -> "120")
    want = {1: '23_98', 2: '24', 3: '25', 4: '30', 6: '48', 7: '50', 8: '60', 9: '100', 10: '120', 11: '240'}
    assert all(sc['lv_rate_key'][k] == v for k, v in want.items()), sc['lv_rate_key']
    cases, stock_max = run_cases(fw, rc['sdk'], rc['app_to_sdk'])
    # self-check against a real file: the stock FHD 29.97 ALL-I SPS says level_idc 51 (research/imaging-hw
    # h264-10bit-audit-20261015 report.json, A001_037 / A001_040); the driver must give level code 14 = 5.1 here.
    stock = [c for c in cases if c['case'].startswith('stock')]
    bad = [c['case'] for c in stock for q in c['quality_lookup'].values() if q['result'] != 'match']
    assert not bad, f'stock size x rate did not match its own quality-table row: {bad}'
    fhd30 = next(c for c in cases if c['case'] == 'stock FHD 29.97')
    assert fhd30['codec_all_i']['level'] == '5.1', fhd30
    ec = eis_crop()
    lvb = lv_budget()
    res = dict(
        sources={str(IMAGE.relative_to(ROOT)): sha(IMAGE), str(PROFILES.relative_to(ROOT)): sha(PROFILES),
                 'function_starts_from': 'out/decomp/full/blk_*.c (addresses only)'},
        executed={f'{k:#010x}': dict(thumb=v[0], what=v[1],
                                     rom_sha256=hashlib.sha256(fw.img[k - B:k - B + 64]).hexdigest()[:16])
                  for k, v in RUN.items()},
        stubs={f'{k:#010x}': v for k, v in STUBS.items()},
        size_chain=sc, rate_chain=rc, sar_codes=sar(fw), stock_max_mb_per_s=stock_max, cases=cases, eis_crop=ec, lv_budget=lvb)
    (out / 'mov_encoder.json').write_text(json.dumps(res, indent=1, default=str) + '\n')
    print('movie sizes:', sc['movie_size_table']['rows'])
    print('LV size key:', sc['lv_size_key'])
    print('app rate enum -> SDK:', rc['app_to_sdk'])
    print('stock max MB/s:', stock_max)
    for c in cases:
        if 'codec_all_i' not in c:
            print(f"{c['case']:32s} {c['sdk_rate_of_43665']}")
            continue
        q = c['quality_lookup']
        k = c['codec_all_i']
        print(f"{c['case']:32s} key {c['lv_size_key']:6s} ALL-I {q['ALL-I']['result'][:13]:13s} GOP "
              f"{q['GOP']['result'][:13]:13s} mode {k['codec_mode']} level {k['level']:13s} budget {k['mb_budget']:3d} "
              f"MB/s x{c['mb_per_s_vs_stock_max']:<5} WHbytes x{c['wh_bytes_vs_stock_uhd']}")
    print('SAR codes:', res['sar_codes'])
    print('EIS rule (same mode, visible x0.8, 4 flags):', ec['eis_rule'], ' CROP rule (geometry words only):',
          ec['crop_rule'])
    print('LV bytes:', lvb['bytes'], 'kind-3 max', lvb['kind3_max_at_boot'])
    print('wrote', out / 'mov_encoder.json')


if __name__ == '__main__':
    main()
