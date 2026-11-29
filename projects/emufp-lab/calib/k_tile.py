"""F2/F3: the stock K tile (QS id 26) on a first QS open vs after close + reopen.  Reads the white-balance and QS
variables at each step and screenshots the K tile."""
import json, pathlib, sys
LAB = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
import emu
V = ['CM_WhiteBalance', 'CM_WBFIX_ColorTemp', 'CM_WBAJ_ColorTemp', 'EXCL_WhiteBalance', 'QS_EXCL26', 'QS_QSMode',
     'MV_QSMENU_QS7', 'LV_ColorTemp', 'LV_ColorTempDisp', 'QS_SCROLL_WBCurrent', 'QS_SCROLL_WBCursor']
def snap(e, tag, out):
    d = {v: e.var(v) for v in V}
    e.shot(LAB / f'runs/k_tile/{tag}.png')
    out[tag] = d
    print(tag, d)
e = emu.Emu.boot(LAB / 'cards/v019', label='ktile')
out = {}
try:
    snap(e, '0-lv', out)
    e.key('QS'); e.keys('RIGHT:2', 'DOWN', 'LEFT'); snap(e, '1-first-k', out)
    e.key('QS'); snap(e, '2-closed', out)
    e.key('QS'); snap(e, '3-reopen', out)
    e.keys('LEFT', 'RIGHT'); snap(e, '4-reopen-left-right', out)
finally:
    e.stop()
(LAB / 'runs/k_tile/vars.json').write_text(json.dumps(out, indent=1))
