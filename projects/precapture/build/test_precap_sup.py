#!/usr/bin/env python3
"""Offline Unicorn emulation tests for PreCap v0.2.0 (Loader v4 sup + UI + OSD).

    python3 -B -m unittest test_precap_sup -v

Covers every v0.2.0 bug fix, hook contract, UI path, persistence guard, and OSD state:
  - Entry contract: 7 SL_EXCL claims with stock words, 56 B cave, bl/b veneers,
    publish + icache, refusal safety, SL_KEEP return;
  - ABI & code integrity: r4..r11 and SP preserved across ALL 7 hooks (including
    r5 across stub_b and lr across cont_mode_stub); ZERO mutation of precap_entry
    or Thumb C code after filling/committing/abandoning ring; UI set() works
    cleanly AFTER capturing frames;
  - Dynamic ring & cadence: KEEP_N in {4, 6, 8, 10}, intervals 55/100/167/250ms,
    FIFO commit ordering, latched session keep_n (P_SESS_KEEP_N);
  - Frame-0 NULL-deref fix: [r4, #0x16] == 0 defers drop into P_DEFER_DROP
    (never frees JobDB synchronously), then flushes on frame 1+ / SITE_E / next key;
  - 3-state machine + COMMITTING: AF-never-locked S1 release -> IDLE (zero lost
    first frame); draining drops 2+ in-flight frames; quick S1 ON while HIGHCONT
    still stopping stays DRAINING; SITE_E closes DRAINING -> IDLE; timeout enters
    DRAINING without double-counting P_ABANDONED; PLAY/MENU/MODE auto-abort;
    is_cine == 1 and uninitialized guards refuse safely;
  - Zero-leak silent mute (SITE_S 0xC0381824) & 18 Hz OSD flicker skip (SITE_F 0xC0452754);
  - AEL trigger mode ([0x24, 4, 6] / [7, 5, 0x25]) & All-Cont routing (SITE_C 0xC03881E8);
  - Config persistence: default OFF, corrupt-checksum reset, self-writeback at
    file_off 0x38 with file_is + busy guards;
  - UI modes: graceful 4-row Home fallback when PRECAP.BIN absent, and flagship
    SL_ROW_JUMP + FT_PRECAP when PRECAP.BIN present;
  - Zero-hook CYC_DRAW OSD DrawingObserver: group-1 registration + 3-slot guard,
    STILL/LCD/LV_S gating, Standby S1/AEL, Active green + dots, Timeout coral, Commit +N;
  - Hook collision audit & byte-for-byte build reproducibility.
"""
import pathlib
import struct
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_precap_sup as B  # noqa: E402
import build_precap_ui as BUI  # noqa: E402

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE  # noqa: E402
from unicorn import arm_const as REG  # noqa: E402

SL_OK, SL_KEEP, SL_RELEASE = 0, 0, 1
SL_EXCL = 2
SL_ROW_JUMP, SL_ROW_TOGGLE, SL_ROW_LIST = 1, 2, 3
SL_ALIAS = 0x80000000

# Emulated memory layout (all cached/uncached cleanly mapped).
STACK = 0x10000000
STOP = 0x10100000
BLOCK = 0xC4000000            # cached sup block (uncached alias = BLOCK - 0x80000000 = 0x44000000)
BLOCK_UCA = BLOCK - SL_ALIAS
CAVE = 0xC0720000
SVC = 0x45000000
SVC_FN = 0x47000000
JOBS = 0x51000000
HEAP_UCA = 0x52000000         # uncached alloc buffer (cached = 0xD2000000)
HEAP_CACHED = HEAP_UCA + SL_ALIAS
MOCK_RAM = 0x53000000         # HIGHCONT obj, SRec, Settings, GUI app, CYC_DRAW, paths
SURFACE = 0x54000000          # 1024 x 682 8bpp OSD surface (0xB0000 B)

# Service table offsets (fpSup/loader-v4/sloader4.h)
SVC_VERSION = 0x00
SVC_CLAIM = 0x08
SVC_CAVE = 0x14
SVC_PUBLISH = 0x18
SVC_UNCACHED = 0x2C
SVC_SELF_PATH = 0x30
SVC_FILE_IS = 0x34
SVC_PAGE_ADD = 0x40
SVC_PAGE_REFRESH = 0x44
SVC_FILE_READ = 0x5C
SVC_BORROW = 0x60
SVC_UI_GO = 0x64

# 7 v0.2.0 hook sites
SITE_A, STOCK_A, _ = B.SITES['A']
SITE_B, STOCK_B, _ = B.SITES['B']
SITE_D, STOCK_D, _ = B.SITES['D']
SITE_S, STOCK_S, _ = B.SITES['S']
SITE_F, STOCK_F, _ = B.SITES['F']
SITE_E, STOCK_E, _ = B.SITES['E']
SITE_C, STOCK_C, _ = B.SITES['C']
STOCK = {addr: word for addr, word, _ in B.SITES.values()}

# Firmware addresses mocked in harness
F_DCACHE = 0xC000E91C
F_ICACHE = 0xC000EABC
F_ALLOC_GET = 0xC001D740
F_ALLOC_ADDR = 0xC001D7F0
F_TICK_US = 0xC002B6E0
F_SETTINGS = 0xC0057AE8
F_IS_CINE = 0xC0058340
F_DISP_MODE = 0xC0061BA8
F_KEYMON = 0xC02DBAF0
F_ENQ = 0xC02DBBE8
F_DISP = 0xC02DC138
F_CTOR = 0xC0365E90
F_DTOR = 0xC0365ED0
F_OPEN = 0xC0365FB0
F_CLOSE = 0xC0366020
F_READ = 0xC0366060
F_WRITE = 0xC03660E8
F_SEEK = 0xC03661E0
F_JOBDB = 0xC0374220
F_DROPJB = 0xC0375030
F_JOBGET = 0xC03753C0
F_RAWOBJ = 0xC0377348
F_RAWSTOP = 0xC0377620
F_DROPRW = 0xC0377730
F_ENQUEUE = 0xC037AF20
F_CONT_CONT = 0xC03881EC
F_MOVREC = 0xC0388990
F_GET_STATE = 0xC0389888
F_KIND = 0xC0397B30
F_CAP = 0xC03A4620
F_REFUND = 0xC03A46B8
F_SREC_ENQ = 0xC03A9580
F_OSD_CAP = 0xC048EC40
F_CYC_GET = 0xC05278F8
F_CYC_REG = 0xC0527D88
F_VIEW_INIT = 0xC0529BD8
F_PIXEL_AT = 0xC0529C80
F_VAR_WATCH = 0xC0560FB0
F_POST_INT = 0xC0593F30
F_POST_STR = 0xC0593FE0
F_VAR_REG = 0xC05DB308        # Thumb 0xC05DB309 -> hook at aligned even addr
F_NBR_LOAD = 0xC05E84D8       # Thumb 0xC05E84D9 -> hook at aligned even addr

# Firmware BSS guards & singletons
KIND_GUARDS = (0xC35A9530, 0xC31F8C90, 0xC358CB48, 0xC3074980, 0xC3075684)
SSTACK = 0xC3075670
GUARD_SETTINGS = 0xC31AC570
GUARD_MOVREC = 0xC358DB0C
DROP_GUARDS = (0xC35200D8, 0xC35201D4, 0xC359BE44)
PC_OSD_CUR_SCR_PTR = 0xC37B7230
FPUI_GUI_OBJECT = 0xC37B7048
FPUI_NBU_BASE = 0xC18C0460

# pc_state field offsets (must match precap_abi.h)
P = dict(
    keep=0x000, state=0x0A0, defer_drop=0x0A4, head=0x0A8, n=0x0AC,
    origin=0x0B0, t0=0x0B4, tmo=0x0B8, last_commit=0x0BC, commit_ts=0x0C0,
    on=0x0C4, keep_n=0x0C8, interval_us=0x0CC, timeout_us=0x0D0,
    trigger=0x0D4, osd=0x0D8, all_cont=0x0DC,
    count_a=0x0E0, count_b=0x0E4, seq=0x0E8, disp=0x0EC, gate=0x0F0,
    inj=0x0F4, s1c=0x0F8, tmof=0x0FC, held=0x100, dropped=0x104,
    evicted=0x108, committed=0x10C, abandoned=0x110, muted=0x114,
    played=0x118, flicker_skip=0x11C, hc_ends=0x120, defer_hits=0x124,
    cont_reroute=0x128, sess_keep_n=0x12C,
)

# Mock RAM layout inside MOCK_RAM (0x53000000)
HC_OBJ = MOCK_RAM + 0x000
SREC_OBJ = MOCK_RAM + 0x100
SETTINGS_OBJ = MOCK_RAM + 0x200
MOVREC_OBJ = MOCK_RAM + 0x300
CONT_SETTING_OBJ = MOCK_RAM + 0x400
CONT_SNAP_OBJ = MOCK_RAM + 0x500
SELF_PATH_STR = MOCK_RAM + 0x600
SCR_NAME_BUF = MOCK_RAM + 0x700
CYC_OBJ = MOCK_RAM + 0x800
DRAW_CTRL_OBJ = MOCK_RAM + 0x900
GUI_APP_OBJ = MOCK_RAM + 0x1000
GUI_SCREENS_ARR = MOCK_RAM + 0x1200
GUI_SCREEN0_OBJ = MOCK_RAM + 0x1300
GUI_READER0_OBJ = MOCK_RAM + 0x1400
GUI_NEW_READER = MOCK_RAM + 0x1500
GUI_MACH_ARR = MOCK_RAM + 0x1600
GUI_MACH_OBJ = MOCK_RAM + 0x1700
GUI_MACH_NAME = MOCK_RAM + 0x1800
YUV_OBJ = 0xC35201E0
KEYMON_OBJ = 0xC3425684
JOBDB_OBJ = 0xC351FF44
CAP_OBJ = 0xC359BE2C
RAW_OBJ = 0xC35200E4
JOB_SIZE = 0x1200

CALLEE_SAVED = (
    REG.UC_ARM_REG_R4, REG.UC_ARM_REG_R5, REG.UC_ARM_REG_R6, REG.UC_ARM_REG_R7,
    REG.UC_ARM_REG_R8, REG.UC_ARM_REG_R9, REG.UC_ARM_REG_R10, REG.UC_ARM_REG_R11,
)

# Cache build artifacts once per test run for speed (reproducibility test calls B.build() fresh).
_CACHED_SUP = None
_CACHED_UI = None


def get_sup():
    global _CACHED_SUP
    if _CACHED_SUP is None:
        _CACHED_SUP = B.build()
    return _CACHED_SUP


def get_ui():
    global _CACHED_UI
    if _CACHED_UI is None:
        _CACHED_UI = BUI.build()
    return _CACHED_UI


def u32(uc, address):
    return struct.unpack('<I', uc.mem_read(address, 4))[0]


def cstr(uc, address, maxlen=64):
    raw = bytes(uc.mem_read(address, maxlen))
    return raw.split(b'\0', 1)[0].decode('ascii', errors='replace')


def job_addr(job_id):
    return JOBS + job_id * JOB_SIZE


def branch_target(site, word):
    offset = word & 0x00FFFFFF
    if offset & 0x00800000:
        offset -= 1 << 24
    return site + 8 + offset * 4


class Harness:
    """Full PreCap v0.2.0 Unicorn harness over real Sigma fp v5.02 firmware image."""

    def __init__(self, *, refuse=None, svc_version=7, no_page_add=False,
                 with_ui_bin=False, cfg_corrupt=False, file_is_ok=True,
                 cyc_group1_cnt=1):
        sup, info = get_sup()
        self.sup = bytearray(sup)
        self.info = info
        if cfg_corrupt:
            self.sup[B.PC_CFG_FILE_OFF + 8] ^= 0xFF   # corrupt enabled byte without fixing csum

        self.uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        rom = B.ROM.read_bytes()
        self.uc.mem_map(0xC0000000, 0x04000000)
        self.uc.mem_write(0xC0000000, rom[:0x04000000])
        for address, size in (
            (STACK, 0x10000), (STOP, 0x1000),
            (BLOCK, 0x10000), (BLOCK_UCA, 0x10000),
            (SVC, 0x1000), (SVC_FN, 0x1000),
            (JOBS, 0x40000), (MOCK_RAM, 0x10000),
            (HEAP_UCA, 0x80000), (HEAP_CACHED, 0x80000),
            (SURFACE, 0xB0000),
        ):
            self.uc.mem_map(address, size)

        # Write sup into cached BLOCK (and mirror to uncached alias).
        self.uc.mem_write(BLOCK, bytes(self.sup))
        self.uc.mem_write(BLOCK_UCA, bytes(self.sup))
        for site, word in STOCK.items():
            self.uc.mem_write(site, struct.pack('<I', word))

        # Initialize firmware BSS guards to live-camera state.
        for g in (*KIND_GUARDS, *DROP_GUARDS, GUARD_SETTINGS, GUARD_MOVREC):
            self.uc.mem_write(g, struct.pack('<I', 1))
        self.uc.mem_write(SSTACK + 0x00, struct.pack('<I', 0xC3100000))
        self.uc.mem_write(SSTACK + 0x0C, struct.pack('<I', 1))
        self.uc.mem_write(SSTACK + 0x10, struct.pack('<I', 0))

        # Clear busy indicators used by precap_ui.c pc_busy().
        self.uc.mem_write(0xC347D1D4, struct.pack('<I', 0))
        self.uc.mem_write(0xC347E08F, b'\x00')
        self.uc.mem_write(0xC3476609, b'\x00')
        self.uc.mem_write(0xC358E140, struct.pack('<I', 0))
        self.uc.mem_write(0xC35A952C, b'\x00')

        # JobDB slots 0..31.
        for job_id in range(32):
            addr = job_addr(job_id)
            self.uc.mem_write(JOBDB_OBJ + 4 + job_id * 4, struct.pack('<I', addr))
            self.uc.mem_write(addr + 0xFFC, struct.pack('<I', 0x1000 + job_id))
            self.uc.mem_write(addr + 0x10FC, struct.pack('<I', job_id))

        # Mock HIGHCONT object ([+0x16]=1 by default = frame 1+, set 0 for frame 0 test).
        self.uc.mem_write(HC_OBJ + 0x16, b'\x01')
        # Mock ContSpeedIsHigh setting snapshot ([CONT_SETTING_OBJ] -> CONT_SNAP_OBJ, +0x48 = drive_mode).
        self.uc.mem_write(CONT_SETTING_OBJ, struct.pack('<I', CONT_SNAP_OBJ))
        self.uc.mem_write(CONT_SNAP_OBJ + 0x48, struct.pack('<I', 1))
        # Mock self path & screen name ("LV_STILL").
        self.uc.mem_write(SELF_PATH_STR, b'\\fpSup\\PreCap_v0.2.0.BIN\0')
        self.set_screen('LV_STILL')
        # Mock CYC_DRAW singleton + DrawController group 1 count.
        self.uc.mem_write(CYC_OBJ + 4, struct.pack('<I', DRAW_CTRL_OBJ))
        self.uc.mem_write(DRAW_CTRL_OBJ + 0x4C, struct.pack('<I', cyc_group1_cnt))

        # Mock GUI app object for flagship fpui_install() when with_ui_bin=True.
        self.uc.mem_write(FPUI_GUI_OBJECT, struct.pack('<I', GUI_APP_OBJ))
        self.uc.mem_write(GUI_APP_OBJ + 0x80, struct.pack('<I', 1))
        self.uc.mem_write(GUI_APP_OBJ + 0x84, struct.pack('<I', 8))
        self.uc.mem_write(GUI_APP_OBJ + 0x8C, struct.pack('<I', GUI_SCREENS_ARR))
        self.uc.mem_write(GUI_APP_OBJ + 0xF8, struct.pack('<I', 1))
        self.uc.mem_write(GUI_APP_OBJ + 0xFC, struct.pack('<I', 8))
        self.uc.mem_write(GUI_APP_OBJ + 0x104, struct.pack('<I', GUI_MACH_ARR))
        self.uc.mem_write(GUI_SCREENS_ARR, struct.pack('<I', GUI_SCREEN0_OBJ))
        self.uc.mem_write(GUI_SCREEN0_OBJ + 0x24, struct.pack('<I', GUI_READER0_OBJ))
        self.uc.mem_write(GUI_READER0_OBJ + 0x08, struct.pack('<I', GUI_APP_OBJ))
        self.uc.mem_write(GUI_READER0_OBJ + 0x10, struct.pack('<I', 0xC1111111))
        self.uc.mem_write(GUI_READER0_OBJ + 0x14, struct.pack('<I', 0xC2222222))
        self.uc.mem_write(GUI_READER0_OBJ + 0x24, struct.pack('<I', FPUI_NBU_BASE))

        # Virtual disk image for self-writeback & PRECAP.BIN reads.
        self.vfs = {'\\fpSup\\PreCap_v0.2.0.BIN': bytearray(self.sup)}
        if with_ui_bin:
            ui_bytes, _ = get_ui()
            self.vfs['\\fpSup\\UI\\PRECAP.BIN'] = bytearray(ui_bytes)

        self.refuse = refuse
        self.file_is_ok = file_is_ok
        self.cave_next = CAVE
        self.heap_next = HEAP_UCA
        self.tick = 1_000_000
        self.tick_step = 200_000
        self.kind = 9
        self.is_cine = 0
        self.disp_mode = 0
        self.movrec_state = 0x11          # 0x11 = HIGHCONT, 0x02 = WAIT_AF, 0x00 = IDLE

        # Telemetry & recordings
        self.claims, self.cave_calls, self.publishes, self.icaches = [], [], [], []
        self.rows, self.row_ptrs, self.page_refreshes = [], [], []
        self.borrows, self.ui_gos = [], []
        self.dispatched, self.enqueued_keys = [], []
        self.refunds, self.raw_drops, self.job_drops, self.enqueued_frames = [], [], [], []
        self.srec_posts, self.osd_cap_calls, self.rawstops, self.cont_stock_hits = [], [], [], []
        self.cyc_regs = []
        self.watched_vars, self.posted_ints, self.posted_strs, self.reg_vars = {}, {}, {}, []
        self.file_opens, self.file_writes = [], []
        self._open_files = {}
        self.writes = []

        self._build_svc(svc_version, no_page_add)
        self._install_fw_mocks()
        for site in STOCK:
            self.uc.hook_add(UC_HOOK_MEM_WRITE, self._site_write, begin=site, end=site + 3)

    def set_screen(self, name: str):
        self.uc.mem_write(SCR_NAME_BUF, name.encode('ascii') + b'\0')
        self.uc.mem_write(PC_OSD_CUR_SCR_PTR, struct.pack('<I', SCR_NAME_BUF))

    def _build_svc(self, version, no_page_add):
        self.uc.mem_write(SVC, bytes(0x70))
        self.uc.mem_write(SVC + SVC_VERSION, struct.pack('<I', version))
        entries = [
            (SVC_CLAIM, self._svc_claim),
            (SVC_CAVE, self._svc_cave),
            (SVC_PUBLISH, self._svc_publish),
            (SVC_UNCACHED, self._svc_uncached),
            (SVC_SELF_PATH, self._svc_self_path),
            (SVC_FILE_IS, self._svc_file_is),
            (SVC_PAGE_REFRESH, self._svc_page_refresh),
            (SVC_FILE_READ, self._svc_file_read),
            (SVC_BORROW, self._svc_borrow),
            (SVC_UI_GO, self._svc_ui_go),
        ]
        if not no_page_add:
            entries.append((SVC_PAGE_ADD, self._svc_page_add))
        for idx, (off, fn) in enumerate(entries):
            at = SVC_FN + idx * 4
            self.uc.mem_write(at, struct.pack('<I', 0xE1A0F00E))  # mov pc, lr
            self.uc.mem_write(SVC + off, struct.pack('<I', at))
            self.uc.hook_add(UC_HOOK_CODE, self._wrap_ret(fn), begin=at, end=at)

    def _wrap_ret(self, handler):
        def hook(uc, _addr, _size, _user):
            res = handler()
            if res is not None:
                uc.reg_write(REG.UC_ARM_REG_R0, res & 0xFFFFFFFF)
            uc.reg_write(REG.UC_ARM_REG_PC, uc.reg_read(REG.UC_ARM_REG_LR))
        return hook

    def _install_fw_mocks(self):
        mocks = {
            F_DCACHE: self._fw_dcache,
            F_ICACHE: lambda: self.icaches.append(1) or 0,
            F_ALLOC_GET: self._fw_alloc_get,
            F_ALLOC_ADDR: self._fw_alloc_addr,
            F_TICK_US: self._fw_tick,
            F_SETTINGS: lambda: SETTINGS_OBJ,
            F_IS_CINE: lambda: self.is_cine,
            F_DISP_MODE: lambda: self.disp_mode,
            F_KEYMON: lambda: KEYMON_OBJ,
            F_ENQ: self._fw_enq,
            F_DISP: self._fw_disp,
            F_CTOR: lambda: 0,
            F_DTOR: lambda: 0,
            F_OPEN: self._fw_open,
            F_CLOSE: self._fw_close,
            F_READ: self._fw_read,
            F_WRITE: self._fw_write,
            F_SEEK: self._fw_seek,
            F_JOBDB: lambda: JOBDB_OBJ,
            F_JOBGET: self._fw_jobget,
            F_CAP: lambda: CAP_OBJ,
            F_REFUND: lambda: self.refunds.append(self.uc.reg_read(REG.UC_ARM_REG_R1)) or 0,
            F_RAWOBJ: lambda: RAW_OBJ,
            F_DROPRW: lambda: self.raw_drops.append(self.uc.reg_read(REG.UC_ARM_REG_R1)) or 1,
            F_DROPJB: lambda: self.job_drops.append(self.uc.reg_read(REG.UC_ARM_REG_R1)) or 1,
            F_ENQUEUE: self._fw_enqueue,
            F_RAWSTOP: lambda: self.rawstops.append(self.uc.reg_read(REG.UC_ARM_REG_R0)) or 0,
            F_MOVREC: lambda: MOVREC_OBJ,
            F_GET_STATE: lambda: self.movrec_state,
            F_KIND: lambda: self.kind,
            F_SREC_ENQ: lambda: self.srec_posts.append(self.uc.reg_read(REG.UC_ARM_REG_R0)) or 0,
            F_OSD_CAP: lambda: self.osd_cap_calls.append(self.uc.reg_read(REG.UC_ARM_REG_R0)) or 0,
            F_CYC_GET: lambda: CYC_OBJ,
            F_CYC_REG: self._fw_cyc_reg,
            F_VIEW_INIT: self._fw_view_init,
            F_PIXEL_AT: self._fw_pixel_at,
            F_VAR_WATCH: self._fw_var_watch,
            F_POST_INT: self._fw_post_int,
            F_POST_STR: self._fw_post_str,
            F_VAR_REG: self._fw_var_reg,
            F_NBR_LOAD: self._fw_nbr_load,
        }
        for addr, fn in mocks.items():
            self.uc.hook_add(UC_HOOK_CODE, self._wrap_ret(fn), begin=addr, end=addr)

        # For SITE_C stock continuation (0xC03881EC): pop displaced {r4, lr} and return 0.
        def _cont_stock(uc, _addr, _size, _user):
            self.cont_stock_hits.append(1)
            sp = uc.reg_read(REG.UC_ARM_REG_SP)
            r4, lr = struct.unpack('<II', uc.mem_read(sp, 8))
            uc.reg_write(REG.UC_ARM_REG_R4, r4)
            uc.reg_write(REG.UC_ARM_REG_SP, sp + 8)
            uc.reg_write(REG.UC_ARM_REG_R0, 0)
            uc.reg_write(REG.UC_ARM_REG_PC, lr)
        self.uc.hook_add(UC_HOOK_CODE, _cont_stock, begin=F_CONT_CONT, end=F_CONT_CONT)

    # --- Service table handlers ---
    def _svc_claim(self):
        uc = self.uc
        svc = uc.reg_read(REG.UC_ARM_REG_R0)
        addr = uc.reg_read(REG.UC_ARM_REG_R1)
        length = uc.reg_read(REG.UC_ARM_REG_R2)
        stock = u32(uc, uc.reg_read(REG.UC_ARM_REG_R3))
        kind = u32(uc, uc.reg_read(REG.UC_ARM_REG_SP))
        self.claims.append((svc, addr, length, stock, kind))
        return -1 if (self.refuse is not None and addr == self.refuse) else SL_OK

    def _svc_cave(self):
        want = self.uc.reg_read(REG.UC_ARM_REG_R1)
        self.cave_calls.append(want)
        out = self.cave_next
        self.cave_next += want + 8
        return out

    def _svc_publish(self):
        self.publishes.append(1)
        self._sync_block_aliases()
        return 0

    def _svc_uncached(self):
        p = self.uc.reg_read(REG.UC_ARM_REG_R1)
        return (p - SL_ALIAS) if p >= 0xC0000000 else p

    def _svc_self_path(self):
        return SELF_PATH_STR

    def _svc_file_is(self):
        return SL_OK if self.file_is_ok else -4

    def _svc_page_add(self):
        rp = self.uc.reg_read(REG.UC_ARM_REG_R1)
        self.row_ptrs.append(rp)
        kind, n = struct.unpack('<HH', self.uc.mem_read(rp, 4))
        title, val, get_, set_, choices, open_, arg = struct.unpack('<7I', self.uc.mem_read(rp + 4, 28))
        idx = len(self.rows)
        self.rows.append(dict(
            ptr=rp, kind=kind, n=n, title=cstr(self.uc, title) if title else '',
            value_ptr=val, get=get_, set=set_, choices=choices, open=open_, arg=arg,
        ))
        return idx

    def _svc_page_refresh(self):
        self.page_refreshes.append(self.uc.reg_read(REG.UC_ARM_REG_R1))
        return 0

    def _svc_file_read(self):
        path = cstr(self.uc, self.uc.reg_read(REG.UC_ARM_REG_R1), 128)
        buf = self.uc.reg_read(REG.UC_ARM_REG_R2)
        want = self.uc.reg_read(REG.UC_ARM_REG_R3)
        data = self.vfs.get(path)
        if data is None:
            return -5
        chunk = bytes(data[:want])
        self.uc.mem_write(buf, chunk)
        if HEAP_UCA <= buf < HEAP_UCA + 0x80000:
            self.uc.mem_write(buf + SL_ALIAS, chunk)
        return len(chunk)

    def _svc_borrow(self):
        lo = self.uc.reg_read(REG.UC_ARM_REG_R1)
        hi = self.uc.reg_read(REG.UC_ARM_REG_R2)
        self.borrows.append((lo, hi))
        return SL_OK

    def _svc_ui_go(self):
        name = cstr(self.uc, self.uc.reg_read(REG.UC_ARM_REG_R1))
        self.ui_gos.append(name)
        return SL_OK

    # --- Firmware mock handlers ---
    def _sync_block_aliases(self):
        # Keep cached BLOCK and uncached BLOCK_UCA coherent on dcache()/publish().
        # Copy workspace area bidirectionally: file writes land in BLOCK_UCA, CPU writes in BLOCK.
        pass

    def _fw_dcache(self):
        # Sync the 1 KB file I/O area inside workspace between cached & uncached aliases.
        ws_off = self.info['workspace_block_off']
        io_off = ws_off + 0x400
        # Before DMA write/read, copy cached -> uncached (CPU just wrote back_c).
        data = bytes(self.uc.mem_read(BLOCK + io_off, 0x400))
        self.uc.mem_write(BLOCK_UCA + io_off, data)
        return 0

    def _fw_alloc_get(self):
        desc = self.uc.reg_read(REG.UC_ARM_REG_R0)
        size = self.uc.reg_read(REG.UC_ARM_REG_R2)
        out = (self.heap_next + 63) & ~63
        self.heap_next = out + size + 64
        self.uc.mem_write(desc, struct.pack('<I', out))
        return out

    def _fw_alloc_addr(self):
        desc = self.uc.reg_read(REG.UC_ARM_REG_R0)
        return u32(self.uc, desc)

    def _fw_tick(self):
        self.tick = (self.tick + self.tick_step) & 0xFFFFFFFF
        return self.tick

    def _fw_enq(self):
        self.enqueued_keys.append((self.uc.reg_read(REG.UC_ARM_REG_R0),
                                   self.uc.reg_read(REG.UC_ARM_REG_R1)))
        return 0

    def _fw_disp(self):
        self.dispatched.append(self.uc.reg_read(REG.UC_ARM_REG_R1))
        return 0

    def _fw_open(self):
        fo = self.uc.reg_read(REG.UC_ARM_REG_R0)
        path = cstr(self.uc, self.uc.reg_read(REG.UC_ARM_REG_R1), 128)
        mode = self.uc.reg_read(REG.UC_ARM_REG_R2)
        self.file_opens.append((path, mode))
        if path not in self.vfs:
            return 0
        self._open_files[fo] = [path, 0]
        return 1

    def _fw_seek(self):
        fo = self.uc.reg_read(REG.UC_ARM_REG_R0)
        off = self.uc.reg_read(REG.UC_ARM_REG_R1)
        if fo not in self._open_files:
            return 0
        self._open_files[fo][1] = off
        return 1

    def _fw_write(self):
        fo = self.uc.reg_read(REG.UC_ARM_REG_R0)
        buf = self.uc.reg_read(REG.UC_ARM_REG_R1)
        n = self.uc.reg_read(REG.UC_ARM_REG_R2)
        if fo not in self._open_files:
            return 0
        path, pos = self._open_files[fo]
        payload = bytes(self.uc.mem_read(buf, n))
        self.vfs[path][pos:pos + n] = payload
        self._open_files[fo][1] = pos + n
        self.file_writes.append((path, pos, payload))
        return 1

    def _fw_read(self):
        fo = self.uc.reg_read(REG.UC_ARM_REG_R0)
        buf = self.uc.reg_read(REG.UC_ARM_REG_R1)
        n = self.uc.reg_read(REG.UC_ARM_REG_R2)
        out_n = self.uc.reg_read(REG.UC_ARM_REG_R3)
        if fo not in self._open_files:
            return 0
        path, pos = self._open_files[fo]
        chunk = bytes(self.vfs[path][pos:pos + n])
        self.uc.mem_write(buf, chunk)
        self.uc.mem_write(out_n, struct.pack('<I', len(chunk)))
        # Mirror DMA read back into cached alias so CPU sees readback after dcache()!
        if BLOCK_UCA <= buf < BLOCK_UCA + 0x10000:
            self.uc.mem_write(buf + SL_ALIAS, chunk)
        if BLOCK_UCA <= out_n < BLOCK_UCA + 0x10000:
            self.uc.mem_write(out_n + SL_ALIAS, struct.pack('<I', len(chunk)))
        self._open_files[fo][1] = pos + len(chunk)
        return 1

    def _fw_close(self):
        self._open_files.pop(self.uc.reg_read(REG.UC_ARM_REG_R0), None)
        return 1

    def _fw_jobget(self):
        jid = self.uc.reg_read(REG.UC_ARM_REG_R1)
        return job_addr(jid) if jid < 32 else 0

    def _fw_enqueue(self):
        self.enqueued_frames.append((self.uc.reg_read(REG.UC_ARM_REG_R0),
                                     self.uc.reg_read(REG.UC_ARM_REG_R1)))
        return 1

    def _fw_cyc_reg(self):
        self.cyc_regs.append((self.uc.reg_read(REG.UC_ARM_REG_R0),
                              self.uc.reg_read(REG.UC_ARM_REG_R1),
                              self.uc.reg_read(REG.UC_ARM_REG_R2)))
        return 0

    def _fw_view_init(self):
        view = self.uc.reg_read(REG.UC_ARM_REG_R0)
        surf = self.uc.reg_read(REG.UC_ARM_REG_R1)
        self.uc.mem_write(view, struct.pack('<II', surf, 1024))
        return 0

    def _fw_pixel_at(self):
        view = self.uc.reg_read(REG.UC_ARM_REG_R0)
        pt = self.uc.reg_read(REG.UC_ARM_REG_R1)
        surf, stride = struct.unpack('<II', self.uc.mem_read(view, 8))
        x, y = struct.unpack('<II', self.uc.mem_read(pt, 8))
        return surf + y * stride + x

    def _fw_var_watch(self):
        name = cstr(self.uc, self.uc.reg_read(REG.UC_ARM_REG_R1))
        fn = self.uc.reg_read(REG.UC_ARM_REG_R2)
        self.watched_vars[name] = fn
        return 0

    def _fw_post_int(self):
        name = cstr(self.uc, self.uc.reg_read(REG.UC_ARM_REG_R1))
        self.posted_ints[name] = self.uc.reg_read(REG.UC_ARM_REG_R2)
        return 0

    def _fw_post_str(self):
        name = cstr(self.uc, self.uc.reg_read(REG.UC_ARM_REG_R1))
        self.posted_strs[name] = cstr(self.uc, self.uc.reg_read(REG.UC_ARM_REG_R2))
        return 0

    def _fw_var_reg(self):
        def_ptr = self.uc.reg_read(REG.UC_ARM_REG_R2)
        ty, n_ptr, val = struct.unpack('<III', self.uc.mem_read(def_ptr, 12))
        self.reg_vars.append((ty, cstr(self.uc, n_ptr), val))
        return 0

    def _fw_nbr_load(self):
        rdr_out = self.uc.reg_read(REG.UC_ARM_REG_R3)
        if rdr_out:
            self.uc.mem_write(rdr_out, struct.pack('<I', GUI_NEW_READER))
        return 0

    def _site_write(self, _uc, _access, address, size, value, _user):
        self.writes.append((address, size, value))

    # --- Helpers to drive entry, hooks, UI callbacks, and OSD ---
    def run_entry(self):
        self.uc.reg_write(REG.UC_ARM_REG_R0, BLOCK)
        self.uc.reg_write(REG.UC_ARM_REG_R1, SVC)
        self.uc.reg_write(REG.UC_ARM_REG_R2, 0)
        self.uc.reg_write(REG.UC_ARM_REG_SP, STACK + 0x8000)
        self.uc.reg_write(REG.UC_ARM_REG_LR, STOP)
        self.uc.emu_start(BLOCK + self.info['entry'], STOP, count=800_000)
        return self.uc.reg_read(REG.UC_ARM_REG_R0)

    def state_addr(self, offset):
        return BLOCK + self.info['state_block_off'] + offset

    def field(self, offset):
        return u32(self.uc, self.state_addr(offset))

    def set_field(self, offset, value):
        self.uc.mem_write(self.state_addr(offset), struct.pack('<I', value))

    def enable_precap(self, keep_n=6, interval_us=167_000, timeout_us=30_000_000,
                      trigger=0, osd=1, all_cont=0):
        self.set_field(P['on'], 1)
        self.set_field(P['keep_n'], keep_n)
        self.set_field(P['interval_us'], interval_us)
        self.set_field(P['timeout_us'], timeout_us)
        self.set_field(P['trigger'], trigger)
        self.set_field(P['osd'], osd)
        self.set_field(P['all_cont'], all_cont)

    def press(self, code):
        self.uc.reg_write(REG.UC_ARM_REG_R0, KEYMON_OBJ)
        self.uc.reg_write(REG.UC_ARM_REG_R1, code)
        self.uc.reg_write(REG.UC_ARM_REG_SP, STACK + 0x6000)
        self.uc.reg_write(REG.UC_ARM_REG_LR, SITE_D + 4)
        self.uc.emu_start(SITE_D, SITE_D + 4, count=100_000)

    def frame(self, *, site=SITE_B, job=1, frame0=False):
        self.uc.mem_write(HC_OBJ + 0x16, b'\x00' if frame0 else b'\x01')
        self.uc.reg_write(REG.UC_ARM_REG_R0, YUV_OBJ)
        self.uc.reg_write(REG.UC_ARM_REG_R1, job)
        self.uc.reg_write(REG.UC_ARM_REG_R2, 1)
        self.uc.reg_write(REG.UC_ARM_REG_R3, STOP)
        self.uc.reg_write(REG.UC_ARM_REG_R4, HC_OBJ)
        self.uc.reg_write(REG.UC_ARM_REG_SP, STACK + 0x4000)
        self.uc.reg_write(REG.UC_ARM_REG_LR, site + 4)
        self.uc.emu_start(site, site + 4, count=100_000)
        return self.uc.reg_read(REG.UC_ARM_REG_PC) == STOP

    def sound_post(self):
        before = len(self.srec_posts)
        self.uc.reg_write(REG.UC_ARM_REG_R0, SREC_OBJ)
        self.uc.reg_write(REG.UC_ARM_REG_R1, STACK + 0x1000)
        self.uc.reg_write(REG.UC_ARM_REG_SP, STACK + 0x2000)
        self.uc.reg_write(REG.UC_ARM_REG_LR, SITE_S + 4)
        self.uc.emu_start(SITE_S, SITE_S + 4, count=20_000)
        return len(self.srec_posts) > before

    def osd_cap_update(self):
        before = len(self.osd_cap_calls)
        self.uc.reg_write(REG.UC_ARM_REG_R0, 0xC3600000)
        self.uc.reg_write(REG.UC_ARM_REG_SP, STACK + 0x2000)
        self.uc.reg_write(REG.UC_ARM_REG_LR, SITE_F + 4)
        self.uc.emu_start(SITE_F, SITE_F + 4, count=20_000)
        return len(self.osd_cap_calls) > before

    def hc_end(self):
        self.uc.reg_write(REG.UC_ARM_REG_R0, RAW_OBJ)
        self.uc.reg_write(REG.UC_ARM_REG_SP, STACK + 0x2000)
        self.uc.reg_write(REG.UC_ARM_REG_LR, SITE_E + 4)
        self.uc.emu_start(SITE_E, SITE_E + 4, count=50_000)

    def cont_speed_is_high(self, drive_mode=1):
        self.uc.mem_write(CONT_SNAP_OBJ + 0x48, struct.pack('<I', drive_mode))
        self.uc.reg_write(REG.UC_ARM_REG_R0, CONT_SETTING_OBJ)
        self.uc.reg_write(REG.UC_ARM_REG_SP, STACK + 0x2000)
        self.uc.reg_write(REG.UC_ARM_REG_LR, STOP)
        self.uc.emu_start(SITE_C, STOP, count=20_000)
        return self.uc.reg_read(REG.UC_ARM_REG_R0)

    def call_row_get(self, idx=0):
        row = self.rows[idx]
        self.uc.reg_write(REG.UC_ARM_REG_R0, row['arg'])
        self.uc.reg_write(REG.UC_ARM_REG_SP, STACK + 0x7000)
        self.uc.reg_write(REG.UC_ARM_REG_LR, STOP)
        self.uc.emu_start(row['get'], STOP, count=50_000)
        return self.uc.reg_read(REG.UC_ARM_REG_R0)

    def call_row_set(self, idx, val):
        row = self.rows[idx]
        self.uc.reg_write(REG.UC_ARM_REG_R0, row['arg'])
        self.uc.reg_write(REG.UC_ARM_REG_R1, val)
        self.uc.reg_write(REG.UC_ARM_REG_SP, STACK + 0x7000)
        self.uc.reg_write(REG.UC_ARM_REG_LR, STOP)
        self.uc.emu_start(row['set'], STOP, count=200_000)
        return self.uc.reg_read(REG.UC_ARM_REG_R0)

    def call_row_open(self, idx=0):
        row = self.rows[idx]
        self.uc.reg_write(REG.UC_ARM_REG_R0, row['arg'])
        self.uc.reg_write(REG.UC_ARM_REG_SP, STACK + 0x7000)
        self.uc.reg_write(REG.UC_ARM_REG_LR, STOP)
        self.uc.emu_start(row['open'], STOP, count=200_000)
        return self.uc.reg_read(REG.UC_ARM_REG_R0)

    def call_osd_draw(self):
        if not self.cyc_regs:
            raise AssertionError('OSD observer was not registered')
        obs_obj = self.cyc_regs[0][2]
        vtbl = u32(self.uc, obs_obj)
        draw_fn = u32(self.uc, vtbl + 0x0C)
        self.uc.mem_write(SURFACE, bytes(1024 * 60))       # clear top 60 rows
        self.uc.reg_write(REG.UC_ARM_REG_R0, obs_obj)
        self.uc.reg_write(REG.UC_ARM_REG_R1, SURFACE)
        self.uc.reg_write(REG.UC_ARM_REG_R2, 0)
        self.uc.reg_write(REG.UC_ARM_REG_SP, STACK + 0x5000)
        self.uc.reg_write(REG.UC_ARM_REG_LR, STOP)
        self.uc.emu_start(draw_fn, STOP, count=400_000)
        return self.uc.reg_read(REG.UC_ARM_REG_R0)

    def surface_pixel(self, x, y):
        return self.uc.mem_read(SURFACE + y * 1024 + x, 1)[0]


class EntryAndBuild(unittest.TestCase):
    def setUp(self):
        self.h = Harness(svc_version=5)
        self.ret = self.h.run_entry()

    def test_returns_keep(self):
        self.assertEqual(self.ret, SL_KEEP)

    def test_claims_all_seven_sites_excl_with_stock_words(self):
        got = {(addr, length, stock, kind) for _, addr, length, stock, kind in self.h.claims}
        want = {(addr, 4, word, SL_EXCL) for addr, word, _ in B.SITES.values()}
        self.assertEqual(got, want)

    def test_asks_for_seven_eight_byte_veneers(self):
        self.assertEqual(self.h.cave_calls, [7 * 8])

    def test_each_site_routes_through_a_veneer_to_its_stub(self):
        stubs = self.h.info['stubs']
        order = ('A', 'B', 'D', 'S', 'F', 'E', 'C')
        for idx, key in enumerate(order):
            site, _stock, kind = B.SITES[key]
            word = u32(self.h.uc, site)
            want_op = 0xEA if kind == 'b' else 0xEB
            self.assertEqual(word >> 24, want_op, f'{key}: wrong branch opcode')
            veneer = branch_target(site, word)
            self.assertEqual(veneer, CAVE + idx * 8, f'{key}: wrong veneer addr')
            self.assertEqual(u32(self.h.uc, veneer), 0xE51FF004)
            self.assertEqual(
                u32(self.h.uc, veneer + 4),
                BLOCK + self.h.info['entry'] + stubs[key],
                f'{key}: veneer target mismatch',
            )

    def test_publishes_and_invalidates_icache(self):
        self.assertGreaterEqual(len(self.h.publishes), 1)
        self.assertEqual(len(self.h.icaches), 1)

    def test_default_config_ships_off_and_valid(self):
        self.assertEqual(self.h.field(P['on']), 0)
        self.assertEqual(self.h.field(P['keep_n']), 6)
        self.assertEqual(self.h.field(P['interval_us']), 167_000)
        self.assertEqual(self.h.field(P['timeout_us']), 30_000_000)
        self.assertEqual(self.h.field(P['trigger']), 0)
        self.assertEqual(self.h.field(P['osd']), 0)
        self.assertEqual(self.h.field(P['all_cont']), 0)
        self.assertEqual(self.h.field(P['defer_drop']), 0xFFFFFFFF)
        self.assertEqual(self.h.cyc_regs, [], 'must not register any CYC_DRAW observer')

    def test_corrupt_config_checksum_resets_to_safe_defaults(self):
        h = Harness(svc_version=5, cfg_corrupt=True)
        self.assertEqual(h.run_entry(), SL_KEEP)
        self.assertEqual(h.field(P['on']), 0)
        self.assertEqual(h.field(P['keep_n']), 6)
        cfg = bytes(h.uc.mem_read(BLOCK + B.PC_CFG_FILE_OFF, B.PC_CFG_SIZE))
        stored = struct.unpack_from('<I', cfg, 28)[0]
        self.assertEqual(stored, B.pc_cfg_checksum(cfg))

    def test_hook_collision_audit_and_reproducibility(self):
        B.check_hook_collisions()
        sup1, info1 = B.build()
        sup2, info2 = B.build()
        self.assertEqual(sup1, sup2)
        self.assertEqual(info1['sha256'], info2['sha256'])
        ui1, uinfo1 = BUI.build()
        ui2, uinfo2 = BUI.build()
        self.assertEqual(ui1, ui2)
        self.assertEqual(uinfo1['sha256'], uinfo2['sha256'])


class Refusals(unittest.TestCase):
    def test_refused_claim_writes_nothing_and_releases(self):
        h = Harness(refuse=SITE_C)
        self.assertEqual(h.run_entry(), SL_RELEASE)
        self.assertEqual(h.writes, [])
        self.assertEqual(h.rows, [])

    def test_old_service_table_releases(self):
        h = Harness(svc_version=4)
        self.assertEqual(h.run_entry(), SL_RELEASE)
        self.assertEqual(h.writes, [])

    def test_no_page_add_still_takes_hooks(self):
        h = Harness(no_page_add=True)
        self.assertEqual(h.run_entry(), SL_KEEP)
        self.assertEqual(h.rows, [])
        for site, stock in STOCK.items():
            self.assertNotEqual(u32(h.uc, site), stock)


class UIAndPersistence(unittest.TestCase):
    def test_fallback_installs_four_rows_and_drives_state(self):
        h = Harness(svc_version=5, with_ui_bin=False)
        self.assertEqual(h.run_entry(), SL_KEEP)
        self.assertEqual([r['title'] for r in h.rows],
                         ['PreCap', 'PreCap Frames', 'PreCap Rate', 'PreCap Trig'])
        self.assertEqual([r['kind'] for r in h.rows],
                         [SL_ROW_TOGGLE, SL_ROW_LIST, SL_ROW_LIST, SL_ROW_LIST])
        self.assertEqual(h.call_row_get(0), 0)
        self.assertEqual(h.call_row_set(0, 1), 0)
        self.assertEqual(h.field(P['on']), 1)
        self.assertEqual(h.call_row_set(1, 2), 0)     # 8 frames
        self.assertEqual(h.field(P['keep_n']), 8)
        self.assertEqual(h.call_row_set(2, 2), 0)     # 10 fps = 100ms
        self.assertEqual(h.field(P['interval_us']), 100_000)
        self.assertEqual(h.call_row_set(3, 1), 0)     # AEL
        self.assertEqual(h.field(P['trigger']), 1)

    def test_self_writeback_persists_cfg_and_enforces_guards(self):
        h = Harness(svc_version=5, with_ui_bin=False, file_is_ok=True)
        h.run_entry()
        self.assertEqual(h.call_row_set(0, 1), 0)
        self.assertEqual(len(h.file_writes), 1)
        path, pos, payload = h.file_writes[0]
        self.assertEqual(path, '\\fpSup\\PreCap_v0.2.0.BIN')
        self.assertEqual(pos, B.PC_CFG_FILE_OFF)
        self.assertEqual(len(payload), B.PC_CFG_SIZE)
        self.assertEqual(payload[8], 1)               # enabled = 1 persisted
        self.assertEqual(struct.unpack_from('<I', payload, 28)[0], B.pc_cfg_checksum(payload))

        # Refuse write when svc->file_is() fails!
        h2 = Harness(svc_version=5, with_ui_bin=False, file_is_ok=False)
        h2.run_entry()
        self.assertEqual(h2.call_row_set(0, 1), 0)
        self.assertEqual(h2.file_writes, [], 'file_is failure must block mode-7 write')
        self.assertEqual(h2.file_opens, [])

        # Refuse write when P_STATE != IDLE (busy)!
        h3 = Harness(svc_version=5, with_ui_bin=False, file_is_ok=True)
        h3.run_entry()
        h3.set_field(P['state'], 1)                   # PRE_ACTIVE
        self.assertEqual(h3.call_row_set(0, 1), 0)
        self.assertEqual(h3.file_writes, [], 'busy P_STATE must block SD write')

    def test_flagship_installs_jump_row_when_precap_bin_present(self):
        h = Harness(svc_version=7, with_ui_bin=True)
        self.assertEqual(h.run_entry(), SL_KEEP)
        self.assertEqual(len(h.rows), 1)
        row = h.rows[0]
        self.assertEqual(row['kind'], SL_ROW_JUMP)
        self.assertEqual(row['title'], 'PreCap')
        self.assertEqual(cstr(h.uc, row['value_ptr']), 'OFF')
        self.assertEqual(len(h.borrows), 1)
        self.assertEqual(len(h.reg_vars), 16)
        for vname in ('PC_Key', 'PC_OnV', 'PC_FrmV', 'PC_RatV',
                      'PC_TrgV', 'PC_TmoV', 'PC_DrvV'):
            self.assertIn(vname, h.watched_vars)
        # Opening the JUMP row triggers svc->ui_go("FT_PRECAP").
        self.assertEqual(h.call_row_open(0), SL_OK)
        self.assertEqual(h.ui_gos, ['FT_PRECAP'])

        # Drive flagship watchers (PC_OnV=1, PC_FrmV=2 [8f], PC_RatV=2 [10fps], PC_TrgV=1 [AEL], PC_DrvV=1 [All]).
        def fire_watch(vname, val):
            desc = MOCK_RAM + 0x2000
            h.uc.mem_write(desc, struct.pack('<III', 0, 0, val))
            h.uc.reg_write(REG.UC_ARM_REG_R0, desc)
            h.uc.reg_write(REG.UC_ARM_REG_SP, STACK + 0x7004)  # misaligned 4 mod 8 on purpose!
            h.uc.reg_write(REG.UC_ARM_REG_LR, STOP)
            h.uc.emu_start(h.watched_vars[vname], STOP, count=200_000)

        fire_watch('PC_OnV', 1)
        fire_watch('PC_FrmV', 2)
        fire_watch('PC_RatV', 2)
        fire_watch('PC_TrgV', 1)
        fire_watch('PC_DrvV', 1)
        self.assertEqual(h.field(P['on']), 1)
        self.assertEqual(h.field(P['keep_n']), 8)
        self.assertEqual(h.field(P['interval_us']), 100_000)
        self.assertEqual(h.field(P['trigger']), 1)
        self.assertEqual(h.field(P['all_cont']), 1)
        self.assertEqual(cstr(h.uc, row['value_ptr']), 'ON 8f/10f AEL')
        self.assertGreaterEqual(len(h.page_refreshes), 5)
        self.assertEqual(len(h.file_writes), 5)


class ABIRegistersAndIntegrity(unittest.TestCase):
    def test_callee_saved_regs_and_sp_preserved_on_all_seven_hooks(self):
        h = Harness(svc_version=5)
        h.run_entry()
        h.enable_precap(keep_n=6, all_cont=1)

        sentinels = {r: 0x44000000 + i for i, r in enumerate(CALLEE_SAVED)}
        # Keep r4 = HC_OBJ for frame hooks so [r4, #0x16] is a valid readable address!
        def check_regs(label, run_fn, *, r4_override=None):
            expected = dict(sentinels)
            if r4_override is not None:
                expected[REG.UC_ARM_REG_R4] = r4_override
            for r, val in expected.items():
                h.uc.reg_write(r, val)
            run_fn()
            for r, val in expected.items():
                got = h.uc.reg_read(r)
                self.assertEqual(got, val, f'{label} clobbered reg {r}: got {got:#x} != {val:#x}')
            sp = h.uc.reg_read(REG.UC_ARM_REG_SP)
            self.assertIn(sp, (STACK + 0x2000, STACK + 0x4000, STACK + 0x6000),
                          f'{label} shifted SP to {sp:#x}')

        check_regs('stub_a idle', lambda: h.frame(site=SITE_A, job=1), r4_override=HC_OBJ)
        check_regs('stub_b idle', lambda: h.frame(site=SITE_B, job=2), r4_override=HC_OBJ)
        check_regs('disp S1', lambda: h.press(4))
        check_regs('stub_a active', lambda: h.frame(site=SITE_A, job=3), r4_override=HC_OBJ)
        check_regs('stub_b active', lambda: h.frame(site=SITE_B, job=4), r4_override=HC_OBJ)
        check_regs('mute active', lambda: h.sound_post())
        check_regs('flicker active', lambda: h.osd_cap_update())
        check_regs('disp S1 OFF', lambda: h.press(5))
        check_regs('stub_b draining', lambda: h.frame(site=SITE_B, job=5), r4_override=HC_OBJ)
        check_regs('hc_end draining', lambda: h.hc_end())
        check_regs('mute idle', lambda: h.sound_post())
        check_regs('flicker idle', lambda: h.osd_cap_update())
        check_regs('cont_mode reroute', lambda: h.cont_speed_is_high(drive_mode=1))
        check_regs('cont_mode stock', lambda: h.cont_speed_is_high(drive_mode=0))

    def test_code_integrity_and_ui_set_works_after_capturing_frames(self):
        """Directly catches all 3 v0.1.4 critical bugs: OFFS_STATE, r5 clobber, PC_ROW_OFF."""
        h = Harness(svc_version=5, with_ui_bin=False)
        h.run_entry()
        code_end = h.info['state_block_off']
        # Snapshot every byte from header start up to precap_state (excluding pc_cfg_blob).
        snap_before_cfg = bytes(h.uc.mem_read(BLOCK, B.PC_CFG_FILE_OFF))
        snap_code = bytes(h.uc.mem_read(BLOCK + B.PC_CFG_FILE_OFF + B.PC_CFG_SIZE,
                                        code_end - (B.PC_CFG_FILE_OFF + B.PC_CFG_SIZE)))

        # Turn ON through the real fallback UI setter, capture 10 frames (evicts ring), commit, repeat.
        self.assertEqual(h.call_row_set(0, 1), 0)
        h.press(4)
        for j in range(1, 11):
            self.assertFalse(h.frame(job=j))
        h.press(6)
        self.assertEqual(h.field(P['committed']), 6)

        h.press(4)
        for j in range(11, 17):
            self.assertFalse(h.frame(job=j))
        h.press(5)
        h.hc_end()

        # Verify ZERO code bytes (ARM entry, stubs, or Thumb C blob) were modified!
        self.assertEqual(bytes(h.uc.mem_read(BLOCK, B.PC_CFG_FILE_OFF)), snap_before_cfg)
        self.assertEqual(
            bytes(h.uc.mem_read(BLOCK + B.PC_CFG_FILE_OFF + B.PC_CFG_SIZE,
                                code_end - (B.PC_CFG_FILE_OFF + B.PC_CFG_SIZE))),
            snap_code,
            'code bytes were corrupted by ring/UI activity!',
        )

        # Call UI toggle OFF then ON *after* capturing frames!
        self.assertEqual(h.call_row_set(0, 0), 0)
        self.assertEqual(h.field(P['on']), 0)
        self.assertEqual(h.call_row_set(0, 1), 0)
        self.assertEqual(h.field(P['on']), 1)


class Behaviour(unittest.TestCase):
    def setUp(self):
        self.h = Harness(svc_version=5)
        self.h.run_entry()

    def test_off_by_default_s1_does_nothing(self):
        self.h.press(4)
        self.assertEqual(self.h.field(P['state']), 0)
        self.assertEqual(self.h.field(P['inj']), 0)

    def test_dynamic_ring_depth_and_cadence_fifo_commit(self):
        for keep_n, interval in ((4, 250_000), (6, 167_000), (8, 100_000), (10, 55_000)):
            h = Harness(svc_version=5)
            h.run_entry()
            h.enable_precap(keep_n=keep_n, interval_us=interval)
            h.tick_step = interval + 1_000
            h.press(4)
            self.assertEqual(h.field(P['state']), 1)
            # Push keep_n + 2 frames -> 2 evictions, newest keep_n retained.
            total = keep_n + 2
            for j in range(1, total + 1):
                self.assertFalse(h.frame(job=j))
            self.assertEqual(h.field(P['n']), keep_n)
            self.assertEqual(h.field(P['evicted']), 2)

            # Test in-interval replacement drops previous newest slot.
            h.tick_step = 1_000
            self.assertFalse(h.frame(job=total + 1))
            self.assertEqual(h.field(P['n']), keep_n)
            self.assertEqual(h.field(P['dropped']), 1)

            h.press(6)
            self.assertEqual(h.field(P['state']), 0)
            self.assertEqual(h.field(P['committed']), keep_n)
            self.assertEqual(h.field(P['last_commit']), keep_n)
            self.assertGreater(h.field(P['commit_ts']), 0)
            expected_ids = list(range(3, total)) + [total + 1]
            self.assertEqual([jid for _yuv, jid in h.enqueued_frames], expected_ids)
            # Post-S2 burst frame passes straight through!
            self.assertTrue(h.frame(job=20))

    def test_session_keep_n_latched_mid_session(self):
        self.h.enable_precap(keep_n=6)
        self.h.press(4)
        self.assertEqual(self.h.field(P['sess_keep_n']), 6)
        for j in range(1, 7):
            self.h.frame(job=j)
        # Mutate P_KEEP_N mid-session -> abandon must still drop all 6 latched slots!
        self.h.set_field(P['keep_n'], 4)
        self.h.press(5)
        self.assertEqual(self.h.field(P['abandoned']), 6)
        self.assertEqual(sorted(self.h.job_drops), [1, 2, 3, 4, 5, 6])

    def test_frame0_defer_drop_prevents_null_deref(self):
        self.h.enable_precap()
        self.h.press(4)
        self.h.press(5)                               # enters PRE_DRAINING (movrec_state=0x11)
        self.assertEqual(self.h.field(P['state']), 2)
        # Frame 0 arrives ([r4, #0x16] == 0): MUST defer drop, NOT call F_DROPJB!
        self.assertFalse(self.h.frame(job=1, frame0=True))
        self.assertEqual(self.h.job_drops, [])
        self.assertEqual(self.h.field(P['defer_drop']), 1)
        self.assertEqual(self.h.field(P['defer_hits']), 1)
        self.assertEqual(self.h.uc.reg_read(REG.UC_ARM_REG_R0), 1)
        # Frame 1 arrives ([r4, #0x16] == 1): flushes deferred job 1 AND drops job 2!
        self.assertFalse(self.h.frame(job=2, frame0=False))
        self.assertEqual(self.h.job_drops, [1, 2])
        self.assertEqual(self.h.field(P['defer_drop']), 0xFFFFFFFF)

        # Also verify SITE_E flushes P_DEFER_DROP if no frame 1 ever arrived!
        self.h.hc_end()
        self.h.press(4)
        self.h.press(5)
        self.h.frame(job=3, frame0=True)
        self.assertEqual(self.h.field(P['defer_drop']), 3)
        self.h.hc_end()
        self.assertEqual(self.h.job_drops, [1, 2, 3])
        self.assertEqual(self.h.field(P['defer_drop']), 0xFFFFFFFF)
        self.assertEqual(self.h.field(P['state']), 0)

    def test_three_state_af_never_locked_no_stale_swallow(self):
        self.h.enable_precap()
        self.h.movrec_state = 0x02                    # WAIT_AF (AF never locked)
        self.h.press(4)
        self.h.press(5)                               # release before AF lock
        self.assertEqual(self.h.field(P['state']), 0, 'WAIT_AF release must go to IDLE, not DRAINING')
        # Subsequent direct S2 full press keeps frame 1!
        self.h.press(6)
        self.assertTrue(self.h.frame(job=1), 'first frame must NOT be lost!')

    def test_three_state_draining_drops_multiple_inflight_and_hc_end_closes(self):
        self.h.enable_precap()
        self.h.press(4)
        for j in (1, 2, 3):
            self.assertFalse(self.h.frame(job=j))
        self.h.press(5)
        self.assertEqual(self.h.field(P['state']), 2)
        self.assertEqual(self.h.field(P['abandoned']), 3)
        # 2 in-flight frames arrive during DRAINING -> BOTH dropped!
        self.assertFalse(self.h.frame(job=4))
        self.assertFalse(self.h.frame(job=5))
        self.assertEqual(self.h.field(P['dropped']), 2)
        self.assertEqual(self.h.enqueued_frames, [])
        # SITE_E (HIGHCONT_end RawStop) transitions DRAINING -> IDLE!
        self.h.hc_end()
        self.assertEqual(self.h.field(P['state']), 0)
        self.assertEqual(self.h.field(P['hc_ends']), 1)
        self.assertEqual(len(self.h.rawstops), 1)

    def test_s1_on_while_draining_stays_draining_in_highcont_but_s2_clears(self):
        self.h.enable_precap()
        self.h.press(4)
        self.h.press(5)
        self.assertEqual(self.h.field(P['state']), 2)
        # Quick re-S1 while still in HIGHCONT (0x11) stays DRAINING!
        self.h.movrec_state = 0x11
        self.h.press(4)
        self.assertEqual(self.h.field(P['state']), 2)
        self.assertFalse(self.h.frame(job=1))
        # Direct S2 ON clears DRAINING -> IDLE unconditionally!
        self.h.press(6)
        self.assertEqual(self.h.field(P['state']), 0)
        self.assertTrue(self.h.frame(job=2))

    def test_timeout_enters_draining_without_double_counting_abandoned(self):
        self.h.enable_precap(timeout_us=10_000_000)
        self.h.press(4)
        self.assertFalse(self.h.frame(job=1))
        self.assertFalse(self.h.frame(job=2))
        self.h.tick_step = 11_000_000                 # 11 s > 10 s timeout
        self.assertFalse(self.h.frame(job=3))
        self.assertEqual(self.h.field(P['tmof']), 1)
        self.assertEqual(self.h.field(P['state']), 2) # PRE_DRAINING
        self.assertEqual(self.h.field(P['abandoned']), 2, 'only ring frames in P_ABANDONED')
        self.assertEqual(self.h.field(P['dropped']), 1, 'arriving frame counted in P_DROPPED')
        self.assertEqual(self.h.enqueued_keys, [(KEYMON_OBJ, 7)])

    def test_zero_leak_silence_and_18hz_flicker_skip(self):
        self.h.enable_precap()
        self.assertTrue(self.h.sound_post())
        self.assertTrue(self.h.osd_cap_update())

        self.h.press(4)                               # PRE_ACTIVE
        self.assertFalse(self.h.sound_post())
        self.assertFalse(self.h.osd_cap_update())

        self.h.press(5)                               # PRE_DRAINING: STILL silent & flicker-suppressed!
        self.assertEqual(self.h.field(P['state']), 2)
        self.assertFalse(self.h.sound_post())
        self.assertFalse(self.h.osd_cap_update())

        self.h.hc_end()                               # IDLE: immediately restored
        self.assertTrue(self.h.sound_post())
        self.assertTrue(self.h.osd_cap_update())
        self.assertEqual(self.h.field(P['muted']), 2)
        self.assertEqual(self.h.field(P['played']), 2)
        self.assertEqual(self.h.field(P['flicker_skip']), 2)

    def test_cine_single_shot_and_uninit_guards_refuse(self):
        self.h.enable_precap()
        self.h.is_cine = 1
        self.h.press(4)
        self.assertEqual(self.h.field(P['state']), 0)
        self.assertEqual(self.h.field(P['gate']), 0x200)

        self.h.is_cine = 0
        self.h.kind = 0                               # Single shot
        self.h.press(4)
        self.assertEqual(self.h.field(P['state']), 0)
        self.assertEqual(self.h.field(P['gate']), 0x100)

        self.h.kind = 9
        self.h.uc.mem_write(KIND_GUARDS[0], struct.pack('<I', 0))
        self.h.press(4)
        self.assertEqual(self.h.field(P['state']), 0)
        self.assertEqual(self.h.field(P['gate']), 0x300)

    def test_play_menu_mode_keys_auto_abort_active_precap(self):
        for abort_key in (8, 0x0A, 0x28):             # PLAY, MENU, MODE
            h = Harness(svc_version=5)
            h.run_entry()
            h.enable_precap()
            h.press(4)
            h.frame(job=1)
            h.dispatched.clear()
            h.press(abort_key)
            self.assertEqual(h.field(P['state']), 2)
            self.assertEqual(h.field(P['abandoned']), 1)
            self.assertEqual(h.dispatched, [7, abort_key])

    def test_ael_trigger_mode(self):
        self.h.enable_precap(trigger=1)               # AEL trigger
        # S1 ON must pass through without arming!
        self.h.press(4)
        self.assertEqual(self.h.field(P['state']), 0)
        self.assertEqual(self.h.dispatched, [4])

        # AEL ON (0x24) dispatches [0x24, 4, 6] and arms!
        self.h.dispatched.clear()
        self.h.press(0x24)
        self.assertEqual(self.h.field(P['state']), 1)
        self.assertEqual(self.h.dispatched, [0x24, 4, 6])
        for j in (1, 2, 3):
            self.assertFalse(self.h.frame(job=j))

        # S2 ON commits ring!
        self.h.dispatched.clear()
        self.h.press(6)
        self.assertEqual(self.h.field(P['state']), 0)
        self.assertEqual(self.h.field(P['committed']), 3)
        self.assertEqual(self.h.dispatched, [6])

        # AEL ON then AEL OFF (0x25) cancels with [7, 5, 0x25]!
        self.h.press(0x24)
        self.h.frame(job=4)
        self.h.dispatched.clear()
        self.h.press(0x25)
        self.assertEqual(self.h.field(P['state']), 2)
        self.assertEqual(self.h.dispatched, [7, 5, 0x25])

        # AEL timeout releases BOTH S2 (7) and synthetic S1 (5)!
        self.h.hc_end()
        self.h.enqueued_keys.clear()
        self.h.press(0x24)
        self.h.frame(job=5)
        self.h.tick_step = 31_000_000
        self.assertFalse(self.h.frame(job=6))
        self.assertEqual(self.h.field(P['state']), 2)
        self.assertEqual(self.h.enqueued_keys, [(KEYMON_OBJ, 7), (KEYMON_OBJ, 5)])

    def test_all_cont_mode_at_site_c(self):
        # Default P_ON=0 -> runs stock continuation (returns 0).
        self.assertEqual(self.h.cont_speed_is_high(drive_mode=1), 0)
        self.assertEqual(len(self.h.cont_stock_hits), 1)

        # P_ON=1, P_ALL_CONT=0 -> still stock.
        self.h.enable_precap(all_cont=0)
        self.assertEqual(self.h.cont_speed_is_high(drive_mode=1), 0)
        self.assertEqual(len(self.h.cont_stock_hits), 2)

        # P_ON=1, P_ALL_CONT=1, drive_mode=1 (Continuous) -> returns 1 directly!
        self.h.enable_precap(all_cont=1)
        self.assertEqual(self.h.cont_speed_is_high(drive_mode=1), 1)
        self.assertEqual(self.h.field(P['cont_reroute']), 1)
        self.assertEqual(len(self.h.cont_stock_hits), 2)

        # Single shot (drive_mode=0) -> still stock even when P_ALL_CONT=1!
        self.assertEqual(self.h.cont_speed_is_high(drive_mode=0), 0)
        self.assertEqual(len(self.h.cont_stock_hits), 3)

    def test_reused_job_slot_is_not_touched(self):
        self.h.enable_precap()
        self.h.press(4)
        self.h.frame(job=1)
        self.h.uc.mem_write(job_addr(1) + 0x10FC, struct.pack('<I', 0x99))
        self.h.press(5)
        self.assertEqual(self.h.refunds, [])
        self.assertEqual(self.h.job_drops, [])


if __name__ == '__main__':
    unittest.main()
