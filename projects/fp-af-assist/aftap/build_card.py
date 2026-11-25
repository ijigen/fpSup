#!/usr/bin/env python3
"""What to add to the camera's current card for AFTAP (offline; writes nothing to a card).

    python3 -B build_card.py OUT_DIR [--level count]     # OUT_DIR must be new or empty

The card is the one in use (Sensor Lab 0.0.16test + QS-Share 0.0.7test and the
rest, last listing projects/qs-container/validation/20261126-v007test/LOAD-now.LOG)
plus two files, and nothing else changes (AutoRun.txt and LOADER.BIN stay):

    OUT_DIR/fpSup/AFTAP_v<ver>.BIN       this sup (build.py)
    OUT_DIR/fpSup/USB-Shell_v3.4.0.BIN   the dev shell: EP83 bulk for the push engine,
                                         built as projects/isp-lab/cards/build_devshell.py does
    OUT_DIR/MANIFEST.json                sha256s, what must already be on the card, the BIN count

The dev shell has the release shell's file name (pre-existing in isp-lab, not
changed here): which one the card holds is known only by its sha256.
"""
import argparse, hashlib, json, pathlib, re, struct, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import build as AB                                               # noqa: E402  (sets the loader-v4 paths)
sys.path.insert(0, str(ROOT / 'projects' / 'isp-lab' / 'cards'))
import build_devshell as DS                                      # noqa: E402
import build_v4 as B, names_v4, patches                          # noqa: E402

LISTING = ROOT / 'projects/qs-container/validation/20261126-v007test/LOAD-now.LOG'
EXPECTED = {   # on the card already: the builds recorded for these versions (not read back from the card)
    'SensorLab-IMX410_v0.0.16test.BIN': ROOT / 'projects/sensorlab-imx410/validation/20261124-lv-fps/card0016/fpSup/SensorLab-IMX410_v0.0.16test.BIN',
    'QS-Share_v0.0.7test.BIN': ROOT / 'projects/qs-container/validation/20261126-v007test/build/fpSup/QS-Share_v0.0.7test.BIN',
}
BIN_LIMIT = 32                                                   # loader v4 (memory loader-v4-32-file-limit)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def dev_shell():
    """build_devshell.main()'s dev build, without writing into isp-lab/cards."""
    img = AB.IMAGE.read_bytes()
    for a, old in DS.USBFIX_OLD.items():
        if struct.unpack_from('<I', img, a - 0xC0000000)[0] != old:
            raise SystemExit(f'{a:#x}: not the fp 5.02 image')
    saved = patches.PUSH
    patches.PUSH = saved + DS.USBFIX
    try:
        return B.from_v3(B.V3.shell_sup(ep_patches=True, burst15=True), name=names_v4.display('SHEL'), flags=0)
    finally:
        patches.PUSH = saved


def rel(p):
    p = pathlib.Path(p).resolve()
    return str(p.relative_to(ROOT)) if ROOT in p.parents else str(p)


def card_bins(listing):
    """BIN names the loader listed (LOADED / DISABLED / ... lines with a file name)."""
    names = []
    for line in listing.read_text(errors='replace').splitlines():
        m = re.match(r'^[0-9A-F]{2} [0-9A-F]{8} [0-9A-F]{8} (\S+\.BIN)\s*$', line.strip())
        if m and m.group(1) not in names:
            names.append(m.group(1))
    return names


def build(out, level='count'):
    out = pathlib.Path(out)
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f'{out}: not empty')
    sup, info = AB.build(level=level)
    shell = dev_shell()
    shell_name = names_v4.file_name('SHEL')
    ref = json.loads((ROOT / 'projects/isp-lab/cards/devshell.json').read_text())
    on_card = card_bins(LISTING)
    old_aftap = [n for n in on_card if n.startswith('AFTAP_')]
    after = [n for n in on_card if n not in old_aftap] + [info['file']] * (info['file'] not in on_card)
    n_bins = len(after)
    if n_bins > BIN_LIMIT:
        raise SystemExit(f'{n_bins} BINs > {BIN_LIMIT}')
    missing = [n for n in EXPECTED if n not in on_card]
    if missing:
        raise SystemExit(f'not in the last card listing: {missing}')
    (out / 'fpSup').mkdir(parents=True)
    (out / 'fpSup' / info['file']).write_bytes(sup)
    (out / 'fpSup' / shell_name).write_bytes(shell)
    man = {
        'add': {f'fpSup/{info["file"]}': {'bytes': len(sup), 'sha256': sha(sup), 'level_at_boot': level,
                                           'state_at': info['state_at'], 'state': info['state']},
                f'fpSup/{shell_name}': {'bytes': len(shell), 'sha256': sha(shell), 'what': 'dev shell (EP83 bulk)',
                                        'same_as_isp_lab_devshell_json': sha(shell) == ref['sha256'],
                                        'release_sha256': ref['release_sha256']}},
        'delete_first': [f'fpSup/{n}' for n in old_aftap],
        'unchanged': ['AutoRun.txt', 'fpSup/LOADER.BIN', 'every other fpSup/*.BIN'],
        'expected_on_card': {n: {'sha256_of_recorded_build': sha(p.read_bytes()), 'source': rel(p)}
                             for n, p in EXPECTED.items()},
        'card_listing': rel(LISTING), 'bins_after': n_bins, 'bin_limit': BIN_LIMIT,
        'not_checked': ['the card itself (nothing read from it)', 'which USB-Shell build the card holds',
                        'whether the listed Sensor Lab / QS-Share builds are the ones on the card'],
    }
    (out / 'MANIFEST.json').write_text(json.dumps(man, indent=1))
    return man


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('out', type=pathlib.Path)
    ap.add_argument('--level', choices=AB.LEVELS, default='count')
    a = ap.parse_args()
    man = build(a.out, a.level)
    for k, v in man['add'].items():
        print(f'{k}  {v["bytes"]} B  {v["sha256"][:16]}')
    print(f'BINs after: {man["bins_after"]} / {man["bin_limit"]}')


if __name__ == '__main__':
    main()
