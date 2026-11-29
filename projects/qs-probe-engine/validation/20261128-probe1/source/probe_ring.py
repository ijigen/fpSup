#!/usr/bin/env python3
"""qsprobe-engine (TEST ONLY): read and decode the GUI-engine probe ring (projects/qs-container/notes/
GUI_ENGINE_RULES.md P1-P5) from the camera.  Read-only: `mem get` through fp_usb_shell/putfile.mem_get.

    python3 -B projects/qs-probe-engine/tools/probe_ring.py --block 0xC51B1C40          # block from LOAD.LOG
    python3 -B projects/qs-probe-engine/tools/probe_ring.py --loadlog LOAD.LOG          # or parse it

Addresses: S = block + state_off (out/build-<ver>.json); S+0 must read 0x4E555251 ("QRUN", struct st magic) and
S+PROBE_OFF 0x31425250 ("PRB1"); anything else: wrong block / not the probe build -> nothing is decoded.
Ring at S+PROBE_OFF: magic, n (entries written), press, pc, then 64 entries {code, seq, a, b}."""
import argparse
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SH = ROOT / 'fpSup' / 'fp_usb_shell'
PROBE_OFF = 68732                    # offsetof(struct st, pr_magic): checked by test_probe.Ring against the build
ST_MAGIC, PROBE_MAGIC, N = 0x4E555251, 0x31425250, 64
NAMES = {20: 'P1 QSC_PB changed', 21: 'P2 x (record first)', 22: 'P2 y (local lower)', 23: 'P3 QSC_PC changed',
         24: 'P3/P5 QS_QSMode 49..72', 25: 'P4 mask-0 QS_QSMode', 26: '  (MV_QSMENU_QS5..8)',
         30: 'C: P1 posted', 31: 'C: P3 posted (focus hook)'}


def entries(words):
    """the ring words (4 + 4 N) -> [(seq, code, a, b)] in write order"""
    magic, n = words[0], words[1]
    if magic != PROBE_MAGIC:
        raise SystemExit(f'probe magic {magic:#x} != PRB1: not the probe build or wrong address')
    ring = [tuple(words[4 + 4 * i:8 + 4 * i]) for i in range(N)]
    out = sorted((e[1], e[0], e[2], e[3]) for e in ring if e[0])
    return [e for e in out if e[0] >= max(0, n - N)], n


def ui4(b):
    return [(b >> (8 * i)) & 0xFF for i in range(4)]


def decode(words):
    es, n = entries(words)
    lines = [f'{n} entries written ({min(n, N)} kept)']
    for seq, code, a, b in es:
        extra = ''
        if code == 30:
            extra = f'press {a}: posted ' + ('2, 1 (from 1)' if b == 0x21 else '1 (same value)')
        elif code == 31:
            extra = f'QSC_PC <- {a}, hook id {b}'
        elif code in (24, 26):
            extra = f'internal focus {a}, MV ids {ui4(b)}'
        elif code in (20, 21, 22, 23, 25):
            extra = f'internal focus {a}'
        lines.append(f'{seq:5d} {code:3d} {NAMES.get(code, "?"):28s} {extra}')
    lines += verdicts(es)
    return '\n'.join(lines)


def verdicts(es):
    out = ['', 'verdicts (GUI_ENGINE_RULES.md):']
    # P1: after each C marker 30, the 20s before the next 30
    marks = [i for i, e in enumerate(es) if e[1] == 30]
    for k, i in enumerate(marks):
        j = marks[k + 1] if k + 1 < len(marks) else len(es)
        n20 = sum(1 for e in es[i + 1:j] if e[1] == 20)
        kind = es[i][3]
        if kind == 0x21:
            v = {0: 'coalesced (no net change, no event)', 1: 'final value only', 2: 'every post'}.get(n20, f'{n20}?')
        else:
            v = {0: 'same value: no event', 1: 'same value fires'}.get(n20, f'{n20}?')
        out.append(f'  P1 press {es[i][2]}: {n20} x code 20 -> {v}')
    # P2 / P3 / P4: per focus (between C markers 31)
    foc = [i for i, e in enumerate(es) if e[1] == 31]
    for k, i in enumerate(foc):
        j = foc[k + 1] if k + 1 < len(foc) else len(es)
        codes = [e[1] for e in es[i + 1:j] if e[1] in (21, 22, 23, 24, 25)]
        if not codes:
            out.append(f'  focus {es[i][3]}: no page event (a stock id, or none fired)')
            continue
        both = 21 in codes and 22 in codes
        p2 = ('record order' if codes.index(21) < codes.index(22) else 'local id') if both else 'one missing'
        p3 = ('post first' if 23 in codes and 24 in codes and codes.index(23) < codes.index(24) else
              'focus first' if 23 in codes and 24 in codes else 'one missing')
        p4 = 'mask-0 fired' if 25 in codes else 'mask-0 did NOT fire'
        out.append(f'  focus {es[i][3]}: {codes}  P2 {p2}; P3 {p3}; P4 {p4}')
    return out


def block_from_loadlog(text, name='QS-Share_v'):
    """LOAD.LOG lines are '<code> <block> <word> <file>'; code 0A = loaded (e.g. '0A C51B1C00 0000000F
    QS-Share_v0.0.17test.BIN').  The last loaded QS-Share's block."""
    hits = [ln.split() for ln in text.splitlines() if name in ln]
    hits = [h for h in hits if len(h) >= 4 and h[0].upper() == '0A']
    if not hits:
        raise SystemExit('no loaded QS-Share in LOAD.LOG')
    if 'probe' not in hits[-1][3]:
        raise SystemExit(f'LOAD.LOG: the loaded QS-Share is {hits[-1][3]}, not the probe build')
    return int(hits[-1][1], 16)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--block', type=lambda x: int(x, 0))
    ap.add_argument('--loadlog')
    ap.add_argument('--build', default=str(HERE.parent / 'out' / 'build-0.0.15probe1.json'))
    a = ap.parse_args()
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
