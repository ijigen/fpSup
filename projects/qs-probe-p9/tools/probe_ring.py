#!/usr/bin/env python3
"""qsprobe P9 (TEST ONLY): read and decode the probe ring of QS-Share 0.0.19probe3 (projects/qs-container/notes/
GUI_ENGINE_RULES.md "P9": does an on-visible event fire again when its object becomes visible again?).  Read-only:
`mem get` through fp_usb_shell/putfile.mem_get.  Never while recording or in playback.

    python3 -B projects/qs-probe-p9/tools/probe_ring.py --loadlog LOAD.LOG      # block from LOAD.LOG
    python3 -B projects/qs-probe-p9/tools/probe_ring.py --block 0xC51B1C00

S = block + state_off (out/build-0.0.19probe3.json); S+0 must read 0x4E555251 ("QRUN") and S+PROBE_OFF 0x33425250
("PRB3"), else nothing is decoded.  Ring: magic, n (entries written), 2 spare, then 64 entries {code, seq, a, b}:
  26  page: E26 fired -- the retry object (under Root, visible from the build), on-visible only (baseline)
  27  page: E27 fired -- tile 7's member, on-visible only            <- the P9 question
  28  page: E28 fired -- tile 7's member, value-change only on QSC_PV (never posted): must never appear
  29  page: E29 fired -- tile 1's member, on-visible only (shown by the id group at a build)
      (a = the internal focus id then, b = sub-QS open + 1: 0 = main QS)
  31  C: sub-QS opened (a = function index, b = tile 7's UI id in it, 65..72)
  32  C: sub-QS closed (a = 1: focus moved back, b = tile 7's UI id after it)
  33  C: a layout load (a = 1: it left QS; 0: anything else, e.g. QS opening)"""
import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SH = ROOT / 'fpSup' / 'fp_usb_shell'
PROBE_OFF = 68744                    # offsetof(struct st, pr_magic): checked by test_probe.Ring against the build
ST_MAGIC, PROBE_MAGIC, N = 0x4E555251, 0x33425250, 64
E_ROOT, E_T7, E_T7CHG, E_T1 = 26, 27, 28, 29
OPEN, CLOSE, LAYOUT = 31, 32, 33
C_CODES = (OPEN, CLOSE, LAYOUT)


def entries(words):
    """the ring words (4 + 4 N) -> ([(seq, code, a, b)] in write order, n written)"""
    magic, n = words[0], words[1]
    if magic != PROBE_MAGIC:
        raise SystemExit(f'probe magic {magic:#x} != PRB3: not the probe3 build or wrong address')
    ring = [tuple(words[4 + 4 * i:8 + 4 * i]) for i in range(N)]
    out = sorted((e[1], e[0], e[2], e[3]) for e in ring if e[0])
    return [e for e in out if e[0] >= max(0, n - N)], n


def describe(code, a, b):
    if code == LAYOUT:
        return 'C: layout load, ' + ('QS left' if a else 'not leaving QS (QS opening, a menu ...)')
    if code == OPEN:
        return f'C: sub-QS opened (function {a}), tile 7 now UI {b}'
    if code == CLOSE:
        return f'C: sub-QS closed (focus back: {a}), tile 7 now UI {b}'
    names = {E_ROOT: 'E26 root object on-visible', E_T7: 'E27 tile 7 on-visible', E_T7CHG: 'E28 tile 7 change-only',
             E_T1: 'E29 tile 1 on-visible'}
    if code in names:
        return f'page: {names[code]} (focus {a}, ' + ('main QS' if b == 0 else 'in the sub-QS') + ')'
    return '?'


def steps(es):
    """a step = one C entry (or the start) and the page codes after it"""
    out = [dict(c=None, page=[])]
    for e in es:
        if e[1] in C_CODES:
            out.append(dict(c=e, page=[]))
        else:
            out[-1]['page'].append(e[1])
    return [s for s in out if s['c'] is not None or s['page']]


def verdicts(es):
    out = ['', 'verdicts (GUI_ENGINE_RULES.md "P9"):']
    p9 = []
    bad28 = False
    for st in steps(es):
        c, codes = st['c'], st['page']
        n = {k: codes.count(k) for k in (E_ROOT, E_T7, E_T7CHG, E_T1)}
        bad28 |= n[E_T7CHG] > 0
        cnt = f'26x{n[E_ROOT]} 27x{n[E_T7]} 28x{n[E_T7CHG]} 29x{n[E_T1]}'
        if c is None:
            out.append(f'  (before the first C entry)          {cnt}')
        elif c[1] == LAYOUT and not c[2]:
            base = 'build baseline OK' if n[E_ROOT] == 1 else 'no QS build here' if not any(n.values()) else '?'
            ctl = 'E29 fired at the build' if n[E_T1] else 'E29 did not fire at the build'
            out.append(f'  layout load (QS open?)             {cnt}   {base}; {ctl}')
        elif c[1] == LAYOUT:
            out.append(f'  layout load leaving QS             {cnt}')
        elif c[1] == OPEN:
            v = 'P9 YES (shown again -> fired)' if n[E_T7] == 1 else 'P9 NO (shown again, no event)' if n[E_T7] == 0 \
                else f'?: {n[E_T7]} events'
            p9.append(n[E_T7])
            out.append(f'  sub-QS open (tile 7 -> UI {c[3]:2d})       {cnt}   {v}' +
                       ('; E29 fired with tile 1 already shown' if n[E_T1] else ''))
        elif c[1] == CLOSE:
            v = 'OK (nothing)' if not (n[E_T7] or n[E_T1]) else 'note: on-visible fired at the return'
            out.append(f'  sub-QS close (tile 7 -> UI {c[3]:2d})      {cnt}   {v}')
    out.append('')
    if bad28:
        out.append('  E28 fired: QSC_PV did not change, so the model is wrong -- STOP, nothing below counts')
    if p9:
        yes, no = sum(1 for x in p9 if x == 1), sum(1 for x in p9 if x == 0)
        out.append(f'  P9: {yes}/{len(p9)} sub-QS opens fired E27, {no}/{len(p9)} none' +
                   ('  => P9 holds (G1)' if yes == len(p9) else '  => P9 does not hold (G2: Bei)' if no == len(p9)
                    else '  => mixed: not a rule, STOP'))
    else:
        out.append('  P9: no sub-QS open in the ring')
    return out


def decode(words):
    es, n = entries(words)
    lines = [f'{n} entries written ({min(n, N)} kept)']
    for seq, code, a, b in es:
        lines.append(f'{seq:5d} {code:3d}  {describe(code, a, b)}')
    lines += verdicts(es)
    return '\n'.join(lines)


def block_from_loadlog(text, name='QS-Share_v'):
    """LOAD.LOG lines '<code> <block> <word> <file>'; 0A = loaded.  The last loaded QS-Share's block, probe3 only."""
    hits = [ln.split() for ln in text.splitlines() if name in ln]
    hits = [h for h in hits if len(h) >= 4 and h[0].upper() == '0A']
    if not hits:
        raise SystemExit('no loaded QS-Share in LOAD.LOG')
    if 'probe3' not in hits[-1][3]:
        raise SystemExit(f'LOAD.LOG: the loaded QS-Share is {hits[-1][3]}, not the probe3 build')
    return int(hits[-1][1], 16)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--block', type=lambda x: int(x, 0))
    ap.add_argument('--loadlog')
    ap.add_argument('--build', default=str(HERE.parent / 'out' / 'build-0.0.19probe3.json'))
    a = ap.parse_args()
    if a.block is None and not a.loadlog:
        ap.error('--block or --loadlog')
    block = a.block if a.block is not None else block_from_loadlog(pathlib.Path(a.loadlog).read_text(errors='replace'))
    S = block + json.loads(pathlib.Path(a.build).read_text())['state_off']
    sys.path.insert(0, str(SH))
    import putfile                                            # camera module: only for a live read

    def words(addr, n):
        out = []
        while n:
            k = min(n, 16)
            for _ in range(3):                                # mem get drops replies: retry
                v = putfile.mem_get(addr, k)
                if None not in v:
                    break
            else:
                raise SystemExit(f'mem get {addr:#x}+{k}: incomplete')
            out += [int(x) for x in v]
            addr += 4 * k
            n -= k
        return out
    if words(S, 1)[0] != ST_MAGIC:
        raise SystemExit(f'S = {S:#x}: struct st magic missing (block {block:#x})')
    print(f'block {block:#x}  S {S:#x}  ring {S + PROBE_OFF:#x}')
    print(decode(words(S + PROBE_OFF, 4 + 4 * N)))


if __name__ == '__main__':
    main()
