"""Version comparison: the same key walk for every Sensor Lab + QS-Share pair in combos.json, under Bei's camera
settings (private/camera-savearea-20261130.bin + camera-store-mov.bin: FORMAT = MOV, see FINDINGS F4).
    python3 matrix/run_matrix.py [ID ...]
Output: runs/matrix/<ID>/<step>.png, vars.json; runs/matrix/sheet-<step>.png (one row per combo) after all run."""
import json
import pathlib
import shutil
import sys
import traceback

LAB = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
import emu  # noqa: E402

COMBOS = json.loads((LAB / 'matrix/combos.json').read_text())
SA = (LAB / 'private/camera-savearea-20261130.bin').resolve()
STORE = (LAB / 'private/camera-store-mov.bin').resolve()
OUT = LAB / 'runs/matrix'
# (step name, keys before the shot)
WALK = [('lv', []), ('qs', ['QS']), ('t2', ['RIGHT']), ('t3', ['RIGHT']), ('t4', ['RIGHT']),
        ('t4-ael', ['AEL']), ('t4-back', ['AEL']), ('t8', ['DOWN']), ('t7', ['LEFT']), ('t6', ['LEFT']),
        ('t5', ['LEFT']), ('t1', ['UP']), ('closed', ['QS']), ('reopen', ['QS'])]
WALKS = {'main': None, 'dial': [('qs', ['QS']), ('fps', ['RIGHT', 'RIGHT', 'RIGHT']), ('fps+1', ['RDIAL+']),
         ('fps+2', ['RDIAL+']), ('fps-2', ['RDIAL-', 'RDIAL-']), ('dc', ['LEFT', 'LEFT']), ('dc+1', ['RDIAL+']),
         ('dc+1-res', ['RIGHT']), ('dc+1-fps', ['RIGHT']), ('dc-back', ['LEFT', 'LEFT', 'RDIAL-']), ('closed', ['QS']),
         ('reopen', ['QS'])]}
VARS = ['QS_QSMode'] + [f'MV_QSMENU_QS{i}' for i in range(1, 9)]


def card_for(c):
    d = LAB / 'cards' / f'matrix-{c["id"]}'
    if d.exists():
        shutil.rmtree(d)
    shutil.copytree(LAB / 'cards/v019', d, ignore=shutil.ignore_patterns('*.BIN', 'LOAD.LOG'))
    for name in ('LOADER.BIN', 'SUPMGR.BIN', 'USB-Shell_v3.4.0.BIN'):
        shutil.copy(LAB / 'cards/v019/fpSup' / name, d / 'fpSup' / name)
    shutil.copytree(LAB / 'cards/v019/fpSup/UI', d / 'fpSup/UI', dirs_exist_ok=True)
    shutil.copy((LAB / c['sl_bin']).resolve(), d / 'fpSup' / f'SensorLab-IMX410_v{c["sl"]}test.BIN')
    shutil.copy((LAB / c['qs_bin']).resolve(), d / 'fpSup' / f'QS-Share_v{c["qs"]}test.BIN')
    return d


def run(c, walk='main'):
    steps = WALK if walk == 'main' else WALKS[walk]
    out = OUT / (c['id'] if walk == 'main' else f"{c['id']}-{walk}")
    out.mkdir(parents=True, exist_ok=True)
    card = card_for(c)
    res = {'combo': c, 'steps': {}, 'error': None}
    e = emu.Emu.boot(card, label=f'mx{c["id"]}', env={'EMUFP_SAVE_AREA_IMAGE': SA, 'EMUFP_SETTINGS_STORE': STORE})
    res['load_done'] = e.load_done
    try:
        for name, keys in steps:
            for k in keys:
                e.key(k)
            e.shot(out / f'{name}.png')
            res['steps'][name] = {'screen': e.screen(), **{v: e.var(v) for v in VARS}}
    except Exception:  # noqa: BLE001
        res['error'] = traceback.format_exc()[-800:]
    finally:
        e.stop()
        log = card / 'fpSup/LOAD.LOG'
        res['load_log'] = log.read_text(errors='replace').replace('\0', '').strip() if log.exists() else None
    (out / 'vars.json').write_text(json.dumps(res, indent=1))
    print(c['id'], 'error' if res['error'] else 'ok', flush=True)


def sheets():
    from PIL import Image, ImageDraw
    ids = [c['id'] for c in COMBOS if (OUT / c['id'] / 'lv.png').exists()]
    for name, _k in WALK:
        W = Image.new('RGB', (360 + 60, 240 * len(ids)), (40, 40, 40))
        d = ImageDraw.Draw(W)
        for r, i in enumerate(ids):
            c = next(x for x in COMBOS if x['id'] == i)
            p = OUT / i / f'{name}.png'
            if p.exists():
                W.paste(Image.open(p).convert('RGB').resize((360, 240)), (60, 240 * r))
            d.text((4, 240 * r + 4), f'{i}\nSL\n{c["sl"]}\nQS\n{c["qs"]}', fill=(255, 255, 0))
        W.save(OUT / f'sheet-{name}.png')


if __name__ == '__main__':
    args = sys.argv[1:]
    walk = 'main'
    if args and args[0].startswith('--walk='):
        walk = args.pop(0).split('=', 1)[1]
    want = args or [c['id'] for c in COMBOS]
    for c in COMBOS:
        if c['id'] in want:
            try:
                run(c, walk)
            except Exception:  # noqa: BLE001
                print(c['id'], 'boot failed', traceback.format_exc()[-300:], flush=True)
    sheets()
