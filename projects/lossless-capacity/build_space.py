#!/usr/bin/env python3
"""Build experimental Loader v4 companion locally; never writes a card."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / 'fpSup/loader-v4'), str(ROOT / 'fpSup/fp_usb_shell'),
               str(ROOT / 'research/ui/tools/arm_text')]
import build_v4 as B
import armasm
import elf_text

NAME = 'SpaceFix_v0.1.1test.BIN'
IMAGE = HERE / 'private/firmware/MAIN_c0000000.bin'
IMAGE_HASH = 'aaa5208a028d9c4aebb9cc8614add723d456e96b2a95914f433079954320e622'
SITES = {0xc0378ae8: 0xeb00af7e, 0xc03a5490: 0xeb0bd652, 0xc0374a38: 0xeb00bf08}


def build():
    image = IMAGE.read_bytes()
    if hashlib.sha256(image).hexdigest() != IMAGE_HASH:
        raise ValueError('verified fp 5.02 MAIN required')
    for at, word in SITES.items():
        assert struct.unpack_from('<I', image, at - 0xc0000000)[0] == word
    state_off = 0x1000
    with tempfile.TemporaryDirectory(prefix='fpsup-space-') as tmp:
        obj = Path(tmp) / 'space.o'
        for _ in range(4):
            subprocess.run(['clang', *B.CFLAGS, '-I', str(ROOT / 'fpSup/loader-v4'),
                            f'-DSTATE_OFF={state_off}', '-c', str(HERE / 'space.c'),
                            '-o', str(obj)], check=True, capture_output=True, text=True)
            c = elf_text.load_text(obj)
            sym = armasm.symbols(HERE / 'space.S', ['OFF_ENTRY=1'])
            off = c.functions['space_entry']  # entry shim adds c_base itself
            stub = armasm.assemble(HERE / 'space.S', [f'OFF_ENTRY={off}'])
            assert len(stub) == sym['c_base']
            need = (48 + len(stub) + len(c.code) + 32 + 4095) & ~4095
            if need <= state_off:
                break
            state_off = need
        else:
            raise ValueError('layout did not settle')
    data = B.make_sup(stub + c.code, 48, 'LSPC', min_svc=5,
                      block_size=state_off + 4096, flags=B.SL_F_CACHED_OK,
                      name='Lossless Space')
    assert len(data) <= state_off
    facts = {'file': NAME, 'sha256': hashlib.sha256(data).hexdigest(),
             'bytes': len(data), 'state_off': state_off,
             'bridge_off': 48 + sym['bridge'],
             'symbols': {k: 48 + v for k, v in sym.items() if not k.startswith('$')},
             'functions': {k: 48 + len(stub) + v for k, v in c.functions.items()},
             'firmware_sha256': IMAGE_HASH,
             'sources': {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                         for p in (HERE / 'space.c', HERE / 'space.S', HERE / 'capacity.h', Path(__file__))},
             'camera_tested': False, 'written_to_card': False,
             'status': 'EXPERIMENTAL — CAMERA VALIDATION PENDING'}
    return data, facts


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    if args.out.exists() and any(args.out.iterdir()):
        ap.error('output must be a new or empty local directory')
    if '/Volumes/' in str(args.out.resolve()):
        ap.error('this builder does not write camera media')
    data, facts = build()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / NAME).write_bytes(data)
    (args.out / 'build.json').write_text(json.dumps(facts, indent=2) + '\n')
    print(json.dumps({k: facts[k] for k in ('file', 'bytes', 'sha256', 'status')}))


if __name__ == '__main__':
    main()
