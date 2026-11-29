"""Run uic_tokens.walk over every resource set; write a JSON summary: per tag, per page record count, coverage,
the header the interpreter reads before a deferred 'skip', and the distinct token-kind strings of fully read tags.
    python3 -B tools/uic_tokens_sweep.py OUT.json"""
import collections, json, sys, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import uic_tokens as UT
from test_uic_roundtrip import page_names

out = {'pages': {}, 'tags': {}}
tags = collections.defaultdict(lambda: {'n': 0, 'uncovered': 0, 'skip_at': collections.Counter(), 'kinds': collections.Counter(), 'ex': {}})
t0 = time.time()
IMG = UT.NP.load_firmware(UT.NP._default_image())
ONLY = sys.argv[2].split(',') if len(sys.argv) > 2 else None
for name in [n for n in page_names() if not ONLY or n in ONLY]:
    probe = UT.TokenProbe(IMG)        # a fresh synthetic heap per page (one probe ran out after ~7 pages)
    probe.install_arena()
    n = bad = 0
    try:
        for tag, off, size, toks in UT.walk(probe, name):
            n += 1
            T = tags[hex(tag)]
            T['n'] += 1
            if not UT.covered(size, toks):
                bad += 1; T['uncovered'] += 1; T['ex'].setdefault('uncovered', [name, off, size, toks[:20]])
            if toks and toks[-1][0] == 'skip':
                T['skip_at'][toks[-1][1]] += 1
            else:
                ks = ''.join(k[0] for k, _o, _w in toks)
                T['kinds'][ks] += 1
                T['ex'].setdefault(ks[:60], [name, off, size])
        out['pages'][name] = {'records': n, 'uncovered': bad}
    except Exception as e:  # noqa: BLE001
        out['pages'][name] = {'records': n, 'error': repr(e)[:200]}
    print(name, out['pages'][name], f'{time.time()-t0:.0f}s', flush=True)
for t, T in tags.items():
    out['tags'][t] = {'n': T['n'], 'uncovered': T['uncovered'], 'skip_at': dict(T['skip_at']),
                      'n_kind_patterns': len(T['kinds']), 'kinds_top': T['kinds'].most_common(5), 'ex': T['ex'] if len(T['ex']) < 50 else {}}
json.dump(out, open(sys.argv[1], 'w'), indent=1)
