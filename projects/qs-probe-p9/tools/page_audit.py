#!/usr/bin/env python3
"""QS-Share page audit (Bei's acceptance check, PLAN_0.0.8 "驗收"): from a BUILT BIN (not from the tests), what the
container does to the stock QS page QS_CINE.

    python3 -B tools/page_audit.py                     # out/fpSup/QS-Share_v<names_v4 version>.BIN
    python3 -B tools/page_audit.py path/to/QS-Share_vX.BIN [--list]

Reads the BIN's QS table (cfg qs_off; offsets from the build json next to it, sha256 checked against the BIN), applies
it to the stock records exactly as qsct.c does (qs_page_data.apply_table, the reference the tests hold the ARM code to),
and prints:
  1. objects added: per tile (QS_CINE1..8, any depth) and in total -- Bei's rule: 0 inside the tiles;
  2. stock records changed, grouped by (owner object, record kind, change): 'set' = same length, words changed;
     'grew' = bytes inserted (keys / props / pairs); 'records after' = new records appended behind it (their kinds).
--list prints every changed record.  Private string fields are left as the table holds them (patches = 0): the
audit reads structure, not texts.  No device I/O.
"""
import collections
import hashlib
import json
import pathlib
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import qs_page_data as QP          # noqa: E402
import editor_data as E            # noqa: E402

TAG = {QP.T_OBJECT: 'object', QP.T_COMP: 'component', QP.T_DRAW: 'draw', QP.T_EVENT: 'event',
       QP.T_ACTION: 'action', QP.T_CLIP: 'clip', QP.T_GROUP: 'group', QP.T_CTRL: 'control',
       0x10002: 'header', 0x10007: 'rec7', 0x10008: 'rec8'}


def kind(rec, text):
    t = QP.be(rec, 0)
    name = TAG.get(t, hex(t))
    if t in (QP.T_COMP, QP.T_DRAW, QP.T_EVENT, QP.T_ACTION, QP.T_CTRL):
        try:
            name += ':' + text(QP.be(rec, 8))
        except Exception:
            pass
    if t == QP.T_GROUP:
        try:
            name += ':' + text(QP.be(rec, 20))
        except Exception:
            pass
    return name


def owner_of(rec):
    t = QP.be(rec, 0)
    return QP.be(rec, QP.OWNER[t]) if t in QP.OWNER else (QP.be(rec, 20) if t == QP.T_OBJECT else None)


def main(argv):
    sys.path.insert(0, str(HERE.parents[1] / 'fpSup' / 'loader-v4'))
    import names_v4 as N
    args = [a for a in argv if not a.startswith('--')]
    path = pathlib.Path(args[0]) if args else HERE / 'out' / 'fpSup' / N.file_name('QSCT')
    ver = path.stem.split('_v', 1)[1]
    info = json.loads((path.parent.parent / f'build-{ver}.json').read_text())
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != info['sha256']:
        sys.exit(f'{path}: not the BIN build-{ver}.json describes')
    blob = data[info['qs_off']:]
    qs = info['qs']
    P = QP.Page()
    values = collections.defaultdict(int)
    out = QP.apply_table(blob, qs, P.rec, values)
    text = E.pool_str

    stream = []                       # (stock offset or None, record bytes, new?)
    changed = []
    for o, _t, _s in P.recs:
        if o not in out:
            stream.append((o, P.rec(o), False))
            continue
        recs = [out[o][a:a + n] for a, _tt, n in E.records(out[o])]
        stock = P.rec(o)
        first = recs[0]
        how = []
        if len(first) == len(stock):
            if first != stock:
                how.append('set')
        else:
            how.append('grew +%d' % (len(first) - len(stock)))
        if len(recs) > 1:
            how.append('records after: ' + ', '.join(kind(r, text) for r in recs[1:]))
        changed.append((o, stock, how))
        stream.append((o, first, False))
        stream += [(None, r, True) for r in recs[1:]]

    objs = {}
    for o, r, new in stream:
        if QP.be(r, 0) == QP.T_OBJECT:
            objs[QP.be(r, 20)] = (QP.be(r, 24), new, text(QP.be(r, 28)) if not new or QP.be(r, 28) < 0x80000000 else '?')
    tiles = {P.named(f'QS_CINE{k}'): k for k in range(1, 9)}

    def tile_of(i):
        seen = 0
        while i in objs and seen < 64:
            if i in tiles:
                return tiles[i]
            i = objs[i][0]
            seen += 1
        return None
    per = collections.Counter()
    added = [i for i, (_p, new, _n) in objs.items() if new]
    for i in added:
        per[tile_of(i)] += 1
    print(f'{path.name}  ({len(data)} B, sha256 {info["sha256"][:16]})')
    print('1. objects added')
    for k in range(1, 9):
        here = [i for i in added if tile_of(i) == k]
        print(f'   QS_CINE{k}: {per[k]}  ' + ', '.join(f'{objs[i][2]} (id {i}, parent {P.objs.get(objs[i][0], ("?",))[0]})'
                                               for i in sorted(here)))
    print(f'   outside the tiles: {per[None]}')
    print(f'   total: {len(added)}' + ('   names: ' + ', '.join(sorted({objs[i][2] for i in added})) if added else ''))
    new_records = collections.Counter(kind(r, text) for _o, r, new in stream if new)
    print('   new records (all kinds): %d  %s' % (sum(new_records.values()), dict(new_records.most_common())))
    print(f'2. stock records changed: {len(changed)} of {len(P.recs)}')
    groups = collections.Counter()
    for o, stock, how in changed:
        ow = owner_of(stock)
        on = P.objs[ow][0] if ow in P.objs else ('-' if ow is None else str(ow))
        groups[(on, kind(stock, text), '; '.join(h.split(':')[0] if h.startswith('records') else
                                                 ('grew' if h.startswith('grew') else h) for h in how))] += 1
    for (on, kd, how), n in sorted(groups.items(), key=lambda x: (-x[1], x[0])):
        print(f'   {n:4d}  {on:<24} {kd:<44} {how}')
    if '--list' in argv:
        for o, stock, how in changed:
            ow = owner_of(stock)
            print(f'   +0x{o:06X}  {P.objs.get(ow, ("-",))[0]:<24} {kind(stock, text):<44} {"; ".join(how)}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
