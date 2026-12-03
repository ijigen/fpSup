"""offsetof(struct st, member) for the test harness, with the product's own clang flags (build_v4.CFLAGS +
V3.cdefs()), from a scratch unit that includes qsct.c and emits the numbers as data.  Product bytes untouched."""
import functools, pathlib, re, shutil, subprocess, sys, tempfile
HERE = pathlib.Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / 'fpSup/loader-v4'), str(ROOT / 'fpSup/uishare')]
import build_v4 as B  # noqa: E402

MEMBERS = ('txt', 't_sel', 'ftxt', 'f_sel')


@functools.lru_cache(maxsize=None)
def offsets():
    with tempfile.TemporaryDirectory(prefix='stoff-') as t:
        src = pathlib.Path(t) / 'off.c'
        src.write_text(f'#include "{HERE / "qsct.c"}"\n' + ''.join(
            f'const unsigned OFF_{m} = __builtin_offsetof(struct st, {m});\n' for m in MEMBERS))
        clang = shutil.which('clang') or 'clang'
        r = subprocess.run([clang, *B.CFLAGS, *B.V3.cdefs(), '-I', str(HERE), '-I', str(B.HERE), '-I', str(B.FPSUP_UI),
                            '-S', str(src), '-o', '-'], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr[-2000:])
        out = {}
        for m in MEMBERS:
            mm = re.search(rf'OFF_{m}:\s*\n\s*\.(?:long|word)\s+(\d+)', r.stdout)
            if not mm:
                raise RuntimeError(f'OFF_{m} not found')
            out[m] = int(mm.group(1))
        return out


if __name__ == '__main__':
    print(offsets())
