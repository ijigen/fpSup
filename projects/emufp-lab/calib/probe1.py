"""Calibration C1: run QS-Share 0.0.15probe1 (the camera's 2026-11-28 engine probe, the same BIN) in EmuFP, walk the
QS tiles, read the probe ring from emulator memory and decode it with the camera run's own decoder
(qs-probe-engine/validation/20261128-probe1/source/probe_ring.py).  Compare with that run's ring-step2.txt.
    python3 calib/probe1.py [KEY ...]        (default walk: 7 x RIGHT, DOWN, 3 x LEFT ...)
The block is found by the struct magic at block + state_off ("QRUN"), trying the loader's first sup slot of this
card (C4F94000, LOAD.LOG of cards/v019) first, then scanning 0xC4F00000..0xC5400000 in 0x40 steps."""
import json
import pathlib
import sys

LAB = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
import emu  # noqa: E402

SRC = LAB.parent / 'qs-probe-engine/validation/20261128-probe1'
sys.path.insert(0, str(SRC / 'source'))
import probe_ring as PR  # noqa: E402

STATE_OFF = json.loads((SRC / 'build/build-0.0.15probe1.json').read_text())['state_off']


def find_block(e):
    for b in [0xC4F94000] + list(range(0xC4F00000, 0xC5400000, 0x40)):
        try:
            if e.word(b + STATE_OFF) == PR.ST_MAGIC and e.word(b + STATE_OFF + PR.PROBE_OFF) == PR.PROBE_MAGIC:
                return b
        except Exception:  # noqa: BLE001
            pass
    raise SystemExit('probe block not found')


def read_ring(e):
    b = find_block(e)
    S = b + STATE_OFF
    return b, PR.decode(e.words(S + PR.PROBE_OFF, 4 + 4 * PR.N))


if __name__ == '__main__':
    e = emu.Emu.boot(LAB / 'cards/probe1', label='probe1')
    e.keys('QS')
    for k in sys.argv[1:] or ['RIGHT'] * 7 + ['DOWN', 'LEFT', 'LEFT', 'LEFT', 'UP', 'RIGHT', 'RIGHT']:
        e.key(k)
    b, text = read_ring(e)
    out = LAB / 'calib/probe1-emu-ring.txt'
    out.write_text(f'block {b:#x}\n' + text + '\n')
    print(text)
