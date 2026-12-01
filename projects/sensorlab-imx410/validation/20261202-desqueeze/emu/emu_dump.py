import sys, pathlib, os
LAB = pathlib.Path('/Users/dido/Developer.localized/SIGMAfp_re/projects/emufp-lab'); sys.path.insert(0, str(LAB))
import emu
card, out = sys.argv[1], pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
SA = str((LAB / 'private/camera-savearea-20261130.bin').resolve())
e = emu.Emu.boot(LAB / 'cards' / card, label='dump', env={'EMUFP_SAVE_AREA_IMAGE': SA})
def dump(tag):
    for base in range(0xC0000000, 0xC8000000, 0x1000000):
        f = out / f'{tag}-{base:08x}.bin'
        r = e.hmp(f'memsave {base:#x} 0x1000000 "{f}"')
        if r.strip(): print(tag, hex(base), r.strip()[:80], flush=True)
try:
    e.key('QS', change_wait=20)
    for k in ('DOWN', 'RIGHT', 'RIGHT', 'AEL'): e.key(k)
    e.shot(out / 'sub.png'); dump('sub')
    for k in ('RIGHT', 'RDIAL-', 'AEL'): e.key(k)
    e.shot(out / 'back.png'); dump('back')
finally:
    e.stop()
