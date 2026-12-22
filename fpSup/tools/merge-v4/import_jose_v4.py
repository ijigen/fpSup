#!/usr/bin/env python3
"""Take Jose Hurtado's own Loader v4 files of Desqueeze and Tap to Zoom into a snapshot.

    python3 -B tools/merge-v4/import_jose_v4.py --from DIR --out tools/merge-v4/inputs/v4-YYYYMMDD-jose

Until 2026-12-23 the page offered what loader-v4/ports_jose.py makes of his Loader v3
releases (Desqueeze 0.1.4test -> 0.1.5, Tap to Zoom 0.1.0test -> 0.1.1).  His later
versions he moves to Loader v4 himself, with his copy of ports_jose.py, and offers on
his own composer (https://www.elcacharrista.com/media/hackeando-la-sigma-fp-con-ia/composer-v4);
his v3 files of those versions are not here, so nothing can be rebuilt.  This takes his
v4 files as they are (Bei 2026-11-05: an outside author's sup is the author's; we show
and label it, we do not review its code or test it on the camera).

DIR holds the files named in FILES, taken out of his page's catalogue.  Only these exact
bytes are accepted (sha256 below, read from his page 2026-12-23); the header is checked
as build_catalogue_v4 checks every sup.  names_v4.py keeps the versions our own builder
makes (0.1.5 / 0.1.1): the snapshot's manifest carries his.  Refuses to overwrite.
"""
import argparse, datetime, hashlib, json, pathlib, struct, sys

HERE = pathlib.Path(__file__).resolve().parent
FPSUP = HERE.parent.parent
sys.path.insert(0, str(FPSUP / 'loader-v4'))
import build_v4 as B4                                    # noqa: E402
import names_v4 as N                                     # noqa: E402

SOURCE = 'https://www.elcacharrista.com/media/hackeando-la-sigma-fp-con-ia/composer-v4'
# product id -> (sup_id, his version, his file, sha256, his date on his page)
FILES = {
    'desqueeze': ('DSQZ', '0.2.1', 'Desqueeze_v0.2.1.BIN',
                  '3fb0ea52073548244e8fbc099c4c7c81ae0d3d3ddb3cba319b9a057b75f7f891', '2026-11-20'),
    'tap-to-zoom': ('TAPZ', '0.2.0', 'TapToZoom_v0.2.0.BIN',
                    'b35823258011b721a019399ec39f606daf79be12774ac726fc002f760b2790ce', '2026-11-06'),
}
VALIDATION = ("Jose Hurtado's own Loader v4 files, taken from his composer page as they are (read 2026-12-23). "
              "His notes: Desqueeze 0.2.1 tested on his camera as the Loader v3 file 2026-11-20, Tap to Zoom 0.2.0 as the "
              "Loader v3 file 2026-11-06, the v4 files not yet at that time; a user reported on Discord 2026-12-22 that "
              "this Desqueeze fixes the glitched preview he had with 0.1.5. Checked here: sha256 against his page, the "
              "FSB4 header. Not checked here: his code, his v3 files (not available), anything on Bei's camera.")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def check_sup(name, b, sid):
    magic, hlen, flen, block, entry, got, _version, service = struct.unpack_from('<8I', b)
    if (magic != B4.SL4_MAGIC or hlen != B4.SL4_HEADER_LEN or flen != len(b) or block < flen or
            not hlen <= (entry & ~1) < flen or got.to_bytes(4, 'little') != sid.encode() or
            service > B4.SL4_LOADER_SVC):
        raise SystemExit(f'{name}: not a Loader v4 sup of {sid}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--from', dest='src', type=pathlib.Path, required=True)
    ap.add_argument('--out', type=pathlib.Path, required=True)
    a = ap.parse_args()
    out = a.out.resolve()
    if out.exists():
        raise SystemExit(f'{out} exists: a snapshot is never overwritten')
    files, products, got = {}, {}, {}
    for pid, (sid, version, name, want, _date) in FILES.items():
        b = (a.src / name).read_bytes()
        if not sha(b).startswith(want):
            raise SystemExit(f'{name}: sha256 {sha(b)[:16]} is not the file read from his page ({want[:16]})')
        check_sup(name, b, sid)
        if name != f'{N.SUPS[sid][1]}_v{version}.BIN':
            raise SystemExit(f'{name}: not names_v4\'s file name of {sid} at {version}')
        got[name] = b
        files[name] = dict(size=len(b), sha256=sha(b))
        products[pid] = dict(file=name, version=version, name=N.display(sid), release=f'fpsup-{pid}-v{version}',
                             build_label=dict(en=f"Jose Hurtado's own Loader v4 file ({version})",
                                              zh=f'Jose Hurtado 自己的 Loader v4 檔({version})'))
    out.mkdir(parents=True)
    for name, b in got.items():
        (out / name).write_bytes(b)
    meta = dict(date=f'{datetime.date.today():%Y-%m-%d}', source=SOURCE,
                source_sha256={'fpSup/tools/merge-v4/import_jose_v4.py': sha(pathlib.Path(__file__).read_bytes())},
                files=files, products=products, loader='v4', validation=VALIDATION)
    (out / 'manifest.json').write_text(json.dumps(meta, indent=1, ensure_ascii=False) + '\n')
    for name, f in files.items():
        print(f'{name:28s} {f["size"]:8,d} B  {f["sha256"][:12]}')


if __name__ == '__main__':
    main()
