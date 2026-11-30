#!/usr/bin/env python3
"""EmuFP walk for Sensor Lab 0.1.1test (MOV v1) + QS-Share 0.1.4test under Bei's camera settings (FORMAT = MOV).
Offline only (QEMU running the stock 5.02 firmware, projects/emufp + projects/emufp-lab/emu.py); no camera.

    python3 -B emu_walk.py SL_BIN QS_BIN OUT_DIR [tiles|capable]

SL_BIN must be the --emu-no-lv build (EmuFP F4: an LV restart on our virtual mode stops its GUI); its record is Bei's
(--settings-from projects/qs-container/validation/20261130-v012-live/backup/SensorLab-IMX410_v0.0.19test.BIN).
Steps: live view, QS (FORMAT tile focus), the four tiles to the right, the FPS dial, FORMAT dialled to DNG (the stock
format variable and settings word read back), FORMAT dialled to MOV again.  Each step: a screenshot, the screen name,
QS_QSMode, MV_RecordingFormat, the settings object's format / size / rate words (*0xC3075230 +0xC / +0 / +4 / +0x14),
Sensor Lab's tile texts (QSC_V1..8 are QS-Share's texts: read as variables)."""
import json
import pathlib
import shutil
import sys

LAB = pathlib.Path('/Users/dido/Developer.localized/SIGMAfp_re/projects/emufp-lab')
sys.path.insert(0, str(LAB))
import emu  # noqa: E402

SA = LAB / 'private/camera-savearea-20261130.bin'
STORE = LAB / 'private/camera-store-mov.bin'
VARS = ['QS_QSMode', 'MV_RecordingFormat', 'MV_DNGQuality', 'MV_Resolution', 'MV_FrameRate']


def card(sl, qs, out):
    d = out / 'card'
    if d.exists():
        shutil.rmtree(d)
    shutil.copytree(LAB / 'cards/v019', d, ignore=shutil.ignore_patterns('*.BIN', 'LOAD.LOG'))
    for name in ('LOADER.BIN', 'SUPMGR.BIN', 'USB-Shell_v3.4.0.BIN'):
        shutil.copy(LAB / 'cards/v019/fpSup' / name, d / 'fpSup' / name)
    shutil.copytree(LAB / 'cards/v019/fpSup/UI', d / 'fpSup/UI', dirs_exist_ok=True)
    shutil.copy(sl, d / 'fpSup' / pathlib.Path(sl).name)
    shutil.copy(qs, d / 'fpSup' / pathlib.Path(qs).name)
    return d


def state(e):
    st = e.word(0xC3075230)
    out = {'screen': e.screen(), **{v: e.var(v) for v in VARS}}
    if st:
        w = e.words(st, 6)
        out['settings'] = dict(w=w[0], h=w[1], fmt=w[3], rate=w[5])
    return out


def main():
    sl, qs, out = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    d = card(sl, qs, out)
    e = emu.Emu.boot(d, label='movv1', env={'EMUFP_SAVE_AREA_IMAGE': SA, 'EMUFP_SETTINGS_STORE': STORE})
    log = {'load_done': e.load_done, 'steps': []}
    walks = {
        # walk 1 / 2: Bei's recipe (12B 1x1 on DC HD: FHD needs zoom 3186 -> not MOV-capable): the tiles in MOV, the
        # FPS dial, FORMAT to DNG through the stock setter
        'tiles': [('01-lv', []), ('02-qs', ['QS']), ('03-t2', ['RIGHT']), ('04-t3', ['RIGHT']), ('05-t4', ['RIGHT']),
                  ('06-fps-plus', ['RDIAL+']), ('07-fps-minus', ['RDIAL-']), ('08-back-to-t1', ['LEFT', 'LEFT', 'LEFT']),
                  ('09-fmt-to-dng', ['RDIAL-']), ('10-dng-settled', []), ('11-fmt-to-mov', ['RDIAL+']),
                  ('12-mov-settled', []), ('13-closed', ['QS'])],
        # walk 3: RECIPE dialled to a MOV-capable one (3x3 for FHD), FORMAT shows "recipe"; DNG and back to MOV
        'capable': [('01-lv', []), ('02-qs', ['QS']), ('03-recipe', ['DOWN']), ('04-r1', ['RDIAL+']), ('05-r2', ['RDIAL+']),
                    ('06-r3', ['RDIAL+']), ('07-r4', ['RDIAL+']), ('08-r5', ['RDIAL+']), ('09-fmt', ['UP']),
                    ('10-settled', []), ('11-to-dng', ['RDIAL-']), ('12-dng', ['RIGHT']), ('13-back', ['LEFT']),
                    ('14-to-mov', ['RDIAL+']), ('15-mov', ['RIGHT']), ('16-back', ['LEFT']), ('17-closed', ['QS'])],
        # walk 4: DNG, RES to FHD, RECIPE to 3x3 (MOV-capable at the stock FHD), FORMAT to MOV through the stock setter
        'capable2': [('01-lv', []), ('02-qs', ['QS']), ('03-to-dng', ['RDIAL-']), ('04-settled', ['RIGHT']),
                     ('05-res', ['RIGHT'])] + [(f'{6 + i:02d}-res-{i + 1}', ['RDIAL-']) for i in range(7)] +
                    [('13-k', ['DOWN']), ('14-recipe', ['LEFT', 'LEFT'])] +
                    [(f'{15 + i:02d}-rcp-{i + 1}', ['RDIAL+']) for i in range(4)] +
                    [('19-fmt', ['UP']), ('20-fmt-settled', ['RIGHT']), ('21-back', ['LEFT']), ('22-to-mov', ['RDIAL+']),
                     ('23-mov', ['RIGHT']), ('24-back', ['LEFT']), ('25-fps', ['RIGHT', 'RIGHT', 'RIGHT']),
                     ('26-fps-dial', ['RDIAL+']), ('27-fps-dial2', ['RDIAL+']), ('28-closed', ['QS'])],
        # walk 5 (EmuFP's rear dial: RDIAL+ steps the QS value DOWN the list, walk 4): DNG, RES 6K -> FHD, RECIPE up
        # its presets to 3x3 (MOV-capable at the stock FHD), FORMAT to MOV through the stock setter, the FPS carriers
        'capable3': [('01-lv', []), ('02-qs', ['QS']), ('03-to-dng', ['RDIAL+']), ('04-dc', ['RIGHT']),
                     ('05-res', ['RIGHT'])] + [(f'{6 + i:02d}-res-{i + 1}', ['RDIAL+']) for i in range(7)] +
                    [('13-k', ['DOWN']), ('14-recipe', ['LEFT', 'LEFT'])] +
                    [(f'{15 + i:02d}-rcp-{i + 1}', ['RDIAL-']) for i in range(11)] +
                    [('26-fmt', ['UP']), ('27-to-mov', ['RDIAL-']), ('28-dc', ['RIGHT']), ('29-fmt', ['LEFT']),
                     ('30-fps', ['RIGHT', 'RIGHT', 'RIGHT']), ('31-fps-dial', ['RDIAL-']), ('32-fps-dial2', ['RDIAL-']),
                     ('33-res', ['LEFT']), ('34-res-dial', ['RDIAL+']), ('35-fmt', ['LEFT', 'LEFT']),
                     ('36-to-dng', ['RDIAL+']), ('37-dc', ['RIGHT']), ('38-closed', ['QS'])],
    }
    steps = walks[sys.argv[4] if len(sys.argv) > 4 else 'tiles']
    try:
        for name, keys in steps:
            for k in keys:
                e.key(k)
            if not keys:
                e.settle(quiet=1.5, limit=12.0)
            e.shot(out / f'{name}.png')
            s = state(e)
            log['steps'].append({'step': name, 'keys': keys, **s})
            print(name, s, flush=True)
    finally:
        e.stop()
        lg = d / 'fpSup/LOAD.LOG'
        log['load_log'] = lg.read_text(errors='replace').replace('\0', '').strip() if lg.exists() else None
        (out / 'walk.json').write_text(json.dumps(log, indent=1))


if __name__ == '__main__':
    main()
