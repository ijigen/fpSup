"""How often does the transient glyph at (56..98, 586..608) appear per step?  Runs the matrix walk `n` times per combo."""
import json, sys, shutil, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import run_matrix as M
from PIL import Image
n = int(sys.argv[1]); ids = sys.argv[2:]
out = {}
for cid in ids:
    c = next(x for x in M.COMBOS if x['id'] == cid)
    cnt = {}
    for r in range(n):
        M.run(c)
        for s, _k in M.WALK:
            im = Image.open(M.OUT / cid / f'{s}.png').convert('L').crop((56, 586, 98, 608))
            if sum(1 for v in im.getdata() if v > 128):
                cnt[s] = cnt.get(s, 0) + 1
    out[cid] = cnt
    print(cid, cnt, flush=True)
json.dump(out, open(M.OUT / 'glyph_count.json', 'w'), indent=1)
