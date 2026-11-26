"""Dump how the STOCK QS_CINE page draws one tile per function id (read-only, stock page data only).

For tile k: Icon02's value objects (outside QSMENU) and, per id, which are visible at the frame t(id) of the
groups Icon02 owns, with each object's variable bindings; plus Icon01's drawImage image at t(id).
Usage (from projects/qs-container): python3 -B tools/stock_tile_dump.py [k] [id ...]
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from fractions import Fraction
import qs_page_data as QP
import editor_data as E

k = int(sys.argv[1]) if len(sys.argv) > 1 else 1
ids = [int(x) for x in sys.argv[2:]] or [17, 20, 21, 22, 25, 26]
P = QP.Page()
m = QP.Model([P.rec(o) for o, _t, _s in P.recs], E.pool_str)
root = m.named(f'QS_CINE{k}')
i1 = m.named('Icon01', root); i2 = m.named('Icon02', root); qm = m.named('QSMENU', i2)

def under(o, top):
    while o in m.objs:
        if o == top: return True
        o = m.objs[o]['parent']
    return False

def binds(o):
    out = []
    for lid, ev in m.events(o).items():
        v = m.values(ev)
        if v.get('variable-name'):
            out.append(f"{m.comp(ev)}:{v['variable-name']}->{v.get('property-name','')}")
    return out

def vis_at(o, t, owner):
    val = None
    for g in m.groups.get(owner, []):
        for ob, cid in g['pairs']:
            if ob != o: continue
            for p in m.clips[(ob, cid)].props:
                if p.name == 'is-visible' and any(e['a'] <= t <= e['b'] for e in g['entries']):
                    val = (g['group'], QP.prop_value_at(p, t))
    return val

objs = [o for o in m.objs if under(o, i2) and not under(o, qm) and o != i2]
print(f'tile {k}: Icon01 {i1} Icon02 {i2} QSMENU {qm}; Icon02 groups:',
      sorted({g["group"] for g in m.groups.get(i2, [])})[:40])
for o in objs:
    print(f'  obj {o} {m.objs[o]["name"]!r} comps={[m.comp(c) for c in m.comps(o)]} binds={binds(o)}')
for ui in ids:
    t = Fraction(ui * 100, 3)
    shown = []
    for o in objs:
        r = vis_at(o, t, i2)
        if r and r[1]: shown.append(f'{m.objs[o]["name"]}({o})')
    print(f'id {ui}: visible value objects -> {shown}')
