import sys, json, pathlib
LAB = pathlib.Path('/Users/dido/Developer.localized/SIGMAfp_re/projects/emufp-lab')
sys.path.insert(0, str(LAB))
import emu
card, OUT, steps = sys.argv[1], pathlib.Path(sys.argv[2]), json.loads(pathlib.Path(sys.argv[3]).read_text())
OUT.mkdir(parents=True, exist_ok=True)
SA = str((LAB / 'private/camera-savearea-20261130.bin').resolve())
e = emu.Emu.boot(LAB / 'cards' / card, label='rects', env={'EMUFP_SAVE_AREA_IMAGE': SA})
def rects():
    w = e.words(0xC37B7054, 1 + 24)
    out = [w[0]]
    for i in range(3):
        r = w[1 + 3 + 8 * i - 3: 1 + 8 * (i + 1)] if False else w[1 + 8 * i: 1 + 8 * (i + 1)]
        out.append(r)
    return out
try:
    e.key('QS', change_wait=20)
    for name, keys, wait in steps:
        for k in keys:
            e.key(k, change_wait=wait)
        e.shot(OUT / f'{name}.png')
        r = rects()
        print(name, r[0], [[hex(x) if j == 1 else x for j, x in enumerate(rr)] for rr in r[1:]], flush=True)
finally:
    e.stop()
