"""Strict compiled mutants for high-risk menu event contracts (offline only)."""
import io
import pathlib
import tempfile
import unittest
import test_runtime as T

HERE=pathlib.Path(__file__).resolve().parent
MUTANTS=(
    ('request survives return to menu','if (st->menu.ready) *slm_request() = 0;','(void)st;',
     'test_custom_reselection_queues_open_and_recording_refuses'),
    ('recording guard omitted','row >= m->count[k] || busy() ||','row >= m->count[k] ||',
     'test_recording_rejects_confirmed_preset_before_state_changes'),
    ('self updates subscribed instead of confirmation','(uintptr_t)SLM_PICK[k], (uintptr_t)slm_changed',
     '(uintptr_t)SLM_VALUE[k], (uintptr_t)slm_changed','test_native_models_private_confirm_and_silent_sync'),
    ('private refresh pulse ignored',
     'if (W(d + 8u) == 1u && st->menu.ready) slm_publish(st, busy() || slm_format_locked() || st->menu.result);',
     '(void)d; (void)st;', 'test_format_notification_unlocks_same_page_without_applying_settings'),
    # v0.7.1test (live v1 item 3 froze the camera): nothing but recording inside the popup's change event
    ('menu pick pushes synchronously (v0.7.0test)','    m->owed++;\n',
     '    m->owed++;\n    sq_push(st);\n    ap_idle(st->ap_mem);\n    slm_sync(st);\n',
     'test_confirm_event_only_records_and_leave_applies'),
    ('menu pick commits in the event','    m->owed++;\n','    m->owed++;\n    sq_push(st);\n',
     'test_confirm_event_only_records_and_leave_applies'),
    ('menu pick rewrites the models in the event','    m->owed++;\n','    m->owed++;\n    slm_sync(st); m->owed = 1;\n',
     'test_confirm_event_only_records_and_leave_applies'),
    ('menu pick never applied at leave','    m->owed = 0;                                      /* the rows',
     '    m->owed = 1;                                      /* the rows',
     'test_confirm_event_only_records_and_leave_applies'),
    ('format event rewrites the models',
     'if (W(d + 8u) == 1u && st->menu.ready) slm_publish(st, busy() || slm_format_locked() || st->menu.result);',
     'if (W(d + 8u) == 1u) slm_sync(st);', 'test_format_notification_unlocks_same_page_without_applying_settings'),
    ('stale row after an earlier pick not checked','if (m->owed && !slm_row_valid(st, k, &r))',
     'if (0 && !slm_row_valid(st, k, &r))','test_stale_row_after_an_earlier_pick_is_checked'),
    ('native format callback slot claimed','(uintptr_t)"SLM_Refresh", (uintptr_t)slm_format_changed',
     '(uintptr_t)"MV_RecordingFormat", (uintptr_t)slm_format_changed',
     'test_format_notification_unlocks_same_page_without_applying_settings'),
    ('FPS CUSTOM opens on the FPS tile, not FINE','k == 2u ? QSC_OPEN_SUB_AT(0) : QSC_OPEN_SUB',
     'k == 2u ? QSC_OPEN_SUB : QSC_OPEN_SUB','test_fps_custom_opens_the_fps_sub_qs_on_fine'),
    ('FPS CUSTOM still asks for fine mode','k == 2u ? QSC_OPEN_SUB_AT(0) : QSC_OPEN_SUB',
     'k == 2u ? QSC_OPEN_FINE : QSC_OPEN_SUB','test_fps_custom_opens_the_fps_sub_qs_on_fine'),
    ('first-MENU setup builds the models twice','    slm_publish(st, busy() || slm_format_locked());\n    st->lt[14]',
     '    slm_sync(st);\n    st->lt[14]','test_first_layout_writes_each_native_model_once_and_times_leave'),
    ('first leave times not kept','    if (!st->lt[7]) {','    if (0) {',
     'test_first_layout_writes_each_native_model_once_and_times_leave','slqs.c'),
    # v0.7.2test (live2 SS2784): a 4-digit row text is a .nloc string id (1000 = Off)
    ('4-digit FPS row text sent as a string id','    if (n != 4u || t[n]) return t;\n','    return t;\n',
     'test_native_models_private_confirm_and_silent_sync'),
    # 0.0.7test: the stock load unbinds the texts on screen ("1474"); the shared fpui_load_now binds them again
    ('menu pack loaded without binding the texts again',
     'fpui_load_now(app, (const uint8_t *)SLM_PACK, sizeof SLM_PACK, &m->reader)',
     'FPUI_FW(FPUI_NBR_LOAD, fpui_fn4)((uint32_t)app, (uint32_t)(uintptr_t)SLM_PACK, sizeof SLM_PACK, (uint32_t)(uintptr_t)&m->reader)',
     'test_the_menu_pack_load_binds_the_texts_again'),
    # 0.0.7test: the live view's frame rate
    ('live-view rate written into the bank the GUI is showing','    u32 bank = m->lv_bank ^ 1u;','    u32 bank = m->lv_bank;',
     'test_live_view_frame_rate_is_the_fps_rows_text_as_stock_digit_images'),
    # 0.0.15 / 0.0.16test (Bei 11-19 option B after RES-Custom; 11-24 the stock geometry, the decimals as stock
    # images, the black edge): "29." + "97" as images, "FPS" as text, in the group of objects of the text's shape
    ('live-view decimals dropped','    for (u32 i = 0; i < frac; i++) m = slm_lv_image(f, m, SLM_LV_FRAC_FONT','    for (u32 i = 0; i < 0u; i++) m = slm_lv_image(f, m, SLM_LV_FRAC_FONT',
     'test_live_view_frame_rate_unit_for_every_kind_of_rate'),
    ('live-view decimals drawn in the integer font','m = slm_lv_image(f, m, SLM_LV_FRAC_FONT, v[digits + 1u + i], 0);','m = slm_lv_image(f, m, page ? "font_M_" : "font_S_", v[digits + 1u + i], 0);',
     'test_live_view_frame_rate_unit_for_every_kind_of_rate'),
    ('live-view decimals start at the point','SLM_LV_FRAC_FONT, v[digits + 1u + i], 0);','SLM_LV_FRAC_FONT, v[digits + i], 0);',
     'test_live_view_frame_rate_unit_for_every_kind_of_rate'),
    ('live-view decimal point not drawn','    if (frac) slm_lv_image(d, n, "", 0, SLM_LV_DOT[page]);\n','',
     'test_live_view_frame_rate_unit_for_every_kind_of_rate'),
    ('live-view decimal point after an integer rate','    if (frac) slm_lv_image(d, n, "", 0, SLM_LV_DOT[page]);','    slm_lv_image(d, n, "", 0, SLM_LV_DOT[page]);',
     'test_live_view_frame_rate_unit_for_every_kind_of_rate'),
    ('live-view large page point from the medium font','slm_lv_image(d, n, "", 0, SLM_LV_DOT[page]);','slm_lv_image(d, n, "", 0, SLM_LV_DOT[0]);',
     'test_live_view_frame_rate_unit_for_every_kind_of_rate'),
    ('live-view large page drawn with the medium digits','page ? "font_M_" : "font_S_", v[i], 0);','"font_S_", v[i], 0);',
     'test_live_view_frame_rate_unit_for_every_kind_of_rate'),
    ('live-view image markup not bottom-aligned','    const char *tail = ",BOTTOM>";','    const char *tail = ",CENTER>";',
     'test_live_view_frame_rate_unit_for_every_kind_of_rate'),
    ('live-view slot ignores the decimals','    return (int)((digits - 1u) * SLM_LV_NFRAC + fi);','    return (int)((digits - 1u) * SLM_LV_NFRAC);',
     'test_live_view_frame_rate_unit_for_every_kind_of_rate'),
    ('live-view slot ignores the digit count','    return (int)((digits - 1u) * SLM_LV_NFRAC + fi);','    return (int)fi;',
     'test_live_view_frame_rate_unit_for_every_kind_of_rate'),
    ('live-view text that is not a number drawn',"        else if (*q < '0' || *q > '9') { dots = 2; break; }","        else if (*q < '0' || *q > '9') { break; }",
     'test_live_view_frame_rate_unit_for_every_kind_of_rate'),
    ('live-view integer of five digits drawn','digits > SLM_LV_DIGITS || fi','digits > 5u || fi',
     'test_live_view_frame_rate_unit_for_every_kind_of_rate'),
    ('live-view decimals the page has no shape for drawn','    for (u32 k = 0; k < SLM_LV_NFRAC; k++) if (SLM_LV_FRAC[k] == frac) fi = k;','    fi = frac > 2u ? 2u : frac ? 1u : 0u;',
     'test_live_view_frame_rate_unit_for_every_kind_of_rate'),
    ('live-view rate ending in a point drawn','(dots && !frac) || ','',
     'test_live_view_frame_rate_unit_for_every_kind_of_rate'),
    ('live-view rejected text leaves the buffers',"    d[0] = ' '; d[1] = 0; f[0] = ' '; f[1] = 0;\n",'',
     'test_live_view_frame_rate_unit_for_every_kind_of_rate'),
    ('live-view group it left not blanked','        if (was && was != now) ','        if (0) ',
     'test_live_view_frame_rate_moves_between_slots'),
    ('live-view left group blanked on two variables only','            for (u32 k = 0; k < 3u; k++)\n                ((slm_fn3)0xC0593FE0u)(0, (uintptr_t)SLM_LV_VAR[i][k][was - 1u]','            for (u32 k = 0; k < 2u; k++)\n                ((slm_fn3)0xC0593FE0u)(0, (uintptr_t)SLM_LV_VAR[i][k][was - 1u]',
     'test_live_view_frame_rate_moves_between_slots'),
    ('live-view slot in use not remembered','        m->lv_slot[i] = now;\n','',
     'test_live_view_frame_rate_is_the_fps_rows_text_as_stock_digit_images'),
    ('live-view unit never posted','            if (was != now)                               /* a constant: posted once, when the group comes into use */\n                ((slm_fn3)0xC0593FE0u)(0, (uintptr_t)SLM_LV_VAR[i][2][now - 1u], (uintptr_t)SLM_LV_UNIT);\n','',
     'test_live_view_frame_rate_is_the_fps_rows_text_as_stock_digit_images'),
    ('live-view unit posted on every publish','            if (was != now)                               /* a constant: posted once','            if (1)                               /* a constant: posted once',
     'test_live_view_frame_rate_is_the_fps_rows_text_as_stock_digit_images'),
    ('live-view unit posted to the decimals variable','(uintptr_t)SLM_LV_VAR[i][2][now - 1u], (uintptr_t)SLM_LV_UNIT);','(uintptr_t)SLM_LV_VAR[i][1][now - 1u], (uintptr_t)SLM_LV_UNIT);',
     'test_live_view_frame_rate_is_the_fps_rows_text_as_stock_digit_images'),
    ('live-view decimals posted to the integer variable','(uintptr_t)SLM_LV_VAR[i][1][now - 1u], (uintptr_t)m->lvff[bank][i]);','(uintptr_t)SLM_LV_VAR[i][0][now - 1u], (uintptr_t)m->lvff[bank][i]);',
     'test_live_view_frame_rate_is_the_fps_rows_text_as_stock_digit_images'),
    ('live-view decimals posted from the bank the GUI is showing','(uintptr_t)SLM_LV_VAR[i][1][now - 1u], (uintptr_t)m->lvff[bank][i]);','(uintptr_t)SLM_LV_VAR[i][1][now - 1u], (uintptr_t)m->lvff[bank ^ 1u][i]);',
     'test_live_view_frame_rate_is_the_fps_rows_text_as_stock_digit_images'),
    ('live-view large page built as the medium page','m->lvff[bank][i], v, i);\n','m->lvff[bank][i], v, 0);\n',
     'test_live_view_frame_rate_is_the_fps_rows_text_as_stock_digit_images'),
    ('live-view unit variables never defined','            for (u32 k = 0; k < 3u; k++)\n                for (u32 j = 0; j < SLM_LV_SLOTS; j++)\n','            for (u32 k = 0; k < 2u; k++)\n                for (u32 j = 0; j < SLM_LV_SLOTS; j++)\n',
     'test_live_view_frame_rate_is_the_fps_rows_text_as_stock_digit_images'),
    # 0.0.17test (Bei 11-25): our text posts leave half of the GUI's pending-text arena to whoever posts after us
    ('live-view texts posted past our share of the GUI text arena','        if (need > slm_text_room(m)) { m->text_owed++; continue; }','        if (0 && need > slm_text_room(m)) { m->text_owed++; continue; }',
     'test_texts_are_held_back_past_our_share_of_the_gui_text_arena'),
    ('held-back live-view texts not counted','        if (need > slm_text_room(m)) { m->text_owed++; continue; }','        if (need > slm_text_room(m)) { continue; }',
     'test_texts_are_held_back_past_our_share_of_the_gui_text_arena'),
    ('summary text posted past our share','    if (slm_len(text) > slm_text_room(m)) { m->text_owed++; return 0; }','    if (0 && slm_len(text) > slm_text_room(m)) { m->text_owed++; return 0; }',
     'test_texts_are_held_back_past_our_share_of_the_gui_text_arena'),
    ('no stock reserve in the text arena','(m->again_run < SLM_AGAIN_SOFT ? SLM_STRBUF_STOCK : 0u)','(m->again_run < SLM_AGAIN_SOFT ? 0u : 0u)',
     'test_texts_are_held_back_past_our_share_of_the_gui_text_arena'),
    ('the reserve is never given up','(m->again_run < SLM_AGAIN_SOFT ? SLM_STRBUF_STOCK : 0u)','(m->again_run < 99u ? SLM_STRBUF_STOCK : 0u)',
     'test_the_reserve_is_given_up_after_four_rounds_that_made_no_way'),
    ('the reserve given up a round early','#define SLM_AGAIN_SOFT    4u','#define SLM_AGAIN_SOFT    3u',
     'test_the_reserve_is_given_up_after_four_rounds_that_made_no_way'),
    ('arena fill read at the wrong word','#define SLM_STRBUF_USED   0x14C28u','#define SLM_STRBUF_USED   0x14C2Cu',
     'test_texts_are_held_back_past_our_share_of_the_gui_text_arena'),
    ('no round asked for held-back texts','    slm_post(SLM_AGAIN, m->again_seq);','    ;',
     'test_texts_are_held_back_past_our_share_of_the_gui_text_arena'),
    ('a round asked for although nothing was held back','    if (m->text_owed == held || m->again) return;','    if (held == 0xFFFFFFFFu || m->again) return;',
     'test_text_posts_are_unchanged_without_the_arena_pointer'),
    ('the again callback posts nothing','    slm_publish(st, busy() || slm_format_locked() || m->result);\n    m->again_run','    m->again_run',
     'test_texts_are_held_back_past_our_share_of_the_gui_text_arena'),
    ('again flag never cleared','    m->again = 0;\n    m->agains++;','    m->agains++;',
     'test_texts_are_held_back_past_our_share_of_the_gui_text_arena'),
    ('again rounds not counted','    m->again_run = m->text_owed != held ? m->again_run + 1u : 0u;','    m->again_run = m->text_owed != held ? 0u : 0u;',
     'test_the_reserve_is_given_up_after_four_rounds_that_made_no_way'),
    ('again callback never registered','    ((slm_fn3)0xC0560FB0u)(0xC37B7048u, (uintptr_t)SLM_AGAIN, (uintptr_t)slm_again);\n','',
     'test_texts_are_held_back_past_our_share_of_the_gui_text_arena'),
    ('live-view slot noted although its texts were held back','        if (need > slm_text_room(m)) { m->text_owed++; continue; }','        if (need > slm_text_room(m)) { m->text_owed++; m->lv_slot[i] = now; continue; }',
     'test_live_view_slot_is_not_noted_while_its_texts_wait'),
    ('live-view pages never installed','            m->lv_on = m->lv_result == UIA_OK;','            m->lv_on = 0;',
     'test_live_view_frame_rate_is_the_fps_rows_text_as_stock_digit_images'),
    ('pause not honoured','    if (st->push_pause) { st->lt[15]++; return; }','    if (st->push_pause) { st->lt[15]++; }',
     'test_pause_keeps_stock_across_layouts','slqs.c'),
)

@T.S.SKIP
class Mutations(unittest.TestCase):
    def test_each_compiled_mutant_fails_its_contract_assertion(self):
        original=T.S.BS.SOURCE
        source=original.read_text();runtime=(HERE/'slm_runtime.h').read_text()
        try:
            for label,old,new,test,*where in MUTANTS:
                with self.subTest(label=label), tempfile.TemporaryDirectory(prefix='slm-mutant-') as td:
                    in_c=where==['slqs.c']
                    self.assertEqual((source if in_c else runtime).count(old),1)
                    path=pathlib.Path(td)
                    (path/'slqs.c').write_text(source.replace(old,new,1) if in_c else source)
                    (path/'slm_runtime.h').write_text(runtime if in_c else runtime.replace(old,new,1))
                    (path/'qrdec.c').write_text((original.parent/'qrdec.c').read_text())   # slqs.c #includes it (v0.7.32test)
                    T.S.BS.SOURCE=path/'slqs.c';T.S._built.clear()
                    T.S.blob() # Compilation failures never count as detection.
                    capture=io.StringIO()
                    cls=T.MenuBridge if hasattr(T.MenuBridge,test) else T.FirstMenu
                    r=unittest.TextTestRunner(stream=capture).run(cls(test))
                    self.assertFalse(r.errors,capture.getvalue())
                    self.assertFalse(r.skipped,capture.getvalue())
                    self.assertGreaterEqual(len(r.failures),1,capture.getvalue())   # one per subTest
                    print('caught compiled mutant:',label,flush=True)
        finally:
            T.S.BS.SOURCE=original;T.S._built.clear()

if __name__=='__main__':unittest.main()
