#!/usr/bin/env python3
"""0.1.5test 增益規則(native/lvb.c lvb_gs_stub / lvb_dg_stub / lvb_gain_install)的突變檢查:
每個突變改 lvb.c 一處,跑 test_lvb_native.GainNativeTests,必須有測試失敗。原檔不動。

    cd fpSup/lut && python3 -B mutate_gain.py [名字 ...]
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TESTS = ['test_lvb_native.GainNativeTests']

# name: (old, new) in native/lvb.c
MUTANTS = {
    'a-not-standby-too':   ('"   bxne    lr\\n"                       /* not standby', '"   nop\\n"                       /* not standby'),
    'a-no-set-check':      ('"   bne     1f\\n"                       /* not one of our sets', '"   nop\\n"                       /* not one of our sets'),
    'a-held-set-only':     ('"   ldrne   r3, [r0, #12]\\n"', '"   ldrne   r3, [r0, #8]\\n"'),
    'a-colour-ignored':    ('"   cmp     ip, #0xC\\n"', '"   cmp     ip, ip\\n"'),
    'a-format-ignored':    ('"   ldr     ip, [r3, #0x784]\\n"', '"   mov     ip, #0\\n"'),
    'a-bits-ignored':      ('"   ldr     ip, [r3, #0x788]\\n"', '"   mov     ip, #0\\n"'),
    'a-bank-a-always':     ('"   movwne  r3, #0x8B84\\n"', '"   movwne  r3, #0x32BC\\n"'),
    'a-playback-ignored':  ('"   movhi   r1, #1\\n"', '"   mov     r1, #1\\n"'),
    'a-playback-range':    ('"   cmp     ip, #2\\n"', '"   cmp     ip, #1\\n"'),
    'a-rule-8':            ('"   mov     r2, #7\\n"', '"   mov     r2, #8\\n"'),
    'a-uses-r4':           ('"   ldr     r3, [r0, #16]\\n"\n"   add     r3, r3, #1\\n"\n"   str     r3, [r0, #16]\\n"',
                            '"   ldr     r4, [r0, #16]\\n"\n"   add     r4, r4, #1\\n"\n"   str     r4, [r0, #16]\\n"'),
    'b-bank-ignored':      ('"   bxne    lr\\n"                       /* bank 1', '"   nop\\n"                       /* bank 1'),
    'b-playback-ignored':  ('"   bxls    lr\\n"', '"   nop\\n"'),
    'b-eff-ignored':       ('"   ldr     r1, [r0, #4]\\n"\n"   cmp     r1, #1\\n"', '"   mov     r1, #1\\n"\n"   cmp     r1, #1\\n"'),
    'b-pushes':            ('"   ldr     r6, [ip]\\n"                 /* the original: the clamped',
                            '"   push    {r4}\\n"\n"   pop     {r4}\\n"\n"   ldr     r6, [ip]\\n"                 /* the original: the clamped'),
    'b-2x':                ('"   mov     r6, #0x400\\n"', '"   mov     r6, #0x800\\n"'),
    'sync-preview-dropped': ('    M->gn.p08[1] = V && V->ok ? (u32)(uintptr_t)V->mat08 : 0;', '    M->gn.p08[1] = 0; (void)V;'),
    'sync-never-cleared':  ('    M->gn.p08[0] = S && S->ok ? (u32)(uintptr_t)S->mat08 : 0;',
                            '    if (S && S->ok) M->gn.p08[0] = (u32)(uintptr_t)S->mat08;'),
    'install-no-stock-check': ('    if (lvb_rd(LVB_GS_SITE) != LVB_GS_W || lvb_rd(LVB_DG_SITE) != LVB_DG_W) return 4;', ''),
    'install-claim-ignored': ('    stock[0] = LVB_DG_W; if (svc->claim(svc, LVB_DG_SITE, 4u, stock, SL_EXCL) != SL_OK) return 5;',
                              '    stock[0] = LVB_DG_W; (void)svc->claim(svc, LVB_DG_SITE, 4u, stock, SL_EXCL);'),
    'install-lvb-fails-too': ('    s->lvb.gain_result = LUT_BISECT == 4 ? 0x99u : lvb_gain_install(s, M);   /* a refusal: only the gain rule is off */\n    return 0;',
                              '    s->lvb.gain_result = LUT_BISECT == 4 ? 0x99u : lvb_gain_install(s, M);   /* a refusal: only the gain rule is off */\n'
                              '    if (s->lvb.gain_result) s->lvb.ready = 0;\n    return 0;'),
}


def main():
    names = sys.argv[1:] or list(MUTANTS)
    src = (HERE / 'native/lvb.c').read_text()
    survived = []
    for name in names:
        old, new = MUTANTS[name]
        if src.count(old) != 1:
            print(f'{name}: pattern found {src.count(old)} times'); survived.append(name); continue
        with tempfile.TemporaryDirectory(prefix='lut-gain-mut-') as td:
            nat = Path(td) / 'native'
            shutil.copytree(HERE / 'native', nat)
            (nat / 'lvb.c').write_text(src.replace(old, new))
            env = dict(os.environ, LUT_MUTANT_SOURCE=str(nat / 'lut4.c'))
            r = subprocess.run([sys.executable, '-B', '-m', 'unittest', *TESTS], cwd=HERE, env=env,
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
