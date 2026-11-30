#!/usr/bin/env python3
"""EmuFP: read the settings fields the MOV gates read (apply/ap.c ap_mov_gate_now) under Bei's camera settings + the
MOV store, on the stock card (no sup).  Offline only.   python3 -B emu_settings.py OUT.json"""
import json
import pathlib
import sys

LAB = pathlib.Path('/Users/dido/Developer.localized/SIGMAfp_re/projects/emufp-lab')
sys.path.insert(0, str(LAB))
import emu  # noqa: E402

e = emu.Emu.boot(None, label='movset', env={'EMUFP_SAVE_AREA_IMAGE': LAB / 'private/camera-savearea-20261130.bin',
                                            'EMUFP_SETTINGS_STORE': LAB / 'private/camera-store-mov.bin'})
try:
    st = e.word(0xC3075230)
    b = lambda a: e.word(a & ~3) >> (8 * (a & 3)) & 0xFF        # noqa: E731
    r = dict(settings=hex(st), w=e.word(st), h=e.word(st + 4), fmt=e.word(st + 0xC), rate=e.word(st + 0x14),
             c25_byte_AC=b(st + 0xAC), c45_word_180=e.word(st + 0x180), c45_byte_184=b(st + 0x184),
             c47_word_39C=e.word(st + 0x39C), eis_byte_33D=b(st + 0x33D), crop_word_334=e.word(st + 0x334),
             hdmi_C3033A50=e.word(0xC3033A50), key=[hex(x) for x in e.words(0xC375D7D4, 20)])
    print(r)
    pathlib.Path(sys.argv[1]).write_text(json.dumps(r, indent=1))
finally:
    e.stop()
