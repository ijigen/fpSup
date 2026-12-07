#!/usr/bin/env python3
"""0.1.17test 拿掉 Film Gen 4（validation/20261207-remove-gen4/README.md）的突變檢查：每個突變改一個檔一處，跑指定測試，
必須有測試失敗。0.1.16test 存的 Film Gen 4 / Pocket 6K 紀錄當成未設定的那幾行各拿掉一次；主機 recover 的兩行；
Blackmagic 的 Gamma 多一列。native 走暫存複本（LUT_MUTANT_SOURCE）；.py 原地改、跑完一定還原。

    cd fpSup/lut && python3 -B mutate_no_gen4.py [名字 ...]
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAVED = ['test_no_gen4.NativeSavedRecordTests']
MODEL = ['test_no_gen4.NativeModelTests']
HOST = ['test_no_gen4.HostTests']

# name: (old, new, tests, file) -- file under native/ (.c) or fpSup/lut (.py)
MUTANTS = {
    'c-user-gamma-8-kept':   ('if(e->user_gamma==8u){e->user_gamma=0u;e->user_flags&=~LIB_GAMMA;}', '', SAVED, 'library4.c'),
    'c-author-gamma-8-kept': ('if(e->author_gamma==8u){e->author_gamma=0u;e->author_flags&=~LIB_GAMMA;}', '', SAVED, 'library4.c'),
    'c-user-matrix-3-kept':  ('if(e->user_matrix==3u){e->user_matrix=0u;e->user_flags&=~LIB_MATRIX;}', '', SAVED, 'library4.c'),
    'c-author-matrix-3-kept': ('if(e->author_matrix==3u){e->author_matrix=0u;e->author_flags&=~LIB_MATRIX;}', '', SAVED, 'library4.c'),
    'c-effective-gamma-1-kept': ('        if(e->color==2u && e->gamma==1u)e->gamma=0u;        /* Extended Video', '        /* Extended Video', SAVED, 'library4.c'),
    'c-gamma-8-to-film':     ('if(e->user_gamma==8u){e->user_gamma=0u;e->user_flags&=~LIB_GAMMA;}',
                              'if(e->user_gamma==8u){e->user_gamma=6u;}', SAVED, 'library4.c'),
    'c-gen4-supported-again': ('static int supported(u32 color,u32 gamma) { return color<8 && (color==2 ? gamma==6 : gamma<6); }',
                               'static int supported(u32 color,u32 gamma) { return color<8 && (color==2 ? gamma==6 || gamma==8 : gamma<6); }',
                               MODEL, 'lut4.c'),
    'py-recover-gamma-kept': ("            if ug==REMOVED_GAMMA_INDEX:uf&=~GAMMA_SET;ug=0", "            pass", HOST, 'library.py'),
    'py-recover-matrix-kept': ("            if um==REMOVED_MATRIX_INDEX:uf&=~MATRIX_SET;um=0", "            pass", HOST, 'library.py'),
    'py-gen4-listed-again':  ("BLACKMAGIC_GAMMAS = ('blackmagic-film',)", "BLACKMAGIC_GAMMAS = ('blackmagic-film', 'blackmagic-p6k-film-gen4')", HOST, 'cinemadng.py'),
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
            with tempfile.TemporaryDirectory(prefix='lut-nogen4-mut-') as td:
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
