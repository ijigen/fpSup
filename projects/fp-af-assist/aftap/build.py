#!/usr/bin/env python3
"""Build AFTAP (loader v4 sup) -> dist/AFTAP_v<version>.BIN + dist/build.json.

    python3 -B build.py [--out DIR] [--level off|count|record|push]

The version comes from names_v4.py and must equal ./VERSION.  Before building it
checks the fp 5.02 image: the two site words, the frame layout the hooks read
(C023E9D0 / C023E6F8 prologues and stores) and that the continuations read no
register the stub does not keep.  Offline only: nothing here touches a camera.
"""
import argparse, hashlib, json, pathlib, struct, subprocess, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
V4 = ROOT / 'fpSup' / 'loader-v4'
PUSH_DIR = ROOT / 'projects' / 'isp-lab' / 'sup'
IMAGE = ROOT / 'out' / 'MAIN_c0000000.bin'
sys.path[:0] = [str(V4), str(ROOT / 'fpSup' / 'fp_usb_shell' / 'v3'), str(ROOT / 'fpSup' / 'fp_usb_shell'),
                str(ROOT / 'research/ui/tools/arm_text')]
import build_v4 as B                       # noqa: E402
import names_v4                            # noqa: E402

SUP_ID = 'AFTP'
LEVELS = {'off': 0, 'count': 1, 'record': 2, 'push': 3}
BASE = 0xC0000000

# (address, word, meaning) -- every one must hold in the image or nothing is built
IMAGE_WORDS = [
    (0xC023E75C, 0xEBFFFE8F, 'S: bl C023E1A0 in C023E6F8'),
    (0xC023EB74, 0xEB00002B, 'P: bl C023EC28 in C023E9D0'),
    (0xC023E9D0, 0xE92D44F0, 'C023E9D0 push {r4,r5,r6,r7,sl,lr} (6 words: caller lr at +0x518+20)'),
    (0xC023E9D4, 0xE3003518, 'C023E9D0 movw r3,#0x518'),
    (0xC023E9D8, 0xE04DD003, 'C023E9D0 sub sp,sp,r3'),
    (0xC023E9E0, 0xE1A05001, 'C023E9D0 mov r5,r1 (param2)'),
    (0xC023E9E4, 0xE1A06002, 'C023E9D0 mov r6,r2 (param3)'),
    (0xC023EA34, 0xE58D5510, 'C023E9D0 str r5,[sp,#0x510] (param2 kept for P)'),
    (0xC023EA40, 0xE5CD6515, 'C023E9D0 strb r6,[sp,#0x515] (param3 kept for P)'),
    (0xC023EA4C, 0xEBFFFF29, 'C023E9D0 bl C023E6F8 (the only caller of the S site function)'),
    (0xC023E6F8, 0xE92D49F0, 'C023E6F8 push {r4-r8,fp,lr} (7 words)'),
    (0xC023E6FC, 0xE3003D2C, 'C023E6F8 movw r3,#0xD2C'),
    (0xC023E700, 0xE04DD003, 'C023E6F8 sub sp,sp,r3'),
    (0xC023EB70, 0xE1A00004, 'mov r0,r4 before P (r4 = the model)'),
]
S_BELOW_P = 4 * 7 + 0xD2C                  # = aftap.h S_BELOW_P
FIELDS = ['magic', 'layout', 'level', 'ring_want', 'hits_s', 'hits_p', 'in_s', 'in_p', 'overlaps', 'rec_skip',
          'drops', 'unpaired', 'head', 'tail', 'inflight', 'ring', 'ring_raw', 'ring_cap', 'gate', 'pend',
          'pend_sp', 'pend_t', 'copy_us_max', 'n_alloc', 'n_alloc_fail', 'n_free', 'n_free_wait', 'n_push',
          'n_push_skip', 'n_push_err', 'n_release', 'task_id', 'task_steps', 'next_s', 'next_p', 'fn_s', 'fn_p',
          'lens', 'run', 'dp_state', 'dp_t0', 'dp_ep', 'dp_why', 'w', 'w.px', 'w.px.armed', 'w.px.owns', 'w.px.n_sent', 'w.px.n_lost']


class BuildError(RuntimeError):
    pass


def word(img, a):
    return struct.unpack_from('<I', img, a - BASE)[0]


def check_image(img):
    bad = [f'{a:#010x} {m}: {word(img, a):#010x} != {w:#010x}' for a, w, m in IMAGE_WORDS if word(img, a) != w]
    if bad:
        raise BuildError('not the fp 5.02 image the hooks were written for:\n  ' + '\n  '.join(bad))
    if S_BELOW_P != 0xD48:
        raise BuildError('S_BELOW_P')
    for site in (0xC023E75C, 0xC023EB74):
        bad = continuation_reads(img, site + 4)
        if bad:
            raise BuildError(f'{site + 4:#x}: continuation reads {bad} before writing them')


def continuation_reads(img, at, regs=('r2', 'r3', 'r12'), depth=2):
    """Registers of `regs` the code at `at` reads before writing, up to its first
    call on every path (conditional branches followed, `depth` deep).  The stubs
    keep r0/r1 (the native's return) and r4-r11, sp; r2, r3, ip are theirs."""
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    md.detail = True
    found = set()

    def walk(pc, live, d):
        for i in md.disasm(img[pc - BASE:pc - BASE + 4 * 40], pc):
            rd, wr = i.regs_access()
            names = {i.reg_name(r) for r in rd}
            names = {'r12' if n in ('ip', 'r12') else n for n in names}
            found.update(live & names)
            if i.mnemonic in ('bl', 'blx'):
                return
            for r in wr:
                n = i.reg_name(r)
                live.discard('r12' if n == 'ip' else n)
            if i.group(capstone.CS_GRP_JUMP):
                if d and i.operands and i.operands[0].type == capstone.arm.ARM_OP_IMM:
                    walk(i.operands[0].imm, set(live), d - 1)
                if i.cc in (capstone.arm.ARM_CC_AL, capstone.arm.ARM_CC_INVALID):
                    return
            if not live:
                return
    walk(at, set(regs), depth)
    return sorted(found)


def compile_unit(tmp, defines=(), level=1):
    extra = ['-I', str(HERE), '-I', str(PUSH_DIR), '-mno-movt', f'-DAFTAP_LEVEL={level}u',
             *[f'-D{d}' for d in defines]]
    return B.compile_unit(tmp, HERE / 'aftap.c', 'sup_entry', extra)


def layout(tmp):
    """sizeof(struct aftap) and the field offsets, from the compiler itself."""
    probe = tmp / 'probe.c'
    lines = ['#include <stddef.h>', '#include "aftap.h"', 'char p_size[sizeof(struct aftap)];']
    for f in FIELDS:
        lines.append(f'char p_{f.replace(".", "_")}[offsetof(struct aftap, {f}) + 1];')
    probe.write_text('\n'.join(lines) + '\n')
    obj = tmp / 'probe.o'
    r = subprocess.run(['clang', *B.CFLAGS, '-I', str(HERE), '-c', str(probe), '-o', str(obj)],
                       capture_output=True, text=True)
    if r.returncode:
        raise BuildError('layout probe:\n' + r.stderr)
    d = obj.read_bytes()
    shoff, = struct.unpack_from('<I', d, 0x20)
    shnum, = struct.unpack_from('<H', d, 0x30)
    secs = [struct.unpack_from('<10I', d, shoff + 40 * i) for i in range(shnum)]
    sym = next(s for s in secs if s[1] == 2)
    strs = secs[sym[6]]
    got = {}
    for i in range(sym[5] // 16):
        n, _v, size = struct.unpack_from('<III', d, sym[4] + 16 * i)
        got[d[strs[4] + n:d.index(b'\0', strs[4] + n)].decode()] = size
    out = {f: got['p_' + f.replace('.', '_')] - 1 for f in FIELDS}
    if out['w.px'] % 64:
        raise BuildError('the engine is not 64-aligned in the state')
    return got['p_size'], out


def build(defines=(), level='count', image=None):
    """(bin bytes, info).  `defines`: mutation tests only."""
    img = image if image is not None else IMAGE.read_bytes()
    check_image(img)
    ver = names_v4.version(SUP_ID)
    if (HERE / 'VERSION').read_text().strip() != ver:
        raise BuildError(f'VERSION {(HERE / "VERSION").read_text().strip()!r} != names_v4 {ver!r}')
    with tempfile.TemporaryDirectory(prefix='aftap-') as t:
        tmp = pathlib.Path(t)
        text = compile_unit(tmp, defines, LEVELS[level])
        state_bytes, offs = layout(tmp)
    body = text.code + b'\0' * (-len(text.code) % 4)
    entry = B.SL4_HEADER_LEN + text.functions['sup_entry']
    args = dict(version=1, min_svc=5, flags=B.SL_F_CACHED_OK, name=names_v4.display(SUP_ID))
    first = B.make_sup(body, entry, SUP_ID, **args)
    state_at = (len(first) + 63) & ~63
    data = B.make_sup(body, entry, SUP_ID, block_size=state_at + state_bytes, **args)
    if len(data) != len(first):
        raise BuildError('file length moved')
    info = {'file': names_v4.file_name(SUP_ID), 'version': ver, 'level': level, 'file_len': len(data),
            'block_size': state_at + state_bytes, 'state_at': state_at, 'state_bytes': state_bytes,
            'state': offs, 'functions': {k: v for k, v in text.functions.items()},
            'sha256': hashlib.sha256(data).hexdigest(),
            'image_sha256': hashlib.sha256(img).hexdigest(), 'defines': list(defines)}
    return data, info


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', type=pathlib.Path, default=HERE / 'dist')
    ap.add_argument('--level', choices=LEVELS, default='count', help='the level at boot (default count)')
    a = ap.parse_args()
    data, info = build(level=a.level)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / info['file']).write_bytes(data)
    (a.out / 'build.json').write_text(json.dumps(info, indent=1))
    print(f'{info["file"]}  {len(data)} B  block {info["block_size"]} B  state +{info["state_at"]}  '
          f'level {a.level}  sha256 {info["sha256"]}')


if __name__ == '__main__':
    main()
