import sys, json, pathlib
LAB = pathlib.Path('/Users/dido/Developer.localized/SIGMAfp_re/projects/emufp-lab')
sys.path.insert(0, str(LAB))
import emu
card, OUT, steps = sys.argv[1], pathlib.Path(sys.argv[2]), json.loads(pathlib.Path(sys.argv[3]).read_text())
OUT.mkdir(parents=True, exist_ok=True)
SA = str((LAB / 'private/camera-savearea-20261130.bin').resolve())
e = emu.Emu.boot(LAB / 'cards' / card, label='vars', env={'EMUFP_SAVE_AREA_IMAGE': SA})
names = ['QS_QSMode'] + [f'QSC_F{k}' for k in range(1, 9)] + [f'QSC_G{k}' for k in range(1, 9)]
try:
    e.key('QS', change_wait=20)
    for name, keys in steps:
        for k in keys:
            e.key(k)
        e.shot(OUT / f'{name}.png')
        vals = {}
        for n in names:
            try: vals[n] = e.var(n)
            except Exception as x: vals[n] = 'ERR'
        print(name, vals, flush=True)
finally:
    e.stop()
