#!/usr/bin/env python3
"""0.1.12test「Pocket 6K」模式（Film Gen 4 gamma、Pocket 6K 矩陣、Film 重映射表）的突變檢查：每個突變改一個檔一處，跑指定測試，
必須有測試失敗。native 的突變走 mutate_gain 的做法（暫存 native 複本、LUT_MUTANT_SOURCE）；.py 的突變原地改、跑完一定還原。

    cd fpSup/lut && python3 -B mutate_p6k.py [名字 ...]
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
T = 'test_p6k_mode.'
REMAP = [T + 'RemapNativeTests']
PAGE = [T + 'NativeImportTests.test_the_settings_page_film_gen_4_and_its_one_matrix']
REFUSE = [T + 'NativeImportTests.test_pocket_6k_is_refused_for_other_gammas']
IMPORT = [T + 'NativeImportTests.test_the_author_tags_and_the_cameras_asset']
MODEL = [T + 'NativeModelTests']
CONV = [T + 'NativeConversionTests']
HOST = [T + 'CurveAndMenuTests', T + 'LibraryRuleTests', T + 'ConstantTests', T + 'RemapHostTests', T + 'PageDataTests',
        T + 'RangeTests']

# name: (old, new, tests, file) -- file under native/ (.c / .h) or fpSup/lut (.py)
MUTANTS = {
    # lvb.c: the Film remap (the twin must catch any change of the native tables)
    'c-remap-off':        ('    if (wide && lvb_is_film(S)) {', '    if (0 && wide && lvb_is_film(S)) {', REMAP, 'lvb.c'),
    'c-remap-c-index':    ("    lvb_film_c((i32)k - 4, &F->a,", "    lvb_film_c((i32)k - 3, &F->a,", REMAP, 'lvb.c'),
    'c-remap-kappa':      ('num = num + (double)S->mat[k] * m;', 'num = num + (double)S->mat[k] * m * 1.001;', REMAP, 'lvb.c'),
    'c-remap-ln-term':    ('    for (u32 n = 1; n < 9u; n++) p = p * t2 + K->inv[n];', '    for (u32 n = 1; n < 8u; n++) p = p * t2 + K->inv[n];', REMAP, 'lvb.c'),
    # (dropping exp's last terms -- 1/12! alone ~1e-14, down to 1/8! ~6e-9 relative -- moves no u16 entry (measured: both
    #  survive; equivalent at the tables' resolution); the series cut after r^4 (~4e-5) must show)
    'c-remap-exp-terms':  ('    for (u32 k = 1; k < 11u; k++) p = p * r + K->fact[k];', '    for (u32 k = 9; k < 11u; k++) p = p * r + K->fact[k];', REMAP, 'lvb.c'),
    'c-remap-round':      ('double q = (lin5 * F->s) * K->q16 + 0.5;', 'double q = (lin5 * F->s) * K->q16;', REMAP, 'lvb.c'),
    'c-remap-toe':        ('    double y = lin < F->xt ?', '    double y = lin < F->xt * 0.5 ?', REMAP, 'lvb.c'),
    'c-remap-film-c':     ('    case -2: *a = ', '    case -9: *a = ', REMAP, 'lvb.c'),
    # lvb.c: the matrix and the axis
    'c-c2x-std-for-p6k':  ('    if (e->color == 2u && e->matrix == MAT_P6K) lvb_c2x_p6k(s->lvb.c2x);', '    if (0) lvb_c2x_p6k(s->lvb.c2x);', CONV, 'lvb.c'),
    'c-c2x-p6k-value':    ('m[0] = 541564; m[1] = 164135;', 'm[0] = 541564; m[1] = 174135;', CONV, 'lvb.c'),
    # lut4.c: the model
    'c-unsupported':      ('gamma==6 || gamma==8 :', 'gamma==6 :', MODEL, 'lut4.c'),
    'c-curve-slot':       ('(gamma>7u?gamma-1u:gamma)*2u*CURVE_N', 'gamma*2u*CURVE_N', MODEL, 'lut4.c'),
    'c-gamma-id':         ('return color==2u?6u+2u*gamma:gamma;', 'return color==2u?6u+gamma:gamma;', MODEL + PAGE, 'lut4.c'),
    # library4.c: the rules
    'c-p6k-any-matrix':   ('(m==MAT_P6K)==!!p6k;', '((m==MAT_P6K)==!!p6k || 1);', PAGE + IMPORT, 'library4.c'),
    'c-p6k-default-off':  ('    else m=p6k?MAT_P6K:MAT_OFF;', '    else m=MAT_OFF;', PAGE, 'library4.c'),
    'c-p6k-default-unset': ('    else m=p6k?MAT_P6K:MAT_OFF;', '    else m=p6k?MAT_N:MAT_OFF;', PAGE + IMPORT, 'library4.c'),
    'c-p6k-not-refused':  ('    if((m==MAT_P6K)!=(want.color==2u && want.gamma==1u && (want.flags&LIB_GAMMA)))return s->last_error=SL_BADARG;   /* 0.1.12test */\n', '', REFUSE, 'library4.c'),
    'c-gamma-8-store':    ('color==2u?6u+2u*gamma:gamma,want.author_gamma', 'color==2u?6u+gamma:gamma,want.author_gamma', PAGE, 'library4.c'),
    # import.c: the author's tags
    'c-no-gamma-tag':     ('             if(imp_is(v,string(s,132))){e->author_gamma=8u;e->author_flags|=LIB_GAMMA;}}', '             }', IMPORT, 'import.c'),
    'c-no-matrix-tag':    ('             if(imp_is(v,string(s,133)))mode=MAT_P6K;}', '             }', IMPORT, 'import.c'),
    # import.c: the Linear curve written on the camera (not carried in the import section since 0.1.12test)
    'c-linear-ties':      ('if(rem>half || (rem==half && (v&1u)))v++;', 'if(rem>=half)v++;', IMPORT, 'import.c'),
    'c-linear-top':       ('if(k==27u*256u)v=1u<<27;', 'if(k==27u*256u)v=1u<<26;', IMPORT, 'import.c'),
    'c-linear-not-made':  ('    imp_linear((i32 *)(void *)(a+header+lin));\n', '', IMPORT, 'import.c'),
    # color_ui.c: the settings page
    'c-no-p6k-variant':   ('mv_int(s,MV_MATRIX_X,p6k?2u:custom);mv_int(s,MV_MATRIX_V,mv);}', 'mv_int(s,MV_MATRIX_X,custom);mv_int(s,MV_MATRIX_V,mv);}', PAGE, 'color_ui.c'),
    # (0.1.13test: with Pocket 6K filled in, the list's row 0 is the value already there -- no event, and the notice finds
    #  it set; an unmapped row 0 (Standard) would also be refused by library_set_matrix (c-p6k-not-refused): equivalent now,
    #  kept as a guard, not run)
    # 'c-row-not-mapped':   ('return settings_p6k(e)?(row?MAT_N:MAT_P6K):row;', 'return settings_p6k(e)?row:row;', PAGE, 'color_ui.c'),
    'c-gamma-cap':        ('mv_int(s,MV_GAMMA_M,bmd?1u:5u);', 'mv_int(s,MV_GAMMA_M,bmd?0u:5u);', PAGE, 'color_ui.c'),
    # host twins
    'py-remap-off':       ('    fpos = film_positions(film) if film is not None and axis == AXIS_WIDE else None',
                           '    fpos = None', HOST, 'jft.py'),
    'py-ln-term':         ('for n in (17.0, 15.0, 13.0, 11.0, 9.0, 7.0, 5.0, 3.0, 1.0):', 'for n in (17.0, 15.0, 13.0, 11.0, 9.0, 7.0, 5.0, 1.0):', HOST, 'jft.py'),
    'py-p6k-default':     ("or (P6K_MATRIX if p6k else 'off')", "or (None if p6k else 'off')", HOST, 'library.py'),
    'py-p6k-matrix-ok':   ("ok=lambda m:m is not None and (m!='custom' or custom) and (m==P6K_MATRIX)==p6k",
                           "ok=lambda m:m is not None and (m!='custom' or custom)", HOST, 'library.py'),
    'py-no-third-model':  ("            ('LC_MATRIX_P', rows_csv([P6K_LABEL])),\n", '', HOST, 'settings_y51.py'),
    'py-setlist-end':     ("            set_list_end(pg, out, lst, VARIANT_FRAMES[len(spec['models']) - 1])\n", "            pass\n", HOST, 'settings_y51.py'),
    'py-frame':           ('VARIANT_FRAMES = (0, 0x21, 0x42)', 'VARIANT_FRAMES = (0, 0x21, 0x43)', HOST, 'settings_y51.py'),
    'py-curve-c':         ("        return P6.film(x, c=5)", "        return P6.film(x, c=4)", HOST, 'color.py'),
}


def run(tests, env=None):
    return subprocess.run([sys.executable, '-B', '-m', 'unittest', *tests], cwd=HERE, env=env, capture_output=True, text=True)


def main():
    names = sys.argv[1:] or list(MUTANTS)
    survived = []
    for name in names:
        old, new, tests, fname = MUTANTS[name]
        native = not fname.endswith('.py')
        path = (HERE / 'native' / fname) if native else HERE / fname
        src = path.read_text()
        if src.count(old) != 1:
            print(f'{name}: pattern found {src.count(old)} times', flush=True); survived.append(name); continue
        if native:
            with tempfile.TemporaryDirectory(prefix='lut-p6k-mut-') as td:
                nat = Path(td) / 'native'
                shutil.copytree(HERE / 'native', nat)
                (nat / fname).write_text(src.replace(old, new))
                r = run(tests, dict(os.environ, LUT_MUTANT_SOURCE=str(nat / 'lut4.c')))
        else:
            try:
                path.write_text(src.replace(old, new))
                r = run(tests)
            finally:
                path.write_text(src)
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
