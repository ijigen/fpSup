"""Per step: QS-Share 0.1.6test struct st -- posts, t_sel[k][0], QSC_F<k>, and the title (R_L) / value (R_V) double buffers
of tiles 1..3 (offsets: qs-container/tools/st_offsets.py; st = block C4F94000 + state_off 322496)."""
import sys, json, pathlib, struct
LAB = pathlib.Path('/Users/dido/Developer.localized/SIGMAfp_re/projects/emufp-lab')
sys.path.insert(0, str(LAB))
import emu
card, OUT, steps = sys.argv[1], pathlib.Path(sys.argv[2]), json.loads(pathlib.Path(sys.argv[3]).read_text())
import os
ST = 0xC4F94000 + int(os.environ.get("ST_OFF", "322496"))
OFF = dict(txt=14500, t_sel=13736, posts=13700)
OUT.mkdir(parents=True, exist_ok=True)
SA = str((LAB / 'private/camera-savearea-20261130.bin').resolve())
e = emu.Emu.boot(LAB / 'cards' / card, label='txt', env={'EMUFP_SAVE_AREA_IMAGE': SA})
def s(addr, n=12):
    b = b''.join(struct.pack('<I', w) for w in e.words(addr, n))
    return b.split(b'\0')[0][:44].decode('latin1')
def dump(name):
    posts = e.words(ST + OFF['posts'], 1)[0]
    tsel = [e.words(ST + OFF['t_sel'] + 16 * k, 1)[0] for k in range(8)]
    f = [e.var(f'QSC_F{k}') for k in range(1, 9)]
    print(f'{name}: posts={posts} t_sel={tsel} F={f}', flush=True)
    for k in range(3):
        for r, rn in ((0, 'L'), (1, 'V')):
            b = [s(ST + OFF['txt'] + ((k * 4 + r) * 2 + sel) * 512) for sel in (0, 1)]
            print(f'   tile{k+1} {rn}: [0]={b[0]!r}  [1]={b[1]!r}', flush=True)
try:
    e.key('QS', change_wait=20)
    for st in steps:
        name, keys = st[0], st[1]
        for k in keys:
            e.key(k)
        e.shot(OUT / f'{name}.png')
        dump(name)
finally:
    e.stop()
