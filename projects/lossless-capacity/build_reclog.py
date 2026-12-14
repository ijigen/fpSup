#!/usr/bin/env python3
"""Build a diagnostic-only Loader v4 module; never write camera media."""
import argparse
import hashlib
import json
from pathlib import Path
import build_space as S

NAME = 'RecLog_v0.1.0test.BIN'


def build():
    image = S.IMAGE.read_bytes()
    if hashlib.sha256(image).hexdigest() != S.IMAGE_HASH:
        raise ValueError('verified fp 5.02 MAIN required')
    body = S.armasm.assemble(S.HERE / 'reclog.S')
    data = S.B.make_sup(body, 48, 'RLOG', min_svc=5,
                        flags=S.B.SL_F_CACHED_OK, name='Recording Log')
    facts = dict(file=NAME, bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
                 entry_off=48, firmware_sha256=S.IMAGE_HASH,
                 native_log_on='0xc04073c8', native_config_copy='0xc06b05d8',
                 hooks=[], new_tasks=0, autorun_changed=False,
                 camera_tested=False, written_to_card=False,
                 status='DIAGNOSTIC ONLY - CAMERA VALIDATION PENDING',
                 sources={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in (S.HERE / 'reclog.S', Path(__file__),
                                    S.HERE / 'build_space.py')})
    return data, facts


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    if a.out.exists() and any(a.out.iterdir()):
        ap.error('output must be a new or empty local directory')
    if '/Volumes/' in str(a.out.resolve()):
        ap.error('this builder does not write camera media')
    data, facts = build()
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / NAME).write_bytes(data)
    (a.out / 'build.json').write_text(json.dumps(facts, indent=2) + '\n')
    print(json.dumps(facts, indent=2))


if __name__ == '__main__':
    main()
