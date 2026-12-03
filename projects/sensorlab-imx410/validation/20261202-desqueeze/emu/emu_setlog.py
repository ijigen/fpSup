"""Log UIC's string-property setter FUN_c05d6990(obj, flag, ?, idx, [sp]=new) over a key sequence: for every call whose
new string is one of our tile buffers, or whose new / current text mentions a watched word, print the object, the new
text, the object's current text (slot = [obj+0x20] + u16[[obj+0x1C] + 2*idx] * 4) and the caller.
The setter skips when strcmp(current, new) == 0 (decomp blk_c05.c FUN_c05d6990).
GDB breakpoints only (watchpoints hang this QEMU build); a hit is stepped over by remove / step / re-insert.

env: PRE (json keys before the stub), PRESS (json keys logged), QUIET (s), WORDS (comma list)"""
import sys, os, json, pathlib, struct, time
LAB = pathlib.Path('/Users/dido/Developer.localized/SIGMAfp_re/projects/emufp-lab')
sys.path.insert(0, str(LAB)); sys.path.insert(0, str(LAB / 'tools'))
import emu, rsp
card, OUT = sys.argv[1], pathlib.Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
pre = json.loads(os.environ.get('PRE', '["DOWN","RIGHT","RIGHT"]'))
press = json.loads(os.environ.get('PRESS', '["AEL","RIGHT","RDIAL-","AEL"]'))
words = os.environ.get('WORDS', 'DESQ,CUSTOM,WIDTH,HEIGHT').split(',')
ST = 0xC4F94000 + int(os.environ.get('ST_OFF', '322496'))
TXT = ST + 14500; TXT_END = TXT + 8 * 4 * 2 * 512
BP = 0xC05D6990
def name(a):
    a |= 0x80000000
    if not TXT <= a < TXT_END: return hex(a)
    i = (a - TXT) // 512; k, r, sel = i // 8, (i // 2) % 4, i % 2
    return f't{k+1}{"LVSY"[r]}{sel}'
SA = str((LAB / 'private/camera-savearea-20261130.bin').resolve())
e = emu.Emu.boot(LAB / 'cards' / card, label='setlog', env={'EMUFP_SAVE_AREA_IMAGE': SA})
log = open(OUT / 'setlog.txt', 'w')
def P(*a): print(*a, flush=True); print(*a, file=log, flush=True)
try:
    e.key('QS', change_wait=20)
    for k in pre: e.key(k)
    sock = '/tmp/emufp-gdb-%d.sock' % os.getpid()
    if os.path.exists(sock): os.unlink(sock)
    e.hmp(f'gdbserver unix:{sock},server=on,wait=off'); time.sleep(0.5)
    g = rsp.RSP(sock, timeout=30); P('?', g.send('?'))
    def cs(a):
        if a < 0x40000000: return ''
        try: return g.mem(a, 48).split(b'\0')[0].decode('latin1')
        except Exception: return '?'
    P('Z0', g.z(0, BP, 2))
    n = lost = 0; t0 = time.time(); track = {}
    for i, key in enumerate(press):
        g._raw(b'c'); time.sleep(0.3)
        e.key(key, settle=False); P(f'===== {i} {key}')
        g.s.settimeout(float(os.environ.get('QUIET', '3')))
        while True:
            try: g._recv()
            except Exception:
                if e.cmd('query-status').get('status') == 'debug':
                    lost += 1                     # stopped, but the stop reply never came: a hit all the same
                else:
                    g.s.sendall(b'\x03'); g._recv(); break
            R = g.regs(); n += 1
            obj, idx = R[0], R[3]
            p5 = g.words(R[13], 1)[0]
            try:
                tab, slots = g.words(obj + 0x1C, 1)[0], g.words(obj + 0x20, 1)[0]
                h = g.mem(tab + idx * 2, 2); cur = g.words(slots + (h[0] | h[1] << 8) * 4, 1)[0]
            except Exception: cur = 0
            nn, cc = cs(p5), cs(cur)
            if TXT <= (p5 | 0x80000000) < TXT_END and name(p5)[:2] in ('t1', 't2'): track[obj] = name(p5)[:3]
            if obj in track or TXT <= (p5 | 0x80000000) < TXT_END or any(w in nn + cc for w in words):
                P(f'{time.time()-t0:6.2f} [{track.get(obj, "")}] obj={obj:#x} idx={idx} new={name(p5)} {nn[:30]!r:32} cur={cc[:30]!r:32}@{name(cur) if cur else 0} '
                  f'{"SKIP" if nn == cc else "SET"} lr={R[14]:#x}')
            g.z(0, BP, 2, on=False); g.send('s'); g.z(0, BP, 2)
            g._raw(b'c')
        g.z(0, BP, 2, on=False)
        g._raw(b'c'); time.sleep(1.5); e.shot(OUT / f'{i}-{key}.png')
        P('   F', [e.var(f'QSC_F{k}') for k in range(1, 9)])
        g.s.sendall(b'\x03'); g._recv(); g.z(0, BP, 2)
    g.z(0, BP, 2, on=False); g._raw(b'c'); g.s.close()
    P('hits total', n, 'lost stop replies', lost)
finally:
    try: e.hmp('gdbserver none'); e.cmd('cont')
    except Exception: pass
    pid = e.pid(); e.stop()
    try: os.kill(pid, 9)
    except Exception: pass
