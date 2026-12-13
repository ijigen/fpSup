#!/usr/bin/env python3
"""0.2.2test 加:版本 5 / 軸字(bug A)、Off/On 重讀(bug B)、精確表(hook 角色 / 最近 / 校正;寫表工作)。
0.1.5test（0.1.18test 改讀相機執行期狀態）增益規則(native/lvb.c lvb_gs_stub / lvb_dg_stub / lvb_gain_install)與 0.1.6test 曲線表軸、
十張表(lvb_tables / lvb_borrow_set / lvb_axis / lvb_render / lvb_jft_ver、conv.c 檔頭)的突變檢查:
每個突變改一個檔一處,跑指定測試,必須有測試失敗。原檔不動。

    cd fpSup/lut && python3 -B mutate_gain.py [名字 ...]
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAIN = ['test_lvb_native.GainNativeTests']
TABS = ['test_lvb_native.TablesNativeTests']
WIDE = ['test_lvb_native.WideFitNativeTests']
CONV = ['test_conv_native.WideConvNativeTests']
WIN = ['test_lvb_native.WindowNativeTests']
STALE = ['test_lvb_native.TablesNativeTests.test_an_older_file_is_stale_whatever_its_axis']
OFFON = ['test_conv_native.ConvNativeTests.test_a_file_deleted_since_is_converted_again_at_off_on']
BOX = ['test_clist_native.ClistNativeTests.test_the_box_is_the_active_rows_window_and_close_saves_it']
ROW3 = ['test_library_native.LibraryNativeTests.test_the_strength_row_writes_the_amount']

# name: (old, new[, tests[, file]]) -- default GainNativeTests, native/lvb.c
MUTANTS = {
    'a-no-set-check':      ('"   bne     1f\\n"                       /* not one of our sets', '"   nop\\n"                       /* not one of our sets'),
    'a-held-set-only':     ('"   ldrne   r3, [r0, #12]\\n"', '"   ldrne   r3, [r0, #8]\\n"'),
    # 0.1.18test: the camera's runtime state instead of the menu settings bank
    'a-cam-guard-ignored': ('"   bne     1f\\n"                       /* CameraMgr', '"   nop\\n"                       /* CameraMgr'),
    'a-cam-mode-ignored':  ('"   ldr     ip, [r3, #-0x5B0]\\n"', '"   mov     ip, #1\\n"'),
    'a-cam-mode-still-ok': ('"   ldr     ip, [r3, #-0x5B0]\\n"', '"   ldr     ip, [r3, #-0x5B4]\\n"'),
    'a-lvm-guard-ignored': ('"   bne     1f\\n"                       /* LiveViewModeMgr', '"   nop\\n"                       /* LiveViewModeMgr'),
    'a-lvm-mode-ignored':  ('"   ldr     ip, [r3, #-0x64]\\n"', '"   mov     ip, #1\\n"'),
    'a-playback-ignored':  ('"   movhi   r1, r2\\n"', '"   mov     r1, r2\\n"'),
    'a-playback-range':    ('"   cmp     ip, #2\\n"', '"   cmp     ip, #1\\n"'),
    'b-bank-ignored':      ('"   bxne    lr\\n"                       /* other banks', '"   nop\\n"                       /* other banks'),
    'b-playback-ignored':  ('"   bxls    lr\\n"                       /* CinemaDNG playback', '"   nop\\n"                       /* CinemaDNG playback'),
    'b-eff-ignored':       ('"8: ldr     r1, [r0, #4]\\n"', '"8: mov     r1, #1\\n"'),
    'b-pushes':            ('"   ldr     r6, [ip]\\n"                 /* the original: the clamped',
                            '"   push    {r4}\\n"\n"   pop     {r4}\\n"\n"   ldr     r6, [ip]\\n"                 /* the original: the clamped'),
    'b-2x':                ('"   mov     r6, #0x400\\n"               /* 1.0x', '"   mov     r6, #0x800\\n"               /* 1.0x'),
    # ---- 0.1.21test: STILL (eff 2), bank 1
    'a-rewrites-standby':  ('"   mov     r2, #0\\n"                   /* the firmware\'s standby', '"   mov     r2, #7\\n"                   /* the firmware\'s standby'),
    'a-rewrites-rec':      ('"   bxne    lr\\n"                       /* not standby', '"   movne   r2, #7\\n"                       /* not standby'),
    'a-still-off':         ('"   mov     r2, #2\\n"                   /* ... 2 STILL', '"   b       1f\\n"                   /* ... 2 STILL'),
    'a-still-lvm-ignored': ('"   addne   ip, ip, #1\\n"', '"   movne   ip, #1\\n"'),
    'a-mode-other-still':  ('"   cmp     ip, #0\\n"\n"   bne     1f\\n"\n"   mov     r2, #2', '"   cmp     ip, ip\\n"\n"   bne     1f\\n"\n"   mov     r2, #2'),
    'b1-eff-ignored':      ('"   cmp     r1, #2\\n"                   /* own D', '"   cmp     r1, r1\\n"                   /* own D'),
    'b1-caller-ignored':   ('"   cmpne   r1, r3\\n"\n"   bxne    lr\\n"\n"   b       7f', '"   cmpne   r1, r1\\n"\n"   bxne    lr\\n"\n"   b       7f'),
    'b1-jpeg1-only':       ('"   movwne  r3, #0x0978\\n"', '"   movwne  r3, #0x0A08\\n"'),
    'b1-ctx1-key':         ('"   str     r2, [ip, #4]\\n"', '"   nop\\n"', TABS),
    'b1-skips-table':      ('"   b       7f\\n"', '"   b       8f\\n"', TABS),
    'b1-other-banks':      ('"   cmp     r5, #1\\n"\n"   bxne    lr\\n"', '"   cmp     r5, r5\\n"\n"   bxne    lr\\n"'),
    'b-still-no-table':    ('"   cmp     r3, #0\\n"\n"   beq     5f\\n"', '"   cmp     r3, #1\\n"\n"   bne     5f\\n"', TABS),
    'b-still-no-1x':       ('"8: ldr     r1, [r0, #4]\\n"\n"   cmp     r1, #0\\n"\n"   bxeq    lr\\n"', '"8: ldr     r1, [r0, #4]\\n"\n"   cmp     r1, #1\\n"\n"   bxne    lr\\n"'),
    'sync-preview-dropped': ('    g[1] = V && V->ok ? (u32)(uintptr_t)V->mat08 : 0;', '    g[1] = 0;'),
    'sync-sel-dropped':    ('    M->gn.sel[0] = S && S->ok ? (u32)(uintptr_t)&S->gs : 0;', '    M->gn.sel[0] = 0;', TABS),
    # 0.2.8test: the sites are COL-Share's (api v4); LUT hands its stubs in
    'install-held-ignored': ('    if (api->gain_held != COLS_GAIN_HELD) return api->gain_held;', ''),
    'install-not-handed':   ('    if (api->gain(api, API_ID, &M->gx) != SL_OK) { M->gn.magic = 0; return 8; }', ''),
    'install-dg-for-gs':    ('M->gx.gs = lvb_gs_stub; M->gx.dg = lvb_dg_stub;', 'M->gx.gs = lvb_gs_stub; M->gx.dg = lvb_gs_stub;'),
    'install-lvb-fails-too': ('    s->lvb.gain_result = LUT_BISECT == 4 ? 0x99u : lvb_gain_install(s, M);   /* a refusal: only the gain rule is off */\n    return 0;',
                              '    s->lvb.gain_result = LUT_BISECT == 4 ? 0x99u : lvb_gain_install(s, M);   /* a refusal: only the gain rule is off */\n'
                              '    if (s->lvb.gain_result) s->lvb.ready = 0;\n    return 0;'),
    # ---- 0.2.1test: CINE standby on CinemaDNG 12-bit alone -> 7 (WINDOW_DESIGN_20261210.md 5)
    'a21-any-format-7':    ('"   bxne    lr\\n"                       /* MOV, CinemaDNG 10 / 8-bit', '"   nop\\n"                       /* MOV, CinemaDNG 10 / 8-bit'),
    'a21-bits-ignored':    ('"   cmpeq   ip, #0\\n"', '"   cmpeq   ip, ip\\n"'),
    'a21-fmt-ignored':     ('"   cmp     ip, #0\\n"\n"   ldreq   ip, [r3, #-4]\\n"', '"   cmp     ip, ip\\n"\n"   ldreq   ip, [r3, #-4]\\n"'),
    'a21-no-7':            ('"   mov     r2, #7\\n"                   /* movie_raw_12bit', '"   mov     r2, #0\\n"                   /* movie_raw_12bit'),
    'a21-still-takes-7':   ('"   cmp     r1, #1\\n"\n"   bxne    lr\\n"                       /* ... STILL', '"   cmp     r1, r1\\n"\n"   bxne    lr\\n"                       /* ... STILL'),
    'a21-no-count':        ('"   str     r3, [r0, #16]\\n"            /* na', '"   nop\\n"            /* na'),
    # ---- 0.1.6test
    'tab-no-interp':       ('else v = (i32)g[idx] + (i32)((((i64)g[idx + 1] - g[idx]) * f + 0x8000) >> 16);', 'else v = (i32)g[idx] + (i32)(0 * f);', TABS),
    'tab-truncated':       ('* f + 0x8000) >> 16);', '* f) >> 16);', TABS),
    'tab-axis-ignored':    ('u64 pos = ((u64)(i < cap ? i : cap) * mq) >> (wide ? 3 : 0);', 'u64 pos = ((u64)(i < cap ? i : cap) * mq) >> (wide & 0u);', TABS),
    'tab-top-open':        ('if (idx >= LVB_N - 1u) v = g[LVB_N - 1u];', 'if (idx >= LVB_N) v = g[LVB_N - 1u];', TABS),
    'grid-wrong':          ('case 5: return 3277u;', 'case 5: return 3278u;', TABS),
    'tab-g-not-t9':        ('u32 wide = S->axis == LVB_AXIS_WIDE, kg = wide ? LVB_NTAB - 1u : 0u;', 'u32 wide = S->axis == LVB_AXIS_WIDE, kg = 0u;', TABS),
    'slots-start-at-g':    ('slots[2u * j + 1u] = S->gs.tab[0] + (j % 3u) * (LVB_N * 2u); }', 'slots[2u * j + 1u] = (u32)(uintptr_t)S->tone[j % 3u]; }', TABS),
    'b-no-key-clear':      ('"   str     r2, [ip]\\n"                 /* the ctx0 tone key', '"   nop\\n"                 /* the ctx0 tone key', TABS),
    'b-one-channel':       ('"   str     ip, [r1, #12]\\n"', '"   nop\\n"', TABS),
    'b-rule-off-keeps-k':  ('"   mov     r2, #0\\n"                   /* k: the gain rule off', '"   ldr     r2, [r1]\\n"                   /* k: the gain rule off', TABS),
    'b-preview-ignored':   ('"   ldreq   r1, [r0, #28]\\n"', '"   ldreq   r1, [r0, #24]\\n"', TABS),
    'b-ntab-ignored':      ('"   bls     8f\\n"                       /* G alone', '"   nop\\n"                       /* G alone', TABS),
    'b-draw-not-kept':     ('"0: str     r6, [r0, #32]\\n"', '"0: nop\\n"', TABS),
    'b-switch-in-playback': ('"   bxls    lr\\n"                       /* CinemaDNG playback: the clip\'s own ISO gain, the tables as they are */',
                             '"   nop\\n"', TABS),
    'borrow-no-fallback':  ('    N = (struct lvb_set *)(void *)lut_borrow(s, a, sizeof(struct lvb_set));\n    if (N) { N->gs.ntab = 1u;',
                            '    N = 0;\n    if (N) { N->gs.ntab = 1u;', TABS),
    'jft-v5-refused':      ('    return v == JFT_VER && (a == 1u || a == LVB_AXIS_WIDE) ? a : 0u;', '    return (v & a) & 0u;', TABS),
    'render-axis-ignored': ('i32 ax = s->lvb.axis == LVB_AXIS_WIDE ? (i32)LVB_AXIS_WIDE : 1;', 'i32 ax = 1;', WIDE),
    'axis-threshold':      ('return hi > curve(s, (i32)lvb_divq((i64)(LVB_N - 1u) << 20, LVB_WHITE, 0), a->gamma) ? LVB_AXIS_WIDE : 1u;',
                            'return hi > curve(s, (i32)lvb_divq((i64)(LVB_N - 1u) << 20, LVB_WHITE, 0), a->gamma) + (1 << 21) ? LVB_AXIS_WIDE : 1u;', WIDE),
    'fit-axis-not-set':    ('                    s->lvb.axis = lvb_axis(s);\n                    rc = lvb_fit(', '                    rc = lvb_fit(', WIDE),
    'conv-header-v1':      ('conv_w32(h + 4, JFT_VER);', 'conv_w32(h + 4, 1u);', CONV, 'conv.c'),
    # ---- 0.1.7test
    'dark-off':            ('u32 dk = wide ? CONV_DK : 0u,', 'u32 dk = 0u,', CONV, 'conv.c'),
    'dark-weight-1':       ('C->w[nb + j] = j ? 1.0f : CONV_DK_WB;', 'C->w[nb + j] = 1.0f;', CONV, 'conv.c'),
    'dark-no-render':      ('        if (rc == OK && dk) rc = lvb_render(s, C->dk, dk);\n', '', CONV, 'conv.c'),
    'dark-hsv-at-n0':      ('            jf_hsv_samples(C->xs + 3u * n);', '            jf_hsv_samples(C->xs + 3u * CONV_N);', CONV, 'conv.c'),
    'dark-v1-n':           ('        J->n = C->n; J->iters', '        J->n = CONV_N; J->iters', CONV, 'conv.c'),
    # ---- 0.2.2test: version 5 with the axis (bug A), the exact tables (stub roles / nearest / calibration; the writer)
    'jft-axis-word-0':     ('conv_w32(h + 60, wide ? LVB_AXIS_WIDE : 1u);', 'conv_w32(h + 60, wide ? LVB_AXIS_WIDE : 0u);', CONV, 'conv.c'),
    'jft-v1-still-read':   ('    return v == JFT_VER && (a == 1u || a == LVB_AXIS_WIDE) ? a : 0u;',
                            '    return v == 1u && !a ? 1u : v == JFT_VER && (a == 1u || a == LVB_AXIS_WIDE) ? a : 0u;', STALE),
    'jft-v4-still-read':   ('    return v == JFT_VER && (a == 1u || a == LVB_AXIS_WIDE) ? a : 0u;',
                            '    return v == 4u && a == LVB_AXIS_WIDE ? a : v == JFT_VER && (a == 1u || a == LVB_AXIS_WIDE) ? a : 0u;', STALE),
    'jft-any-axis':        ('    return v == JFT_VER && (a == 1u || a == LVB_AXIS_WIDE) ? a : 0u;', '    return v == JFT_VER ? (a == LVB_AXIS_WIDE ? a : 1u) : 0u;', STALE),
    'jft-wide-shift0-ok':  ('(S->axis == LVB_AXIS_WIDE && !shift)', '(S->axis == LVB_AXIS_WIDE && 0)', STALE),
    'conv-wide-shift-0':   ('u32 shift = s->conv.axis == LVB_AXIS_WIDE ? 1u : 0u;', 'u32 shift = 0u;', CONV, 'conv.c'),
    'offon-no-forget':     ('if(on && !conv_running(s) && !library_busy())conv_forget(s,(u32)f);', '', OFFON, 'color_ui.c'),
    'b-role-always-lv':    ('"   movne   ip, #0x10000\\n"', '"   mov     ip, #0x10000\\n"', WIN),
    'b-rec-not-out':       ('"   cmp     r3, #2\\n"', '"   cmp     r3, #3\\n"', WIN),
    'b-sb-not-kept':       ('"   strne   r6, [r0, #40]\\n"', '"   nop\\n"', WIN),
    'b-no-cal':            ('"   str     r6, [r3, #40]\\n"', '"   nop\\n"', WIN),
    'b-cal-one-pair':      ('"   add     r3, r0, r3, lsl #3\\n"', '"   add     r3, r0, #8\\n"', WIN),
    'b-exact-any-role':    ('"   beq     10f\\n"', '"   nop\\n"', WIN),
    'b-exact-no-role':     ('"   tst     r3, ip\\n"', '"   cmp     r3, r3\\n"', WIN),
    'b-exact-never':       ('"   lsls    r3, r3, #16\\n"', '"   orrs    r3, r3, #1\\n"', TABS),
    'b-nearest-last':      ('"   strlo   r2, [r0, #72]\\n"', '"   strls   r2, [r0, #72]\\n"', TABS),
    'b-no-abs':            ('"   rsbmi   r3, r3, #0\\n"', '"   nop\\n"', TABS),
    'b-miss-not-recorded': ('"   str     r3, [r0, #60]\\n"', '"   nop\\n"', TABS),
    'b-no-stamp':          ('"   str     ip, [r3, #92]\\n"', '"   nop\\n"', TABS),
    'b-d-unclamped':       ('"   movhi   r6, r3\\n"', '"   nop\\n"', TABS),
    'w-while-recording':   ('    if (library_busy()) return;', '', WIN),
    'w-cap-ignored':       ('u32 cap = lvb_win_cap(dout, dlv, g->shift)', 'u32 cap = LVB_N - 1u', WIN),
    'w-stale-role-kept':   ('    if (stale < LVB_NTAB && stale != v) {', '    if (0 && v) {', WIN),
    'w-pinned-rewritten':  ('!(g->pin >> k & 1u) && ', '', WIN),
    'w-lv-tag-both':       ('cap == LVB_N - 1u && !g->win ? both : LVB_ROLE_LV', 'both', WIN),
    'w-no-tag':            ('g->tag[v] = d | roles;', 'g->tag[v] = 0;', WIN),
    'w-table-uncapped':    ('    lvb_win_table((const u16 *)(uintptr_t)g->g, (u16 *)(uintptr_t)g->tab[v], mq, g->axis == LVB_AXIS_WIDE, cap);',
                            '    lvb_win_table((const u16 *)(uintptr_t)g->g, (u16 *)(uintptr_t)g->tab[v], mq, g->axis == LVB_AXIS_WIDE, LVB_N - 1u);', WIN),
    'retire-no-wait':      ('    for (u32 t = 0; *(volatile u32 *)&M->gn.busy == g; t++) {', '    for (u32 t = 0; 0; t++) {', WIN),
    'retire-frees-anyway': ('if (t >= LVB_RETIRE_MS) { M->gn.nstuck++; return 0; }', 'if (t >= LVB_RETIRE_MS) { M->gn.nstuck++; return 1; }', WIN),
    'writer-not-started':  ('    if (M && M->gn.magic == LVB_GN_MAGIC && (M->gn.sel[0] || M->gn.sel[1])) conv_worker(s);', '    if (M && M->gn.magic == LVB_GN_MAGIC && (M->gn.sel[0] || M->gn.sel[1])) (void)s;', WIN),
    'conv-axis-not-set':   ('    s->conv.axis = s->lvb.axis = lvb_axis(s);', '    s->conv.axis = s->lvb.axis = 1u;', CONV, 'conv.c'),
    # ---- 0.2.3test: the box is the window; the strength row
    'win-ignored':         ('    if (w >= 0 || w < -5 || dref <= 1024u) return d << 6;', '    if (1) return d << 6;', WIN),
    'win-power-short':     ('for (i32 k = 0; k < -w; k++) p *= r;', 'for (i32 k = 0; k < -w - 1; k++) p *= r;', WIN),
    'win-ref-scale':       ('lvb_root5((float)dref * (1.0f / 1024.0f))', 'lvb_root5((float)dref * (1.0f / 1000.0f))', WIN),
    'win-not-at-build':    ('else { N->ok = 1; s->lvb.jfts++; N->gs.win = lvb_win_of(e); lvb_win_service(s, &N->gs); }',
                            'else { N->ok = 1; s->lvb.jfts++; lvb_win_service(s, &N->gs); }', WIN),
    'win-box-not-applied': ('if (X[j] && X[j]->ok && X[j]->key[0] == index) X[j]->gs.win = w;', 'if (X[j] && X[j]->ok && X[j]->key[0] == index) (void)w;', WIN),
    'box-get-zero':        ('    return w <= 5u ? -(int)w : 0;', '    return (int)(w & 0u);', BOX, 'cols.c'),
    'box-sets-nothing':    ('library_set_window(s, key, (u32)-v) == OK) lvb_window(s, key);', 'library_set_window(s, key, 0u) == OK) lvb_window(s, key);', BOX, 'cols.c'),
    # ---- 0.2.4test: the box live (cols.c lc_box's word, lvb.c lvb_win_live on the worker)
    'live-not-looked':     ('if (*sel == g) { lvb_win_live(s, (struct lvb_gsel *)(uintptr_t)g); lvb_win_service',
                            'if (*sel == g) { lvb_win_service', WIN),
    'live-sign':           ('if (g->win != v) { g->win = v; s->lvb.lives++; }', 'if (g->win != -v) { g->win = -v; s->lvb.lives++; }', WIN),
    'live-key-ignored':    ('        if (L->live_key[j] != key) continue;', '        if (L->live_key[j] == 0x12345u) continue;', WIN),
    'live-no-box':         ('    c->box = lc_box; ', '    c->box = 0; (void)lc_box; ', WIN, 'cols.c'),
    'live-word-zero':      ('    L->live[j] = lc_strength_get(s, key);', '    L->live[j] = 0;', WIN, 'cols.c'),
    'live-key-withheld':   ('    L->live_key[j] = key;', '    L->live_key[j] = COLS_NONE;', WIN, 'cols.c'),
    # ---- 0.2.5test: D_out predicted in standby (lvb.c lvb_predict / lvb_win_service)
    'pred-not-called':     ('    if (M->gn.sel[0] || M->gn.sel[1]) lvb_predict(&M->gn);', '    (void)lvb_predict;', WIN),
    'pred-value':          ('n->pd = (d * 1024u + 50u) / 100u;', 'n->pd = (d * 1000u + 50u) / 100u;', WIN),
    'pred-rel-skipped':    ('(0u, rel, st);', '(0u, iso + (rel & 0u), st);', WIN),
    'pred-still-state-3':  ('u32 st = eff == 2u ? 1u :', 'u32 st = eff == 2u ? 3u :', WIN),
    'pred-mov-state-1':    ('lvb_rd(LVB_CAM_FMT) != 0u ? 3u : 0u;', 'lvb_rd(LVB_CAM_FMT) != 0u ? 1u : 0u;', WIN),
    'pred-dng-too':        ('lvb_rd(LVB_CAM_FMT) != 0u ? 3u : 0u;', 'lvb_rd(LVB_CAM_FMT) != 0x777u ? 3u : 0u;', WIN),
    'pred-guard-g-gone':   ('if (lvb_rd(LVB_PR_GUARD_G) != 1u || ', 'if (', WIN),
    'pred-guard-r-gone':   ('lvb_rd(LVB_PR_GUARD_R) != 1u || lvb_rd(LVB_PR_GUARD_H)', 'lvb_rd(LVB_PR_GUARD_H)', WIN),
    'pred-guard-h-gone':   (' || lvb_rd(LVB_PR_GUARD_H) != 1u) why = 2u;', ') why = 2u;', WIN),
    'pred-override-gone':  ('else if (lvb_rd(LVB_PR_OV_ON) == 1u && lvb_rd(LVB_PR_OV) != 0u) why = 3u;', '', WIN),
    'pred-override-on-only': ('lvb_rd(LVB_PR_OV_ON) == 1u && lvb_rd(LVB_PR_OV) != 0u', 'lvb_rd(LVB_PR_OV_ON) == 1u', WIN),
    'pred-frel-gone':      ('else if (lvb_rd(LVB_PR_FREL) != 0xFFFFFFFFu) why = 4u;', '', WIN),
    'pred-one-read':       ('if (iso != n->piso || st != n->pseen) {', 'if (0) {', WIN),
    'pred-beats-cal':      ('        if (!dout) { dout = pr; n->padopt++; }', '        if (1) { dout = pr; n->padopt++; }', WIN),
    'pred-mis-not-noted':  ('n->pmis++; n->pmis_cal = dout;', 'n->pmis_cal = dout;', WIN),
    'pred-unused':         ('        if (!dout) { dout = pr; n->padopt++; }', '        if (!dout) { n->padopt++; }', WIN),
    'make-own-stale':      ('if (stale < LVB_NTAB && stale != v) {', 'if (stale < LVB_NTAB) {', WIN),
    'row-3-not-strength':  ('    if(row==3u) {', '    if(row==33u) {', ROW3, 'color_ui.c'),
    'row-3-text-fixed':    ('mv_str(s,MV_STRENGTH_T,ctext(s,T_S0+sr));', 'mv_str(s,MV_STRENGTH_T,ctext(s,T_S0));', ROW3, 'color_ui.c'),
}


def main():
    names = sys.argv[1:] or list(MUTANTS)
    survived = []
    for name in names:
        old, new, *rest = MUTANTS[name]
        tests = rest[0] if rest else GAIN
        fname = rest[1] if len(rest) > 1 else 'lvb.c'
        src = (HERE / 'native' / fname).read_text()
        if src.count(old) != 1:
            print(f'{name}: pattern found {src.count(old)} times'); survived.append(name); continue
        with tempfile.TemporaryDirectory(prefix='lut-gain-mut-') as td:
            nat = Path(td) / 'native'
            shutil.copytree(HERE / 'native', nat)
            (nat / fname).write_text(src.replace(old, new))
            env = dict(os.environ, LUT_MUTANT_SOURCE=str(nat / 'lut4.c'))
            r = subprocess.run([sys.executable, '-B', '-m', 'unittest', *tests], cwd=HERE, env=env,
                               capture_output=True, text=True)
        built = 'compile failed' not in r.stderr and 'CalledProcessError' not in r.stderr
        killed = r.returncode != 0 and built and ('FAIL:' in r.stderr or 'ERROR:' in r.stderr)
        print(f'{name}: {"killed" if killed else "SURVIVED" if built else "BUILD ERROR"}', flush=True)
        if not killed:
            survived.append(name)
            print(r.stderr[-1500:])
    print('all killed' if not survived else f'survived: {survived}')
    return 1 if survived else 0


if __name__ == '__main__':
    raise SystemExit(main())
