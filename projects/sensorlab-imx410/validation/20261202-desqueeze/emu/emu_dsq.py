import sys, json, pathlib
LAB = pathlib.Path('/Users/dido/Developer.localized/SIGMAfp_re/projects/emufp-lab')
sys.path.insert(0, str(LAB))
import emu
OUT = pathlib.Path(sys.argv[1])
SA = str((LAB / 'private/camera-savearea-20261130.bin').resolve())
e = emu.Emu.boot(LAB / 'cards/bei-v113dsq', label='dsq', env={'EMUFP_SAVE_AREA_IMAGE': SA})
log = []
VARS = ['QS_QSMode'] + [f'MV_QSMENU_QS{i}' for i in range(1, 9)]
def snap(name):
    e.shot(OUT / f'{name}.png')
    w = e.where()
    log.append({'step': name, 'where': str(w), **{v: e.var(v) for v in VARS}})
    print(name, w, [e.var(v) for v in VARS], flush=True)
try:
    snap('lv')
    e.key('QS', change_wait=20); snap('open')
    steps = [('down', ['DOWN']), ('r1', ['RIGHT']), ('t7', ['RIGHT']),
             ('auto', ['FDIAL+']), ('auto-end', ['FDIAL+']), ('off', ['FDIAL-']), ('auto2', ['FDIAL+']),
             ('sub', ['AEL']), ('sub-w', ['RIGHT']), ('w+1', ['FDIAL+']), ('w+10', ['RDIAL+']),
             ('sub-h', ['RIGHT']), ('h-1', ['FDIAL-']), ('sub-t1', ['LEFT', 'LEFT']), ('back', ['AEL']),
             ('t7-custom', []), ('to-auto', ['FDIAL+']), ('closed', ['QS']), ('reopen', ['QS'])]
    for name, keys in steps:
        for k in keys:
            e.key(k)
        snap(name)
except Exception as x:
    log.append({'error': repr(x)}); print('ERROR', x)
finally:
    e.stop()
(OUT / 'log.json').write_text(json.dumps(log, indent=1, default=str))
