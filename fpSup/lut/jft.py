"""The joint-fit file (.JFT): one cube's LV hardware tables, converted once (user 2026-11-04: "在 LUT Manager
中做轉檔、轉完之前不能選"; this host side converts the same way, with the same native/jfit.c).

    \\fpSup\\LUTDATA\\<sha[:16]>.JFT      little-endian (the sup's own folder; \\fpSup\\LUT\\ is the user's
                                        cubes alone since 2026-11-06 -- files under LUT\\JFIT\\ are not read)
    header 64 B:  'JFT1', version, header_len, total, sha[8], color, gamma, amount, matrix, jfit_version,
                  dE_mean x100, dE_p95 x100, dE_max x100, fnv1a(payload), reserved
    payload:      shift u32, m2 9 x i16 (+ 2 pad), tone 3 x 2048 u16, ycmat 7 x i16 (+ 2 pad),
                  ceq_tgt 72 u16 (TGT L, S, H x 24), ygam 18 u32 (the YGAM shadow words),
                  m1 9 x i16 (+ 2 pad) (JFIT v5, 2026-11-11: RGBLMAT set 1, root+0x10, the luma; m2 is set 2,
                  root+0x08, the chroma; one shift for both -- the firmware halves all 18 together),
                  cknee 16 B (JFIT v6, 2026-11-11: the ISP's CKNEE, projects/lut-sup/validation/20261111-cknee-cal):
                  u32 on (0 / 1), then the PQ table record's +4 .. +15 as native/lvb.c hands it to the ISP --
                  u16 knee A (+Cb, 10C0), u16 knee C (-Cb, 10D0), u8 slope A, u8 slope C, u16 knee B (+Cr, 10C8),
                  u16 knee D (-Cr, 10D8), u8 slope B, u8 slope D; knee = 9-bit code / 1024 in the chain's chroma
                  (YCMAT / 512), slope = 5-bit code / 16 (JFIT 7; at most 24)
    chart block (Bei 2026-11-07, after the payload; the header's total counts the core only, so a v2 file without
                  it stays valid and the camera's ISP read never sees it): 'JFC1', 212, match %, the core's fnv
                  (header +56), 48 x 0xRRGGBBAA (the 0 EV ColorChecker as the conversion overlay leaves it:
                  patch p's target then its fit, LC_P00..47), fnv1a of the 208 before

The fidelity numbers ("還原度") are the hardware chain against the cube's target on the ColorChecker 24 at
-1 / 0 / +1 EV (lut_batch_eval.sample_sets), mean / p95 / max dE76.  The host target is
lv_fit.make_target, which equals the camera's render (test_lvb_native), for the entry's Color matrix (JFIT 8)."""
import ctypes
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
MAGIC = 0x3154464A                   # 'JFT1'
VERSION = 1
JFIT_VERSION = 8                     # bump when the conversion's fit changes: old files are stale (native/lvb.c JFT_JFIT;
                                     # 2 = jf_fit_direct "direct10+144"; 3 = "xlm10+144": jf_fit 2 x 20 on the ordinary
                                     # samples, then jf_fit_direct 10 from the cheaper on + the 144 HSV, Bei 2026-11-07;
                                     # 4 = 3 + the CEQ hue order (11-10: a v3 file could hold a decreasing hue pair, which
                                     # the ISP takes the long way round -- magenta in Fuji 3513DI / Kodak 2383 greens);
                                     # 5 = 4 + the untied refine (Bei 2026-11-11: M1 apart from M2, ~5000 samples x 40
                                     # LM steps from the packed v4 result, the cheaper packed one kept) + m1 in the
                                     # payload (a v4 file is shorter: its size check fails too); 6 = 5 + the CKNEE
                                     # (2026-11-11: freed in the untied refine, kept when it lowers the packed cost;
                                     # its 16-byte block after m1 -- a v5 file is shorter too); 7 = 6 with the slope code / 16 (11-11, camera-read;
                                     # a v6 file's codes meant / 19: same size, stale by this number;
                                     # 8 = 7 with the target's camera -> XYZ taken from the Color matrix setting (2026-11-24:
                                     # it was Standard's for every setting; a file made for OFF or Custom is stale)
HEADER = 64
NTONE = 2048
# 0.1.6test (2026-11-30): the curve table's axis.  1 = today (z = linear, top CMAX 1.067); WIDE = z is linear / 8 (top
# linear 8.53), chosen when the cube's own input range reaches past the gamma's value at CMAX (axis_of).  A WIDE file is
# header version VERSION_WIDE with WIDE at +60; an axis-1 file is the same bytes as before (version 1, +60 = 0).
AXIS_WIDE = 8
VERSION_WIDE = 4                 # 0.1.15test: the axis-8 conversion's own sample set (training_set / dense_set axis 8: the
                                 # mid tones, validation/20261207-axis8-fit); version 3 (0.1.7..0.1.13test: the axis-1 set +
                                 # the dark samples) and 2 (0.1.6test's, without them) are stale on the camera -- read here
VERSION_WIDE_OLD = (2, 3)        # for studies only
G8_W = 3.0                       # 0.1.15test: the weight factor of the grey axis / 8 (native/conv.c CONV_G8_W)
DARK_WB = 300.0                  # 0.1.7test: the black point's weight (validation/20261130-black: 10 / 100 / 300)
WHITE = 1918
CMAX = (NTONE - 1) / WHITE
# The ten tables every set holds on the camera (native/lvb.c LVB_NTAB; Bei 2026-11-30: which tables exist, not an
# ISO -> D table): D = 1, 1.25, 1.6, 2, 2.5, 3.2, 4, 5, 6.4, 8 in Q16; table k is the one for D_k.
DGRID_Q16 = (65536, 81920, 104858, 131072, 163840, 209715, 262144, 327680, 419430, 524288)
# lvb_dg_stub's choice: k = how many of these (the log midpoints round(1024 sqrt(D_k D_k+1)), Q10) are <= the
# firmware's own digital gain (RAW_CORR's clamped Q10, before the hook makes it 1x).
DTHR_Q10 = (1145, 1448, 1832, 2290, 2896, 3664, 4579, 5793, 7327)
ORG_H = [0, 2731, 5461, 8192, 10923, 13653, 16384, 19115, 21845, 24576, 27307, 30037,
         32768, 35499, 38229, 40960, 43691, 46421, 49152, 51883, 54613, 57344, 60075, 62805]
# CEQ hue order (native/jfit.c JF_HUE_*): every forward step between neighbouring destinations >= HUE_GAP deg
HUE_GAP, HUE_SAFE, HUE_WORDS = 3.75, 3.8, 683
PAYLOAD_V4 = 4 + 20 + 3 * NTONE * 2 + 16 + 72 * 2 + 18 * 4   # JFIT <= 4: no m1 (read here for studies; stale on camera)
PAYLOAD_V5 = PAYLOAD_V4 + 20                                 # JFIT 5: + m1
PAYLOAD = PAYLOAD_V5 + 16                                    # JFIT 6: + the CKNEE block
# the CKNEE (native/jfit.c JF_NK ..): P[NK:NK + 8] = (knee, slope) for +Cb, -Cb, +Cr, -Cr; KNEE_OFF = none (identity)
NP, NK, KNEE_OFF = 148, 140, 8.0
KNEE_DIV, SLOPE_DIV, KNEE_CODES, SLOPE_CODES = 1024, 16, 511, 24   # slope / 16, at most 1.5 (11-11)
CHART_MAGIC = 0x3143464A             # 'JFC1' (native/lvb.c JFC_MAGIC)
CHART_BYTES = 212                    # native/lvb.c JFC_BYTES
CHART_PATCHES = 48


def _probes():
    p = str(ROOT / 'projects/lut-sup/probes')
    if p not in sys.path:
        sys.path.insert(0, p)


def fnv(data):
    h = 2166136261
    for b in data:
        h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    return h


# ---------------------------------------------------------------- YGAM words (FUN_c0109768 + FUN_c010a160)
def _cdiv(a, b):
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def ygam_words(p):
    """17 Y outputs (12-bit, x = 0, 256 .. 4096) -> the 18 shadow words (camera-checked 2026-11-04, lut-joint-05)."""
    clamp = lambda v, lo, hi: max(lo, min(hi, v))
    y0 = min(p[0], 0xfff)
    sl = [clamp(_cdiv((p[1] - p[0]) * 0x80 + 0x80, 256), 0, 0x3ff), clamp(_cdiv((p[2] - p[0]) * 0x80 + 0x100, 512), 0, 0x3ff)]
    for i in range(3, 17):
        sl.append(clamp(_cdiv((p[i] - p[i - 2]) * 0x80 + 0x100, 512), 0, 0x3ff))
    knots, prev = [], y0
    for i in range(15):
        prev = clamp(prev + sl[i] + sl[i + 1], 0, 0xfff); knots.append(prev)
    last = clamp(p[16] - (knots[-1] + sl[15]) + 1, 0, 0x3ff)
    w = [1 | y0 << 16]
    seq = knots + [0x1000]
    for i in range(0, 16, 2):
        w.append(seq[i] | seq[i + 1] << 16)
    for i in range(0, 16, 2):
        w.append(sl[i] | sl[i + 1] << 16)
    w.append(last)
    return w


# ---------------------------------------------------------------- the native fit, host build
_LIB = None


def _lib():
    global _LIB
    if _LIB is None:
        out = Path(tempfile.mkdtemp()) / 'jfit.dylib'
        subprocess.run(['clang', '-O2', '-shared', '-fPIC', '-o', str(out), str(HERE / 'native/host/jfit_host.c')], check=True)
        L = ctypes.CDLL(str(out))
        FP = ctypes.POINTER(ctypes.c_float)
        L.jf_host_fit.argtypes = [FP, FP, ctypes.c_uint32, FP, FP, FP, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
        L.jf_host_fit.restype = ctypes.c_float
        L.jf_host_dense.argtypes = [ctypes.c_int]
        L.jf_host_direct.argtypes = L.jf_host_fit.argtypes
        L.jf_host_direct.restype = ctypes.c_float
        L.jf_host_hsv.argtypes = [FP]
        L.jf_host_untied.argtypes = L.jf_host_fit.argtypes
        L.jf_host_untied.restype = ctypes.c_float
        L.jf_host_untied_k.argtypes = L.jf_host_fit.argtypes + [ctypes.c_int]
        L.jf_host_untied_k.restype = ctypes.c_float
        L.jf_host_dense_samples.argtypes = [FP]
        L.jf_host_ndx.restype = ctypes.c_uint32
        L.jf_host_packed_cost.argtypes = [ctypes.c_char_p, ctypes.c_uint32, FP, FP, FP]
        L.jf_host_packed_cost.restype = ctypes.c_double
        L.jf_host_packed_lab.argtypes = [ctypes.c_char_p, ctypes.c_uint32, FP, FP]
        _LIB = L
    return _LIB


def _f32(a):
    return np.ascontiguousarray(a, np.float32)


def knee_on(P):
    """P carries a CKNEE (native/jfit.c jf_knee_on)"""
    return len(P) > NK and P[NK] < KNEE_OFF / 2


def knee_off(P):
    """P (140 or 148) -> 148 with the CKNEE off (native/jfit.c jf_knee_off)"""
    out = np.r_[np.asarray(P, float)[:NK], np.zeros(8)]
    out[NK::2], out[NK + 1::2] = KNEE_OFF, 1.0
    return out


def _p148(P):
    """the native P: a 140 one (no CKNEE) padded with the CKNEE off"""
    return _f32(P if len(P) == NP else knee_off(P))


def _back(P, P0):
    """native P out, as long as P0 was (a 140 in: no CKNEE out, its 140)"""
    out = P.astype(float)
    return out if len(P0) == NP or knee_on(out) else out[:len(P0)]


def native_fit(xs, want, w, base_tone, P0, iters=10):
    L = _lib(); FP = ctypes.POINTER(ctypes.c_float)
    P = _p148(P0); es = (ctypes.c_uint32 * 2)()
    xs, want, w, bt = _f32(xs), _f32(want), _f32(w), _f32(base_tone)
    cost = L.jf_host_fit(P.ctypes.data_as(FP), bt.ctypes.data_as(FP), len(xs), xs.ctypes.data_as(FP),
                         want.ctypes.data_as(FP), w.ctypes.data_as(FP), iters, es)
    return _back(P, P0), float(cost)


def native_direct(xs, want, w, base_tone, P0, iters=None):
    """native/jfit.c jf_fit_direct (JFIT v2): the exact-Jacobian LM from P0, iters steps at most."""
    L = _lib(); FP = ctypes.POINTER(ctypes.c_float)
    P = _p148(P0); es = (ctypes.c_uint32 * 2)()
    xs, want, w, bt = _f32(xs), _f32(want), _f32(w), _f32(base_tone)
    cost = L.jf_host_direct(P.ctypes.data_as(FP), bt.ctypes.data_as(FP), len(xs), xs.ctypes.data_as(FP),
                            want.ctypes.data_as(FP), w.ctypes.data_as(FP), CONV_DIRECT_ITERS if iters is None else iters, es)
    return _back(P, P0), float(cost)


def native_untied(xs, want, w, base_tone, P0, iters=None, knee=True):
    """native/jfit.c jf_fit_untied (JFIT v5): the LM from P0 with M1 (P[9:18]) free, luma_preserve, iters steps at most;
    JFIT v6 (knee): the CKNEE free too, from jf_knee_start -> P of 148."""
    L = _lib(); FP = ctypes.POINTER(ctypes.c_float)
    P = _p148(P0); es = (ctypes.c_uint32 * 2)()
    xs, want, w, bt = _f32(xs), _f32(want), _f32(w), _f32(base_tone)
    cost = L.jf_host_untied_k(P.ctypes.data_as(FP), bt.ctypes.data_as(FP), len(xs), xs.ctypes.data_as(FP),
                              want.ctypes.data_as(FP), w.ctypes.data_as(FP), CONV_UNTIE_ITERS if iters is None else iters, es,
                              1 if knee else 0)
    return _back(P, P0), float(cost)


def dense_samples():
    """native/jfit.c jf_dense_samples: the untied refine's JF_NDX extra samples (camera RGB, Q20-exact float32):
    -> (xs, n_weighted) -- the first n_weighted take the stock-look weight, the rest (HSV) weight 1."""
    L = _lib(); n = L.jf_host_ndx(); out = np.zeros(3 * n, np.float32)
    L.jf_host_dense_samples(out.ctypes.data_as(ctypes.POINTER(ctypes.c_float)))
    return out.reshape(n, 3).astype(float), n - NDX_HSV


def packed_cost(core, xs, want, w):
    """native/jfit.c jf_packed_cost: sum (w (Lab - want))^2 through a .JFT's packed tables (core: the file's first
    HEADER + PAYLOAD bytes, or the payload alone)."""
    L = _lib(); FP = ctypes.POINTER(ctypes.c_float)
    pay = bytes(core[HEADER:HEADER + PAYLOAD]) if len(core) >= HEADER + PAYLOAD else bytes(core)
    assert len(pay) == PAYLOAD
    xs, want, w = _f32(xs), _f32(want), _f32(w)
    return float(L.jf_host_packed_cost(pay, len(xs), xs.ctypes.data_as(FP), want.ctypes.data_as(FP), w.ctypes.data_as(FP)))


def packed_lab(core, xs):
    """native/jfit.c jf_unpack + jf_sample: Lab through a .JFT's packed tables"""
    L = _lib(); FP = ctypes.POINTER(ctypes.c_float)
    pay = bytes(core[HEADER:HEADER + PAYLOAD]) if len(core) >= HEADER + PAYLOAD else bytes(core)
    xs = _f32(xs); out = np.zeros(xs.shape, np.float32)
    L.jf_host_packed_lab(pay, len(xs), xs.ctypes.data_as(FP), out.ctypes.data_as(FP))
    return out.astype(float)


def hsv_samples():
    """native/jfit.c jf_hsv_samples: the 144 HSV samples (camera RGB, float32 as the camera computes them)."""
    L = _lib(); out = np.zeros(3 * NHSV, np.float32)
    L.jf_host_hsv(out.ctypes.data_as(ctypes.POINTER(ctypes.c_float)))
    return out.reshape(NHSV, 3).astype(float)


# ---------------------------------------------------------------- quantise to the hardware
def hue_safe(dh):
    """native/jfit.c jf_hue_safe: the 24 CEQ hue shifts (deg) scaled by the one factor that brings every forward gap
    15 + dh[a+1] - dh[a] up to HUE_SAFE (a no-op on a table in order) -> a new array."""
    dh = np.asarray(dh, float).copy()
    d = dh - np.roll(dh, -1)
    bad = 15 - d < HUE_SAFE
    if bad.any():
        dh *= min(1.0, float(((15 - HUE_SAFE) / d[bad]).min()))
    return dh


def hue_steps(words):
    """the 24 forward steps (mod 65536) between neighbouring CEQ hue destination words"""
    return [(words[(k + 1) % 24] - words[k]) % 65536 for k in range(24)]


def hue_in_order(words, floor=HUE_WORDS):
    """the ISP interpolates each destination pair forward mod 65536: in order = every step >= floor and one turn"""
    st = hue_steps(words)
    return min(st) >= floor and sum(st) == 65536


def quantise(P, base_tone):
    """P (140, joint_fit_eval layout: M2 = P[:9], M1 = P[9:18]) + base tone (3 x 2048, 0..1) -> hardware values.
    Plain rounding of the matrices: the joint fit leaves row sums free (camera 2026-11-04, lut-joint-04/05); one shift,
    the first that fits both (native/conv.c conv_pack)."""
    _probes()
    import lv_fit as F
    M = P[:9].reshape(3, 3); M1 = P[9:18].reshape(3, 3)
    KX = np.linspace(0, NTONE - 1, 9); AX = np.arange(NTONE, dtype=float)
    d = P[18:45].reshape(3, 9)
    curve = np.stack([np.clip(np.maximum.accumulate(base_tone[k] + np.interp(AX, KX, d[k])), 0, 1) for k in range(3)])
    for shift in range(3):
        q = np.round(M / 2 ** shift * F.Q9).astype(int); q1 = np.round(M1 / 2 ** shift * F.Q9).astype(int)
        if F.in_q9_range(F.table_order(q)) and F.in_q9_range(F.table_order(q1)):
            break
    else:
        raise ValueError('matrix beyond the hardware range')
    tone = np.stack([np.round(F.TONE_MAX * curve[k][np.minimum(np.arange(NTONE) << shift, NTONE - 1)]) for k in range(3)]).astype(int)
    post = P[45:]
    yr, yb = int(round(post[0] * 4096)), int(round(post[1] * 4096)); yg = 4096 - yr - yb
    if not all(0 <= v <= 4095 for v in (yr, yg, yb)):
        raise ValueError(f'YCMAT Y beyond 12 bits: {yr},{yg},{yb}')
    cbr, cbb, crr, crb = (int(round(v * 512)) for v in post[2:6])
    ycmat = [yr, yg, yb, max(-511, min(511, cbr)), max(0, min(1023, cbb)), max(0, min(1023, crr)), max(-511, min(511, crb))]
    dh, gs, gl = hue_safe(post[6:30]), post[30:54], post[54:78]
    ceq = [[int(round(512 * g)) for g in gl], [int(round(683 * g)) for g in gs],
           [int(round(h + v * 65536 / 360)) % 65536 for h, v in zip(ORG_H, dh)]]
    if not hue_in_order(ceq[2]):                     # never: hue_safe (native/conv.c conv_pack: CVE_HUE)
        raise ValueError('CEQ hue destinations out of order')
    yg_out = [int(round(4095 * v)) for v in np.maximum.accumulate(np.clip(post[78:95], 0, 1))]
    return dict(shift=shift, m2=[int(x) for x in F.table_order(q)], tone=tone, ycmat=ycmat, ceq=ceq,
                ygam=ygam_words(yg_out[:17]), m1=[int(x) for x in F.table_order(q1)], knee=knee_codes(P))


def knee_codes(P):
    """JFIT v6: P's CKNEE as the 8 hardware codes in P's order (knee, slope for +Cb, -Cb, +Cr, -Cr; native/conv.c
    conv_pack: rounded half up, clamped to 9 / 5 bits), None when P has none"""
    if not knee_on(P):
        return None
    out = []
    for i, v in enumerate(np.asarray(P, float)[NK:NK + 8]):
        div, top = (SLOPE_DIV, SLOPE_CODES) if i & 1 else (KNEE_DIV, KNEE_CODES)
        out.append(int(min(top, max(0, np.floor(float(np.float32(v) * np.float32(div)) + 0.5)))))
    return out


def knee_record(hw):
    """the 16-byte PQ table record native/lvb.c points the ISP at (thr 0, then the file's +4 .. +15), None without"""
    k = hw.get('knee')
    if not k:
        return None
    return struct.pack('<I2H2B2H2B', 0, k[0], k[2], k[1], k[3], k[4], k[6], k[5], k[7])


def knee_values(codes):
    """the 8 codes -> the chain's (knee, slope) x 4 (native/jfit.c jf_unpack)"""
    return [c / (SLOPE_DIV if i & 1 else KNEE_DIV) for i, c in enumerate(codes)]


def chart_block(core, chart):
    """The block after the core: chart = dict(match=%, patches=48 x 0xRRGGBBAA) (native/conv.c conv_seal)."""
    patches = [int(v) & 0xFFFFFFFF for v in chart['patches']]
    if len(patches) != CHART_PATCHES or not 0 <= int(chart['match']) <= 100:
        raise ValueError('a chart is 48 halves and a match 0..100')
    b = struct.pack('<4I48I', CHART_MAGIC, CHART_BYTES, int(chart['match']), struct.unpack_from('<I', core, 56)[0], *patches)
    return b + struct.pack('<I', fnv(b))


def read_chart(data, core=HEADER + PAYLOAD):
    """-> dict(match, patches) from a file's chart block, None when the file has none (a v2 file before 11-07)."""
    if len(data) == core:
        return None
    if len(data) != core + CHART_BYTES:
        raise ValueError('JFT length')
    b = data[core:]
    m, n, match, core_fnv = struct.unpack_from('<4I', b)
    if m != CHART_MAGIC or n != CHART_BYTES or match > 100 or core_fnv != struct.unpack_from('<I', data, 56)[0] or \
            fnv(b[:-4]) != struct.unpack_from('<I', b, CHART_BYTES - 4)[0]:
        raise ValueError('JFT chart block')
    return dict(match=match, patches=list(struct.unpack_from('<48I', b, 16)))


def rgba(rgb):
    """native/conv.c conv_rgba: 0..1 per channel, rounded half up, alpha FF."""
    q = np.floor(np.clip(np.asarray(rgb, float), 0, 1) * 255 + 0.5).astype(int)
    return [int(r) << 24 | int(g) << 16 | int(b) << 8 | 0xFF for r, g, b in q]


# 0.1.16test (Bei 2026-12-07, validation/20261207-score-bands): the score set -- the ColorChecker 24 at these exposures in
# LINEAR (L = checker x 2^ev), at z = L / axis: shadow -5 -4, mid -1 0 +1 (axis 1: exactly the 72 points before), high
# +2 +3 (axis 8 only).  native/conv.c CONV_CHK*; build_sup carries score_linear() (Q20) at chk_off.
SCORE_EV = (-5, -4, -1, 0, 1, 2, 3)
SCORE_BANDS = ((0, 48), (48, 120), (120, 168))      # shadow, mid, high
SCORE_MID0 = 72                                     # the mid band's 0 EV 24: the chart


def score_linear():
    """the score set's linear camera RGB, all 7 exposures (168 x 3), Q20-rounded: what build_sup carries"""
    _probes()
    import lut_batch_eval as E
    x = np.concatenate([E.to_camera(E.srgb_lin(E.CHECKER) * 2.0 ** ev) for ev in SCORE_EV])
    return np.round(x * (1 << 20)) / (1 << 20)


def score_positions(axis=1):
    """the score set's z (native/conv.c conv_inputs): axis 1 the shadow and mid bands (120) as they are; axis 8 all three
    bands (168) div8_q20"""
    L = score_linear()
    return L[:SCORE_BANDS[1][1]] if axis == 1 else div8_q20(L)


def score_stats(dE, axis=1):
    """(mean, p95, max) of the score set's dE76: mean = the average of the band means (2 bands on axis 1, 3 on axis 8);
    p95 and max over every point (native/conv.c conv_score_chk)"""
    dE = np.asarray(dE, float)
    bands = SCORE_BANDS[:2 if axis == 1 else 3]
    assert len(dE) == bands[-1][1]
    return (float(np.mean([dE[a:b].mean() for a, b in bands])), float(np.percentile(dE, 95)), float(dE.max()))


def chart_values(target_rgb, fit_rgb, mean_de):
    """The mid band's 0 EV 24 targets and fits (display RGB 0..1) and the score's mean dE76 (score_stats) -> chart_block's dict."""
    t, f = rgba(target_rgb), rgba(fit_rgb)
    return dict(match=match_percent(mean_de), patches=[v for p in zip(t, f) for v in p])


def payload(hw):
    """the payload bytes (m1 = m2 when hw has none: tied)"""
    pay = struct.pack('<I9h2x', hw['shift'], *hw['m2'])
    pay += np.asarray(hw['tone'], '<u2').tobytes()
    pay += struct.pack('<7h2x', *hw['ycmat'])
    pay += struct.pack('<72H', *(v for plane in hw['ceq'] for v in plane))
    pay += struct.pack('<18I', *hw['ygam'])
    pay += struct.pack('<9h2x', *hw.get('m1', hw['m2']))
    rec = knee_record(hw)                                     # JFIT v6: the CKNEE block (on, the record's +4 .. +15)
    pay += struct.pack('<I', 1) + rec[4:] if rec else bytes(16)
    assert len(pay) == PAYLOAD
    return pay


def pack(key, hw, stats, chart=None, axis=1):
    pay = payload(hw)
    sha, color, gamma, amount, matrix = key
    if axis not in (1, AXIS_WIDE):
        raise ValueError('axis is 1 or AXIS_WIDE')
    head = struct.pack('<4I8s5I3I2I', MAGIC, VERSION if axis == 1 else VERSION_WIDE, HEADER, HEADER + PAYLOAD, sha[:8], color,
                       gamma, amount, matrix, JFIT_VERSION, *(int(round(100 * v)) for v in stats), fnv(pay), 0 if axis == 1 else axis)
    assert len(head) == HEADER
    core = head + pay
    return core + chart_block(core, chart) if chart is not None else core


def unpack(data):
    """-> dict(key, jfit_version, stats, chart, hw).  A file made before JFIT v5 (no m1: m1 = m2, tied) or v6 (no CKNEE:
    knee None) is read too."""
    m, v, hl, total = struct.unpack_from('<4I', data)
    if m != MAGIC or v not in (VERSION, VERSION_WIDE, *VERSION_WIDE_OLD) or hl != HEADER or total not in (HEADER + PAYLOAD, HEADER + PAYLOAD_V5, HEADER + PAYLOAD_V4) or \
            len(data) not in (total, total + CHART_BYTES):
        raise ValueError('not a JFT1 file')
    chart = read_chart(data, total)
    data = data[:total]
    sha, color, gamma, amount, matrix, jv, e0, e1, e2, h, wide = struct.unpack_from('<8s5I3I2I', data, 16)
    if (v == VERSION) != (wide == 0) or wide not in (0, AXIS_WIDE):
        raise ValueError('JFT axis word')
    pay = data[HEADER:]
    if fnv(pay) != h:
        raise ValueError('JFT payload checksum')
    shift, *m2 = struct.unpack_from('<I9h', pay)
    tone = np.frombuffer(pay[24:24 + 3 * NTONE * 2], '<u2').reshape(3, NTONE)
    o = 24 + 3 * NTONE * 2
    ycmat = list(struct.unpack_from('<7h', pay, o)); o += 16
    ceq = list(struct.unpack_from('<72H', pay, o)); o += 144
    ygam = list(struct.unpack_from('<18I', pay, o)); o += 72
    m1 = list(struct.unpack_from('<9h', pay, o)) if len(pay) >= PAYLOAD_V5 else list(m2); o += 20
    knee = None
    if len(pay) == PAYLOAD:
        on, ka, kc, sa, sc, kb, kd, sb, sd = struct.unpack_from('<I2H2B2H2B', pay, o)
        if on > 1:
            raise ValueError('JFT CKNEE block')
        knee = [ka, sa, kc, sc, kb, sb, kd, sd] if on else None
    return dict(key=(sha, color, gamma, amount, matrix), jfit_version=jv, stats=(e0 / 100, e1 / 100, e2 / 100), chart=chart,
                axis=wide or 1, version=v,
                hw=dict(shift=shift, m2=m2, tone=tone, ycmat=ycmat, ceq=[ceq[:24], ceq[24:48], ceq[48:]], ygam=ygam, m1=m1,
                        knee=knee))


# ---------------------------------------------------------------- convert one cube
CONV_ITERS = 20                 # jf_fit's steps per start (JFIT v1, and v3's first stage; native/conv.c CONV_ITERS): ~20 to settle (11-05)
CONV_DIRECT_ITERS = 10          # jf_fit_direct's steps (v3: the refine from the seed; native/conv.c CONV_DIRECT_ITERS)
CONV_UNTIE_ITERS = 40           # jf_fit_untied's steps (v5: the untied refine from the packed v4 result; conv.c CONV_UNTIE_ITERS)
NDX_HSV = 297                   # native/jfit.c JF_NDX_HSV: the dense extras' last (weight 1)
NHSV = 144                      # native/jfit.c JF_NHSV
GREY_LEVELS, GREY_TINT = 24, 0.03


def dark_samples():
    """0.1.7test (Bei 2026-11-30, validation/20261130-black 'blk'): what an axis-8 conversion adds after the grey axis --
    the black point (z = 0, weight DARK_WB), 168 greys at linear 0.001 .. 0.1 (grey_samples x 0.0125 = / 80: 24 levels x 7) and 192
    low-saturation colours (24 hues x s 0.1 / 0.25 x linear 0.003 / 0.01 / 0.03 / 0.1), weight 1; camera RGB at the
    axis-8 table position (linear / 8), Q20-rounded: build_sup carries these very values after the greys (conv.c CONV_DK)."""
    import colorsys
    cols = [np.array(colorsys.hsv_to_rgb(h / 24, s, 1.0)) * lin / AXIS_WIDE
            for h in range(24) for s in (.1, .25) for lin in (.003, .01, .03, .1)]
    x = np.r_[np.zeros((1, 3)), grey_samples() / 80, np.array(cols)]
    return np.round(x * (1 << 20)) / (1 << 20)


def dark_weights():
    return np.r_[DARK_WB, np.ones(len(dark_samples()) - 1)]


def div8_q20(x):
    """0.1.15test (native/conv.c conv_div8): Q20-exact values / 8 as Q20, rounded half up: floor((v + 4) / 8)"""
    v = np.round(np.asarray(x, float) * (1 << 20))
    return np.floor((v + 4) / 8) / (1 << 20)


def lvb_samples(axis=1):
    """lvb's 11^3 grid (native/lvb.c lvb_fit): CMAX (k/10)^2 per channel (lut_batch_eval.lvb_samples); 0.1.15test, an
    axis-8 conversion: CMAX (k/10)^3 (lvb_fit's cube) -- under axis 8 a sample z is linear 8 z, and (k/10)^2 left 3 of the
    11 levels in linear 0.01 .. 1 (validation/20261207-axis8-fit)"""
    _probes()
    import lut_batch_eval as E
    if axis == 1:
        return E.lvb_samples()
    import lv_fit as F
    k = np.stack(np.meshgrid(*[np.arange(11)] * 3, indexing='ij'), -1).reshape(-1, 3)
    return (2047 / F.WHITE_INDEX) * (k / 10.) ** 3


def fit_lvb(target, strength, axis=1):
    """lut_batch_eval.fit_lvb (the camera's lvb_fit, in float) on lvb_samples(axis): axis 1 is that function itself;
    axis 8 the same steps on the (k/10)^3 grid (test_jfit: _fit_lvb_on(E.lvb_samples()) == E.fit_lvb)"""
    _probes()
    import lut_batch_eval as E
    return E.fit_lvb(target, strength) if axis == 1 else _fit_lvb_on(target, strength, lvb_samples(axis))


def _fit_lvb_on(target, strength, xs):
    import lv_fit as F
    t = np.arange(F.N_TONE) / F.WHITE_INDEX
    curves = np.maximum.accumulate(target(np.repeat(t[:, None], 3, 1), strength), axis=0)
    w = (1 - 2.5 * F.saturation(target(xs, 0)) / 8) ** 8
    M = F.fit_rows(xs, target(xs, strength), t, curves, w)
    for shift in range(3):
        q = F.quantise_rows(M / 2 ** shift, F.Q9, F.Q9 >> shift)
        if F.in_q9_range(F.table_order(q)) or shift == 2:
            break
    tone = np.stack([np.round(F.TONE_MAX * np.clip(curves[np.minimum(np.arange(F.N_TONE) << shift, F.N_TONE - 1), c], 0, 1))
                     for c in range(3)]).astype(np.uint16)
    return dict(M=M, q=q, shift=shift, tone=tone, in_range=F.in_q9_range(F.table_order(q)))


def training_set(target, amount, axis=1):
    """what the conversion fits before the dense extras (native/conv.c conv_inputs): lvb's grid, the grey axis (axis 8:
    the dark samples after it), the 144 HSV -> (xs, want, w, n): n = the v1 stage's (all but the HSV).
    0.1.15test, axis 8 (Bei 2026-12-07, validation/20261207-axis8-fit 'remapg3'): the grid (k/10)^3; the grey axis twice,
    first div8_q20 (weight x G8_W), then as it is; every other HSV sample (0, 2, ..) / 8.  Axis 1: as before."""
    _probes()
    import lv_fit as F
    lv, g, h = lvb_samples(axis), grey_samples(), hsv_samples()
    if axis != 1:
        g = np.r_[div8_q20(g), g]
        h[::2] /= AXIS_WIDE
    base = np.r_[lv, g]
    w = np.sqrt((1 - 2.5 * F.saturation(target(base, 0)) / 8) ** 8)
    if axis != 1:                                       # 0.1.7test: the black point + the dark greys / colours
        w[len(lv):len(lv) + GREY_LEVELS * 7] *= G8_W
        base = np.r_[base, dark_samples()]; w = np.r_[w, dark_weights()]
    xs = np.r_[base, h]; want = F.lab709(target(xs, amount))
    w = np.r_[w, np.ones(NHSV)]
    return xs, want, w, len(base)


def grey_samples():
    """The grey axis the 11^3 grid lacks (11-05: its diagonal has 4 mid greys, 2.6 % of the weight -> casts on
    the ColorChecker's greys): 24 levels geometric 0.01..1 (equal camera RGB), each with 6 tints of 3 %.
    Q20-rounded: build_sup puts these very values after the ColorChecker (native/conv.c CONV_GREY)."""
    lv = np.geomspace(0.01, 1.0, GREY_LEVELS)
    dirs = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [-1, 0, 0], [0, -1, 0], [0, 0, -1]], float)
    near = np.array([v * (1 + GREY_TINT * d) for v in lv for d in dirs])
    g = np.clip(np.r_[np.repeat(lv[:, None], 3, 1), near], 0, 1)
    return np.round(g * (1 << 20)) / (1 << 20)


def choose(candidates, bt):
    """native/conv.c conv_choose: the candidates P in the order given (v3: refined, the seed, the other v1 start), the
    first that quantises -> (P, hw).  A YCMAT / matrix overflow of one does not fail the conversion
    (FITTER_OPTIMIZATION.md); none -> ValueError."""
    err = None
    for P in candidates:
        dh = hue_safe(P[51:75])                                  # conv_choose: scored as packed (11-10);
        if not np.array_equal(dh, np.asarray(P[51:75], float)):  # a table in order: P itself, untouched
            P = np.array(P, float); P[51:75] = dh
        try:
            return P, quantise(P, bt)
        except ValueError as e:
            err = e
    raise err


def seed_order(v1):
    """native/conv.c: the two v1 (P, cost) by cost, the cheaper first (a NaN last; a tie keeps the identity's)"""
    a, b = v1
    return [b, a] if b[1] == b[1] and not a[1] <= b[1] else [a, b]


def route(xs, want, w, bt, starts, n, iters=None):
    """JFIT v3 "xlm10+144" (native/conv.c conv_compute): jf_fit (CONV_ITERS) from each start on the first n samples
    (the ordinary ones, their weights), the cheaper the seed of jf_fit_direct (CONV_DIRECT_ITERS) on all of them
    (+ the 144 HSV).  iters, when given, replaces both counts (conv.iters).  -> (candidates in packing order:
    refined, seed, other v1; their costs)"""
    v1 = [native_fit(xs[:n], want[:n], w[:n], bt, P0, CONV_ITERS if iters is None else iters) for P0 in starts]
    (seed, cs), (other, co) = seed_order(v1)
    P, cost = native_direct(xs, want, w, bt, seed, CONV_DIRECT_ITERS if iters is None else iters)
    return [P, seed, other], [cost, cs, co]


def dense_set(xs, want, w, target, amount, axis=1):
    """JFIT v5's training set: the conversion's own samples (xs, want, w: lvb's + greys + 144 HSV) + jf_dense_samples
    (native/conv.c conv_inputs: their target the cube's render, the camera RGB and near-grey ones the stock-look weight).
    0.1.15test, axis 8: every other extra (0, 2, ..) div8_q20."""
    _probes()
    import lv_fit as F
    xd, nw = dense_samples()
    if axis != 1:
        xd[::2] = div8_q20(xd[::2])
    wd = np.r_[np.sqrt((1 - 2.5 * F.saturation(target(xd[:nw], 0)) / 8) ** 8), np.ones(len(xd) - nw)]
    return np.r_[xs, xd], np.r_[want, F.lab709(target(xd, amount))], np.r_[w, wd]


def untie(P, hw, xs, want, w, bt, iters=None, knee=True):
    """JFIT v5 (native/conv.c conv_untie): jf_fit_untied from the packed v4 result P (its hue order as packed) on the dense
    set; the refined one when it packs and its packed tables cost less on that set (jf_packed_cost) -> (P, hw, info).
    JFIT v6 (knee): the refine frees the CKNEE too; its result is offered with the knee and with the CKNEE off (the same
    other tables) -- the knee kept only when its packed tables cost less than the knee-less ones and the v4 ones
    (conv_untie: knee = packs and ck < c0 and (the other does not pack or ck < cn))."""
    Pu, cu = native_untied(xs, want, w, bt, P, CONV_UNTIE_ITERS if iters is None else iters, knee=knee)
    dh = hue_safe(Pu[51:75])
    if not np.array_equal(dh, Pu[51:75]):
        Pu = Pu.copy(); Pu[51:75] = dh
    c0 = packed_cost(payload(hw), xs, want, w)
    info = dict(cost_tied=c0, cost_untied=None, cost_knee=None, fit_cost=cu, kept='tied', knee=False)
    got = {}
    for tag, Pc in (('knee', Pu if knee_on(Pu) else None), ('untied', knee_off(Pu) if knee_on(Pu) else Pu)):
        if Pc is None:
            continue
        try:
            hwc = quantise(Pc, bt)
        except ValueError as e:
            info['why' if tag == 'untied' else 'why_knee'] = str(e); continue
        info[f'cost_{tag}'] = c = packed_cost(payload(hwc), xs, want, w)
        got[tag] = (c, Pc, hwc)
    k, u = got.get('knee'), got.get('untied')
    if k and k[0] < c0 and (u is None or k[0] < u[0]):
        info['kept'], info['knee'] = 'untied', True
        return k[1], k[2], info
    if u and u[0] < c0:
        info['kept'] = 'untied'
        return u[1], u[2], info
    return P, hw, info


def axis_of(cube, gamma):
    """0.1.6test: the curve table's axis for a cube read with Gamma `gamma` (cinemadng.GAMMAS key): AXIS_WIDE when the
    cube's input range (its 1D shaper's if it has one, else the 3D's; the high end, the largest channel, at the asset's
    Q20) is above the curve's value at CMAX -- i.e. E^-1(range top) > CMAX --, else 1.  native/lvb.c lvb_axis does the
    same on the asset (its Q20 curve at CMAX).  Blackmagic Design Film at 0..1 is WIDE (E^-1(1) = linear 5.77)."""
    from cinemadng import GAMMAS, P6K_GAMMA
    from color import transfer
    if gamma == P6K_GAMMA:                  # 0.1.12test: Film Gen 4 (Pocket 6K) is always axis 8 (one conversion at D 8)
        return AXIS_WIDE
    hi = max((cube.range1d if cube.table1d is not None else cube.range3d)[1])
    hi = np.rint(hi * 1048576) / 1048576
    top = float(transfer(np.array([CMAX]), GAMMAS[gamma].curve)[0])
    return AXIS_WIDE if hi > top else 1


def range_tables(tone, axis, film=None):
    """0.1.6test, native/lvb.c lvb_tables exactly: the ten tables T_k[i] = G(min(i D_k / axis, 2047)) (positions in
    entries of G, the file's 3 x 2048 table; linear between entries, rounded) -> (10, 3, 2048) u16.  T at D = axis is G.
    film (0.1.12test): a Film Gen 4 (Pocket 6K) set's chroma matrix m2 (table order, Q9) -- its axis-8 tables are the
    Film remap instead of the stretch: T_k(i) = G(phi_k(i D_k / 8)) (film_positions); T_9 is G."""
    g = np.asarray(tone, np.int64)
    if g.shape != (3, NTONE):
        raise ValueError('tone is 3 x 2048')
    i = np.arange(NTONE, dtype=np.int64)
    out = np.zeros((len(DGRID_Q16), 3, NTONE), np.uint16)
    fpos = film_positions(film) if film is not None and axis == AXIS_WIDE else None
    for k, d in enumerate(DGRID_Q16):
        pos = (i * d) >> (3 if axis == AXIS_WIDE else 0)
        if fpos is not None and k < len(DGRID_Q16) - 1:
            pos = fpos[k]
        idx, f = pos >> 16, pos & 0xFFFF
        top = idx >= NTONE - 1
        j = np.minimum(idx, NTONE - 2)
        v = g[:, j] + (((g[:, j + 1] - g[:, j]) * f + 0x8000) >> 16)
        out[k] = np.where(top, g[:, NTONE - 1:NTONE], v)
    return out


# ---------------------------------------------------------------- 0.1.12test: the Film remap (Pocket 6K)
# Bei 2026-12-04 ("one set, like a BMPCC"; validation/20261204-p6k-gen4 perd2.py / perd3.py): a Film Gen 4 set is fitted once
# at D 8 (curve c 5); at digital gain D_k the camera shows the curve of D_k, c_k = round(3 (log2 D_k - 1.4456)) = k - 4,
# by resampling the tone table:  phi_k(j) = s F5^-1(F_c(j / s)),  s = WHITE kappa / 8,  kappa = <P1, M5600> / <M5600, M5600>
# (P1 the set's chroma matrix as the hardware holds it: m2 / 512, the tone index its own).  Native lvb.c lvb_tables computes
# the same with the same double operations in the same order (lvb_ln / lvb_exp below are its twins), so the u16 tables are
# equal (test_lvb_native).  No libm on the camera: ln / exp from + - * / alone.
P6K_M5600_Q20 = None                     # filled below: round(bmd_p6k.gen4_matrix(5600) * 2^20), table order (lvb_p6k_m)
LN2 = 0.6931471805599453
INV_LN2 = 1.4426950408889634
SQRT2 = 1.4142135623730951
FILM_C0 = -4                             # c of table 0 (D 1); table k has c = k - 4


def _p6k_m():
    import bmd_p6k
    q = np.rint(bmd_p6k.gen4_matrix(5600) * 2.0 ** 20).astype(int)
    (rr, rg, rb), (gr, gg, gb), (br, bg, bb) = q.tolist()
    return (rr, rg, rb, gg, gr, gb, bb, br, bg)


def film_ln(x):
    """lvb.c lvb_ln: x > 0 normal."""
    import math
    m, e = math.frexp(x)
    m, e = m * 2.0, e - 1                         # m in [1, 2)
    if m > SQRT2:
        m, e = m * 0.5, e + 1
    t = (m - 1.0) / (m + 1.0)
    t2 = t * t
    p = 1.0 / 19.0
    for n in (17.0, 15.0, 13.0, 11.0, 9.0, 7.0, 5.0, 3.0, 1.0):
        p = p * t2 + 1.0 / n
    return float(e) * LN2 + (2.0 * t) * p


_FACT = (1.0, 1.0, 2.0, 6.0, 24.0, 120.0, 720.0, 5040.0, 40320.0, 362880.0, 3628800.0, 39916800.0, 479001600.0, 6227020800.0)


def film_exp(y):
    """lvb.c lvb_exp."""
    import math
    n = int(y * INV_LN2 + (0.5 if y >= 0 else -0.5))
    r = y - float(n) * LN2
    p = 1.0 / 6227020800.0
    for k in range(12, -1, -1):
        p = p * r + 1.0 / _FACT[k]
    return math.ldexp(p, n)


def film_params(c):
    """bmd_p6k.FILM_C[c] (A, B, C, x_toe) and the curve's value at the toe, yt = A ln(x_toe + B) + C (film_ln)."""
    import bmd_p6k
    a, b, cc, xt = bmd_p6k.FILM_C[c]
    return a, b, cc, xt, a * film_ln(xt + b) + cc


def film_kappa(m2):
    """kappa from the set's chroma matrix (table order, Q9): exact integer sums in doubles, then (num * 2048) / den."""
    num = den = 0.0
    for q, m in zip(m2, P6K_M5600_Q20):
        num = num + float(q) * float(m)
        den = den + float(m) * float(m)
    return (num * 2048.0) / den


def film_positions(m2):
    """-> (9, 2048) int64 Q16 positions into G for tables 0..8 (D 1 .. 6.4), lvb.c lvb_film_pos; a kappa <= 0 (never
    from a fit) keeps the stretch."""
    import bmd_p6k
    kappa = film_kappa(m2)
    i = np.arange(NTONE, dtype=np.int64)
    out = np.zeros((len(DGRID_Q16) - 1, NTONE), np.int64)
    if not kappa > 0.0:
        for k, d in enumerate(DGRID_Q16[:-1]):
            out[k] = (i * d) >> 3
        return out
    s = (float(WHITE) * kappa) / 8.0
    y0 = bmd_p6k.Y0
    a5, b5, c5, x5, t5 = film_params(5)
    top = float((NTONE - 1) << 16)
    for k, d in enumerate(DGRID_Q16[:-1]):
        a, b, c, xt, yt = film_params(k + FILM_C0)
        for ii in range(NTONE):
            j = float(ii * d) * (1.0 / 524288.0)
            lin = j / s
            y = y0 + (yt - y0) * (lin / xt) if lin < xt else a * film_ln(lin + b) + c
            lin5 = x5 * ((y - y0) / (t5 - y0)) if y < t5 else film_exp((y - c5) / a5) - b5
            q = (lin5 * s) * 65536.0 + 0.5
            out[k, ii] = (NTONE - 1) << 16 if q >= top else 0 if q < 0.5 else int(q)
    return out


P6K_M5600_Q20 = _p6k_m()


def convert(cube_path, color, gamma, amount=100, sha=b'\0' * 8, matrix=0, iters=None, untied=True, cm2=None, axis=None, fp=False):
    """-> (JFT bytes, stats (mean, p95, max dE76 on the ColorChecker at -1/0/+1 EV)).  JFIT v3 (Bei 2026-11-07):
    native/conv.c's route (route()) -- jf_fit from the identity and from lvb's matrix on lvb's samples + the grey
    axis, the cheaper refined by jf_fit_direct on those + the 144 HSV samples (weight 1); refined, seed, other: the
    first that packs.  JFIT v5 (Bei 2026-11-11): then untie() -- the untied refine on the dense set, kept when its
    packed tables cost less there.  untied=False: the v4 result (studies only; its file would say v5).
    fp (0.1.8test, native library4.c lib_fp): the plain 0..1 3D cube read with the fp range -- fp_range.finish, what
    fp_finish_lut.py writes -- as the camera's asset does (import.c imp_fp_apply); its file is path_for(.., fp=True)."""
    _probes()
    import lv_fit as F
    import lut_batch_eval as E
    import joint_fit_eval as J
    from cube import Cube
    from cinemadng import COLOR_SPACES, COMMON_GAMMAS, BLACKMAGIC_GAMMAS
    if matrix not in (0, 1, 2, 3):
        raise ValueError('matrix must be standard / off / custom / pocket6k (library.MATRICES)')
    # the matrix sets the target's camera -> XYZ (native/lvb.c lvb_c2x, 2026-11-24) as well as the DNG's tags (dng.c):
    # Standard, OFF (camera RGB = linear Rec.709) or the author's D65 matrix cm2 (XYZ -> camera, 9 values)
    if matrix == 2 and cm2 is None:
        raise ValueError('a custom color matrix needs the author\'s D65 matrix (cm2)')
    space = list(COLOR_SPACES)[color]
    gname = (BLACKMAGIC_GAMMAS if space == 'blackmagic-design' else COMMON_GAMMAS)[gamma]
    if (matrix == 3) != (gname == 'blackmagic-p6k-film-gen4'):     # 0.1.12test: each the other's only partner (library.resolved)
        raise ValueError('the Pocket 6K matrix goes with Film Gen 4 (Pocket 6K), and that gamma with it alone')
    cube = Cube.read(cube_path)
    if fp:
        import fp_range
        cube = Cube.parse(fp_range.finish(cube.source, gname).encode())
    if axis is None:
        axis = axis_of(cube, gname)
    target0 = F.make_target(cube, space=space, gamma=gname, matrix=matrix, cm2=cm2)
    # 0.1.6test: every sample is a curve-table position z; the cube sees linear = axis * z (native/lvb.c lvb_render)
    target = target0 if axis == 1 else (lambda x, s: target0(axis * np.asarray(x, float), s))
    fit = fit_lvb(target, amount, axis)                 # 0.1.15test: axis 8 on the (k/10)^3 grid
    xs, want, w, n = training_set(target, amount, axis)
    bt = fit['tone'].astype(float) / F.TONE_MAX
    if fit['shift']:
        bt = np.stack([np.interp(np.arange(NTONE) / 2 ** fit['shift'], np.arange(NTONE), bt[k]) for k in range(3)])
    M_lvb = np.asarray(fit['q'], float) / F.Q9 * 2 ** fit['shift']
    starts = [np.r_[M0.ravel(), M0.ravel(), np.zeros(27), E.POST_ID]   # the identity (YCMAT takes the chroma), lvb's
              for M0 in (np.eye(3), M_lvb)]
    candidates, _costs = route(xs, want, w, bt, starts, n, iters)
    P, hw = choose(candidates, bt)
    if untied:
        P, hw, _info = untie(P, hw, *dense_set(xs, want, w, lambda x, s: target(x, s), amount, axis), bt, iters)
    chk = score_positions(axis)                         # 0.1.16test: shadow / mid (/ high) bands, z = L / axis
    fit_rgb = chain(chk, P, (bt * F.TONE_MAX))
    dE = E.score_set(target(chk, amount), fit_rgb)
    stats = score_stats(dE, axis)
    m0 = slice(SCORE_MID0, SCORE_MID0 + 24)
    chart = chart_values(target(chk[m0], amount), fit_rgb[m0], stats[0])   # the mid band's 0 EV 24, as conv.c's chart
    return pack((sha, color, gamma, amount, matrix), hw, stats, chart, axis), stats


def chain(xs, P, bt, split=True):
    """joint_fit_eval.chain (bt: the base tone in code, as there) with JFIT v6's CKNEE after YCMAT (native/jfit.c
    jf_chain_t) when P has one -- exactly joint_fit_eval.chain when it has none."""
    _probes()
    import joint_fit_eval as J
    if not knee_on(P):
        return J.chain(xs, np.asarray(P, float)[:NK], bt, split)
    import lv_fit as F
    import lut_batch_eval as E
    P = np.asarray(P, float)
    d = P[18:45].reshape(3, J.KN)
    tone = np.stack([np.clip(np.maximum.accumulate(bt[k] / F.TONE_MAX + np.interp(J.AX, J.KX, d[k])), 0, 1) for k in range(3)])

    def through(M):
        idx = np.clip(np.asarray(xs, float) @ M.T * F.WHITE_INDEX, 0, F.N_TONE - 1)
        return np.stack([np.interp(idx[:, k], J.AX, tone[k]) for k in range(3)], -1)
    ch = through(P[:9].reshape(3, 3))
    rgb = np.clip(F.luma_preserve(through(P[9:18].reshape(3, 3)), ch) if split else ch, 0, 1)
    p = P[45:NK]
    yr, yb, cbr, cbb, crr, crb = p[:6]                         # lut_batch_eval.post_apply, the CKNEE after YCMAT
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    y = yr * r + (1 - yr - yb) * g + yb * b
    cb = cbr * (r - g) + cbb * (b - g); cr = crr * (r - g) + crb * (b - g)
    kn = P[NK:NK + 8]

    def bend(v, k):
        x = np.abs(v); kk, mm = np.where(v < 0, k[2], k[0]), np.where(v < 0, k[3], k[1])
        return np.where(x > kk, np.sign(v) * (kk + (x - kk) * mm), v)
    cb, cr = bend(cb, kn[:4]), bend(cr, kn[4:])
    th = np.degrees(np.arctan2(cr, cb)) % 360; c = np.hypot(cb, cr)
    x = np.arange(25) * 15.
    lerp = lambda t: np.interp(th, x, np.r_[t, t[0]])
    q = p[6:78]
    c2 = c * lerp(q[24:48]); th2 = np.radians(th + E.hue_lerp(th, q[:24])); y2 = y + (lerp(q[48:]) - 1) * c
    y2 = np.interp(y2, np.linspace(0, 1, 17), np.maximum.accumulate(p[78:95]))
    cb2, cr2 = c2 * np.cos(th2), c2 * np.sin(th2)
    kr, kb = E.K601; kg = 1 - kr - kb
    R = y2 + 2 * (1 - kr) * cr2; B = y2 + 2 * (1 - kb) * cb2; G = (y2 - kr * R - kb * B) / kg
    return np.clip(np.stack([R, G, B], -1), 0, 1)


def match_percent(mean_de):
    """還原度 as the manager shows it (native/conv.c conv_pct; user 2026-11-04: a percentage): 100 - 10 x mean dE76,
    from the header's dE x 100 as the camera computes it."""
    m100 = int(round(100 * mean_de))
    tenth = (m100 * 6554 + 32768) >> 16
    return 0 if tenth >= 100 else 100 - tenth


def path_for(sha_hex, fp=False):
    """native/lvb.c lvb_jpath: sha[0..7]; a camera identity ('CAM1' + size .. +20 the name's fnv, import.c
    imp_identity) by sha[4..7] + sha[20..23] -- size and name (2026-11-10: same-size cubes shared a file).
    `sha_hex` the whole identity (64 hex digits) for a camera one.  fp (0.1.8test): the cube read with the fp range,
    <hex>_fp.JFT (the input-range setting keys the file by its name; its bytes are the conversion of that reading)."""
    tail = '_fp.JFT' if fp else '.JFT'
    if sha_hex[:8] == '43414d31':
        if len(sha_hex) < 48:
            raise ValueError('a camera identity needs its bytes 20..23 (the name): pass the whole identity')
        return f'fpSup/LUTDATA/{sha_hex[8:16]}{sha_hex[40:48]}{tail}'
    return f'fpSup/LUTDATA/{sha_hex[:16]}{tail}'


# ---------------------------------------------------------------- a whole library (the card's LUTDATA folder)
def library_files(document, log=print):
    """-> ({card path: JFT bytes}, {id: stats or reason}).  One file per entry, keyed as native lvb_refresh keys
    the row (sha[0..7], colour, gamma within its family, strength, matrix); an entry left out falls back to the
    camera's own fit (lvb.c), so skipping is always safe.  The key is the record build_sup writes (library.binary:
    the file's name and size, zero dates); a real card's dates re-key it on the first scan, so for a card use
    bin_files on its saved LUT.BIN instead."""
    import library as LB
    from cinemadng import COLOR_SPACES, COMMON_GAMMAS, BLACKMAGIC_GAMMAS
    document = LB.refresh(document)
    files, report = {}, {}
    for entry in document['luts']:
        v = LB.resolved(entry)
        if not v['configured']:
            report[entry['id']] = 'input not set'; continue
        color = list(COLOR_SPACES).index(v['input_space'])
        gamma = (BLACKMAGIC_GAMMAS if color == 2 else COMMON_GAMMAS).index(v['input_gamma'])
        source = Path(entry['source']).read_bytes()
        key = LB.camera_identity(LB.camera_name(entry['filename']), len(source))
        matrix = LB.MATRICES.index(v['color_matrix'])
        cm2 = [q / 2 ** 20 for q in LB.custom_matrices(entry['author'])[1]] if matrix == 2 else None
        import fp_range
        fp = fp_range.fp(LB.range_word(entry, source), color)          # 0.1.8test: native lib_fp
        data, stats = convert(Path(entry['source']), color, gamma, v['strength_percent'], key[:8], matrix, cm2=cm2, fp=fp)
        files[path_for(key.hex(), fp)] = data
        report[entry['id']] = stats
        log(f'{entry["filename"]}: {match_percent(stats[0])}% match  (dE mean {stats[0]:.2f}  p95 {stats[1]:.2f}  max {stats[2]:.2f})')
    return files, report


def bin_files(bin_data, sources, log=print):
    """The camera's own records (a saved LUT.BIN) + the card's fpSup/LUT folder -> {card path: JFT}.
    Keys straight from the record, so they are what lvb_refresh compares.  A record's cube is the folder's
    file of its name (origin camera); a hidden record (its file gone) is skipped."""
    import library as LB
    off = struct.unpack_from('<I', bin_data, 76)[0]
    magic, version, header, record, count = struct.unpack_from('<5I', bin_data, off)
    if magic != LB.MAGIC or version != 3 or record != LB.RECORD:
        raise ValueError('need a v3 library record')
    files = {}
    for i in range(count):
        p = off + header + record * i
        ident = bin_data[p:p + 32].hex(); name = bin_data[p + 32:p + 96].split(b'\0')[0].decode('utf-8', 'replace')
        flags, color, gamma, amount = struct.unpack_from('<4I', bin_data, p + 96)
        matrix = struct.unpack_from('<I', bin_data, p + 128)[0]
        origin = struct.unpack_from('<I', bin_data, p + 124)[0]
        if (flags & 15) != 15 or matrix > 3 or origin != LB.ORIGIN_CAMERA:   # enabled + set up (LIB_ALL), its file there
            log(f'{name}: skipped (flags {flags:#x}, matrix {matrix}, origin {origin})'); continue
        src = Path(sources) / name
        cm2 = [q / 2 ** 20 for q in struct.unpack_from('<9i', bin_data, p + 212)] if matrix == 2 else None   # lib_entry.cm[1]
        import fp_range
        fp = fp_range.fp(struct.unpack_from('<I', bin_data, p + 116)[0], color)   # 0.1.8test: lib_entry.range, lib_fp
        data, st = convert(src, color, gamma, amount, bytes.fromhex(ident)[:8], matrix, cm2=cm2, fp=fp)
        files[path_for(ident, fp)] = data
        log(f'{name}: {match_percent(st[0])}% match  (dE mean {st[0]:.2f}  p95 {st[1]:.2f}  max {st[2]:.2f})')
    return files


if __name__ == '__main__':
    import argparse, json
    ap = argparse.ArgumentParser(description='convert a LUT library to .JFT files (card layout under OUT)')
    ap.add_argument('library', help='library json (fplut.py lib), or a saved LUT4 BIN with --sources')
    ap.add_argument('out', help='output root: files land at OUT/fpSup/LUTDATA/')
    ap.add_argument('--sources', help="the card's fpSup/LUT folder, its .cube files (BIN input)")
    a = ap.parse_args()
    if a.sources:
        files = bin_files(Path(a.library).read_bytes(), a.sources)
    else:
        files, _ = library_files(json.loads(Path(a.library).read_text()))
    for name, data in files.items():
        p = Path(a.out) / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
    print(f'{len(files)} files')
