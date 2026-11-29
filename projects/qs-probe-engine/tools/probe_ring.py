#!/usr/bin/env python3
"""qsprobe-engine probe2 (TEST ONLY): read and decode the probe ring of QS-Share 0.0.15probe2
(projects/qs-container/notes/FOOTER_STOCK_SURVEY.md §6, P8a-P8d) from the camera.  Read-only: `mem get` through
fp_usb_shell/putfile.mem_get.  (probe1's decoder: validation/20261128-probe1/source/probe_ring.py)

    python3 -B projects/qs-probe-engine/tools/probe_ring.py --loadlog LOAD.LOG          # block from LOAD.LOG
    python3 -B projects/qs-probe-engine/tools/probe_ring.py --block 0xC51B1C00

Addresses: S = block + state_off (out/build-0.0.15probe2.json); S+0 must read 0x4E555251 ("QRUN", struct st magic) and
S+PROBE_OFF 0x32425250 ("PRB2"); anything else: wrong block / not probe2 -> nothing is decoded.
Ring at S+PROBE_OFF: magic, n (entries written), tile (our tile whose QSC_T holds 5, 0 = none), sets (posts), then 64
entries {code, seq, a, b}:
  33  C posted QSC_T<a> = 5      (b = the internal focus id the hook got)
  34  C posted QSC_T<a> = -1     (b = 0: the focus left tile a; 1: QS was left on tile a -- a layout load)
  41..48  page event "QSC_T<k> in 0..31" fired, k = code - 40 (a = internal focus, b = the C's tile then)
  50  page event "QS_QSMode in 0..48" fired (a stock tile got the focus)"""
import argparse
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SH = ROOT / 'fpSup' / 'fp_usb_shell'
PROBE_OFF = 68732                    # offsetof(struct st, pr_magic): checked by test_probe.Ring against the build
ST_MAGIC, PROBE_MAGIC, N = 0x4E555251, 0x32425250, 64
SET, LEAVE, STOCK = 33, 34, 50
TILE_NAMES = {}                      # filled by --tiles (e.g. "FORMAT,DC,RES,FPS,RECIPE,MB/s,K,QR")


def entries(words):
    """the ring words (4 + 4 N) -> ([(seq, code, a, b)] in write order, n written)"""
    magic, n = words[0], words[1]
    if magic != PROBE_MAGIC:
        raise SystemExit(f'probe magic {magic:#x} != PRB2: not the probe2 build or wrong address')
    ring = [tuple(words[4 + 4 * i:8 + 4 * i]) for i in range(N)]
    out = sorted((e[1], e[0], e[2], e[3]) for e in ring if e[0])
    return [e for e in out if e[0] >= max(0, n - N)], n


def tname(k):
    return f'tile {k}' + (f' {TILE_NAMES[k]}' if k in TILE_NAMES else '')


def describe(code, a, b):
    if code == SET:
        return f'C: {tname(a)} <- 5 (focus id {b})'
    if code == LEAVE:
        return f'C: {tname(a)} <- -1 (' + ('focus left it' if b == 0 else 'QS left on it') + ')'
    if 41 <= code <= 48:
        return f'page: T{code - 40} event ({tname(code - 40)}), focus id {a}'
    if code == STOCK:
        return f'page: QS_QSMode 0..48 event, focus id {a}'
    return '?'


def steps(es):
    """split the ring at the C posts: a step = the C entries of one hook / layout call, then the page codes after"""
    out, cur = [], None
    for e in es:
        if e[1] in (SET, LEAVE):
            # one hook call posts at most [LEAVE, SET]; a layout load's LEAVE (b = 1) is a step of its own
            if cur is None or cur['page'] or e[1] == LEAVE or any(x[1] == SET or x[3] == 1 for x in cur['c']):
                cur = dict(c=[], page=[])
                out.append(cur)
            cur['c'].append(e)
        else:
            if cur is None:
                cur = dict(c=[], page=[])
                out.append(cur)
            cur['page'].append(e)
    return out


def verdicts(es):
    out = ['', 'verdicts (FOOTER_STOCK_SURVEY.md §6; P8b is the screenshots, not the ring):']
    prev = None                              # the previous step's kind: 'close', 'stock', 'ours'
    tally = {}
    for st in steps(es):
        sets = [e for e in st['c'] if e[1] == SET]
        leaves = [e for e in st['c'] if e[1] == LEAVE]
        codes = [e[1] for e in st['page']]
        if sets:
            k = sets[0][2]
            n = codes.count(40 + k)
            case = {'close': 'P8c reopen after QS was left', 'stock': 'P8a back from a stock tile'}.get(
                prev, 'P8a our tile -> our tile' if leaves else 'P8a first entry')
            v = 'OK (1 event)' if n == 1 else 'FAIL: no event' if n == 0 else f'?: {n} events'
            out.append(f'  {case:32s} {tname(k):18s} {v}')
            tally.setdefault(case, []).append(n == 1)
            prev = 'ours'
        elif leaves and leaves[0][3] == 1:
            out.append(f'  QS left on {tname(leaves[0][2])} (T <- -1 posted)')
            prev = 'close'
        elif leaves:
            n = codes.count(STOCK)
            v = 'OK (1 event)' if n == 1 else 'FAIL: no event' if n == 0 else f'?: {n} events'
            out.append(f'  {"P8d our tile -> stock tile":32s} {tname(leaves[0][2]):18s} {v}')
            tally.setdefault('P8d our tile -> stock tile', []).append(n == 1)
            prev = 'stock'
        stray = [c for c in codes if 41 <= c <= 48 and not (sets and c == 40 + sets[0][2])]
        if stray:
            out.append(f'    unexpected page codes {stray} (a T event without its post: U2 model wrong)')
    out.append('')
    for case, oks in tally.items():
        out.append(f'  {case}: {sum(oks)}/{len(oks)} OK')
    return out


def decode(words):
    es, n = entries(words)
    lines = [f'{n} entries written ({min(n, N)} kept)']
    for seq, code, a, b in es:
        lines.append(f'{seq:5d} {code:3d}  {describe(code, a, b)}')
    lines += verdicts(es)
    return '\n'.join(lines)


def block_from_loadlog(text, name='QS-Share_v'):
    """LOAD.LOG lines are '<code> <block> <word> <file>'; code 0A = loaded (e.g. '0A C51B1C00 0000000F
    QS-Share_v0.0.17test.BIN').  The last loaded QS-Share's block."""
    hits = [ln.split() for ln in text.splitlines() if name in ln]
    hits = [h for h in hits if len(h) >= 4 and h[0].upper() == '0A']
    if not hits:
        raise SystemExit('no loaded QS-Share in LOAD.LOG')
    if 'probe2' not in hits[-1][3]:
        raise SystemExit(f'LOAD.LOG: the loaded QS-Share is {hits[-1][3]}, not the probe2 build')
    return int(hits[-1][1], 16)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--block', type=lambda x: int(x, 0))
    ap.add_argument('--loadlog')
    ap.add_argument('--build', default=str(HERE.parent / 'out' / 'build-0.0.15probe2.json'))
    ap.add_argument('--tiles', default='FORMAT,DC,RES,FPS,RECIPE,MB/s,K,QR',
                    help='the eight tiles as on screen (names only)')
    a = ap.parse_args()
    TILE_NAMES.update({k + 1: t for k, t in enumerate(a.tiles.split(','))})
    block = a.block if a.block is not None else block_from_loadlog(pathlib.Path(a.loadlog).read_text(errors='replace'))
    state_off = json.loads(pathlib.Path(a.build).read_text())['state_off']
    S = block + state_off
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
        raise SystemExit(f'S = {S:#x}: struct st magic missing (block {block:#x} + state_off {state_off})')
    print(f'block {block:#x}  S {S:#x}  ring {S + PROBE_OFF:#x}')
    print(decode(words(S + PROBE_OFF, 4 + 4 * N)))


if __name__ == '__main__':
    main()
