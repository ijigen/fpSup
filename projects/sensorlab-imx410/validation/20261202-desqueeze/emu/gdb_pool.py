import sys, os, pathlib, time
LAB = pathlib.Path('/Users/dido/Developer.localized/SIGMAfp_re/projects/emufp-lab')
sys.path.insert(0, str(LAB)); sys.path.insert(0, str(LAB / 'tools'))
import emu, rsp
SA = str((LAB / 'private/camera-savearea-20261130.bin').resolve())
e = emu.Emu.boot(LAB / 'cards/res1', label='pool', env={'EMUFP_SAVE_AREA_IMAGE': SA})
try:
    e.key('QS', change_wait=20)
    sock = '/tmp/emufp-gdb-p.sock'
    if os.path.exists(sock): os.unlink(sock)
    e.hmp(f'gdbserver unix:{sock},server=on,wait=off'); time.sleep(0.5)
    g = rsp.RSP(sock, timeout=10); g.send('?')
    BP = 0xC05D9B40
    g.z(0, BP, 2); g._raw(b'c'); time.sleep(0.3); e.key('RIGHT', settle=False)
    seen = 0
    for _ in range(400):
        try: g._recv()
        except Exception: break
        R = g.regs()
        if R[1] >= 0xC4F00000 and R[1] < 0xC5100000 or (R[1] >= 0x44F00000 and R[1] < 0x45100000):
            p1 = R[0]; obj = g.words(p1 + 0x34, 1)[0]; rd = g.words(obj + 4, 1)[0]
            ln, base = g.words(rd + 0x10, 2)
            print(f'str {R[1]:#x} p1={p1:#x} reader={rd:#x} base={base:#x} len={ln:#x} end={base+ln:#x} lr={R[14]:#x}')
            seen += 1
            if seen >= 3: break
        g.z(0, BP, 2, on=False); g.send('s'); g.z(0, BP, 2); g._raw(b'c')
    g.z(0, BP, 2, on=False); g._raw(b'c'); g.s.close()
finally:
    try: e.hmp('gdbserver none'); e.cmd('cont')
    except Exception: pass
    pid = e.pid(); e.stop()
    try: os.kill(pid, 9)
    except Exception: pass
