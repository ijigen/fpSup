#!/usr/bin/env python3
"""Build the QS container sup "QS-Share" (loader v4, sup_id QSCT): fpSup/QS-Share_v<ver>.BIN (names_v4).

    python3 -B build_qsct.py --out out          # + out/build.json (offsets, sha256)
    # Optional: --settings-from old.BIN preserves its validated settings record in the new build.

Everything the container needs to know about the firmware's editor is worked
out here from the image (editor_data.py) and carried in the BIN's config; the
camera code only applies it.  No device I/O.

Environment (mutation checks only): QSCT_SRC = another qsct.c;
QSCT_MUTATE = 'nodigits' / 'noend' / 'norange' (drop that edit kind from the
list) or 'stepflag' (keep the twin keys' interpolation flag); QSCT_QS_MUTATE =
one of qs_page_data.MUTATIONS (the QS page table built without that edit).
"""
import argparse
import hashlib
import json
import os
import pathlib
import struct
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FPSUP = ROOT / 'fpSup'
sys.path[:0] = [str(HERE), str(HERE / 'icons'), str(FPSUP / 'loader-v4'), str(FPSUP / 'uishare')]
import build_v4 as B                       # noqa: E402
import names_v4 as N                       # noqa: E402  (display name, file base, version)
from ui import fpui, options as O          # noqa: E402
import editor_data as E                    # noqa: E402
import qs_page_data as QP                  # noqa: E402
import editor_title as ET                  # noqa: E402

SUP_ID = 'QSCT'
# 2026-11-07 (Bei): 'QS-Share' 0.0.1test = the QS Container v0.3.8 content renamed (names_v4.py); the sup_id
# stays QSCT (clients find it by it, the settings are keyed on it).  The card file's version is what the loader
# compares (sloader4.c cand_cmp); the header's version word is informational only (sups_list), so it stays a
# plain build number (v0.3.8's int('038')), not derived from the version string.
# qsprobe P9 (TEST ONLY, never a release): 0.0.19test + probe P9 of projects/qs-container/notes/GUI_ENGINE_RULES.md
# ("does an on-visible event fire again when its object becomes visible again?").  Its own version string; names_v4 is
# not edited (N.SUPS is patched in this process only).
PROBE_VERSION = __import__('os').environ.get('QSPROBE_VERSION', '0.0.19probe3')
N.SUPS = dict(N.SUPS)
N.SUPS[SUP_ID] = N.SUPS[SUP_ID][:2] + (PROBE_VERSION,)
VERSION = N.version(SUP_ID)
NAME = N.display(SUP_ID)
HEADER_VERSION = 38
SOURCE = HERE / 'qsct.c'
CFG_MAGIC = 0x30435351                     # "QSC0"
CFG_WORDS = 109                            # v0.3.7: + go_file_off, go_file_len, go_text_off, go_page_off; v0.3.8: + dial_off
STATE_RESERVE = 73728                      # sizeof(struct st) is checked by the entry (probe: + the ring)
DMA_BYTES = 0x800 + 0x600                  # qsct.c FO_BYTES + buffers
REC_WORDS = 2 + 5 * 16 + 1
SETTINGS_CFG_VERSION = 4
SETTINGS_REC_MAGIC = 0x31435351             # "QSC1" (<= 0.0.7test: 16 x {key, placeholder}; converted on load)
SETTINGS_REC_VERSION = 1
# 0.0.8test: "QSC2" (qsct.c REC2_*): the CINE 8-slot table, 8 x {key[4], id} + FNV, in the same room (REC_WORDS)
SETTINGS_REC2_MAGIC = 0x32435351
SETTINGS_REC2_VERSION = 2
REC2_WORDS = 2 + 5 * 8 + 1
ICON_NAME = 28
IMG_OWN = 0x80000000                       # 0.0.14test: an image of our own pack (qsct.c qc_img)
QP_NAME = 12                               # qsct.c NAME_BYTES
# FUN_c04b4688's defaults (internal ids): STILL's eight, then CINE's
DEFAULTS = [9, 10, 11, 19, 20, 22, 24, 30, 21, 25, 40, 2, 3, 9, 27, 19]


# The stock bold glyph images (research/ui/tools/nbr_stock.py list font_menu_LB; rendered and read
# 2026-10-29): index = ASCII code, 128 = U+00D7.  LB = the stock QS values' size, SB = the small lines.
def _glyphs(prefix, letters, kigou, extra=()):
    g = {ord(str(d)): f'{prefix}_{d}' for d in range(10)}
    if letters:
        g.update({ord(c): f'{prefix}_id_{c}' for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'})
    g.update({ord(c) if c != 'x' else 128: f'{prefix}_kigou_{n}' for c, n in kigou})
    g.update({ord(c): f'{prefix}_{n}' for c, n in extra})
    return g


SMALL_UNITS = {1: 'tex_length_3', 2: 'tex_length_2', 3: 'tex_length_1', 4: 'tex_time_3', 5: 'tex_time_4',
               6: 'tex_time_1', 7: 'tex_fileSize_3', 8: 'tex_fileSize_2', 9: 'tex_fileSize_1', 10: 'tex_time_2',
               11: 'kigou_11', 12: 'kigou_08'}
SMALL_GLYPHS = _glyphs('font_S', True, [('.', '01'), (':', '02'), (';', '03'), ('-', '04'), ('/', '05'), ('+', '07'),
                                        ('x', '09')],
                       [(chr(c), n) for c, n in SMALL_UNITS.items()])
GLYPHS = [_glyphs('font_menu_LB', True, [('.', '01'), (':', '02'), (';', '03'), ('-', '04'), ('/', '05'),
                                          ('+', '07'), ('x', '09'), ('#', '16'), ('%', '17')]),
          # 0.0.8test step 3: the small line (qsct.c FONT_SMALL) in font_S -- A-Z (font_S_id_*), the kigou read from
          # notes/glyphs/unit_symbol_glyphs.png, and qsct.c qc_norm's pseudo characters 1..12 for the unit images
          # (1 mm, 2 cm, 3 m, 4 s, 5 min, 6 h, 7 MB, 8 GB, 9 TB, 10 the minute m of 'ms', 11 degree, 12 plus-minus).
          # No '%' / '#' in font_S: they stay plain text.  (v0.2.1..0.0.7test: font_menu_SB, unused since live 3.)
          SMALL_GLYPHS]

LOCK_ICONS = ['menu_select_unlock', 'menu_select_lock']    # qsc.h QSC_LOCK_OPEN, QSC_LOCK_SHUT
ARROWS = ['menu_arrow_M_left', 'menu_arrow_M_right']       # the stock footer spinner's (colour temperature)


class BuildError(RuntimeError):
    pass


def glyph_widths():
    """N_GLYPH bytes: the width (px, the XCI header) of each LB glyph image, 0 = none (qsct.c qc_value_width)"""
    sys.path.insert(0, str(ROOT / 'research' / 'ui' / 'tools'))
    import nbr_stock as N
    nbr = N.StockNbr((ROOT / 'out' / 'seg0_c0000000.bin').read_bytes())
    by = {e.path.rsplit('/', 1)[-1]: e for e in nbr.entries}
    out = bytearray(129)
    for c, name in GLYPHS[0].items():
        e = by.get(name + '.xci')
        if e is None:
            raise BuildError('no glyph image ' + name)
        out[c] = struct.unpack_from('<H', nbr._bytes(e.data_address, 12), 8)[0]
    return bytes(out)


def file_name():
    return N.file_name(SUP_ID)


def compile_code(src):
    with tempfile.TemporaryDirectory(prefix='qsct-') as t:
        return B.compile_unit(pathlib.Path(t), pathlib.Path(src), 'sup_entry', ['-I', str(HERE)])


def edits_for(page, mutate):
    edits = E.page_edits(page)
    drop = {'nodigits': E.K_DIGIT, 'noend': E.K_SET_END, 'norange': E.K_ADDF_N}.get(mutate)
    if drop:
        edits = [e for e in edits if e[1] != drop]
    if mutate == 'stepflag':
        edits = [e for e in edits if e[1] != E.K_SETFLAG]
    return edits


def settings_record(source):
    """Validate a complete saved BIN and return its unchanged settings record.

    This only checks the file/record envelope and FNV integrity. The compiled
    client's record loader remains responsible for field semantics. A blank
    default record is deliberately refused when migration is requested.
    """
    path = pathlib.Path(source).resolve()
    data = path.read_bytes()
    hdr = B.SL4_HEADER_LEN
    if len(data) < hdr + 4 * CFG_WORDS:
        raise BuildError('settings source is too short for header/config')
    h = struct.unpack_from('<12I', data)
    magic, hlen, flen, block, entry, sid = h[:6]
    if magic != 0x34425346 or hlen != hdr or flen != len(data):
        raise BuildError('settings source has an invalid v4 file header/length')
    if sid != int.from_bytes(SUP_ID.encode('ascii'), 'little'):
        raise BuildError('settings source sup_id does not match ' + SUP_ID)
    if block < flen or not hdr <= (entry & ~1) < flen:
        raise BuildError('settings source has an invalid block/entry range')
    cfg_magic, cfg_version, state, dma, off = struct.unpack_from('<5I', data, hdr)
    if cfg_magic != CFG_MAGIC or cfg_version != SETTINGS_CFG_VERSION:
        raise BuildError('settings source config magic/version is unsupported')
    if state < flen or dma < state or h[9] != dma or dma + h[10] > block:
        raise BuildError('settings source has an invalid state/DMA range')
    size = 4 * REC_WORDS
    if off & 3 or off < hdr + 4 * CFG_WORDS or off + size > flen:
        raise BuildError('settings source record range is invalid')
    record = data[off:off + size]
    words = struct.unpack(f'<{REC_WORDS}I', record)
    if words[:2] == (SETTINGS_REC_MAGIC, SETTINGS_REC_VERSION):
        n_sum = REC_WORDS - 1
    elif words[:2] == (SETTINGS_REC2_MAGIC, SETTINGS_REC2_VERSION):
        n_sum = REC2_WORDS - 1
    else:
        raise BuildError('settings source record magic/version is unsupported or blank')
    checksum = 2166136261
    for byte in record[:4 * n_sum]:
        checksum = ((checksum ^ byte) * 16777619) & 0xFFFFFFFF
    if checksum != words[n_sum]:
        raise BuildError('settings source record FNV checksum mismatch')
    manifest = dict(source_file=str(path), source_bytes=len(data),
                    source_sha256=hashlib.sha256(data).hexdigest(), source_sup_id=SUP_ID,
                    source_file_version=h[6], source_cfg_version=cfg_version,
                    source_rec_off=off, record_bytes=size, record_words=REC_WORDS,
                    record_magic=f'{words[0]:08x}', record_version=words[1],
                    record_fnv1a32=f'{checksum:08x}',
                    record_sha256=hashlib.sha256(record).hexdigest())
    return record, manifest


def build(*, src=None, mutate=None, name=None, sup_id=SUP_ID, settings_from=None):
    record, settings = settings_record(settings_from) if settings_from is not None else (bytes(4 * REC_WORDS), None)
    if settings is not None and sup_id != SUP_ID:
        raise BuildError("settings migration requires the canonical sup_id")
    src = src or os.environ.get('QSCT_SRC') or SOURCE
    mutate = os.environ.get('QSCT_MUTATE', '') if mutate is None else mutate
    text = compile_code(src)
    hdr = B.SL4_HEADER_LEN
    body = bytearray(4 * CFG_WORDS) + text.code
    entry = hdr + 4 * CFG_WORDS + text.functions['sup_entry']

    def place(data, align=4):
        body.extend(bytes(-(hdr + len(body)) % align))
        at = hdr + len(body)
        body.extend(data)
        return at

    icons = E.icon_table()
    # 0.0.14test (Bei 2026-11-26: private icons for the text-title functions): QS-Share's own title images
    # (icons/build_icons.py, the stock title style) in an NBR image pack, the go FT4S file's image pack (fpui_install
    # loads it into the GUI app, as the fpSup page's logo).  A client picks one by its icon name.  Its image word is
    # IMG_OWN | the block offset of its name in this table (qsct.c qc_img: that name's private string id; the table is
    # borrowed at entry); its look is a stock title's (150 wide at x 53 like FORMAT, 86 at x 85 like FPS).
    # 0.0.15test (Bei after SS3684): the icon name is the CSV IMAGE, which the editor's list strip draws -- an 86x74
    # list image of ours (stock: menu_audio in the list, menu_audio_qs in the tile); the tile image's name goes in the
    # same name field after the icon name's NUL (icon_find compares up to the NUL) and the image word points at it.
    import build_icons as BI
    own = {n: g for n, _t, g in BI.FUNCS}
    names = sorted(set(icons) | set(own))
    body.extend(bytes(-(hdr + len(body)) % 4))
    table_at = hdr + len(body)
    f32le = lambda v: struct.unpack('<I', struct.pack('<f', v))[0]
    field = {}
    for i, n in enumerate(names):
        field[n] = n.encode() + b'\0'
        if n in own:
            if n in icons:
                raise BuildError('an own image named as a stock one: ' + n)
            g = own[n] if mutate != 'ownlistintile' else n
            at = table_at + i * (ICON_NAME + 16)
            if g != n:
                at += len(field[n])
                field[n] += g.encode() + b'\0'
            w = BI.WIDTH[g]
            icons[n] = (IMG_OWN | at, f32le(w), f32le(w), f32le((256 - w) // 2))
    if E.DEFAULT_ICON not in icons:
        raise BuildError('the default icon has no look')
    for n in names:
        if len(field[n]) > ICON_NAME:
            raise BuildError('icon name too long: ' + n)
    icons_off = place(b''.join(field[n].ljust(ICON_NAME, b'\0') + struct.pack('<4I', *icons[n]) for n in names))
    if icons_off != table_at:
        raise BuildError('the icon table moved')
    page_name, page_name_len, page_entry, page_len, edits_off, n_edits, page_csv, ins_max = ([] for _ in range(8))
    for p in E.PAGES:
        a, off, n = O.resource_set(p)
        ed = edits_for(p, mutate)
        # 0.0.16test (Bei: no added objects): v0.3.6's text title objects (editor_title.py) are no longer built; the
        # build puts them back only as the mutant that proves the editor's added-object test can fail
        if mutate == 'addtitle':
            title = ET.title_edits(p)
            ed = ET.merged(ed, title, place(title[1]))
        page_name.append(place(p.encode() + b'\0'))
        page_name_len.append(len(p))
        page_entry.append(off)
        page_len.append(n)
        edits_off.append(place(E.pack_edits(ed)))
        n_edits.append(len(ed))
        page_csv.append(E.PAGE_CSV[p])
        ins_max.append(10 * sum(1 for e in ed if e[1] == E.K_INS) + sum(e[5] for e in ed if e[1] == ET.K_FRAG))
    blk = fpui.Block()
    O.hook_fv(blk)
    fpui_block = blk.encode()
    fpui_off = place(fpui_block, 8)
    # stage 2: the QS page table, the QS looks, the variable names
    design = QP.Design(mutate=os.environ.get('QSCT_QS_MUTATE') or None)
    qs_blob, qs = QP.table(design)
    qs_off = place(qs_blob)
    looks = [tuple(icons[n]) if n in own else x for n, x in zip(names, QP.qs_icon_looks([x for x in names]))]
    if any(x is None for x in looks):
        raise BuildError('an icon without one QS look')
    looks_off = place(b''.join(struct.pack('<4I', *x) for x in looks))
    names_off = place(b''.join(n.encode().ljust(QP_NAME, b'\0') for n in QP.NAMES))
    blank_off = place(b' \0\0\0')
    if blank_off != names_off + QP_NAME * len(QP.NAMES):
        raise BuildError('the blank text must follow the names')
    # v0.3.7 (API 7 go): the request text right after the blank (one borrowed range: names, blank, request),
    # empty until a go; the target page names; the private machine's FT4S file (fpsup-ui installs it at entry)
    go_text_off = place(bytes(QP.GO_TEXT_BYTES))
    if go_text_off != blank_off + 4:
        raise BuildError('the go text must follow the blank')
    # v0.3.8 (API 8): the two dial guide texts right after the go text (the same borrowed range)
    if any(len(t) >= QP.DIAL_TEXT_BYTES for t in QP.DIAL_TEXTS):
        raise BuildError('a dial guide text does not fit its slot')
    dial_off = place(b''.join(t.encode().ljust(QP.DIAL_TEXT_BYTES, b'\0') for t in QP.DIAL_TEXTS))
    if dial_off != go_text_off + QP.GO_TEXT_BYTES:
        raise BuildError('the dial texts must follow the go text')
    if sorted(QP.GO_TARGETS) != [1] or any(len(n) >= QP.GO_TEXT_BYTES for n in QP.GO_TARGETS.values()):
        raise BuildError('go targets: qsct.c knows QSC_GO_READQR only')
    go_page_off = place(QP.GO_TARGETS[1].encode() + b'\0', 1)
    go_file = QP.go_file(os.environ.get('QSCT_QS_MUTATE') or None,
                         [] if mutate == 'noownpack' else [(n, b) for n, _w, b in BI.images()
                                                           if mutate != 'nolistimage' or n not in BI.WIDTH_LIST])
    go_file_off = place(go_file, 64)
    qs_name_off = place(QP.PAGE.encode() + b'\0')
    # v0.2.1: the bold glyphs (LB: the stock values, SB: the small lines), the markup, the lock icons
    gstr, gtab = {}, []
    for font in GLYPHS:
        for c in range(129):
            glyph = font.get(c)              # not `name`: that is the display name (QSC 0.2.1..0.3.8 had the last glyph's)
            if glyph and glyph not in gstr:
                gstr[glyph] = place(f'<!{glyph},CENTER>'.encode() + b'\0', 1)
            gtab.append(gstr[glyph] if glyph else 0)
    glyph_off = place(struct.pack(f'<{len(gtab)}I', *gtab))
    mk_open = place(b'<!\0', 1)
    mk_close = place(b',CENTER>\0', 1)
    lock_off = [place(f'<!{n},CENTER>'.encode() + b'\0', 1) for n in LOCK_ICONS]
    arrow_off = [place(f'<!{n},CENTER>'.encode() + b'\0', 1) for n in ARROWS]
    gwidth_off = place(glyph_widths(), 1)
    mark_off = place(QP.MARK_TEXT.encode() + b'\0', 1)
    _a, qs_entry, qs_len = O.resource_set(QP.PAGE)
    rec_off = place(record)
    _code, fv_entry, fv_table_word = O.handler()
    display = name or NAME
    probe = B.make_sup(bytes(body), entry, sup_id, min_svc=B.SL4_SVC_VERSION, flags=B.SL_F_CACHED_OK,
                       name=display)
    file_len = len(probe)
    state_off = (file_len + 63) & ~63
    dma_off = (state_off + STATE_RESERVE + 63) & ~63
    block = dma_off + DMA_BYTES
    t_of = [E.t_of(E.UI_BASE + i) for i in range(E.MAX_FUNCS)]
    words = [CFG_MAGIC, 4, state_off, dma_off, rec_off, fpui_off, len(fpui_block), fv_entry, fv_table_word,
             *[a for _n, a, _s in E.CSVS], *[s for _n, _a, s in E.CSVS],
             icons_off, len(names), names.index(E.DEFAULT_ICON),
             *page_name, *page_name_len, *page_entry, *page_len, *edits_off, *n_edits, *page_csv, *ins_max,
             *t_of, *E.digit_offsets(), *DEFAULTS, 1 if QP.MENU_BACK else 0,
             qs_off, qs['n_targets'], qs['ops_off'], qs['patches_off'], qs['frags_off'], qs['out_total'],
             qs_entry, qs_len, qs_name_off, len(QP.PAGE), names_off, blank_off,
             E.POOL + QP.pstr('QS_QSMode'), looks_off,
             E.POOL + QP.pstr('QS_FocusPos'), E.POOL, glyph_off, mk_open, mk_close, *lock_off, *arrow_off,
             gwidth_off, mark_off, go_file_off, len(go_file), go_text_off, go_page_off, dial_off]
    if len(words) != CFG_WORDS:
        raise BuildError(f'config has {len(words)} words, qsct.c expects {CFG_WORDS}')
    body[0:4 * CFG_WORDS] = struct.pack(f'<{CFG_WORDS}I', *words)
    blob = B.make_sup(bytes(body), entry, sup_id, min_svc=B.SL4_SVC_VERSION, flags=B.SL_F_CACHED_OK,
                      name=display, block_size=block, dma=(dma_off, DMA_BYTES),
                      version=HEADER_VERSION)
    if len(blob) != file_len:
        raise BuildError('layout moved')
    info = dict(file=file_name(), bytes=len(blob), sha256=hashlib.sha256(blob).hexdigest(), entry=entry,
                code=len(text.code), state_off=state_off, dma_off=dma_off, block_size=block, rec_off=rec_off,
                icons_off=icons_off, icons=names, edits_off=edits_off, n_edits=n_edits, page_entry=page_entry,
                page_len=page_len, fpui_off=fpui_off, qs_off=qs_off, qs=qs, names_off=names_off,
                looks_off=looks_off, qs_notes=design.notes, functions=text.functions,
                go_file_off=go_file_off, go_file_len=len(go_file), go_text_off=go_text_off, go_page_off=go_page_off,
                dial_off=dial_off)
    if settings is not None:
        info['settings_from'] = settings
    return blob, info


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--out', required=True)
    ap.add_argument('--settings-from', type=pathlib.Path, help='validated complete saved BIN; copy its settings record')
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    if a.settings_from is not None and (out / 'fpSup' / file_name()).resolve() == a.settings_from.resolve():
        raise BuildError('output would overwrite the settings source')
    (out / 'fpSup').mkdir(parents=True, exist_ok=True)
    blob, info = build(settings_from=a.settings_from)
    (out / 'fpSup' / file_name()).write_bytes(blob)
    info.pop('functions')
    (out / f'build-{VERSION}.json').write_text(json.dumps(info, indent=1) + '\n')   # v0.2.1's build.json stays
    print(f'{file_name()}  {len(blob)} B  {info["sha256"][:16]}')


if __name__ == '__main__':
    main()
