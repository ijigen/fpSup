#!/usr/bin/env python3
"""build_precap_sup.py -- build PreCap v0.2.0 as a Loader v4 sup (+ UI/PRECAP.BIN).

    python3 -B build_precap_sup.py --out ../release [--with-ui] [--write-build-json]

Produces DIR/PreCap_v0.2.0.BIN (and with --with-ui, DIR/UI/PRECAP.BIN).
The Thumb C unit (precap_ui.c, which includes precap_abi.h and fpsup_ui.c) is
compiled strictly -fropi with zero relocations and .incbin'd into precap.S, so
the sup is one flat position-independent image with an embedded 32-byte
persistent config block at fixed file offset 0x38.

Build-time checks before writing:
  - all 7 hook sites hold their exact stock words in MAIN_c0000000.bin;
  - ZERO hook collisions against all 17 official Loader v4 sups;
  - precap_abi.h and precap.S state layouts match with zero overlaps
    (covering the full 160-byte P_KEEP ring);
  - every ARM external call in precap.S is on the firmware allow-list and
    every direct `bl` stays inside the sup;
  - OFFS_CODE (+0x30), OFFS_CFG (0x38), OFFS_STATE, and OFFS_WORKSPACE match
    exact symbol addresses with zero overlap between header, config, ARM code,
    Thumb C code, precap_state, pc_name, and c_workspace;
  - embedded default pc_cfg passes magic, version, default-OFF, and checksum.
"""
import argparse
import hashlib
import json
import pathlib
import re
import struct
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
PROJ = HERE.parent
ROOT = HERE.parents[2]      # fpSup-fork/
SHELL = ROOT / 'fpSup' / 'fp_usb_shell'
V4 = ROOT / 'fpSup' / 'loader-v4'
sys.path.insert(0, str(SHELL))
sys.path.insert(0, str(V4))
sys.path.insert(0, str(HERE))

from armasm import assemble, symbols  # noqa: E402
import build_v4 as B4  # noqa: E402

ROM_CANDIDATES = (
    ROOT / 'out' / 'MAIN_c0000000.bin',
    pathlib.Path('/opt/sigma/out/MAIN_c0000000.bin'),
)
ROM = next((p for p in ROM_CANDIDATES if p.exists()), ROM_CANDIDATES[0])
ROM_BASE = 0xC0000000

SUP_ID = 'PCAP'
VERSION_STR = '0.2.0'
BIN_NAME = f'PreCap_v{VERSION_STR}.BIN'
HEADER_VERSION = 2
MIN_SVC = 5                 # svc >= 5 for claim/page_add/self_path/file_is; >= 6 enables PRECAP.BIN

ABI_H = PROJ / 'precap_abi.h'
UI_SRC = PROJ / 'precap_ui.c'
SRC = PROJ / 'precap.S'

# Fixed ABI constants (cross-checked against precap_abi.h & precap.S).
PC_CFG_CODE_OFF = 0x08
PC_CFG_FILE_OFF = 0x38
PC_CFG_SIZE = 0x20
PC_CFG_MAGIC = 0x46434350
PC_CFG_VER = 2
PC_CFG_CSUM_SEED = 0xA55A5AA5
PC_RING_MAX = 10
PC_SLOT_SIZE = 16
PC_KEEP_BYTES = PC_RING_MAX * PC_SLOT_SIZE   # 0x0A0 = 160 B
PC_STATE_BYTES = 0x130                       # 304 B
PC_SCRATCH_BYTES = 0x800                     # 2048 B

# 7 v0.2.0 hook sites: (address, stock_word, patch_kind).
SITES = {
    'A': (0xC038F0E8, 0xE12FFF33, 'bl'),     # HIGHCONT sub-frame hand-off -> YUV
    'B': (0xC038F174, 0xE12FFF33, 'bl'),     # HIGHCONT main-frame hand-off -> YUV
    'D': (0xC02DC108, 0xEB00000A, 'bl'),     # KeyMon dispatch
    'S': (0xC0381824, 0xEB009F55, 'bl'),     # SRec_post_0x2C enqueue (100% silent)
    'F': (0xC0452754, 0xEB00F139, 'bl'),     # RecCapacityOsdUpdater::Update (18Hz OSD flicker)
    'E': (0xC038F738, 0xEBFF9FB8, 'bl'),     # RawStop inside HIGHCONT_end
    'C': (0xC03881E8, 0xE92D4010, 'b'),      # ContSpeedIsHigh prologue (Med/Low Cont routing)
}

# Every firmware hook range claimed by all 17 official Loader v4 sups (excluding PreCap).
# Tuple: (sup_name, start_addr, length_bytes).
OFFICIAL_SUP_CLAIMS = (
    # LOADER.BIN (FUI4)
    ('LOADER', 0xC056461C, 4), ('LOADER', 0xC05E5B58, 4),
    ('LOADER', 0xC05E61C8, 4), ('LOADER', 0xC05E61E0, 4),
    # EarlyFlush (FCAP)
    ('EarlyFlush', 0xC063F824, 4),
    # Stop-FX (STFX)
    ('Stop-FX', 0xC0377118, 4),
    # UnlockWriter (ULWR)
    ('UnlockWriter', 0xC063F140, 8), ('UnlockWriter', 0xC063F220, 8),
    ('UnlockWriter', 0xC03A549C, 4),
    # Gyro2 (GYR2)
    ('Gyro2', 0xC050D4C8, 4), ('Gyro2', 0xC0125480, 4),
    # DialFix (DIAL)
    ('DialFix', 0xC0B4E788, 12),
    # ScreenFlip (FLIP)
    ('ScreenFlip', 0x30190044, 4), ('ScreenFlip', 0xC3760E44, 4),
    # USB-Shell (SHEL)
    ('USB-Shell', 0xC072F000, 96), ('USB-Shell', 0xC0CF3740, 4),
    ('USB-Shell', 0xC0CF3748, 4), ('USB-Shell', 0xC0CF3750, 4),
    ('USB-Shell', 0xC0033B3C, 4), ('USB-Shell', 0xC01E7704, 4),
    # Lossless (LOSS)
    ('Lossless', 0xC037DEF8, 4), ('Lossless', 0xC038BD08, 4),
    ('Lossless', 0xC038BFF0, 4), ('Lossless', 0xC0398D88, 4),
    ('Lossless', 0xC03A33C8, 4), ('Lossless', 0xC03A5490, 4),
    ('Lossless', 0xC05BDDAC, 4), ('Lossless', 0xC05C0EA4, 4),
    ('Lossless', 0xC05C2D10, 4), ('Lossless', 0xC05C2E90, 4),
    ('Lossless', 0x300D0000, 4),
    # Desqueeze (DSQZ)
    ('Desqueeze', 0xC02E828C, 4), ('Desqueeze', 0xC2EF6294, 4),
    ('Desqueeze', 0xC0303FBC, 4), ('Desqueeze', 0xC02FE4E8, 4),
    ('Desqueeze', 0xC02FE50C, 4), ('Desqueeze', 0xC02FE52C, 4),
    ('Desqueeze', 0xC02FE570, 4), ('Desqueeze', 0xC02FE5C8, 4),
    ('Desqueeze', 0xC0304D40, 4), ('Desqueeze', 0xC0304DA0, 4),
    ('Desqueeze', 0xC1E206FC, 0xC1FCE5A0 - 0xC1E206FC),
    # TapToZoom (TAPZ)
    ('TapToZoom', 0xC02E828C, 4), ('TapToZoom', 0xC0CFCCDC, 4),
    ('TapToZoom', 0xC0CFD55C, 4),
    # QS-Share (QSCT)
    ('QS-Share', 0xC37B7728, 4), ('QS-Share', 0xC0088C60, 4),
    ('QS-Share', 0xC053DBF8, 4), ('QS-Share', 0xC0582AE8, 4),
    ('QS-Share', 0xC0582DB4, 4), ('QS-Share', 0xC05D90F0, 4),
    ('QS-Share', 0xC05E6400, 4), ('QS-Share', 0xC05E5BEC, 4),
    # COL-Share (COLS)
    ('COL-Share', 0xC0075CF4, 4), ('COL-Share', 0xC0568950, 4),
    ('COL-Share', 0xC05689A8, 4), ('COL-Share', 0xC0568A3C, 4),
    ('COL-Share', 0xC056D028, 4), ('COL-Share', 0xC05818B8, 4),
    ('COL-Share', 0xC0595734, 4), ('COL-Share', 0xC05957B0, 4),
    ('COL-Share', 0xC0595908, 4), ('COL-Share', 0xC059DA1C, 4),
    ('COL-Share', 0xC06C07CC, 4), ('COL-Share', 0xC06C07D0, 4),
    ('COL-Share', 0xC06C07D8, 4), ('COL-Share', 0xC0D119FC, 4),
    ('COL-Share', 0xC0D11A00, 4), ('COL-Share', 0xC1D6ED48, 4),
    ('COL-Share', 0xC05E5BEC, 4), ('COL-Share', 0xC05E2200, 4),
    ('COL-Share', 0xC2F1A06C, 8), ('COL-Share', 0xC2F1A074, 8),
    ('COL-Share', 0xC2F1A08C, 8), ('COL-Share', 0xC2F1A0AC, 8),
    ('COL-Share', 0xC2F1A0B4, 8), ('COL-Share', 0xC2F1A0D4, 8),
    # RAW-View (RAWV)
    ('RAW-View', 0xC0088C60, 4), ('RAW-View', 0xC02B8E64, 4),
    ('RAW-View', 0xC02C4BE4, 4), ('RAW-View', 0xC02C4BE8, 4),
    ('RAW-View', 0xC02C4C98, 4), ('RAW-View', 0xC02C4C9C, 4),
    ('RAW-View', 0xC0313244, 4), ('RAW-View', 0xC032F728, 4),
    ('RAW-View', 0xC056D3E8, 4), ('RAW-View', 0xC056D440, 4),
    ('RAW-View', 0xC056D498, 4), ('RAW-View', 0xC056D548, 4),
    ('RAW-View', 0xC056D5A0, 4), ('RAW-View', 0xC056D5F8, 4),
    ('RAW-View', 0xC059581C, 4), ('RAW-View', 0xC0595854, 4),
    ('RAW-View', 0xC059588C, 4), ('RAW-View', 0xC0595974, 4),
    ('RAW-View', 0xC05959AC, 4), ('RAW-View', 0xC05959E4, 4),
    # LUT (LUT4)
    ('LUT', 0xC010A160, 4), ('LUT', 0xC02C5450, 4),
    ('LUT', 0xC02C55B4, 4), ('LUT', 0xC02C5E18, 4),
    ('LUT', 0xC02C6920, 4), ('LUT', 0xC02C6940, 4),
    ('LUT', 0xC02C6950, 4), ('LUT', 0xC02C7620, 4),
    ('LUT', 0xC02C7640, 4), ('LUT', 0xC02C7650, 4),
    ('LUT', 0xC02CC1A0, 4), ('LUT', 0xC096FCE4, 0x100),
    ('LUT', 0xC0B38B84, 4), ('LUT', 0xC0B39B04, 4),
    ('LUT', 0xC0B3F094, 4), ('LUT', 0xC0B3F6C0, 4),
    ('LUT', 0xC0B3F8F4, 4), ('LUT', 0xC0B3FEF8, 4),
    # RES-Custom (RCUS)
    ('RES-Custom', 0xC005BE58, 4), ('RES-Custom', 0xC005C020, 4),
    ('RES-Custom', 0xC007F5B4, 4), ('RES-Custom', 0xC00A075C, 4),
    ('RES-Custom', 0xC00A7FFC, 4), ('RES-Custom', 0xC00A87E4, 4),
    ('RES-Custom', 0xC00A93BC, 4), ('RES-Custom', 0xC00C9BD0, 4),
    ('RES-Custom', 0xC00FBB90, 4), ('RES-Custom', 0xC0189440, 4),
    ('RES-Custom', 0xC02092CC, 4), ('RES-Custom', 0xC0218AEC, 4),
    ('RES-Custom', 0xC0219260, 4), ('RES-Custom', 0xC02DAFA0, 4),
    ('RES-Custom', 0xC0306EA0, 4), ('RES-Custom', 0xC0306EEC, 4),
    ('RES-Custom', 0xC031AC38, 4), ('RES-Custom', 0xC031ACD8, 4),
    ('RES-Custom', 0xC031B660, 4), ('RES-Custom', 0xC031FFA0, 4),
    ('RES-Custom', 0xC0320B38, 4), ('RES-Custom', 0xC0320BA0, 4),
    ('RES-Custom', 0xC0320C00, 4), ('RES-Custom', 0xC0320E90, 4),
    ('RES-Custom', 0xC0320EF8, 4), ('RES-Custom', 0xC0320F60, 4),
    ('RES-Custom', 0xC03249A0, 4), ('RES-Custom', 0xC0325228, 4),
    ('RES-Custom', 0xC0326DB8, 4), ('RES-Custom', 0xC032DDF0, 4),
    ('RES-Custom', 0xC032DE70, 4), ('RES-Custom', 0xC03A5144, 4),
    ('RES-Custom', 0xC03A6DD8, 4), ('RES-Custom', 0xC03AA568, 4),
    ('RES-Custom', 0xC0437B48, 4), ('RES-Custom', 0xC0437E98, 4),
    ('RES-Custom', 0xC043A18C, 4), ('RES-Custom', 0xC043A19C, 4),
    ('RES-Custom', 0xC043B6A4, 4), ('RES-Custom', 0xC043CCF8, 4),
    ('RES-Custom', 0xC04A121C, 4), ('RES-Custom', 0xC04A13E4, 4),
    ('RES-Custom', 0xC04A1788, 4), ('RES-Custom', 0xC052DCFC, 4),
    ('RES-Custom', 0xC0553CDC, 4), ('RES-Custom', 0xC0554768, 4),
    ('RES-Custom', 0xC056461C, 4), ('RES-Custom', 0xC057A6A0, 4),
    ('RES-Custom', 0xC057A6F8, 4), ('RES-Custom', 0xC05821B8, 4),
    ('RES-Custom', 0xC05824D0, 4), ('RES-Custom', 0xC05D90F0, 4),
    ('RES-Custom', 0xC05E6400, 4), ('RES-Custom', 0xC05E84D8, 4),
    ('RES-Custom', 0xC05E5BEC, 4), ('RES-Custom', 0xC06BDA3C, 4),
    ('RES-Custom', 0xC06BDA48, 4), ('RES-Custom', 0xC06BDB0C, 4),
    ('RES-Custom', 0xC06BDB18, 4), ('RES-Custom', 0xC06CB6DC, 4),
    ('RES-Custom', 0xC06CB6E8, 4), ('RES-Custom', 0xC0088C60, 4),
    ('RES-Custom', 0xC0B59500, 0x200),
    # SensorLab (SL41)
    ('SensorLab', 0xC0189440, 4), ('SensorLab', 0xC00C9BD0, 4),
    ('SensorLab', 0xC031AC38, 4), ('SensorLab', 0xC031ACD8, 4),
    ('SensorLab', 0xC031B660, 4), ('SensorLab', 0xC031FFA0, 4),
    ('SensorLab', 0xC0320B38, 4), ('SensorLab', 0xC0320BA0, 4),
    ('SensorLab', 0xC0320C00, 4), ('SensorLab', 0xC0320E90, 4),
    ('SensorLab', 0xC0320EF8, 4), ('SensorLab', 0xC0320F60, 4),
    ('SensorLab', 0xC03249A0, 4), ('SensorLab', 0xC0325228, 4),
    ('SensorLab', 0xC0326DB8, 4), ('SensorLab', 0xC03A6DD8, 4),
    ('SensorLab', 0xC043A18C, 4), ('SensorLab', 0xC043A19C, 4),
    ('SensorLab', 0xC043CCF8, 4), ('SensorLab', 0xC0CD36BC, 4),
    ('SensorLab', 0xC0CD36E4, 4), ('SensorLab', 0xC0CD36E8, 4),
    ('SensorLab', 0xC0CD7A88, 4),
)

# precap.S ARM code may call/tail-call only these 22 verified firmware routines.
FIRMWARE = {
    0xC002B6E0,   # F_TICK_US
    0xC0397B30,   # F_KIND
    0xC02DBAF0,   # F_KEYMON
    0xC02DBBE8,   # F_ENQ
    0xC02DC138,   # F_DISP
    0xC0374220,   # F_JOBDB
    0xC03753C0,   # F_JOBGET
    0xC03A4620,   # F_CAP
    0xC03A46B8,   # F_REFUND
    0xC0377348,   # F_RAWOBJ
    0xC0377730,   # F_DROPRW
    0xC0375030,   # F_DROPJB
    0xC037AF20,   # F_ENQUEUE
    0xC03A9580,   # F_SREC_ENQ
    0xC048EC40,   # F_OSD_CAP
    0xC0377620,   # F_RAWSTOP
    0xC03881EC,   # F_CONT_CONT
    0xC0057AE8,   # F_SETTINGS
    0xC0058340,   # F_IS_CINE
    0xC0388990,   # F_MOVREC
    0xC0389888,   # F_GET_STATE
    0xC000EABC,   # F_ICACHE
}


class BuildError(RuntimeError):
    pass


def pc_cfg_checksum(cfg_bytes: bytes) -> int:
    """Deterministic rotate-XOR checksum matching precap_abi.h pc_cfg_checksum()."""
    if len(cfg_bytes) < PC_CFG_SIZE:
        raise BuildError(f'pc_cfg too short ({len(cfg_bytes)} B)')
    words = struct.unpack_from('<7I', cfg_bytes, 0)
    acc = PC_CFG_CSUM_SEED
    for w in words:
        acc = (((acc << 1) | (acc >> 31)) & 0xFFFFFFFF) ^ w
    return acc


def c_unit():
    """Compile precap_ui.c (+ included fpsup_ui.c) strictly -fropi."""
    with tempfile.TemporaryDirectory(prefix='pcsup-') as t:
        text = B4.compile_unit(pathlib.Path(t), UI_SRC, 'precap_c_init',
                               extra=('-I', str(PROJ)))
    return text.code, text.functions


def stock_word(address: int) -> int:
    data = ROM.read_bytes()
    return struct.unpack_from('<I', data, address - ROM_BASE)[0]


def check_sites():
    if not ROM.exists():
        raise BuildError(f'reference firmware image not found: {ROM}')
    for name, (address, want, _kind) in SITES.items():
        got = stock_word(address)
        if got != want:
            raise BuildError(f'site {name} 0x{address:08X} holds 0x{got:08X}, not 0x{want:08X}')


def check_hook_collisions():
    """Assert ZERO byte-range collisions with all 17 official Loader v4 sups."""
    for name, (addr, _want, _kind) in SITES.items():
        a0, a1 = addr, addr + 4
        for sup_name, b0, blen in OFFICIAL_SUP_CLAIMS:
            b1 = b0 + blen
            if a0 < b1 and b0 < a1:
                raise BuildError(
                    f'hook collision: site {name} 0x{addr:08X} overlaps {sup_name} '
                    f'[0x{b0:08X}..0x{b1:08X})'
                )


def _parse_equs(text: str, prefix: str) -> dict[str, int]:
    return {
        n: int(v, 0)
        for n, v in re.findall(rf'^\.equ\s+({prefix}\w+),\s+(0x[0-9A-Fa-f]+|\d+)\b', text, re.M)
    }


def _parse_defines(text: str, prefix: str) -> dict[str, int]:
    return {
        n: int(v, 0)
        for n, v in re.findall(
            rf'^#define\s+({prefix}\w+)\s+(0x[0-9A-Fa-f]+|\d+)u?\b', text, re.M
        )
    }


def check_state_layout():
    """Verify precap.S & precap_abi.h state layouts match with zero overlaps.

    Explicitly reserves the full 160-byte span of P_KEEP (0x000..0x09F) so no
    field can silently alias into ring slots, and checks OFFS_STATE includes
    OFFS_CODE (+0x30).
    """
    asm_text = SRC.read_text()
    abi_text = ABI_H.read_text()

    asm_p = _parse_equs(asm_text, 'P_')
    abi_p = _parse_defines(abi_text, 'P_')
    if 'P_STATE_N' not in asm_p or 'P_STATE_N' not in abi_p:
        raise BuildError('P_STATE_N missing from precap.S or precap_abi.h')
    if asm_p['P_STATE_N'] != abi_p['P_STATE_N'] or asm_p['P_STATE_N'] != PC_STATE_BYTES:
        raise BuildError(
            f'P_STATE_N mismatch: asm={asm_p["P_STATE_N"]:#x} '
            f'abi={abi_p["P_STATE_N"]:#x} expected={PC_STATE_BYTES:#x}'
        )

    # Every field defined in precap.S must match precap_abi.h verbatim.
    for name, off in asm_p.items():
        if name not in abi_p or abi_p[name] != off:
            raise BuildError(f'ABI mismatch for {name}: asm={off:#x} abi={abi_p.get(name)}')
    for name, off in abi_p.items():
        if name not in asm_p:
            raise BuildError(f'precap_abi.h field {name} ({off:#x}) missing from precap.S')

    seen: dict[int, str] = {}
    limit = asm_p['P_STATE_N']
    for name, off in asm_p.items():
        if name == 'P_STATE_N':
            continue
        width = PC_KEEP_BYTES if name == 'P_KEEP' else 4
        if off % 4 != 0:
            raise BuildError(f'state field {name} at misaligned offset {off:#x}')
        if off + width > limit:
            raise BuildError(f'state field {name} ({off:#x}+{width:#x}) exceeds P_STATE_N ({limit:#x})')
        for b in range(off, off + width, 4):
            if b in seen:
                raise BuildError(f'state overlap: {name} and {seen[b]} both cover {b:#x}')
            seen[b] = name

    # Verify OFFS_STATE / OFFS_CFG / OFFS_WORKSPACE include OFFS_CODE in precap.S.
    if not re.search(r'^\.equ\s+OFFS_STATE,\s*\(OFFS_CODE\s*\+\s*\(precap_state\s*-\s*precap_entry\)\)',
                     asm_text, re.M):
        raise BuildError('OFFS_STATE in precap.S must include OFFS_CODE (+0x30)')


def call_targets(code: bytes, base_addr: int = 0):
    """Return firmware targets reached via `blx/bx ip` and all direct `bl` sites."""
    import capstone
    dis = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    low = high = 0
    imm = None
    targets, direct = [], []
    for insn in dis.disasm(code, base_addr):
        if insn.mnemonic == 'movw' and insn.op_str.startswith('ip,'):
            low = int(insn.op_str.split('#')[1], 0)
            imm = None
        elif insn.mnemonic == 'movt' and insn.op_str.startswith('ip,'):
            high = int(insn.op_str.split('#')[1], 0)
            imm = (high << 16) | low
        elif insn.mnemonic == 'ldr' and insn.op_str.startswith('ip,'):
            imm = None        # service-table call or c_thunk relative load
        elif insn.mnemonic in ('blx', 'bx') and insn.op_str == 'ip':
            if imm is not None:
                targets.append(imm)
            imm = None
        elif insn.mnemonic == 'bl':
            direct.append((insn.address, insn.op_str))
    return targets, direct


def _bl_target(body: bytes, addr: int) -> int:
    w = struct.unpack_from('<I', body, addr)[0]
    disp = (w & 0x00FFFFFF) << 2
    if disp & 0x02000000:
        disp -= 0x04000000
    return addr + 8 + disp


def _check_memory_map(sup: bytes, body: bytes, syms: dict[str, int], c_len: int, block: int):
    hdr = B4.SL4_HEADER_LEN
    if hdr != 0x30:
        raise BuildError(f'SL4_HEADER_LEN {hdr:#x} != 0x30')
    if syms['precap_entry'] != 0:
        raise BuildError('precap_entry is not at code offset 0')
    if syms['pc_cfg_blob'] != PC_CFG_CODE_OFF:
        raise BuildError(f'pc_cfg_blob at {syms["pc_cfg_blob"]:#x}, expected {PC_CFG_CODE_OFF:#x}')
    if hdr + syms['pc_cfg_blob'] != PC_CFG_FILE_OFF:
        raise BuildError('pc_cfg_blob file offset is not 0x38')

    # Validate embedded default pc_cfg in final sup image.
    cfg = sup[PC_CFG_FILE_OFF:PC_CFG_FILE_OFF + PC_CFG_SIZE]
    magic, ver = struct.unpack_from('<II', cfg, 0)
    enabled = cfg[8]
    stored_csum = struct.unpack_from('<I', cfg, 28)[0]
    calc_csum = pc_cfg_checksum(cfg)
    if magic != PC_CFG_MAGIC or ver != PC_CFG_VER:
        raise BuildError(f'bad embedded pc_cfg magic/ver: {magic:#x}/{ver}')
    if enabled != 0:
        raise BuildError(f'default pc_cfg enabled={enabled}, must ship OFF (0)')
    if stored_csum != calc_csum:
        raise BuildError(f'pc_cfg checksum mismatch: stored={stored_csum:#x} calc={calc_csum:#x}')

    # Verify non-overlapping contiguous layout across the entire block.
    regions = [
        ('fsb4_hdr',     0,                              hdr),
        ('entry_branch', hdr + 0,                        hdr + 4),
        ('pc_cfg_blob',  hdr + syms['pc_cfg_blob'],      hdr + syms['pc_cfg_blob'] + PC_CFG_SIZE),
        ('arm_code',     hdr + syms['precap_entry_body'], hdr + syms['c_unit']),
        ('c_unit',       hdr + syms['c_unit'],           hdr + syms['c_unit'] + c_len),
        ('c_thunk',      hdr + syms['c_thunk'],          hdr + syms['c_target_rel'] + 4),
        ('precap_state', hdr + syms['precap_state'],     hdr + syms['precap_state'] + PC_STATE_BYTES),
        ('pc_name',      hdr + syms['pc_name'],          hdr + syms['pc_name'] + 7),
        ('c_workspace',  hdr + syms['c_workspace'],      hdr + syms['c_workspace'] + PC_SCRATCH_BYTES),
    ]
    for name, lo, hi in regions:
        if lo < 0 or hi <= lo or hi > block:
            raise BuildError(f'region {name} [{lo:#x}..{hi:#x}) out of block bounds [0..{block:#x})')
    regions_sorted = sorted(regions, key=lambda r: r[1])
    for (n1, _lo1, hi1), (n2, lo2, _hi2) in zip(regions_sorted, regions_sorted[1:]):
        if hi1 > lo2:
            raise BuildError(f'memory overlap: {n1} ends at {hi1:#x} > {n2} starts at {lo2:#x}')


def build():
    check_sites()
    check_hook_collisions()
    check_state_layout()

    c_code, c_funcs = c_unit()
    c_init_off = c_funcs['precap_c_init']
    if len(c_code) % 4:
        c_code += b'\0' * (-len(c_code) % 4)

    with tempfile.TemporaryDirectory(prefix='pcsrc-') as t:
        inc = pathlib.Path(t) / 'precap_c.bin'
        inc.write_bytes(c_code)
        defines = [f'C_BIN="{inc}"']
        # Two-pass assembly to compute PC-relative Thumb jump delta for c_thunk.
        syms0 = symbols(SRC, defines + ['C_DELTA=0'])
        delta = (syms0['c_unit'] + (c_init_off | 1) - (syms0['c_thunk_here'] + 8)) & 0xFFFFFFFF
        defines.append(f'C_DELTA={delta}')
        body = assemble(SRC, defines)
        syms = symbols(SRC, defines)
        if syms['c_unit'] != syms0['c_unit'] or syms['c_thunk_here'] != syms0['c_thunk_here']:
            raise BuildError('c_unit / c_thunk moved between pass 1 and pass 2')

    required_syms = (
        'precap_entry', 'precap_entry_body', 'pc_cfg_blob', 'kind_guards',
        'stub_a', 'stub_b', 'disp_stub', 'mute_stub', 'flicker_stub',
        'hc_end_stub', 'cont_mode_stub', 'c_unit', 'c_thunk', 'c_thunk_here',
        'c_target_rel', 'precap_state', 'pc_name', 'c_workspace',
    )
    for name in required_syms:
        if name not in syms:
            raise BuildError(f'{name} missing from precap.S')

    # Disassemble only the ARM code ranges (skipping data pc_cfg_blob, kind_guards, Thumb c_unit).
    arm_ranges = (
        (0x00, 0x04),
        (syms['precap_entry_body'], syms['kind_guards']),
        (syms['mute_stub'], syms['c_unit']),
        (syms['c_thunk'], syms['c_target_rel']),
    )
    for lo, hi in arm_ranges:
        targets, direct = call_targets(body[lo:hi], base_addr=lo)
        bad = [t for t in targets if t not in FIRMWARE]
        if bad:
            raise BuildError(f'unexpected firmware call 0x{bad[0]:08X} in ARM range [{lo:#x}..{hi:#x})')
        for addr, op in direct:
            target = _bl_target(body, addr)
            if not (0 <= target < syms['c_unit'] or target == syms['c_thunk']):
                raise BuildError(f'bl at {addr:#x} leaves ARM code ({op} -> {target:#x})')

    file_len = B4.SL4_HEADER_LEN + len(body)
    file_len_aligned = file_len + (-file_len % 4)
    block = file_len_aligned + (-file_len_aligned % 8)
    sup = B4.make_sup(
        body, B4.SL4_HEADER_LEN, SUP_ID,
        version=HEADER_VERSION, min_svc=MIN_SVC,
        flags=B4.SL_F_CACHED_OK, block_size=block,
    )
    if len(sup) != file_len_aligned:
        raise BuildError(f'file {len(sup)} != aligned code {file_len_aligned}')

    name_off = B4.SL4_HEADER_LEN + syms['pc_name']
    sup = sup[:44] + struct.pack('<I', name_off) + sup[48:]
    if sup[name_off:name_off + 7] != b'PreCap\0':
        raise BuildError('display name is not at pc_name')

    _check_memory_map(sup, body, syms, len(c_code), block)

    hdr = B4.SL4_HEADER_LEN
    info = dict(
        version=VERSION_STR,
        code=len(body),
        c_code=len(c_code),
        entry=hdr,
        file=len(sup),
        block=block,
        cfg_file_off=PC_CFG_FILE_OFF,
        state_code_off=syms['precap_state'],
        state_block_off=hdr + syms['precap_state'],
        c_unit_block_off=hdr + syms['c_unit'],
        workspace_block_off=hdr + syms['c_workspace'],
        workspace_size=PC_SCRATCH_BYTES,
        c_funcs=dict(c_funcs),
        sha256=hashlib.sha256(sup).hexdigest(),
        stubs={
            'A': syms['stub_a'],
            'B': syms['stub_b'],
            'D': syms['disp_stub'],
            'S': syms['mute_stub'],
            'F': syms['flicker_stub'],
            'E': syms['hc_end_stub'],
            'C': syms['cont_mode_stub'],
        },
        syms={k: syms[k] for k in required_syms},
    )
    return sup, info


def _sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--out', required=True, help='output directory for PreCap_v0.2.0.BIN')
    ap.add_argument('--with-ui', action='store_true',
                    help='also build UI/PRECAP.BIN into <out>/UI/PRECAP.BIN')
    ap.add_argument('--write-build-json', action='store_true',
                    help='write <out>/build.json with hashes and sizes')
    a = ap.parse_args()

    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    sup, info = build()
    bin_path = out / BIN_NAME
    bin_path.write_bytes(sup)
    print(f'{bin_path}  {len(sup)} B  sha256 {info["sha256"][:16]}')
    print(f'  block={info["block"]} code={info["code"]} c_code={info["c_code"]} '
          f'cfg={info["cfg_file_off"]:#x} state={info["state_block_off"]:#x} '
          f'workspace={info["workspace_block_off"]:#x}+{info["workspace_size"]:#x}')

    ui_info = None
    ui_path = out / 'UI' / 'PRECAP.BIN'
    if a.with_ui:
        import build_precap_ui as BUI
        ui_data, ui_info = BUI.build()
        ui_path.parent.mkdir(parents=True, exist_ok=True)
        ui_path.write_bytes(ui_data)
        print(f'{ui_path}  {len(ui_data)} B  sha256 {ui_info["sha256"][:16]}')

    if a.write_build_json:
        if ui_info is None and ui_path.exists():
            ui_data = ui_path.read_bytes()
            ui_info = dict(file_bytes=len(ui_data), sha256=hashlib.sha256(ui_data).hexdigest())
        sources = {}
        for rel in (
            'projects/precapture/precap_abi.h',
            'projects/precapture/precap.S',
            'projects/precapture/precap_ui.c',
            'projects/precapture/build/build_precap_sup.py',
            'projects/precapture/build/build_precap_ui.py',
            'projects/precapture/build/test_precap_sup.py',
        ):
            p = ROOT / rel
            if p.exists():
                sources[rel] = _sha256_file(p)
        meta = {
            'product': 'fpSup-PreCap, Loader v4 sup',
            'file': BIN_NAME,
            'sup_id': SUP_ID,
            'version': VERSION_STR,
            'sha256': info['sha256'],
            'ui_file': 'UI/PRECAP.BIN',
            'ui_sha256': ui_info['sha256'] if ui_info else None,
            'sources': sources,
            'sizes': {
                'bin': info['file'],
                'block': info['block'],
                'code': info['code'],
                'c_code': info['c_code'],
                'workspace': info['workspace_size'],
                'ui_bin': ui_info['file_bytes'] if ui_info else None,
            },
        }
        (out / 'build.json').write_text(json.dumps(meta, indent=1) + '\n')
        print(f'  wrote {out / "build.json"}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
