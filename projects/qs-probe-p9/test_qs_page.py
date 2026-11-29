#!/usr/bin/env python3
"""The QS container stage 2 (the Quick Set page) on the real ARM bytes, offline.

The real v4 core loads the real QSContainer_v0.2.0.BIN and QSTest_v0.2.0.BIN
against the real firmware image (test_qsct's camera).  The container's record
layer is entered at the real hooked FUN_c05e6400 for EVERY record of the stock
QS_CINE page, in order, with a reader {+4 position, +0x24 base}; what it hands
the parser (the stub at C05E6404 records it) is the page the GUI would build.
The tests judge that stream with qs_page_data.Model, the playback model also
run on the stock page (where it reproduces the 2026-10-29 live bug), so a
check means "this data, played this way".

Python models (declared, not the firmware): the parser body after its first
instruction, the resource cache's v2/v3 (record the call; v3 with the cache
empties it), the UI app's variable registry / subscription / post queue
(uishare tab test_ft6), FUN_c05666a0's QS state (+0xBC = the focused tile's
internal id), the settings getters.  What emulation cannot show: the GUI
building the page (objects, drawing, timing) -- see README "not verified".

    cd projects/qs-container && python3 -B -m unittest test_qs_page
    python3 -B test_qs_page.py --mutate
"""
import os
import pathlib
import struct
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import test_qsct as Q1                     # noqa: E402  (the camera, boot helpers)
import qs_page_data as QP                  # noqa: E402
import editor_data as E                    # noqa: E402

T3, F6 = Q1.T3, Q1.F6
READER2 = F6.FAKE + 0xE000                 # the reader the parser is called with
DESC = F6.FAKE + 0x7800
_, QS_ENTRY, QS_LEN = E.O.resource_set(QP.PAGE)
STOCK = QP.Page()
STOCK_RECS = [STOCK.rec(o) for o, _t, _s in STOCK.recs]
CINE_IDS = sorted({ui for ui, _img in E.csv_rows(0)})
NEW_IDS = list(range(QP.UI_FN0, QP.UI_LAST + 1))
KEY_OBJECTS = ('FR', 'FL', 'BR', 'BL', 'AEL')
SKIP = Q1.SKIP


def info():
    return Q1.cblob()[1]


def text_of(cam):
    """A string field: the stock pool, or a private id (address - 0x80000000)."""
    def text(off):
        if off == 0xFFFFFFFF:
            return None
        if off < E.POOL_LEN:
            return E.pool_str(off)
        return cam.cstr((off + 0x80000000) & 0xFFFFFFFF)
    return text


def parse(cam, offsets=None):
    """Every stock QS_CINE record (or those at `offsets`) through the hooked
    C05E6400: [(stock offset, [records the parser got])]."""
    out = []
    for o, _t, s in STOCK.recs if offsets is None else [(o, None, STOCK.at[o][1]) for o in offsets]:
        cam.parsed.clear()
        cam.put(READER2 + 0x24, Q1.NBU)
        cam.put(READER2 + 4, QS_ENTRY + o)
        cam.call(Q1.REC_PARSE, r0=READER2, thumb=True, sp=T3.STACK - 0x1004)
        assert cam.w(READER2 + 0x24) == Q1.NBU, 'base not put back'
        assert cam.w(READER2 + 4) == QS_ENTRY + o + s, ('position', hex(o))
        out.append((o, [r for _b, _p, r in cam.parsed]))
    return out


def stream(parsed):
    return [r for _o, rs in parsed for r in rs]


SUBS = 7


def _layout():
    """Offsets of the stage-2 fields of struct st (qsct.c), computed the way the
    C lays them out (all u32 / arrays of u32 / char arrays, 4-aligned)."""
    o = Q1._CNT + 4 * 12                                   # past saves..emitted
    o += 4 * 2 + 4 * 4 + 4 * 2 + 4 * 2 + 4 * 2             # fv_result..page_bytes
    o += 4 * 7                                             # struct qsc_api (API 5: open; API 6: timing; API 10: slot)
    fx = 4 * 8 + 4 * 6 * SUBS + 12 * SUBS + 28 * SUBS                # QSC_SUB_MAX (v0.2.2: 7)
    names = {'fx': o}
    o += fx * 16
    for n in ('qs_result', 'qs_ready', 'qs_pre', 'qs_boot', 'qs_inreload', 'qs_reloads',
              'qs_hits', 'qs_foreign', 'qs_entry_bad', 'qs_vars', 'next_qsrec', 'tab_extra'):
        names[n] = o
        o += 4
    names['qs_out'] = o
    o += 4 * 640                                           # 0.0.8test: QT_MAX 640
    names['sub_open'] = o
    o += 4
    names['sub_tile'] = o
    o += 32
    for n in ('keys', 'dials', 'aels', 'opens', 'closes', 'adjusts', 'locked', 'posts'):
        names[n] = o
        o += 4
    names['g_last'] = o
    names['t_sel'] = o + 4 * 8
    o += 4 * 8 + 4 * 8 * 4                                 # g_last, t_sel
    for n in ('menus', 'focus_calls', 'guid_sets', 'qs_fresh', 'sub_home', 'focus', 'fb_last', 'arw_last',
              'foot_on'):
        names[n] = o
        o += 4
    o += 4 * QP.N_SLOT * len(QP.FOOT_ROLES)                # f_sel
    names['txt'] = o                                       # txt[8][N_ROLE 4][2][512]
    o += 8 * 4 * 2 * 512 + QP.N_SLOT * len(QP.FOOT_ROLES) * 2 * 64   # txt, ftxt (FT_BYTES 64)
    o += 4                                                 # next_guid
    o += 4 * 16 * 3                                        # xfine, leave_fn, leave_arg (v0.2.2)
    for n in ('n_leave', 'fine_on', 'fines', 'leaves', 'rears', 'foot_pitch'):
        names[n] = o
        o += 4
    # qs_active .. standalone, editor_row[NCSV][QSC_MAX], sblur[QSC_MAX][QSC_SUB_MAX], blur_*, tm[12], the two lock
    # widths, go_*, dh_* -- then 0.0.4test's three words (test_state_tail_is_where_the_layout_says)
    names['qs_active'] = o
    o += 4 * 4 + 4 * 4 * 16 + 4 * 16 * 7 + 4 * 4 + 4 * 12 + 4 * 8 + 4 * 8 + 4 * 6 + 4 * 2
    for n in ('deferred', 'retry', 'retries', 'retry_run', 'guid1_held', 'guid1_stock', 'guid1_backs', 'rt_seq'):
        names[n] = o
        o += 4
    names['mk_seen'] = o
    o += 4 * 8
    names['mk_total'] = o
    o += 4
    # 0.0.8test: the CINE 8-slot table (qsct.c, appended): tbl_on, tbl_from, tbl[8], tbl_key[8][4], rec2[43],
    # site_at / site_next / site_ours / site_stock [8 each], tbl_dropped
    for n, size in (('tbl_on', 1), ('tbl_from', 1), ('tbl', 8), ('tbl_key', 32), ('rec2', 43), ('site_at', 8),
                    ('site_next', 8), ('site_ours', 8), ('site_stock', 8), ('tbl_dropped', 1),
                    ('csv_added', 4), ('csv_taken', 4), ('frm_posted', 8), ('big_cut', 1),
                    ('dbg_tile', 1), ('dbg_len', 1), ('dbg_char', 1), ('dbg_glyph', 1), ('dbg_shown', 1), ('dbg_buf', 128),
                    ('early_done', 1), ('early_built', 1), ('early_dropped', 1), ('collected', 1), ('emit_sets', 1),
                    ('api_slots', 1), ('ft_ui', 1), ('ft_sets', 1), ('ft_resets', 1)):
        names[n] = o
        o += 4 * size
    names['end'] = o
    return names


LAYOUT = _layout()


def st(cam, name):
    v = cam.w(cam.st() + LAYOUT[name])
    return v - (1 << 32) if name == 'sub_open' and v >> 31 else v


def ready(**kw):
    c = Q1.std(**kw)
    c.layout()
    return c


def set_cine(cam, slots):
    """The user picks `slots` (internal ids) in the editor: its write site C04AC860 (MenuAction_w71c1 v219), slot by
    slot.  0.0.8test: in CINE with the table on, the picks go into QS-Share's table, not the settings (before: the
    test wrote the settings RAM directly -- the 0.0.7test design, where ids >= 54 lived there)."""
    for k, v in enumerate(slots):
        cam.site_write(Q1.W_SITE, v, k)


def table(cam):
    """QS-Share's CINE 8-slot table (0.0.8test)"""
    return [cam.w(cam.st() + LAYOUT['tbl'] + 4 * k) for k in range(8)]


def press(cam, code, focus):
    """A keyEvent of ours wrote QSC_Key = code while tile `focus` (internal) is focused."""
    cam.put(Q1.QSOBJ + 0xBC, focus)
    cam.posts.clear()
    cam.notify('QSC_Key', code)
    return list(cam.posts)


def texts(cam):
    """The QSC_ variables as posted; 0.0.8test: a tile's texts are no longer posted (QSC_L/V/S/Y<k> stay ' '): they are
    the buffers of the selection QSC_F<k> shows (our value group keys them by private id) -- QSC_L<k> the title, QSC_V<k>
    the value (Digits' plain text), QSC_S<k> the small line (font_S glyph markup), QSC_Y<k> ' ' (no yellow since
    0.0.8test: Bei 2026-11-26, yellow -> grey, one small line)."""
    out = {n: v[1] for n, v in cam.vars.items() if n.startswith('QSC_')}
    if Q1.CNAME not in Q1.T.blocks(cam):                   # an older container (test_api8's deployed ones): as posted
        return out
    for k in range(8):
        if not cam.w(cam.st() + LAYOUT['frm_posted'] + 4 * k):
            continue
        sel = cam.w(cam.st() + LAYOUT['t_sel'] + 16 * k)
        for role, r in (('L', 0), ('V', 1), ('S', 2), ('Y', 3)):
            out[f'QSC_{role}{k + 1}'] = cam.cstr(cam.st() + LAYOUT['txt'] + ((k * 4 + r) * 2 + sel) * 512, 512)
        out[f'QSC_Sraw{k + 1}'] = out[f'QSC_S{k + 1}']           # the markup as the buffer holds it
        out[f'QSC_S{k + 1}'] = plain(out[f'QSC_S{k + 1}'])     # read back to characters (tests compare text)
    return out


# --------------------------------------------------------------------------------
@SKIP
class Layer(unittest.TestCase):
    """The record layer: what the parser is fed, and that it is the reference."""

    @classmethod
    def setUpClass(cls):
        cls.cam = ready()
        cls.parsed = parse(cls.cam)
        cls.model = QP.Model(stream(cls.parsed), text_of(cls.cam))

    def test_collected_and_built(self):
        c = self.cam
        self.assertEqual(st(c, 'qs_result'), 0)
        self.assertEqual(st(c, 'qs_ready'), 1)
        self.assertEqual(st(c, 'qs_vars'), len(QP.NAMES))
        self.assertEqual({n for n in c.vars if n.startswith('QSC_')}, set(QP.NAMES))
        for k, n in enumerate(QP.NAMES):
            self.assertEqual(c.vars[n][0], 0 if k in QP.INT_NAMES else 2, n)
        for n in FRAME_VARS:                                       # 0.0.19test: per-id frames registered -1
            self.assertEqual(c.vars[n][1], QP.FRAME_RESET, n)
        self.assertEqual([n for _o, n, _f in c.subs if n.startswith('QSC_')], ['QSC_Key'])

    def test_untouched_records_pass_as_they_are(self):
        targets = set(info()['qs']['targets'])
        n = 0
        for o, rs in self.parsed:
            if o not in targets:
                self.assertEqual(rs, [STOCK.rec(o)], hex(o))
                n += 1
        self.assertEqual(n, len(STOCK.recs) - len(targets))
        self.assertEqual(st(self.cam, 'qs_hits'), len(targets))

    def test_the_camera_builds_what_the_reference_builds(self):
        """qsct.c's engine against qs_page_data.apply_table, every target, with
        the boot's private ids and the clients' looks."""
        c = self.cam
        blob = Q1.cblob()[0]
        qs = info()['qs']
        tab = blob[info()['qs_off']:]
        names_at = c.block_of(Q1.CNAME) + info()['names_off']
        looks = QP.qs_icon_looks(info()['icons'])
        values = {(QP.P_STR, k): names_at + 12 * k - 0x80000000 for k in range(len(QP.NAMES))}
        values[(QP.P_GO, 0)] = c.block_of(Q1.CNAME) + info()['go_text_off'] - 0x80000000   # v0.3.7: the go request
        for k in range(8):                                     # 0.0.8test: the tile text buffers txt[k][role][sel]
            for role in range(4):                              # 0.0.10test: + the yellow small line
                for sel in range(2):
                    values[(QP.P_TXT, k * 8 + role * 2 + sel)] = (c.st() + LAYOUT['txt'] + ((k * 4 + role) * 2 + sel) * 512
                                                                - 0x80000000)
        icons = [info()['icons'].index(n) for n in ('menu_crop', 'menu_lock')]
        default = info()['icons'].index(E.DEFAULT_ICON)
        for i in range(16):
            ic = icons[i] if i < 2 else default
            for sel in range(4):
                values[(QP.P_LOOK, i << 2 | sel)] = looks[ic][sel]
        want = QP.apply_table(tab, qs, STOCK.rec, values)
        got = {o: b''.join(rs) for o, rs in self.parsed if o in want}
        self.assertEqual(set(got), set(want))
        for o in want:
            self.assertEqual(got[o], want[o], hex(o))

    def test_header_budget_covers_the_page(self):
        """Record 0 (0x10002): object and component counts equal the stream's,
        the pair / prop / key budgets keep the stock invariants and cover every
        group's pairs; each touched object's local / group / child counts are
        what the stream holds (the stock page satisfies the same checks)."""
        sizes = []
        for recs in (STOCK_RECS, stream(self.parsed)):
            m = QP.Model(recs, text_of(self.cam))
            h = recs[0]
            from ui import rows as R
            comps, arrays = R.header_layout(h)
            arr = [[E.be(h, cnt + 4 + 4 * i) for i in range(w * E.be(h, cnt))] for cnt, _e, w in arrays]
            kinds = {E.pool_str(E.be(h, c - 4)): E.be(h, c) for c in comps}
            self.assertEqual(E.be(h, 8), len(m.objs))
            count = {}
            for r in recs:
                t = E.be(r, 0)
                if t in (QP.T_COMP, QP.T_DRAW, QP.T_EVENT, QP.T_ACTION, QP.T_CTRL, 0x10007, 0x10008):
                    n = m.text(E.be(r, 8))
                    count[n] = count.get(n, 0) + 1
            for name, n in count.items():
                self.assertEqual(kinds[name], n, name)
            groups = [g for gs in m.groups.values() for g in gs]
            self.assertEqual(sum(arr[0][2::3]), len(arr[1]))
            self.assertEqual(kinds['animationClip'], len(arr[1]))
            self.assertEqual(sum(arr[1]), len(arr[2]))
            self.assertEqual(len(arr[0]) // 3, len(groups))
            self.assertGreaterEqual(len(arr[1]), sum(len(g['pairs']) for g in groups))
            sizes.append({oid: (o['n_local'] - len({E.be(m.recs[i], QP.LOCAL[E.be(m.recs[i], 0)])
                                                    for i in m.own.get(oid, []) if E.be(m.recs[i], 0) in QP.LOCAL}),
                                o['n_children'] - len(m.children(oid)), o['n_groups'] - len(m.groups.get(oid, [])))
                          for oid, o in m.objs.items()})
        stock, ours = sizes
        for oid, d in ours.items():               # every object's counts relate to its records as in stock
            self.assertEqual(d, stock.get(oid, (0, 0, 0)), oid)

    def test_no_record_shared_with_the_res_custom_qs_recipe(self):
        """Nested layers pass each other's copies: a record both serve would lose
        an edit.  The recipe's 171 QS_CINE records and ours are disjoint."""
        theirs = QP.shared_recipe_records(STOCK)
        self.assertGreater(len(theirs), 100)
        self.assertEqual(set(info()['qs']['targets']) & theirs, set())

    def test_new_local_ids_are_unique_per_object(self):
        """components, draws, events and clips share an object's local numbering (fp-native-ui §8b: a collision hangs
        the camera; stock QS_CINE: no overlap in any of its 955 objects).  0.0.11test: draws and controls are in it too --
        <= 0.0.10test checked events and clips only, and the member's drawText 3 / 4 sat on its clips 3 / 4 (0.0.9test:
        the colour clip lost -- white small lines, SS3672; 0.0.10test: our group's clip lost -- an empty member, SS3673).
        (Stock does not keep every local below n_local -- 367 objects do not -- so that is not checked.)"""
        m = self.model
        for oid in m.objs:
            seen = {}
            for i in m.own.get(oid, []):
                t = E.be(m.recs[i], 0)
                if t in QP.LOCAL:
                    lid = E.be(m.recs[i], QP.LOCAL[t])
                    self.assertNotIn(lid, seen, (oid, lid))
                    seen[lid] = i


@SKIP
class KeyClips(unittest.TestCase):
    """The live bug: after a stock tile, our tile's dial / AEL ran the previous
    tile's handler.  For every new id, after every stock or new id, the only
    live keyEvent in FR / FL / BR / BL / AEL is ours, writing QSC_Key."""

    @classmethod
    def setUpClass(cls):
        cls.cam = ready()
        cls.model = QP.Model(stream(parse(cls.cam)), text_of(cls.cam))
        cls.stock = QP.Model(STOCK_RECS, E.pool_str)

    def active(self, m, name, seq):
        t = m.frame_after(lambda u: m.key_gate(name, u), seq)
        return {m.key_name(name, l) for l in m.active_keys(name, t)}, t

    def test_the_model_reproduces_the_live_bug_on_the_stock_page(self):
        m = self.stock
        self.assertEqual(self.active(m, 'FR', [20, 49])[0], {'19'})        # FORMAT -> ours: FORMAT changed
        self.assertEqual(self.active(m, 'FR', [21, 49])[0], {'20'})        # RES -> ours: resolution 2 -> 3
        self.assertEqual(self.active(m, 'AEL', [20, 49])[0], {'19'})       # ... and AEL would open B2_5
        self.assertFalse(m.dial_admits(49))
        self.assertEqual(self.active(m, 'FR', [48, 49])[0], {'48'})       # the headphone tile before

    def test_only_our_key_event_is_live_on_every_new_id(self):
        m = self.model
        codes = info()['qs_notes']['codes']
        for name in KEY_OBJECTS:
            ours = None
            for x in NEW_IDS:
                for prev in CINE_IDS + NEW_IDS:
                    names, t = self.active(m, name, [prev, x])
                    self.assertEqual(t, Fraction(x * 100, 3), (name, prev, x))       # applied: nothing stale
                    self.assertEqual(names, {'QSC_Key'}, (name, prev, x))
                obj, clip = m.key_clip(name)
                lid, = m.active_keys(name, Fraction(x * 100, 3))
                ours = lid
            acts = m.key_actions(name, ours)
            self.assertEqual(acts, [('controlAppVariable', {'destination-variable': 'QSC_Key',
                                                            'value': str(codes[name])})], name)
        self.assertEqual(codes, {'FR': 1, 'FL': 2, 'BR': 4, 'BL': 3, 'AEL': 5})   # v0.2.2: the rear dial 3 / 4

    def test_stock_ids_keep_their_key_events(self):
        for name in KEY_OBJECTS:
            for s in CINE_IDS:
                self.assertEqual(self.active(self.model, name, [s])[0], self.active(self.stock, name, [s])[0],
                                 (name, s))

    def test_headphone_closing_key(self):
        """keyEvent '48' (the headphone volume) is on at 48 and off from 49 on;
        in stock its key is still 1 at t(49) (no closing key)."""
        for name in ('FR', 'FL', 'BR', 'BL'):
            _obj, clip = self.stock.key_clip(name)
            lid48 = [l for l in (p.c for p in clip.props) if self.stock.key_name(name, l) == '48'][0]
            p = [p for p in clip.props if p.c == lid48][0]
            self.assertEqual(QP.prop_value_at(p, Fraction(49 * 100, 3)), 1)
            _obj, clip = self.model.key_clip(name)
            p = [p for p in clip.props if p.c == lid48][0]
            self.assertEqual(QP.prop_value_at(p, Fraction(48 * 100, 3)), 1)
            for x in NEW_IDS:
                self.assertEqual(QP.prop_value_at(p, Fraction(x * 100, 3)), 0, (name, x))

    def test_dial_range_and_dial_on(self):
        m = self.model
        self.assertTrue(all(m.dial_admits(x) for x in NEW_IDS))
        self.assertFalse(m.dial_admits(73))
        dial = m.named('DialKeyEvent')
        hits = []
        for oid, o in m.objs.items():
            for lid, i in m.events(oid, 'appVariableChangeEvent').items():
                v = m.values(i)
                if v.get('variable-name') == 'QS_QSMode' and v.get('range-lowerlimit-value') == 49.0:
                    acts = [m.values(a) for a in m.actions(oid, lid)]
                    if any(a.get('animationset') == 'Dial' for a in acts):
                        hits.append((oid, acts))
        self.assertEqual(len(hits), 1)
        _oid, acts = hits[0]
        self.assertEqual(len(acts), 2)
        self.assertEqual((acts[0]['animationset-owner'], acts[0]['animationset'], acts[0]['interval']),
                         (dial, 'Dial', 'ON'))
        # 0.0.7test: QS_AELbtn <- 1 on our ids from the page, as a stock holder writes it (was qsct.c v0.3.2..0.0.6)
        self.assertEqual((acts[1]['destination-variable'], acts[1]['value']), ('QS_AELbtn', '1'))


@SKIP
class Tiles(unittest.TestCase):
    """Drawing: every tile, every new id (the data; the GUI's drawing itself is
    not emulated)."""

    @classmethod
    def setUpClass(cls):
        cls.cam = ready()
        cls.model = QP.Model(stream(parse(cls.cam)), text_of(cls.cam))
        cls.stock = QP.Model(STOCK_RECS, E.pool_str)

    def tile(self, m, k):
        root = m.named(f'QS_CINE{k}')
        return root, m.named('Icon01', root), m.named('Icon02', root)

    def test_every_tile_applies_every_new_id(self):
        for k in range(1, 9):
            for m, want in ((self.model, True), (self.stock, False)):
                root, i1, i2 = self.tile(m, k)
                for x in NEW_IDS:
                    var = f'MV_QSMENU_QS{k}'
                    for o, g in ((i1, 'Icon01_CINE'), (i2, 'Icon02')):
                        self.assertEqual(m.event_admits(o, var, x) and m.interval_admits(o, g, x), want, (k, x, g))

    def test_icon_look_and_icon02_hidden(self):
        m = self.model
        looks = dict(zip(info()['icons'], QP.qs_icon_looks(info()['icons'])))
        for k in range(1, 9):
            _root, i1, i2 = self.tile(m, k)
            g1 = m.group(i1, 'Icon01_CINE')
            (ob, cid), = [p for p in g1['pairs'] if p[0] == i1]
            for x, icon in ((49, 'menu_crop'), (50, 'menu_lock'), (51, E.DEFAULT_ICON)):
                t = Fraction(x * 100, 3)
                got = (m.prop_at(ob, cid, 'image', 0, t),) + tuple(
                    QP.f32(m.prop_at(ob, cid, n, d, t)) for n, d in (('rect', 2), ('size', 0), ('position', 0)))
                self.assertEqual(got, looks[icon], (k, x))
            for x in range(QP.UI_SUB0, QP.UI_LAST + 1):
                t = Fraction(x * 100, 3)
                self.assertEqual(m.prop_at(ob, cid, 'size', 0, t), 0.0)
                self.assertEqual(m.prop_at(ob, cid, 'rect', 2, t), 0.0)
            # 0.0.7test: Icon02 itself is never hidden (no pair of its own in any group, as in stock)
            for gs in m.groups.values():
                for g in gs:
                    self.assertNotIn(i2, [ob for ob, _c in g['pairs']], (k, g['group']))

    def test_stock_ids_draw_as_before(self):
        """Every prop of the tiles' id groups, the footer and the key groups at
        every stock id: as stock."""
        groups = []
        for k in range(1, 9):
            for nm in ('Icon01', 'Icon02'):
                o = self.stock.named(nm, self.stock.named(f'QS_CINE{k}'))
                groups.append((o, 'Icon01_CINE' if nm == 'Icon01' else 'Icon02'))
        groups.append((self.stock.named('QSMode'), 'Footer'))
        for name in ('FR', 'FL', 'BR', 'BL'):
            groups.append((self.stock.named(name, self.stock.named('DialKeyEvent')), name))
        groups.append((self.stock.named('Button', 1), 'Btn'))
        for owner, g in groups:
            for pair in self.stock.group(owner, g)['pairs']:
                if pair not in self.stock.clips:
                    continue
                sc, mc = self.stock.clips[pair], self.model.clips[pair]
                for p in sc.props:
                    q = [x for x in mc.props if x.c == p.c and x.name == p.name and x.dim == p.dim]
                    self.assertEqual(len(q), 1)
                    for x in CINE_IDS:
                        t = Fraction(x * 100, 3)
                        self.assertEqual(QP.prop_value_at(q[0], t), QP.prop_value_at(p, t), (pair, p.name, x))

    def test_one_object_of_ours_per_tile(self):
        """0.0.8test step 3 (Bei 2026-11-26): inside a tile exactly one object of ours -- the small-line member, a child
        of Icon02 (a member of the shared value set, like TC / HeadphoneVol): hidden at build, drawText 1 = the small
        line (grey), drawText 2 = a text title, no binding event (its texts are keys of our value group), its title
        colour a pair of the tile's Color group.  (<= 0.0.7test: six -- T1's four texts and two lock images.)"""
        m = self.model
        for k in range(1, 9):
            root, i1, i2 = self.tile(m, k)
            sub, grew = {root}, True
            while grew:
                grew = False
                for i, o in m.objs.items():
                    if o['parent'] in sub and i not in sub:
                        sub.add(i)
                        grew = True
            mine = sorted(i for i in sub if i not in self.stock.objs)
            self.assertEqual(len(mine), 1, k)
            oid = mine[0]
            self.assertEqual((m.objs[oid]['name'], m.objs[oid]['parent']), (QP.SMALL_NAME, i2))
            self.assertEqual(m.objs[i2]['n_children'], self.stock.objs[i2]['n_children'] + 1)
            base, = m.comps(oid, 'objectBase')
            self.assertEqual(m.values(base)['is-visible'], 0)
            dts = {E.be(m.recs[i], 24): m.values(i) for i in m.comps(oid, 'drawText')}
            self.assertEqual(sorted(dts), [1, 2, 3, 4])                    # 0.0.9test: + the value; 0.0.10: + yellow
            for local, role in QP.MEMBER_TEXTS:
                self.assertEqual((struct.unpack('>4f', dts[local]['rect']), dts[local]['font-size']),
                                 (QP.TEXT_RECT[role], QP.TEXT_SIZE[role]), (k, role))
                self.assertEqual(dts[local].get('color'), QP.SMALL_RGBA.get(role), (k, role))   # small: their own colour
            self.assertEqual(QP.TEXT_RECT['V'][1], 96.0)                    # the value high, as stock tiles with a small line
            self.assertEqual(m.events(oid), {})
            self.assertIn((oid, QP.CLIP_COLOR), m.group(root, 'Color')['pairs'])
            # the colours: the tile Color clip for the title and the value; the small lines their own field (0.0.10test:
            # the Color clip times 0.62 left the 0.0.9test small line white on the camera, SS3671/72)
            self.assertEqual({p.c for p in m.clips[(oid, QP.CLIP_COLOR)].props}, {2, 3})
            g1 = 1.0 * 0.62 * 255
            self.assertEqual(QP.SMALL_RGBA['S'] >> 24, round(g1) & 0xFF)


@SKIP
class Release(unittest.TestCase):
    """The QS layout the cache parsed before us is let go once, after a load of
    another layout, with the cache object (ogc_qslay's rule)."""

    def test_released_once_after_another_layout(self):
        c = ready()
        self.assertEqual(c.rcache_calls, [('RC_V3', Q1.RCACHE), ('RC_V2', Q1.RCACHE)])
        self.assertEqual(st(c, 'qs_reloads'), 1)
        c.put(Q1.RCACHE + 4, Q1.QSLAY)                         # the cache took it again
        c.layout()
        self.assertEqual(len(c.rcache_calls), 2)

    def test_not_cached_counts_as_parsed_fresh(self):
        """Fix 6 (live 2026-10-29: reparse 0 but hits 114): when the cache does not hold the QS layout
        any more (it holds whatever page loaded last), there is nothing to let go -- the next QS open
        parses through us anyway.  qs_fresh counts that case; qs_reloads stays 0."""
        c = Q1.std(prepare=lambda cam: cam.put(Q1.RCACHE + 4, 0))
        c.layout()
        self.assertEqual((st(c, 'qs_reloads'), st(c, 'qs_fresh')), (0, 1))
        self.assertEqual(c.rcache_calls, [])
        c.layout()
        self.assertEqual(st(c, 'qs_fresh'), 1)                  # once

    def test_not_while_it_is_the_one_loading(self):
        c = Q1.std()
        c.call(Q1.LAY_SITE, r0=Q1.QSLAY, thumb=True, sp=T3.STACK - 0x1004)
        self.assertEqual(c.rcache_calls, [])
        c.layout()
        self.assertEqual(len(c.rcache_calls), 2)

    def test_not_when_someone_else_holds_it(self):
        c = Q1.std(prepare=lambda cam: cam.put(Q1.QSTREE + 0xC, 2))
        c.layout()
        self.assertEqual(c.rcache_calls, [])

    def test_not_when_the_layer_did_not_build(self):
        def poke(cam):                                         # a target QS record changed in place
            o = info()['qs']['targets'][2]
            a = STOCK.addr + o + 9
            cam.mu.mem_write(a, bytes([cam.mu.mem_read(a, 1)[0] ^ 1]))
        c = Q1.std(prepare=poke)
        c.layout()
        self.assertNotEqual(st(c, 'qs_result'), 0)
        self.assertEqual(st(c, 'qs_ready'), 0)
        self.assertEqual(Q1.stw(c, Q1.ST_N), 0)                # no function offered at all
        self.assertEqual(Q1.st_word(c, 'freeze'), 6)
        self.assertEqual(c.rcache_calls, [])
        self.assertEqual(stream(parse(c, [STOCK.recs[1][0]])), [STOCK.rec(STOCK.recs[1][0])])

    def test_before_collection_every_record_passes(self):
        c = Q1.std()
        o = info()['qs']['targets'][0]
        self.assertEqual(stream(parse(c, [o])), [STOCK.rec(o)])

    def test_another_layers_copy_passes(self):
        c = ready()
        o = info()['qs']['targets'][3]
        copy = F6.FAKE + 0x20000
        c.mu.mem_write(copy, STOCK.rec(o))
        c.parsed.clear()
        c.put(READER2 + 0x24, copy - (QS_ENTRY + o))
        c.put(READER2 + 4, QS_ENTRY + o)
        c.call(Q1.REC_PARSE, r0=READER2, thumb=True, sp=T3.STACK - 0x1004)
        self.assertEqual([r for _b, _p, r in c.parsed], [STOCK.rec(o)])
        self.assertEqual(st(c, 'qs_foreign'), 1)


# the glyph markup the container writes, back to text (build_qsct.GLYPHS)
_MARK = {}
_UNIT_TEXT = {1: 'mm', 2: 'cm', 3: 'm', 4: 's', 5: 'min', 6: 'h', 7: 'MB', 8: 'GB', 9: 'TB', 10: 'm', 11: '°', 12: '±'}
for _font in Q1.Q.GLYPHS:
    for _c, _n in _font.items():
        _MARK[f'<!{_n},CENTER>'] = '×' if _c == 128 else _UNIT_TEXT[_c] if _c in _UNIT_TEXT else chr(_c)


def plain(t):
    """A posted text with every glyph image back to its character."""
    import re
    return re.sub(r'<![A-Za-z0-9_]+,CENTER>', lambda m: _MARK.get(m.group(0), m.group(0)), t)


def big(text):
    """The value as tile buffer V holds it: inline font_menu_LB glyph markup (the member's drawText 3, 0.0.9test; as
    0.0.4..0.0.7test's text objects; 0.0.8test gave Digits plain text -- SS3670: no letters / x there)."""
    inv = {}
    for mk, ch in _MARK.items():
        if mk.startswith('<!font_menu_LB'):
            inv[ch] = mk
    return ''.join(inv.get(ch, ch) for ch in text)


def small(text):
    inv = {}
    for mk, ch in _MARK.items():
        if mk.startswith('<!font_menu_SB'):
            inv[ch] = mk
    return ''.join(inv.get(ch, ch) for ch in text)


# 0.0.19test: the strip's frames are per id of ours (QSC_W/K/B<ui>), posted while the focus is on ui, -1 otherwise
FRAME_VARS = tuple(f'QSC_{r}{ui}' for r in 'WKB' for ui in range(QP.UI_FN0, QP.UI_LAST + 1))


def frames(cam):
    """(pitch, shown, box) frames of the id the container holds frames for (its ft_ui), None: none (a stock id)"""
    ui = st(cam, 'ft_ui')
    if not ui:
        return None
    v = cam.vars
    return tuple(v[f'QSC_{r}{ui}'][1] for r in 'WKB')
SLOTS = [(8 - 5 + 2 * q) for q in range(5)]              # QS Test A's five options: slots 3, 5, 7, 9, 11


def grid(cam, q):
    """0.0.17test: stock footer slot q's place on v0.2.1's 64 px grid (centre 64 (j + 1)), from the posted frames:
    the flex box centres the QSC_FK shown slots, 64 QSC_FW px each, so slot q's centre is 512 + 32 p (2 q + 1 - m)
    (StripLayout checks that geometry on the page data)."""
    p, m, _b = frames(cam)
    twice = 14 + p * (2 * q + 1 - m)
    assert twice % 2 == 0 and q < m, (p, m, q)
    return twice // 2


def box_grid(cam):
    """the stock cursor's place on the 64 px grid (FB: its centre at 32 FB px), BOX_NONE when off or at a stock id"""
    fr = frames(cam)
    fb = fr[2] if fr else QP.FB_NONE
    if fb in (QP.FB_STOCK, QP.FB_NONE):
        return QP.BOX_NONE
    assert fb % 2 == 0, fb
    return fb // 2 - 1


def foot(cam):
    """{grid place: (label, small, approx)} of the non-blank footer slots, and the box (the label: top or, v0.2.3,
    centred when the option has no second line)."""
    v = texts(cam)
    out = {}
    for q in range(QP.STOCK_SLOTS):
        lab = v[f'QSC_FL{q}'] if v[f'QSC_FL{q}'] != ' ' else v[f'QSC_FP{q}']
        x = (lab, v[f'QSC_FS{q}'], v[f'QSC_FY{q}'])
        if x != (' ', ' ', ' '):
            out[grid(cam, q)] = x
    for q in range(QP.STOCK_SLOTS, QP.N_SLOT):                 # never posted
        assert all(v[f'QSC_{r}{q}'] == ' ' for r in QP.FOOT_ROLES), q
    return out, box_grid(cam)


@SKIP
class StrBuf(unittest.TestCase):
    """0.0.4test: the GUI's 0x400-byte pending-text arena (firmware FUN_c055ee50: a text post that does not fit is
    dropped).  The harness models it (test_qsct.Cam.strbuf_on): a text the GUI would drop is held back -- not posted,
    not noted as posted.  0.0.7test: the retry is a post of QSC_Rt; the GUI runs our page object's event on it, whose
    page write of QSC_Key <- 7 calls qc_key (Cam.gui_events: a declared model, each link camera-shown elsewhere).
    Our own post of QSC_Key never calls qc_key (camera: C0593F30 is silent) -- Cam.notify refuses to pretend it does.
    No reserve (0.0.5test's GUI_STRBUF_STOCK removed until the retry is seen working)."""
    SLOTS = (21, 54, 23, 25, 39, 9, 55, 19)

    # 0.0.8test: a tile's texts are no longer text posts (buffers keyed by our value group, the frame QSC_F<k> an int
    # post): the arena matters for the footer's texts only -- these tests use the focused tile's option strip.

    def focused(self, room=None):
        c = ready()
        set_cine(c, self.SLOTS)
        c.put(Q1.QSOBJ + 0xBC, 54)                                               # QS opens on QS Test A
        if room is not None:
            c.strbuf_on()
            c.put(Q1.STRBUF_AT + Q1.STRBUF_USED, Q1.STRBUF_MAX - room)
        c.posts.clear()
        c.layout()
        return c

    def test_no_blank_posts_at_the_first_layout(self):
        c = Q1.std()
        c.posts.clear()
        c.layout()
        self.assertEqual([n for n, v in c.posts if n.startswith('QSC_') and v == ' '], [])
        self.assertEqual(st(c, 'qs_ready'), 1)
        set_cine(c, self.SLOTS)
        c.posts.clear()
        c.layout()
        self.assertEqual([x for n, x in c.posts if n == 'QSC_F2'], [2])          # the frame of the new buffers
        self.assertEqual([n for n, _x in c.posts if n[:5] in ('QSC_L', 'QSC_V', 'QSC_S', 'QSC_Y')], [])
        self.assertEqual(texts(c)['QSC_V2'], big('N=0'))

    def test_held_back_then_posted_through_the_page_event(self):
        c = self.focused(room=0)
        self.assertEqual(c.dropped, [])
        self.assertEqual(foot(c)[0], {})                                         # every footer text held back
        self.assertEqual([x for n, x in c.posts if n == 'QSC_Rt'], [1])         # one retry asked for
        self.assertNotIn(7, [x for n, x in c.posts if n == 'QSC_Key'])          # never by posting the key itself
        self.assertEqual(c.w(c.st() + LAYOUT['retry']), 1)
        self.assertEqual(texts(c)['QSC_V2'], big('N=0'))                        # the tiles: not text posts
        c.gui_cycle()
        c.posts.clear()
        self.assertEqual(c.gui_events(), 1)                                      # the page event -> qc_key
        self.assertEqual({j: x[0] for j, x in foot(c)[0].items()}, dict(zip(SLOTS, ['C0', 'C1', 'C2', 'C3', 'C4'])))
        self.assertEqual((c.w(c.st() + LAYOUT['retry']), c.w(c.st() + LAYOUT['retries'])), (0, 1))
        self.assertIn(('QSC_Key', 0), c.posts)
        self.assertEqual(c.w(c.st() + LAYOUT['keys']), 0)
        self.assertEqual(c.gui_events(), 0)                                      # nothing more asked

    def test_one_retry_for_a_batch_and_again_while_held(self):
        c = self.focused(room=0)
        self.assertEqual([x for n, x in c.posts if n == 'QSC_Rt'], [1])
        c._rt_seen = c.vars['QSC_Rt'][1]                     # the GUI ran the event (the arena is still as full):
        c.notify('QSC_Key', 7)
        self.assertEqual([x for n, x in c.posts if n == 'QSC_Rt'], [1, 2])   # asked again: a change, so the event runs
        c.gui_cycle()
        c.gui_events()
        self.assertEqual(len(foot(c)[0]), 5)

    def test_the_fit_test_is_the_firmwares(self):
        for room, posted in ((2, True), (1, False)):                             # 'C0': the first text posted
            c = self.focused(room=room)
            self.assertEqual([x for n, x in c.posts if n == 'QSC_FP0'], ['C0'] if posted else [], room)   # stock slot 0
            self.assertEqual(c.dropped, [])

    def test_the_harness_refuses_a_callback_for_our_own_post(self):
        c = ready()
        set_cine(c, self.SLOTS)
        c.layout()
        press(c, 1, 54)                                                          # a page write: fine
        with self.assertRaises(AssertionError):
            c.notify('QSC_Key', 0)                                               # our own reset: no callback exists


@SKIP
class Keys(unittest.TestCase):
    """QSC_Key: the dial on our tiles, AEL's sub-QS, MENU, the texts the tiles show."""

    def boot(self, slots=(21, 54, 23, 25, 39, 9, 55, 19), rec=False):
        c = ready()
        set_cine(c, slots)
        if rec:
            c.put(0xC35A952C, 1)
        c.posts.clear()
        c.layout()                                             # QS opens: a layout load
        return c

    def test_texts_on_qs_open(self):
        c = self.boot()
        v = texts(c)
        self.assertEqual((v['QSC_V2'], v['QSC_L2'], v['QSC_S2']), (big('N=0'), ' ', 'STEP 1'))   # v0.2.2: plain small
        # v0.2.2 (live run 3: CUSTOM filled the tile): wider than VALUE_W in the bold glyphs -> the plain font
        self.assertEqual((v['QSC_V7'], v['QSC_L7'], v['QSC_S7']), ('QS TEST B', ' ', ' '))   # 0.0.8test: upper case
        for k in (1, 3, 4, 5, 6, 8):
            self.assertEqual([v[f'QSC_{r}{k}'] for r in 'LVSY'], [' '] * 4)
        c.posts.clear()
        c.layout()
        self.assertEqual([n for n, _v in c.posts if n.startswith('QSC_') and n not in ('QSC_Arw',) + FRAME_VARS], [])   # unchanged

    def test_value_is_drawn_in_the_stock_bold_glyphs(self):
        """0.0.9test (Bei after SS3670): the value is the stock values' glyph set (font_menu_LB) inline in the member's
        value drawText, characters it lacks stay text; the small line is the client's text in the plain font.  (0.0.8test:
        plain text into Digits -- its drawImageLayout drew boxes for letters / x; the small line in font_S glyphs.)"""
        c = self.boot()
        v = texts(c)
        self.assertEqual(v['QSC_V2'], '<!font_menu_LB_id_N,CENTER>=<!font_menu_LB_0,CENTER>')
        self.assertEqual(plain(v['QSC_V2']), 'N=0')
        self.assertEqual(v['QSC_Sraw2'], 'STEP 1')
        self.assertNotIn('<!font_S', ''.join(str(x) for x in v.values()))

    def test_dial_adjusts_the_focused_function_only(self):
        c = self.boot()
        posts = press(c, 1, 54)                                # FR on QS Test A
        self.assertIn(('QSC_Key', 0), posts)
        self.assertEqual(plain(texts(c)['QSC_V2']), 'N=1')
        press(c, 2, 54)
        press(c, 2, 54)
        self.assertEqual(plain(texts(c)['QSC_V2']), 'N=999')   # wraps
        press(c, 1, 55)                                        # QS Test B: no adjust
        self.assertEqual(plain(texts(c)['QSC_V7']), 'QS TEST B')
        before = texts(c)
        press(c, 1, 23)                                        # a stock tile (RES): nothing of ours
        self.assertEqual({k: v for k, v in texts(c).items() if not k.startswith('QSC_F') and k != 'QSC_Arw'},
                         {k: v for k, v in before.items() if not k.startswith('QSC_F') and k != 'QSC_Arw'})
        self.assertEqual(st(c, 'adjusts'), 3)

    def test_recording_greys_and_locks(self):
        c = self.boot(rec=True)
        self.assertEqual(texts(c)['QSC_G2'], 1)                # A has QSC_F_LOCK_REC
        self.assertEqual(texts(c)['QSC_G7'], 0)
        press(c, 1, 54)
        self.assertEqual(plain(texts(c)['QSC_V2']), 'N=0')
        press(c, 5, 54)
        self.assertEqual(st(c, 'sub_open'), -1)
        self.assertEqual(st(c, 'locked'), 2)
        c.guid(54)
        self.assertEqual(texts(c)['QSC_Arw'], 0)               # locked: no arrows, no hint
        self.assertEqual(c.guid_cur, 0)
        c.put(0xC35A952C, 0)
        c.layout()
        self.assertEqual(texts(c)['QSC_G2'], 0)

    def test_ael_opens_the_sub_qs_with_the_function_on_tile_1_and_returns(self):
        """§10 (Bei 10-29): the function moves to tile 1 (focused), its sub-items follow, the rest
        blank; AEL returns, the focus back on the function's own tile."""
        c = self.boot()
        posts = press(c, 5, 54)
        mv = [(n, v) for n, v in posts if n.startswith('MV_QSMENU')]
        self.assertEqual(mv, [('MV_QSMENU_QS1', 65), ('MV_QSMENU_QS2', 66), ('MV_QSMENU_QS3', 67),
                              ('MV_QSMENU_QS4', 68), ('MV_QSMENU_QS5', 72), ('MV_QSMENU_QS6', 72),
                              ('MV_QSMENU_QS7', 72), ('MV_QSMENU_QS8', 72)])
        self.assertIn(('QS_FocusPos', 0), posts)
        self.assertIn(('QS_QSMode', 65), posts)
        self.assertEqual(c.w(Q1.QSOBJ + 0xBC), 70)
        self.assertEqual(st(c, 'sub_home'), 1)
        v = texts(c)
        self.assertEqual(plain(v['QSC_V1']), 'N=0')                       # tile 1: the function
        self.assertEqual((v['QSC_L2'], plain(v['QSC_V2'])), ('Count', 'N=0'))
        self.assertEqual((v['QSC_L3'], plain(v['QSC_V3'])), ('Toggle', 'OFF'))   # 0.0.8test: upper case
        # API 4: the icon as the value (0.0.9test: the member's value drawText; 0.0.8test had it in the small line)
        self.assertEqual((v['QSC_L4'], v['QSC_V4'], v['QSC_S4']), ('Ratio', '<!menu_select_lock,CENTER>', ' '))
        for k in (5, 6, 7, 8):
            self.assertEqual((v[f'QSC_L{k}'], v[f'QSC_V{k}']), (' ', ' '))
        self.assertEqual(table(c), [21, 54, 23, 25, 39, 9, 55, 19])   # the table unchanged by the sub-QS
        self.assertEqual([c.slot(1, k) for k in range(8)], [0] * 8)    # 0.0.8test: the settings never got the picks
        press(c, 1, 70)                                        # dial on tile 1: the function
        press(c, 1, 71)                                        # dial on "Count"
        press(c, 2, 72)                                        # dial on "Toggle"
        v = texts(c)
        self.assertEqual((plain(v['QSC_V1']), plain(v['QSC_V2']), plain(v['QSC_V3'])), ('N=2', 'N=2', 'ON'))   # 0.0.8test: upper case
        posts = press(c, 5, 72)                                # AEL on a sub tile: back
        self.assertEqual([(n, val) for n, val in posts if n.startswith('MV_QSMENU')],
                         [(f'MV_QSMENU_QS{k + 1}', c.to_ui(v0)) for k, v0 in
                          enumerate([21, 54, 23, 25, 39, 9, 55, 19])])
        self.assertIn(('QS_FocusPos', 1), posts)               # the function's own tile again
        self.assertIn(('QS_QSMode', 49), posts)
        self.assertEqual(c.w(Q1.QSOBJ + 0xBC), 54)
        self.assertEqual(st(c, 'sub_open'), -1)
        v = texts(c)
        # 0.0.8test: tiles 1 / 3 are stock ids again: their buffers are not posted (our frame event is off there and
        # our member hidden by the id group); before, blanks were posted to our text objects
        self.assertNotIn('QSC_F1', [n for n, _x in posts])
        self.assertNotIn('QSC_F3', [n for n, _x in posts])
        self.assertEqual(plain(v['QSC_V2']), 'N=2')

    def test_menu_is_the_stock_one_by_default(self):
        """Live run 3: MENU in the sub-QS returned AND ran the stock MENU (QS closed, the main menu opened).
        v0.2.2 default (MENU_BACK off): the page has no MENU switch (stock MENU everywhere, it closes QS and the
        layout load closes the sub-QS), a code 6 changes nothing, AEL returns."""
        c = self.boot()
        press(c, 5, 54)
        posts = press(c, 6, 71)
        self.assertEqual((st(c, 'sub_open'), st(c, 'closes')), (0, 0))
        self.assertEqual([n for n, _v in posts if n.startswith(('MV_QSMENU', 'QS_'))], [])
        c.layout()                                             # the stock MENU closes QS: a layout load
        self.assertEqual((st(c, 'sub_open'), st(c, 'closes')), (-1, 1))

    def test_leaving_qs_with_the_sub_qs_up_restores_the_layout(self):
        c = self.boot()
        press(c, 5, 54)
        c.posts.clear()
        c.layout()
        mv = [(n, v) for n, v in c.posts if n.startswith('MV_QSMENU')]
        self.assertEqual(len(mv), 8)
        self.assertEqual(st(c, 'sub_open'), -1)
        self.assertNotIn('QS_QSMode', [n for n, _v in c.posts])

    def test_ael_without_sub_items_does_nothing(self):
        c = self.boot()
        posts = press(c, 5, 55)                                # QS Test B
        self.assertEqual([n for n, _v in posts if n.startswith('MV_')], [])
        posts = press(c, 5, 23)                                # a stock tile
        self.assertEqual([n for n, _v in posts if n.startswith('MV_')], [])
        self.assertEqual(st(c, 'opens'), 0)

    def test_the_converter_knows_the_sub_ids(self):
        """The QS GUI turns QS_QSMode (UI) into +0xBC (internal) with the converter: 65..72 <-> 70..77."""
        c = self.boot()
        for x in range(QP.UI_SUB0, QP.UI_LAST + 1):
            self.assertEqual(c.to_int(x), x + 5)
            self.assertEqual(c.to_ui(x + 5), x)

    def test_sub_ids_are_ours_for_the_headphone_guard(self):
        c = self.boot()
        self.assertEqual(c.hp(70), [])
        self.assertEqual(c.hp(77), [])
        self.assertEqual(c.hp(53), [(Q1.SETTINGS, 7, 1)])

    def test_api_2_tables_still_load(self):
        """A client built against API 2 (magic QSF1, 48-byte functions, 16-byte sub-items) keeps working."""
        old = (HERE / 'validation' / 'qstest_v0.2.0.BIN')
        if not old.exists():
            self.skipTest('needs validation/qstest_v0.2.0.BIN (not in every checkout)')
        c = Q1.boot([(Q1.CNAME, Q1.cblob()[0]), ('QSTest_v0.2.0.BIN', old.read_bytes())])
        c.layout()
        set_cine(c, (21, 54, 23, 25, 39, 9, 55, 19))
        c.layout()
        self.assertEqual(Q1.stw(c, Q1.ST_N), 2)
        self.assertEqual(plain(texts(c)['QSC_V2']), 'N=0')
        press(c, 5, 54)
        self.assertEqual((texts(c)['QSC_L2'], texts(c)['QSC_L3']), ('Count', 'Toggle'))


@SKIP
class Footer(unittest.TestCase):
    """Fix 2 / 3: the option strip under our tiles, the arrows, the AEL hint."""

    def boot(self):
        c = Keys.boot(self)
        return c

    def test_options_centred_and_boxed_and_following_the_dial(self):
        c = self.boot()
        c.guid(54)                                             # focus on QS Test A
        got, box = foot(c)
        self.assertEqual({j: x[0] for j, x in got.items()}, dict(zip(SLOTS, ['C0', 'C1', 'C2', 'C3', 'C4'])))
        self.assertEqual(box, SLOTS[0])
        press(c, 1, 54)
        self.assertEqual(foot(c)[1], SLOTS[1])                 # the box moves with the dial
        press(c, 2, 54)
        press(c, 2, 54)
        self.assertEqual(foot(c)[1], SLOTS[4])                 # 999 mod 5 = 4

    def test_slot_formula_centres_every_count(self):
        """n options sit on slots 8 - n + 2q: centred on the 1024 px strip (slot j's centre 64 (j + 1))."""
        for n in range(1, 8):
            slots = [8 - n + 2 * q for q in range(n)]
            centre = sum(64 * (j + 1) for j in slots) / n
            self.assertEqual(centre, 512, n)
            self.assertTrue(all(0 <= j < QP.N_SLOT for j in slots))

    def test_nothing_without_options(self):
        c = self.boot()
        c.guid(54)
        c.guid(55)                                             # QS Test B: no footer
        self.assertEqual(foot(c), ({}, QP.BOX_NONE))
        c.guid(54)
        c.guid(23)                                             # a stock tile: ours cleared
        self.assertEqual(foot(c), ({}, QP.BOX_NONE))
        self.assertIsNone(frames(c))                           # 0.0.19test: a stock id: no frames of ours, ...
        for n in FRAME_VARS:                                   # ... every id's frames -1 (the page restores stock)
            self.assertEqual(c.vars[n][1], QP.FRAME_RESET, n)
        c.guid(55)                                             # ours without options: no box, nothing shown
        self.assertEqual(frames(c)[1:], (0, QP.FB_NONE))

    def test_arrows_only_with_adjust_and_hint_only_with_sub_items(self):
        c = self.boot()
        c.posts.clear()
        c.guid(54)                                             # A: adjust, sub-items
        self.assertEqual([v for n, v in c.posts if n == 'QSC_Arw'], [2, 1])
        self.assertEqual(c.guid_cur, 1)
        c.posts.clear()
        c.guid(55)                                             # B: neither
        self.assertEqual([v for n, v in c.posts if n == 'QSC_Arw'], [2, 0])
        self.assertEqual(c.guid_sets[-1], ('QS_FooterGuidDisp', 0))
        n = len(c.guid_sets)
        c.guid(23)                                             # stock: FUN_c057f310 itself (1 for RES)
        self.assertEqual(c.guid_sets[n:], [('QS_FooterGuidDisp', 1)])
        posts = press(c, 5, 54)                                # the sub-QS: no stock "AEL back" -> no hint
        self.assertNotIn(('QS_FooterGuid1', QP.HINT_BACK), posts)
        self.assertEqual(c.guid_cur, 0)
        posts = press(c, 5, 70)                                # AEL back: "AEL Further Options" again
        self.assertEqual(c.guid_cur, 1)                        # A has sub-items

    def test_spinner_and_approximate_lines_in_the_sub_qs(self):
        c = self.boot()
        press(c, 5, 54)
        c.guid(71)                                             # "Count": a spinner
        got, box = foot(c)
        self.assertEqual(sorted(got), [5, 7, 9])
        self.assertEqual((got[5][0], got[7][0], got[9][0]),
                         ('<!menu_arrow_M_left,CENTER>', 'N=0', '<!menu_arrow_M_right,CENTER>'))
        self.assertEqual(box, QP.BOX_NONE)
        c.guid(72)                                             # "Toggle": OFF | ON, ON's small is approximate
        got, box = foot(c)
        self.assertEqual(got, {6: ('Off', ' ', ' '), 8: ('On', ' ', 'STEP 1')})      # two: slots 6, 8
        self.assertEqual(box, 6)
        press(c, 1, 72)
        self.assertEqual(foot(c)[1], 8)
        v = texts(c)
        self.assertEqual((v['QSC_S3'], v['QSC_Y3']), (' ', 'STEP 1'))   # 0.0.10test: approximate -> the yellow line again


@SKIP
class SubTiles(unittest.TestCase):
    """Fix 5: a sub-QS tile is title (or icon / lock) + bold value + small line, like a stock tile."""

    def test_tile_parts(self):
        c = Keys.boot(self)
        press(c, 5, 54)
        v = texts(c)
        look = QP.qs_icon_looks(['menu_crop'])[0][0]
        # API 4: the label as text (live run 3: the inline look sat off centre); API 3 keeps the look (Api3 below)
        self.assertEqual(v['QSC_L1'], 'QS Test A')
        self.assertNotEqual(v['QSC_L1'], f'<!{E.pool_str(look)},CENTER>')
        self.assertEqual(v['QSC_V2'], big('N=0'))
        self.assertEqual((v['QSC_L3'], v['QSC_V3'], v['QSC_S3']), ('Toggle', big('OFF'), 'STEP 1'))
        # API 4: the title stays, the lock icon is the value (0.0.9test: the member's value drawText)
        self.assertEqual((v['QSC_L4'], v['QSC_V4'], v['QSC_S4']), ('Ratio', '<!menu_select_lock,CENTER>', ' '))
        press(c, 1, 73)                                        # the dial flips the ratio lock
        v = texts(c)
        self.assertEqual((v['QSC_L4'], v['QSC_V4'], v['QSC_S4']), ('Ratio', '<!menu_select_unlock,CENTER>', ' '))


class Play:
    """A DECLARED model of the GUI running a page's appVariableChangeEvents (not the firmware).  Each assumption and its
    evidence:
      * an event of an invisible object (or under one) does not fire -- camera v0.2.1 (Icon02 hidden by its own clip);
      * a group played at frame t sets every pair prop to its value at t, incl. is-visible and an event's type --
        camera (the stock QS page itself; v0.2.0 key clips);
      * the build: every event with the on-visible bit fires once, in record order -- UNVERIFIED (order);
      * an event fires on a change when its type has value-change; range / equal filter -- camera (10-29 live D);
      * an event whose type is re-enabled by a clip does NOT fire for that -- camera, once (GUI_ENGINE_RULES R27:
        SS3717, the sub-QS return left K's value blank);
      * an unnamed controlAnimation (ActDeactNN) plays the owner's 'Color' group -- UNVERIFIED (inferred: the only group
        of a tile root with grey frames);
      * hiding a parent hides its subtree's drawing -- CONTRADICTED for changePropertyByControl (camera 0.0.6test
        SS3660); not used here: the value group hides each shared object itself, as the stock groups do."""

    def __init__(self, m, init=None):
        self.m, self.vars, self.frames, self.types, self.fired = m, dict(init or {}), {}, {}, []
        self.evs = []
        for i, r in enumerate(m.recs):
            if E.be(r, 0) == QP.T_EVENT and m.comp(i) == 'appVariableChangeEvent':
                v = m.values(i)
                self.evs.append((E.be(r, 24), E.be(r, 28), v.get('variable-name') or m.text(E.be(r, 20)), v))
        self.vis = {}
        for oid in m.objs:
            b = m.comps(oid, 'objectBase')
            self.vis[oid] = m.values(b[0]).get('is-visible', 1) if b else 1

    def visible(self, oid):
        while oid in self.m.objs:
            if not self.vis[oid]:
                return False
            oid = self.m.objs[oid]['parent']
        return True

    def admits(self, owner, lid, v, x, build):
        ty = self.types.get((owner, lid), v.get('type', 3))
        if not ty & (1 if build else 2):
            return False
        if ty & 0x20 and not v.get('range-lowerlimit-value', 0.0) <= x <= v.get('range-upperlimit-value', 0.0):
            return False
        if ty & 0x04 and x != v.get('equal-value', 0.0):
            return False
        return True

    def apply(self, owner, group, value):
        m = self.m
        gs = [g for g in m.groups.get(owner, []) if g['group'] == group]
        if len(gs) != 1 or not any(e['a'] <= t_of(value) <= e['b'] for e in gs[0]['entries']):
            return
        t = Fraction(value * 100, 3)
        self.frames[(owner, group)] = t
        for ob, cid in gs[0]['pairs']:
            for p in m.clips[(ob, cid)].props:
                if p.name == 'is-visible':
                    self.vis[ob] = QP.prop_value_at(p, t)
                elif p.name == 'type':
                    self.types[(ob, p.c)] = QP.prop_value_at(p, t)

    def fire(self, owner, lid):
        m = self.m
        self.fired.append((owner, lid))
        for a in m.actions(owner, lid):
            av = m.values(a)
            if m.comp(a) == 'controlAnimation' and av.get('apply-frame'):
                val = self.vars.get(av['apply-frame'])
                o = av.get('animationset-owner', owner)
                if val is not None:
                    self.apply(o, av.get('animationset') or 'Color', val)
            elif m.comp(a) == 'changePropertyByControl' and av.get('component-property') == 'is-visible':
                self.vis[av['object-id']] = 1 if av.get('formula') == '1' else 0

    def build(self):
        for owner, lid, var, v in self.evs:
            if var in self.vars and self.visible(owner) and self.admits(owner, lid, v, self.vars[var], True):
                self.fire(owner, lid)
        return self

    def set(self, var, x):
        self.vars[var] = x
        for owner, lid, name, v in self.evs:
            if name == var and self.visible(owner) and self.admits(owner, lid, v, x, False):
                self.fire(owner, lid)
        return self


def t_of(ui):
    return ui * 100 // 3


@SKIP
class StockForm(unittest.TestCase):
    """0.0.7test (Bei 2026-11-25): our functions are added the way stock adds one -- new ids in the 8 tiles.  Stock ids'
    frames stay the stock page's (Tiles.test_stock_ids_draw_as_before, KeyClips).  0.0.8test step 3: our value group in
    the stock form, our one member hidden by every stock value group, the frame event gated to our ids; the stock K tile's
    grey under AWB for every slot sequence.  (0.0.7test's markers and their tests are gone with them.)"""

    @classmethod
    def setUpClass(cls):
        cls.cam = ready()
        cls.model = QP.Model(stream(parse(cls.cam)), text_of(cls.cam))
        cls.stock = QP.Model(STOCK_RECS, E.pool_str)

    def member(self, m, k):
        i2 = m.named('Icon02', m.named(f'QS_CINE{k}'))
        mine, = [i for i in m.children(i2) if i not in self.stock.objs]
        return i2, mine

    def test_every_stock_value_group_hides_our_member(self):
        """0.0.8test: each stock value group of Icon02 (the 42 that set a shared value object's is-visible) gets one pair:
        our member is-visible 0 (a key at 0: every frame) -- the stock form of a shared member (TC, HeadphoneVol); its
        stock pairs and their clips unchanged.  Not the two RES groups uishare's QS recipe serves (res-custom's record
        layer): the id group hides our member at every stock id instead."""
        m, st_ = self.model, self.stock
        for k in range(1, 9):
            i2, mine = self.member(m, k)
            shared = {ob for g in st_.groups[i2] if g['group'] != 'Icon02' for ob, cid in g['pairs']
                      if any(p.name == 'is-visible' for p in st_.clips[(ob, cid)].props)
                      and not self._under(st_, ob, st_.named('QSMENU', i2))}
            n = 0
            for sg in st_.groups[i2]:
                if sg['group'] == 'Icon02' or not any(ob in shared for ob, _c in sg['pairs']):
                    continue
                g = m.group(i2, sg['group'])
                self.assertEqual(g['pairs'][:len(sg['pairs'])], sg['pairs'], (k, sg['group']))
                ours = g['pairs'][len(sg['pairs']):]
                if sg['group'] in ('20_MV_Resolution', '21_MV_Resolution'):
                    self.assertEqual(ours, [], (k, sg['group']))
                    continue
                self.assertEqual(len(ours), 1, (k, sg['group']))
                self.assertEqual(ours[0][0], mine)
                self.assertEqual([(p.name, [(kk[2], kk[3]) for kk in p.keys]) for p in m.clips[ours[0]].props],
                                 [('is-visible', [(0, 0)])])
                n += 1
            self.assertEqual(n, 40, k)
            # the id group: hidden at every stock id, shown at ours
            idg = m.group(i2, 'Icon02')
            (pair,) = [p for p in idg['pairs'] if p[0] == mine]
            vis = m.clips[pair].props[0]
            for x in CINE_IDS:
                self.assertEqual(QP.prop_value_at(vis, Fraction(x * 100, 3)), 0, (k, x))
            for x in NEW_IDS:
                self.assertEqual(QP.prop_value_at(vis, Fraction(x * 100, 3)), 1, (k, x))

    def test_our_value_group_is_the_stock_form(self):
        """Our value group (Icon02's, one per tile): every shared value object hidden (0.0.9test: Digits too -- its
        drawImageLayout has no letters / x, SS3670); our member shown, its three texts = the small / title / value buffers
        of frame 1 / 2;
        QSMENU 118 / 119 / 150 off (every stock value group's 118 / 119; 150 for the live id change)."""
        m, c = self.model, self.cam
        for k in range(1, 9):
            i2, mine = self.member(m, k)
            g = m.group(i2, QP.VALUE_GROUP)
            qm = m.named('QSMENU', i2)
            digits = m.named(QP.BIG_OBJECT, i2)
            shared = StockForm.shared(self.stock, i2)
            self.assertEqual({ob for ob, _c in g['pairs']}, shared | {mine, qm}, k)
            self.assertEqual([(e['a'], e['b']) for e in g['entries']], [(0, 66)])
            for ob, cid in g['pairs']:
                props = {(p.name, p.c): p for p in m.clips[(ob, cid)].props}
                if ob == qm:
                    self.assertEqual({(n, cc): [(kk[2], kk[3]) for kk in p.keys] for (n, cc), p in props.items()},
                                     {('type', 118): [(0, 0)], ('type', 119): [(0, 0)], ('type', 150): [(0, 0)]})
                    continue
                self.assertEqual([(kk[2], kk[3]) for kk in props[('is-visible', 0)].keys],
                                 [(0, 1 if ob == mine else 0)], (k, ob))       # 0.0.9test: Digits hidden too
                texts_ = {cc: [(kk[2], text_of(c)(kk[3])) for kk in p.keys] for (n, cc), p in props.items()
                          if n == 'text'}
                if ob == mine:
                    self.assertEqual(set(texts_), {1, 2, 3, 4})
                else:
                    self.assertEqual(texts_, {})
            # the text keys are the buffers: frame 1 / 2 = selection 0 / 1 of txt[k][role]
            for ob, cid, cc, role in ((mine, QP.CLIP_OURS, 3, 1), (mine, QP.CLIP_OURS, 1, 2), (mine, QP.CLIP_OURS, 2, 0), (mine, QP.CLIP_OURS, 4, 3)):
                cl = [m.clips[p] for p in g['pairs'] if p[0] == ob][0]
                p, = [x for x in cl.props if x.name == 'text' and x.c == cc]
                want = [(33, c.st() + LAYOUT['txt'] + (((k - 1) * 4 + role) * 2 + sel) * 512 - 0x80000000)
                        if sel == 0 else (66, c.st() + LAYOUT['txt'] + (((k - 1) * 4 + role) * 2 + sel) * 512 - 0x80000000)
                        for sel in (0, 1)]
                self.assertEqual([(kk[2], kk[3]) for kk in p.keys], want, (k, ob, cc))

    def test_id_change_into_ours_plays_our_group(self):
        """0.0.10test (SS3671: stock FHD / OFF / 29.97p on our tiles): a tile built on a stock id (the boot publish's)
        whose id then becomes ours, QSC_F<k> unchanged -- our Icon02 event (range 49..72) plays our value group: our
        member shown, every shared object hidden, QSMENU 118 / 119 / 150 off, so a later MV_DNGQuality / MV_Resolution /
        CM_WBFIX_ColorTemp change plays no stock group on our tile.  (Play: a DECLARED model.)"""
        m = self.model
        for k in (1, 3):
            i2, mine = self.member(m, k)
            qm = m.named('QSMENU', i2)
            shared = StockForm.shared(self.stock, i2)
            for stock_id in (20, 21, 17):                              # FORMAT, RES, DC (UI)
                p = Play(m, {f'MV_QSMENU_QS{k}': stock_id, f'QSC_F{k}': 1, 'MV_RecordingFormat': 0, 'MV_DNGQuality': 2,
                              'MV_Resolution': 1, 'MV_FrameRate': 3, 'CM_DCCrop': 0, 'CM_WBFIX_ColorTemp': 8}).build()
                p.set(f'MV_QSMENU_QS{k}', 49)
                self.assertEqual(p.vis[mine], 1, (k, stock_id))
                self.assertEqual({ob for ob in shared if p.vis[ob]}, set(), (k, stock_id))
                for lid in (118, 119, 150):
                    self.assertEqual(p.types.get((qm, lid), 0), 0, (k, stock_id, lid))
                before = list(p.fired)
                for var, x in (('MV_DNGQuality', 1), ('MV_Resolution', 2), ('CM_WBFIX_ColorTemp', 8), ('MV_FrameRate', 4)):
                    p.set(var, x)
                self.assertEqual([f for f in p.fired[len(before):] if f[0] == qm], [], (k, stock_id))
                self.assertEqual(p.vis[mine], 1)
            note = [n for n in info()['qs_notes']['idplay'] if n['k'] == k][0]
            ev = m.values(m.events(i2)[note['event']])
            self.assertEqual((ev['variable-name'], ev['range-lowerlimit-value'], ev['range-upperlimit-value']),
                             (f'MV_QSMENU_QS{k}', 49.0, 72.0))
            act, grey = [m.values(a) for a in m.actions(i2, note['event'])]
            self.assertEqual((act['animationset'], act['apply-frame']), (QP.VALUE_GROUP, f'QSC_F{k}'))
            self.assertEqual((grey['animationset-owner'], grey['apply-frame']), (m.named(f'QS_CINE{k}'), f'QSC_G{k}'))

    def test_id_change_into_ours_replays_our_grey(self):
        """0.0.12test (SS3676: RECIPE dark): a tile built on a stock id whose function is greyed (its ActDeact event plays
        the tile's Color group at frame 1) and whose id then becomes ours keeps that grey unless our id event also plays
        the Color group at t(QSC_G<k>) -- it does now (QSC_G<k> 0: white).  (Play: a DECLARED model.)"""
        m = self.model
        greyed = 0
        for k in (5, 2):
            root = m.named(f'QS_CINE{k}')
            acts = {f'QS_ACTDEACT_ActDeact{i:02d}': 1 for i in range(49)}
            acts.update({f'QS_ACTDEACT2_ActDeact{i:02d}': 1 for i in range(49)})
            for x in CINE_IDS:
                p = Play(m, dict(acts, **{f'MV_QSMENU_QS{k}': x, f'QSC_F{k}': 1, f'QSC_G{k}': 0})).build()
                if p.frames.get((root, 'Color')):
                    greyed += 1
                p.set(f'MV_QSMENU_QS{k}', 54)
                self.assertEqual(p.frames.get((root, 'Color'), 0), 0, (k, x))
        self.assertGreater(greyed, 10)                         # the model does grey stock tiles at their build

    @unittest.expectedFailure
    def test_sub_qs_return_redraws_the_stock_value(self):
        """KNOWN BUG, not fixed (camera SS3717, 0.0.19test, validation/20261128-v019test; the same since 0.0.8test's
        stock-form value groups): a stock tile built on its id (K 26 on tile 7), a sub-QS id (65..72: our value group
        hides every shared value object), then its stock id again (the sub-QS return: a live id change).  The stock
        value objects must be as the stock page builds them at that id.  What happens: the id group switches the stock
        value events' types on again (184 / 185 to 3) but a switched-on type does not fire them (Play's reading; camera:
        SS3717, K's "6500K" missing, its title back) -- nothing plays the K value groups again.  Expected to fail until
        a fix (GUI_ENGINE_RULES R27 / probe P9); the camera also shows it is not the 0.0.19 strip (no QSMode group of
        ours pairs an object of a tile)."""
        m, st_ = self.model, self.stock
        k, x = 7, 26
        var = f'MV_QSMENU_QS{k}'
        i2, _mine = self.member(m, k)
        shared = StockForm.shared(st_, i2)
        for wb in (8, 0):                                           # K mode (Bei's SS3717), AWB
            init = {var: x, 'CM_WhiteBalance': wb, 'CM_WBFIX_ColorTemp': 40, 'QS_ACTDEACT2_ActDeact26': 0}
            want = Play(st_, dict(init)).build()
            for sub in (72, 66, 65):
                p = Play(m, dict(init, **{f'QSC_F{k}': 1, f'QSC_G{k}': 0})).build()
                self.assertEqual({o: p.vis[o] for o in shared}, {o: want.vis[o] for o in shared}, (wb, 'build'))
                p.set(var, sub)
                p.set(var, x)
                self.assertEqual({o: p.vis[o] for o in shared}, {o: want.vis[o] for o in shared}, (wb, sub))

    @staticmethod
    def shared(st_, i2):
        qm = st_.named('QSMENU', i2)
        return {ob for g in st_.groups[i2] if g['group'] != 'Icon02' for ob, cid in g['pairs']
                if any(p.name == 'is-visible' for p in st_.clips[(ob, cid)].props) and not StockForm._under(st_, ob, qm)}

    def test_frame_event_on_at_our_ids_only(self):
        """our player: QSMENU's event on QSC_F<k> -> controlAnimation (owner Icon02, our group, frame QSC_F<k>); its type
        gated by our prop in QSMENU's type clip of the id group: 0 at every stock id, on at ours (the stock form)"""
        m = self.model
        for n in info()['qs_notes']['qsmenu']:
            k, qm = n['k'], n['qsmenu']
            i2 = m.named('Icon02', m.named(f'QS_CINE{k}'))
            self.assertEqual(m.values(m.events(qm)[n['frame']]), {'variable-name': f'QSC_F{k}'})
            act, = [m.values(a) for a in m.actions(qm, n['frame'])]
            self.assertEqual((act['animationset-owner'], act['animationset'], act['interval'], act['apply-frame']),
                             (i2, QP.VALUE_GROUP, QP.VALUE_GROUP, f'QSC_F{k}'))
            tclip = [m.clips[p] for p in m.group(i2, 'Icon02')['pairs'] if p[0] == qm][0]
            gate, = [p for p in tclip.props if p.c == n['frame']]
            for x in CINE_IDS:
                self.assertEqual(QP.prop_value_at(gate, Fraction(x * 100, 3)), 0, (k, x))
            for x in NEW_IDS:
                self.assertEqual(QP.prop_value_at(gate, Fraction(x * 100, 3)), n['on'], (k, x))

    def test_at_our_ids_only_our_events_play(self):
        """Play (DECLARED model, Play's docstring) at a build: on our id our value group alone draws -- our member
        shown, every other shared value object hidden, no stock value event of QSMENU fired; on a stock id (K 26,
        FPS 25) our member hidden and our frame event not fired, the stock group's own objects as on the stock page."""
        m, st_ = self.model, self.stock
        for k in (1, 7):
            i2, mine = self.member(m, k)
            qm = m.named('QSMENU', i2)
            note = [n for n in info()['qs_notes']['qsmenu'] if n['k'] == k][0]
            shared = StockForm.shared(st_, i2)
            digits = m.named(QP.BIG_OBJECT, i2)
            for x in (49, 50, 65, 72):
                p = Play(m, {f'MV_QSMENU_QS{k}': x, f'QSC_F{k}': 1}).build()
                self.assertIn((qm, note['frame']), p.fired)
                stock_fired = [lid for o, lid in p.fired if o == qm and lid not in (note['frame'], note['grey'])]
                self.assertEqual(stock_fired, [], (k, x))
                self.assertEqual({ob: p.vis[ob] for ob in shared | {mine}},
                                 {ob: 1 if ob == mine else 0 for ob in shared | {mine}}, (k, x))
            for x in (26, 25):
                p = Play(m, {f'MV_QSMENU_QS{k}': x, f'QSC_F{k}': 1}).build()
                self.assertNotIn((qm, note['frame']), p.fired)
                self.assertEqual(p.vis[mine], 0, (k, x))
                q = Play(st_, {f'MV_QSMENU_QS{k}': x}).build()
                self.assertEqual({ob: p.vis[ob] for ob in shared}, {ob: q.vis[ob] for ob in shared}, (k, x))

    @staticmethod
    def _under(m, o, top):
        while o in m.objs:
            if o == top:
                return True
            o = m.objs[o]['parent']
        return False

    AWB = {'QS_ACTDEACT_ActDeact26': 0, 'QS_ACTDEACT2_ActDeact26': 1, 'QS_ACTDEACT_ActDeact48': 1,
           'EXCL_Recording': 0}               # camera 2026-11-25 (0.0.6test first open): the WB colour temperature n/a

    def grey_after(self, m, k, seq):
        init = dict(self.AWB, **{f'QSC_G{j}': 0 for j in range(1, 9)}, **{f'MV_QSMENU_QS{k}': seq[0]})
        p = Play(m, init).build()
        for x in seq[1:]:
            p.set(f'MV_QSMENU_QS{k}', x)
        return p.frames.get((m.named(f'QS_CINE{k}'), 'Color'))

    def test_stock_k_grey_as_stock_for_every_sequence(self):
        """the stock K tile (26) under AWB: its grey is what the stock page gives for the same sequence (the camera:
        grey at every open, SS3662); nothing of ours plays a stock tile's grey on a stock id.  <= 0.0.5test's ungated
        grey event of ours played it white (SS3659) -- mutant greyungated."""
        import itertools
        m, s = self.model, self.stock
        ids = (26, 25, 49, 65, 72)
        for k in (7, 2):
            for n in (1, 2, 3):
                for seq in itertools.product(ids, repeat=n):
                    # a page is built with the slot's stock id (a slot of ours stays ours while the page lives); a slot
                    # built on our id and later showing a stock id is no path of the container's and would need the
                    # re-enabled stock events to fire (UNVERIFIED: the markers measure it)
                    if seq[-1] >= QP.UI_FN0 or seq[0] >= QP.UI_FN0:
                        continue
                    if any(x >= QP.UI_FN0 for x in seq):
                        # 0.0.12test: stock -> ours -> stock (the sub-QS and back): our id event now plays the tile's
                        # Color at t(QSC_G) (white), so the stock grey comes back only if the re-enabled stock ActDeact
                        # event fires (UNVERIFIED; the model says no) -- the ours-then-stock half is checked below
                        self.assertEqual(self.grey_after(m, k, seq[:seq.index(next(x for x in seq if x >= QP.UI_FN0)) + 1]),
                                         0, (k, seq))
                        continue
                    self.assertEqual(self.grey_after(m, k, seq), self.grey_after(s, k, seq), (k, seq))
        self.assertEqual(self.grey_after(s, 7, (26,)), Fraction(100, 3))       # the model's stock K: grey (camera)

    def test_retry_object(self):
        """the retry's page side: an object of ours whose any-change event on QSC_Rt writes QSC_Key <- 7 (what
        Cam.gui_events stands for)"""
        m = self.model
        oid = info()['qs_notes']['retry']
        ev, = m.events(oid, 'appVariableChangeEvent').items()
        self.assertEqual(m.values(ev[1]), {'variable-name': 'QSC_Rt', 'type': 3})
        self.assertEqual([(m.comp(a), m.values(a)) for a in m.actions(oid, ev[0])],
                         [('controlAppVariable', {'destination-variable': 'QSC_Key', 'value': str(QP.CODE_RETRY)})])
        p = Play(m, {'QSC_Rt': 0}).build()
        p.set('QSC_Rt', 1)
        self.assertIn((oid, ev[0]), p.fired)


@SKIP
class Guide(unittest.TestCase):
    """QS_AELbtn not written from C (0.0.7test: our page holder writes it on our ids); QS_FooterGuid1 read before our
    first write and given back when the focus leaves our ids (0.0.6test), not for id 3 (the stock code writes it)."""
    SLOTS = (21, 54, 23, 25, 39, 9, 55, 19)

    def boot(self):
        c = ready()
        c.mu.mem_write(0xC057F310, struct.pack('<I', 0xE12FFF1E))   # FUN_c057f310 (ARM) returns: no lens in the harness
        set_cine(c, self.SLOTS)
        c.layout()
        return c

    def test_no_aelbtn_from_c(self):
        c = self.boot()
        c.posts.clear()
        for x in (54, 55, 23, 54):
            c.guid(x)
        press(c, 5, 54)
        c.guid(71)
        press(c, 5, 71)
        c.layout()
        self.assertNotIn('QS_AELbtn', [n for n, _v in c.posts])

    def test_given_back(self):
        c = self.boot()
        c.appvars['QS_FooterGuid1'] = 5
        hint = lambda: [v for n, v in c.posts if n == 'QS_FooterGuid1']
        c.posts.clear()
        c.guid(54)
        self.assertEqual(hint(), [QP.HINT_MORE])
        c.guid(55)
        self.assertEqual(hint(), [QP.HINT_MORE, 0])
        self.assertEqual(c.av_gets, ['QS_FooterGuid1'])
        c.posts.clear()
        c.guid(23)
        self.assertEqual(hint(), [5])
        c.posts.clear()
        c.guid(21)
        self.assertEqual(hint(), [])
        c.appvars['QS_FooterGuid1'] = 4
        c.guid(54)
        c.posts.clear()
        c.guid(3)
        self.assertEqual(hint(), [])
        c.guid(54)
        c.posts.clear()
        c.layout()
        self.assertEqual(hint(), [4])


@SKIP
class PageStrip(unittest.TestCase):
    """The page side of fixes 2/3 and MENU: the strip's objects, the cursor / arrow events, the
    tile Menu keyEvent switch."""

    @classmethod
    def setUpClass(cls):
        cls.cam = ready()
        cls.model = QP.Model(stream(parse(cls.cam)), text_of(cls.cam))

    def strip(self):
        m = self.model
        qsmode = m.named('QSMode')
        flex = m.named('Image', m.named('Image', qsmode))
        slots = sorted(m.children(flex), key=lambda o: m.objs[o]['rec'])
        return m, qsmode, slots, m.named('Cursor', qsmode)

    def test_strip_in_the_stock_slots(self):
        """0.0.17test (Bei: option B2): no object of ours under QSMode; each of the ten stock slots carries the ten role
        drawTexts (FOOT_RECT / FOOT_SIZE / FOOT_COLOR) bound to QSC_<role><q>; the four groups of QSMode pair the
        slots and the stock Cursor with clips of ours."""
        m, qsmode, slots, cursor = self.strip()
        sub, grew = {qsmode}, True
        while grew:
            grew = False
            for i, o in m.objs.items():
                if o['parent'] in sub and i not in sub:
                    sub.add(i)
                    grew = True
        self.assertEqual([i for i in sub if i >= QP.OBJ_BASE], [])
        self.assertEqual([m.objs[o]['name'] for o in slots], [str(j) for j in range(1, 11)])
        self.assertEqual(QP.FOOT_ROLES, ('FL', 'FS', 'FY', 'FG', 'FC', 'FN', 'FM', 'FP', 'FQ', 'FR'))
        for q, slot in enumerate(slots):
            binds = {m.values(i)['component-id']: m.values(i) for i in m.events(slot, 'appVariableEvent').values()}
            got = {}
            for i in m.comps(slot, 'drawText'):
                lt = E.be(m.recs[i], 24)
                d = m.values(i)
                got[binds[lt]['variable-name']] = (struct.unpack('>4f', d['rect']), d['font-size'], d['color'],
                                                   binds[lt]['property-name'])
            want = {f'QSC_{r}{q}': (QP.FOOT_RECT[r], QP.FOOT_SIZE[r], QP.FOOT_COLOR[r], 'text') for r in QP.FOOT_ROLES}
            self.assertEqual(got, want, q)
        for name, members in ((QP.GS_SIZE, slots), (QP.GS_SHOW, slots), (QP.GS_CPOS, [cursor]), (QP.GS_CSIZE, [cursor])):
            g = m.group(qsmode, name)
            self.assertEqual([ob for ob, _c in g['pairs']], members, name)

    def test_cursor_off_and_arrow_events(self):
        """v0.2.1's events, now QSMode's own (our former container's): QS_QSMode in 49..72 -> Cursor OFF, QSC_Arw 1 / 0 ->
        Arrow ON / OFF; 0.0.17test: the frame events."""
        m, qsmode, _slots, _cursor = self.strip()
        stock = QP.Model(STOCK_RECS, E.pool_str)
        ours = {lid: i for lid, i in m.events(qsmode, 'appVariableChangeEvent').items()
                if lid not in stock.events(qsmode, 'appVariableChangeEvent')}

        def act(lid):
            return [(m.values(a).get('animationset'), m.values(a).get('interval'), m.values(a).get('apply-frame'))
                    for a in m.actions(qsmode, lid)]
        got = []
        for lid, i in sorted(ours.items()):
            v = m.values(i)
            cond = (v.get('range-lowerlimit-value'), v.get('range-upperlimit-value')) if 'range-upperlimit-value' in v \
                else ('==', v.get('equal-value', 0.0))
            got.append((v['variable-name'], cond, act(lid)))
        want = [('QSC_Arw', ('==', 1.0), [('Arrow', 'ON', None)]),
                ('QSC_Arw', ('==', 0.0), [('Arrow', 'OFF', None)]),
                ('QS_QSMode', (0.0, 48.0), [(QP.GS_SIZE, 'OFF', None), (QP.GS_CSIZE, 'OFF', None)])]
        for ui in range(QP.UI_FN0, QP.UI_LAST + 1):        # 0.0.19test: per id of ours, its own three frame variables
            want += [(f'QSC_W{ui}', (0.0, 7.0), [(QP.GS_SIZE, QP.GS_SIZE, f'QSC_W{ui}')]),
                     (f'QSC_K{ui}', (0.0, 7.0), [(QP.GS_SHOW, QP.GS_SHOW, f'QSC_K{ui}')]),
                     (f'QSC_B{ui}', (1.0, 32.0), [(QP.GS_CPOS, QP.GS_CPOS, f'QSC_B{ui}'), (QP.GS_CSIZE, QP.GS_CSIZE, f'QSC_B{ui}')])]
        self.assertEqual(got, want)

    def test_off_intervals_are_the_stock_geometry(self):
        """Width / Size: two intervals like the stock 'Cursor' group; 'OFF' = the stock slot / cursor geometry"""
        m, qsmode, slots, cursor = self.strip()
        stock = QP.Page()
        for name, off in ((QP.GS_SIZE, QP.W_OFF), (QP.GS_CSIZE, QP.B_OFF)):
            g = m.group(qsmode, name)
            self.assertEqual([(e['name'], e['a']) for e in g['entries']], [(name, 0), ('OFF', QP.t_of(off))])
        g = m.group(qsmode, QP.GS_SIZE)
        t = Fraction(QP.t_of(QP.W_OFF))
        for slot in slots:
            cid, = [cc for ob, cc in g['pairs'] if ob == slot]
            di_o, = stock.records_of(slot, 'drawImage')
            want = struct.unpack('>4f', stock.field(di_o, 'rect')[1])
            self.assertEqual((m.prop_at(slot, cid, 'size', 0, t), m.prop_at(slot, cid, 'rect', 2, t),
                              m.prop_at(slot, cid, 'rect', 3, t)), (92.0, want[2], want[3]))
        g = m.group(qsmode, QP.GS_CSIZE)
        (ob, cid), = g['pairs']
        self.assertEqual(m.prop_at(ob, cid, 'size', 0, Fraction(QP.t_of(QP.B_OFF))), 92.0)

    def test_no_menu_switch_by_default(self):
        """v0.2.2 (live run 3): the stock 'Menu' keyEvent of every tile is as stock -- no clip of ours, no
        keyEvent of ours -- so MENU is the stock MENU at every id."""
        m = self.model
        stock = QP.Model(STOCK_RECS, E.pool_str)
        for k in range(1, 9):
            root = m.named(f'QS_CINE{k}')
            ours = [lid for lid, i in m.events(root, 'keyEvent').items() if m.text(E.be(m.recs[i], 20)) == 'QSC_Key']
            self.assertEqual(ours, [], k)
            self.assertEqual(sorted(m.events(root, 'keyEvent')), sorted(stock.events(root, 'keyEvent')), k)
            g1 = m.group(m.named('Icon01', root), 'Icon01_CINE')
            self.assertEqual([p for p in g1['pairs'] if p[0] == root], [], k)

@SKIP
class StripLayout(unittest.TestCase):
    """0.0.17test (Bei: option B2): today's strip geometry out of the stock slots, from the page data.  The flex box
    (layoutFlexBox 9149) lays the uncollapsed slots side by side, centred on the 1024 px strip -- the stock data's own
    rule: Cursor2 / Cursor7 / Cursor10 put the box at 92 px steps centred on 512 (not the firmware, which is not
    modelled: the camera checklist has it)."""

    @classmethod
    def setUpClass(cls):
        cls.cam = ready()
        cls.model = QP.Model(stream(parse(cls.cam)), text_of(cls.cam))
        m = cls.model
        qsmode = m.named('QSMode')
        cls.flex = m.named('Image', m.named('Image', qsmode))
        cls.slots = sorted(m.children(cls.flex), key=lambda o: m.objs[o]['rec'])
        cls.cursor = m.named('Cursor', qsmode)
        cls.qsmode = qsmode

    def clip(self, owner, group):
        g = self.model.group(self.qsmode, group)
        cid, = [c for ob, c in g['pairs'] if ob == owner]
        return self.model.clips[(owner, cid)]

    def at(self, clip, name, dim, t, c=None):
        p, = [pp for pp in clip.props if pp.name == name and pp.dim == dim and (c is None or pp.c == c)]
        return QP.prop_value_at(p, Fraction(t))

    def test_the_stock_flex_rule(self):
        """the stock cursor groups: n boxes of 92 px centred on 512 (the rule the layout below relies on)"""
        stock = QP.Model(STOCK_RECS, E.pool_str)
        cur = stock.named('Cursor', stock.named('QSMode'))
        for n, name in ((2, 'Cursor2'), (7, 'Cursor7'), (10, 'Cursor10')):
            g = stock.group(stock.named('QSMode'), name)
            (ob, cid), = g['pairs']
            xs = [stock.prop_at(ob, cid, 'position', 0, QP.t_of(i)) for i in range(n)]
            self.assertEqual(xs, [512 - 46 * n + 92 * i for i in range(n)], name)

    def layout(self, p, m):
        """the slot centres when QSC_FW = p and QSC_FK = m, by the flex rule; the texts' rect centres in each slot"""
        widths, shown, centres = [], [], []
        for q, slot in enumerate(self.slots):
            c = self.clip(slot, QP.GS_SIZE)
            w = self.at(c, 'size', 0, QP.t_of(p), 0)
            collapsed = self.at(self.clip(slot, QP.GS_SHOW), 'collapse', 0, QP.t_of(m))
            if not collapsed:
                widths.append(w)
                shown.append(q)
        x = 512 - sum(widths) / 2
        for w in widths:
            centres.append(x + w / 2)
            x += w
        return shown, widths, centres

    def test_today_geometry(self):
        """every pitch p and count m the container posts (the v0.2.4 rule): m slots shown, 64 p wide, slot q centred
        at 512 + 32 p (2 q + 1 - m) = v0.2.1's grid place; each text's rect centred on its slot; the drawImage hidden"""
        for p in QP.PITCHES:
            mx = 7 if p == 2 else 5 if p == 3 else 4 if p == 4 else 3
            for m in range(0, mx + 1):
                if p > 2 and m == 0:
                    continue
                shown, widths, centres = self.layout(p, m)
                self.assertEqual(shown, list(range(m)), (p, m))
                self.assertEqual(widths, [64.0 * p] * m, (p, m))
                self.assertEqual(centres, [512 + 32 * p * (2 * q + 1 - m) for q in range(m)], (p, m))
                for slot in self.slots:
                    c = self.clip(slot, QP.GS_SIZE)
                    di = [pp for pp in c.props if pp.name == 'rect' and pp.dim in (2, 3) and pp.c == 1]
                    self.assertEqual([QP.prop_value_at(pp, Fraction(QP.t_of(p))) for pp in di], [0.0, 0.0])
                    for pp in c.props:
                        if pp.name == 'rect' and pp.dim == 0:          # a text: x so that its 128 px rect is centred
                            self.assertEqual(QP.prop_value_at(pp, Fraction(QP.t_of(p))) + QP.SLOT_W / 2, 32.0 * p)

    def test_stock_frame_restores_the_stock_slot(self):
        """frame 0 (posted on stock ids): every slot 92 wide, its drawImage rect the stock one; the cursor 92 wide"""
        stock = QP.Page()
        for slot in self.slots:
            c = self.clip(slot, QP.GS_SIZE)
            self.assertEqual(self.at(c, 'size', 0, 0, 0), 92.0)
            di_o, = stock.records_of(slot, 'drawImage')
            want = struct.unpack('>4f', stock.field(di_o, 'rect')[1])
            self.assertEqual((self.at(c, 'rect', 2, 0, 1), self.at(c, 'rect', 3, 0, 1)), want[2:])
        cz = self.clip(self.cursor, QP.GS_CSIZE)
        self.assertEqual((self.at(cz, 'size', 0, 0), self.at(cz, 'rect', 2, 0)), (92.0, 92.0))
        self.assertEqual((self.at(cz, 'size', 0, QP.t_of(1)), self.at(cz, 'rect', 2, QP.t_of(31))), (QP.BOX_W, QP.BOX_W))

    def test_cursor_on_the_shown_slot(self):
        """the container's FB for option q (16 + p (2 q + 1 - m)) puts the stock cursor's 120 px box centred on slot q"""
        cp = self.clip(self.cursor, QP.GS_CPOS)
        for p in QP.PITCHES:
            for m in range(1, 8):
                if p * (m - 1) > 14:
                    continue
                _shown, _w, centres = self.layout(p, m)
                for q in range(m):
                    fb = 16 + p * (2 * q + 1 - m)
                    self.assertTrue(1 <= fb < QP.FB_NONE, (p, m, q))
                    self.assertEqual(self.at(cp, 'position', 0, QP.t_of(fb)) + QP.BOX_W / 2, centres[q], (p, m, q))

    def test_strip_parent_shown_on_our_ids(self):
        """the stock strip's Image (9148, hidden at D) is shown from t(49): the Footer group's clip of it"""
        m = self.model
        img = m.named('Image', self.qsmode)
        g = m.group(self.qsmode, 'Footer')
        (ob, cid), = [pc for pc in g['pairs'] if pc[0] == img]
        for ui in range(QP.UI_FN0, QP.UI_LAST + 1):
            self.assertEqual(m.prop_at(ob, cid, 'is-visible', 0, Fraction(ui * 100, 3)), 1, ui)

    # -- 0.0.19test (H1): the strip across focus changes, on a GUI model made of camera-measured rules only ------------
    # GUI_ENGINE_RULES.md: R3 (posts to one variable within a cycle coalesce, the final value counts), R4 (no change, no
    # event), R5 (QSMode's events on one variable in record order), R6 (the focus hook's posts are taken after that focus
    # change's QS_QSMode page events), R7 (the stock Footer group replays at t(QS_QSMode) at every change, ours too),
    # R13 (a range event plays its group at t(apply-frame)), R23-R26 (probe2: the -1 / value chain fires every entry,
    # its group lands after the Footer replay, -1 at QS close lasts, our 0..48 event fires on stock ids).  Not modelled:
    # the stock holders' own events (cursor place / ON-OFF, FooterColor on stock ids) -- stock ids are checked only on
    # what the Footer and our restore set.  The posts are the C harness's own (qsct.c under the emulator).
    def gui(self):
        m, qsmode = self.model, self.qsmode
        evs = sorted(m.events(qsmode, 'appVariableChangeEvent').items(), key=lambda kv: kv[1])
        state, vars_ = {}, {}

        def apply(group, t):
            g = m.group(qsmode, group)
            for ob, cid in g['pairs']:
                for pp in m.clips[(ob, cid)].props:
                    state[(ob, pp.name, pp.dim, pp.c)] = QP.prop_value_at(pp, Fraction(t))

        def fire(changed, only=None):
            """QSMode's events (R5: record order) on the variables in `changed` ({name: value})"""
            for lid, i in evs:
                v = m.values(i)
                var = v.get('variable-name') or m.text(E.be(m.recs[i], 20))
                if var not in changed or (only and var not in only):
                    continue
                x = changed[var]
                if x >= 1 << 31:
                    x -= 1 << 32
                if 'range-upperlimit-value' in v:
                    if not v.get('range-lowerlimit-value', -1e9) <= x <= v['range-upperlimit-value']:
                        continue
                elif x != v.get('equal-value', 0.0):
                    continue
                if var == 'QS_QSMode' and lid in self.stock_lids:
                    continue                                                    # the stock Footer: replay() below
                for a in m.actions(qsmode, lid):
                    av = m.values(a)
                    if not av.get('animationset') or av['animationset'] not in [g['group'] for g in m.groups[qsmode]]:
                        continue                                                # Arrow (Root's), not modelled
                    if av.get('apply-frame'):
                        apply(av['animationset'], QP.t_of(x if av['apply-frame'] == var else vars_[av['apply-frame']]))
                    else:                                                       # a named interval (the 'OFF' play)
                        e, = [e for e in m.group(qsmode, av['animationset'])['entries'] if e['name'] == av['interval']]
                        apply(av['animationset'], e['a'])

        def focus(ui):
            """R6 / R7 / R24: the focus change's page events -- the Footer replay, our QS_QSMode events -- then (cycle)"""
            vars_['QS_QSMode'] = ui
            apply('Footer', Fraction(ui * 100, 3))
            fire({'QS_QSMode': ui})

        def cycle(posts):
            """R3 / R4: the posts of one cycle, coalesced per variable; events for the changed ones"""
            final = {}
            for n, v in posts:
                final[n] = v
            changed = {n: v for n, v in final.items() if vars_.get(n, QP.FRAME_RESET if n in FRAME_VARS else 0) != v}
            vars_.update(final)
            fire(changed)
        return state, vars_, focus, cycle

    def shown(self, state):
        out = []
        for q, slot in enumerate(self.slots):
            fl, = [E.be(self.model.recs[i], 24) for i in self.model.comps(slot, 'flexBoxItem')]
            if not state.get((slot, 'collapse', 0, fl), 1):
                out.append((q, state.get((slot, 'size', 0, 0), 92.0)))
        cur = self.cursor
        return out, (state.get((cur, 'position', 0, 0)), state.get((cur, 'size', 0, 0), 92.0),
                     state.get((cur, 'is-visible', 0, 0)))

    def walk(self, steps):
        """steps: ('focus', internal) / ('close',) / ('open',) / ('dial', internal); yields (step, ui, cam, state)"""
        c = Keys().boot()
        self.stock_lids = set(QP.Model(STOCK_RECS, E.pool_str).events(self.qsmode, 'appVariableChangeEvent'))
        state, vars_, focus, cycle = self.gui()
        foc = None
        for stp in steps:
            c.posts.clear()
            if stp[0] == 'focus':
                foc = stp[1]
                c.guid(foc)
                focus(c.to_ui(foc))
                cycle(list(c.posts))
            elif stp[0] == 'dial':
                cycle(press(c, 1, stp[1]))
            elif stp[0] == 'close':                       # the stock code writes QS_QSMode -1; our layout load posts
                c.layout()
                vars_['QS_QSMode'] = -1
                cycle([p for p in c.posts if p[0] != 'QS_QSMode'])
            elif stp[0] == 'open':                        # QS opens on the tile it was left on: layout load, the hook
                c.layout()
                posts = list(c.posts)
                c.posts.clear()
                c.guid(foc)
                focus(c.to_ui(foc))
                cycle(posts + list(c.posts))
            yield stp, (c.to_ui(foc) if foc else None), c, state

    def check_step(self, stp, ui, c, state):
        if stp[0] == 'close':                             # no QS page on screen
            return
        shown, box = self.shown(state)
        if ui is not None and QP.UI_FN0 <= ui <= QP.UI_LAST:
            p, m, fb = frames(c)
            want = [(q, 64.0 * p) for q in range(m)]
            self.assertEqual(shown, want, (stp, ui))
            if 1 <= fb < QP.FB_NONE:
                self.assertEqual(box, (32.0 * fb - QP.BOX_W / 2, QP.BOX_W, 1), (stp, ui))
            else:
                self.assertEqual(box[2], 0, (stp, ui))
        else:                                             # a stock id: the Footer's own slots, stock sizes back (R26)
            foot = QP.Model(STOCK_RECS, E.pool_str)
            g = foot.group(foot.named('QSMode'), 'Footer')
            t = Fraction(ui * 100, 3)
            want = []
            for q, slot in enumerate(self.slots):
                cid, = [cc for ob, cc in g['pairs'] if ob == slot]
                if not foot.prop_at(slot, cid, 'collapse', 0, t):
                    want.append((q, 92.0))
            self.assertEqual(shown, want, (stp, ui))
            self.assertEqual(box[1], 92.0, (stp, ui))

    WALK = [('focus', 54), ('focus', 55), ('focus', 54), ('focus', 25), ('focus', 54), ('dial', 54), ('focus', 23),
            ('focus', 25), ('focus', 54), ('close',), ('open',), ('dial', 54), ('focus', 55), ('focus', 54),
            ('close',), ('open',), ('focus', 21)]

    def test_focus_walk_shows_each_tiles_strip(self):
        """QS Test A (54: five options) and B (55: none) with stock tiles (23 RES, 25 FPS, 21 FORMAT) between them,
        the dial on A, QS closed on A and opened again: every step shows the focused id's frames -- or, on a stock id,
        the Footer's slots at the stock size.  (0.0.17test's single variables: SS3689's empty FPS; here A -> stock -> A
        posts A's same frames, which fire only because they were -1 meanwhile.)"""
        for stp, ui, c, state in self.walk(self.WALK):
            self.check_step(stp, ui, c, state)

    def test_frames_reset_when_leaving(self):
        """the container's side of R23 / R25: after leaving an id of ours (to any id, or QS closed on it) its three
        frame variables are -1; only the focused id of ours holds frames"""
        for stp, ui, c, _state in self.walk(self.WALK):
            for u in range(QP.UI_FN0, QP.UI_LAST + 1):
                vals = [c.vars[f'QSC_{r}{u}'][1] for r in 'WKB']
                if stp[0] != 'close' and u == ui:
                    self.assertNotIn(QP.FRAME_RESET, vals, (stp, u))
                else:
                    self.assertEqual(vals, [QP.FRAME_RESET] * 3, (stp, u))

    def test_strip_adds_no_object(self):
        """page_audit's count: the objects of ours on QS_CINE are the 8 tile members and the 7 outside the strip
        (Check, 2 x ChangeScreen, the dial guide's String / BG x 3) -- none under QSMode"""
        m = self.model
        ours = sorted((m.objs[i]['name'], m.text(E.be(m.recs[m.objs[m.objs[i]['parent']]['rec']], 28)))
                      for i in m.objs if i >= QP.OBJ_BASE)
        want = sorted([('String', 'Icon02')] * 8 + [('Check', 'Root'), ('ChangeScreen', 'Root'), ('ChangeScreen', 'Root'),
                                                   ('String', 'Footer'), ('BG', 'String'), ('BG', 'BG'), ('BG', 'BG')])
        self.assertEqual(ours, want)

    def test_stock_values_at_stock_ids_unchanged(self):
        """every stock clip's every prop, at every stock id t(0..48), has its stock value; every stock group keeps its
        pairs (ours only add groups, clips, and keys from t(49))"""
        stock = QP.Model(STOCK_RECS, E.pool_str)
        m = self.model
        for (ob, cid), sc in stock.clips.items():
            oc = m.clips[(ob, cid)]
            for sp in sc.props:
                op, = [pp for pp in oc.props if (pp.name, pp.dim, pp.c) == (sp.name, sp.dim, sp.c)]
                for ui in range(0, 49):
                    t = Fraction(ui * 100, 3)
                    self.assertEqual(QP.prop_value_at(op, t), QP.prop_value_at(sp, t), (ob, cid, sp.name, sp.dim, ui))
        for owner, gs in stock.groups.items():
            for g in gs:
                og = m.group(owner, g['group'])
                self.assertEqual(og['pairs'][:len(g['pairs'])], g['pairs'], (owner, g['group']))


# ---- mutations: each must make at least one test fail ----------------------------------
FUNCS_C = Q1.QT.FUNCS + [('C', 'QS Test C', 'menu_cine_fps', Q1.QT.Q_FINE)]


def boot_c(api3=False, slots=(21, 54, 56, 25, 39, 9, 55, 19)):
    """Container + QSTest (A, B, and with API 4 the fine-mode C = id 56); QS open."""
    t = Q1.tblob(api3=True) if api3 else Q1.tblob(funcs=FUNCS_C)
    c = Q1.boot([(Q1.CNAME, Q1.cblob()[0]), (Q1.TNAME, t)])
    c.layout()
    set_cine(c, slots if not api3 else (21, 54, 23, 25, 39, 9, 55, 19))
    c.posts.clear()
    c.layout()
    return c


def roles(cam):
    """{slot: {role: text}} of the footer's non-blank role texts (v0.2.2: seven roles)"""
    v = texts(cam)
    out = {}
    for q in range(QP.N_SLOT):
        for r in QP.FOOT_ROLES:
            if v[f'QSC_{r}{q}'] != ' ':
                out.setdefault(grid(cam, q), {})[r] = v[f'QSC_{r}{q}']
    return out


@SKIP
class Api4(unittest.TestCase):
    """v0.2.2 / API 4: fine mode, the rear dial, footer grey / custom / mark, QSC_F_TITLE, leave(); API 3
    clients keep the API 3 behaviour."""

    def test_footer_roles(self):
        c = boot_c()
        c.guid(56)
        r = roles(c)
        # five options on slots 3, 5, 7, 9, 11: C1 grey + its reason line, C2 yellow, C3 marked
        # v0.2.3: no second line -> the centred roles (FP white, FR yellow); C1 has one -> the top role FG
        self.assertEqual(r[3], {'FP': 'C0'})
        self.assertEqual(r[5], {'FG': 'C1', 'FN': 'Off'})
        self.assertEqual(r[7], {'FR': 'C2'})
        self.assertEqual(r[9], {'FP': 'C3', 'FM': QP.MARK_TEXT})
        self.assertEqual(box_grid(c), 3)

    def test_fine_mode(self):
        c = boot_c()
        c.guid(56)
        self.assertEqual(c.guid_cur, 1)                        # C has a fine mode: "AEL Further Options"
        posts = press(c, 5, 56)                                # AEL: fine on, the layout stays
        self.assertEqual([n for n, _v in posts if n.startswith('MV_QSMENU')], [])
        self.assertEqual((st(c, 'fine_on'), st(c, 'fines'), st(c, 'sub_open')), (3, 1, -1))
        self.assertEqual(c.guid_cur, 0)                        # no stock "AEL back": no hint
        r = roles(c)
        self.assertEqual((r[5]['FP'], r[7], r[9]['FP']), ('<!menu_arrow_M_left,CENTER>', {'FP': 'N=0', 'FM': QP.MARK_TEXT},
                                                          '<!menu_arrow_M_right,CENTER>'))
        press(c, 1, 56)                                        # front dial: 1 step
        self.assertEqual(roles(c)[7], {'FP': 'N=1'})
        press(c, 3, 56)                                        # rear dial: +10 (API 4)
        self.assertEqual((plain(texts(c)['QSC_V3']), st(c, 'rears')), ('N=11', 1))
        press(c, 4, 56)
        self.assertEqual(plain(texts(c)['QSC_V3']), 'N=1')
        press(c, 5, 56)                                        # AEL again: fine off, the list is back
        self.assertEqual(st(c, 'fine_on'), 0)
        self.assertIn('FG', roles(c)[5])
        self.assertIn(QP.HINT_MORE, [v for n, v in c.posts if n == 'QS_FooterGuid1'][-1:])   # v0.2.3: our hint back
        press(c, 5, 56)                                        # fine on, then the focus moves away: off
        c.guid(54)
        self.assertEqual(st(c, 'fine_on'), 0)
        press(c, 5, 56)                                        # fine on, then QS closes: off
        c.layout()
        self.assertEqual(st(c, 'fine_on'), 0)

    def test_title_text_and_leave(self):
        c = boot_c()
        v = texts(c)
        self.assertEqual(v['QSC_L3'], 'QS Test C')             # QSC_F_TITLE: the label as the title
        self.assertEqual(v['QSC_L2'], ' ')                     # A: the borrowed icon look, no text
        n = st(c, 'leaves')
        self.assertEqual(st(c, 'n_leave'), 1)
        mine = Q1.T.blocks(c)[Q1.TNAME]
        mine += c.w(mine + 48 + 12) + 60 * 16 + 20             # QSTest's struct st: f[16], t, leaves
        m = c.w(mine)
        c.layout()
        self.assertEqual((st(c, 'leaves'), c.w(mine)), (n + 1, m + 1))   # every layout load calls the client's leave()
        press(c, 1, 56)
        self.assertEqual((st(c, 'leaves'), c.w(mine)), (n + 1, m + 1))   # never from the key path

    def test_api3_client_keeps_api3(self):
        c = boot_c(api3=True)
        press(c, 3, 54)                                        # rear dial on an API 3 function: +1
        self.assertEqual(plain(texts(c)['QSC_V2']), 'N=1')
        self.assertEqual(st(c, 'rears'), 0)
        press(c, 5, 54)
        v = texts(c)
        look = QP.qs_icon_looks(['menu_crop'])[0][0]
        self.assertEqual(v['QSC_L1'], f'<!{E.pool_str(look)},CENTER>')        # tile 1: the look
        self.assertEqual((v['QSC_L4'], plain(v['QSC_V4'])), ('<!menu_select_lock,CENTER>', 'LOCK'))   # lock over the title
        self.assertEqual(st(c, 'n_leave'), 0)



def boot_t(texts=(), funcs=None, slots=(21, 54, 56, 25, 39, 9, 55, 19)):
    """boot_c with QSTest's strings replaced (build_qstest texts=)"""
    t = Q1.tblob(funcs=funcs or FUNCS_C, texts=tuple(dict(texts).items()))
    c = Q1.boot([(Q1.CNAME, Q1.cblob()[0]), (Q1.TNAME, t)])
    c.layout()
    set_cine(c, slots)
    c.posts.clear()
    c.layout()
    return c


@SKIP
class Recipe024(unittest.TestCase):
    """v0.2.4 (RECIPE round): footer options wider than a 128 px slot get a wider pitch and fewer at once; a value's
    "[...]" part is plain (bold "3", thin "[1,2,1]")."""

    def slots(self, c):
        return sorted(roles(c)), box_grid(c), st(c, 'foot_pitch')

    def test_short_lines_keep_the_128_px_pitch(self):
        c = boot_t()
        c.guid(56)
        self.assertEqual(self.slots(c), (SLOTS, SLOTS[0], 2))

    def test_a_long_reason_widens_the_pitch(self):
        # "SOFT →S.HBIN1 S.VBIN1" ~ 184 px: wider than 3 x 64 - 10 -> pitch 4, four options at slots 1, 5, 9, 13
        c = boot_t({'Off': 'SOFT \u2192S.HBIN1 S.VBIN1'})
        c.guid(56)
        self.assertEqual(self.slots(c), ([1, 5, 9, 13], 1, 4))
        self.assertEqual(roles(c)[5]['FG'], 'C1')
        for _ in range(4):                                      # the window follows the dial: C4 at the end
            press(c, 1, 56)
        got, box, _p = self.slots(c)
        self.assertEqual((got, box, roles(c)[13]['FP']), ([1, 5, 9, 13], 13, 'C4'))

    def test_a_long_label_counts(self):
        c = boot_t({'C2': 'LONGLABEL12'})                     # ~108 px small-font, 4/3 as a label: pitch 3, five
        c.guid(56)
        self.assertEqual(self.slots(c), ([1, 4, 7, 10, 13], 1, 3))

    def test_an_even_count_takes_an_even_pitch(self):
        c = boot_t({'STEP 1': 'STEP 1 ABCDEFGHIJKL'}, funcs=Q1.QT.FUNCS, slots=(21, 54, 23, 25, 39, 9, 55, 19))
        press(c, 5, 54)
        c.guid(72)                                              # "Toggle": Off | On, On's small ~150 px
        got, box, p = self.slots(c)
        self.assertEqual((got, p), ([5, 9], 4))

    def test_the_window_centres_the_current_option(self):
        """10-30 (mutation survivor 'window not re-centred'): ten options at pitch 3 (five at once): the current one
        sits in the middle slot (7) while it can, the window clamps at both ends"""
        src = (Q1.QT.HERE / 'qstest.c').read_text()
        old = ('    for (u32 k = 0; k < 5u; k++) f->label[k] = d->opt[k];\n    f->small[1] = d->off;\n'
               '    f->grey = 2u; f->custom = 4u; f->mark = 8u;\n    f->n = 5;\n'
               '    f->cur = qt_mod5(d->count < 0 ? -d->count : d->count);\n    return 5;')
        self.assertEqual(src.count(old), 1)
        src = src.replace(old, '    for (u32 k = 0; k < 10u; k++) f->label[k] = d->opt[k % 5u];\n    f->n = 10;\n'
                               '    u32 c = (u32)(d->count < 0 ? -d->count : d->count);\n    while (c >= 10u) c -= 10u;\n'
                               '    f->cur = c;\n    return 10;')
        with tempfile.TemporaryDirectory(prefix='qsp-window-') as t:
            f = pathlib.Path(t) / 'qstest.c'
            f.write_text(src)
            blob = Q1.QT.build(funcs=FUNCS_C, src=f, texts=(('C2', 'LONGLABEL12'),))
        c = Q1.boot([(Q1.CNAME, Q1.cblob()[0]), (Q1.TNAME, blob)])
        c.layout()
        set_cine(c, (21, 54, 56, 25, 39, 9, 55, 19))
        c.layout()
        c.guid(56)
        boxes = []
        for _ in range(10):
            got, box, p = self.slots(c)
            self.assertEqual((got, p), ([1, 4, 7, 10, 13], 3))
            boxes.append(box)
            press(c, 1, 56)
        self.assertEqual(boxes, [1, 4, 7, 7, 7, 7, 7, 7, 10, 13])

    def test_bracket_part_in_the_plain_font(self):
        funcs = Q1.QT.FUNCS + [('D', '3[1;2]', '', 0)]
        c = boot_t(funcs=funcs, slots=(21, 54, 56, 25, 39, 9, 55, 19))
        v = texts(c)['QSC_V3']
        self.assertEqual(v, '<!font_menu_LB_3,CENTER>[1;2]')     # 0.0.9test: the bold glyphs again (0.0.8: Digits)


def _s(*parts):
    """font_S markup: a string of plain characters / ('unit', image tail) pieces"""
    out = ''
    for p in parts:
        if isinstance(p, tuple):
            out += f'<!font_S_{p[1]},CENTER>'
        else:
            for ch in p:
                if ch == ' ':
                    out += ' '
                elif ch.isdigit():
                    out += f'<!font_S_{ch},CENTER>'
                elif ch.isalpha():
                    out += f'<!font_S_id_{ch},CENTER>'
                else:
                    out += {'.': '<!font_S_kigou_01,CENTER>', '/': '<!font_S_kigou_05,CENTER>',
                            '+': '<!font_S_kigou_07,CENTER>', '×': '<!font_S_kigou_09,CENTER>',
                            '-': '<!font_S_kigou_04,CENTER>'}[ch]
    return out


@SKIP
class TextRule(unittest.TestCase):
    """0.0.9test, Bei 2026-11-26 (QS_TILE_DRAWING.md §7, after SS3670): the small line is the client's text as written,
    in the plain font (grey by the tile's Color clip) -- '·', '~', lower case, yellow -> the one grey line; the value
    (§4d): upper case except a unit after a number, 'x' between digits -> ×, '·' / '~' dropped, in the font_menu_LB
    glyphs inline (characters the set lacks stay text), too wide for the tile -> the plain font (live 3), no cut.
    Through the ARM qc_norm / qc_expand (QSTest's strings replaced: A's small 'STEP 1', the Toggle's value 'Off')."""
    SMALL = ['12bit', '9 recipes', 'LL ~132', '3008×1994 · 1x2+RW', '35.9 × 24.0 mm', 'RS 12.6 ms']
    BIG = [('12bit', big('12BIT')), ('3K', big('3K')), ('29.97', big('29.97')), ('OG', big('OG')),
           ('DNG', big('DNG')), ('12b 1x2', '12B 1×2'),   # wider than VALUE_W in the bold glyphs: plain (live 3)
            ('2.5s', big('2.5') + 's'), ('x2', big('X2')),
           ('LL ~132', 'LL 132'),                           # too wide in the bold glyphs (a space counts 40 px): plain
 ('3[1;2]', big('3') + '[1;2]'),
           ('h min', big('H MIN')), ('3K \u00b7 2', big('3K 2')),
           ('abcdefghijklmnop', 'ABCDEFGHIJKLMNOP')]          # wider than the tile: the plain font, not cut

    def test_small_line_is_the_clients_text(self):
        for src in self.SMALL:
            c = boot_t({'STEP 1': src})
            self.assertEqual(texts(c)['QSC_Sraw2'], src, src)

    def test_value_table(self):
        for src, want in self.BIG:
            c = boot_t({'Off': src})
            c.guid(54)
            press(c, 5, 54)                                    # the sub-QS: tile 3 = Toggle, its value 'Off'
            self.assertEqual(texts(c)['QSC_V3'], want, src)
            self.assertEqual(st(c, 'big_cut'), 0, src)

    def test_a_change_in_the_yellow_line_alone_is_posted(self):
        """0.0.10test: the yellow (approximate) small line is compared like the others -- a change in it alone posts the
        tile's next frame (the probe changes the Toggle tile's approximate line; nothing else changes)"""
        c = boot_c()
        c.guid(54)
        press(c, 5, 54)                                        # the sub-QS
        press(c, 1, 72)                                        # Toggle -> On: its small line approximate (yellow)
        self.assertEqual(texts(c)['QSC_Y3'], 'STEP 1')
        base = c.st() + LAYOUT['dbg_tile']
        for i, w in enumerate((3, 5, ord('W'), 0)):
            c.put(base + 4 * i, w)
        c.posts.clear()
        c.guid(72)
        self.assertEqual(texts(c)['QSC_Y3'], 'WWWWW')
        self.assertEqual(texts(c)['QSC_S3'], ' ')
        self.assertEqual(len([n for n, _x in c.posts if n == 'QSC_F3']), 1)

    def test_development_small_line_probe(self):
        """qc_dbg_small (development only, state words set with the shell): tile k's small line replaced by a string of
        dbg_len bytes -- plain characters, or the font_S glyph markup of 0.0.8test; off by default."""
        c = boot_t()
        self.assertEqual(texts(c)['QSC_Sraw2'], 'STEP 1')
        base = c.st() + LAYOUT['dbg_tile']
        for words, want in (((2, 30, ord('W'), 0), 'W' * 30), ((2, 25, 0, 0), ('0123456789' * 3)[:25]),
                            ((2, 66, ord('1'), 1), '<!font_S_1,CENTER>' * 3)):
            for i, w in enumerate(words):
                c.put(base + 4 * i, w)
            c.guid(54)
            self.assertEqual(texts(c)['QSC_Sraw2'], want, words)
            self.assertEqual(texts(c)['QSC_Sraw7'], ' ')                      # other tiles: their own
        self.assertEqual(c.w(c.st() + LAYOUT['dbg_shown']) > 0, True)
        c.put(base, 0)
        c.guid(54)
        self.assertEqual(texts(c)['QSC_Sraw2'], 'STEP 1')


@SKIP
class MainQS(unittest.TestCase):
    """v0.2.3 (live run 4, the main QS screen): a one-line option centred and the mark thin; no borrowed icon on a
    QSC_F_TITLE tile; our tiles set the hint text (QS_FooterGuid1) themselves."""

    @classmethod
    def setUpClass(cls):
        cls.cam = boot_c()
        cls.model = QP.Model(stream(parse(cls.cam)), text_of(cls.cam))

    def drawn(self, var):
        """(rect, font size) of the strip's drawText bound to `var` (0.0.17test: in a stock footer slot)"""
        m = self.model
        flex = m.named('Image', m.named('Image', m.named('QSMode')))
        for slot in m.children(flex):
            binds = {m.values(i)['component-id']: m.values(i)['variable-name']
                     for i in m.events(slot, 'appVariableEvent').values()}
            for i in m.comps(slot, 'drawText'):
                if binds.get(E.be(m.recs[i], 24)) == var:
                    d = m.values(i)
                    return struct.unpack('>4f', d['rect']), d['font-size']
        raise AssertionError(var)

    def test_one_line_label_centred_and_mark_thin(self):
        for j in (0, 4, 9):
            top, size = self.drawn(f'QSC_FL{j}')
            for r in ('FP', 'FQ', 'FR'):
                rect, rsize = self.drawn(f'QSC_{r}{j}')
                self.assertEqual(rect[1] + rect[3] / 2, QP.FOOT_H / 2, (r, j))      # centred in the box
                self.assertEqual((rect[0], rect[2], rect[3], rsize), (top[0], top[2], top[3], size))   # same text
            (_x, y, _w, h), msize = self.drawn(f'QSC_FM{j}')
            lab = self.drawn(f'QSC_FP{j}')[0]
            self.assertLessEqual((h, msize), (12.0, 12))                                # thin
            self.assertGreaterEqual(y, lab[1] + lab[3] / 2 + QP.FOOT_SIZE['FP'] / 2)   # under the centred label
            self.assertLessEqual(y + h, QP.FOOT_H)                                       # inside the box

    def test_title_function_has_no_icon(self):
        """boot_c: tile 2 = A (menu_crop look, an icon), tile 3 = C (QSC_F_TITLE): Icon01 width / height 0 at C's id"""
        m = self.model
        looks = dict(zip(info()['icons'], QP.qs_icon_looks(info()['icons'])))
        for k in (2, 3):
            i1 = m.named('Icon01', m.named(f'QS_CINE{k}'))
            (ob, cid), = [p for p in m.group(i1, 'Icon01_CINE')['pairs'] if p[0] == i1]
            a, c = Fraction(49 * 100, 3), Fraction(51 * 100, 3)
            self.assertEqual(QP.f32(m.prop_at(ob, cid, 'size', 0, a)), looks['menu_crop'][QP.LOOK_SIZE], k)
            self.assertNotEqual(m.prop_at(ob, cid, 'size', 0, a), 0.0)
            self.assertEqual((m.prop_at(ob, cid, 'size', 0, c), m.prop_at(ob, cid, 'rect', 2, c)), (0.0, 0.0), k)
        self.assertEqual(texts(self.cam)['QSC_L3'], 'QS Test C')                       # the title text stays

    def test_own_title_image(self):
        """0.0.14test (Bei 2026-11-26: private icons): a QSC_F_TITLE function naming QS-Share's own image (qss_recipe)
        shows it in its tile's Icon01 -- the image key a borrowed string id resolving to the image's name, the stock
        FORMAT look (150 wide at x 53) -- and no text title; a title function naming a stock icon keeps its text and
        no icon.  The page gets no object for it (the same records and objects as the standard boot)."""
        funcs = [('A', 'RECIPE', 'qss_recipe', 4), ('B', 'Text', 'menu_wb', 4)]
        c = Q1.boot([(Q1.CNAME, Q1.cblob()[0]), (Q1.TNAME, Q1.QT.build(funcs=funcs))])
        c.layout()
        set_cine(c, (21, 54, 55, 25, 39, 9, 19, 17))
        c.layout()
        m = QP.Model(stream(parse(c)), text_of(c))
        self.assertEqual(len(m.objs), len(self.model.objs))
        for k in (2, 3):
            i1 = m.named('Icon01', m.named(f'QS_CINE{k}'))
            (ob, cid), = [p for p in m.group(i1, 'Icon01_CINE')['pairs'] if p[0] == i1]
            a, b = Fraction(49 * 100, 3), Fraction(50 * 100, 3)
            img = m.prop_at(ob, cid, 'image', 0, a)
            self.assertEqual(text_of(c)(img), 'qss_recipe_qs', k)          # 0.0.15test: the tile image (the list has qss_recipe)
            at = (img + 0x80000000) & 0xFFFFFFFF
            self.assertEqual(c.call(0xC05E61C8, r0=Q1.F6.READER, r1=at, thumb=True)[0], 1)   # borrowed: never freed
            self.assertEqual(tuple(m.prop_at(ob, cid, n, d, a) for n, d in (('rect', 2), ('size', 0), ('position', 0))),
                             (150.0, 150.0, 53.0), k)
            self.assertEqual((m.prop_at(ob, cid, 'size', 0, b), m.prop_at(ob, cid, 'rect', 2, b)), (0.0, 0.0), k)
        v = texts(c)
        self.assertEqual((v['QSC_L2'], v['QSC_L3']), (' ', 'Text'))

    def test_hint_text_ours(self):
        c = boot_c()
        hint = lambda: [v for n, v in c.posts if n == 'QS_FooterGuid1']
        c.posts.clear()
        c.guid(54)                                             # A: sub-items -> our "AEL Further Options"
        self.assertEqual(hint(), [QP.HINT_MORE])
        c.posts.clear()
        c.guid(55)                                             # B: none -> no text (the stock K's frame cleared)
        self.assertEqual(hint(), [0])
        c.guid(56)
        posts = press(c, 5, 56)                                # fine mode: no stock "AEL back" -> none
        self.assertEqual([v for n, v in posts if n == 'QS_FooterGuid1'][-1], 0)
        press(c, 5, 56)
        posts = press(c, 5, 54)                                # A's sub-QS: none
        self.assertEqual([v for n, v in posts if n == 'QS_FooterGuid1'][-1], 0)
        posts = press(c, 5, 70)                                # back on A: ours again
        self.assertEqual([v for n, v in posts if n == 'QS_FooterGuid1'][-1], QP.HINT_MORE)
        c.posts.clear()
        c.guid(23)                                             # a stock tile: the stock value back (0.0.6test)
        self.assertEqual(hint(), [c.appvars['QS_FooterGuid1']])


MUTANTS = [
    # 0.0.8test step 3 (one object per tile, the stock value-group form, texts by frame) -- the 0.0.7test mutants of the
    # value-group hiding, the markers, T1 (texts in our objects, posted text roles, bold / wide value rules) are gone
    # with that code (removed from this list, not survived)
    ('data: one stock value group shows our member', 'qs', 'stockshows'),
    # 0.0.14test: own title images (MainQS.test_own_title_image)
    ('own image: QS look image word not turned into its string id', 'qsct.c', '        if (sel == 0u) *v = qc_img(s, *v);', ''),
    ('own image: QS look of a title function still width 0', 'qsct.c', ' && !qc_own_icon(s, fi) && (sel == 1u', ' && (sel == 1u'),
    ('own image: the text title stays over it', 'qsct.c', 'l = id != INT_MAIN && qc_own_icon(s, (u32)i) ? qc_blank(s) : s->f[i].label;',
     'l = s->f[i].label;'),
    ('data: our group shows Digits (0.0.8test)', 'qs', 'digitsshown'),
    ('data: small lines without their colour', 'qs', 'smallwhite'),
    ('data: no replay of our group on an id change', 'qs', 'noidplay'),
    ('data: member clips on its drawText locals (0.0.10test, SS3673)', 'qs', 'clipclash'),
    ('data: no grey replay on an id change (0.0.11test, SS3676)', 'qs', 'nogreyreplay'),
    ('data: our group does not show our member', 'qs', 'nosmallshow'),
    ('data: QSMENU 150 not off', 'qs', 'no150'),
    ('data: 118 / 119 / 150 not off', 'qs', 'noformatoff'),
    ('data: frame event not type-gated', 'qs', 'frameungated'),
    ('data: the id group does not hide our member', 'qs', 'noidhide'),
    ('approximate small line not yellow', 'qsct.c', 'qc_expand(s, ts, TXT_BYTES, approx ? qc_blank(s) : small, FONT_PLAIN);',
     'qc_expand(s, ts, TXT_BYTES, small, FONT_PLAIN);'),
    ('yellow buffer not compared', 'qsct.c', ' || !qc_same(ty, s->txt[k][R_Y][sel])) {', ') {'),
    ('frame not posted', 'qsct.c', '                ((fn3)POST_INT)(0, (u32)(uintptr_t)qc_name(s, S_FRM + k), 1u + sel);\n', ''),
    ('buffers not switched', 'qsct.c', '                sel ^= 1u;\n', ''),
    ('texts posted for stock ids', 'qsct.c', '        if (ui[k] >= UI_BASE) {', '        if (1) {'),
    ('value not normalised', 'qsct.c', 'qc_norm(tmp, TXT_BYTES, v, 0, &s->big_cut);', 'qc_expand(s, tmp, TXT_BYTES, v, FONT_PLAIN);'),
    ('small line in the glyphs (0.0.8test)', 'qsct.c', 'qc_expand(s, ts, TXT_BYTES, approx ? qc_blank(s) : small, FONT_PLAIN);',
     'qc_expand(s, ts, TXT_BYTES, approx ? qc_blank(s) : small, FONT_BIG);'),
    ('wide values stay bold', 'qsct.c', 'qc_value_width(s, tmp) > VALUE_W ? FONT_PLAIN : FONT_BIG', 'FONT_BIG'),
    ('lock image normalised', 'qsct.c', "if (v[0] == '<' && v[1] == '!') qc_expand(s, tv, TXT_BYTES, v, FONT_PLAIN);", 'if (0) {}'),
    ('probe always off', 'qsct.c', 'if (s->dbg_tile != k + 1u || !s->dbg_len) return sm;', 'return sm;'),
    ('probe on every tile', 'qsct.c', 'if (s->dbg_tile != k + 1u || !s->dbg_len) return sm;', 'if (!s->dbg_tile || !s->dbg_len) return sm;'),
    ('probe glyph mode ignored', 'qsct.c', '    if (s->dbg_glyph) {', '    if (0) {'),
    ('units anywhere', 'qsct.c', 'if (u && (dig || (prev == \'/\' && u == 4u))) {', 'if (u) {'),
    ('x always the times sign', 'qsct.c', "(c | 0x20u) == 'x' && i && (u8)t[i - 1] >= '0'", "(c | 0x20u) == 'x' && 1"),
    ('middle dot kept', 'qsct.c', '        if (c == 0xC2u && (u8)t[i + 1] == 0xB7u) { i += 2; continue; }         /* U+00B7 */\n', ''),
    ('tilde kept', 'qsct.c', "        if (c == '~') { i++; continue; }\n", ''),
    ('lower case kept', 'qsct.c', "d[n++] = (char)(x >= 'a' && x <= 'z' ? x - 0x20u : x);", 'd[n++] = (char)x;'),
    ('value cut again (0.0.8test)', 'qsct.c', '#define BIG_MAX 0xFFFFu', '#define BIG_MAX 13u'),
    ('text keys on one buffer', 'qsct.c', '&s->txt[arg >> 3][(arg >> 1) & 3u][arg & 1u][0] - SL_ALIAS;', '&s->txt[arg >> 3][(arg >> 1) & 3u][0][0] - SL_ALIAS;'),
    # 0.0.7test (Bei 2026-11-25: ours the way stock adds a function)
    ('data: our grey not type-gated -- the white K (<= 0.0.5test)', 'qs', 'greyungated'),
    ('data: no retry event (0.0.7test)', 'qs', 'noretry'),
    ('data: no QS_AELbtn write on our ids (0.0.7test)', 'qs', 'noaelbtn'),
    ('retry by posting the key itself (<= 0.0.6test)', 'qsct.c', '((fn3)POST_INT)(0, (u32)(uintptr_t)qc_name(s, S_RT), ++s->rt_seq);',
     '((fn3)POST_INT)(0, (u32)(uintptr_t)qc_name(s, S_KEY), CODE_RETRY);'),
    ('retry asked with the same value (0.0.7test)', 'qsct.c', '++s->rt_seq);', 's->rt_seq);'),
    ('half reserve back (0.0.5test)', 'qsct.c', '    return n + W(cur + GUI_STRBUF_USED) <= GUI_STRBUF_MAX;',
     '    return n + W(cur + GUI_STRBUF_USED) <= GUI_STRBUF_MAX - 0x200u;'),
    ('guide text not given back (0.0.6test)', 'qsct.c', '        if (!ours_qs(s, id)) qc_guid1_back(s, id);', '        (void)0;'),
    ('guide text given back for id 3 too (0.0.6test)', 'qsct.c', '    if (id == GUID1_STOCK_ID) return;\n', ''),
    ('guide text read at every write (0.0.6test)', 'qsct.c', '    if (!s->guid1_held) {', '    if (1) {'),
    ('guide text not given back at the QS close (0.0.6test)', 'qsct.c', '        qc_guid1_back(s, 0xFFFFFFFFu);', ''),
    ('QS_AELbtn written from C again (v0.3.2 form)', 'qsct.c', '            qc_guid1(s, h ? (inner ? HINT_BACK : HINT_MORE) : 0u);',
     '            qc_guid1(s, h ? (inner ? HINT_BACK : HINT_MORE) : 0u); ((fn3)POST_INT)(0, 0xC2DAAD34u, 1u);'),
    # 0.0.4test: the GUI's pending-text arena (StrBuf)
    ('a text the GUI would drop is posted anyway (0.0.4test)', 'qsct.c', '    if (!qc_text_fits(s, t)) {', '    if (0) {'),
    ('a retry asked for every held-back text (0.0.4test)', 'qsct.c', '        if (!s->retry) {  ', '        if (1) {          '),
    ('the retry posts no texts (0.0.4test)', 'qsct.c',
     'if (s->phase == PH_READY && s->qs_ready) { qc_texts(s); qc_focus(s, s->focus, 0); }\n        (void)held;',
     '(void)held;'),
    ('the retry is handled as a key (0.0.4test)', 'qsct.c', '    if (code == CODE_RETRY) {    ', '    if (0) {                     '),
    ('retry flag never cleared (0.0.4test)', 'qsct.c', '        s->retry = 0;      ', '        ;                  '),
    ('fit test off by one (0.0.4test)', 'qsct.c', 'return n + W(cur + GUI_STRBUF_USED) <= GUI_STRBUF_MAX;',
     'return n + W(cur + GUI_STRBUF_USED) < GUI_STRBUF_MAX;'),
    ('fit test counts the terminator (0.0.4test)', 'qsct.c', 'return n + W(cur + GUI_STRBUF_USED) <= GUI_STRBUF_MAX;',
     'return n + 1u + W(cur + GUI_STRBUF_USED) <= GUI_STRBUF_MAX;'),
    ('arena read at the wrong word (0.0.4test)', 'qsct.c', '#define GUI_STRBUF_USED 0x14C28u', '#define GUI_STRBUF_USED 0x14C2Cu'),
    ('arena read without the buffer pointer check (0.0.4test)', 'qsct.c',
     '    if (cur < 0xC0000000u || (cur & 3u)) return 1;', '    if (cur & 3u) return 1;'),
    # equivalent since 0.0.8test, not listed: 'blank posted for the variables just defined' (the tile buffers' blank init)
    # -- a tile's texts are no text posts now; its first frame is always posted (frm_posted) before the page can show it
    ('footer blanks posted for the variables just defined (0.0.4test)', 'qsct.c',
     "        for (u32 r = 0; r < N_FROLE; r++) { s->ftxt[j][r][0][0] = ' '; s->ftxt[j][r][0][1] = 0; s->f_sel[j][r] = 0; }", ''),
    # v0.2.3 (live run 4, main QS)
    ('data: one-line labels at the top (v0.2.3)', 'qs', 'footertop'),
    ('data: the v0.2.2 mark (v0.2.3)', 'qs', 'fatmark'),
    ('one-line label in the top role (v0.2.3)', 'qsct.c', 'else if (f.label[o]) t[grey ? 8 : cu ? 9 : 7] = f.label[o];',
     'else if (f.label[o]) t[grey ? 3 : cu ? 4 : 0] = f.label[o];'),
    ('spinner arrows in the top role (v0.2.3)', 'qsct.c', 't[7] = (const char *)(s->block + s->cfg->arrow_off[j == 2u]);',
     't[0] = (const char *)(s->block + s->cfg->arrow_off[j == 2u]);'),
    ('title function keeps the borrowed icon (v0.2.3)', 'qsct.c',
     'if (fi < n && (s->fx[fi].flags & QSC_F_TITLE) && !qc_own_icon(s, fi) && (sel == 1u || sel == 2u)) *v = 0;', ''),
    ('hint text left to the stock (v0.2.3)', 'qsct.c', '            qc_guid1(s, h ? (inner ? HINT_BACK : HINT_MORE) : 0u);', ''),
    ('hint text always "more" (v0.2.3)', 'qsct.c', 'qc_guid1(s, h ? (inner ? HINT_BACK : HINT_MORE) : 0u);',
     'qc_guid1(s, HINT_MORE);'),
    # 'nomenu' / 'menuopen' (v0.2.1's MENU switch) and the MENU-return / hint-switch mutants of qsct.c are equivalent
    # while MENU_BACK is off (v0.2.2 default): not listed
    # 0.0.19test: 'nocursoroff' retired -- its target (0.0.18's QS_QSMode 49..72 event) is gone; our box is off by
    # the Position frame FB_NONE ('cursornoon' covers the Position play)
    ('data: no footer strip (fix 2)', 'qs', 'nostrip'),
    ('data: no headphone closing key', 'qs', 'noclose'),
    ('data: tile events keep range 48', 'qs', 'norange'),
    ('data: dial controlValue keeps max 48', 'qs', 'nodialmax'),
    ('data: key intervals end at 1600', 'qs', 'nointerval'),
    ('data: our keyEvent never enabled', 'qs', 'noourkey'),
    ('data: text bound to the wrong component', 'qs', 'nobind'),
    ('data: header not updated', 'qs', 'noheader'),
    ('data: no Dial ON for our ids', 'qs', 'nodialon'),
    ('data: AEL writes the dial code', 'qs', 'aelcode'),
    ('data: no icon look keys', 'qs', 'nolook'),
    ('data: footer edits the shared recipe records', 'qs', 'footershared'),
    ('base not swapped', 'qsct.c', '    W(reader + R_BASE) = out - pos;\n', '    W(reader + R_BASE) = base;\n'),
    ('position not put past the stock record', 'qsct.c', '    W(reader + R_POS) = pos + t->len;', '    W(reader + R_POS) = pos + t->out_len;'),
    ('foreign copy edited', 'qsct.c', '    if (base != NBU_BASE) { s->qs_foreign++; return next(reader); }  /* another layer\'s copy */', ''),
    ('fnv not checked', 'qsct.c', '    if (rd_be(src + 4u) != t->len || fnv_bytes(src, t->len) != t->fnv) return 1;', '    if (rd_be(src + 4u) != t->len) return 1;'),
    # equivalent, not listed: the size written at the first appended record ignoring the
    # inserts -- no anchor record of this table has an insert of its own
    ('patches not applied', 'qsct.c', '        wr_be(out + pt->out, v);', '        (void)v;'),
    ('released while loading it', 'qsct.c', '    if (held == layout || !qc_releasable(held)) return;             /* later */', '    if (!qc_releasable(held)) return;'),
    ('v3 given the tree', 'qsct.c', '    ((fn1)RCACHE_V3)(RCACHE);', '    ((fn1)RCACHE_V3)(held);'),
    ('released every time', 'qsct.c', '    s->qs_boot = 1;\n    s->qs_inreload = 1;', '    s->qs_inreload = 1;'),
    ('fresh parse not counted (fix 6)', 'qsct.c', 's->qs_boot = 1; s->qs_fresh++; return;', 's->qs_boot = 1; return;'),
    ('QS layer failure still offers functions', 'qsct.c', '    if (n && (s->qs_result = qc_qs_build(s, n)) != 0) { s->freeze = F_QS; n = 0; }', '    if (n) s->qs_result = qc_qs_build(s, n);'),
    ('key not reset', 'qsct.c', '    ((fn3)POST_INT)(0, (u32)(uintptr_t)qc_name(s, S_KEY), 0);\n    /* 0.0.8test', '    /* 0.0.8test'),
    ('dial direction', 'qsct.c', 'code == CODE_UP || code == CODE_RUP ? 1 : -1', 'code == CODE_UP || code == CODE_RUP ? -1 : 1'),
    ('lock ignored', 'qsct.c', '    if (qc_locked(s, (u32)i)) { s->locked++; return; }\n    u32 fp = item', '    u32 fp = item'),
    ('sub-QS keeps the function in place (§10)', 'qsct.c', 'u32 id = k == 0 ? UI_MAIN :', 'u32 id = k == k0 ? UI_BASE + i :'),
    ('sub-QS focus not on tile 1 (§10)', 'qsct.c', '    ((fn3)POST_INT)(0, s->cfg->focuspos_name, at);\n', ''),
    ('return does not restore', 'qsct.c', '        ((fn3)POST_INT)(0, QS_NAME0 + 0x10u * k, ui);\n        if (k == home)', '        if (k == home)'),
    ('return focus not on the own tile (§10)', 'qsct.c', '    if (focus && home < 8u) {\n        ((fn3)POST_INT)(0, s->cfg->focuspos_name, home);\n', '    if (focus && home < 8u) {\n'),
    ('return leaves the focus stale', 'qsct.c', '        ((fn3)POST_INT)(0, s->cfg->qsmode_name, fui);', ''),
    ('layout load keeps the sub-QS', 'qsct.c', '        if (s->sub_open >= 0) qc_sub_close(s, 0);', ''),
    ('texts posted every time', 'qsct.c', '    if (i < cap && t[i] == cur[i]) return;                       /* unchanged */', ''),
    ('grey never posted', 'qsct.c', '            s->g_last[k] = g;\n            ((fn3)POST_INT)(0, (u32)(uintptr_t)qc_name(s, S_G + k), g);', '            s->g_last[k] = g;'),
    ('sub ids not converted', 'qsct.c', 's->tab_n = n + s->n + extra(s);', 's->tab_n = n + s->n;'),
    ('headphone guard: functions only', 'qsct.c', 'ours_qs(s, W(((fn0)QS_STATE)() + QS_FOCUS))', 'ours(s, W(((fn0)QS_STATE)() + QS_FOCUS))'),
    ('lock icon ignored (fix 5)', 'qsct.c', '                if (x->slock[j]) {', '                if (0) {'),
    ('tile 1 without the function look (fix 5)', 'qsct.c', '                    l = mk;\n                }\n            } else {', '                }\n            } else {'),
    ('footer not following the dial (fix 2)', 'qsct.c', '        qc_focus(s, foc, 1);                                        /* the footer follows the dial */', ''),
    ('footer box never drawn (fix 2)', 'qsct.c', '            if (o == f.cur) box = 16u + p * (2u * j + 1u) - p * m;', ''),
    ('spinner ignored', 'qsct.c', 'u32 box = FB_NONE, spin = n && f.spin,', 'u32 box = FB_NONE, spin = 0,'),
    # 0.0.17test: the strip in the stock slots (StripLayout, Footer, PageStrip)
    ('strip: box off by one slot', 'qsct.c', '            if (o == f.cur) box = 16u + p * (2u * j + 1u) - p * m;',
     '            if (o == f.cur) box = 16u + p * (2u * j + 3u) - p * m;'),
    ('strip: shown count not posted', 'qsct.c', '    ((fn3)POST_INT)(0, (u32)(uintptr_t)qc_name(s, S_IDK + o), m);\n', '\n'),
    ('strip: pitch frame not posted', 'qsct.c', '    ((fn3)POST_INT)(0, (u32)(uintptr_t)qc_name(s, S_IDW + o), p);\n', '\n'),
    # 0.0.19test (H1; R23-R26)
    ('H1: no -1 when the focus leaves an id (0.0.17test SS3689)', 'qsct.c', '    if (s->ft_ui && s->ft_ui != ui) qc_frame_reset(s);\n', '\n'),
    ('H1: no -1 when QS is left on an id', 'qsct.c', '        if (was_qs) qc_frame_reset(s);', '        (void)0;'),
    ('H1: the -1 at QS left posted before the frames (the cycle keeps the frames)', 'qsct.c',
     '        qc_focus(s, W(((fn0)QS_STATE)() + QS_FOCUS), 0);          /* the strip of the tile QS opens on */\n        if (was_qs) qc_frame_reset(s);',
     '        if (was_qs) qc_frame_reset(s);\n        qc_focus(s, W(((fn0)QS_STATE)() + QS_FOCUS), 0);'),
    ('H1: the box frame of the id before', 'qsct.c', '    ((fn3)POST_INT)(0, (u32)(uintptr_t)qc_name(s, S_IDB + o), box);', '    ((fn3)POST_INT)(0, (u32)(uintptr_t)qc_name(s, S_IDB + (o ? o - 1u : 1u)), box);'),
    ('H1: frames registered 0, not -1', 'qsct.c', 'k - S_IDW < 3u * N_IDS ? FRAME_RESET : 0u;', 'k - S_IDW < 3u * N_IDS ? 0u : 0u;'),
    ('data: H1 events on one shared variable (0.0.17test)', 'qs', 'h1sharedvar'),
    ('data: H1 no stock-geometry restore on stock ids', 'qs', 'h1norestore'),
    ('data: H1 frame events admit -1', 'qs', 'h1minus1'),
    ('data: H1 no OFF frame', 'qs', 'h1nooff'),
    ('data: an object of ours in the strip', 'qs', 'stripobject'),
    ('data: slots not resized', 'qs', 'stripnoresize'),
    ('data: slots never collapsed', 'qs', 'stripnocollapse'),
    ('data: cursor on the 64 px grid', 'qs', 'cursorgrid'),
    ('data: cursor never switched on', 'qs', 'cursornoon'),
    ('data: the strip image hidden on our ids', 'qs', 'stripimagehidden'),
    ('arrows always on (fix 3)', 'qsct.c', '((fn3)POST_INT)(0, (u32)(uintptr_t)qc_name(s, S_ARW), adj);', '((fn3)POST_INT)(0, (u32)(uintptr_t)qc_name(s, S_ARW), 1u);'),
    ('hint for every function (fix 3)', 'qsct.c', 'u32 inner = s->sub_open >= 0 || s->fine_on, h = inner ? qc_back_hint(s) : more;',
     'u32 inner = s->sub_open >= 0 || s->fine_on, h = 1u;'),
    ('stock hint not set', 'qsct.c', '    if (s->phase != PH_READY || !s->qs_ready || !ours_qs(s, id)) ((fn1)s->next_guid)(id);\n', ''),
    # v0.2.2 / API 4 and the live run 3 fixes
    ('fine mode never starts', 'qsct.c', '    if (s->xfine[i]) qc_fine_begin(s, i);\n    else qc_sub_open(s, i, 0, 0);', '    qc_sub_open(s, i, 0, 0);'),
    ('fine survives the focus moving', 'qsct.c', '            qc_fine_end(s, standalone);', '            (void)standalone;'),
    ('fine survives the layout load', 'qsct.c', '        qc_fine_end(s, 0);                                          /* QS was left in fine mode */', ''),
    ('rear dial +-1 on API 4', 'qsct.c', 'if (rear && (s->fx[i].flags & FX_API4)) { step *= QSC_STEP_REAR; s->rears++; }', 'if (0) { }'),
    ('rear dial +-10 on API 3 too', 'qsct.c', 'if (rear && (s->fx[i].flags & FX_API4))', 'if (rear)'),
    ('grey bit ignored', 'qsct.c', 'u32 grey = f.grey >> o & 1u, cu = f.custom >> o & 1u;', 'u32 grey = 0, cu = f.custom >> o & 1u;'),
    ('custom bit ignored', 'qsct.c', 'u32 grey = f.grey >> o & 1u, cu = f.custom >> o & 1u;', 'u32 grey = f.grey >> o & 1u, cu = 0;'),
    ('mark never drawn', 'qsct.c', '            if (f.mark >> o & 1u) t[6] =', '            if (0) t[6] ='),
    ('API 3 footer bits honoured', 'qsct.c', '    if (!v4) f.mark = f.custom = f.grey = 0;', ''),
    ('leave never called', 'qsct.c', '            ((void (*)(void *))s->leave_fn[j])((void *)(uintptr_t)s->leave_arg[j]);', ''),
    ('title flag ignored', 'qsct.c', '                if (x->flags & QSC_F_TITLE)                     /* API 4', '                if (0)                     /* API 4'),   # 0.0.14test: the pattern follows the own-image rule
    ('API 4 lock over the title (live 3)', 'qsct.c', 'if ((lk == QSC_LOCK_OPEN || lk == QSC_LOCK_SHUT) && (x->flags & FX_API4))', 'if (0)'),
    ('API 4 tile 1 keeps the inline look (live 3)', 'qsct.c', '                else if (id == INT_MAIN && (x->flags & FX_API4)) l = s->f[i].label;', ''),
    ('MENU returns by default (live 3)', 'qsct.c', '        if (s->cfg->flags & CF_MENU_BACK) { qc_fine_end(s, 1); if (s->sub_open >= 0) qc_sub_close(s, 1); }',
     '        qc_fine_end(s, 1); if (s->sub_open >= 0) qc_sub_close(s, 1);'),
    ('back hint shown without MENU back', 'qsct.c', 'static u32 qc_back_hint(const struct st *s) { return s->cfg->flags & CF_MENU_BACK ? 1u : 0u; }',
     'static u32 qc_back_hint(const struct st *s) { (void)s; return 1u; }'),
    ('API 2 tables refused', 'qsct.c', 't->magic != QSC_TABLE_MAGIC && t->magic != QSC_TABLE_MAGIC2)', 't->magic != QSC_TABLE_MAGIC)'),
    # v0.2.4 (RECIPE round)
    ('v0.2.4: pitch never widens', 'qsct.c', '        if (wmax + 10u <= 64u * p || p >= 7u) break;', '        break;'),
    ('v0.2.4: labels not measured', 'qsct.c', 'b = f.label[o] ? (qc_small_w(f.label[o]) * 4u) / 3u : 0u;', 'b = 0u;'),
    ('v0.2.4: odd pitch with an even count', 'qsct.c', '        if ((p & 1u) && !(m & 1u) && p < 7u) { p++; continue; }', ''),
    ('v0.2.4: the arrow measured narrow', 'qsct.c', '{ w += 18u; i += 2u; }   /* U+2192 */', '{ w += 8u; i += 2u; }   /* U+2192 */'),
    ('v0.2.4: window not re-centred for fewer options', 'qsct.c', '            lo = f.cur > m / 2u ? f.cur - m / 2u : 0u;',
     '            lo = f.cur > 3u ? f.cur - 3u : 0u;'),
    ('v0.2.4: the bracket part bold', 'qsct.c', "        if (c == '[') font = FONT_PLAIN;", ''),
]


def mutate():
    src = (HERE / 'qsct.c').read_text()
    survived = []
    only = [a for a in sys.argv[1:] if a != '--mutate' and not a.startswith('--part=')]
    part = [a for a in sys.argv[1:] if a.startswith('--part=')]      # k/n: mutant i runs when i % n == k
    k_part, n_part = (int(x) for x in part[0][7:].split('/')) if part else (0, 1)
    for i_m, m in enumerate(MUTANTS):
        label = m[0]
        if (only and not any(o in label for o in only)) or i_m % n_part != k_part:
            continue
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
        if env.get('SL_TESTCACHE', '1') != '0':
            env['SL_TESTCACHE'] = 'ro'              # a mutant's build is a one-off: read the cache, never write it
        with tempfile.TemporaryDirectory(prefix='qsp-mut-') as t:
            env['PYTHONPYCACHEPREFIX'] = t              # an empty bytecode cache: no stale .pyc
            if m[1] == 'qs':
                env['QSCT_QS_MUTATE'] = m[2]
            else:
                old, new = m[2], m[3]
                if src.count(old) != 1:
                    print(f'  BAD MUTANT (pattern x{src.count(old)}): {label}')
                    survived.append(label)
                    continue
                p = pathlib.Path(t) / 'qsct.c'
                p.write_text(src.replace(old, new))
                env['QSCT_SRC'] = str(p)
            r = subprocess.run([sys.executable, '-B', '-m', 'unittest', '-q', *(['-f'] if os.environ.get('SL_MUT_FAILFAST') else []), 'test_qs_page'], cwd=HERE,
                               env=env, capture_output=True, text=True)
        failed = r.returncode != 0 and ('FAILED' in r.stderr or 'Error' in r.stderr)
        print(f'  {"caught " if failed else "SURVIVED"}  {label}', flush=True)
        if not failed:
            survived.append(label)
    n = len([m for i_m, m in enumerate(MUTANTS) if (not only or any(o in m[0] for o in only)) and i_m % n_part == k_part])
    print(f'{n - len(survived)}/{n} mutants caught')
    return 1 if survived else 0


if __name__ == '__main__':
    if '--mutate' in sys.argv:
        sys.exit(mutate())
    unittest.main()
