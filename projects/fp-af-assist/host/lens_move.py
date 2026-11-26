#!/usr/bin/env python3
"""Move the focus lens to one absolute position with the stock shell command `lens setfpos N`.

    lens_move.py TARGET [--max-delta 100] [--margin 200]

`lens setfpos N` (handler C03F68E0) = C035FFC0(N, 0, 0) -> C035FF08 (wait done, 15000 fw units)
-> C035FD48 == N ? "OK" : error.  r1=r2=0 is the route audited in CONTROL_AUDIT.md (auto direction,
no backlash mode).  The handler has NO range check and defaults to 1000 (outside every lens) without an
argument, so this tool always passes a number and checks the range itself.

Guards, all before the one command; any failure stops with no lens command sent:
  ping; not recording (C30338D0 byte), shutter gate C3033A6C == 0, StillExposing/Saving (C30338C8/C9) == 0;
  range from the lens itself: lens cnvfpos 300 (near) / lens getfedge 0 -> cnvfpos (inf), TARGET inside
  [min+margin, max-margin]; |TARGET - getfpos| <= --max-delta.
One command, no retry.  Afterwards reads getfpos again.  Not a stop path: if the shell does not answer,
report and stop (CLAUDE.md freeze rule).
"""
import argparse, pathlib, re, subprocess, sys, time

SHELL = pathlib.Path(__file__).resolve().parents[3] / 'fpSup' / 'fp_usb_shell'
sys.path.insert(0, str(SHELL))
from putfile import mem_get     # noqa: E402

FPSH = SHELL / 'host' / 'fpsh'


def sh(*args, timeout=30):
    r = subprocess.run([str(FPSH), *map(str, args)], cwd=SHELL, capture_output=True, text=True, timeout=timeout)
    return (r.stdout + r.stderr).strip()


def num(reply):
    m = re.findall(r'-?\d+', reply)
    if not m:
        raise SystemExit(f'stop: no number in {reply!r}')
    return int(m[-1])


def byte(a):
    w = mem_get(a & ~3, 1)[0]
    if w is None:
        raise SystemExit(f'stop: could not read {a:#x}')
    return (w >> (8 * (a & 3))) & 0xFF


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('target', type=int)
    ap.add_argument('--max-delta', type=int, default=100)
    ap.add_argument('--margin', type=int, default=200)
    a = ap.parse_args()
    if 'pong' not in sh('ping'):
        raise SystemExit('stop: no pong')
    gate = mem_get(0xC3033A6C, 1)[0]
    st = {'rec': byte(0xC30338D0), 'gate': gate, 'exposing': byte(0xC30338C8), 'saving': byte(0xC30338C9)}
    print('state', st)
    if any(st.values()):
        raise SystemExit('stop: camera busy (recording / shutter / still)')
    cur = num(sh('lens', 'getfpos'))
    near = num(sh('lens', 'cnvfpos', 300))
    far_d = num(sh('lens', 'getfedge', 0))
    far = num(sh('lens', 'cnvfpos', far_d))
    lo, hi = min(near, far) + a.margin, max(near, far) - a.margin
    print(f'getfpos {cur}  near(300)->{near}  inf->{far}  allowed [{lo}, {hi}]  target {a.target}')
    if not lo <= a.target <= hi:
        raise SystemExit('stop: target outside the lens range minus margin')
    if a.target == cur or abs(a.target - cur) > a.max_delta:
        raise SystemExit(f'stop: delta {a.target - cur} not in 1..{a.max_delta}')
    t0 = time.time()
    rep = sh('lens', 'setfpos', a.target, timeout=60)
    print(f'setfpos reply {rep!r} after {time.time() - t0:.2f} s')
    after = num(sh('lens', 'getfpos'))
    print('getfpos after', after)
    return 0 if after == a.target else 1


if __name__ == '__main__':
    sys.exit(main())
