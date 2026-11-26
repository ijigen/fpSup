#!/usr/bin/env python3
"""Static focus sweep: step the lens with the stock `lens setfpos`, record what the stock AF engine publishes
while the lens stands still (AFTAP level 3 over EP83), and summarise H/L per position.

    LOADLOG=... lens_sweep.py OUT_DIR START STOP STEP [--settle-ms 400] [--window-ms 1000]

Each step is one LISTEN83 whose trigger line is `lens setfpos P` (the listen is already running when the lens
moves).  Records from the first `settle-ms` after the first fresh record are dropped (lens moving / H lag);
stale ring records (aftap_rx.mark_stale) are dropped.  After every step `lens getfpos` must equal P or the
sweep stops.  Guards as lens_move.py: capture idle, P inside the lens range minus 200, |step| <= 100,
the first P within 100 of the current position.  AFTAP level is set to 3 for the sweep and back to 1.
Focus metric: word 0 of the raw slot 0 (HIGH) / slot 1 (LOW) planes = the one AF window the engine
updates in standby (u32), slot 5 word 0 = its brightness (u16).  The other words are stale ping-pong
leftovers, and the published H[0]/L[0] are NOT focus-sensitive in standby (2026-11-27 try1/try2:
raw HIGH 19576 -> 0 over 800 pulses while H[0] moved 2%).  Summary keeps both.
Why not the stock AF-S sweep: its coarse pass moves the lens during exposure (H stays at the floor, 2026-11-27
validation/20261127-lens-sweep/afs_near).
"""
import argparse, json, os, pathlib, statistics, subprocess, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'aftap'))
sys.path.insert(0, str(HERE))
import aftap_rx                     # noqa: E402
import lens_move as LM              # noqa: E402
import aft_push as AP               # noqa: E402   (needs LOADLOG; checks the state magic)


def raw0(rec_bin, i):
    b = rec_bin[i * 4096:(i + 1) * 4096]
    return (int.from_bytes(b[0x100:0x104], 'little'), int.from_bytes(b[0x500:0x504], 'little'),
            int.from_bytes(b[0x900:0x902], 'little'))


def summarise(recs, settle_us, rec_bin=b''):
    fresh = [r for r in recs if not r.get('stale')]
    for r in fresh:
        if len(rec_bin) >= (r['bin_index'] + 1) * 4096:
            r['raw_h'], r['raw_l'], r['raw_y'] = raw0(rec_bin, r['bin_index'])
    if not fresh:
        return None
    t0 = fresh[0]['t_s_us']
    keep = [r for r in fresh if (r['t_s_us'] - t0) & 0xFFFFFFFF >= settle_us]
    if len(keep) < 3:
        return None
    areas = sorted({i for r in keep for i, v in enumerate(r['H']) if v})
    med = lambda k, i: statistics.median(r[k][i] for r in keep)
    raw = {k: statistics.median(r[k] for r in keep) for k in ('raw_h', 'raw_l', 'raw_y') if all(k in r for r in keep)}
    return dict(n=len(keep), raw=raw, raw_h_spread=[min(r.get('raw_h', 0) for r in keep), max(r.get('raw_h', 0) for r in keep)],
                H={i: med('H', i) for i in areas}, L={i: med('L', i) for i in areas},
                H0_spread=[min(r['H'][0] for r in keep), max(r['H'][0] for r in keep)],
                callers=sorted({r.get('caller_name') or hex(r['caller']) for r in keep}),
                route=sorted({r['route'] for r in keep}))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('out', type=pathlib.Path)
    ap.add_argument('start', type=int)
    ap.add_argument('stop', type=int)
    ap.add_argument('step', type=int)
    ap.add_argument('--settle-ms', type=int, default=400)
    ap.add_argument('--window-ms', type=int, default=1000)
    a = ap.parse_args()
    if not 0 < abs(a.step) <= 100 or (a.stop - a.start) * a.step <= 0:
        raise SystemExit('stop: step must be 1..100 toward stop')
    a.out.mkdir(parents=True, exist_ok=False)
    if 'pong' not in LM.sh('ping'):
        raise SystemExit('stop: no pong')
    st = {'rec': LM.byte(0xC30338D0), 'gate': LM.mem_get(0xC3033A6C, 1)[0],
          'exposing': LM.byte(0xC30338C8), 'saving': LM.byte(0xC30338C9)}
    if any(st.values()):
        raise SystemExit(f'stop: camera busy {st}')
    cur = LM.num(LM.sh('lens', 'getfpos'))
    near = LM.num(LM.sh('lens', 'cnvfpos', 300))
    far = LM.num(LM.sh('lens', 'cnvfpos', LM.num(LM.sh('lens', 'getfedge', 0))))
    lo, hi = min(near, far) + 200, max(near, far) - 200
    pts = list(range(a.start, a.stop + (1 if a.step > 0 else -1), a.step))
    if not all(lo <= p <= hi for p in pts):
        raise SystemExit(f'stop: sweep outside [{lo}, {hi}]')
    if abs(pts[0] - cur) > 100:
        raise SystemExit(f'stop: start {pts[0]} more than 100 from current {cur}; move there with lens_move.py first')
    print(f'range [{lo},{hi}] current {cur}; {len(pts)} points')
    AP.setlevel(3)
    rows = []
    try:
        for p in pts:
            d = a.out / f'p{p}'
            rep = aftap_rx.listen(d, a.window_ms, a.window_ms, 300, trigger=f'lens setfpos {p}')
            time.sleep(0.5)                                  # fpshd quiet period after the listen
            got = LM.num(LM.sh('lens', 'getfpos'))
            recs = [json.loads(l) for l in open(d / 'records.jsonl')] if (d / 'records.jsonl').exists() else []
            rb = (d / 'records.bin').read_bytes() if (d / 'records.bin').exists() else b''
            s = summarise(recs, a.settle_ms * 1000, rb)
            row = dict(target=p, getfpos=got, reply=rep.get('reply'), gaps=rep['fpp1']['seq_gaps'], summary=s)
            rows.append(row)
            print(p, got, None if not s else (s['n'], s['raw'], s['raw_h_spread'], s['H'].get(0)), flush=True)
            if got != p:
                print(f'stop: getfpos {got} != target {p}')
                break
    finally:
        AP.setlevel(1)
        (a.out / 'sweep.json').write_text(json.dumps(dict(range=[lo, hi], points=rows), indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
