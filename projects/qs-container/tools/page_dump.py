"""Offline, read-only: dump any stock NBU page (resource set) as text -- object tree, components, events + actions,
groups (intervals, pairs), clips (first 12 keys per prop).  Used for notes/FOOTER_STOCK_SURVEY.md (2026-11-28).
    python3 -B tools/page_dump.py QS_CINE Y2_3C ...   -> <out>/<page>.txt   (ALL = every set in nbu_sets.json)
    --out DIR (default: ./page_dumps).  Offsets are page-relative (+0x...), same as Page() and the notes."""
import sys, pathlib, struct
QC = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(QC))
import qs_page_data as QP, editor_data as E
be = QP.be
def dump(name, out):
    a, off, data = E.page_bytes(name)
    P = QP.Page(data, name)
    recs = [P.rec(o) for o, _t, _s in P.recs]
    offs = [o for o, _t, _s in P.recs]
    m = QP.Model(recs, E.pool_str)
    w = out.write
    w(f'#PAGE {name} addr {a:#x} records {len(recs)} objects {len(m.objs)}\n')
    kids = {}
    for i, o in m.objs.items(): kids.setdefault(o['parent'], []).append(i)
    def fmt(v):
        if isinstance(v, bytes): return v.hex()
        if isinstance(v, float): return f'{v:g}'
        return repr(v)
    def show(oid, depth):
        o = m.objs[oid]
        ind = '  ' * depth
        w(f'{ind}OBJ {oid} {o["name"]!r} parent {o["parent"]} @+{offs[o["rec"]]:#x}\n')
        for i in m.own.get(oid, []):
            t = be(recs[i], 0)
            if t == QP.T_CLIP:
                c = m.clips[(oid, be(recs[i], 24))]
                ps = []
                for p in c.props:
                    ks = []
                    for (_k, fl, tt, v) in p.keys[:12]:
                        vv = f'{QP.unf32(v):g}' if p.kind == 1 else (E.pool_str(v) if p.kind in (11,12,13) and v < 0x40000 else v)
                        ks.append(f'{tt}:{vv}')
                    ps.append(f'{p.name}[{p.dim}]c{p.c}=' + ','.join(ks) + ('…' if len(p.keys) > 12 else ''))
                w(f'{ind}  CLIP {be(recs[i],24)} @+{offs[i]:#x}: ' + ' | '.join(ps) + '\n')
            elif t == QP.T_GROUP:
                g = [d for d in m.groups[oid] if True]
                d = QP.NF.decode_image_array(QP.NF.Record(t, 0, recs[i][8:]), QP.pool())
                gn = E.pool_str(be(recs[i], 20))
                ents = d.get('entries', [])
                w(f'{ind}  GROUP {gn!r} @+{offs[i]:#x} entries {[(e.get("a"),e.get("b"),e.get("name") if "name" in e else None) for e in ents][:20]} pairs {d.get("pairs")}\n')
            elif t in (QP.T_COMP, QP.T_DRAW, QP.T_EVENT, QP.T_ACTION, QP.T_CTRL, 0x10007, 0x10008):
                try:
                    comp = m.comp(i); vals = m.values(i)
                except Exception as ex:
                    comp = E.pool_str(be(recs[i], 8)); vals = {'ERR': str(ex)}
                kind = {QP.T_COMP:'COMP', QP.T_DRAW:'DRAW', QP.T_EVENT:'EVENT', QP.T_ACTION:'ACT', QP.T_CTRL:'CTRL', 0x10007:'R7', 0x10008:'R8'}[t]
                extra = ''
                if t == QP.T_EVENT: extra = f' inst={E.pool_str(be(recs[i],20))!r} lid={be(recs[i],28)}'
                elif t == QP.T_ACTION: extra = f' ev={be(recs[i],24)}'
                elif t in LOCAL: extra = f' lid={be(recs[i],QP.LOCAL[t])}'
                w(f'{ind}  {kind} {comp}{extra} @+{offs[i]:#x} ' + ' '.join(f'{k}={fmt(v)}' for k, v in vals.items()) + '\n')
            else:
                w(f'{ind}  REC tag {t:#x} @+{offs[i]:#x} len {len(recs[i])}\n')
        for c in sorted(kids.get(oid, [])):
            show(c, depth + 1)
    roots = [i for i, o in m.objs.items() if o['parent'] not in m.objs]
    for r in sorted(roots): show(r, 0)
    # records not owned by objects
    owned = set(i for l in m.own.values() for i in l) | set(o['rec'] for o in m.objs.values())
    for i, r in enumerate(recs):
        if i not in owned:
            w(f'UNOWNED tag {be(r,0):#x} @+{offs[i]:#x} len {len(r)}\n')
LOCAL = QP.LOCAL
if __name__ == '__main__':
    import json
    args = sys.argv[1:]
    out = pathlib.Path('page_dumps')
    if '--out' in args:
        i = args.index('--out'); out = pathlib.Path(args[i + 1]); del args[i:i + 2]
    names = args
    if names == ['ALL']:
        names = [s['name'] for s in json.load(open(QC.parents[1] / 'research/ui/nbu_sets.json'))['sets']]
    out.mkdir(parents=True, exist_ok=True)
    d = out
    for n in names:
        try:
            with open(d / f'{n}.txt', 'w') as f: dump(n, f)
        except Exception as ex:
            print('FAIL', n, type(ex).__name__, ex)
