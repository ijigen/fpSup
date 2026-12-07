#!/usr/bin/env python3
"""0.1.16test 分數分段（validation/20261207-score-bands/README.md）的突變檢查：每個突變改一個檔一處，跑指定測試，
必須有測試失敗。拿掉一段、軸的除法錯、平均規則錯、色卡用錯段、p95 規則錯（native 與主機各一份）。native 走暫存複本
（LUT_MUTANT_SOURCE）；.py 原地改、跑完一定還原（跑的時候別同時跑會 import jft 的東西）。

    cd fpSup/lut && python3 -B mutate_score.py [名字 ...]
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
W = ['test_conv_native.WideConvNativeTests.test_a_wide_cube_scores_shadow_mid_and_high']
H = ['test_conv_native.ConvNativeTests.test_on_converts_first_and_the_row_comes_after',
     'test_conv_native.ConvNativeTests.test_the_chart_shows_target_and_fit_and_stays_after_the_finish']
HOST = ['test_jfit.RangeAxisHostTests']

# name: (old, new, tests, file) -- file under native/ (.c) or fpSup/lut (.py)
MUTANTS = {
    'c-axis8-no-high':    ('C->nchk = wide ? CONV_CHK : CONV_CHK_1;', 'C->nchk = wide ? CONV_CHK_1 : CONV_CHK_1;', W, 'conv.c'),
    'c-mean-no-shadow':   ('float m = sum[0] / (float)CONV_CHK_S + ', 'float m = 0.0f * sum[0] + ', W + H, 'conv.c'),
    'c-axis8-no-div8':    ('i32 v = wide ? conv_div8(src[j]) : src[j];', 'i32 v = src[j];', W, 'conv.c'),
    'c-plain-mean':       ('float mean = conv_band_mean(sum, n);', 'float mean = (sum[0] + sum[1] + sum[2]) / (float)n;', W + H, 'conv.c'),
    'c-chart-plain-mean': ('conv_pct((u32)conv_round(100.0f * conv_band_mean(sum, C->nchk)))',
                           'conv_pct((u32)conv_round(100.0f * (sum[0] + sum[1] + sum[2]) / (float)C->nchk))', W + H, 'conv.c'),
    'c-chart-band':       ('#define CONV_CHK0     72u', '#define CONV_CHK0     24u', W + H, 'conv.c'),
    'c-p95-old-rule':     ('d[113] + 0.05f * (d[114] - d[113])', 'd[67] + 0.45f * (d[68] - d[67])', H, 'conv.c'),
    'py-axis8-no-high':   ("    bands = SCORE_BANDS[:2 if axis == 1 else 3]", "    bands = SCORE_BANDS[:2]", HOST, 'jft.py'),
    'py-axis8-no-div8':   ("    return L[:SCORE_BANDS[1][1]] if axis == 1 else div8_q20(L)", "    return L[:SCORE_BANDS[1][1]] if axis == 1 else L", HOST, 'jft.py'),
    'py-plain-mean':      ("    return (float(np.mean([dE[a:b].mean() for a, b in bands])),", "    return (float(dE.mean()),", HOST, 'jft.py'),
    'py-chart-band':      ("SCORE_MID0 = 72 ", "SCORE_MID0 = 24 ", HOST, 'jft.py'),
    'py-axis1-no-shadow': ("    return L[:SCORE_BANDS[1][1]] if axis == 1", "    return L[48:SCORE_BANDS[1][1]] if axis == 1", HOST, 'jft.py'),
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
            with tempfile.TemporaryDirectory(prefix='lut-score-mut-') as td:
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
