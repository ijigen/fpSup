"""Dump one Icon02-owned group of a stock QS_CINE tile: its pairs (object, clip, props) and who plays it.
Usage: python3 -B tools/stock_group_dump.py k GROUPNAME"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import qs_page_data as QP, editor_data as E
k, gname = int(sys.argv[1]), sys.argv[2]
P = QP.Page(); m = QP.Model([P.rec(o) for o, _t, _s in P.recs], E.pool_str)
root = m.named(f'QS_CINE{k}'); i2 = m.named('Icon02', root)
for owner in [o for o in m.objs if o == i2 or m.objs[o]['parent'] in (i2,)] + [i2]:
    for g in m.groups.get(owner, []):
        if g['group'] != gname: continue
        print('owner', owner, m.objs[owner]['name'], 'entries', g['entries'][:6], '...' if len(g['entries'])>6 else '')
        for ob, cid in g['pairs']:
            props = [(p.name, p.c, [(float(kk[0]) if not isinstance(kk[0], (int,float)) else kk[0], kk[2], kk[3]) for kk in p.keys][:6]) for p in m.clips[(ob, cid)].props]
            print(f'   {ob} {m.objs[ob]["name"]!r} clip {cid}: {props}')
        break
# who plays it
for i, r in enumerate(m.recs):
    if m.comp(i) == 'controlAnimation':
        v = m.values(i)
        if v.get('animationset') == gname:
            print('played by action rec', i, v)
