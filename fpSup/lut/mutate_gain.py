#!/usr/bin/env python3
"""0.1.5test（0.1.18test 改讀相機執行期狀態）增益規則(native/lvb.c lvb_gs_stub / lvb_dg_stub / lvb_gain_install)與 0.1.6test 曲線表軸、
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

# name: (old, new[, tests[, file]]) -- default GainNativeTests, native/lvb.c
MUTANTS = {
    'a-not-standby-too':   ('"   beq     9f\\n"', '"   b       9f\\n"'),
    'a-rec-eff-ignored':   ('"   ldr     r1, [r0, #4]\\n"             /* not standby', '"   mov     r1, #1\\n"             /* not standby'),
    'a-rec-5-missed':      ('"   cmpne   r2, #5\\n"', '"   cmpne   r2, #3\\n"'),
    'a-rec-6-missed':      ('"   cmpne   r2, #6\\n"', '"   cmpne   r2, #3\\n"'),
    'a-rec-all':           ('"   bxne    lr\\n"                       /* 7 (12-bit', '"   nop\\n"                       /* 7 (12-bit'),
    'a-rec-wrong-rule':    ('"   mov     r2, #7\\n"                   /* the 12-bit rule: what', '"   mov     r2, #3\\n"                   /* the 12-bit rule: what'),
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
    'a-rule-8':            ('"   mov     r2, #7\\n"                   /* movie_raw_12bit', '"   mov     r2, #8\\n"                   /* movie_raw_12bit'),
    'a-uses-r4':           ('"   ldr     r3, [r0, #16]\\n"\n"   add     r3, r3, #1\\n"\n"   str     r3, [r0, #16]\\n"',
                            '"   ldr     r4, [r0, #16]\\n"\n"   add     r4, r4, #1\\n"\n"   str     r4, [r0, #16]\\n"'),
    'b-bank-ignored':      ('"   bxne    lr\\n"                       /* other banks', '"   nop\\n"                       /* other banks'),
    'b-playback-ignored':  ('"   bxls    lr\\n"                       /* CinemaDNG playback', '"   nop\\n"                       /* CinemaDNG playback'),
    'b-eff-ignored':       ('"8: ldr     r1, [r0, #4]\\n"', '"8: mov     r1, #1\\n"'),
    'b-pushes':            ('"   ldr     r6, [ip]\\n"                 /* the original: the clamped',
                            '"   push    {r4}\\n"\n"   pop     {r4}\\n"\n"   ldr     r6, [ip]\\n"                 /* the original: the clamped'),
    'b-2x':                ('"   mov     r6, #0x400\\n"               /* 1.0x', '"   mov     r6, #0x800\\n"               /* 1.0x'),
    # ---- 0.1.21test: STILL (eff 2), bank 1
    'a-still-not-stock':   ('"   movne   r2, #0\\n"\n"   bxne    lr\\n"                       /* stock gain state (0)', '"   movne   r2, #1\\n"\n"   bxne    lr\\n"                       /* stock gain state (0)'),
    'a-still-takes-7':     ('"   cmp     r1, #1\\n"\n"   movne   r2, #0\\n"', '"   cmp     r1, #0\\n"\n"   movne   r2, #0\\n"'),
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
    'install-no-stock-check': ('    if (lvb_rd(LVB_GS_SITE) != LVB_GS_W || lvb_rd(LVB_DG_SITE) != LVB_DG_W) return 4;', ''),
    'install-claim-ignored': ('    stock[0] = LVB_DG_W; if (svc->claim(svc, LVB_DG_SITE, 4u, stock, SL_EXCL) != SL_OK) return 5;',
                              '    stock[0] = LVB_DG_W; (void)svc->claim(svc, LVB_DG_SITE, 4u, stock, SL_EXCL);'),
    'install-lvb-fails-too': ('    s->lvb.gain_result = LUT_BISECT == 4 ? 0x99u : lvb_gain_install(s, M);   /* a refusal: only the gain rule is off */\n    return 0;',
                              '    s->lvb.gain_result = LUT_BISECT == 4 ? 0x99u : lvb_gain_install(s, M);   /* a refusal: only the gain rule is off */\n'
                              '    if (s->lvb.gain_result) s->lvb.ready = 0;\n    return 0;'),
    # ---- 0.1.6test
    'tab-no-interp':       ('else v = (i32)g[idx] + (i32)((((i64)g[idx + 1] - g[idx]) * f + 0x8000) >> 16);', 'else v = (i32)g[idx] + (i32)(0 * f);', TABS),
    'tab-truncated':       ('* f + 0x8000) >> 16);', '* f) >> 16);', TABS),
    'tab-axis-ignored':    ('u64 pos = ((u64)i * d) >> (wide ? 3 : 0);', 'u64 pos = (u64)i * d;', TABS),
    'tab-top-open':        ('if (idx >= LVB_N - 1u) v = g[LVB_N - 1u];', 'if (idx >= LVB_N) v = g[LVB_N - 1u];', TABS),
    'grid-wrong':          ('case 5: return 209715u;', 'case 5: return 210000u;', TABS),
    'thr-wrong':           ('h[4] = 2896u;', 'h[4] = 2897u;', TABS),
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
    'jft-v4-refused':      ('v == 4u && a == LVB_AXIS_WIDE ? LVB_AXIS_WIDE : 0u;', '0u;', TABS),   # 0.1.15test: v4
    'render-axis-ignored': ('i32 ax = s->lvb.axis == LVB_AXIS_WIDE ? (i32)LVB_AXIS_WIDE : 1;', 'i32 ax = 1;', WIDE),
    'axis-threshold':      ('return hi > curve(s, (i32)lvb_divq((i64)(LVB_N - 1u) << 20, LVB_WHITE, 0), a->gamma) ? LVB_AXIS_WIDE : 1u;',
                            'return hi > curve(s, (i32)lvb_divq((i64)(LVB_N - 1u) << 20, LVB_WHITE, 0), a->gamma) + (1 << 21) ? LVB_AXIS_WIDE : 1u;', WIDE),
    'fit-axis-not-set':    ('                    s->lvb.axis = lvb_axis(s);\n                    rc = lvb_fit(', '                    rc = lvb_fit(', WIDE),
    'conv-header-v1':      ('conv_w32(h + 4, wide ? 4u : 1u);', 'conv_w32(h + 4, 1u);', CONV, 'conv.c'),
    # ---- 0.1.7test
    'dark-off':            ('u32 dk = wide ? CONV_DK : 0u,', 'u32 dk = 0u,', CONV, 'conv.c'),
    'dark-weight-1':       ('C->w[nb + j] = j ? 1.0f : CONV_DK_WB;', 'C->w[nb + j] = 1.0f;', CONV, 'conv.c'),
    'dark-no-render':      ('        if (rc == OK && dk) rc = lvb_render(s, C->dk, dk);\n', '', CONV, 'conv.c'),
    'dark-hsv-at-n0':      ('            jf_hsv_samples(C->xs + 3u * n);', '            jf_hsv_samples(C->xs + 3u * CONV_N);', CONV, 'conv.c'),
    'dark-v1-n':           ('        J->n = C->n; J->iters', '        J->n = CONV_N; J->iters', CONV, 'conv.c'),
    'jft-v4-written-as-2': ('conv_w32(h + 4, wide ? 4u : 1u);', 'conv_w32(h + 4, wide ? 2u : 1u);', CONV, 'conv.c'),   # 0.1.15test: v4
    'jft-v2-still-read':   ('v == 4u && a == LVB_AXIS_WIDE ? LVB_AXIS_WIDE : 0u;', '(v == 4u || v == 2u) && a == LVB_AXIS_WIDE ? LVB_AXIS_WIDE : 0u;', TABS),
    'conv-axis-not-set':   ('    s->conv.axis = s->lvb.axis = lvb_axis(s);', '    s->conv.axis = s->lvb.axis = 1u;', CONV, 'conv.c'),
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
