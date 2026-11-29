#!/usr/bin/env python3
"""MOV research for Sensor Lab (notes/MOV_DESIGN.md, MOV_FEASIBILITY.md section 4 steps 1-2).  OFFLINE ONLY.

Inputs: the real image out/MAIN_c0000000.bin under unicorn (through apply/test_apply.Cam: the real gather, the real
lookups, the SensorLab apply unit), the Ghidra export out/decomp/full/*.c (read as text), isp-lab's quality.py.
Nothing is built for the camera, nothing touches USB.

  a. every stock MOV profile (general table 0xC0BE4D50, non-EIS first; also the cfg[0x45] table 0xC0BE5050, the
     HdmiRec table 0xC0BE5150, the cfg[0x25] table 0xC0BE5610 and the standby table 0xC0BE4990 for the envelope):
     key, pid, mode, the mode's TIM / META rows (window, binning, bits, HMAX / VMAX, true rate), all 65 canvas words
  b. the YUV-pipe geometry rules (window -> zoom 0x60/0xD0 -> raster 0x0C/10 (+ cut 0xD8/E0) -> visible 0x20/28,
     output class 0x44), checked on every stock MOV profile; the stock envelope of each word
  c. consumers of canvas +0x44 / +0xF0 / +0x80 / +0x84 (canvas -> MovSigProcess cfg FUN_c0434ef8 -> ISP state
     FUN_c01d1630 -> getters -> callers, parsed from the decomp) and the pid class FUN_c043a1c8 (run under unicorn)
  d. candidate Sensor Lab readouts for MOV: the virtual mode the apply unit really builds, the MOV canvas it would
     need over a stock MOV base row, and every known limit it would break

  python3 -B tools/mov_research.py [--out validation/20261130-mov-research]
"""
import argparse
import hashlib
import json
import math
import pathlib
import re
import struct
import sys
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
PROJ = HERE.parent
sys.path.insert(0, str(PROJ / 'apply'))
import test_apply as T                                       # noqa: E402

Q = T.Q
B = 0xC0000000
CLK = T.CLK
DECOMP = T.ROOT / 'out' / 'decomp' / 'full'

TABLES = {                                   # name: (address, entries, searcher, how FUN_c043b988 / v3 gets there)
    'general': (0xC0BE4D50, 48, 0xC043CDB8, 'FUN_c043b988, cfg[0x25]=0, cfg[0x26]=0, cfg[0x45]=0 (bl at C043BB00)'),
    'cfg45': (0xC0BE5050, 16, 0xC043CE78, 'FUN_c043b988, cfg[0x45]!=0 (bl at C043BADC)'),
    'hdmirec': (0xC0BE5150, 48, 0xC043CDB8, 'FUN_c043b988, cfg[0x26]!=0, cfg[0x47]!=0 (bl at C043BA90)'),
    'cfg25': (0xC0BE5610, 32, 0xC043CD58, 'FUN_c043b988, cfg[0x25]!=0 (bl at C043BA54)'),
    'standby': (0xC0BE4990, 26, 0xC043CCF8, 'standby picker FUN_c043ccf8 (span 0x1A0 = 26 entries; AP_TABS in ap.c)'),
}
SITES = {   # candidate MOV hook sites and their stock words (checked against the image)
    'C043BB00': (0xC043BB00, 0xEB0004AC, 'bl FUN_c043cdb8(obj, 0xC0BE4D50, key): the general MOV table, its only use'),
    'C043BADC': (0xC043BADC, 0xEB0004E5, 'bl FUN_c043ce78(obj, 0xC0BE5050, key): the cfg[0x45] FHD table'),
    'C043BA90': (0xC043BA90, 0xEB0004C8, 'bl FUN_c043cdb8(obj, 0xC0BE5150, key): HdmiRec (shares the searcher)'),
    'C043BAB0': (0xC043BAB0, 0xEB0004D8, 'bl FUN_c043ce18: HDMI RAW (hdmi-raw-lab SITE_LOOKUP: taken)'),
    'C043CDB8': (0xC043CDB8, 0xE92D4CF0, 'FUN_c043cdb8 entry: shared by general and HdmiRec'),
}
FLOATS = (0x30, 0xFC, 0x100)
CARRIER = {'30': Fraction(30000, 1001), '25': Fraction(25), '24': Fraction(24), '23_98': Fraction(24000, 1001),
           '60': Fraction(60000, 1001), '50': Fraction(50), '48': Fraction(48), '120': Fraction(120000, 1001),
           '100': Fraction(100)}
UHD_RATES, FHD_RATES = ('30', '25', '24', '23_98'), ('60', '50', '48', '30', '25', '24', '23_98', '120', '100')
OUT = {'UHD': (3840, 2160), 'FHD': (1920, 1080)}
MARGIN = (16, 10)                            # visible + margin <= raster (every stock MOV profile; isp-lab R6 margin)


def f32(w):
    return struct.unpack('<f', struct.pack('<I', w))[0]


def fbits(x):
    return struct.unpack('<I', struct.pack('<f', x))[0]


def ceil8(x):
    return 8 * math.ceil(x / 8 - 1e-9)


def table(img, at, n):
    out = []
    for i in range(n):
        c, pid, mode, k = struct.unpack_from('<4I', img, at - B + 16 * i)
        if not (B <= k < 0xC3000000):
            break
        o = k - B
        out.append(dict(key=img[o:img.index(b'\0', o)].decode(), const=c, pid=pid, mode=mode))
    return out


def key_parts(k):
    m = re.match(r'(UHD|FHD)(\d+(?:_98)?)(EIS)?(CROP)?$', k)
    return (m.group(1), m.group(2), bool(m.group(3)), bool(m.group(4))) if m else None


def mode_rows(cam, mode):
    tim = struct.unpack('<I7H', cam.row_via_lookup(0, mode)[:18])
    meta = struct.unpack('<25I', cam.row_via_lookup(1, mode))
    hm, vm = tim[1], tim[3]
    return dict(id=mode, W=meta[1], H=meta[2], hbin=meta[0x44 // 4], vbin=meta[0x50 // 4], vadd=meta[0x48 // 4],
                bits=14 if meta[0x3C // 4] else 12, fps_nominal=meta[0x40 // 4], crop=meta[0x58 // 4],
                hmax=hm, tail=tim[2], vmax=vm, x0=tim[4], x1=tim[5], y0=tim[6], y1=tim[7],
                true_fps=round(CLK / (hm * vm), 5), rs_ms=round(1000 * hm * meta[2] / CLK, 3))


def canvas_dict(cv):
    d = {}
    for i in range(65):
        o = 4 * i
        d[f'{o:#04x}'] = round(f32(cv[i]), 6) if o in FLOATS else cv[i]
    return d


def W(cv, off):
    return cv[off // 4]


# ------------------------------------------------------------------------------------------------ a. the dump
def dump(img, cam):
    out = {}
    for name, (at, n, searcher, how) in TABLES.items():
        rows = table(img, at, n)
        if name in ('general', 'hdmirec', 'cfg25'):
            rows = sorted(rows, key=lambda r: (bool(key_parts(r['key']) and key_parts(r['key'])[2]), 0))
        ents = []
        for r in rows:
            cv = cam.canvas(r['pid'])
            m = mode_rows(cam, r['mode'])
            kp = key_parts(r['key'])
            e = dict(r, mode_row=m, canvas=canvas_dict(cv))
            if kp and kp[1] in CARRIER:
                car = CARRIER[kp[1]]
                e['carrier'] = float(car)
                e['rate_ppm'] = round((CLK / (m['hmax'] * m['vmax']) / float(car) - 1) * 1e6, 1)
            ents.append(e)
        out[name] = dict(address=f'{at:#x}', searcher=f'{searcher:#x}', route=how, entries=ents)
    return out


# ------------------------------------------------------------------------------------------------ b. the rules
def geometry(cv):
    """the stock patterns of the YUV pipe (derived here, checked on every stock MOV profile)"""
    Wn, Hn = W(cv, 0xF4), W(cv, 0xF8)
    zh, zv = W(cv, 0x60), W(cv, 0xD0)
    eh, ev = (1024 if zh == 1023 else zh), (1024 if zv == 1023 else zv)
    src = (Wn * 1024 / eh, Hn * 1024 / ev)
    ras, vis, cut = (W(cv, 0x0C), W(cv, 0x10)), (W(cv, 0x20), W(cv, 0x28)), (W(cv, 0xD8), W(cv, 0xE0))
    scaled = ras == (ceil8(src[0]), round(src[1])) and cut == (0, 0)
    cutp = cut == ras and ras[0] <= math.floor(src[0] + 1e-9) and ras[1] <= math.floor(src[1] + 1e-9)
    return dict(window=(Wn, Hn), zoom=(zh, zv), source=(round(src[0], 2), round(src[1], 2)), raster=ras, visible=vis,
                cut=cut, pattern='scaled' if scaled else 'cut' if cutp else 'NONE')


def rules(prof):
    checks = {}
    env = {}
    rows = []

    def check(name, ok, key):
        c = checks.setdefault(name, dict(n=0, fail=[]))
        c['n'] += 1
        if not ok:
            c['fail'].append(key)

    for tname in ('general', 'cfg45', 'hdmirec', 'cfg25'):
        for e in prof[tname]['entries']:
            kp = key_parts(e['key'])
            if not kp:
                continue
            cv = [e['canvas'][f'{4 * i:#04x}'] for i in range(65)]
            cv = [fbits(v) if 4 * i in FLOATS else v for i, v in enumerate(cv)]
            g = geometry(cv)
            m = e['mode_row']
            k = f'{tname}:{e["key"]}'
            outc, rate, eis, crop = kp
            vis, ras = g['visible'], g['raster']
            check('M1 window +F4/F8 = the mode META W x H', g['window'] == (m['W'], m['H']), k)
            check('M2 scale +FC/+100 = META hbin / vbin (float)',
                  (f32(cv[0xFC // 4]), f32(cv[0x100 // 4])) == (float(m['hbin']), float(m['vbin'])), k)
            check('M3 isotropic zoom +60 = +D0; no RWZM +64/+D4 = 1023; no prescale +58/+C4/+5C/+C8 = 0',
                  g['zoom'][0] == g['zoom'][1] and W(cv, 0x64) == W(cv, 0xD4) == 1023 and
                  W(cv, 0x58) == W(cv, 0xC4) == W(cv, 0x5C) == W(cv, 0xC8) == 0, k)
            check('M4 raster is one of two patterns: scaled (ceil8(W*1024/z), round(H*1024/z)) with +D8/E0 = 0, '
                  'or cut (raster <= floor(source)) with +D8/E0 = raster', g['pattern'] != 'NONE', k)
            check('M5 visible + (16, 10) <= raster', vis[0] + MARGIN[0] <= ras[0] and vis[1] + MARGIN[1] <= ras[1], k)
            check('M6 visible is 16:9 (|9w - 16h| <= 16)', abs(9 * vis[0] - 16 * vis[1]) <= 16, k)
            ow, oh = OUT[outc]
            r = vis[0] / ow
            check('M7 encoder scale out / visible in [0.64, 1.25] (visible -> UHD / FHD downstream)',
                  0.64 - 1e-9 <= ow / vis[0] <= 1.25 + 1e-9, k)
            pixrate = ow * oh * float(CARRIER[rate])
            check('M8 +44 = 2 iff the output pixel rate > 150 Mpx/s (UHD, FHD 100/120) else 1 (general/hdmirec/cfg25)'
                  if tname != 'cfg45' else 'M8b cfg45: +44 = 1',
                  W(cv, 0x44) == ((2 if pixrate > 150e6 else 1) if tname != 'cfg45' else 1), k)
            check('M9 no RAW record: +00/04 = +24/2C = +DC/E4 = 0; planes +80/84 = 9/10; +1C = +90 = +B4 = 1; +38 = 1',
                  all(W(cv, o) == 0 for o in (0x00, 0x04, 0x24, 0x2C, 0xDC, 0xE4)) and
                  (W(cv, 0x80), W(cv, 0x84)) == (9, 10) and W(cv, 0x1C) == W(cv, 0x90) == W(cv, 0xB4) == 1 and
                  W(cv, 0x38) == 1, k)
            check('M10 +F0 = 4 (general, hdmirec), 2 (cfg25), 0 (cfg45)',
                  W(cv, 0xF0) == {'general': 4, 'hdmirec': 4, 'cfg25': 2, 'cfg45': 0}[tname], k)
            if tname != 'cfg25':     # cfg25 UHD: +30 = 15 on a 29.97 sensor (recorded in the dump, not a rule)
                check('M11 +30 = the mode META +40 nominal rate as a float (general / hdmirec: = the carrier rounded '
                      'up; cfg45 FHD30 reads the 59.94 mode 27 and has +30 = 60)',
                      f32(cv[0x30 // 4]) == float(m['fps_nominal']), k)
            check('M12 +A4 = 15 iff the rate >= 100 (general, hdmirec); cfg45: 41',
                  W(cv, 0xA4) == (41 if tname == 'cfg45' else 15 if CARRIER[rate] >= 100 else 0), k)
            check('M13 the mode is 12-bit', m['bits'] == 12, k)
            for nm, v in (('window_w', g['window'][0]), ('window_h', g['window'][1]), ('zoom', g['zoom'][0]),
                          ('source_w', g['source'][0]), ('source_h', g['source'][1]), ('raster_w', ras[0]),
                          ('raster_h', ras[1]), ('visible_w', vis[0]), ('visible_h', vis[1])):
                lo, hi = env.get(nm, (v, v))
                env[nm] = (min(lo, v), max(hi, v))
            rows.append(dict(table=tname, key=e['key'], pid=e['pid'], mode=e['mode'], **g,
                             out=outc, x44=W(cv, 0x44), xF0=W(cv, 0xF0), xA4=W(cv, 0xA4),
                             enc_scale=round(OUT[outc][0] / vis[0], 4), rate_ppm=e.get('rate_ppm')))
    for c in checks.values():
        c['holds'] = not c['fail']
    ppm = [e['rate_ppm'] for e in prof['general']['entries'] if 'rate_ppm' in e]
    return dict(checks=checks, envelope=env, rows=rows,
                stock_rate_ppm=dict(min=min(ppm), max=max(ppm),
                                    per_key={e['key']: e['rate_ppm'] for e in prof['general']['entries']}))


# ------------------------------------------------------------------------------------------------ c. consumers
def decomp_fn(name):
    blk = DECOMP / f'blk_c{name[5:7].lower()}.c'
    t = blk.read_text(errors='replace')
    k = t.find(f'/* ==== {name} @')
    if k < 0:
        return None
    return t[k:t.find('/* ==== ', k + 10)]


_TXT = {}


def all_decomp():
    if not _TXT:
        for f in sorted(DECOMP.glob('blk_c0*.c')):
            _TXT[f.name] = f.read_text(errors='replace')
    return _TXT


def callers(name):
    out = []
    for fn, t in all_decomp().items():
        for m in re.finditer(r'\b%s\(' % name, t):
            k = t.rfind('/* ==== ', 0, m.start())
            owner = t[k:t.find('\n', k)].split()[2]
            if owner == name:
                continue
            line = t[t.rfind('\n', 0, m.start()) + 1:t.find('\n', m.start())].strip()
            out.append(dict(file=fn, function=owner, line=line[:160]))
    return out


def num(s):
    return int(s, 0)


def addr_of(expr):
    """'&DAT_c31df5c0 + param_1 * 0x1b0' or 'param_1 * 0x1b0 + -0x3ce20a90' -> 0xc31df5c0 (channel 0)"""
    m = re.search(r'DAT_([0-9a-f]{8})', expr)
    if m:
        return int(m.group(1), 16)
    m = re.search(r'\+ (-?0x[0-9a-f]+)', expr)
    return (num(m.group(1)) & 0xFFFFFFFF) if m else None


def consumers(cam):
    body = decomp_fn('FUN_c0434ef8')
    to_cfg = {}
    for dst, src in re.findall(r'\*\(undefined4 \*\)\(param_2 \+ (0x[0-9a-f]+|\d+)\) = '
                               r'\*\(undefined4 \*\)\(\*\(int \*\)\(param_1 \+ 4\) \+ (0x[0-9a-f]+|\d+)\);', body):
        to_cfg.setdefault(num(src), num(dst))
    m = re.search(r'\*\(undefined4 \*\)\(param_2 \+ (0x[0-9a-f]+)\) = \*\*\(undefined4 \*\*\)\(param_1 \+ 4\);', body)
    if m:
        to_cfg.setdefault(0, num(m.group(1)))
    isp = decomp_fn('FUN_c01d1630')
    to_state = {}
    for lhs, idx in re.findall(r'\*\([a-z0-9 ]+\*\)\(([^=;]*?)\) = param_2\[(0x[0-9a-f]+|\d+)\];', isp):
        a = addr_of(lhs)
        if a:
            to_state.setdefault(4 * num(idx), a)
    m = re.search(r'\(param_1 \* 0x1b0 \+ (-0x[0-9a-f]+)\) = param_2\[2\] & 0xfffeffff', isp)
    if m:
        to_state[8] = num(m.group(1)) & 0xFFFFFFFF
    getters = {}
    for fn, t in all_decomp().items():
        for gm in re.finditer(r'/\* ==== (FUN_c01d[0-9a-f]{4}) @ [0-9a-f]+ ==== \*/\s*\n\s*\n(\w+) \1\(int param_1\)'
                              r'\s*\n\{\s*\n\s*return \*\([a-z0-9 ]+\*\)\(([^;]*)\);\s*\n\}', t):
            a = addr_of(gm.group(3))
            if a:
                getters.setdefault(a, []).append(gm.group(1))
    words = {}
    for off, note in ((0x44, 'output class (MOV UHD-rate 2, FHD<=60 1, CDNG / standby 0)'),
                      (0xF0, 'record class (MOV 4, raw movie / standby / still 2, cfg45 0)'),
                      (0x80, 'plane code 0 (MOV 9, CDNG 7 / 10, standby 10; bit 16 = movie playback)'),
                      (0x84, 'plane code 1 (MOV 10, CDNG 7 / 8 / 9 / 10; 11 = class bit 0x100)'),
                      (0xA4, 'sigcfg +0x88 mode switch (FHD120 15, cfg45 41, MAG 31)')):
        c = to_cfg.get(off)
        st = to_state.get(c) if c is not None else None
        gs = getters.get(st, []) if st else []
        words[f'{off:#x}'] = dict(meaning_guess=note, sigcfg=None if c is None else f'{c:#x}',
                                  isp_state=None if st is None else f'{st:#x}', getters=gs,
                                  callers={g: callers(g) for g in gs})
    # the pid class: FUN_c043a1c8 under unicorn (holder: +0 pid, +0x5C canvas, so param_1[0x38] = canvas +0x84)
    cls = {}
    holder = T.WORK + 0x20000
    for pid, x84 in ((101, 10), (115, 10), (130, 10), (171, 7), (74, 7), (76, 10), (78, 10), (79, 10), (199, 10),
                     (361, 10), (5, 10), (365, 11)):
        cam.mu.mem_write(holder, bytes(0x170))
        cam.put(holder, pid)
        cam.put(holder + 0x5C + 0x84, x84)
        cls[str(pid)] = f'{cam.call(0xC043A1C8, holder):#x}'
    preds = {}
    for fn, bit in (('FUN_c0436008', 0x1), ('FUN_c0436030', 0x2), ('FUN_c0436058', 0x4), ('FUN_c0436080', 0x8),
                    ('FUN_c04360a8', 0x10), ('FUN_c04360d0', 0x20), ('FUN_c04360f8', 0x100)):
        cs = callers(fn)
        up = {}
        for c in cs:
            if re.match(r'FUN_c03a6d[bdf]8$', c['function']):
                up[c['function']] = sorted({x['function'] for x in callers(c['function'])})
        preds[f'{bit:#x}'] = dict(predicate=fn, callers=sorted({c['function'] for c in cs}), wrapper_callers=up)
    holder_vt = [f'{T.iw(0xC0BD04B0 + 4 * i):#x}' for i in range(7)]
    return dict(chain='canvas (holder +0x5C) -> FUN_c0434ef8 (MovSigProcess FUN_c0429910) sigcfg -> '
                      'FUN_c01d1630(ch, sigcfg) copies sigcfg[i] to the ISP state 0xC31DF564 + 4 i (+ ch * 0x1B0)',
                n_canvas_to_sigcfg=len(to_cfg), n_sigcfg_to_state=len(to_state), words=words,
                pid_class=dict(function='FUN_c043a1c8 (FUN_c043a158 stores it at holder +0x168; holder vtable '
                                        '0xC0BD04B0 +0x18 = FUN_c04397c8 returns it)',
                               emulated=cls, holder_vtable=holder_vt, predicates=preds))


def route(img, cam):
    sites = {}
    for name, (a, stock, what) in SITES.items():
        got = struct.unpack_from('<I', img, a - B)[0]
        sites[name] = dict(word=f'{got:#010x}', stock_expected=f'{stock:#010x}', matches=got == stock, what=what)
    claimed = re.findall(r'\{0x([0-9A-F]{8})u, 0x[0-9A-F]{8}u, K_', (PROJ / 'apply' / 'ap.c').read_text())
    taken = {s: s in claimed for s in SITES}
    hrl = (T.ROOT / 'projects' / 'hdmi-raw-lab' / 'src' / 'hrl.c')
    hrl_sites = re.findall(r'0x(C0[0-9A-F]{6})u', hrl.read_text()) if hrl.exists() else []
    # the general searcher for each key, live slot (the apply tests' V1 recipe): stock entries, picker never runs
    live = T.Cam()
    assert live.init() == T.AP_OK and live.apply(T.recipe(*T.V1_ARGS)[0]) == T.AP_OK
    p0 = live.status()['picks']
    res = {}
    for k in ('UHD30', 'UHD30CROP', 'FHD30', 'FHD120', 'UHD30EIS'):
        e = live.call(0xC043CDB8, 0, 0xC0BE4D50, live.key(k))
        res[k] = dict(entry=f'{e:#x}', pid=live.w(e + 4), mode=live.w(e + 8), stock=0xC0BE4D50 <= e < 0xC0BE5050)
    return dict(sites=sites, sensorlab_claims=taken, hdmi_raw_lab_sites=sorted(set(hrl_sites)),
                general_searcher_with_live_slot=res, picker_runs_during=live.status()['picks'] - p0)


# ------------------------------------------------------------------------------------------------ firmware runs
class Fw:
    """the real image under unicorn with VFP on and the logger / assert stubbed (r0 = 0, back to lr)"""

    def __init__(self):
        from unicorn import UC_HOOK_CODE
        from unicorn.arm_const import UC_ARM_REG_FPEXC, UC_ARM_REG_R0, UC_ARM_REG_PC, UC_ARM_REG_LR
        self.cam = cam = T.Cam()
        self.R0, self.PC, self.LR = UC_ARM_REG_R0, UC_ARM_REG_PC, UC_ARM_REG_LR
        cam.mu.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
        self.stub = T.WORK + 0x50000
        cam.put(self.stub, 0xE12FFF1E)
        self.entry, self.asserts, self.logs, self.adapter = 0, 0, 0, None
        for a in (self.stub, 0xC0019DC0, 0xC001A0D8, 0xC0011100, 0xC043D198):
            cam.mu.hook_add(UC_HOOK_CODE, self._hook, begin=a, end=a)

    def _hook(self, mu, addr, size, data):
        if addr == 0xC043D198:                       # v5's general-table class (entry in [table, +0x300))
            if self.adapter is not None and mu.reg_read(self.R0 + 1) == self.adapter:
                mu.reg_write(self.R0, 1)
                mu.reg_write(self.PC, mu.reg_read(self.LR))
            return
        if addr == 0xC0011100:
            self.asserts += 1
        if addr == 0xC001A0D8:
            self.logs += 1
        mu.reg_write(self.R0, self.entry if addr == self.stub else 0)
        mu.reg_write(self.PC, mu.reg_read(self.LR))

    def lv_bytes(self, canvas, pid, sizes):
        """FUN_c0435428 (the LV mode's buffer list from its canvas and output size) + FUN_c0435588 (their sum): what
        the configurator's ctor takes the max of per entry kind over the ROM tables (FUN_c043d368 for the general and
        HdmiRec tables: 3840x2160 for 'UHD' keys, else 1920x1080)"""
        cam = self.cam
        h = T.WORK + 0x30000
        cam.mu.mem_write(h, bytes(0x200))
        cam.mu.mem_write(h + 0x5C, struct.pack('<65I', *canvas[:65]))
        cam.put(h, pid)
        cam.put(h + 4, h + 0x5C)
        cam.put(h + 8, sizes[0])
        cam.put(h + 12, sizes[1])
        self.asserts = 0
        cam.call(0xC0435428, h)
        total = cam.call(0xC0435588, h)
        bufs = struct.unpack('<16I', cam.mu.mem_read(h + 0x10, 64))
        return dict(total=total, asserts=self.asserts, buffers=[[bufs[2 * i], bufs[2 * i + 1]] for i in range(8)])

    def v5(self, entry, adapter=None):
        """XC_LiveViewConfiguratorW71c1::v5 (0xC043C090): which display-param block the configurator uses for the
        entry the route returned (offset into the configurator); adapter = an entry the C043C290 class call counts
        as general-table (the hook the design needs)"""
        cam = self.cam
        obj, vt, cfg = T.WORK + 0x60000, T.WORK + 0x61000, T.WORK + 0x62000
        cam.mu.mem_write(obj, bytes(0x800))
        cam.mu.mem_write(cfg, bytes(0x100))
        cam.put(obj + 8, vt)
        cam.put(vt + 0x14, self.stub)
        self.entry, self.adapter, self.logs = entry, adapter, 0
        off = cam.call(0xC043C090, obj, cfg) - obj
        self.adapter = None
        return dict(offset=f'{off:#x}', error_logs=self.logs)


def sizes_of(key):
    return (3840, 2160) if key.startswith('UHD') else (1920, 1080)


def budgets(prof, fw):
    """per entry kind (entry +0): the max LV bytes over the general + HdmiRec tables (kind 3) as the ctor computes"""
    per = {}
    for tname in ('general', 'hdmirec'):
        for e in prof[tname]['entries']:
            cv = [e['canvas'][f'{4 * i:#04x}'] for i in range(65)]
            cv = [fbits(v) if 4 * i in FLOATS else v for i, v in enumerate(cv)]
            b = fw.lv_bytes(cv, e['pid'], sizes_of(e['key']))
            per[f'{tname}:{e["key"]}'] = b['total']
    mx = max(per.values())
    return dict(kind3_max=mx, kind3_max_at=[k for k, v in per.items() if v == mx], per_entry=per)


def display(img, fw):
    out = {}
    gen = table(img, 0xC0BE4D50, 48)
    ram = T.WORK + 0x63000
    for i, r in enumerate(gen):
        if r['key'] not in ('UHD30', 'UHD30CROP', 'FHD60', 'FHD30', 'FHD120', 'FHD30CROP'):
            continue
        e = 0xC0BE4D50 + 16 * i
        fw.cam.mu.mem_write(ram, bytes(fw.cam.mu.mem_read(e, 16)))
        out[r['key']] = dict(rom_entry=fw.v5(e), ram_clone=fw.v5(ram), ram_clone_with_adapter=fw.v5(ram, adapter=ram))
    t3 = table(img, 0xC0BE5B50, 26)
    i = [r['key'] for r in t3].index('UHD30')
    e = 0xC0BE5B50 + 16 * i
    fw.cam.mu.mem_write(ram, bytes(fw.cam.mu.mem_read(e, 16)))
    out['CDNG TAB3 UHD30 (what Sensor Lab returns today, a RAM entry)'] = dict(rom_entry=fw.v5(e),
                                                                               ram_clone=fw.v5(ram))
    return dict(site_C043C290=f'{T.iw(0xC043C290):#010x} (bl FUN_c043d198(obj, entry, 0xC0BE4D50) in v5)', per_key=out)


# ------------------------------------------------------------------------------------------------ d. candidates
def slot(dcw, dch, rw, rh, merge, quality, fps, hbin=1, vbin=1):
    """T.recipe, but picking the readout by its quality name; returns (sel, case) or None"""
    cs = Q.qualities(dcw, dch, rw, rh, None, 0.02, Q.VMARGIN)
    hit = [c for c in cs if c['merge'] == merge and c['quality'] == quality and c['hbin'] == hbin and c['vbin'] == vbin]
    if not hit:
        return None, None
    c = hit[0]
    hm = Q.hmax_of(c)
    lo, _, _ = Q.vmax_range(c)
    v = max(lo, -(-CLK * fps.denominator // (hm * fps.numerator)))
    plan, spec = Q.settings(c, CLK / (hm * v))
    key = T.host().core_key_index(c['readout'][0].encode())
    sel = dict(dcw=dcw, dch=dch, rw=rw, rh=rh, key=key, hbin=hbin, vbin=vbin, hm=hm, vmax=v,
               fps_n=fps.numerator, fps_d=fps.denominator)
    return sel, c


def mov_canvas(base, Wn, Hn, sx, sy, outc, pattern):
    """the words a virtual MOV profile writes over a stock MOV base row (the rest stays the base's)"""
    vw, vh = OUT[outc]
    viol = []
    if pattern == 'scaled':
        tw, th = (3888, 2184) if outc == 'UHD' else (1944, 1093)           # the stock scaled rasters
        z = 1024
        while ceil8(Wn * 1024 / z) > tw or round(Hn * 1024 / z) > th:
            z += 1
        if z == 1024:
            return None, ['window already <= the scaled raster: use the cut pattern']
        ras, cut = (ceil8(Wn * 1024 / z), round(Hn * 1024 / z)), (0, 0)
        zw = z
    else:
        zw, ras = 1023, (vw + MARGIN[0], vh + MARGIN[1])
        cut = ras
        if ras[0] > Wn or ras[1] > Hn:
            viol.append(f'cut raster {ras[0]}x{ras[1]} > window {Wn}x{Hn} (RWZM / preview zoom only shrinks: R1)')
    if ras[0] < vw + MARGIN[0] or ras[1] < vh + MARGIN[1]:
        viol.append(f'M5: raster {ras} < visible + (16, 10)')
    words = {0x0C: ras[0], 0x10: ras[1], 0x20: vw, 0x28: vh, 0xD8: cut[0], 0xE0: cut[1], 0x60: zw, 0xD0: zw,
             0xF4: Wn, 0xF8: Hn, 0xFC: fbits(float(sx)), 0x100: fbits(float(sy))}
    out = list(base)
    for o, v in words.items():
        out[o // 4] = v
    return out, viol


def reproduce(prof):
    """the mov_canvas formula fed each stock MOV profile's own window: which stock rows does it give back word for
    word (the 12 words it owns)?  A formula that cannot reproduce stock is not trusted on new windows."""
    owned = (0x0C, 0x10, 0x20, 0x28, 0xD8, 0xE0, 0x60, 0xD0, 0xF4, 0xF8, 0xFC, 0x100)
    res = {}
    for e in prof['general']['entries']:
        kp = key_parts(e['key'])
        if kp[2]:
            continue                                                  # EIS: margins the formula does not model
        cv = [e['canvas'][f'{4 * i:#04x}'] for i in range(65)]
        cv = [fbits(v) if 4 * i in FLOATS else v for i, v in enumerate(cv)]
        m = e['mode_row']
        got = {}
        for pattern in ('scaled', 'cut'):
            out, viol = mov_canvas(cv, m['W'], m['H'], m['hbin'], m['vbin'], kp[0], pattern)
            if out is not None and not viol and all(out[o // 4] == cv[o // 4] for o in owned):
                got[pattern] = True
        res[e['key']] = sorted(got) or ['none (stock uses visible != output size: FHD full 3000x1687)']
    return res


def candidates(cam_ref, prof, env, stock_ppm_max, fw, budget):
    base_of = {e['key']: e['pid'] for e in prof['general']['entries']}
    spec = [
        dict(name='C1 UHD full width, 12fastW (shorter line: less rolling shutter)', dc=(6048, 3402), out='UHD',
             merge='1x1', quality='12fastW', base='UHD{r}'),
        dict(name='C1b UHD full width, 12 (stock line time; the reference)', dc=(6048, 3402), out='UHD',
             merge='1x1', quality='12', base='UHD{r}'),
        dict(name='C2 FHD from the 3x3 sensor bin (2016x1134)', dc=(6048, 3402), out='FHD', merge='3x3',
             quality='3x3', base='FHD{r}'),
        dict(name='C2f FHD from the 3x3fast sensor bin', dc=(6048, 3402), out='FHD', merge='3x3', quality='3x3fast',
             base='FHD{r}'),
        dict(name='C2b FHD from the 2x2fast sensor bin (3024x1702)', dc=(6048, 3402), out='FHD', merge='2x2',
             quality='2x2fast', base='FHD{r}'),
        dict(name='C3 UHD from an S35-like 4032x2268 crop at 14-bit AD', dc=(4032, 2268), out='UHD', merge='1x1',
             quality='14', base='UHD{r}'),
        dict(name='C3b UHD from the 4032x2268 crop at 12-bit (12fast)', dc=(4032, 2268), out='UHD', merge='1x1',
             quality='12fast', base='UHD{r}'),
        dict(name='X1 UHD full width at 14-bit AD (expected to fail: rate)', dc=(6048, 3402), out='UHD', merge='1x1',
             quality='14', base='UHD{r}'),
        dict(name='X2 UHD 1:1 from a 3840x2160 DC (expected to fail: window < cut raster)', dc=(3840, 2160),
             out='UHD', merge='1x1', quality='12', base='UHD{r}CROP'),
        dict(name='X3 FHD oversampled from the 1x1 full width (expected: zoom past every stock 0x60)',
             dc=(6048, 3402), out='FHD', merge='1x1', quality='12', base='FHD{r}'),
        dict(name='X4 FHD from the 2x3 bin (anisotropic: expected to fail M3)', dc=(6048, 3402), out='FHD',
             merge='2x3', quality='12h2v3', base='FHD{r}'),
    ]
    res = []
    for s in spec:
        outc = s['out']
        rates = UHD_RATES if outc == 'UHD' else FHD_RATES
        ow, oh = OUT[outc]
        r0 = {'UHD': '30', 'FHD': '60'}[outc]
        sel, c = slot(*s['dc'], ow, oh, s['merge'], s['quality'], CARRIER[r0])
        if not sel:
            res.append(dict(s, error='no such readout in quality.py'))
            continue
        cam = T.Cam()
        assert cam.init() == T.AP_OK
        rc = cam.apply(sel)
        st = cam.status()
        ent = dict(name=s['name'], dc=s['dc'], out=outc, readout=c['readout_id'], quality=s['quality'],
                   readout_fps_max=c['fps'], apply_result=rc)
        viol = []
        if rc != T.AP_OK:
            viol.append(f'apply refused ({rc}): no virtual mode, no standby')
            ent['violations'] = viol
            res.append(ent)
            continue
        m = mode_rows(cam, st['mode_id'])
        ent['virtual_mode'] = m
        sv = cam.canvas(st['pid'] + 2)
        ent['standby_canvas'] = dict(window=(W(sv, 0xF4), W(sv, 0xF8)), raster=(W(sv, 0x0C), W(sv, 0x10)),
                                     visible=(W(sv, 0x20), W(sv, 0x28)), zoom=W(sv, 0x60), prescale=W(sv, 0x58))
        sx, sy = m['hbin'], m['vbin']
        # the rates: each stock carrier of the output.  Sensor Lab today rounds VMAX up (sensor <= carrier); every
        # stock MOV mode is at or above its carrier (rules.stock_rate_ppm), so MOV would round down ('floor').
        per = {}
        stock_max = stock_ppm_max
        for rk in rates:
            car = CARRIER[rk]
            selr, cr = slot(*s['dc'], ow, oh, s['merge'], s['quality'], car)
            hm = selr['hm']
            lo = Q.vmax_range(cr)[0]
            vc = selr['vmax']
            vf = (CLK * car.denominator) // (hm * car.numerator)
            tc, tf = CLK / (hm * vc), CLK / (hm * vf)
            pc, pf = (tc / float(car) - 1) * 1e6, (tf / float(car) - 1) * 1e6
            per[rk] = dict(hmax=hm, vmax_min=lo, ceil=dict(vmax=vc, true_fps=round(tc, 5), ppm=round(pc, 1)),
                           floor=dict(vmax=vf, true_fps=round(tf, 5), ppm=round(pf, 1)),
                           ok=vf >= lo and 0 <= pf <= stock_max)
        ent['rates'] = per
        ent['carriers_served'] = [k for k, v in per.items() if v['ok']]
        if not ent['carriers_served']:
            viol.append(f'rate: the readout tops out at {c["fps"]} fps; no {outc} carrier is reachable at '
                        f'0..{stock_max} ppm (the range of the stock MOV modes)')
        if sx != sy:
            viol.append(f'M3: sensor scale {sx}x{sy} is anisotropic; every stock MOV profile has +60 = +D0 and '
                        f'+FC = +100')
        if abs(m['W'] * sx * 9 - m['H'] * sy * 16) > 0.005 * m['H'] * sy * 16:
            viol.append(f'aspect: window {m["W"]}x{m["H"]} at {sx}x{sy} is not 16:9')
        if m['W'] > env['window_w'][1] or m['H'] > env['window_h'][1]:
            viol.append('window larger than every stock MOV window')
        variants = {}
        for pattern in ('scaled', 'cut'):
            served = ent['carriers_served'] or [r0]
            bk = s['base'].format(r=served[0])
            if bk not in base_of:
                bk = bk.replace('CROP', '')
            base = cam_ref.canvas(base_of[bk])
            cv, v2 = mov_canvas(base, m['W'], m['H'], sx, sy, outc, pattern)
            if cv is None:
                variants[pattern] = dict(skipped=v2)
                continue
            g = geometry(cv)
            notes = []
            z = g['zoom'][0]
            ez = 1024 if z == 1023 else z
            fov = (round(OUT[outc][0] * ez / 1024 / m['W'], 4), round(OUT[outc][1] * ez / 1024 / m['H'], 4))
            if z > 1600:
                notes.append(f'zoom {z} > 1600: past every stock MOV +60' +
                             (' (<= 3072: the standby MOVAF30 pid 212 runs 3072 on the same field)' if z <= 3072
                              else '; > 3072: past every stock +60 at all (isp-lab R9 ran 3119 / 3218 on CDNG C)'))
            if g['source'][1] > 1710:
                notes.append(f'source {g["source"][1]} rows > 1710 (the CDNG preview R12; stock MOV runs up to '
                             f'{env["source_h"][1]} rows: informative)')
            if m['bits'] == 14:
                notes.append('14-bit sensor mode: no stock video route uses one (modes 0/6/95/100/122/129/141/144 are '
                             'in no route table); the CDNG preview (YUV) pipe ran 14-bit live (10-30)')
            if fov[0] < 0.98:
                notes.append(f'field of view {fov[0]:.3f} of the DC width (a centre cut)')
            diff = {f'{4 * i:#x}': [base[i], cv[i]] for i in range(65) if base[i] != cv[i]}
            inside = (env['zoom'][0] <= z <= env['zoom'][1] and m['bits'] == 12 and   # upper bounds only
                      all(v <= env[n][1] for n, v in (
                          ('window_w', m['W']), ('source_w', g['source'][0]), ('source_h', g['source'][1]),
                          ('raster_w', g['raster'][0]), ('raster_h', g['raster'][1]))) and
                      m['W'] <= env['window_w'][1] and m['H'] <= env['window_h'][1])
            lvb = fw.lv_bytes(cv, base_of[bk], sizes_of(bk))
            if lvb['total'] > budget:
                v2 = v2 + [f'LV bytes {lvb["total"]} > the kind-3 max {budget} the configurator sized for']
            variants[pattern] = dict(base=f'{bk} pid {base_of[bk]}', geometry=g, fov_of_dc=fov, words_changed=diff,
                                     lv_bytes=lvb, limits=notes, rule_violations=v2, clean=not v2 and not viol,
                                     inside_stock_mov_envelope=inside)
        ent['mov_canvas'] = variants
        ent['violations'] = viol
        res.append(ent)
    return res


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(PROJ / 'validation' / '20261130-mov-research'))
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    img = T.image()
    cam = T.Cam()
    prof = dump(img, cam)
    rl = rules(prof)
    cons = consumers(cam)
    rt = route(img, cam)
    rep = reproduce(prof)
    fw = Fw()
    bud = budgets(prof, fw)
    disp = display(img, fw)
    cand = candidates(T.Cam(), prof, rl['envelope'], rl['stock_rate_ppm']['max'], fw, bud['kind3_max'])
    src = {str(p.relative_to(T.ROOT)): sha(p) for p in (T.IMAGE, DECOMP / 'blk_c01.c', DECOMP / 'blk_c03.c',
                                                        DECOMP / 'blk_c04.c', PROJ / 'apply' / 'ap.c')}
    (out / 'mov_profiles.json').write_text(json.dumps(dict(sources=src, mode_descriptor=MODE_DESC, profiles=prof),
                                                      indent=1) + '\n')
    summary = dict(sources=src, rules=rl, formula_reproduces_stock=rep, consumers=cons, route=rt, lv_budget=bud,
                   display_param=disp,
                   candidates=cand)
    (out / 'mov_research.json').write_text(json.dumps(summary, indent=1) + '\n')
    # bounded console summary
    print('rules:', {k.split(' ')[0]: ('holds' if v['holds'] else f'FAILS {len(v["fail"])}/{v["n"]}')
                     for k, v in rl['checks'].items()})
    print('envelope:', {k: v for k, v in rl['envelope'].items()})
    print('stock rate ppm:', rl['stock_rate_ppm']['min'], '..', rl['stock_rate_ppm']['max'])
    print('class:', cons['pid_class']['emulated'])
    print('formula reproduces stock:', rep)
    print('kind-3 LV budget:', bud['kind3_max'], bud['kind3_max_at'][:2])
    print('v5 display param:', {k: (v['rom_entry']['offset'], v['ram_clone']['offset'],
                                    v.get('ram_clone_with_adapter', {}).get('offset')) for k, v in disp['per_key'].items()})
    print('sites:', {k: v['matches'] for k, v in rt['sites'].items()}, 'claimed by SL:',
          [k for k, v in rt['sensorlab_claims'].items() if v])
    for c in cand:
        print(c['name'], '| carriers', c.get('carriers_served'), '| violations', c.get('violations'))
        for p, v in c.get('mov_canvas', {}).items():
            if 'geometry' in v:
                g = v['geometry']
                print('   ', p, 'clean' if v['clean'] else 'NOT clean',
                      'inside' if v['inside_stock_mov_envelope'] else 'outside', 'zoom', g['zoom'][0], 'raster', g['raster'],
                      'fov', v['fov_of_dc'], 'lv', v['lv_bytes']['total'], '| breaks:', v['rule_violations'], '| notes:', len(v['limits']))
    print('wrote', out / 'mov_profiles.json', out / 'mov_research.json')


MODE_DESC = dict(
    imager='XC_ImageSensorIMX410 0xC343B588: +0 the mode descriptor (camera: 0xC2F1E654), +4 the current mode',
    tables={'TIM': 'desc +0x00, stride 0x20 (ROM 0xC0B59500): +0 id, +4 HMAX, +6 tail, +8 VMAX, +A x0, +C x1, '
                   '+E y0, +10 y1 (16-bit)',
            'META': 'desc +0x08, stride 100 (ROM 0xC0B59DC0): +4 W, +8 H, +3C bits (0 = 12, 1 = 14), +40 nominal '
                    'fps, +44/+4C hbin, +48 vadd, +50 vbin, +54 hd, +58 crop (not full width), +5C, +60 class'},
    lookups='FUN_c0320ba0 (TIM), FUN_c0320b38 (META): linear scans on row[0] == mode (Sensor Lab hooks both)',
    clock_hz=CLK)


if __name__ == '__main__':
    main()
