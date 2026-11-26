#!/usr/bin/env python3
"""Read the stock AF sweep history after an AF-S has finished (read-only mem get).

    af_history.py OUT.json [--areas 51]

Pairing H[k]/L[k] <-> mposm[k] for k = 0..n-d, n = Near raw count (+3C), d = descriptor delay (+50),
as verified 2026-09-16 (handoff/notes/FP_ORIGINAL_AF_TRIAL_2026-09-16.md section 3).  Refuses (exit 2)
unless the Near vtable is C091F134 and its completion byte is 1, and the descriptor's history pointers
are the known arrays.  Reads twice and records whether the two reads agree.  Live 2026-11-27: n=7, d=1.
"""
import argparse, json, pathlib, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / 'fpSup' / 'fp_usb_shell'))
from putfile import mem_get     # noqa: E402

DESC, NEAR = 0xC320680C, 0xC3206BE4
H_HIST, L_HIST, POS, AGG = 0xC329B128, 0xC32CCE08, 0xC3291958, 0xC32938A8
STRIDE = 0xFA0
NEAR_VT = 0xC091F134


def words(addr, n):
    for _ in range(4):
        w = mem_get(addr, n)
        if None not in w:
            return w
    raise SystemExit(f'mem get {addr:#x} x{n}: words missing')


def s32(x):
    return x - (1 << 32) if x >> 31 else x


def read(areas):
    d = words(DESC, 0x16)
    nr = words(NEAR, 0x10)
    meta = dict(count=d[2], h_ptr=d[0x44 // 4], l_ptr=d[0x48 // 4], pos_ptr=d[0x4C // 4], delay=d[0x50 // 4],
                near_vt=nr[0x38 // 4], near_n=nr[0x3C // 4], near_state=nr[0x18 // 4],
                near_done=(nr[0x28 // 4]) & 0xFF)
    bad = []
    if meta['near_vt'] != NEAR_VT: bad.append('near vtable')
    if meta['near_done'] != 1: bad.append('not complete')
    if (meta['h_ptr'], meta['l_ptr'], meta['pos_ptr']) != (H_HIST, L_HIST, POS): bad.append('pointers')
    n, dl = meta['near_n'], meta['delay']
    if not (0 <= dl <= n < 1000): bad.append('n/d range')
    if bad:
        return meta, None, bad
    k = n - dl + 1
    pos = [s32(x) for x in words(POS, k)]
    H = {a: words(H_HIST + a * STRIDE, k) for a in range(areas)}
    L = {a: words(L_HIST + a * STRIDE, k) for a in range(areas)}
    agg = [words(AGG + i * STRIDE, k) for i in range(4)]
    H = {a: v for a, v in H.items() if any(v)}
    L = {a: v for a, v in L.items() if any(v)}
    return meta, dict(pos=pos, H=H, L=L, agg=agg), []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('out', type=pathlib.Path)
    ap.add_argument('--areas', type=int, default=51)
    a = ap.parse_args()
    if a.out.exists():
        raise SystemExit(f'{a.out} exists')
    m1, h1, bad = read(a.areas)
    if bad:
        print('refused:', bad, m1)
        return 2
    m2, h2, _ = read(a.areas)
    rep = dict(time=time.strftime('%F %T'), meta=m1, same_twice=(m1 == m2 and h1 == h2), **h1)
    a.out.write_text(json.dumps(rep, indent=1))
    print(json.dumps({k: rep[k] for k in ('meta', 'same_twice', 'pos')}))
    for ar, v in h1['H'].items():
        print('H', ar, v)
    return 0


if __name__ == '__main__':
    sys.exit(main())
