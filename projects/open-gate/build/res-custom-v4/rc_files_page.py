"""RES-CUSTOM's file list, using SupManager's native five-row page."""
import struct, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path[:0]=[str(ROOT/'fpSup/uishare/tab'),str(HERE.parent)]
import ft6_page as F, manage_page as M, sl_pages as SL

VISIBLE, TABS = 5, 4                 # consumer catalogue holds at most 16 files
PARTS = ('N','G','V','R','E','Visible','Lock','Selected','More','Default','Choice','VersionX')
# This private descriptor order is also declared by ogc_files.c. Types are the
# native application's integer (0) and string (2), not Python object types.
VARIABLES = [('RC_Key',0),('RC_Focus',0),('RC_File',2),('RC_On',2),
             ('RC_Count',2),('RC_Status',2),('RC_Restart',2)]
VARIABLES += [(f'RC_{part}{k}',2 if i<5 else 0)
              for k in range(1,VISIBLE+1) for i,part in enumerate(PARTS)]
VARIABLES += [(f'RC_Tab{part}{k}',0)
              for part in ('Visible','Active','X','Width') for k in range(1,TABS+1)]
VARIABLES += [('RC_Title',2)]


def build():
    img,pool=F.stock_pool()
    # Build from the same donors, colours, numbered tabs, popup and typography
    # as SupManager. Restore the shared module option after this private build.
    old=M.PAGE_TABS
    header=M.manager_header
    def counted_header(pg,title_text='SupManager',**kw):
        header(pg,title_text,**kw)
        title,field=next((r,o) for r,o,t in pg.refs if t==title_text)
        pg.refs=[(r,o,t) for r,o,t in pg.refs if r is not title or o!=field]
        F.put(title,field,0);title[field+4]=0
        owner=F.u32(title,20)
        pg.bind(pg.seq,owner,'RC_Title',F.u32(title,24),'text')
        pg.added.append(pg.seq[F.by_object(pg.seq)[owner][-1]])
    try:
        M.PAGE_TABS=TABS
        M.manager_header=counted_header
        page,refs=M.build_manage(img,pool)
    finally:
        M.PAGE_TABS=old
        M.manager_header=header
    page=bytearray(page)
    rename={'FT_Key':'RC_Key','FT_Focus':'RC_Focus','FT_OK':'RC_Status',
            'FT_Version':'RC_Count','FT_RightFooter':'RC_Restart',
            'SupManager':'RES-CUSTOM'}
    rename.update({f'FT_{part}{k}':f'RC_{part}{k}' for k in range(1,VISIBLE+1) for part in PARTS})
    rename.update({f'FT_Tab{part}{k}':f'RC_Tab{part}{k}'
                   for part in ('Visible','Active','X','Width') for k in range(1,TABS+1)})
    refs=[(off,rename.get(name,name)) for off,name in refs]
    for off,name in refs:
        F.put(page,off,pool.intern(name)[0])
    pack=SL.build_pack([('RC_FILES',bytes(page),'FT_LIST')])
    rows={n:o for n,o,_ in SL.native_rows(pack)}
    refs=[(rows['RC_FILES']+off,name) for off,name in refs]
    strings=list(dict.fromkeys(name for _,name in refs))
    if len(strings)>128:raise ValueError('file-list private string budget')
    if any(len(name)>=16 for name,_ in VARIABLES):raise ValueError('file-list variable name budget')
    out=bytearray(40)
    def place(b):
        out.extend(bytes(-len(out)%4));at=len(out);out.extend(b);return at
    str_off=place(b''.join(name.encode()+b'\0' for name in strings))
    ref_off=place(b''.join(struct.pack('<2I',off,strings.index(name)) for off,name in refs))
    name_off=place(b''.join(struct.pack('<I',typ)+name.encode().ljust(16,b'\0') for name,typ in VARIABLES))
    pack_off=place(pack)
    out[:40]=struct.pack('<10I',0x32464352,len(strings),len(refs),str_off,ref_off,
                         name_off,pack_off,len(pack),len(VARIABLES),20)
    return bytes(out),dict(strings=strings,refs=len(refs),page_bytes=len(page),pack_bytes=len(pack),
                          focus=F.ROW_ITEM,visible=VISIBLE,tabs=TABS,variables=VARIABLES)


# ---- Loader v4: v4 SupManager's page as an FT4S file (fpSup/fpsup-ui) ------------
V4_PAGE = 'FT_RCFILES'                 # FT_: LOADER.BIN's page-id hook gives it MainY5's GUI id
V4_MACHINE = 'TransRcTab'
V4_HOME = 'FT_Y6'                      # MENU goes back to the fpSup page (its JUMP row)
V4_HEADER = 'RC_Header'                # the title: "RES-CUSTOM (enabled/capacity)"
# B2_5 parses the frame-rate CSVs' per-entry enable chars only as it is entered, and a
# B2_5 -> B2_5 request does nothing (FUN_c05e07c8: app+0x84C is the target already):
# after a resolution switch that changed them, the core bounces through FT_RCRLD
# (ogc_files.c rc_reload_arm).  B2_5's copy requests RLD_TEXT when RLD_VAR changes
# (vr_ui.b25 reload); FT_RCRLD writes RLD_VAR = 0 (the core empties RLD_TEXT) and
# asks for B2_5 back.  FT_: the loader's page-id hook lends it MainY5's GUI id.
RLD_PAGE, RLD_VAR, RLD_BACK = 'FT_RCRLD', 'RC_Rld', 'RC_BACK'
RLD_REQUEST = 'RC_RLD'
RLD_TEXT = RLD_REQUEST + '_' * 10      # ogc_files.c RT_RLD: the core writes RLD_REQUEST or ""


def v4_texts():
    """ogc_files.c RT_BLANK .. RT_LOAD, in that order."""
    import build_fp4 as F4
    sm = F4.SUPMGR_TEXTS
    return (' ', sm[5], sm[6], sm[7], 'Enabled', 'Disabled', 'List full: disable one',
            'Restart to apply', 'Write failed', 'Recording busy', 'Restart to update',
            'No RCD files', V4_PAGE,
            sm[1], sm[2],          # RT_UNLOAD, RT_LOAD: the row's restart note, as SupManager's (user 2026-10-24)
            RLD_TEXT)              # RT_RLD: B2_5's reload request (unique: ft4_file pools equal strings)


def rc_name(name):
    return 'RC_' + name[3:]


def v4_vars(row0=0):
    """build_fp4.supmgr_vars()'s order (supmgr.c's numbers, ogc_files.c RV_*) with RC_
    for FT_, then RC_Header, RC_Rld."""
    import build_fp4 as F4
    out = [(ty, 'RC_' + name[3:], first) for ty, name, first in F4.supmgr_vars(row0)]
    return out + [(TEXT_VARS, V4_HEADER, ' '), (INT_VARS, RLD_VAR, 0)]


TEXT_VARS, INT_VARS = 2, 0             # the native app's string / integer types


def reload_page(img, pool):
    """FT_RCRLD: the stock "Test" set (one white fill under Root, as sl_pages.return_page),
    no focusable row, no key event; Root's screen-enter event (MainY5's: the form
    manage_page.enter_write writes from) writes RLD_VAR = 0, then requests RLD_BACK
    (B2_6_2's 41-byte request, as return_page's Return).  (page, [(offset, text)])."""
    import struct as st
    page = SL.set_bytes('Test')
    recs = SL.N.split(page)
    if [r.tag for r in recs] != [0x10002, 0x10003, 0x10004, 0x10005, 0xFFFFFFFF] or recs[1].words(7)[3] != 1:
        raise ValueError('stock Test set changed')
    pg = M.Management(img, pool)
    enter = next(i for i, r in enumerate(pg.raw) if F.u32(r, 0) == 0x10006 and len(r) == 40
                 and F.pool_name(pg, r) == 'screenEvent'
                 and any(F.pool_name(pg, a) == 'controlFocus' for a in pg.raw[i + 1:i + 1 + F.u32(r, 16)]))
    ev = bytearray(pg.raw[enter])
    if F.u32(ev, 24) != 1 or (F.u32(ev, 32), F.u32(ev, 36)) != (1, 1):
        raise ValueError("MainY5's screen-enter event changed")
    rp = SL.N.split(SL.return_page(img))
    req = bytearray(rp[5].to_bytes())
    if rp[5].tag != 0x10009 or len(req) != 41 or pool.text(F.u32(req, 36)) != 'Return':
        raise ValueError('the Return request changed')
    local = max(r.words(5)[4] for r in recs[2:4]) + 1          # Root's components' +24: 0, 1
    F.put(ev, 16, 2); F.put(ev, 28, local)
    w = pg.write(1, local, 1, RLD_VAR, 0)
    F.put(req, 20, 1); F.put(req, 24, local); F.put(req, 28, 2); F.put(req, 36, 0)
    root = bytearray(recs[1].to_bytes())
    F.put(root, 8, F.u32(root, 8) + 1)                            # + one event
    h = recs[0].body
    objects, objects2, classes = st.unpack_from('>III', h, 0)
    pairs, tail = h[12:12 + 8 * classes], h[12 + 8 * classes:]
    if (objects, objects2, classes, tail) != (1, 0, 2, bytes(16)):
        raise ValueError('stock Test allocation header changed')
    for r in (ev, w, req):
        pairs += st.pack('>II', F.u32(r, 8), 1)
    body = st.pack('>III', objects, objects2, classes + 3) + pairs + tail
    head = st.pack('>II', 0x10002, 8 + len(body)) + body
    parts = [head, bytes(root), recs[2].to_bytes(), recs[3].to_bytes(), bytes(ev), bytes(w), bytes(req), SL.END]
    out = b''.join(parts)
    at = len(b''.join(parts[:5]))
    if [t for r, o, t in pg.refs if r is w] != [RLD_VAR] or [o for r, o, t in pg.refs if r is w] != [36]:
        raise ValueError('the write names more than RLD_VAR')
    refs = [(at + 36, RLD_VAR), (at + len(w) + 36, RLD_BACK)]
    if SL.N.join(SL.N.split(out)) != out or not out.endswith(SL.END):
        raise ValueError('FT_RCRLD does not split into records')
    return out, refs


def ft4():
    """\\fpSup\\RESCUS's file list for loader v4: v4 SupManager's page
    (manage_page.build_manage(v4=True): slot 0 under the title row, six files or
    fewer do not page, the header lights on the tab bar) with its variables
    RC_ for SM_, and the title bound to RC_Header."""
    import build_fp4 as F4
    import build_ft6 as FT
    img, pool = F.stock_pool()
    header = M.manager_header

    def counted_header(pg, title_text='SupManager', **kw):
        header(pg, title_text, **kw)
        title, field = next((r, o) for r, o, t in pg.refs if t == title_text)
        pg.refs = [(r, o, t) for r, o, t in pg.refs if r is not title or o != field]
        F.put(title, field, 0); title[field + 4] = 0
        owner = F.u32(title, 20)
        pg.bind(pg.seq, owner, V4_HEADER, F.u32(title, 24), 'text')
        pg.added.append(pg.seq[F.by_object(pg.seq)[owner][-1]])
    try:
        M.manager_header = counted_header
        page, refs, row0 = M.build_manage(img, pool, v4=True)
    finally:
        M.manager_header = header
    names = {n for _t, n in FT.variables() + F4.supmgr_extra()}
    refs = [(o, rc_name(t) if t in names else t) for o, t in refs]
    variables = v4_vars(row0)
    declared = {n for _t, n, _v in variables}
    for _o, t in refs:
        if t.startswith(('FT_', 'RC_')) and t not in declared and not t.startswith('FT_LOGO') and t != M.GO_VAR:
            raise ValueError(f'the page names {t}, which is not declared')
    rld = reload_page(img, pool)
    trans = ((V4_PAGE, V4_HOME, 'Return'),) + F4.open_transitions(V4_PAGE) + \
        (('B2_5', RLD_PAGE, RLD_REQUEST), (RLD_PAGE, 'B2_5', RLD_BACK))
    data, info = F4.ft4_file([(V4_PAGE, (bytes(page), refs)), (RLD_PAGE, rld)], trans,
                             V4_MACHINE, variables, v4_texts())
    return data, dict(info, page=V4_PAGE, variables=len(variables), row0=row0)
