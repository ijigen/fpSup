#!/usr/bin/env python3
"""Standby AF window per recipe, no half-press: set a recipe over USB (take.set_recipe, as raw_accept does), wait,
read the AF window registers, the LV pair and the display size.  Restores the original recipe.
    python3 -B af_sweep.py <tag> CELL=LABEL [CELL=LABEL ...]      (run from this folder; BLK_BUILD and the block from LOAD.LOG)
Reads only (mem get) apart from the recipe changes; refuses while recording."""
import json, os, pathlib, re, sys, time
HERE = pathlib.Path(__file__).resolve().parent
SL = HERE.parents[1]
os.environ['BLK_BUILD'] = str(HERE / 'card0014' / 'build-0.0.14test.json')
sys.path[:0] = [str(SL / 'tools/live'), str(SL / 'validation/20261116-blk-snap')]
tag, wants = sys.argv[1], sys.argv[2:]
sys.argv = sys.argv[:1]
import blk_plan as P
import take as T
rows = [l.split() for l in (HERE / 'LOAD-current.LOG').read_text(errors='replace').splitlines()]
at = [int(r[1], 16) for r in rows if len(r) >= 4 and r[0] == '0A' and r[3] == T.INFO['file']]
assert len(at) == 1, at
T.BLOCK = at[0]; T.SQ = at[0] + T.INFO['sq_test_off']
assert 'is_recording -> 0' in T.fsh('status get is_recording')
d, recs = P.load_list(); consts = P.page_consts()
code = lambda r: P.qr_pack(P.qr_fields(r, consts, d['clk'], d['vmax_max'], 29.97), consts['qr_fields'])
W = lambda a, n=1: T.pf.mem_get(a, n)
def state():
    disp = W(0xC3075230)[0]
    cv = W(0xC375D848)[0]; c = W(cv, 0x60)
    return dict(reg=W(0x30050010, 3), copy=W(0xC37CF974, 4), pair=W(0xC375D85C, 2), D=W(disp + 0xC0, 2), pid=c[0],
                raster=[c[(0x5C + 0xC)//4], c[(0x5C + 0x10)//4]], visible=[c[(0x5C + 0x20)//4], c[(0x5C + 0x28)//4]],
                mode=W(0xC343B58C)[0], flag130=W(0xC3207200)[0])
out = []
original = T.live_code()
try:
    for w in wants:
        cell, label = w.split('=')
        r = next(x for x in recs if x['cell'] == cell and x['label'] == label)
        try:
            got, rc = T.set_recipe(code(r))
        except SystemExit as e:
            print(w, 'REFUSED', str(e)[:120]); out.append(dict(want=w, refused=str(e))); continue
        time.sleep(5)
        s = state(); s.update(want=w, rc=rc, rec=r['r']['rec']); out.append(s)
        cw, ch, y0, x0 = s['copy']
        print(f"{w:26s} rec {r['r']['rec']} rc {rc} pair {s['pair']} D {s['D']} vis {s['visible']} window cw {cw} ch {ch} y0 {y0} x0 {x0}"
              f" -> centre x {x0 + 8*cw} y {y0 + 8*ch}", flush=True)
finally:
    T.set_recipe(original); time.sleep(3)
    print('restored', T.live_code() == original)
(HERE / f'{tag}.sweep.json').write_text(json.dumps(out, indent=1))
