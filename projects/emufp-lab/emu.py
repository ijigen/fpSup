#!/usr/bin/env python3
"""EmuFP harness: boot a card in the emulator, press keys, wait for the screen to settle, read the UI state
(screen name, app variables) and run scenario files.  Offline: never touches a camera.

    python3 emu.py boot CARD_DIR [--label L] [--mode CINE|STILL]     # boot, wait for the UI, print where
    python3 emu.py where [--label L]                                  # screen + focus variables
    python3 emu.py keys QS RIGHT:2 [--label L]                        # each key, then wait for a settled screen
    python3 emu.py shot OUT.png [--label L]
    python3 emu.py vars NAME [NAME ...] [--label L]                   # app variables by name
    python3 emu.py stop [--label L]                                   # quit + sync the SD folder back
Library: Emu(label).key('QS'); .settle(); .where(); .var('QS_QSMode'); .shot(path)

Facts this rests on (2026-11-30, EmuFP @9b4ab50):
- QMP socket in projects/emufp/boot-lab/runs/<label>-cortex-a7/result.json; HMP `x /Nwx` reads VIRTUAL
  addresses through the guest MMU (0xC37B7048 -> app 0xC68FF318 -> app+0x84C screen -> +8 name 'LV_CINE_MEDIUM').
- App variables: registry = *(app+0x888) + 0x60; table {count @+0x1C, entries @+0x20}? -> as ui_drive.app_vars:
  t = reg+0x14: count @+8, entries @+0xC; entry 12 B {fnv1a(name), ?, descriptor}; value at descriptor+8.
- Keys: EmuFP's emufp_key_mask (MENU m, QS q, AEL a, arrows, PLAY p, DISPLAY d, TONE t, MODE o, COLOR c).
  plus OK (RET), dials, POWER (ESC), STILLCINE (V); S1 / S2 / REC are deliberately not offered.
- Settings: the live store is 2496 B at VA 0xC31B32BC (PA 0x431B32BC).  Save it with
  e.cmd('pmemsave', val=0x431B32BC, size=0x9C0, filename=...) and boot with env={'EMUFP_SETTINGS_STORE': file}:
  EmuFP rewrites the block once the firmware has settled (2026-11-30: WB = K survived a reboot this way).
  The 128 KiB IPL save area (PA 0x7FFE0000) does NOT change when a setting changes or at power off."""
import hashlib
import json
import pathlib
import socket
import subprocess
import sys
import time

LAB = pathlib.Path(__file__).resolve().parent
EMU = LAB.parent / 'emufp'
PY = pathlib.Path.home() / '.venvs/emufp/bin/python'
# EmuFP emufp_key_mask / emufp_key_update_hardware / emufp_input_event (emufp-fp.c @9b4ab50):
# RET = OK (direct bit 9); '[' / ']' front dial, ',' / '.' rear dial (4 edges per press); ESC = power switch
# (toggle); V = STILL/CINE selector (toggle).  S = S1, SPC = S2, R = REC exist in EmuFP and are NOT offered here
# (CLAUDE.md: no S1/S2; recording is not modelled).
KEYS = {'MENU': 'm', 'QS': 'q', 'AEL': 'a', 'UP': 'up', 'DOWN': 'down', 'LEFT': 'left', 'RIGHT': 'right',
        'PLAY': 'p', 'DISPLAY': 'd', 'TONE': 't', 'MODE': 'o', 'COLOR': 'c', 'OK': 'ret',
        'FDIAL-': 'bracket_left', 'FDIAL+': 'bracket_right', 'RDIAL-': 'comma', 'RDIAL+': 'dot',
        'POWER': 'esc', 'STILLCINE': 'v'}
APP_PTR, APP_SCREEN = 0xC37B7048, 0x84C
FOCUS_VARS = ('MENU_Level1', 'MENU_Level2', 'MENU_Level3', 'QS_QSMode')


TAB_STRIP = 55                       # MENU_Level1 when the menu's tab strip has the focus
LOAD_DONE_US = 0xC072F6F8           # fpSup/loader-v4/test_boot_card_v4.py


def _alive(pid):
    import os
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def running_sessions():
    out = subprocess.run(['pgrep', '-f', 'qemu-system-arm -M emufp'], capture_output=True, text=True).stdout
    return [int(x) for x in out.split()]


def fnv(t):
    h = 0x811C9DC5
    for b in t.encode():
        h = ((h ^ b) * 0x1000193) & 0xFFFFFFFF
    return h


class Emu:
    def __init__(self, label='dev'):
        self.label = label
        self.run = EMU / 'boot-lab/runs' / f'{label}-cortex-a7'
        self.s = None
        self._vars = None

    # -- session -------------------------------------------------------------------------------------------
    @classmethod
    def boot(cls, card, label='dev', mode='CINE', timeout=120, env=None):
        if running_sessions():
            raise RuntimeError(f'an EmuFP session is still running (pids {running_sessions()}): stop it first')
        import os
        full = dict(os.environ, **{k: str(v) for k, v in (env or {}).items()})
        if 'EMUFP_SAVE_AREA_IMAGE' in full:
            # launch.py drops EMUFP_SAVE_AREA_IMAGE unless it compiles settings from a withheld baseline, so a save
            # area (e.g. the camera's own, settings/camera-savearea-*.bin) is booted through the lower launcher with
            # the environment launch.py would have set (launch.py @9b4ab50 lines 80-235).
            full.update(EMUFP_INITIAL_MODE=mode.lower())
            full.pop('EMUFP_USB_ENABLE', None)
            full.pop('EMUFP_USB_FOLDER', None)
            full.pop('EMUFP_AUDIO_INPUT', None)
            if card:
                full.update(EMUFP_SD_PRESENT='1', EMUFP_SD_FOLDER=str(pathlib.Path(card).resolve()))
                extra = []
            else:
                full['EMUFP_SD_PRESENT'] = '0'
                extra = ['--no-storage']
            cmd = [str(PY), 'boot-lab/sd-lab/launch.py', '--label', label, '--seconds', '60', '--headless',
                   '--keep-running'] + extra
        else:
            cmd = [str(PY), 'launch.py', '--headless', '--keep-running', '--mode', mode, '--no-usb', '--no-mic',
                   '--label', label, '--seconds', '60']
            cmd += ['--sd-folder', str(pathlib.Path(card).resolve())] if card else ['--no-sd']
        subprocess.run(cmd, cwd=EMU, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=full)
        e = cls(label)
        t0 = time.time()
        # Up = a live-view page AND (with a card) the fpSup loader has written LOAD_DONE_US (sloader4.c: the last
        # thing it does).  Keys sent before that are lost (2026-11-30: the 'fpSup' progress banner was still up and
        # QS did not open).  Without a card there is no loader: the live-view page alone.
        lv_at = None
        while time.time() - t0 < timeout:
            try:
                if e.screen().startswith('LV_'):
                    lv_at = lv_at or time.time()
                    done = not card or e.word(LOAD_DONE_US)
                    # 2026-11-30 (F4): with the camera's settings store LOAD_DONE_US stays 0 although LOAD.LOG is
                    # complete; then accept 20 s after the live view and say so.
                    if done or time.time() - lv_at > 20:
                        e.load_done = bool(done)
                        time.sleep(1.0)
                        e.settle()
                        return e
            except Exception:  # noqa: BLE001  (app pointer not set yet)
                pass
            time.sleep(1)
        raise RuntimeError(f'no live view / loader done within {timeout} s')

    def pid(self):
        try:
            return json.loads((self.run / 'result.json').read_text())['live_session']['pid']
        except Exception:  # noqa: BLE001
            return None

    def stop(self):
        """Quit QEMU through session.py (it also syncs the SD folder back) and make sure the process is gone:
        only one session may hold the SD storage (EmuFP's lock), a leftover blocks the next boot."""
        import os
        import signal
        pid = self.pid()
        if self.s:
            self.s.close()
            self.s = None
        subprocess.run([str(PY), 'boot-lab/firmware-ui/session.py', str(self.run), '--stop'], cwd=EMU,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            if not pid or not _alive(pid):
                return
            time.sleep(0.1)
        os.kill(pid, signal.SIGTERM)
        time.sleep(1)
        subprocess.run([str(PY), 'sd_folder.py', 'sync'], cwd=EMU, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # -- QMP -----------------------------------------------------------------------------------------------
    def _connect(self):
        if self.s:
            return
        live = json.loads((self.run / 'result.json').read_text())['live_session']
        self.s = socket.socket(socket.AF_UNIX)
        self.s.settimeout(60)
        self.s.connect(live['qmp_socket'])
        self.f = self.s.makefile('rb')
        json.loads(self.f.readline())
        self.n = 0
        self.cmd('qmp_capabilities')

    def cmd(self, execute, **arguments):
        self._connect() if execute != 'qmp_capabilities' else None
        self.n += 1
        req = {'execute': execute, 'id': self.n}
        if arguments:
            req['arguments'] = arguments
        self.s.sendall(json.dumps(req).encode() + b'\n')
        while True:
            rep = json.loads(self.f.readline())
            if rep.get('id') == self.n:
                if 'error' in rep:
                    raise RuntimeError(rep['error'])
                return rep.get('return')

    def hmp(self, line):
        return self.cmd('human-monitor-command', **{'command-line': line})

    # -- memory --------------------------------------------------------------------------------------------
    def words(self, addr, n=1):
        out = []
        while len(out) < n:
            k = min(256, n - len(out))
            txt = self.hmp(f'x /{k}wx {addr + 4 * len(out):#x}')
            for ln in txt.splitlines():
                if ':' in ln:
                    out += [int(w, 16) for w in ln.split(':', 1)[1].split()]
        return out[:n]

    def word(self, addr):
        return self.words(addr)[0]

    def cstr(self, addr, n=64):
        b = b''.join(w.to_bytes(4, 'little') for w in self.words(addr, n // 4))
        return b.split(b'\0')[0].decode('latin1')

    def screen(self):
        app = self.word(APP_PTR)
        return self.cstr(self.word(self.word(app + APP_SCREEN) + 8))

    def _var_table(self):
        app = self.word(APP_PTR)
        reg = self.word(app + 0x888) + 0x60
        count, ents = self.words(reg + 0x14 + 8, 2)
        w = self.words(ents, count * 3)
        return {w[3 * i]: w[3 * i + 2] for i in range(count)}

    def var(self, name):
        if self._vars is None:
            self._vars = self._var_table()
        d = self._vars.get(fnv(name))
        return None if d is None else self.word(d + 8)

    def where(self):
        out = {'screen': self.screen()}
        for v in FOCUS_VARS:
            out[v] = self.var(v)
        return out

    # -- input / output ------------------------------------------------------------------------------------
    def shot(self, path):
        path = pathlib.Path(path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.cmd('screendump', filename=str(path), format='png')
        for _ in range(50):                        # screendump returns before the file is complete
            if path.exists() and path.stat().st_size > 0:
                break
            time.sleep(0.05)
        return path

    def frame_hash(self):
        p = LAB / '.tmp' / f'{self.label}-settle.png'
        self.shot(p)
        time.sleep(0.05)
        return hashlib.sha256(p.read_bytes()).hexdigest()

    def settle(self, quiet=0.6, limit=10.0):
        """Wait until the screen stops changing: two screenshots `quiet` s apart identical, or the screen cycling
        through frames already seen (a blinking element: 2026-11-30, the live view's exposure-compensation field
        blinks with the camera's settings, so two identical frames never come)."""
        t0, seen, last = time.time(), [], self.frame_hash()
        while time.time() - t0 < limit:
            time.sleep(quiet)
            h = self.frame_hash()
            if h == last or (h in seen and len(seen) >= 2):
                return time.time() - t0
            seen.append(last)
            last = h
        raise RuntimeError(f'screen still changing after {limit} s')

    def key(self, name, hold_ms=120, settle=True, change_wait=4.0):
        """Press, then wait for the screen to CHANGE (up to change_wait s) and then to settle.  A key that changes
        nothing (end of a list) costs change_wait.  2026-11-30: the first QS open builds the whole page and took
        longer than one settle interval, so 'settled' was reported on the old screen."""
        before = self.frame_hash() if settle else None
        self.cmd('send-key', keys=[{'type': 'qcode', 'data': KEYS[name.upper()]}], **{'hold-time': hold_ms})
        if not settle:
            return None
        t0 = time.time()
        while time.time() - t0 < change_wait:
            time.sleep(0.2)
            if self.frame_hash() != before:
                break
        return self.settle()

    def to_live_view(self, limit=6):
        """MENU until a live-view page (closes popups, sub-pages and the menu)."""
        for _ in range(limit):
            if self.screen().startswith('LV_'):
                return True
            self.key('MENU')
        return self.screen().startswith('LV_')

    def menu_tab(self, page, limit=16):
        """From anywhere: live view, open the menu, RIGHT until the screen is `page` (e.g. 'MainY5').  The menu opens
        with the focus on the tab strip (2026-11-30, emulator), so RIGHT moves page by page."""
        self.to_live_view()
        self.key('MENU')
        # The menu reopens with the focus where it was left (a row: RIGHT would open it).  MENU_Level1 is the focused
        # object; 55 = the tab strip (2026-11-30, emulator, MainB1..MainY5).  UP walks rows up, then to the strip.
        for _ in range(10):
            if self.var('MENU_Level1') == TAB_STRIP:
                break
            self.key('UP')
        else:
            raise RuntimeError('tab strip not reached')
        for _ in range(limit):
            if self.screen() == page:
                return True
            self.key('RIGHT')
        raise RuntimeError(f'menu page {page} not reached (at {self.screen()})')

    def keys(self, *seq):
        for k in seq:
            name, _, n = k.partition(':')
            for _ in range(int(n or 1)):
                self.key(name)


def main(argv):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('op')
    ap.add_argument('args', nargs='*')
    ap.add_argument('--label', default='dev')
    ap.add_argument('--mode', default='CINE')
    a = ap.parse_args(argv)
    if a.op == 'boot':
        e = Emu.boot(a.args[0] if a.args else None, a.label, a.mode)
        print(e.where())
        return
    e = Emu(a.label)
    if a.op == 'where':
        print(e.where())
    elif a.op == 'keys':
        e.keys(*a.args)
        print(e.where())
    elif a.op == 'shot':
        print(e.shot(a.args[0]))
    elif a.op == 'vars':
        for n in a.args:
            print(n, e.var(n))
    elif a.op == 'stop':
        e.stop()
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
