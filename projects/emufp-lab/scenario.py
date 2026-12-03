#!/usr/bin/env python3
"""Run a scenario in EmuFP and compare it with its accepted baseline.  Offline.

    python3 scenario.py scenarios/qs_walk.json [--card cards/v019] [--accept] [--keep]

A scenario (JSON):
  {"card": "cards/v019", "mode": "CINE", "env": {"EMUFP_SAVE_AREA_IMAGE": "private/camera-savearea-20261130.bin"},
   "steps": [{"key": "QS"}, {"keys": ["RIGHT", "RIGHT"]},
             {"expect": {"screen": "QS_CINE", "QS_QSMode": 49}},     # exact screen name / app variable values
             {"shot": "dc"}]}                                          # screenshot, compared with the baseline
Output: runs/<scenario>-<time>/ with every shot, report.md and result.json.  A shot passes when it is
pixel-identical to baselines/<scenario>/<name>.png; otherwise the number of differing pixels and a diff image
(red = changed) are written.  --accept copies this run's shots into the baseline (only after looking at them).
A failed `expect` or shot does not stop the run: every step is reported."""
import argparse
import datetime
import json
import time
import pathlib
import shutil
import sys

LAB = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(LAB))
import emu  # noqa: E402


def diff(a, b, out):
    from PIL import Image, ImageChops
    A, B = Image.open(a).convert('RGB'), Image.open(b).convert('RGB')
    if A.size != B.size:
        return -1
    d = ImageChops.difference(A, B).convert('L').point(lambda v: 255 if v else 0)
    n = sum(1 for v in d.getdata() if v)
    if n:
        red = Image.new('RGB', A.size, (255, 0, 0))
        Image.composite(red, A.point(lambda v: v // 3), d).save(out)
    return n


def run(path, card=None, accept=False, keep=False):
    sc = json.loads(pathlib.Path(path).read_text())
    name = pathlib.Path(path).stem
    out = LAB / 'runs' / f'{name}-{datetime.datetime.now():%Y%m%d-%H%M%S}'
    out.mkdir(parents=True)
    base = LAB / 'baselines' / name
    card = LAB / (card or sc['card'])
    # 2026-12-01: "env" -- boot environment, values that name a file are relative to this folder (Bei's settings area)
    env = {k: str((LAB / v).resolve()) if (LAB / v).exists() else v for k, v in sc.get('env', {}).items()}
    e = emu.Emu.boot(card, label=f'sc-{name}', mode=sc.get('mode', 'CINE'), env=env or None)
    rows, ok = [], True
    try:
        for i, st in enumerate(sc['steps']):
            if 'sleep' in st:
                # 2026-12-03: "sleep" -- seconds; a key right after boot is sometimes lost (runs/lut019/flake.log)
                time.sleep(float(st['sleep']))
                rows.append((i, 'sleep', str(st['sleep']), ''))
            elif 'key' in st:
                # 2026-12-01: "change_wait" -- the first QS open after boot can take longer than the 4 s default
                # 2026-12-03: "hold_ms" -- a 120 ms press sometimes moved a popup cursor several rows (runs/lut019)
                e.key(st['key'], hold_ms=int(st.get('hold_ms', 120)), change_wait=float(st.get('change_wait', 4.0)))
                rows.append((i, 'key', st['key'], ''))
            elif 'keys' in st:
                e.keys(*st['keys'])
                rows.append((i, 'keys', ' '.join(st['keys']), ''))
            elif 'expect' in st:
                # 2026-12-01: "within" -- seconds to keep polling (first QS press after boot can draw late: QSMode 20 shot)
                t_end = time.monotonic() + float(st.get('within', 0))
                while True:
                    got = {k: e.screen() if k == 'screen' else e.var(k) for k in st['expect']}
                    bad = {k: (st['expect'][k], got[k]) for k in got if got[k] != st['expect'][k]}
                    if not bad or time.monotonic() >= t_end:
                        break
                    time.sleep(0.2)
                ok &= not bad
                rows.append((i, 'expect', json.dumps(st['expect'], ensure_ascii=False),
                             'OK' if not bad else 'FAIL ' + json.dumps(bad, ensure_ascii=False)))
            elif 'shot' in st:
                p = e.shot(out / f'{st["shot"]}.png')
                b = base / p.name
                if accept or not b.exists():
                    res = 'NEW (no baseline)' if not accept else 'accepted'
                    if accept:
                        base.mkdir(parents=True, exist_ok=True)
                        shutil.copy(p, b)
                    else:
                        ok = False
                else:
                    n = diff(p, b, out / f'{st["shot"]}.diff.png')
                    res = 'same' if n == 0 else f'DIFF {n} px'
                    ok &= n == 0
                rows.append((i, 'shot', st['shot'], res))
    finally:
        if not keep:
            e.stop()
    lines = [f'# {name}  {"PASS" if ok else "FAIL"}', f'card {card}', '', '| # | step | arg | result |', '|---|---|---|---|']
    lines += [f'| {i} | {k} | {a} | {r} |' for i, k, a, r in rows]
    (out / 'report.md').write_text('\n'.join(lines) + '\n')
    (out / 'result.json').write_text(json.dumps({'ok': ok, 'rows': rows}, ensure_ascii=False, indent=1))
    print('\n'.join(lines))
    print(out)
    return ok


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('scenario')
    ap.add_argument('--card')
    ap.add_argument('--accept', action='store_true')
    ap.add_argument('--keep', action='store_true')
    a = ap.parse_args()
    sys.exit(0 if run(a.scenario, a.card, a.accept, a.keep) else 1)
