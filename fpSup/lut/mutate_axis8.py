#!/usr/bin/env python3
"""0.1.15test 軸 8 取樣（validation/20261207-axis8-fit/IMPLEMENTATION.md）的突變檢查：每個突變改一個檔一處，跑指定測試，
必須有測試失敗。規格 1-4 各自拿掉一次（native 與主機各一份），加版本號。native 走暫存複本（LUT_MUTANT_SOURCE）；
.py 原地改、跑完一定還原（跑的時候別同時跑會 import jft 的東西）。

    cd fpSup/lut && python3 -B mutate_axis8.py [名字 ...]
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SET = ['test_conv_native.WideConvNativeTests.test_a_wide_cube_takes_the_axis_8_sample_set_as_jft_convert']
HDR = ['test_conv_native.WideConvNativeTests.test_a_wide_cube_converts_on_the_axis_of_8_into_a_version_5_file']
STALE = ['test_lvb_native.TablesNativeTests.test_an_older_file_is_stale_whatever_its_axis']
HOST = ['test_jfit.RangeAxisHostTests']

# name: (old, new, tests, file) -- file under native/ (.c) or fpSup/lut (.py)
MUTANTS = {
    # native
    'c-1-grid-squares':   ('    rc = lvb_fit(s, F, &C->scratch, wide, 0u);', '    rc = lvb_fit(s, F, &C->scratch, 0u, 0u);', SET, 'conv.c'),
    'c-1-cube-ignored':   ('M->x[j][c] = M->y[j][c] = cube ?', 'M->x[j][c] = M->y[j][c] = (cube & 0u) ?', SET, 'lvb.c'),
    'c-2-no-grey8':       ('u32 ng = wide ? CONV_GREY + CONV_G8 : CONV_GREY,', 'u32 ng = CONV_GREY,', SET, 'conv.c'),
    'c-2-grey8-not-div':  ('C->gy[j / 3u][c] = conv_div8(v);', 'C->gy[j / 3u][c] = v;', SET, 'conv.c'),
    'c-2-grey8-weight-1': ('C->w[j] *= CONV_G8_W;', 'C->w[j] *= 1.0f;', SET, 'conv.c'),
    'c-2-div8-truncates': ('return (v + 4) >> 3;', 'return v >> 3;', SET, 'conv.c'),
    'c-3-hsv-not-div':    ('if (!(j / 3u & 1u)) C->xs[3u * n + j] *= 0.125f;', 'if (!(j / 3u & 1u)) C->xs[3u * n + j] *= 1.0f;', SET, 'conv.c'),
    'c-3-hsv-odd-div':    ('if (!(j / 3u & 1u)) C->xs[3u * n + j] *= 0.125f;', 'if (j / 3u & 1u) C->xs[3u * n + j] *= 0.125f;', SET, 'conv.c'),
    'c-4-dense-not-div':  ('if (!(j / 3u & 1u)) xd[j] = (float)conv_div8(', 'if (0) xd[j] = (float)conv_div8(', SET, 'conv.c'),
    'c-version-3':        ('conv_w32(h + 4, JFT_VER);', 'conv_w32(h + 4, 3u);', HDR, 'conv.c'),
    'c-v3-still-read':    ('    return v == JFT_VER && (a == 1u', '    return (v == JFT_VER || v == 3u) && (a == 1u', STALE, 'lvb.c'),
    'c-chk-not-div':      ('i32 v = wide ? conv_div8(src[j]) : src[j];', 'i32 v = src[j];', ['test_conv_native.WideConvNativeTests.test_a_wide_cube_scores_the_checker_at_its_exposure'], 'conv.c'),
    'c-hi-weight-1':      ('#define CONV_HI_W     0.1f', '#define CONV_HI_W     1.0f', SET, 'conv.c'),
    'c-hi-no-pass':       ('for (u32 j = 0; wide && j < n + JF_NHSV + JF_NDX; j++) {', 'for (u32 j = 0; 0 && j < n + JF_NHSV + JF_NDX; j++) {', SET, 'conv.c'),
    'c-hi-one-channel':   ('if (x[0] > CONV_HI_Z || x[1] > CONV_HI_Z || x[2] > CONV_HI_Z)', 'if (x[1] > CONV_HI_Z)', SET, 'conv.c'),
    # host twin
    'py-hi-weight-1':     ('HI_W = 0.1  ', 'HI_W = 1.0  ', HOST, 'jft.py'),
    'py-hi-not-dense':    ('        wd = hi_weights(xd, wd)', '        wd = wd', HOST, 'jft.py'),
    'py-chk-not-div':     ('        chk = div8_q20(chk)', '        chk = chk', ['test_jfit.RangeAxisHostTests.test_axis_8_scores_the_checker_at_its_exposure'], 'jft.py'),
    'py-1-grid-squares':  ('    return (2047 / F.WHITE_INDEX) * (k / 10.) ** 3', '    return (2047 / F.WHITE_INDEX) * (k / 10.) ** 2', HOST, 'jft.py'),
    'py-1-fit-squares':   ('_fit_lvb_on(target, strength, lvb_samples(axis))', '_fit_lvb_on(target, strength, lvb_samples(1))', HOST, 'jft.py'),
    'py-2-no-grey8':      ('        g = np.r_[div8_q20(g), g]', '        g = np.r_[g, g]', HOST, 'jft.py'),
    'py-2-grey8-weight-1': ('        w[len(lv):len(lv) + GREY_LEVELS * 7] *= G8_W', '        w[len(lv):len(lv) + GREY_LEVELS * 7] *= 1.0', HOST, 'jft.py'),
    'py-2-div8-truncates': ('    return np.floor((v + 4) / 8) / (1 << 20)', '    return np.floor(v / 8) / (1 << 20)', HOST, 'jft.py'),
    'py-3-hsv-not-div':   ('        h[::2] /= AXIS_WIDE', '        h[::2] /= 1', HOST, 'jft.py'),
    'py-4-dense-not-div': ('        xd[::2] = div8_q20(xd[::2])', '        xd[::2] = xd[::2]', HOST, 'jft.py'),
    'py-version-4':       ('VERSION = 5 ', 'VERSION = 4 ', HOST, 'jft.py'),
    'py-min-shift-0':     ('    return 1 if axis == AXIS_WIDE else 0', '    return 0', HOST, 'jft.py'),
    'py-window-cap-unshifted': ('    return min((WHITE * d_out // d_lv) >> shift, NTONE - 1)', '    return min(WHITE * d_out // d_lv, NTONE - 1)', HOST, 'jft.py'),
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
            with tempfile.TemporaryDirectory(prefix='lut-ax8-mut-') as td:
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
