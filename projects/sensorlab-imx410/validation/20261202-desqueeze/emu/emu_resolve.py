"""Breakpoint on the string resolver C05E5B58 across the AEL return from a sub-QS with a changed value: log every
resolve of one of our tile text buffers (id = address - 0x80000000): which buffer, the caller (lr), and what the
buffer holds at that instant.  (GDB watchpoints hang this QEMU build; breakpoints work.)"""
import sys, os, json, pathlib, struct, time
LAB = pathlib.Path('/Users/dido/Developer.localized/SIGMAfp_re/projects/emufp-lab')
sys.path.insert(0, str(LAB)); sys.path.insert(0, str(LAB / 'tools'))
import emu, rsp
card, OUT = sys.argv[1], pathlib.Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
pre = json.loads(os.environ.get('PRE', '["DOWN","RIGHT","RIGHT","AEL","RIGHT","RDIAL-"]'))
press = json.loads(os.environ.get('PRESS', '["AEL"]'))
ST = 0xC4F94000 + int(os.environ.get('ST_OFF', '322496'))
TXT = ST + 14500; TXT_END = TXT + 8 * 4 * 2 * 512
def name(a):
    i = (a - TXT) // 512; k, r, sel = i // 8, (i // 2) % 4, i % 2
    return f't{k+1}{"LVSY"[r]}{sel}'
SA = str((LAB / 'private/camera-savearea-20261130.bin').resolve())
e = emu.Emu.boot(LAB / 'cards' / card, label='resolve', env={'EMUFP_SAVE_AREA_IMAGE': SA})
log = open(OUT / 'resolve.txt', 'w')
def P(*a): print(*a, flush=True); print(*a, file=log, flush=True)
g = None
try:
    e.key('QS', change_wait=20)
    for k in pre: e.key(k)
    e.shot(OUT / 'before.png')
    P('F', [e.var(f'QSC_F{k}') for k in range(1, 9)])
    sock = '/tmp/emufp-gdb-%d.sock' % os.getpid()
    if os.path.exists(sock): os.unlink(sock)
    e.hmp(f'gdbserver unix:{sock},server=on,wait=off'); time.sleep(0.5)
    g = rsp.RSP(sock, timeout=30); P('?', g.send('?'))
    BP = int(os.environ.get('BP', '0xC05E5B58'), 16)
    P('Z0', g.z(0, BP, 2))
    n = ours = 0; t0 = time.time()
    for key in press:
        g._raw(b'c'); time.sleep(0.3)
        e.key(key, settle=False); P('=====', key, 'sent')
        g.s.settimeout(float(os.environ.get('QUIET', '6')))
        while ours < 2000:
            try: stop = g._recv()
            except Exception:
                P('quiet'); g.s.sendall(b'\x03'); g._recv(); break
        R = g.regs(); n += 1
            if os.environ.get('MODE') == 'set':
                obj, idx = R[0], R[3]
                p5 = g.words(R[13], 1)[0]
                def cs(a):
                    if a < 0x40000000: return None
                    try: return g.mem(a, 40).split(b'\0')[0].decode('latin1')
                    except Exception: return '?'
                try:
                    tab, slots = g.words(obj + 0x1C, 1)[0], g.words(obj + 0x20, 1)[0]
                    h = g.mem(tab + idx * 2, 2); slot = slots + (h[0] | h[1] << 8) * 4
                    cur, base = g.words(slot, 2)
                except Exception: cur = base = slot = 0
                cc = cs(cur) or ''; nn = cs(p5) or ''
            if TXT <= (p5 | 0x80000000) < TXT_END or any(w in cc + nn for w in ('DESQ', 'CUSTOM', 'WIDTH', 'HEIGHT')):
                    ours += 1
                    P(f'{time.time()-t0:6.2f} #{n} obj={obj:#x} idx={idx} new={name(p5|0x80000000) if TXT <= (p5|0x80000000) < TXT_END else hex(p5)} {cs(p5)!r:24} cur={cs(cur)!r:24} base={cs(base)!r} lr={R[14]:#x}')
            g.z(0, BP, 2, on=False); g.send('s'); g.z(0, BP, 2)
            g._raw(b'c')
    P('hits total', n, 'ours', ours)
    g.z(0, BP, 2, on=False); g._raw(b'c'); g.s.close(); g = None
    time.sleep(3); e.hmp('gdbserver none')
    e.shot(OUT / 'after.png')
    P('F', [e.var(f'QSC_F{k}') for k in range(1, 9)])
finally:
    try: e.hmp('gdbserver none'); e.cmd('cont')
    except Exception: pass
    pid = e.pid(); e.stop()
    try: os.kill(pid, 9)
    except Exception: pass
