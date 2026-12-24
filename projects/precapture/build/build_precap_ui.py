#!/usr/bin/env python3
"""build_precap_ui.py -- build PreCap's Loader v4 FT4S settings UI (UI/PRECAP.BIN).

    python3 -B build_precap_ui.py [--out DIR]

Produces DIR/PRECAP.BIN (default: ../release/UI/PRECAP.BIN), a self-contained
Loader v4 FT4S page pack loaded at runtime by precap_ui.c via fpsup-ui
(fpui_read / fpui_install / fpui_open).

Architecture (camera-proven Y5_1 template, same pattern as fpSup LUT settings):
  - Base page: stock Y5_1 (SETUP > Date / Time / Area), which natively has
    list / scrollEvent / drawScrollbar / toggleVisible component kinds and a
    486 px (6 x 81 px) Menu container.
  - Single page (`FT_PRECAP`, title "PreCap", all 6 rows fit in 486 px cleanly):
      0. PreCap      (Off / On)
      1. Frames      (4 / 6 / 8 / 10)
      2. Rate        (4 fps / 6 fps / 10 fps / 18 fps)
      3. Trigger     (Half-Press / AEL)
      4. Timeout     (10 s / 30 s / 60 s)
      5. Drive Mode  (High Only / All Cont)
  - Transitions (state machine `TransPreCap`):
      FT_Y6      --[FT_PRECAP]-->  FT_PRECAP   (from fpSup Home JUMP row)
      FT_PRECAP  --[Return]----->  FT_Y6       (MENU)
"""
from __future__ import annotations

import argparse
import hashlib
import pathlib
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
PROJ = HERE.parent
ROOT = HERE.parents[2]                       # fpSup-fork/

# Import fpSup-fork's own NBU/NBR/UI helpers (self-contained, no fpSup-next dep).
sys.path[:0] = [
    str(ROOT / 'projects' / 'open-gate' / 'build'),
    str(ROOT / 'fpSup' / 'uishare' / 'tab'),
    str(ROOT / 'research' / 'ui' / 'tools' / 'nbu_probe'),
    str(ROOT / 'research' / 'ui' / 'tools'),
]

import nbu_format as N                       # noqa: E402
import nbr as NBR                            # noqa: E402
import sl_pages as SL                        # noqa: E402
import ft6_page as FP                        # noqa: E402
import manage_page as M                      # noqa: E402

u32, put, check = FP.u32, FP.put, FP.check

# Locate Sigma fp v5.02 firmware image.
ROM_CANDIDATES = (
    ROOT / 'out' / 'MAIN_c0000000.bin',
    ROOT / 'out' / 'seg0_c0000000.bin',
    pathlib.Path('/opt/sigma/out/MAIN_c0000000.bin'),
)
SETS_JSON = ROOT / 'research' / 'ui' / 'nbu_sets.json'

# ---- FT4S binary format constants (matches fpSup/fpsup-ui/fpsup_ui.c) -------
FT4_MAGIC = 0x53345446                       # "FT4S"
HEADER_WORDS = 17
VAR_INT, VAR_TEXT = 0, 2

HOME_PAGE = 'FT_Y6'
HOME_GO_VAR = 'FT_Go'                        # cleared on FT_PRECAP enter
PAGE1 = 'FT_PRECAP'
MACHINE = 'TransPreCap'
INDEX_NAME = 'pc_pages'

# ---- Y5_1 stock object IDs & geometry ---------------------------------------
BASE = 'Y5_1'
ROOT_OBJ, MENU_OBJ, HEADER_TITLE = 1, 83, 61
ROW_OBJ = 85                                 # DateFormat: MenuItem_Select_Y
SELECT_OBJ, LIST_OBJ, ITEM_OBJ, NAME_OBJ = 211, 215, 216, 222
SUMMARY_OBJS = (675, 223)                    # stock IconText / Icon summary
SUMMARY_BOX, SUMMARY_TEXT = 675, 720
MODEL_CLIP = 17                              # List clip 17: model Y5_1_DateFormat
DROP_MENU = (84, 4315, 4313, 86)             # Date, TimeZone, SummerTime, TimeFormat
DROP_ROOT = (4306, 4232, 4579)               # SYS_DateSetting, DialKeyEvent, EnterFocusEvent
STOCK_VAR = 'CM_DateFormat'
STOCK_MODEL = 'Y5_1_DateFormat'
STOCK_FOCUS = 'MENU_Level2'
ROW_PITCH = 81.0

# Key codes posted to PC_Key by page events (must match precap_ui.c!)
KEY_MENU = 70

# Variable & mutable request names (must match precap_ui.c enums!)
VAR_KEY = 'PC_Key'
VAR_FOCUS = 'PC_Focus'
VAR_BACK = 'PC_Back'
BACK_TEXT = 'PC_BACK' + '_' * 26             # 31 chars, mutable in-place by C

# ---- Row definitions (keep in sync with precap_ui.c!) -----------------------
P1_ROWS = (
    dict(title='PreCap',     model='PC_ON',  labels=('Off', 'On'),
         value='PC_OnV',     text='PC_OnT'),
    dict(title='Frames',     model='PC_FRM', labels=('4', '6', '8', '10'),
         value='PC_FrmV',    text='PC_FrmT'),
    dict(title='Rate',       model='PC_RAT', labels=('4 fps', '6 fps', '10 fps', '18 fps'),
         value='PC_RatV',    text='PC_RatT'),
    dict(title='Trigger',    model='PC_TRG', labels=('Half-Press', 'AEL'),
         value='PC_TrgV',    text='PC_TrgT'),
    dict(title='Timeout',    model='PC_TMO', labels=('10 s', '30 s', '60 s'),
         value='PC_TmoV',    text='PC_TmoT'),
    dict(title='Drive Mode', model='PC_DRV', labels=('High Only', 'All Cont'),
         value='PC_DrvV',    text='PC_DrvT'),
)

# Fixed texts indexed by precap_ui.c (enum pc_text_id: T_BLANK .. T_DRV_ALL)
TEXTS = (
    ' ',                # 0:  T_BLANK
    PAGE1,              # 1:  T_PAGE1 ("FT_PRECAP")
    BACK_TEXT,          # 2:  T_BACK  (mutable request slot -> "Return")
    'Return',           # 3:  T_RETURN
    'Off',              # 4:  T_OFF
    'On',               # 5:  T_ON
    '4',                # 6:  T_F4
    '6',                # 7:  T_F6
    '8',                # 8:  T_F8
    '10',               # 9:  T_F10
    '4 fps',            # 10: T_R4
    '6 fps',            # 11: T_R6
    '10 fps',           # 12: T_R10
    '18 fps',           # 13: T_R18
    'Half-Press',       # 14: T_TRG_S1
    'AEL',              # 15: T_TRG_AEL
    '10 s',             # 16: T_T10
    '30 s',             # 17: T_T30
    '60 s',             # 18: T_T60
    'High Only',        # 19: T_DRV_HI
    'All Cont',         # 20: T_DRV_ALL
)

TRANSITIONS = (
    (HOME_PAGE, PAGE1, PAGE1),
    (PAGE1, HOME_PAGE, 'Return'),
)


def _find_rom() -> pathlib.Path:
    for p in ROM_CANDIDATES:
        if p.exists():
            return p
    raise FileNotFoundError(f'Sigma fp v5.02 firmware image not found in {ROM_CANDIDATES}')


def _bind_rom():
    import nbu_probe as NP
    rom = _find_rom()
    N._paths = lambda: (SETS_JSON, rom)
    orig_load = NP.load_firmware

    def _load_fw(path):
        p = pathlib.Path(path)
        return orig_load(p if p.exists() else rom)

    NP.load_firmware = _load_fw
    return rom


def rows_csv(texts: tuple[str, ...]) -> bytes:
    """Y5_1_DateFormat.cvm CSV format: UTF-8 BOM + CRLF on every line."""
    for t in texts:
        check(t.isascii() and not (set(t) & set(',<>')), f'invalid CSV label {t!r}')
    lines = ['NO,TEXT,Popup,IMAGE,Enabled,Enabled2']
    lines += [f'{i},{t},Popup,blank,1,3' for i, t in enumerate(texts, 1)]
    return b'\xef\xbb\xbf' + ('\r\n'.join(lines) + '\r\n').encode()


def csv_pack(items: list[tuple[str, bytes]]) -> bytes:
    """Pack modelCSV resources into a stock-compatible NBR v1.5 archive."""
    pool, offs = bytearray(4), {}

    def intern(v: str) -> int:
        if v not in offs:
            offs[v] = len(pool)
            pool.extend(v.encode() + b'\0')
            pool.extend(bytes(-len(pool) % 4))
        return offs[v]

    for name, _ in items:
        intern('modelCSV')
        intern(name)
        intern(f'{name}.cvm')

    out = bytearray(NBR.MAGIC)
    out += struct.pack('>II', 1, 8 + len(pool)) + pool
    table = len(out)
    out += bytes(12 + 16 * len(items))
    files = []
    for name, data in items:
        fn = f'{name}.cvm'
        files.append((NBR.fnv1a(fn), intern(fn), len(out), len(data)))
        out += data + bytes(-len(data) % 4)
    struct.pack_into('>III', out, table, 2, len(out) - table, len(items))
    for i, e in enumerate(sorted(files)):
        struct.pack_into('>4I', out, table + 12 + 16 * i, *e)
    out += struct.pack('>4I', 0x20001, 16 + 36 * len(items), len(items), len(items))
    defs = len(out)
    out += bytes(36 * len(items))
    out += struct.pack('>II', 0xFFFFFFFF, 8)
    for i, (name, _) in enumerate(items):
        prop = len(out)
        struct.pack_into('>9I', out, defs + 36 * i, intern(name), intern('modelCSV'), 0,
                         0xFFFFFFFF, 0, 1, 0xFFFFFFFF, 0xFFFFFFFF, prop)
        out += struct.pack('>5I', 0x20002, 20, 1, 1, intern(f'{name}.cvm'))
    out += struct.pack('>II', 0xFFFFFFFF, 8)
    return bytes(out)


def template_ids(rec: bytes | bytearray) -> tuple[int, ...]:
    """Offsets of object IDs inside a 0x10008 list row template record."""
    n = u32(rec, 69)
    check(len(rec) == 77 + 20 * n + 12, f'unexpected 0x10008 form ({len(rec)} B, {n} entries)')
    return (20, 65) + tuple(77 + 20 * i for i in range(n))


class Y51Page(M.Management):
    """Y5_1-based settings page builder (reusing manage_page.Management helpers)."""

    def __init__(self, img: bytes, pool):
        self.img, self.pool = img, pool
        self.schemas = FP.P.load_schemas(img)
        self.recs = N.split(SL.set_bytes(BASE))
        self.objs = FP.SZ.objects(self.recs, pool)
        self.raw = [bytearray(r.to_bytes()) for r in self.recs]
        self.src = FP.by_object(self.raw)
        check(
            self.objs[MENU_OBJ]['name'] == 'Menu'
            and self.objs[ROW_OBJ]['name'] == 'DateFormat'
            and self.objs[SELECT_OBJ]['name'] == 'MenuItem_Select'
            and self.objs[LIST_OBJ]['name'] == 'List'
            and self.objs[ITEM_OBJ]['name'] == 'ListItem'
            and self.objs[NAME_OBJ]['parent'] == SELECT_OBJ,
            'Y5_1 stock structure mismatch',
        )
        self.next_id = max(self.objs) + 1
        self.removed, self.added, self.groups, self.refs = [], [], [], []
        header = FP.A.parse_header(FP.A.Record(0, self.recs[0].to_bytes()), pool.text)
        gi = [i for i, r in enumerate(self.recs) if r.tag == 0x1000B]
        self.group_budget = {id(self.raw[i]): header['groups'][n] for n, i in enumerate(gi)}
        self.gone = set()
        for root in DROP_MENU + DROP_ROOT:
            self.gone |= FP.SZ.subtree(self.objs, root)
        self.drop_subtrees(DROP_MENU + DROP_ROOT)
        ob = self.ob()
        put(self.seq[ob[MENU_OBJ][0]], 16, self.objs[MENU_OBJ]['n'] - len(DROP_MENU))
        put(self.seq[ob[ROOT_OBJ][0]], 16, self.objs[ROOT_OBJ]['n'] - len(DROP_ROOT))

    def template(self, kind: str, length: int, test=lambda r: True):
        return next(r for r in self.raw if len(r) == length and FP.pool_name(self, r) == kind and test(r))

    def write(self, owner, event, order, name, value=None, source=None):
        """controlAppVariable `name` = literal `value`, Y5_1 46-byte form (mask 0x81)."""
        check(source is None, 'Y51Page.write supports literal values only')
        r = bytearray(self.template('controlAppVariable', 46, lambda x: u32(x, 32) == 0x11))
        put(r, 32, 0x81)
        put(r, 20, owner)
        put(r, 24, event)
        put(r, 28, order)
        self.private(r, 36, name)
        v_s = str(value)
        if self.pool.find(v_s) is None:
            self.private(r, 41, v_s)
        else:
            put(r, 41, self.pool.find(v_s))
        return r

    def clone(self, root: int, preserve: bool = False):
        sub = FP.SZ.subtree(self.objs, root)
        a, b = FP.SZ.span(self.recs, self.objs, sub, root)
        mapping = {old: self.take_id() for old in sorted(sub)}
        out = []
        for src in self.raw[a:b]:
            r = bytearray(src)
            for off, kind in FP.P.typed_fields(bytes(r), self.pool, self.schemas):
                if kind == 'obj' and u32(r, off) in mapping:
                    put(r, off, mapping[u32(r, off)])
            if u32(r, 0) == 0x10008:
                for off in template_ids(r):
                    if u32(r, off) in mapping:
                        put(r, off, mapping[u32(r, off)])
            if u32(r, 0) == 0x1000B:
                self.group_budget[id(r)] = self.group_budget[id(src)]
            out.append(r)
        return self._without_gone(out), mapping

    def _without_gone(self, recs):
        def names_gone(r):
            return any(
                kind == 'obj' and u32(r, off) in self.gone and u32(r, off) > 64
                for off, kind in FP.P.typed_fields(bytes(r), self.pool, self.schemas)
            )
        out, k = [], 0
        while k < len(recs):
            r = recs[k]
            if u32(r, 0) != 0x10006:
                out.append(r)
                k += 1
                continue
            n = u32(r, 16)
            acts = recs[k + 1:k + 1 + n]
            keep = [a for a in acts if not names_gone(a)]
            if keep or not n:
                put(r, 16, len(keep))
                out += [r] + keep
            else:
                head = next(j for j in range(len(out) - 1, -1, -1) if u32(out[j], 0) == 0x10003)
                put(out[head], 8, u32(out[head], 8) - 1)
            k += 1 + n
        check(not any(names_gone(r) for r in out), 'cloned record still references dropped object')
        return out


def _rename_strings(pg: Y51Page, recs, old: str, new: str) -> int:
    o = pg.pool.find(old)
    check(o is not None, f'{old} not found in stock string pool')
    n = 0
    for r in recs:
        for off, kind in FP.P.typed_fields(bytes(r), pg.pool, pg.schemas):
            if kind in ('str', 'text') and u32(r, off) == o:
                pg.private(r, off, new)
                n += 1
    return n


def _set_model_clip(pg: Y51Page, recs, by, lst: int, model_name: str):
    at = next(i for i in by[lst] if u32(recs[i], 0) == 0x1000A and u32(recs[i], 24) == MODEL_CLIP)
    c = recs[at]
    check(
        len(c) == 58 and u32(c, 12) == 1
        and struct.unpack_from('>5I', c, 28) == (1, 2, 1, pg.pool.find('model'), 0)
        and u32(c, 50) == 0 and u32(c, 54) == pg.pool.find(STOCK_MODEL),
        'Y5_1 model clip form mismatch',
    )
    new = bytearray(c)
    pg.private(new, 54, model_name)
    recs[at] = new


def _add_value_field(pg: Y51Page, out, by, sel: int, name: int, var_name: str):
    oid = pg.take_id()
    head = bytearray(out[by[name][0]])
    put(head, 20, oid)
    put(head, 8, 2)
    put(head, 16, 0)
    box = FP.owned(pg.raw[FP.comp(pg.raw, pg.src[SUMMARY_BOX], 'objectBase', pg.pool)], oid)
    text = FP.owned(pg.raw[FP.comp(pg.raw, pg.src[SUMMARY_TEXT], 'drawText', pg.pool)], oid)
    check(
        u32(box, 28) == 3 and u32(text, 28) == 0x40000011
        and len(text) == 57 and text[36] == 1 and u32(text, 37) == 3,
        'Y5_1 summary text form mismatch',
    )
    pg.literal(text, ' ')
    at = by[name][-1] + 1
    out[at:at] = [head, box, text]
    pg.bind(out, oid, var_name, u32(text, 24), 'text')
    s = out[FP.by_object(out)[sel][0]]
    put(s, 16, u32(s, 16) + 1)


def _configure_row(pg: Y51Page, out, m: dict[int, int], k: int, spec: dict):
    by = FP.by_object(out)
    sel, lst, item, name = (m[o] for o in (SELECT_OBJ, LIST_OBJ, ITEM_OBJ, NAME_OBJ))
    n_choices = len(spec['labels'])
    check(1 <= n_choices <= 8, f'row {spec["title"]} choice count {n_choices} out of 1..8')
    check(_rename_strings(pg, out, STOCK_VAR, spec['value']) >= 5, f'{STOCK_VAR} rename')

    rcv = out[FP.comp(out, by[m[ROW_OBJ]], 'controlValue', pg.pool)]
    check(u32(rcv, 28) == 2 and struct.unpack_from('>f', rcv, 32)[0] == 2.0, 'DateFormat value form')
    struct.pack_into('>f', rcv, 32, float(n_choices - 1))

    base = out[FP.comp(out, by[m[ROW_OBJ]], 'objectBase', pg.pool)]
    check(u32(base, 28) == 3 and struct.unpack_from('>f', base, 36)[0] == 4 * ROW_PITCH, 'DateFormat y')
    struct.pack_into('>f', base, 36, k * ROW_PITCH)

    # Align popup list top to Menu top (y = -81.0 * k) so popups never clip Header/Footer.
    lb = out[FP.comp(out, by[lst], 'objectBase', pg.pool)]
    check(u32(lb, 28) == 0xD3 and len(lb) == 68, 'Y5_1 List objectBase form')
    struct.pack_into('>f', lb, 36, -ROW_PITCH * k)

    _set_model_clip(pg, out, by, lst, spec['model'])
    cv = out[FP.comp(out, by[lst], 'controlValue', pg.pool)]
    check(u32(cv, 28) == 0xA and struct.unpack_from('>f', cv, 32)[0] == 2.0, 'Y5_1 List cap form')
    struct.pack_into('>f', cv, 32, float(n_choices - 1))

    by = FP.by_object(out)
    pg.literal(out[FP.comp(out, by[name], 'drawText', pg.pool)], spec['title'])
    for old in SUMMARY_OBJS:
        M.move_hidden(out[FP.comp(out, by[m[old]], 'objectBase', pg.pool)])
    _add_value_field(pg, out, FP.by_object(out), sel, name, spec['text'])


def _wire_menu_notice(pg: Y51Page, select_ids: set[int]) -> bytes:
    """Replace each row's MENU Return with PC_Key = KEY_MENU; return stock Return action."""
    stock = None
    i = 0
    while i < len(pg.seq):
        r = pg.seq[i]
        if (len(r) >= 24 and u32(r, 0) == 0x10006
                and FP.pool_name(pg, r) == 'keyEvent'
                and pg.pool.text(u32(r, 20)) == 'Menu'
                and u32(r, 24) in select_ids):
            count = u32(r, 16)
            j = next(j for j in range(i + 1, i + 1 + count)
                     if FP.pool_name(pg, pg.seq[j]) == 'controlAppState')
            a = pg.seq[j]
            check(len(a) == 45 and u32(a, 32) == 5 and pg.pool.text(u32(a, 36)) == 'Return',
                  'DateFormat MENU Return form')
            stock = stock or bytes(a)
            pg.seq[j] = pg.write(u32(a, 20), u32(a, 24), u32(a, 28), VAR_KEY, KEY_MENU)
            pg.removed.append(bytes(a))
            pg.added.append(pg.seq[j])
        i += 1
    check(stock is not None, 'no row MENU Return found')
    return stock


def _add_var_request(pg: Y51Page, stock_req: bytes, var_name: str, req_text: str):
    """Attach Root appVariableChangeEvent on `var_name` -> controlAppState `req_text`."""
    ob = pg.ob()
    root = ob[ROOT_OBJ]
    tmpl = next(r for r in pg.raw if len(r) == 41
                and FP.pool_name(pg, r) == 'appVariableChangeEvent'
                and u32(r, 32) == 1 and u32(r, 16) == 1)
    local = max(FP.P.local_ids(pg.seq, root) | {0}) + 1
    ev = bytearray(tmpl)
    put(ev, 24, ROOT_OBJ)
    put(ev, 28, local)
    put(ev, 16, 1)
    pg.private(ev, 36, var_name)
    act = bytearray(stock_req)
    put(act, 20, ROOT_OBJ)
    put(act, 24, local)
    put(act, 28, 1)
    pg.private(act, 36, req_text)
    at = root[-1] + 1
    pg.seq[at:at] = [ev, act]
    pg.added += [ev, act]
    head = pg.seq[root[0]]
    put(head, 8, u32(head, 8) + 1)


def _wire_enter_focus(pg: Y51Page):
    """Focus from PC_Focus on screen enter."""
    ob = pg.ob()
    at = next(i for i in ob[ROOT_OBJ] if FP.pool_name(pg, pg.seq[i]) == 'screenEvent')
    ev = pg.seq[at]
    src = next(r for r in pg.raw if len(r) == 45
               and FP.pool_name(pg, r) == 'controlFocus'
               and u32(r, 20) == 4579 and u32(r, 32) == 0x11
               and pg.pool.text(u32(r, 40)) == STOCK_FOCUS)
    f = bytearray(src)
    put(f, 20, ROOT_OBJ)
    put(f, 24, u32(ev, 28))
    pg.private(f, 40, VAR_FOCUS)
    acts = pg.seq[at + 1:at + 1 + u32(ev, 16)]
    put(f, 28, max((u32(a, 28) for a in acts), default=0) + 1)
    pg.seq.insert(at + 1 + u32(ev, 16), f)
    pg.added.append(f)
    put(ev, 16, u32(ev, 16) + 1)


def _enter_write(pg: Y51Page, var_name: str, value: int):
    """Append controlAppVariable `var_name = value` to Root's screenEvent."""
    ob = pg.ob()
    at = next(i for i in ob[ROOT_OBJ] if FP.pool_name(pg, pg.seq[i]) == 'screenEvent')
    ev = pg.seq[at]
    acts = pg.seq[at + 1:at + 1 + u32(ev, 16)]
    order = max((u32(a, 28) for a in acts), default=0) + 1
    w = pg.write(ROOT_OBJ, u32(ev, 28), order, var_name, value)
    pg.seq.insert(at + 1 + u32(ev, 16), w)
    pg.added.append(w)
    put(ev, 16, u32(ev, 16) + 1)


def _build_y51_page(img: bytes, pool, title_text: str, row_specs: tuple[dict, ...],
                    clear_home_go: bool):
    """Build one Y5_1 settings page -> (page_bytes, refs, [select_obj_ids])."""
    check(1 <= len(row_specs) <= 6, f'Y5_1 supports 1..6 rows, got {len(row_specs)}')
    pg = Y51Page(img, pool)

    # Clone additional rows from untouched DateFormat before mutating slot 0.
    clones = [pg.clone(ROW_OBJ) for _ in row_specs[1:]]

    ob = pg.ob()
    a = ob[ROW_OBJ][0]
    b = max(i for o in FP.SZ.subtree(pg.objs, ROW_OBJ) for i in ob[o]) + 1
    out0 = pg.seq[a:b]
    before0 = list(out0)
    m0 = {o: o for o in FP.SZ.subtree(pg.objs, ROW_OBJ)}
    _configure_row(pg, out0, m0, 0, row_specs[0])
    pg.seq[a:b] = out0
    old_ids, new_ids = {id(r) for r in before0}, {id(r) for r in out0}
    pg.added += [r for r in out0 if id(r) not in old_ids]
    pg.removed += [bytes(r) for r in before0 if id(r) not in new_ids]

    select_ids = [m0[SELECT_OBJ]]
    extra_recs = []
    for k, ((cout, cm), spec) in enumerate(zip(clones, row_specs[1:]), start=1):
        _configure_row(pg, cout, cm, k, spec)
        extra_recs += cout
        select_ids.append(cm[SELECT_OBJ])
    if extra_recs:
        pg.seq[a + len(out0):a + len(out0)] = extra_recs
        pg.added += extra_recs
        pg.groups += [pg.group_budget[id(r)] for r in extra_recs if u32(r, 0) == 0x1000B]
        put(pg.seq[pg.ob()[MENU_OBJ][0]], 16, u32(pg.seq[pg.ob()[MENU_OBJ][0]], 16) + len(clones))

    # Static header title.
    t = pg.seq[FP.comp(pg.seq, pg.ob()[HEADER_TITLE], 'drawText', pool)]
    pg.literal(t, title_text)

    _rename_strings(pg, pg.seq, STOCK_FOCUS, VAR_FOCUS)
    _wire_enter_focus(pg)
    if clear_home_go:
        _enter_write(pg, HOME_GO_VAR, 0)

    stock_ret = _wire_menu_notice(pg, set(select_ids))
    _add_var_request(pg, stock_ret, VAR_BACK, BACK_TEXT)

    page, refs = pg.finish(BASE)
    return page, refs, select_ids


def _build_nbr_page_pack(pages: list[tuple[str, bytes]], machine: str, trans: tuple) -> bytes:
    """Build an NBR page+state-machine pack (identical wire layout to build_ft6.build_pack)."""
    pool, offs = bytearray(4), {}

    def intern(s: str) -> int:
        if s not in offs:
            offs[s] = len(pool)
            pool.extend(s.encode() + b'\0')
            pool.extend(bytes(-len(pool) % 4))
        return offs[s]

    intern(INDEX_NAME)
    for n, _ in pages:
        intern(n)
    states = []
    for a, b, _ in trans:
        for s in (a, b):
            if s not in states:
                states.append(s)
    for t in [machine] + states + [e for *_, e in trans]:
        intern(t)

    sm = struct.pack('>III', 0x50001, 12, 1)
    sm += struct.pack('>II9I', 0x50002, 44, len(states), 0, 0, 0, 0, 0, 0, len(trans), offs[machine])
    for st in states:
        sm += struct.pack('>II3I', 0x50003, 20, offs[st], 0, 0)
    for a, b, e in trans:
        sm += struct.pack('>II4I', 0x50004, 24, offs[a], offs[b], offs[e], 0)

    head = b'NBR\0' + struct.pack('>II', SL.VERSION, 0)
    pool_rec = struct.pack('>II', 1, 8 + len(pool)) + pool
    index_len = 8 + 8 + 32 * len(pages)
    at = len(head) + len(pool_rec) + index_len + len(sm) + len(SL.END)
    rows, body = [], b''
    for name, page in pages:
        check(page.endswith(SL.END), f'page {name} missing NBU end record')
        rows.append((NBR.fnv1a(name), offs[name], 1, at + len(body)) + SL.ROW_TAIL)
        body += page
    rows.sort()
    index = struct.pack('>IIII', 0x10001, index_len, offs[INDEX_NAME], len(rows))
    index += b''.join(struct.pack('>8I', *r) for r in rows)
    return head + pool_rec + index + sm + SL.END + body


def _ft4_file(pages, trans, machine, variables, texts, extra_nbr: bytes) -> tuple[bytes, dict]:
    """Assemble a Loader v4 FT4S binary matching fpSup/fpsup-ui/fpsup_ui.c struct fpui_file."""
    pack = _build_nbr_page_pack([(n, p[0]) for n, p in pages], machine=machine, trans=trans)
    rows = {n: o for n, o, _h in SL.native_rows(pack)}
    refs = [(rows[n] + o, t) for n, (_p, rs) in pages for o, t in rs]
    strings = list(dict.fromkeys(t for _o, t in refs))

    out = bytearray(4 * HEADER_WORDS)
    out += b'\0' * (-len(out) % 8)

    def place(data: bytes, align: int = 4) -> int:
        nonlocal out
        out += b'\0' * (-len(out) % align)
        at = len(out)
        out += data
        return at

    pooled: dict[str, int] = {}

    def text_at(s: str) -> int:
        if s not in pooled:
            pooled[s] = place(s.encode() + b'\0', 1)
        return pooled[s]

    strs_off = place(b''.join(struct.pack('<I', text_at(t)) for t in strings))
    txt_offs = [text_at(t) for t in texts]
    texts_off = place(b''.join(struct.pack('<I', t) for t in txt_offs))
    var_rows = []
    for ty, name, first in variables:
        n_off = place(name.encode() + b'\0', 1)
        var_rows.append((ty, n_off, text_at(first) if ty == VAR_TEXT else first))
    refs_off = place(b''.join(struct.pack('<II', o, strings.index(t)) for o, t in refs))
    vars_off = place(b''.join(struct.pack('<3I', *v) for v in var_rows))
    logo_off = place(extra_nbr, 8) if extra_nbr else 0
    pack_off = place(pack, 8)

    hdr = struct.pack(
        '<13I', FT4_MAGIC, pack_off, len(pack), strs_off, len(strings),
        len(refs), refs_off, len(variables), vars_off, logo_off, len(extra_nbr),
        texts_off, len(texts),
    )
    hdr += machine.encode().ljust(12, b'\0')[:12]
    hdr += struct.pack('<I', len(out))
    assert len(hdr) == 4 * HEADER_WORDS
    out[:len(hdr)] = hdr
    return bytes(out), {
        'file_bytes': len(out),
        'pack_bytes': len(pack),
        'csv_pack_bytes': len(extra_nbr),
        'n_strings': len(strings),
        'n_refs': len(refs),
        'n_vars': len(variables),
        'n_texts': len(texts),
        'pages': {n: len(p[0]) for n, p in pages},
    }


def variables(row0_p1: int = 0):
    """Exact variable table order (must match precap_ui.c enum pc_var_id!)."""
    return [
        (VAR_INT,  VAR_KEY,      0),        # 0:  PV_KEY
        (VAR_INT,  VAR_FOCUS,    row0_p1),  # 1:  PV_FOCUS
        (VAR_INT,  VAR_BACK,     0),        # 2:  PV_BACK
        (VAR_INT,  'PC_Row0_P1', row0_p1),  # 3:  PV_ROW0_P1
        (VAR_INT,  'PC_OnV',     0),        # 4:  PV_ON_V
        (VAR_INT,  'PC_FrmV',    1),        # 5:  PV_FRM_V
        (VAR_INT,  'PC_RatV',    1),        # 6:  PV_RAT_V
        (VAR_INT,  'PC_TrgV',    0),        # 7:  PV_TRG_V
        (VAR_INT,  'PC_TmoV',    1),        # 8:  PV_TMO_V
        (VAR_INT,  'PC_DrvV',    0),        # 9:  PV_DRV_V
        (VAR_TEXT, 'PC_OnT',     ' '),      # 10: PV_ON_T
        (VAR_TEXT, 'PC_FrmT',    ' '),      # 11: PV_FRM_T
        (VAR_TEXT, 'PC_RatT',    ' '),      # 12: PV_RAT_T
        (VAR_TEXT, 'PC_TrgT',    ' '),      # 13: PV_TRG_T
        (VAR_TEXT, 'PC_TmoT',    ' '),      # 14: PV_TMO_T
        (VAR_TEXT, 'PC_DrvT',    ' '),      # 15: PV_DRV_T
    ]


def _check_page(page: bytes, img: bytes, pool):
    shape = FP.check_page(page, img, pool, base=BASE)
    for r in N.split(page):
        if r.tag == 0x10008:
            d = r.to_bytes()
            for off in template_ids(d):
                v = u32(d, off)
                check(v in (0, 0xFFFFFFFF) or v in shape['objects'],
                      f'0x10008 list template references missing object {v}')
    return shape


def build() -> tuple[bytes, dict]:
    """Build PRECAP.BIN bytes + metadata dict."""
    _bind_rom()
    img, pool = FP.stock_pool()

    p1, refs1, sel1 = _build_y51_page(
        img, pool, 'PreCap', P1_ROWS, clear_home_go=True,
    )

    _check_page(p1, img, pool)

    # Deduplicated CSV models for all 6 settings.
    seen_models: dict[str, bytes] = {}
    for spec in P1_ROWS:
        if spec['model'] not in seen_models:
            seen_models[spec['model']] = rows_csv(spec['labels'])
    model_items = list(seen_models.items())
    extra_nbr = csv_pack(model_items)

    vars_list = variables(row0_p1=sel1[0])
    declared = {n for _ty, n, _v in vars_list}
    non_vars = {BACK_TEXT, HOME_GO_VAR, *(n for n, _ in model_items)}
    for _o, t in refs1:
        if t.startswith('PC_') and t not in non_vars and t not in declared:
            raise ValueError(f'undeclared PC_ symbol in page pack: {t!r}')

    data, info = _ft4_file(
        [(PAGE1, (p1, refs1))],
        TRANSITIONS, MACHINE, vars_list, TEXTS, extra_nbr,
    )
    info['row0_p1'] = sel1[0]
    info['sha256'] = hashlib.sha256(data).hexdigest()
    return data, info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--out', type=pathlib.Path, default=PROJ / 'release' / 'UI',
                    help='output directory (writes PRECAP.BIN)')
    a = ap.parse_args()
    data, info = build()
    a.out.mkdir(parents=True, exist_ok=True)
    dst = a.out / 'PRECAP.BIN'
    dst.write_bytes(data)
    print(f'{dst}  {len(data)} B  sha256 {info["sha256"][:16]}')
    print(f'  vars={info["n_vars"]} texts={info["n_texts"]} refs={info["n_refs"]} '
          f'pages={info["pages"]} row0_p1={info["row0_p1"]}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
