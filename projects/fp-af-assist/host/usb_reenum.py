#!/usr/bin/env python3
"""Make EP83 Bulk/1024 after boot without touching the cable: one host-side re-enumeration.

Why: the dev USB-Shell's USBFIX (C0032808) lands after the camera already enumerated, so the
host still holds the stock descriptors (EP83 Interrupt/64). The camera builds its configuration
descriptor on every GET_DESCRIPTOR (C0033158 type 2/7 -> C0032BE0 -> C00327B8), so a host
re-enumeration (port reset, no VBUS drop) should read the patched one -- the same path a replug
takes. Offline RE only (notes/USB_HOST_REENUM_2026-11-27.md); first live run pending.

Steps, each once, no retries: ping + not recording + USBFIX in RAM -> stop fpshd -> usb_reenum
--once -> wait for EP83 Bulk/1024 in lsdesc -> release ptpcamerad, start fpshd, ping.
On any failure it stops and prints the last step; it never loops.
"""
import pathlib, re, subprocess, sys, time

HERE = pathlib.Path(__file__).resolve().parent
SHELL = HERE.parents[2] / 'fpSup' / 'fp_usb_shell'
sys.path.insert(0, str(SHELL))
from putfile import mem_get                      # noqa: E402
from daemon_restart_log import note, fpshd_pids, release_ptp   # noqa: E402

USBFIX_AT, USBFIX_WORD = 0xC0032808, 0xE3A03B01
REC_FLAG = 0xC30338D0                            # byte; 0 = not recording (AFTAP recording())


def step(msg):
    print(f'{time.strftime("%T")} {msg}', flush=True)


def ping():
    r = subprocess.run([str(SHELL / 'host' / 'fpsh'), 'ping'], cwd=SHELL, capture_output=True, text=True, timeout=10)
    return 'pong' in r.stdout


def ep83():
    r = subprocess.run([str(SHELL / 'lsdesc')], cwd=SHELL, capture_output=True, text=True, timeout=10)
    m = re.search(r'EP 0x83 IN\s+(\w+)\s+wMaxPacketSize=(\d+)', r.stdout)
    return (m.group(1), int(m.group(2))) if m else None


def main():
    if not ping():
        raise SystemExit('stop: no pong before starting')
    now = ep83()
    step(f'EP83 now {now}')
    if now == ('Bulk', 1024):
        step('already Bulk/1024; nothing to do')
        return 0
    fix = mem_get(USBFIX_AT, 1)[0]
    if fix != USBFIX_WORD:
        raise SystemExit(f'stop: USBFIX word is {fix}, not dev shell; re-enumerating would not help')
    rec = mem_get(REC_FLAG & ~3, 1)[0]
    if rec is None or (rec >> (8 * (REC_FLAG & 3))) & 0xFF:
        raise SystemExit(f'stop: recording flag word {rec} (no USB action during recording)')
    old = fpshd_pids()
    subprocess.run(['pkill', '-9', '-f', 'fpshd'], capture_output=True)
    time.sleep(0.5)
    step(f'fpshd stopped (was {old}); calling usb_reenum --once')
    r = subprocess.run([str(HERE / 'usb_reenum'), '--once'], capture_output=True, text=True, timeout=60)
    step(f'usb_reenum rc={r.returncode} {r.stdout.strip()} {r.stderr.strip()}')
    t0 = time.time()
    got = None
    while time.time() - t0 < 20:
        got = ep83()
        if got:
            break
        time.sleep(0.5)
    step(f'EP83 after {time.time() - t0:.1f} s: {got}')
    if not got:
        raise SystemExit('stop: device not back in 20 s (LAST ACTION: usb_reenum --once). Ask Bei; no recovery.')
    for _ in range(20):
        release_ptp('usb_reenum.py')
        d = subprocess.Popen([str(SHELL / 'fpshd')], cwd=SHELL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.3)
        if ping():
            note('usb_reenum.py', 'host-side re-enumeration for EP83 bulk', old, d.pid)
            step(f'pong; fpshd pid {d.pid}')
            return 0 if got == ('Bulk', 1024) else 1
        d.kill()
        time.sleep(0.2)
    raise SystemExit('stop: device back but no pong after 20 daemon starts')


if __name__ == '__main__':
    sys.exit(main())
