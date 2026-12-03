#!/usr/bin/env python3
"""0.1.8test 輸入範圍（0.1.9test 起含 Blackmagic Design Film）(native/import.c imp_fp_ends / imp_fp_shaper / imp_fp_apply / imp_author、library4.c lib_fp、
lvb.c lvb_jpath、color_ui.c,主機 fp_range.py)的突變檢查:每個突變改一個檔一處,跑指定測試,必須有測試失敗。
native 的突變走 mutate_gain 的做法(暫存 native 複本、LUT_MUTANT_SOURCE);.py 的突變原地改、跑完一定還原。

    cd fpSup/lut && python3 -B mutate_fp_range.py [名字 ...]
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOST = ['test_fp_range.FpRangeHostTests']
ASSET = ['test_fp_range.FpRangeNativeTests.test_a_plain_export_reads_as_fp_finish_lut_s_file_every_gamma']
NOT = ['test_fp_range.FpRangeNativeTests.test_0_1_and_where_it_does_not_apply_read_as_written']
ROW = ['test_fp_range.FpRangeNativeTests.test_the_settings_row']
OLD = ['test_fp_range.FpRangeNativeTests.test_a_record_saved_before_0_1_8_is_looked_at_once']
JFT = ['test_fp_range.FpRangeJftTests']
UNSET = ['test_fp_range.FpRangeNativeTests.test_an_unset_field_s_first_row_can_be_chosen']

# name: (old, new, tests, file) -- file under native/ (.c / .h) or fpSup/lut (.py)
MUTANTS = {
    # the ends (lo / hi) the camera writes into the 3D range
    'c-lo-g24':          ('case 1: *lo=28362;', 'case 1: *lo=28363;', ASSET, 'import.c'),
    'c-hi-rec709':       ('case 4: *lo=815;*hi=3909029;', 'case 4: *lo=815;*hi=3909030;', ASSET, 'import.c'),
    'c-srgb-is-g26':     ('default: *lo=2339;*hi=3454446;', 'default: *lo=37440;*hi=3045951;', ASSET, 'import.c'),
    # the shaper: its exponent (x^5 for y^12 = x^5), its lo / hi, its grid, its rounding
    'c-shaper-exp':      ('double z=imp_d(0u,0u),t=x*x,lo=z,hi=4.0;t=t*t*x;', 'double z=imp_d(0u,0u),t=x*x,lo=z,hi=4.0;t=t*x*x;', ASSET, 'import.c'),
    # (a last-bit change of these doubles is below the %.8f digits: equivalent; these move them ~1e-7 relative)
    'c-shaper-lo':       ('double e0=imp_d(0x3F9BB279u,0xBAE0702Cu)', 'double e0=imp_d(0x3F9BB27Au,0xBAE0702Cu)', ASSET, 'import.c'),
    'c-shaper-hi':       ('e1=imp_d(0x400965FEu,0xA53D6E3Du)', 'e1=imp_d(0x400965FFu,0xA53D6E3Du)', ASSET, 'import.c'),
    'c-shaper-grid':     ('(double)vi*imp_d(0x3F700100u,0x10010010u)', '(double)vi*imp_d(0x3F700101u,0x10010010u)', ASSET, 'import.c'),
    'c-shaper-digits':   ('double n=(double)(i32)(u*k8+0.5);', 'double n=(double)(i32)(u*k8);', ASSET, 'import.c'),
    'c-shaper-steps':    ('for(u32 k=0;k<64u;k++) {', 'for(u32 k=0;k<30u;k++) {', ASSET, 'import.c'),
    'c-linear-1d-range': ('n1=IMP_FP_N;r1=1;rng[0][0]=0;rng[0][1]=16*Q;', 'n1=IMP_FP_N;r1=1;rng[0][0]=0;rng[0][1]=15*Q;', ASSET, 'import.c'),
    'c-linear-no-move':  ('for(u32 k=12u*rows;k>0;k--)a[at+shift+k-1u]=a[at+k-1u];', '', ASSET, 'import.c'),
    # when it applies
    'c-unit-ignored':    ('return lib_range_applies(e) && !lib_unit(e) && (e->flags&LIB_GAMMA) && e->gamma<6u;',
                          'return lib_range_applies(e) && (e->flags&LIB_GAMMA) && e->gamma<6u;', NOT, 'library4.c'),
    # 0.1.9test: Blackmagic Design Film (global Gamma 6) has the fp range too
    'c-bmd-excluded':    ('==(RNG_KNOWN|RNG_PLAIN) && e->color<8u;', '==(RNG_KNOWN|RNG_PLAIN) && e->color!=2u && e->color<8u;', ASSET, 'library4.c'),
    'c-bmd-no-ends':     ('    case 6: *lo=38003;*hi=1247396;break;', '', ASSET, 'import.c'),
    'c-lo-bmd':          ('case 6: *lo=38003;', 'case 6: *lo=38004;', ASSET, 'import.c'),
    'c-hi-bmd':          ('*hi=1247396;', '*hi=1247395;', ASSET, 'import.c'),
    'c-bmd-unit-ignored': ('return lib_range_applies(e) && !lib_unit(e) && (e->flags&LIB_GAMMA) && e->gamma<6u;',
                          'return lib_range_applies(e) && (!lib_unit(e) || e->color==2u) && (e->flags&LIB_GAMMA) && e->gamma<6u;', NOT, 'library4.c'),
    'c-range-01-ignored': ('(r3?rng[1][0]==0 && rng[1][1]==Q:', '(r3?1:', ['test_fp_range.FpRangeNativeTests.test_what_the_head_says_and_a_range_past_it'], 'import.c'),
    'c-head-1d-ignored': ('else if(imp_key(buf,j,string(s,97)) || imp_key(buf,j,string(s,101)))flat=0;', '', ['test_fp_range.FpRangeNativeTests.test_what_the_head_says_and_a_range_past_it'], 'import.c'),
    'c-head-range-ignored': ('x!=(n==2u?(k?Q:0):top?Q:0))flat=0;', 'x!=(n==2u?(k?x:x):top?x:x))flat=0;', ['test_fp_range.FpRangeNativeTests.test_what_the_head_says_and_a_range_past_it'], 'import.c'),
    'c-author-unit-ignored': ('else if(imp_is(v,string(s,127)))range|=RNG_A_SET|RNG_A_UNIT;', '', ROW + NOT, 'import.c'),
    'c-no-rescan':       ('if(!(e->origin&(0x80000000u|ORIGIN_GONE)) && !(e->range&RNG_KNOWN)){e->origin|=0x40000000u;changed=1;}', '', OLD, 'import.c'),
    # the settings row
    'c-row-not-saved':   ('if(unit!=author)want.range|=RNG_U_SET|(unit?RNG_U_UNIT:0u);', 'if(unit!=author)want.range|=0u;', ROW, 'library4.c'),
    # (not mutated: library_set_range's refusal where the setting does not apply is a second guard behind color_ui.c's
    #  settings_choice check, and the reverse -- removing one alone changes nothing a test can see)
    'c-row-variant':     ('mv_int(s,MV_RANGE_X,!on);', 'mv_int(s,MV_RANGE_X,0u);', ROW, 'color_ui.c'),
    # 0.1.10test: the list's OK / Right notice (LC_Key 82 + row) sets a field still unset (R4: no change event)
    'c-decide-ignored':  ('            settings_decide(s,key-DECIDE_KEY0);\n', '', UNSET, 'color_ui.c'),
    # (not mutated: settings_decide's "already set" test -- without it a set field is written again with the value it
    #  has: the same record, no test can see it; it only saves a LUT.BIN write)
    'py-no-gamma-notice': ("text='LC_GammaT', variant='LC_GammaX', cap='LC_GammaM', decide=83)", "text='LC_GammaT', variant='LC_GammaX', cap='LC_GammaM')", ['test_settings_y51'], 'settings_y51.py'),
    # the .JFT's name keys the reading
    'c-jpath-no-fp':     ("if (fp) { p[n++] = '_'; p[n++] = 'f'; p[n++] = 'p'; }", "(void)fp;", JFT, 'lvb.c'),
    # the host twin
    'py-lo':             ("'Gamma2.4': (0.027048017531441967, 3.174802103936399),", "'Gamma2.4': (0.027049017531441967, 3.174802103936399),", HOST, 'fp_range.py'),
    'py-exponent':       ('np.clip((x ** (1 / 2.4) - lo) / (hi - lo), 0, 1)', 'np.clip((x ** (1 / 2.2) - lo) / (hi - lo), 0, 1)', HOST, 'fp_range.py'),
    'py-digits':         ("return [q20(f'{v:.8f}') for v in shaper_values()]", "return [q20(f'{v:.7f}') for v in shaper_values()]", HOST, 'fp_range.py'),
    'py-head-plain':     ('return word | (PLAIN if three and flat else 0)', 'return word | (PLAIN if three else 0)', HOST, 'fp_range.py'),
    'py-bmd-excluded':   ('== (KNOWN | PLAIN) and 0 <= color < 8', '== (KNOWN | PLAIN) and color != 2', HOST, 'fp_range.py'),
    'py-bmd-hi':         ("'BMDFilm': (0.036242290791510416, 1.1896093492396786),", "'BMDFilm': (0.036242290791510416, 1.1896103492396786),", HOST, 'fp_range.py'),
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
            print(f'{name}: pattern found {src.count(old)} times'); survived.append(name); continue
        if native:
            with tempfile.TemporaryDirectory(prefix='lut-range-mut-') as td:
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
