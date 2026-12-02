#!/usr/bin/env python3
"""Build the SensorLab-IMX410 QS client (loader v4 sup, sup_id SL41): fpSup/SensorLab-IMX410_v<ver>.BIN (names_v4), a client
of the QS container (API 6, v0.3.1+ (v0.3.2: AEL on the first QS open): native-slot replacement, menu-to-sub-QS opening, FINE blur()).

    python3 -B build_slqs.py --out out          # + out/build-<ver>.json (offsets, sha256); older BINs untouched
    # Optional: --settings-from old.BIN preserves its validated settings record in the new build.
    python3 -B build_slqs.py --rec-delay-test --out out-rec-delay-test   # TEST build (-DAP_REC_DELAY_TEST): the same
    # file name, so only into a directory whose name says rec-delay (validation/20261107-rec-delay/README.md)
    python3 -B build_slqs.py --blk-snap-test --out out-blk-snap-test   # TEST build (-DAP_BLK_SNAP_TEST): the BlackLevel loop
                                             # snapshot ring (sq_test 50; tools/live/blk_snap.py)
    python3 -B build_slqs.py --purple-test --out out-purple-test   # TEST build (+ -DAP_PURPLE_TEST: the REC-delay build plus
    # the first-frame toggles; only into a *purple* directory; validation/20261108-purple-stock-diff/README.md)

slqs.c is one unit with the C core (#include core.c).  The core's tables are read-only data and the v4 loader
copies one flat image, so link_flat() lays out .text then the .rodata sections and resolves the Thumb calls and
the -fropi PC-relative MOVW / MOVT pairs itself; anything needing a load-time relocation is refused.  The settings record lives in the BIN at rec_off (zeros = the defaults).  No device I/O."""
import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CORE = HERE.parent / 'core'
QSC = ROOT / 'projects' / 'qs-container'
LDR = ROOT / 'fpSup' / 'loader-v4'
sys.path[:0] = [str(HERE), str(LDR), str(QSC)]
import build_v4 as B                       # noqa: E402
import names_v4 as N                       # noqa: E402  (display name, file base, version)

SUP_ID = 'SL41'
# 2026-11-07 (Bei): 'Sensor Lab-IMX410' 0.0.1test = the v0.7.39test content renamed (names_v4.py).  The card
# file's version is what the loader compares (sloader4.c cand_cmp); the header's version word is informational
# only (sups_list), so it stays a plain build number, not derived from the version string.
VERSION = '0.1.5test'                      # a literal: preview/server.py and build_web.py read it with ast
if VERSION != N.version(SUP_ID):
    raise ImportError(f'build_slqs VERSION {VERSION} != names_v4 {N.version(SUP_ID)}')
NAME = N.display(SUP_ID)
HEADER_VERSION = 20
SOURCE = HERE / 'slqs.c'
CFG_MAGIC = 0x32344C53                     # "SL42"
CFG_WORDS = 5
STATE_RESERVE = 143360 + 0x37000 + 0x3200 + 0x40 + 0x2800 + 0x340 + 0x100 + 0x20 + 0x500    # 0x500 = 0.1.3test's DESQUEEZE function (its qsc_func / subs / value texts: 1104 B); sizeof(struct st), including v0.6 playback/HUD storage; 0x340 = 0.0.7test's live-view frame-rate text (slm_state.h); 0x100 = 0.0.15test's unit texts (slm_state.h lvfu: 2 banks x 2 pages x 4 slots x 16 B; Bei 11-19 option B); 0x20 = 0.0.17test's held-back text bookkeeping (slm_state.h text_owed ..)
                                                            # and (v0.7.25test) ap.h AP_MEM_BYTES 0x16000 -> 0x36000: defect tables
                                                            # and (v0.7.26test) + 0x40: struct ap_status +7 words (AP_ABI 3)
                                                            # and (v0.7.27test) AP_MEM_BYTES 0x36000 -> 0x37000: the trace
                                           # _Static_assert in slqs.c too); v0.4.1test: + the QR shadow (205 x 205 x 2)
DMA_BYTES = 0x800 + 0x400
REC_WORDS = 2 + 33 + 4 * 8 + 1               # SLQ2 v3 (0.1.3test): + DESQUEEZE (3 words)
REC2_WORDS = 2 + 30 + 4 * 8 + 1              # SLQ2 v2 (0.1.2test and before): still accepted, loaded as DESQUEEZE OFF
SETTINGS_CFG_VERSION = 2
SETTINGS_REC_MAGIC = 0x32514C53             # "SLQ2"
SETTINGS_REC_VERSION = 3


class BuildError(RuntimeError):
    pass


def file_name():
    return N.file_name(SUP_ID)


class TextImage:
    def __init__(self, code, functions, sections):
        self.code, self.functions, self.sections = code, functions, sections


R_THM_CALL, R_THM_JUMP24, R_THM_MOVW_PREL_NC, R_THM_MOVT_PREL = 10, 30, 49, 50


def _thm_imm16(hw1, hw2):
    return ((hw1 & 0xF) << 12) | (((hw1 >> 10) & 1) << 11) | (((hw2 >> 12) & 7) << 8) | (hw2 & 0xFF)


def _thm_set_imm16(hw1, hw2, v):
    hw1 = (hw1 & ~0x040F) | ((v >> 12) & 0xF) | (((v >> 11) & 1) << 10)
    hw2 = (hw2 & ~0x70FF) | (((v >> 8) & 7) << 12) | (v & 0xFF)
    return hw1, hw2


def _thm_branch_get(hw1, hw2):
    s = (hw1 >> 10) & 1
    j1, j2 = (hw2 >> 13) & 1, (hw2 >> 11) & 1
    i1, i2 = 1 ^ (j1 ^ s), 1 ^ (j2 ^ s)
    off = (s << 24) | (i1 << 23) | (i2 << 22) | ((hw1 & 0x3FF) << 12) | ((hw2 & 0x7FF) << 1)
    return off - (1 << 25) if s else off


def _thm_branch_set(hw1, hw2, off):
    if not -(1 << 24) <= off < (1 << 24) or off & 1:
        raise BuildError(f'branch out of range {off}')
    s = (off >> 24) & 1
    i1, i2 = (off >> 23) & 1, (off >> 22) & 1
    j1, j2 = 1 ^ i1 ^ s, 1 ^ i2 ^ s
    hw1 = (hw1 & 0xF800) | (s << 10) | ((off >> 12) & 0x3FF)
    hw2 = (hw2 & 0xD000) | (j1 << 13) | (j2 << 11) | ((off >> 1) & 0x7FF)
    return hw1, hw2


def link_flat(data):
    """One ELF32 ARM relocatable (the unit: slqs.c + the core) -> flat position-independent bytes: .text, then
    every read-only data section; the Thumb calls and the -fropi PC-relative MOVW / MOVT pairs resolved here
    (REL addends from the instructions).  Anything else -- a writable section, an absolute relocation, a data
    relocation, an undefined symbol -- is refused: the image must need no relocation at load."""
    E = struct.unpack_from
    if data[:4] != b'\x7fELF' or data[4:6] != b'\x01\x01' or E('<H', data, 18)[0] != 40:
        raise BuildError('not an ARM ELF32')
    shoff, = E('<I', data, 32)
    shnum, shstrndx = E('<HH', data, 48)
    sh = [E('<10I', data, shoff + 40 * i) for i in range(shnum)]
    names = data[sh[shstrndx][4]:sh[shstrndx][4] + sh[shstrndx][5]]
    nm = lambda o: names[o:names.index(b'\0', o)].decode()
    sec = [(nm(x[0]),) + x for x in sh]
    load, out, base = [], bytearray(), {}
    for i, x in enumerate(sec):
        name, kind, flags, size, align = x[0], x[2], x[3], x[6], x[9] or 1
        if not flags & 2:                                  # SHF_ALLOC
            continue
        if flags & 1:
            raise BuildError(f'writable section {name}')
        if name == '.ARM.exidx' or name.startswith('.ARM.exidx'):
            continue
        if kind == 8:
            raise BuildError(f'NOBITS section {name}')
        if not (name == '.text' or name.startswith('.rodata')):
            raise BuildError(f'unexpected section {name}')
        if name == '.text' and base:
            raise BuildError('.text must come first')
        out.extend(bytes(-len(out) % max(align, 4)))
        base[i] = len(out)
        out.extend(data[x[5]:x[5] + size])
        load.append(name)
    if not base or sec[min(base)][0] != '.text':
        raise BuildError('no .text')
    symtab = [i for i, x in enumerate(sec) if x[2] == 2]
    if len(symtab) != 1:
        raise BuildError('one symbol table expected')
    st = sec[symtab[0]]
    strs = data[sec[st[7]][5]:sec[st[7]][5] + sec[st[7]][6]]
    syms = []
    for k in range(st[6] // 16):
        n_, val, _sz, info, _o, shndx = E('<IIIBBH', data, st[5] + 16 * k)
        syms.append((strs[n_:strs.index(b'\0', n_)].decode(), val, info, shndx))
    funcs = {}
    for n_, val, info, shndx in syms:
        if info & 0xF == 2 and shndx in base:              # STT_FUNC
            funcs[n_] = base[shndx] + val
    for x in sec:
        if x[2] != 9:                                      # SHT_REL
            continue
        target = x[8]
        tname = sec[target][0]
        if tname.startswith('.ARM.exidx'):
            continue
        if target not in base:
            raise BuildError(f'relocations for {tname}')
        if tname != '.text':
            raise BuildError(f'a data relocation in {tname} (a pointer in read-only data)')
        for k in range(x[6] // 8):
            off, info = E('<II', data, x[5] + 8 * k)
            typ, si = info & 0xFF, info >> 8
            sname, sval, sinfo, shndx = syms[si]
            if shndx not in base:
                raise BuildError(f'undefined or unloaded symbol {sname!r}')
            S = base[shndx] + sval
            P = base[target] + off
            hw1, hw2 = E('<HH', out, P)
            if typ in (R_THM_CALL, R_THM_JUMP24):
                A = _thm_branch_get(hw1, hw2)
                T = S & ~1 if sinfo & 0xF == 2 else S
                if typ == R_THM_CALL and not (S & 1) and sinfo & 0xF == 2:
                    raise BuildError(f'call to an ARM function {sname}')
                hw1, hw2 = _thm_branch_set(hw1, hw2, (T & ~1) + A - P)
                if typ == R_THM_CALL:
                    hw2 |= 0x1000                         # BL
            elif typ in (R_THM_MOVW_PREL_NC, R_THM_MOVT_PREL):
                A = _thm_imm16(hw1, hw2)
                A = A - 0x10000 if A & 0x8000 else A
                v = (S + A - P) & 0xFFFFFFFF
                hw1, hw2 = _thm_set_imm16(hw1, hw2, v & 0xFFFF if typ == R_THM_MOVW_PREL_NC else v >> 16)
            else:
                raise BuildError(f'relocation type {typ} for {sname!r}')
            struct.pack_into('<HH', out, P, hw1, hw2)
    return TextImage(bytes(out), funcs, load)


def compile_text(src, extra=(), reserve=STATE_RESERVE):
    """slqs.c (+ the core) -> TextImage: .text and the read-only data, linked flat"""
    clang = shutil.which('clang') or 'clang'
    flags = [*B.CFLAGS, *B.V3.cdefs(), *extra, f'-DSL_STATE_RESERVE={reserve}', '-I', str(CORE), '-I', str(HERE.parent / 'apply'), '-I', str(HERE.parent / 'menu'), '-I', str(QSC), '-I', str(LDR),
             '-I', str(B.FPSUP_UI), '-fno-unwind-tables', '-fno-asynchronous-unwind-tables']
    with tempfile.TemporaryDirectory(prefix='slqs-') as t:
        obj = pathlib.Path(t) / 'slqs.o'
        r = subprocess.run([clang, *flags, '-c', str(src), '-o', str(obj)], capture_output=True, text=True)
        if r.returncode:
            hint = ('\n(a Thumb movw/movt pair resolved inside .text spans more than +-32 KiB: keep the function that '
                    'takes the address near its target, e.g. noinline, as slqs.c qr_show)'
                    if 'Relocation Not In Range' in r.stderr else '')
            raise BuildError('compile failed:\n' + r.stderr + hint)
        img = link_flat(obj.read_bytes())
    if not img.functions.get('sup_entry', 0) & 1:
        raise BuildError('sup_entry missing or not Thumb')
    return img


def settings_record(source):
    """Validate a complete saved BIN and return its unchanged settings record.

    This only checks the file/record envelope and FNV integrity. The compiled
    client's record loader remains responsible for field semantics. A blank
    default record is deliberately refused when migration is requested.
    """
    path = pathlib.Path(source).resolve()
    data = path.read_bytes()
    hdr = B.SL4_HEADER_LEN
    if len(data) < hdr + 4 * CFG_WORDS:
        raise BuildError('settings source is too short for header/config')
    h = struct.unpack_from('<12I', data)
    magic, hlen, flen, block, entry, sid = h[:6]
    if magic != 0x34425346 or hlen != hdr or flen != len(data):
        raise BuildError('settings source has an invalid v4 file header/length')
    if sid != int.from_bytes(SUP_ID.encode('ascii'), 'little'):
        raise BuildError('settings source sup_id does not match ' + SUP_ID)
    if block < flen or not hdr <= (entry & ~1) < flen:
        raise BuildError('settings source has an invalid block/entry range')
    cfg_magic, cfg_version, state, dma, off = struct.unpack_from('<5I', data, hdr)
    if cfg_magic != CFG_MAGIC or cfg_version != SETTINGS_CFG_VERSION:
        raise BuildError('settings source config magic/version is unsupported')
    if state < flen or dma < state or h[9] != dma or dma + h[10] > block:
        raise BuildError('settings source has an invalid state/DMA range')
    if off & 3 or off < hdr + 4 * CFG_WORDS or off + 8 > flen:
        raise BuildError('settings source record range is invalid')
    head = struct.unpack_from('<2I', data, off)
    if head not in ((SETTINGS_REC_MAGIC, SETTINGS_REC_VERSION), (SETTINGS_REC_MAGIC, 2)):
        raise BuildError('settings source record magic/version is unsupported or blank')
    n_words = REC_WORDS if head[1] == SETTINGS_REC_VERSION else REC2_WORDS
    size = 4 * n_words
    if off + size > flen:
        raise BuildError('settings source record range is invalid')
    record = data[off:off + size]
    words = struct.unpack(f'<{n_words}I', record)
    checksum = 2166136261
    for byte in record[:-4]:
        checksum = ((checksum ^ byte) * 16777619) & 0xFFFFFFFF
    if checksum != words[-1]:
        raise BuildError('settings source record FNV checksum mismatch')
    manifest = dict(source_file=str(path), source_bytes=len(data),
                    source_sha256=hashlib.sha256(data).hexdigest(), source_sup_id=SUP_ID,
                    source_file_version=h[6], source_cfg_version=cfg_version,
                    source_rec_off=off, record_bytes=size, record_words=n_words,
                    record_magic=f'{words[0]:08x}', record_version=words[1],
                    record_fnv1a32=f'{checksum:08x}',
                    record_sha256=hashlib.sha256(record).hexdigest())
    # a v2 record goes in as it is (the client loads v2: DESQUEEZE OFF), in the v3-sized area
    return record + bytes(4 * REC_WORDS - size), manifest


REC_DELAY_DEFINE = '-DAP_REC_DELAY_TEST=1'     # 0.0.2test: the REC-start delay TEST build (apply/ap.c H_RECDLY)
REC_DELAY_RESERVE = 0x800                      # struct ap_rd (800 B) + the hook's veneer and pointer in struct ap
EMU_NO_LV_DEFINE = '-DAP_EMU_NO_LV=1'      # 2026-11-30: EmuFP UI tests in CinemaDNG (apply/ap.c ap_lv_stop/start)
PURPLE_DEFINE = '-DAP_PURPLE_TEST=1'           # 0.0.3test: + the first-frame toggles (apply/ap.c PT_*; struct ap_rd ver 2)
PURPLE_RESERVE = 0xC00                         # struct ap_rd ver 2: 64 + 16 x 64 B
PURPLE_FIELDS = ['seq', 'ms', 't0', 't1', 't2', 'rc', 'line0', 'line2', 'arm_us', 'arm_line', 'ff', 'pad',
                 'bits', 'sw', 'sw_dt', 'cur']
BLK_SNAP_DEFINE = '-DAP_BLK_SNAP_TEST=1'       # 2026-11-16: the BlackLevel loop snapshot TEST build (apply/ap.c ap_bs_snap)
BLK_SNAP_RESERVE = 0x1900                      # struct ap_bs: 32 + 32 x 48 x 4 B = 6176, 8-aligned slack
BLK_SNAP_FIELDS = (['seq', 'hook', 'site_r0', 'bits_fw', 'bits_out', 'pick_bits', 'rec14', 'cur_mode']
                   + [f'ob_a{i}' for i in range(4)] + [f'ob_b{i}' for i in range(4)] + ['ped_reg0', 'ped_reg1']
                   + ['ped_target', 'ped_cur', 'avg_locked', 'avg_at_lock', 'ped_prev', 'init_count']
                   + [f'flag{i}' for i in range(4)] + [f'black{i}' for i in range(10)] + ['black_idx', 'sensor_gain']
                   + ['crct_gain', 'tg_frame', 'tg_line'] + [f'pad{i}' for i in range(5)])
BLK_SNAP_ADDRS = ([None] * 7 + ['0xC343B590'] + ['0x300F0250', '0x300F0270', '0x300F0290', '0x300F02B0']
                  + ['0x300F02C0', '0x300F02C4', '0x300F02C8', '0x300F02CC', '0x300F0318', '0x300F031C']
                  + ['0xC2F1E1E4', '0xC2F1E1E8', '0xC343A6F8', '0xC343A6D0', '0xC343A6C8', '0xC343A6D4']
                  + ['0xC343A974', '0xC343A978', '0xC343A97C', '0xC343A980']
                  + [f'0x{0xC343A84C + 4 * i:08X}' for i in range(10)] + ['0xC343A8C4', '0xC343B5AC']
                  + ['0x300F0310', '0x30100588', '0x30100590'] + [None] * 5)
assert len(BLK_SNAP_FIELDS) == len(BLK_SNAP_ADDRS) == 48


def build(src=None, *, settings_from=None, rec_delay=False, purple=False, blk_snap=False, emu_no_lv=False):
    record, settings = settings_record(settings_from) if settings_from is not None else (bytes(4 * REC_WORDS), None)
    src = src or os.environ.get('SLQS_SRC') or SOURCE
    rec_delay = rec_delay or purple
    if blk_snap and rec_delay:
        raise BuildError('--blk-snap-test does not combine with the REC-delay / purple TEST builds')
    reserve = STATE_RESERVE + (PURPLE_RESERVE if purple else REC_DELAY_RESERVE if rec_delay else 0)
    reserve += BLK_SNAP_RESERVE if blk_snap else 0
    text = compile_text(pathlib.Path(src), ([REC_DELAY_DEFINE] if rec_delay else []) + ([PURPLE_DEFINE] if purple else [])
                        + ([BLK_SNAP_DEFINE] if blk_snap else []) + ([EMU_NO_LV_DEFINE] if emu_no_lv else []), reserve)
    hdr = B.SL4_HEADER_LEN
    lead = 4 * CFG_WORDS
    lead += -(hdr + lead) % 8                  # the code (and its folded data) 8-aligned in the block
    body = bytearray(lead) + text.code
    entry = hdr + lead + text.functions['sup_entry']

    def place(data, align=4):
        body.extend(bytes(-(hdr + len(body)) % align))
        at = hdr + len(body)
        body.extend(data)
        return at
    rec_off = place(record)
    probe = B.make_sup(bytes(body), entry, SUP_ID, min_svc=6, flags=B.SL_F_CACHED_OK, name=NAME)
    file_len = len(probe)
    state_off = (file_len + 63) & ~63
    dma_off = (state_off + reserve + 63) & ~63
    block = dma_off + DMA_BYTES
    words = [CFG_MAGIC, 2, state_off, dma_off, rec_off]
    body[0:4 * CFG_WORDS] = struct.pack(f'<{CFG_WORDS}I', *words)
    blob = B.make_sup(bytes(body), entry, SUP_ID, min_svc=6, flags=B.SL_F_CACHED_OK, name=NAME,
                      block_size=block, dma=(dma_off, DMA_BYTES), version=HEADER_VERSION)
    if len(blob) != file_len:
        raise BuildError('layout moved')
    info = dict(file=file_name(), bytes=len(blob), sha256=hashlib.sha256(blob).hexdigest(), sup_id=SUP_ID,
                entry=entry, code=len(text.code), code_off=hdr + lead, state_off=state_off, dma_off=dma_off,
                block_size=block, rec_off=rec_off, functions=text.functions)
    if settings is not None:
        info['settings_from'] = settings
    if rec_delay:                              # struct ap_rd is struct st's first member: block + state_off
        info['rec_delay'] = dict(test_build=True, define=REC_DELAY_DEFINE, site='0xC0379180', sq_test_op=49,
                                 base_off=state_off, ms_off=state_off + 4, n_off=state_off + 12,
                                 ring_off=state_off + 32, rec_words=12, nmax=16, max_ms=200,
                                 rec_fields=['seq', 'ms', 't0', 't1', 't2', 'rc', 'line0', 'line2', 'arm_us',
                                             'arm_line', 'ff', 'pad'])
    if purple:                                 # struct ap_rd ver 2: 16 header words, 16-word records
        info['rec_delay'].update(ring_off=state_off + 64, rec_words=16, rec_fields=PURPLE_FIELDS)
        info['purple'] = dict(test_build=True, define=PURPLE_DEFINE, ver=2, bits_off=state_off + 32,
                              smode_off=state_off + 36, live_off=state_off + 40, refused_off=state_off + 44,
                              commits_off=state_off + 48, sw_total_off=state_off + 52,
                              bits={'TWIN': 1, 'NOWIN': 2, 'ROWS': 4, 'RWZM': 8, 'SBSTOCK': 16},
                              smodes=[7, 101, 123, 151], recommit='sq_test 30 1, then sq_test 30 0')
    if blk_snap:                               # struct ap_bs is struct st's LAST member: its address comes from sq_test 50
        info['blk_snap'] = dict(test_build=True, define=BLK_SNAP_DEFINE, sites=['0xC02CA1C0', '0xC02CA21C'],
                                sq_test_op=50, magic='0x504E5342', ver=1, header_words=8, n_word=4,
                                rec_words=48, nmax=32, ring_off_in_struct=32, struct_bytes=32 + 32 * 48 * 4,
                                rec_fields=BLK_SNAP_FIELDS, rec_addrs=BLK_SNAP_ADDRS)
    return blob, info


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--out', required=True)
    ap.add_argument('--settings-from', type=pathlib.Path, help='validated complete saved BIN; copy its settings record')
    ap.add_argument('--emu-no-lv', action='store_true',
                    help='EMULATOR TEST build: commits leave the live view alone (EmuFP F4); --out must name an *emu* directory')
    ap.add_argument('--purple-test', action='store_true',
                    help='TEST build: --rec-delay-test + the first-frame toggles (--out must name a purple directory)')
    ap.add_argument('--blk-snap-test', action='store_true',
                    help='TEST build: the BlackLevel loop snapshot ring (--out must name a blk-snap directory)')
    ap.add_argument('--rec-delay-test', action='store_true',
                    help='TEST build: the REC-start delay hook (same file name: --out must name a rec-delay directory)')
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    if a.purple_test and 'purple' not in out.resolve().name:
        raise BuildError('--purple-test writes the product file name: --out must be a directory named *purple*')
    if a.rec_delay_test and 'rec-delay' not in out.resolve().name:
        raise BuildError('--rec-delay-test writes the product file name: --out must be a directory named *rec-delay*')
    if a.blk_snap_test and 'blk-snap' not in out.resolve().name:
        raise BuildError('--blk-snap-test writes the product file name: --out must be a directory named *blk-snap*')
    if a.emu_no_lv and 'emu' not in out.resolve().name:
        raise BuildError('--emu-no-lv writes the product file name: --out must be a directory named *emu*')
    if a.settings_from is not None and (out / 'fpSup' / file_name()).resolve() == a.settings_from.resolve():
        raise BuildError('output would overwrite the settings source')
    (out / 'fpSup').mkdir(parents=True, exist_ok=True)
    blob, info = build(settings_from=a.settings_from, rec_delay=a.rec_delay_test, purple=a.purple_test,
                       blk_snap=a.blk_snap_test, emu_no_lv=a.emu_no_lv)
    (out / 'fpSup' / file_name()).write_bytes(blob)
    fns = info.pop('functions')
    info['sq_test_off'] = info['code_off'] + fns['sq_test']        # v0.5.0test: block + this (Thumb) = sq_test
    (out / f'build-{VERSION}.json').write_text(json.dumps(info, indent=1) + '\n')
    print(f'{file_name()}  {len(blob)} B  {info["sha256"][:16]}')


if __name__ == '__main__':
    main()
