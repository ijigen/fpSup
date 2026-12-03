import sys, json, pathlib
LAB = pathlib.Path('/Users/dido/Developer.localized/SIGMAfp_re/projects/emufp-lab')
sys.path.insert(0, str(LAB))
import emu
card, OUT, steps = sys.argv[1], pathlib.Path(sys.argv[2]), json.loads(pathlib.Path(sys.argv[3]).read_text())
OUT.mkdir(parents=True, exist_ok=True)
SA = str((LAB / 'private/camera-savearea-20261130.bin').resolve())
e = emu.Emu.boot(LAB / 'cards' / card, label='walk', env={'EMUFP_SAVE_AREA_IMAGE': SA})
VARS = ['QS_QSMode'] + [f'MV_QSMENU_QS{i}' for i in range(1, 9)]
try:
    e.key('QS', change_wait=20)
    for name, keys in steps:
        for k in keys:
            e.key(k)
        e.shot(OUT / f'{name}.png')
        print(name, e.where()['screen'], [e.var(v) for v in VARS], flush=True)
finally:
    e.stop()
