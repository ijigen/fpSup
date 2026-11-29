#!/usr/bin/env python3
"""Drive an EmuFP session (projects/emufp, external) over its QMP socket: keys, screenshots, memory reads.
The camera-side counterpart is fpSup/fp_usb_shell/ui_drive.py; this never touches a real camera.

    python3 emu_drive.py RUN keys MENU RIGHT DOWN:2      # camera key names, NAME:n repeats, WAIT:ms pauses
    python3 emu_drive.py RUN shot out.png
    python3 emu_drive.py RUN mem 0xC37B72A8 4            # 32-bit words, virtual address (current MMU)
    python3 emu_drive.py RUN status | stop
RUN = projects/emufp/boot-lab/runs/<label>-cortex-a7 (holds result.json with the live QMP socket).

Key map = EmuFP's emufp_key_mask (boot-lab/firmware-ui/emufp-fp.c): MENU m, QS q, AEL a, arrows, PLAY p,
DISPLAY d, TONE t, MODE o, COLOR c.  There is no S1 / S2 / REC binding in the emulator."""
import json
import pathlib
import socket
import sys
import time

KEYS = {'MENU': 'm', 'QS': 'q', 'AEL': 'a', 'UP': 'up', 'DOWN': 'down', 'LEFT': 'left', 'RIGHT': 'right',
        'PLAY': 'p', 'DISPLAY': 'd', 'TONE': 't', 'MODE': 'o', 'COLOR': 'c'}
HOLD_MS, GAP_S = 120, 0.6


class QMP:
    def __init__(self, run):
        live = json.loads((pathlib.Path(run) / 'result.json').read_text())['live_session']
        self.s = socket.socket(socket.AF_UNIX)
        self.s.settimeout(30)
        self.s.connect(live['qmp_socket'])
        self.f = self.s.makefile('rb')
        json.loads(self.f.readline())
        self.n = 0
        self.cmd('qmp_capabilities')

    def cmd(self, execute, **arguments):
        self.n += 1
        req = {'execute': execute, 'id': self.n}
        if arguments:
            req['arguments'] = arguments
        self.s.sendall(json.dumps(req).encode() + b'\n')
        while True:
            line = self.f.readline()
            if not line:
                return None
            rep = json.loads(line)
            if rep.get('id') == self.n:
                if 'error' in rep:
                    raise RuntimeError(rep['error'])
                return rep.get('return')

    def hmp(self, line):
        return self.cmd('human-monitor-command', **{'command-line': line})

    def key(self, name):
        self.cmd('send-key', keys=[{'type': 'qcode', 'data': KEYS[name]}], **{'hold-time': HOLD_MS})

    def mem(self, addr, n):
        out = self.hmp(f'x /{n}wx {addr:#x}')
        words = []
        for ln in out.splitlines():
            words += [int(w, 16) for w in ln.split(':', 1)[1].split()]
        return words


def main(argv):
    run, op, rest = argv[0], argv[1], argv[2:]
    q = QMP(run)
    if op == 'keys':
        for k in rest:
            name, _, n = k.partition(':')
            if name == 'WAIT':
                time.sleep(int(n) / 1000)
                continue
            for _ in range(int(n or 1)):
                q.key(name.upper())
                time.sleep(GAP_S)
    elif op == 'shot':
        pathlib.Path(rest[0]).resolve().parent.mkdir(parents=True, exist_ok=True)
        q.cmd('screendump', filename=str(pathlib.Path(rest[0]).resolve()), format='png')
        print(rest[0])
    elif op == 'mem':
        for i, w in enumerate(q.mem(int(rest[0], 0), int(rest[1]) if len(rest) > 1 else 1)):
            print(f'{int(rest[0], 0) + 4 * i:#010x}: {w:#010x}')
    elif op == 'status':
        print(q.cmd('query-status'))
    elif op == 'stop':
        q.cmd('quit')
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
