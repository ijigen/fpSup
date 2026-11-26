"""Execute SensorLab's compiled menu model through the real loader/QS harness.

The page builder's tests cover native page edits; these tests cover the C menu
rows and selection path, using the same QS state and apply unit as the camera.
"""
import pathlib
import os
import struct
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'qs')]
import test_slqs as S
import menu_lists as M

OWED_OFF = 92 + 3 * 50 * 48 + 2 * 3 * 32            # struct slm_state.owed (appended, v0.7.1test)


def model(c):
    p = S.sqt(c, 25)
    header = struct.unpack('<23I', bytes(c.mu.mem_read(p, 92)))
    out = []
    for k in range(3):
        n, cur = header[8 + k], header[11 + k]
        rows = []
        for i in range(n):
            raw = bytes(c.mu.mem_read(p + 92 + (50 * k + i) * 48, 48))
            a, b, en, custom = struct.unpack_from('<4I', raw)
            rows.append(dict(a=a, b=b, enabled=bool(en), custom=bool(custom),
                             text=raw[16:].split(b'\0')[0].decode()))
        out.append(dict(rows=rows, current=cur))
    return header, out


@S.SKIP
class Runtime(unittest.TestCase):
    def test_every_dc_uses_qs_rows_and_always_offers_custom(self):
        c = S.boot()
        for dc, (name, w, h) in enumerate(M.DCS):
            model(c)
            self.assertEqual(S.sqt(c, 26, 0, dc), 1)
            _, menus = model(c)
            self.assertEqual([r['text'] for r in menus[0]['rows']], [x[0] for x in M.DCS] + ['CUSTOM'])
            self.assertEqual(menus[0]['current'], dc)
            ref = M.res_list(w, h)
            self.assertEqual([(r['text'], r['a'], r['b']) for r in menus[1]['rows'][:-1]],
                             [(r['label'], r['w'], r['h']) for r in ref], name)
            self.assertEqual(menus[1]['rows'][-1]['text'], 'CUSTOM')
            self.assertTrue(menus[1]['rows'][-1]['custom'])
            self.assertLessEqual(len(menus[1]['rows']), M.CAP['RES'])
            self.assertLessEqual(len(menus[2]['rows']), M.CAP['FPS'])
            self.assertTrue(any(r['custom'] for r in menus[2]['rows']))
            self.assertTrue(any(not r['enabled'] for r in menus[2]['rows']))

    def test_selection_reaches_qs_and_apply_and_invalid_rows_are_rejected(self):
        c = S.boot()
        _, menus = model(c)
        target = next(i for i, r in enumerate(menus[1]['rows']) if r['text'] == 'UHD')
        pushes = S.sqt(c, 20)
        self.assertEqual(S.sqt(c, 26, 1, target), 1)
        self.assertEqual(S.sqt(c, 20), pushes, 'v0.7.1test: a pick only records; leave() pushes')
        c.layout()
        self.assertGreater(S.sqt(c, 20), pushes)
        self.assertEqual(S.ap_sel(c)['rw'], 3840)
        _, menus = model(c)
        self.assertEqual(menus[1]['current'], target)
        unavailable = next(i for i, r in enumerate(menus[2]['rows']) if not r['enabled'])
        before = S.ap_sel(c)
        self.assertEqual(S.sqt(c, 26, 2, unavailable), 0)
        self.assertEqual(S.sqt(c, 26, 1, 50), 0)
        self.assertEqual(S.ap_sel(c), before)

    def test_recording_guard_does_not_change_selection(self):
        c = S.boot()
        model(c)
        before = S.ap_sel(c)
        c.mu.mem_write(0xC35A952C, b'\1')
        self.assertEqual(S.sqt(c, 26, 0, 0), 0)
        self.assertEqual(S.ap_sel(c), before)


@S.SKIP
class MenuBridge(unittest.TestCase):
    def boot(self):
        import runtime_camera as C
        c = C.boot()
        p = S.sqt(c, 27)
        self.assertEqual(c.w(p), 1, 'private menu setup must succeed')
        self.assertEqual(c.w(p + 8), 0)
        return c, p

    def test_native_models_private_confirm_and_silent_sync(self):
        c, p = self.boot()
        _, menus = model(c)
        for k in (1, 2):
            # v0.7.2test: a 4-digit text is a .nloc string id to the native list (1000 = Off): it goes as "1000.0"
            self.assertEqual([row[1] for row in c.model_rows[k]],
                             [r['text'] + ('.0' if len(r['text']) == 4 and r['text'].isdigit() else '')
                              for r in menus[k]['rows']])
            self.assertFalse([row[1] for row in c.model_rows[k]
                              if len(row[1]) >= 4 and row[1][:4].isdigit() and row[1][4:5] in ('', '_')])
            self.assertEqual(len(c.model_rows[k]) - 1, c.vars['SLM_' + ('Res','Fps')[k-1] + 'N'][1])
        self.assertIn('1000', [r['text'] for r in menus[2]['rows']], 'the default HD 2K list reaches 1000')
        self.assertIn('1000.0', [row[1] for row in c.model_rows[2]])
        callbacks = [n for _ctx, n, _fn in c.subs if n.startswith('SLM_')]
        self.assertEqual(callbacks, ['SLM_PickDc', 'SLM_PickRes', 'SLM_PickFps', 'SLM_Refresh', 'SLM_Again'])   # 0.0.17test: + SLM_Again
        self.assertEqual([n for n in callbacks if n.startswith('SLM_Pick')],
                         ['SLM_PickDc', 'SLM_PickRes', 'SLM_PickFps'])
        picks = c.w(p + 16)
        c.layout()  # queued VALUE updates may not look like user confirmation
        self.assertEqual(c.w(p + 16), picks)
        c.confirm(0, 0xFFFFFFFF)  # reset half of the explicit confirmation pulse
        self.assertEqual(c.w(p + 16), picks)
        c.confirm(0, 0)
        self.assertEqual(c.w(p + 16), picks + 1)
        _, menus = model(c)
        self.assertEqual(menus[0]['current'], 0)
        self.assertEqual(c.model_rows[1][-1][1], 'CUSTOM')

    def owed(self, p):
        return self.c.w(p + OWED_OFF)

    def test_confirm_event_only_records_and_leave_applies(self):
        """v0.7.1test (live v1 item 3: OK on 2K in the RES popup froze the camera). Inside the change event: no push,
        no commit / carrier setter / LV reload / list recompute, no NBR load, no modelCSV edit or notify -- only the
        selection, the owed mark and queued posts. The next leave() pushes, commits and rebuilds both models."""
        import runtime_camera as C
        for k, pick in ((1, lambda rows, cur: next(i for i, r in enumerate(rows) if i != cur and r['enabled']
                                                 and not r['custom'])),
                        (0, lambda rows, cur: next(i for i, r in enumerate(rows) if i != cur and not r['custom'])),
                        (2, lambda rows, cur: next(i for i, r in enumerate(rows) if i != cur and r['enabled']
                                                 and not r['custom']))):
            with self.subTest(list=k):
                c = C.boot(descriptor=True)
                self.c = c
                p = S.sqt(c, 27)
                self.assertEqual(c.w(p), 1)
                c.layout()
                _, menus = model(c)
                row = pick(menus[k]['rows'], menus[k]['current'])
                want = menus[k]['rows'][row]
                pushes, notices = S.sqt(c, 20), len(c.notices)
                commits = S.ap_status(c)['commits'] if hasattr(S, 'ap_status') else None
                picks, before = c.w(p + 16), S.ap_sel(c)
                text = 'SLM_' + ('Dc', 'Res', 'Fps')[k] + 'Text'
                shown = c.vars[text][1]
                c.event_calls.clear()
                c.confirm(k, 0xFFFFFFFF); c.confirm(k, row)
                self.assertEqual(c.event_calls, [], 'firmware work inside the change event')
                self.assertEqual(c.w(p + 16), picks + 1, 'the pick is recorded')
                self.assertEqual(self.owed(p), 1)
                self.assertEqual(S.sqt(c, 20), pushes, 'no push inside the change event')
                self.assertEqual(len(c.notices), notices, 'no model rewrite inside the change event')
                self.assertEqual(S.ap_sel(c), before, 'nothing handed to the apply unit yet')
                if commits is not None:
                    self.assertEqual(S.ap_status(c)['commits'], commits)
                self.assertNotEqual(c.vars[text][1], shown, 'the row summary is posted (queued) from the other bank')
                c.layout()                                   # leave(): the safe point
                self.assertGreater(S.sqt(c, 20), pushes)
                self.assertEqual(self.owed(p), 0)
                self.assertEqual(sorted(n for n, _ in c.notices[notices:]), [1, 2], 'both models rebuilt once')
                _, menus = model(c)
                self.assertEqual(menus[k]['rows'][menus[k]['current']]['text'], want['text'])
                if k == 1:
                    self.assertEqual((S.ap_sel(c)['rw'], S.ap_sel(c)['rh']), (want['a'], want['b']))

    def test_stale_row_after_an_earlier_pick_is_checked(self):
        """two picks in one menu visit: the second list is stale until leave(); a row it no longer offers is refused"""
        import runtime_camera as C
        c = C.boot()
        self.c = c
        p = S.sqt(c, 27)
        _, menus = model(c)
        dc_now = menus[0]['current']
        res_rows = {(r['a'], r['b']) for r in menus[1]['rows'] if not r['custom']}
        for dc, (name, w, h) in enumerate(M.DCS):
            new = {(r['w'], r['h']) for r in M.res_list(w, h)}
            gone = sorted(res_rows - new)
            if dc != dc_now and gone:
                break
        else:
            self.skipTest('no DC drops a RES row')
        c.confirm(0, 0xFFFFFFFF); c.confirm(0, dc)
        self.assertEqual(self.owed(p), 1)
        stale = next(i for i, r in enumerate(menus[1]['rows']) if (r['a'], r['b']) == gone[0])
        rejected, picks = c.w(p + 20), c.w(p + 16)
        c.confirm(1, 0xFFFFFFFF); c.confirm(1, stale)
        self.assertEqual((c.w(p + 16), c.w(p + 20)), (picks, rejected + 1), 'stale RES row refused')
        keep = next((i for i, r in enumerate(menus[1]['rows']) if not r['custom'] and (r['a'], r['b']) in new), None)
        if keep is not None:
            c.confirm(1, 0xFFFFFFFF); c.confirm(1, keep)
            self.assertEqual(c.w(p + 16), picks + 1, 'a row still offered is taken')
        self.assertEqual(c.event_calls, [])

    def test_custom_reselection_queues_open_and_recording_refuses(self):
        c, p = self.boot()
        blob = S.blob()[0]
        self.assertEqual(blob.count(b'SLM_QS_REQUEST'), 1)
        request = c.block_of(S.BS.file_name()) + blob.index(b'SLM_QS_REQUEST')
        self.assertEqual(c.cstr(request), '')
        _, menus = model(c)
        row = len(menus[1]['rows']) - 1
        self.assertEqual(c.w(p + 24), 0)
        c.confirm(1, 0xFFFFFFFF); c.confirm(1, row)
        self.assertEqual(c.w(p + 24), 1)
        self.assertEqual(c.vars['SLM_Go'][1], 1)
        self.assertEqual(c.cstr(request), 'QS')
        c.layout()  # requested transition consumed the string before next menu construction
        self.assertEqual(c.cstr(request), '')
        c.guid(S.FMT_ID)
        self.assertEqual(S.TP.st(c, 'sub_open'), 1)
        c.layout()  # return to menu; no stale request may reopen QS
        self.assertEqual(c.cstr(request), '')
        self.assertEqual(S.TP.st(c, 'sub_open'), -1)
        c.confirm(1, 0xFFFFFFFF); c.confirm(1, row)
        self.assertEqual(c.w(p + 24), 2)
        self.assertEqual(c.vars['SLM_Go'][1], 2)
        c.mu.mem_write(0xC35A952C, b'\1')
        c.confirm(1, 0xFFFFFFFF); c.confirm(1, row)
        self.assertEqual(c.w(p + 24), 2)
        self.assertEqual(c.w(p + 20), 1)

    def test_fps_custom_opens_the_fps_sub_qs_on_fine(self):
        """v0.7.0test (Bei 10-30 A): the menu's FPS CUSTOM opens the FPS sub-QS focused on FINE -- with FPS in the
        user's eight tiles and without it (the container's standalone sub-QS, as DC / RES); a FINE step, AEL back,
        and the tuned rate is applied and listed (QS footer yellow, the menu's CUSTOM row)"""
        absent = (S.FMT_ID, S.DC_ID, S.RES_ID, 4, S.RCP_ID, S.QR_ID, S.MB_ID, 19)
        for slots in (S.SLOTS, absent):
            with self.subTest(fps_on_layout=slots == S.SLOTS):
                c, p = self.boot()
                if slots != S.SLOTS:
                    S.TP.set_cine(c, slots)
                    c.layout()
                _, menus = model(c)
                row = next(i for i, r in enumerate(menus[2]['rows']) if r['custom'])
                c.confirm(2, 0xFFFFFFFF); c.confirm(2, row)
                self.assertEqual(c.vars['SLM_Go'][1], 1)
                c.layout()                                  # menu -> QS
                c.guid(slots[0])
                self.assertEqual(S.TP.st(c, 'sub_open'), 2, 'the FPS sub-QS')
                self.assertEqual(c.w(S.Q1.QSOBJ + 0xBC), 71, 'focused on FINE (tile 2)')
                self.assertEqual(S.tile(c, 1)[0], 'FINE')
                self.assertEqual(S.footer(c, 71)['spin'], 1)
                was = S.tile(c, 1)[1]
                S.TP.press(c, 1, 71)                         # one FINE step
                tuned = S.tile(c, 1)[1]
                self.assertNotEqual(tuned, was)
                pushes = S.sqt(c, 20)
                S.TP.press(c, 5, 71)                         # AEL: back; FINE left
                self.assertEqual(S.TP.st(c, 'sub_open'), -1)
                self.assertGreater(S.sqt(c, 20), pushes, 'the tuned rate is applied when FINE is left')
                custom = [x for x in S.footer(c, S.FPS_ID)['items'] if x[4]]
                self.assertEqual(len(custom), 1, 'one tuned rate in the list, yellow')
                if slots == S.SLOTS:                         # 0.0.2test (Bei 11-07): AEL on the main QS's FPS: fine in place
                    S.TP.press(c, 5, S.FPS_ID)
                    self.assertEqual((S.TP.st(c, 'fine_on'), S.TP.st(c, 'sub_open')), (3, -1))
                    self.assertEqual(S.footer(c, S.FPS_ID)['spin'], 1)
                    S.TP.press(c, 5, S.FPS_ID)
                    self.assertEqual(S.TP.st(c, 'fine_on'), 0)
                c.layout()
                _, menus = model(c)
                self.assertIn('CUSTOM ' + tuned, [r['text'] for r in menus[2]['rows'] if r['custom']])

    def test_recording_rejects_confirmed_preset_before_state_changes(self):
        c, p = self.boot()
        _, before = model(c)
        picks = c.w(p + 16)
        c.mu.mem_write(0xC35A952C, b'\1')
        c.confirm(0, 0)
        self.assertEqual(c.w(p + 16), picks)
        _, after = model(c)
        self.assertEqual(after, before)
        self.assertEqual(c.w(p + 20), 1)

    def test_mov_locks_sensor_rows_and_dng_unlocks(self):
        c, p = self.boot()
        _, before = model(c)
        picks = c.w(p + 16)
        c.mov_format = 1
        c.layout()
        for name in ('Dc', 'Res', 'Fps'):
            self.assertEqual(c.vars['EXCL_SLM_' + name][1], 1)
        c.confirm(0, 0)
        self.assertEqual(c.w(p + 16), picks)
        _, after = model(c)
        self.assertEqual(after, before)
        self.assertEqual(c.w(p + 20), 1)
        c.mov_format = 0
        c.layout()
        for name in ('Dc', 'Res', 'Fps'):
            self.assertEqual(c.vars['EXCL_SLM_' + name][1], 0)
        c.confirm(0, 0)
        self.assertEqual(c.w(p + 16), picks + 1)

    def test_format_notification_unlocks_same_page_without_applying_settings(self):
        c, p = self.boot()
        self.assertEqual(c.subscription_failures, [], 'must not claim a stock variable callback slot')
        self.assertEqual([ctx for ctx, name, _fn in c.subs if name == 'MV_RecordingFormat'],
                         [0xC37B7048])
        self.assertEqual([fn for _ctx, name, fn in c.subs if name == 'MV_RecordingFormat'], [0xC057A598])
        self.assertNotIn('MV_RecordingFormat', c.registered_names)
        before = S.ap_sel(c)
        pushes = S.sqt(c, 20)
        counters = tuple(c.w(p + off) for off in (16, 20, 24, 28))
        for i, value in enumerate((1, 0, 2, 0)):
            c.change_format(value, page='B2_5' if i < 2 else 'MainB2')
            for name in ('Dc', 'Res', 'Fps'):
                self.assertEqual(c.vars['EXCL_SLM_' + name][1], int(value != 0))
            self.assertEqual(S.ap_sel(c), before)
            self.assertEqual(S.sqt(c, 20), pushes)
            self.assertEqual(tuple(c.w(p + off) for off in (16, 20, 24, 28)), counters)
        self.assertEqual(c.stock_format_calls, 4)
        self.assertEqual([x for x in c.event_calls if x.startswith('model')], [],
                         'v0.7.1test: the format event posts locks / values only, no model rewrite')
        self.assertEqual(c.page_event_trace, [('SLM_Refresh', -1), ('SLM_Refresh', 1)] * 4)
        c.confirm(0, 0)
        self.assertEqual(c.w(p + 16), counters[0] + 1)


TICK, TICK_WORD = 0xC002B6E0, 0xC3F80100
TICK_STUB = ['E59F1008', 'E5910000', 'E2800FFA', 'E5810000', 'E12FFF1E', f'{TICK_WORD:08X}']   # +1000 us a call


@S.SKIP
class FirstMenu(unittest.TestCase):
    """v0.7.0test, the first-MENU timeout (live-v1 01): the first layout load after boot carries the one-time work --
    the container's collection, the boot restore, the private menu setup.  The setup builds and writes each native
    model once (v0.6.0 wrote both twice), and leave() keeps its phase times for the live probe (sq_test 29)."""
    def first(self):
        import runtime_camera as C
        from unittest.mock import patch
        with patch.object(S.Q1, 'Cam', C.Cam):
            def prep(cam):
                S.ap_firmware(cam, False)
                cam.mu.mem_write(TICK, b''.join(struct.pack('<I', int(w, 16)) for w in TICK_STUB))
            c = S.Q1.boot([(S.Q1.CNAME, S.Q1.cblob()[0]), (S.BS.file_name(), S.blob()[0])], prepare=prep)
        return c

    def lt(self, c):
        return struct.unpack('<8I', bytes(c.mu.mem_read(S.sqt(c, 29), 32)))

    def lt16(self, c):
        return struct.unpack('<16I', bytes(c.mu.mem_read(S.sqt(c, 29), 64)))

    def container(self, c):
        return struct.unpack('<12I', bytes(c.mu.mem_read(S.sqt(c, 31), 48)))

    def test_the_menu_pack_load_binds_the_texts_again(self):
        """The stock pack load unbinds the texts already on screen and the GUI draws their keys ("1474" for
        "Now Connecting...", camera 2026-11-15): the menu's own load goes through the shared fpui_load_now, which
        marks the language stale and translates at once -- with no wait: this is the GUI's own thread."""
        c = self.first()
        c.layout()                                           # the first MENU after boot: the private menu registers
        at = c.gui_trace.index('slm load')
        self.assertEqual(c.gui_trace[at:at + 3], ['slm load', 'stale', 'apply'])
        self.assertTrue(c.texts_bound)
        self.assertEqual(c.sleeps, [])

    def lv_state(self, c):
        p = S.sqt(c, 25) + OWED_OFF + 4
        result, on, bank, posts = struct.unpack('<4I', bytes(c.mu.mem_read(p, 16)))
        return result, on, bank, posts, p + 16

    def lv_parts(self, value):
        """the reference: (the integer's digits, the decimals' digits, the slot) or None when nothing is drawn.  Slot:
        1..4 integer digits x 0 / 2 / 3 decimals (the page has one group of objects per shape)."""
        import re
        m = re.fullmatch(r'([0-9]{1,4})(?:\.([0-9]{2,3}))?', value)
        if not m:
            return None
        frac = m.group(2) or ''
        return m.group(1), frac, (len(m.group(1)) - 1) * 3 + (0, None, 1, 2)[len(frac)]

    def lv_var(self, page, kind, slot):
        return 'SLM_Lv%s%s%s' % ({'LV_CINE_MEDIUM': 'S', 'LV_CINE_LARGE': 'M'}[page], kind, 'abcdefghijkl'[slot])

    def lv_texts(self, page, parts):
        """what the three variables of the slot in use hold: the integer as the page's digit images + the point's
        image when there are decimals; the decimals as the stock fraction's digit images (font_S3_); the unit"""
        font, dot = {'LV_CINE_MEDIUM': ('font_S_', 'font_S_kigou_01'), 'LV_CINE_LARGE': ('font_M_', 'font_M_kigou_01')}[page]
        if not parts:
            return ' ', ' ', ' '
        i = ''.join('<!%s%s,BOTTOM>' % (font, ch) for ch in parts[0]) + ('<!%s,BOTTOM>' % dot if parts[1] else '')
        f = ''.join('<!font_S3_%s,BOTTOM>' % ch for ch in parts[1]) or ' '
        return i, f, 'FPS'

    def lv_check(self, c, value, left=None):
        """both pages: the slot of `value`'s shape holds the integer's images, the decimals' images and "FPS", the
        two buffers in the bank that was posted; every other slot's three variables hold " " (`left`: the slot the
        last value used, which must have been posted blank)"""
        import slm_lv_page as LV
        result, on, bank, posts, texts = self.lv_state(c)
        fracs = texts + 2 * 2 * 192                          # lvff follows lvfps (slm_state.h)
        parts = self.lv_parts(value)
        for i, page in enumerate(LV.PAGES):
            wi, wf, wu = self.lv_texts(page, parts)
            self.assertLess(len(wi), 192)
            self.assertLess(len(wf), 60)
            self.assertEqual(c.cstr(texts + (bank * 2 + i) * 192, 192), wi, (page, value))
            self.assertEqual(c.cstr(fracs + (bank * 2 + i) * 60, 60), wf, (page, value))
            self.assertEqual(c.w(fracs + 2 * 2 * 60 + 4 * i), parts[2] + 1 if parts else 0)     # lv_slot
            for slot in range(12):
                for kind, text in (('I', wi), ('F', wf), ('U', wu)):
                    name = self.lv_var(page, kind, slot)
                    self.assertIn(name, c.vars)                # defined before the pages that name it
                    self.assertEqual(c.vars[name][0], 2)       # a string variable
                    shown = text if parts and slot == parts[2] else ' '
                    self.assertEqual(c.vars[name][1], shown, (name, value))
                    if slot == left and not (parts and slot == parts[2]):
                        self.assertEqual([v for n, v in c.posts if n == name][-1], ' ', (name, value))
                    if parts and slot == parts[2] and (kind != 'U' or slot != left):
                        self.assertEqual([v for n, v in c.posts if n == name][-1], shown, (name, value))
        # every variable a page object is bound to is one the runtime defines and writes (builder == runtime names)
        for p in LV.pages():
            for r in p.out:
                if LV.u32(r, 0) == 0x10006 and LV.B.owner(r) >= p.first:
                    self.assertIn(p.pool.text(LV.u32(r, 36)), c.vars)

    def test_live_view_frame_rate_is_the_fps_rows_text_as_stock_digit_images(self):
        """0.0.7test (Bei 11-15): the stock bitmap shows the carrier, the nearest stock rate.  The two CINE live-view
        pages draw string variables instead, and they carry the FPS row's own text.  0.0.15 / 0.0.16test (Bei 11-19
        option B after RES-Custom, 11-24 the stock bitmap's geometry and glyphs): the integer and the point as the
        images stock itself uses for numbers in the live view, the decimals as the stock fraction's digit images,
        the unit as text ("FPS"), in the group of objects of the text's shape (SLM_Lv<S|M><I|F|U><a..l>); every other
        group blank."""
        import slm_lv_page as LV
        c = self.first()
        c.layout()                                           # the first MENU after boot
        result, on, bank, posts, texts = self.lv_state(c)
        self.assertEqual((result, on), (0, 1))
        self.assertGreaterEqual(posts, 1)
        fps = model(c)[1][2]
        value = fps['rows'][fps['current']]['text']
        self.assertRegex(value, r'^[0-9.]+$')
        self.lv_check(c, value)
        for page in LV.PAGES:
            # the page stock looks up by this name is now our copy, and it names the variable
            table, count = c.w(S.Q1.F6.READER + 0xAC), c.w(S.Q1.F6.READER + 0xA8)
            entry = next(table + k * 44 for k in range(count) if c.cstr(c.w(table + k * 44 + 4)) == page)
            self.assertNotEqual(c.w(entry + 8), LV._set(page)['start'] - 0xC18C0460)
        slot = self.lv_parts(value)[2]
        c.posts.clear()
        c.layout()                                           # the pages are installed once
        self.assertEqual(self.lv_state(c)[:2], (0, 1))
        self.assertEqual(self.lv_state(c)[2], bank ^ 1)      # the other bank each time: the GUI keeps the pointer
        self.lv_check(c, value, left=slot)
        # the unit is a constant: not posted again while the same group stays in use
        self.assertFalse([n for n, _v in c.posts if n in (self.lv_var(p, 'U', slot) for p in LV.PAGES)])

    def test_live_view_frame_rate_moves_between_slots(self):
        """0.0.16test: a rate of another shape shows in its own group of objects and the group it left is posted
        blank (two rates never show at once); a text that is not a number blanks the group in use and uses none"""
        c = self.first()
        c.layout()
        result, on, bank, posts, texts = self.lv_state(c)
        summary = texts - 16 - 4 - 2 * 3 * 32                # summary[2][3][SLM_TEXT], then owed, then the four words
        last = c.w(texts + 2 * 2 * 192 + 2 * 2 * 60) - 1     # lv_slot[0]: the slot the boot rate uses
        self.assertGreaterEqual(last, 0)
        for value in ('119.88', '30', '--', '23.976', '24.123', '1000', '29.97', '59.94'):
            for b in range(2):
                c.mu.mem_write(summary + (b * 3 + 2) * 32, value.encode() + b'\0')
            c.posts.clear()
            S.sqt(c, 52)                                     # slm_lv_post, as slm_publish calls it
            self.lv_check(c, value, left=last)
            parts = self.lv_parts(value)
            last = parts[2] if parts else None

    def test_live_view_frame_rate_unit_for_every_kind_of_rate(self):
        """0.0.15test: every rate the FPS tile can show is drawn -- standard with decimals (23.976, 29.97, 59.94),
        integer (30, 60), three digits (119.88), four (1000), a tuned rate (three decimals), one digit; what is not a
        number, or has a shape the page has no objects for, draws nothing at all.  slm_lv_text itself, through
        sq_test 51 (no post, no state)."""
        import slm_lv_page as LV
        c = self.first()
        src, out = S.FOOT + 0x800, S.FOOT + 0x900
        for value in ('23.976', '29.97', '30', '59.94', '60', '119.88', '1000', '24.123', '9.537', '239.760', '23.98',
                      '1000.000', '5', '--', 'CUSTOM', '12345', '1.2.3', '.5', '5.', '0.1234567890', '', '29,97', '29.97 ',
                      '29.9', '29.9700', '12345.67', '08.05'):
            parts = self.lv_parts(value)
            for i, page in enumerate(LV.PAGES):
                c.mu.mem_write(src, value.encode() + b'\0')
                c.mu.mem_write(out, b'Z' * (192 + 60 - 1) + b'\0')
                slot = S.sqt(c, 51, src, out, i)
                wi, wf, _wu = self.lv_texts(page, parts)
                self.assertEqual(c.cstr(out, 192), wi, (page, value))
                self.assertEqual(c.cstr(out + 192, 60), wf, (page, value))
                self.assertEqual(slot, parts[2] if parts else 0xFFFFFFFF, (page, value))
        self.assertEqual(self.lv_parts('29.97'), ('29', '97', 4))
        self.assertEqual(self.lv_parts('30'), ('30', '', 3))
        self.assertEqual(self.lv_parts('1000'), ('1000', '', 9))
        self.assertEqual(self.lv_parts('119.880'), ('119', '880', 8))
        self.assertEqual(self.lv_parts('9.537'), ('9', '537', 2))
        self.assertEqual(self.lv_texts('LV_CINE_MEDIUM', ('29', '97', 4)),
                         ('<!font_S_2,BOTTOM><!font_S_9,BOTTOM><!font_S_kigou_01,BOTTOM>',
                          '<!font_S3_9,BOTTOM><!font_S3_7,BOTTOM>', 'FPS'))

    OURS = 0x400 - 0x200                 # 0.0.17test: our texts stop here; the rest is for whoever posts after us

    def owed(self, c):
        """(text_owed, again, again_seq, again_run, agains): slm_state.h, after lv_slot"""
        at = self.lv_state(c)[4] + 2 * 2 * 192 + 2 * 2 * 60 + 8
        return struct.unpack('<5I', bytes(c.mu.mem_read(at, 20)))

    def again(self, c):
        """the GUI has taken the queue and runs SLM_Again's callback"""
        d = c.descriptors['SLM_Again']
        fns = [f for _ctx, n, f in c.subs if n == 'SLM_Again']
        self.assertEqual(len(fns), 1, 'SLM_Again has its callback')
        c.gui_cycle()
        return c.event(fns[0], d)

    def test_texts_are_held_back_past_our_share_of_the_gui_text_arena(self):
        """0.0.17test (Bei 2026-11-25: our sups must not push stock's data out).  The firmware drops a text post
        when its 0x400-byte pending-text arena is full (FUN_c055ee50); whoever posts last in a GUI cycle pays.
        Sensor Lab's texts (the three menu summaries, the live view's rate) stop half-way: what does not fit under
        that line is not posted, one SLM_Again is sent, and its callback posts them once the GUI has run."""
        import slm_lv_page as LV
        Q = S.Q1
        c = self.first()
        c.layout()                                           # the setup; the texts of the boot rate are out
        value = model(c)[1][2]['rows'][model(c)[1][2]['current']]['text']
        slot = self.lv_parts(value)[2]
        c.strbuf_on()
        c.put(Q.STRBUF_AT + Q.STRBUF_USED, self.OURS - 6)    # room for two short summaries, not for the rate's images
        c.posts.clear()
        c.layout()
        names = [n for n, v in c.posts if isinstance(v, str)]
        self.assertFalse([n for n in names if n.startswith('SLM_Lv')], names)     # the live-view texts wait
        self.assertEqual(c.dropped, [])                      # nothing was handed to the GUI to be dropped
        self.assertLessEqual(c.w(Q.STRBUF_AT + Q.STRBUF_USED), self.OURS + 1)     # stock's half untouched
        text_owed, again, seq, run, agains = self.owed(c)
        self.assertGreaterEqual(text_owed, 2)                # both pages' rate (and a summary)
        self.assertEqual((again, agains), (1, 0))
        asked = [v for n, v in c.posts if n == 'SLM_Again']
        self.assertEqual(asked, [seq])                       # one request, a new non-zero value
        self.assertNotEqual(seq, 0)
        c.posts.clear()
        self.again(c)
        names = [n for n, v in c.posts if isinstance(v, str)]
        for page in LV.PAGES:
            self.assertIn(self.lv_var(page, 'I', slot), names)
            self.assertIn(self.lv_var(page, 'F', slot), names)
        self.assertEqual(self.owed(c)[1:], (0, seq, 0, 1))   # no request pending, none needed, one round run
        self.assertFalse([n for n, _v in c.posts if n == 'SLM_Again'])
        self.lv_check(c, value, left=slot)

    def test_live_view_slot_is_not_noted_while_its_texts_wait(self):
        """a rate of another shape arrives while the arena has no room: the page's slot stays the old one (so the
        old group is blanked and the unit posted when the texts do go out), and then both happen"""
        Q = S.Q1
        c = self.first()
        c.layout()
        texts = self.lv_state(c)[4]
        summary = texts - 16 - 4 - 2 * 3 * 32
        slot_at = texts + 2 * 2 * 192 + 2 * 2 * 60
        before = c.w(slot_at)
        for b in range(2):
            c.mu.mem_write(summary + (b * 3 + 2) * 32, b'119.88\0')
        c.strbuf_on()
        c.put(Q.STRBUF_AT + Q.STRBUF_USED, self.OURS - 6)
        S.sqt(c, 52)                                         # slm_lv_post
        self.assertEqual((c.w(slot_at), c.w(slot_at + 4)), (before, before))
        c.gui_cycle()
        c.posts.clear()
        S.sqt(c, 52)
        self.lv_check(c, '119.88', left=before - 1)

    def test_the_reserve_is_given_up_after_four_rounds_that_made_no_way(self):
        """SLM_AGAIN_SOFT: with the arena above our line cycle after cycle (somebody else's texts) the texts go out
        through the whole arena from the fifth round on, and the rounds stop"""
        Q = S.Q1
        c = self.first()
        c.layout()
        c.strbuf_on()
        busy = self.OURS + 100
        c.put(Q.STRBUF_AT + Q.STRBUF_USED, busy)
        c.posts.clear()
        c.layout()
        rounds = 0
        while self.owed(c)[1] and rounds < 12:
            rounds += 1
            c.posts.clear()
            d = c.descriptors['SLM_Again']
            fn, = [f for _ctx, n, f in c.subs if n == 'SLM_Again']
            c.put(Q.STRBUF_AT + Q.STRBUF_USED, busy)          # a new cycle, the same load
            c.event(fn, d)
            lv = [n for n, v in c.posts if isinstance(v, str) and n.startswith('SLM_Lv')]
            self.assertEqual(bool(lv), rounds == 5, rounds)
        self.assertEqual(rounds, 5)
        self.assertEqual(c.dropped, [])

    def test_text_posts_are_unchanged_without_the_arena_pointer(self):
        """no buffer pointer to read (the harness's other tests; a firmware state we did not foresee): every text is
        posted as before, nothing is counted as held back"""
        c = self.first()
        c.layout()
        c.posts.clear()
        c.layout()
        names = [n for n, v in c.posts if isinstance(v, str)]
        self.assertTrue([n for n in names if n.startswith('SLM_Lv')])
        self.assertEqual(self.owed(c), (0, 0, 0, 0, 0))

    def test_first_layout_fits_the_harness_instruction_budget(self):
        """0.0.16test: the first layout after boot (the menu setup + the two live-view page copies) returns within
        the harness's 100 M instructions, counted exactly.  With one INSERT per record for the live-view rate's 174
        new objects it took 240..260 M (the applier moves the rest of the page for every INSERT); batched: 60..80 M.
        An emulated count, not a camera time."""
        from unittest.mock import patch
        c = self.first()
        with patch.dict(os.environ, {'SL_EMU_COUNT': '1'}):
            c.layout()
        self.assertEqual(self.lv_state(c)[:2], (0, 1))

    def test_first_layout_writes_each_native_model_once_and_times_leave(self):
        c = self.first()
        self.assertEqual(self.lt(c), (0,) * 8)
        c.layout()                                           # the first MENU after boot
        p = S.sqt(c, 27)
        self.assertEqual((c.w(p), c.w(p + 8)), (1, 0), 'private menu ready')
        self.assertEqual(sorted(k for k, _n in c.notices), [1, 2], 'each model written once')
        self.assertEqual(c.w(p + 12), 1, 'published once')
        for k in ('Dc', 'Res', 'Fps'):
            self.assertEqual(c.vars['EXCL_SLM_' + k][1], 0)
        first = self.lt(c)
        self.assertEqual(first[7], 1)
        self.assertTrue(all(first[1:5]), first)
        self.assertGreaterEqual(first[0], sum(first[1:5]))
        self.assertEqual((first[5], first[6]), (first[0], first[0]))
        w = self.lt16(c)
        self.assertTrue(w[8] <= w[10] < w[11] <= w[9], w)            # leave start <= push start < push end <= leave end
        self.assertEqual(w[9] - w[8], first[0])
        self.assertTrue(w[12] and w[13] and w[14] >= w[12] + w[13], w)   # page copies, models, the whole setup
        k = self.container(c)                                          # the container's view of the same layout
        self.assertEqual(k[7], 1)
        self.assertTrue(k[0] < k[2] <= k[3] <= w[8] and w[9] <= k[4] < k[5], (k, w))
        c.layout()                                           # later layouts: one sync, the first times kept
        later = self.lt(c)
        self.assertEqual(later[:5], first[:5])
        self.assertEqual(later[7], 2)
        self.assertEqual(later[5], max(first[0], later[6]))
        self.assertEqual(sorted(k for k, _n in c.notices), [1, 1, 2, 2])

    def test_playback_page_frame_applied_at_the_first_menu(self):
        """v0.7.21test (Bei 11-03, choice c): the Playback page's blank Resolution frame is applied at the menu setup
        (sup_entry is too early: no UI reader, UIA_NO_UI), and only then is PB_Resolution's non-stock value set."""
        c = self.first()
        self.assertEqual(S.sqt(c, 28), 2, 'nothing at boot')            # UIA_NO_UI
        c.layout()                                                     # the first MENU after boot
        self.assertEqual(S.sqt(c, 28), 0, 'Playback page copy switched in (UIA_OK)')
        c.layout()
        self.assertEqual(S.sqt(c, 28), 0, 'applied once, kept')

    def test_pause_keeps_stock_across_layouts(self):
        """sq_test 30: 1 = stock now and no push from leave() / dials / the menu until 0 (sq_test 22 is undone by the
        next leave)"""
        c = self.first()
        c.layout()
        n = S.sqt(c, 20)
        self.assertEqual(S.sqt(c, 30, 2), 0xFFFFFFFF)
        S.sqt(c, 30, 1)
        self.assertEqual(S.ap_sel(c)['valid'], 0)
        c.layout(); S.press(c, 1, 1); c.layout()
        self.assertEqual(S.sqt(c, 20), n, 'no push while paused')
        self.assertEqual(S.ap_sel(c)['valid'], 0)
        self.assertGreaterEqual(self.lt16(c)[15], 3)
        S.sqt(c, 30, 0)
        self.assertEqual(S.sqt(c, 20), n + 1)
        self.assertEqual(S.ap_sel(c)['valid'], 1)


if __name__ == '__main__':
    unittest.main()
