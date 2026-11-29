#!/usr/bin/env python3
"""The QS container (stage 1) on the real ARM bytes, offline.

The real v4 core (LOADER.BIN with the fpSup page) loads the real
QSContainer_v0.1.0.BIN and the real QSTest client through the real AutoRun
loader, against the real firmware image (out/MAIN_c0000000.bin).  Real
firmware code that runs: the converter (FUN_c058c4d0, FUN_c06c7bc0 /
FUN_c06c7b28 / FUN_c06d0fa0 / FUN_c06ce6f0, the stock vtable functions),
FUN_c0088660 from the save's call site, the core's string resolve hook, the
uishare file-redirect handler (installed by fpui_stock), the call sites of the
four hooks.

Python models (declared, not the firmware): the UI app (uishare/tab/test_ft6:
reader, page entries, variable posts), the settings getters C0057AE8 /
C0058340 / FUN_c0061b08, FUN_c05666a0 (the QS state object), the headphone
setter FUN_c0062bb0 (counted), the body of FUN_c05d90f0 after its first
instruction (returns 0x77), the guard pair, memcpy, checksum, the file API.

The editor's GUI page build (objects, events, animations) cannot be run
offline (research/ui/tools/nbu_probe stops before element construction), so the
freeze regression is a data check of the page copy the camera code made:
re-derived from its bytes, every tile's event range, interval and the three
clips are evaluated at each new id's frame with the playback model in
editor_data.Prop (hold / linear), and the same model on the stock page shows
the failure (name 'xxxx', list row 90).

    cd projects/qs-container && python3 -B -m unittest test_qsct
    python3 -B test_qsct.py --mutate        # every mutant must fail a test
"""
import os
import pathlib
import struct
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from unittest.mock import patch

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(HERE / 'icons'), str(HERE / 'testclient'), str(ROOT / 'fpSup/loader-v4')]
import build_qsct as Q                      # noqa: E402
import build_qstest as QT                   # noqa: E402
import editor_data as E                     # noqa: E402
OBJ_BASE = 30000                            # v0.3.6 .. 0.0.15test: the editor title objects' ids
import qs_page_data as QP                   # noqa: E402
import test_ui_v4 as U                      # noqa: E402

import testcache as TC                     # noqa: E402  (test-only caches; README "Testing")

T = U.T
T3 = T.T3
F6 = U.F6
T3.IMAGE = TC.image_once(T3.IMAGE)          # every camera boot reads the image: once per process
T.V3.autorun = TC.memo(T.V3.autorun)        # every camera boot spawns build_autorun.py: once per process
_U_BUILT = getattr(U.built, '_tc_orig', U.built)


def _u_built():
    """the v4 core, FPSUP.BIN and SUPMGR (test_ui_v4.built), from the test cache"""
    if not U._cache:
        U._cache.update(TC.cached('ui_v4', _U_BUILT))
    return U._cache


_u_built._tc_orig = _U_BUILT
U.built = _u_built
IMG = T3.IMAGE.read_bytes() if T3.IMAGE.exists() else b''

CONV, CONV_VT, VT_STOCK = 0xC37B7724, 0xC37B7728, 0xC2DEAD7C
UI_TO_INT, INT_TO_UI = 0xC06C7BC0, 0xC06C7B28
SAVE_SITE, SAVE_STOCK, REC_SITE, REC_STOCK = 0xC0088C60, 0xEBFFFE7E, 0xC053DBF8, 0xEBEC8FC2
HP_SITE, HP_STOCK, HP_SET = 0xC0582AE8, 0xEBEB8030, 0xC0062BB0
LAY_SITE, LAY_STOCK, LAY_BODY = 0xC05D90F0, 0x4CF0E92D, 0xC05D90F4
FV_SITE = 0xC05E5BEC
QS_STATE = 0xC05666A0
STORE, IMG_A, SEL = 0xC31AE3B0, 0xC, 0xB19C
ARR = (0x23E8, 0x2700)
# the GUI event queue's pending-text arena (firmware, disassembled 2026-11-24): FUN_c055e0f0's queue object, the
# word in it that points at the buffer events are written to (FUN_c055e1e8), the arena's fill in that buffer and its
# size (FUN_c055ee50)
GUI_QUEUE, GUI_QUEUE_CUR, STRBUF_USED, STRBUF_MAX = 0xC378BF30, 0x2986C, 0x14C28, 0x400
STRBUF_AT = F6.FAKE + 0x20000          # the harness's stand-in for that buffer
F_SEEK, MEMCPY, CSUM, ASSERT = 0xC03661E0, 0xC0014DAC, 0xC00228D0, 0xC0011100
GUARD_ACQ, GUARD_REL, SETTINGS_GET, IS_CINE, QS_GET = 0xC0013090, 0xC00131E4, 0xC0057AE8, 0xC0058340, 0xC0061B08
QS_SET = 0xC0061AC8                       # FUN_c0061ac8(settings, internal, slot, 0): the stock 8-slot writer
# 0.0.8test: the call sites of the two 8-slot entries (tools/blscan.py, notes/QS_SLOT_TABLE_ACCESS.md §2/§3/§5).
# Replaced (QS-Share's table in CINE): seven reads and the editor's write.  Stock (Bei 2026-11-26): the QR export
# read / import write, reset defaults' 16 writes, the shell's read / write.
R_SITES = [0xC0580490, 0xC0580500, 0xC0471148, 0xC0473B40, 0xC0477938, 0xC048C7D8, 0xC04CB864]
W_SITE = 0xC04AC860
STOCK_R_SITES = [0xC053DBF8, 0xC0401CE4]
STOCK_W_SITES = [0xC053DB78, 0xC0401CBC] + [0xC04B480C + 0x14 * i for i in range(8)] + \
    [0xC04B48CC + 0x14 * i for i in range(8)]
SETTINGS = F6.FAKE + 0xA000
USERSET = F6.FAKE + 0xA100
QSOBJ = F6.FAKE + 0xB000                  # FUN_c05666a0's object; +0xBC = the focused tile's internal id
LAYOUT = F6.FAKE + 0xB400
FLASH = 0xC3E00000
REC_PARSE, REC_PARSE_STOCK, REC_BODY = 0xC05E6400, 0x4FF0E92D, 0xC05E6404
RCACHE, RCACHE_V2, RCACHE_V3 = 0xC37B7254, 0xC05663E8, 0xC0566498
QSLAY, QSTREE, QSCTX = F6.FAKE + 0xD000, F6.FAKE + 0xD100, F6.FAKE + 0xD200
PAGES = E.PAGES + ['QS_CINE']
NBU = 0xC18C0460
RESOLVE = 0xC05E5B58
# v0.2.1: the hint's value (QS state +0x44 -> vt +0x74) and its setter (FUN_c054dd38 -> vt +0x2C)
GUID_SITE, GUID_STOCK, APPVARS = 0xC0582DB4, 0xEBFFF155, 0xC054DD38
GVT, GUID_GET, AVOBJ, AVVT, GUID_SETV = (F6.FAKE + o for o in (0xB800, 0xB900, 0xB980, 0xB9C0, 0xBA00))
# 0.0.6test: the app variable object's getter (vt + 0x20 (obj, name, &value)): QS_FooterGuid1 read before ours
AV_GETV = F6.FAKE + 0xBA40
NAMES = ['MV_QSMENU_QS%d' % k for k in range(1, 9)]
STOCK_CINE = [struct.unpack_from('<2I', IMG, 0x2E431A4 + 8 * i) for i in range(51)] if IMG else []
CNAME, TNAME = Q.file_name(), QT.file_name()
CPATH = '\\fpSup\\' + CNAME
REC_WORDS = Q.REC_WORDS

_built = {}


def cblob():
    if 'c' not in _built:
        # the builder modules too: v0.3.6's title records come from editor_title.py, not qsct.c
        _built['c'] = TC.cached('qsct', Q.build, key=TC.file_key(
            Q.SOURCE, Q.N.__file__, *(HERE / f for f in ('build_qsct.py', 'editor_data.py', 'editor_title.py', 'qs_page_data.py',
                                                    'icons/build_icons.py'))))
    return _built['c']


def tblob(**kw):
    key = repr(sorted(kw.items()))
    if key not in _built:
        _built[key] = QT.build(**kw)
    return _built[key]


if T.Uc is not None:
    _ORIG_HOOK = T.Uc.hook_add

    def rom_hook(mu, kind, cb, *a, **kw):
        if kind == T.UC_HOOK_CODE and not a and not kw:
            kw = dict(begin=0xC0000000, end=0xC3FFFFFF)
        return _ORIG_HOOK(mu, kind, cb, *a, **kw)


class Cam(U.Cam):
    PAGE_ENTRIES = F6.FAKE + 0xC000

    def __init__(self, files, dirs, cine=True):
        with patch.object(T.Uc, 'hook_add', rom_hook):
            super().__init__(files, dirs)
        self.cine = cine
        self.created, self.copies, self.hp_sets, self.lay_bodies = [], [], [], 0
        self.qs_gets, self.qs_sets = [], []       # the stock getter's / writer's calls (declared models)
        for a, n in ((GUARD_ACQ, 'G_ACQ'), (GUARD_REL, 'G_REL'), (SETTINGS_GET, 'SET_GET'),
                     (IS_CINE, 'IS_CINE'), (QS_GET, 'QS_GET'), (F_SEEK, 'F_SEEK'), (MEMCPY, 'MEMCPY'),
                     (CSUM, 'CSUM'), (ASSERT, 'ASSERT'), (HP_SET, 'HP_SET'), (QS_STATE, 'QS_STATE'),
                     (QS_SET, 'QS_SET')):
            self.by_addr[a] = n
            if a in (HP_SET, QS_STATE):
                self.mu.mem_write(a, struct.pack('<I', 0xE12FFF1E))
        # FUN_c05d90f0 past its first instruction: movs r0, #0x77; pop.w {r4-r7, r10, r11, pc}
        self.mu.mem_write(LAY_BODY, bytes.fromhex('7720') + bytes.fromhex('bde8f08c'))
        self.by_addr[LAY_BODY] = 'LAY_BODY'
        at, names = self.PAGE_ENTRIES, self.PAGE_ENTRIES + 44 * len(PAGES)
        for i, page in enumerate(PAGES):
            _a, off, _n = E.O.resource_set(page)
            e = at + 44 * i
            self.mu.mem_write(e, bytes(44))
            self.mu.mem_write(names + 32 * i, page.encode() + b'\0')
            self.put(e + 4, names + 32 * i)
            self.put(e + 8, off)
        self.put(F6.READER + 0xA8, len(PAGES))
        self.put(F6.READER + 0xAC, at)
        self.mu.mem_write(QSOBJ, bytes(0x100))
        # the QS state's hint copy and the app variable object (declared models)
        self.guid_cur, self.guid_sets = 1, []
        self.set_at = []
        # 0.0.6test: the stock app variables the getter reads (declared: the value the stock code left)
        self.appvars, self.av_gets = {'QS_FooterGuid1': 1}, []
        for a, n in ((GUID_GET, 'GUID_GET'), (APPVARS, 'APPVARS'), (GUID_SETV, 'GUID_SETV'), (AV_GETV, 'AV_GETV')):
            self.mu.mem_write(a, struct.pack('<I', 0xE12FFF1E))
            self.by_addr[a] = n
        self.mu.mem_write(GVT, bytes(0x80))
        self.put(QSOBJ + 0x44, GVT)
        self.put(GVT + 0x74, GUID_GET)
        self.mu.mem_write(AVVT, bytes(0x40))
        self.put(AVOBJ, AVVT)
        self.put(AVVT + 0x2C, GUID_SETV)
        self.put(AVVT + 0x20, AV_GETV)
        # FUN_c05e6400 past its first instruction: the record is taken (Python),
        # then movs r0, #1; pop.w {r4-r11, pc}
        self.mu.mem_write(REC_BODY, bytes.fromhex('0120') + bytes.fromhex('bde8f08f'))
        self.by_addr[REC_BODY] = 'REC_BODY'
        self.parsed = []
        # the resource cache holds a parsed QS layout L (one reference)
        for a in (RCACHE_V2, RCACHE_V3):
            self.mu.mem_write(a, struct.pack('<I', 0xE12FFF1E))
        self.by_addr[RCACHE_V2], self.by_addr[RCACHE_V3] = 'RC_V2', 'RC_V3'
        self.rcache_calls = []
        self.mu.mem_write(RCACHE, bytes(0x40))
        self.mu.mem_write(QSLAY, bytes(0x40))
        self.mu.mem_write(QSTREE, bytes(0x40))
        self.mu.mem_write(QSCTX, bytes(0x900))
        self.put(RCACHE + 4, QSLAY)
        self.put(QSLAY + 0xC, QSTREE)
        self.put(QSLAY + 4, QSCTX)
        self.put(QSTREE + 0xC, 1)

    def _hook(self, mu, addr, size, data):
        name = self.by_addr.get(addr)
        r = [self.r(getattr(T3, 'UC_ARM_REG_R%d' % i)) for i in range(4)]
        if name == 'LAY_BODY':
            self.lay_bodies += 1
            return
        if name == 'REC_BODY':
            base, pos = self.w(r[0] + 0x24), self.w(r[0] + 4)
            a = (base + pos) & 0xFFFFFFFF
            n = struct.unpack('>I', bytes(mu.mem_read(a + 4, 4)))[0]
            self.parsed.append((base, pos, bytes(mu.mem_read(a, n))))
            self.put(r[0] + 4, pos + n)                       # the parser moves past it
            return
        if name in ('RC_V2', 'RC_V3'):
            self.rcache_calls.append((name, r[0]))
            if name == 'RC_V3' and r[0] == RCACHE:
                self.put(RCACHE + 4, 0)
            return self._ret(0)
        if name == 'G_ACQ':
            return self._ret(0 if self.w(r[0]) & 1 else 1)
        if name == 'G_REL':
            self.put(r[0], 1)
            return self._ret(0)
        if name == 'SET_GET':
            return self._ret(SETTINGS)
        if name == 'IS_CINE':
            return self._ret(1 if self.cine else 0)
        if name == 'QS_GET':
            assert r[0] == SETTINGS and r[1] < 8
            self.qs_gets.append((self.r(T3.UC_ARM_REG_LR), r[1]))
            return self._ret(self.slot(1 if self.cine else 0, r[1]))
        if name == 'QS_SET':                                # FUN_c0061ac8: the mode's set, slot r2 = r1
            assert r[0] == SETTINGS and r[2] < 8
            self.qs_sets.append((self.r(T3.UC_ARM_REG_LR), r[1], r[2]))
            self.set_slot(1 if self.cine else 0, r[2], r[1])
            return self._ret(0)
        if name == 'QS_STATE':
            return self._ret(QSOBJ)
        if addr == 0xC0593FE0:                                # POST_STR: texts longer than ft6's 256
            name, value = self.cstr(r[1]), self.cstr(r[2], 2048)
            if getattr(self, 'strbuf', None):
                # the firmware's pending-text arena (FUN_c055ee50, called from the enqueue FUN_c055e1e8 for a text
                # variable event): the text is copied at POST time into 0x400 bytes of the buffer events are being
                # written to; strlen + used > 0x400 -> "GUI_STRBUF_FULL" and the event is NOT queued.  gui_cycle()
                # is the GUI loop taking the buffer (used = 0).  Off unless a test calls strbuf_on().
                used, n = self.w(self.strbuf + STRBUF_USED), len(value.encode())
                if n + used > STRBUF_MAX:
                    self.dropped.append((name, value))
                    return self._ret(0)
                self.put(self.strbuf + STRBUF_USED, used + n + 1)
            self.posts.append((name, value))
            if name in self.vars:
                self.vars[name] = (self.vars[name][0], value)
            return self._ret(0)
        if name == 'GUID_GET':
            assert r[0] == QSOBJ + 0x3C
            return self._ret(self.guid_cur)
        if name == 'APPVARS':
            return self._ret(AVOBJ)
        if name == 'AV_GETV':
            assert r[0] == AVOBJ
            n = self.cstr(r[1])
            self.av_gets.append(n)
            self.put(r[2], self.appvars.get(n, 0))
            return self._ret(0)
        if name == 'GUID_SETV':
            assert r[0] == AVOBJ
            self.guid_sets.append((self.cstr(r[1]), r[2]))
            self.set_at.append((self.cstr(r[1]), self.lay_bodies))     # 0.0.12test: before / after the stock layout body
            self.guid_cur = r[2]
            return self._ret(0)
        if name == 'HP_SET':
            self.hp_sets.append((r[0], r[1], r[2]))
            return self._ret(0)
        if name == 'F_SEEK':
            self.fobj[r[0]][1] = r[1]
            return self._ret(1)
        if name == 'MEMCPY':
            self.copies.append((r[0], r[1], r[2]))
            mu.mem_write(r[0], bytes(mu.mem_read(r[1], r[2])))
            return self._ret(r[0])
        if name == 'CSUM':
            return self._ret(0x5A5A5A5A)
        if name == 'ASSERT':
            raise AssertionError('firmware assert ' + self.cstr(r[0]))
        if name == 'F_OPEN' and r[2] == 7:
            path = self.cstr(r[1])
            self.opened.append(path)
            if path not in self.written:
                if path not in self.files:
                    self.created.append(path)
                self.written[path] = self.files.get(path, b'')
            self.fobj[r[0]] = [path, 0]
            return self._ret(1)
        if name == 'F_READ' and self.fobj.get(r[0]) and self.fobj[r[0]][0] in self.written:
            path, pos = self.fobj[r[0]]
            got = self.written[path][pos:pos + r[2]]
            mu.mem_write(r[1], got)
            self.fobj[r[0]][1] += len(got)
            if r[3]:
                self.put(r[3], len(got))
            return self._ret(len(got))
        return super()._hook(mu, addr, size, data)

    # --- settings -----------------------------------------------------------
    def image(self):
        return STORE + (0x58D4 if self.mu.mem_read(STORE + SEL, 1)[0] else IMG_A)

    def slot(self, a, k):
        return self.w(self.image() + ARR[a] + 4 * k)

    def notify(self, var, value):
        """`var` changed to `value` by the PAGE (a keyEvent's / our page object's controlAppVariable), as the GUI tells
        its C subscriber.  0.0.7test: the firmware never calls a subscriber for a value the container posted itself
        (C0593F30 is queued and silent: README "子 QS", camera) -- a test that "notifies" the container's own last post
        is refused here, so no test can pass on that callback again."""
        own = [v for n, v in self.posts if n == var]
        if own and own[-1] == value:
            raise AssertionError(f'{var} = {value!r} is the container\'s own post: the firmware does not call back')
        return super().notify(var, value)

    def gui_events(self):
        """The GUI running our page objects' events on what the container posted (declared model; each link camera-
        shown elsewhere: page events fire on ints we post -- QSC_Arw / QSC_G / QSC_Go -- and a page write of QSC_Key
        reaches qc_key): every new QSC_Rt -> our retry object writes QSC_Key <- 7.  Returns the retries run."""
        run = 0
        while self.vars.get('QSC_Rt', (0, 0))[1] != getattr(self, '_rt_seen', 0):   # a change: the event runs
            self._rt_seen = self.vars['QSC_Rt'][1]
            self.notify('QSC_Key', 7)
            run += 1
            if run > 64:
                raise AssertionError('the retry never ends')
        return run

    def strbuf_on(self):
        """model the GUI's 0x400-byte pending-text arena from here on (see the POST_STR hook)"""
        self.strbuf, self.dropped = STRBUF_AT, []
        self.put(GUI_QUEUE + GUI_QUEUE_CUR, STRBUF_AT)
        self.put(STRBUF_AT + STRBUF_USED, 0)

    def gui_cycle(self):
        """the GUI loop drains the queue: the arena is empty again"""
        self.put(self.strbuf + STRBUF_USED, 0)

    def set_slot(self, a, k, v):
        self.put(self.image() + ARR[a] + 4 * k, v)

    def call(self, pc, r0=0, r1=0, r2=0, lr=T3.DONE, sp=T3.STACK - 0x1004, thumb=False):
        """test_v3.Camera.call, its 20 M instruction cap as a wall-clock cap (testcache.emu_start)"""
        mu = self.mu
        mu.reg_write(T3.UC_ARM_REG_SP, sp)
        for reg, v in ((T3.UC_ARM_REG_R0, r0), (T3.UC_ARM_REG_R1, r1), (T3.UC_ARM_REG_R2, r2)):
            mu.reg_write(reg, v & 0xFFFFFFFF)
        mu.reg_write(T3.UC_ARM_REG_LR, lr)
        try:
            TC.emu_start(mu, pc | (1 if thumb else 0), T3.DONE, 20_000_000)
        finally:
            if self.error:
                raise self.error
        return self.r(T3.UC_ARM_REG_R0), self.r(T3.UC_ARM_REG_SP)

    def run(self, pc, until, **regs):
        from unicorn import arm_const
        from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_LR
        self.mu.reg_write(UC_ARM_REG_SP, T3.STACK - 0x1000)
        self.mu.reg_write(UC_ARM_REG_LR, T3.DONE)
        for k, v in regs.items():
            self.mu.reg_write(getattr(arm_const, 'UC_ARM_REG_' + k.upper()), v & 0xFFFFFFFF)
        try:
            TC.emu_start(self.mu, pc, until, 50_000_000)
        finally:
            if self.error:
                raise self.error
        assert self.r(T3.UC_ARM_REG_PC) == until, hex(self.r(T3.UC_ARM_REG_PC))
        return self.r(T3.UC_ARM_REG_R0)

    def to_int(self, ui):
        return self.call(UI_TO_INT, r0=CONV, r1=ui)[0]

    def to_ui(self, internal):
        return self.call(INT_TO_UI, r0=CONV, r1=internal)[0]

    def layout(self):
        """A screen change: FUN_c05d90f0(layout) entered at its first word."""
        r0, sp = self.call(LAY_SITE, r0=LAYOUT, thumb=True, sp=T3.STACK - 0x1004)
        assert sp == T3.STACK - 0x1004 and r0 == 0x77, (hex(r0), hex(sp))
        return r0

    def save(self):
        hdr, pair = F6.FAKE + 0xA200, F6.FAKE + 0xA280
        self.mu.mem_write(FLASH, bytes(0x4F00))
        self.put(USERSET + 0x48, pair)
        self.put(pair, hdr)
        self.put(pair + 4, FLASH)
        self.put(hdr + 8, 0xE)
        self.put(hdr + 0x10, 0x4F00)
        self.copies.clear()
        self.run(SAVE_SITE, SAVE_SITE + 4, r0=USERSET, r1=STORE + IMG_A, r4=STORE)
        assert self.copies == [(FLASH, STORE + IMG_A, 0x4F00)], self.copies
        return bytes(self.mu.mem_read(FLASH, 0x4F00))

    def rec_read(self, k):
        return self.run(REC_SITE, REC_SITE + 4, r0=SETTINGS, r1=k)

    def site_read(self, site, k):
        """A stock caller of FUN_c0061b08 at its `bl` (site): slot k, what comes back"""
        return self.run(site, site + 4, r0=SETTINGS, r1=k)

    def site_write(self, site, v, k):
        """A stock caller of FUN_c0061ac8 at its `bl` (site): internal id v into slot k"""
        self.run(site, site + 4, r0=SETTINGS, r1=v, r2=k, r3=0)

    def hp(self, focused, volume=7):
        """The QS GUI's headphone callback at its setter call, the QS tile `focused`."""
        self.put(QSOBJ + 0xBC, focused)
        self.hp_sets.clear()
        self.run(HP_SITE, HP_SITE + 4, r0=SETTINGS, r1=volume, r2=1)
        return list(self.hp_sets)

    def guid(self, internal):
        """FUN_c0582da0 at its `bl FUN_c057f310(id)`: the QS GUI's QS_QSMode callback, +0xBC written."""
        self.put(QSOBJ + 0xBC, internal)
        self.run(GUID_SITE, GUID_SITE + 4, r0=internal)

    def block_of(self, name):
        return T.blocks(self)[name]

    def st(self):
        return self.block_of(CNAME) + cblob()[1]['state_off']

    def page_copy(self, i):
        """(address, bytes, FSPG header words) the runtime entry of page i now points at."""
        off = self.w(self.PAGE_ENTRIES + 44 * i + 8)
        a = 0xC18C0460 + off
        h = (a & ~3) - 128
        hdr = struct.unpack('<9I', bytes(self.mu.mem_read(h, 36)))
        return a, bytes(self.mu.mem_read(a, hdr[3])), hdr, off

    def csv(self, stock_addr):
        w = self.w(FV_SITE)
        hw1, hw2 = w & 0xFFFF, w >> 16
        s = (hw1 >> 10) & 1; j1 = (hw2 >> 13) & 1; j2 = (hw2 >> 11) & 1
        off = s << 24 | (1 ^ (j1 ^ s)) << 23 | (1 ^ (j2 ^ s)) << 22 | (hw1 & 0x3FF) << 12 | (hw2 & 0x7FF) << 1
        if s:
            off |= 0xFE000000
        entry = self.w((FV_SITE + 4 + off + 4) & 0xFFFFFFFF)
        _code, ent, tw = E.O.handler()
        table = self.w(entry - ent + tw)
        for i in range(self.w(table + 8)):
            if self.w(table + 16 + 12 * i) == stock_addr:
                return bytes(self.mu.mem_read(self.w(table + 20 + 12 * i), self.w(table + 24 + 12 * i)))
        return None


# struct st (qsct.c) field offsets
ST_N = 32
ST_FIELDS = ['magic', 'result', 'phase', 'freeze']
FN_BYTES = 36


def stw(cam, off):
    return cam.w(cam.st() + off)


def st_word(cam, name):
    return stw(cam, 4 * ST_FIELDS.index(name))


# counters after the converter block: struct st layout
_AFTER_FN = 56 + FN_BYTES * 16
_CONV = _AFTER_FN + 4 * 8 + 4 * ((8 + 0x55C) // 4) + 4 * 2 * 96
_HOOKS = _CONV + 4 * 5
_REC = _HOOKS + 4 * (16 * 4 + 16 + 2)
_LAST = _REC
_CNT = _LAST + 4 * 16
COUNTERS = {n: _CNT + 4 * i for i, n in enumerate(
    ['saves', 'sanitized', 'rec_hits', 'hp_blocks', 'restored', 'stale', 'orphans',
     'writes', 'write_fails', 'write_why', 'busy_skips', 'emitted'])}


def counter(cam, name):
    return stw(cam, COUNTERS[name])


def boot(sups, cine=True, prepare=None, files=None):
    b = U.built()
    vbin = b['vbin']
    fs = {'\\fpSup\\LOADER.BIN': vbin, U.UI_PATH: b['data'], U.SM_PATH: b['smdata']}
    ents = [('LOADER.BIN', 0x20, len(vbin)), ('UI', 0x10, 0)]
    for name, data in sups:
        fs['\\fpSup\\' + name] = data
        ents.append((name, 0x20, len(data)))
    fs.update(files or {})
    cam = Cam(fs, {'\\fpSup': ents}, cine=cine)
    if prepare:
        prepare(cam)
    cam.boot()
    return cam


def std(client=True, cfile=None, **kw):
    sups = [(CNAME, cfile or cblob()[0])]
    if client:
        sups.append((TNAME, tblob()))
    return boot(sups, **kw)


def ready(**kw):
    c = std(**kw)
    c.layout()
    return c


def cstr(cam, a):
    return bytes(cam.mu.mem_read(a, 64)).split(b'\0')[0].decode()


def csv_records(data):
    import csv
    import io
    rows = list(csv.reader(io.StringIO(data.decode('utf-8-sig'), newline='')))
    return rows[0], rows[1:]


def copy_tiles(page_bytes):
    """editor_data's tile finder on the bytes the camera made."""
    recs = E.records(page_bytes)
    objs = E.objects(page_bytes, recs)
    menu = next(i for i, (n, _p) in objs.items() if n == 'Menu01')
    icon_name = E.pool_offset('Icon01_CINE')
    out = []
    for k in range(1, 9):
        tile = E.children(objs, menu, f'QS{k}C')
        icon01 = E.children(objs, tile, 'Icon01')
        cine = E.children(objs, icon01, 'Icon01_CINE')
        index, string = E.children(objs, cine, 'index'), E.children(objs, cine, 'string')
        titles = [i for i, (n, p) in objs.items() if p == cine and n == 'String']       # v0.3.6 .. 0.0.15test
        var = E.pool_offset(f'MV_QSMENU_QS{k}')
        ev = [o for o, tag, s in recs if tag == E.T_EVENT and E.be(page_bytes, o + 24) == cine
              and E.be(page_bytes, o + 36) == var and page_bytes[o + 44] == 0x23]
        gr = [o for o, tag, s in recs if tag == E.T_GROUP and E.be(page_bytes, o + 24) == cine
              and E.be(page_bytes, o + 20) == icon_name]
        assert len(ev) == 1 and len(gr) == 1 and len(titles) <= 1
        pairs = QP.Model([page_bytes[o:o + sz] for o in (gr[0],) for sz in (E.be(page_bytes, o + 4),)],
                         E.pool_str).groups[cine][0]['pairs']
        title = E.clip_of(page_bytes, recs, titles[0], 2) if titles else None
        out.append(dict(upper=struct.unpack_from('>f', page_bytes, ev[0] + 45)[0],
                        title=title, title_played=bool(titles) and (titles[0], 2) in pairs,
                        end=E.be(page_bytes, gr[0] + 36),
                        icon=E.clip_of(page_bytes, recs, cine, 2), row=E.clip_of(page_bytes, recs, index, 3),
                        text=E.clip_of(page_bytes, recs, string, 2),
                        default_text=None))
    return recs, objs, out


def page_build_state(tile, ui):
    """What tile `tile` holds after its page is built with MV_QSMENU_QSn = ui:
    the event fires only inside its range; otherwise the static first values
    stay (drawText 'xxxx', index.position_x 90.0) -- QS_EDITOR_ID_PATHS.md §1.1."""
    if ui > tile['upper']:
        return {'fired': False, 'text': 'xxxx', 'row': 90.0}
    t = Fraction(ui * 100, 3)
    t = min(t, tile['end'])
    out = {'fired': True, 'text': tile['text'].prop('text', 0).value_at(t),
            'row': tile['row'].prop('position', 0).value_at(t),
            'image': tile['icon'].prop('image').value_at(t),
            'rect': tile['icon'].prop('rect', 2).value_at(t),
            'size': tile['icon'].prop('size', 0).value_at(t),
            'pos': tile['icon'].prop('position', 0).value_at(t)}
    if tile.get('title') is not None:                                  # v0.3.6: played by the same group
        out['title'] = tile['title'].prop('text', 0).value_at(t) if tile['title_played'] else None
    return out


def IMG_WORD(a):
    return struct.unpack_from('<I', IMG, a - 0xC0000000)[0]


def f32(w):
    return struct.unpack('<f', struct.pack('<I', w))[0]


SKIP = unittest.skipIf(T.Uc is None or not IMG, 'needs unicorn and out/MAIN_c0000000.bin; skipped = unverified')


@SKIP
class Registration(unittest.TestCase):
    def test_entry_installs_and_journals_every_site(self):
        c = std()
        self.assertEqual(st_word(c, 'magic'), 0x4E555251)
        self.assertEqual(st_word(c, 'result'), 0)
        self.assertEqual(st_word(c, 'phase'), 0)                     # not collected yet
        j = {a: d for a, n, d in c.journal()}
        # 0.0.8test: + the table's seven read sites and the editor's write site; C6's QR read site (REC_SITE) is
        # no longer claimed (Bei 2026-11-26: the QR export reads the user's stock settings)
        sites = [(SAVE_SITE, SAVE_STOCK), (HP_SITE, HP_STOCK), (LAY_SITE, LAY_STOCK), (CONV_VT, VT_STOCK)] + \
            [(a, IMG_WORD(a)) for a in R_SITES + [W_SITE]]
        for site, stock in sites:
            self.assertEqual(j[site], struct.pack('<I', stock), hex(site))
            self.assertNotEqual(c.w(site), stock, hex(site))
        for site in [REC_SITE] + STOCK_R_SITES + STOCK_W_SITES:
            self.assertNotIn(site, j, hex(site))
            self.assertEqual(c.w(site), IMG_WORD(site), hex(site))
        c.power_off()
        for site, stock in sites:
            self.assertEqual(c.w(site), stock, hex(site))

    def test_nothing_new_before_collection(self):
        c = std()
        self.assertEqual(c.to_int(49), 0)                            # no pairs yet: 49 is unknown
        self.assertEqual(c.to_int(20), 21)
        self.assertIsNone(c.csv(E.CSVS[0][1]))                         # the handler is in, our rows are not
        self.assertEqual(c.w(Cam.PAGE_ENTRIES + 8), E.O.resource_set('Y2_3C')[1])

    def test_first_layout_load_collects_the_client(self):
        c = ready()
        self.assertEqual(st_word(c, 'phase'), 2)
        self.assertEqual(st_word(c, 'freeze'), 0)
        self.assertEqual(stw(c, ST_N), 2)
        self.assertEqual(c.lay_bodies, 1)                            # the stock layout load still ran
        self.assertEqual([c.to_int(u) for u in (49, 50, 51)], [54, 55, 0])
        self.assertEqual([c.to_ui(i) for i in (54, 55, 56)], [49, 50, 0])
        for internal, ui in STOCK_CINE:
            self.assertEqual(c.to_int(ui), next(i for i, u in STOCK_CINE if u == ui))
        c.layout()                                                   # once only
        self.assertEqual(c.lay_bodies, 2)
        self.assertEqual(stw(c, ST_N), 2)

    def test_load_order_does_not_matter(self):
        early = QT.build(sup_id='QSTA')                              # 'AAQSTest' loads before the container
        c = boot([('AAQSTest_v0.1.0.BIN', early), (CNAME, cblob()[0])])
        c.layout()
        a = [c.csv(E.CSVS[0][1])]
        d = ready()
        b = [d.csv(E.CSVS[0][1])]
        self.assertEqual(stw(c, ST_N), 2)
        self.assertEqual(a, b)

    def test_two_clients_in_load_order(self):
        other = QT.build(funcs=[('X', 'Other X', 'menu_wb')], sup_id='QSTB')
        c = boot([(CNAME, cblob()[0]), (TNAME, tblob()), ('ZOther_v0.1.0.BIN', other)])
        c.layout()
        _h, rows = csv_records(c.csv(E.CSVS[0][1]))
        self.assertEqual([r[1:4] for r in rows[32:]], [['49', 'menu_crop', 'QS Test A'],
                                                       ['50', 'menu_lock', 'QS Test B'],
                                                       ['51', 'menu_wb', 'Other X']])

    def test_bad_functions_are_refused_one_by_one(self):
        bad = QT.build(funcs=[('A', '1234', 'menu_crop'), ('B', 'Comma,No', 'menu_crop'),
                              ('C', 'Good', 'menu_nope'), ('C', 'Dup', 'menu_crop'), ('', 'NoName', None)])
        c = boot([(CNAME, cblob()[0]), (TNAME, bad)])
        c.layout()
        self.assertEqual(stw(c, ST_N), 1)
        _h, rows = csv_records(c.csv(E.CSVS[0][1]))
        self.assertEqual([r[1:4] for r in rows[32:]], [['49', 'menu_crop', 'Good']])   # unknown icon: default
        self.assertEqual(stw(c, 44), 4)                              # st.bad

    def test_seventeen_functions_take_sixteen(self):
        many = QT.build(funcs=[(f'F{i}', f'Fn {i}', 'menu_crop') for i in range(16)])
        more = QT.build(funcs=[('Z', 'Extra', 'menu_crop')], sup_id='QSTZ')
        c = boot([(CNAME, cblob()[0]), (TNAME, many), ('ZMore_v0.1.0.BIN', more)])
        c.layout()
        self.assertEqual(stw(c, ST_N), 16)
        self.assertEqual(stw(c, 40), 1)                              # st.full
        self.assertEqual(c.to_int(64), 69)
        self.assertEqual(c.to_int(65), 70)                           # the QS page's first sub-item tile
        self.assertEqual(c.to_int(73), 0)

    def test_a_page_that_is_not_the_stock_bytes_is_not_edited(self):
        """The edit list carries the stock word at each place it changes: a page
        that differs (another firmware, someone's in-place edit) gets nothing,
        and then no function is offered at all."""
        _a, off, _n = E.O.resource_set('Y2_3C')
        pos = next(e[0] for e in E.page_edits('Y2_3C') if e[1] == E.K_SET_END)
        addr = _a + pos + 3                                          # 1600 -> 1600 ^ 0x40

        def poke(cam):
            v = cam.mu.mem_read(addr, 1)[0]
            cam.mu.mem_write(addr, bytes([v ^ 0x40]))
        c = std(prepare=poke)
        c.layout()
        self.assertEqual(st_word(c, 'freeze'), 3)
        self.assertEqual(stw(c, ST_N), 0)
        self.assertEqual(c.w(Cam.PAGE_ENTRIES + 8), off)
        self.assertEqual(c.to_int(49), 0)
        self.assertIsNone(c.csv(E.CSVS[0][1]))

    def test_zqs_on_the_card_stands_the_container_down(self):
        zqs = QT.build(funcs=[('T', 'Touch', None)], sup_id='QSN1')
        c = boot([(CNAME, cblob()[0]), (TNAME, tblob()), ('ZQS.BIN', zqs)])
        c.layout()
        self.assertEqual((st_word(c, 'phase'), st_word(c, 'freeze')), (3, 1))
        self.assertEqual(c.to_int(49), 0)
        self.assertEqual(c.w(Cam.PAGE_ENTRIES + 8), E.O.resource_set('Y2_3C')[1])
        _h, rows = csv_records(c.csv(E.CSVS[0][1]) or E.O.at(IMG, E.CSVS[0][1], E.CSVS[0][2]))
        self.assertEqual(len(rows), 32)

    def test_api_answers_the_ids(self):
        c = ready()
        api = c.callsvc('find', Q.B._id('QSCT') if hasattr(Q.B, '_id') else 0x54435351)
        self.assertEqual(c.w(api), 0x31415351)
        fn = c.w(api + 8)
        name = F6.FAKE + 0xB800
        c.mu.mem_write(name, b'B\0')
        self.assertEqual(c.call(fn & ~1, r0=api, r1=Q.B._id('QSTS'), r2=name, thumb=bool(fn & 1))[0], 50)
        c.mu.mem_write(name, b'Q\0')
        self.assertEqual(c.call(fn & ~1, r0=api, r1=Q.B._id('QSTS'), r2=name, thumb=bool(fn & 1))[0], 0xFFFFFFFF)


@SKIP
class Header(unittest.TestCase):
    def test_header_display_name_and_file_name(self):
        # 0.2.1..0.3.8 shipped the display name 'font_menu_SB_kigou_09': the glyph loop reused build()'s `name`
        b, info = cblob()
        hdr = struct.unpack_from('<12I', b)
        self.assertEqual(hdr[5].to_bytes(4, 'little'), b'QSCT')            # 2026-11-07: renamed, sup_id kept
        name = b[hdr[11]:b.index(b'\0', hdr[11])].decode()
        self.assertEqual(name, Q.N.display('QSCT'))
        self.assertEqual(name, 'QS-Share')
        self.assertNotIn('font_', name)
        self.assertEqual(Q.file_name(), 'QS-Share_v%s.BIN' % Q.N.version('QSCT'))
        self.assertEqual(info['file'], Q.file_name())
        self.assertEqual(hdr[6], Q.HEADER_VERSION)
        # an explicit name still wins (test clients build the container under another name)
        b2, _ = Q.build(name='QSC-X')
        self.assertEqual(b2[struct.unpack_from('<I', b2, 44)[0]:].split(b'\0')[0], b'QSC-X')


class OwnImages(unittest.TestCase):
    def test_pack_in_the_go_file(self):
        """0.0.14test: the go FT4S file carries QS-Share's own images as its image pack (fpui_install loads it before
        the page pack): an NBR pack with exactly build_icons.IMAGES, 74 high, white premultiplied (lum = alpha).
        0.0.15test: per function name (the CSV IMAGE, the list strip image) an 86-wide list image, the stock list width,
        its letters inside the stock list rows (title face 24..49, small face 27..46); the icon table's name field holds
        the function name, then (when they differ) the tile image's name, and the IMG_OWN image word points at the tile
        image's name."""
        import build_icons as BI
        sys.path.insert(0, str(ROOT / 'research' / 'ui' / 'tools'))
        import xci
        import numpy as np
        b, info = cblob()
        go = b[info['go_file_off']:info['go_file_off'] + info['go_file_len']]
        w = struct.unpack_from('<13I', go)
        logo_off, logo_len = w[9], w[10]
        self.assertGreater(logo_len, 16)
        pack = go[logo_off:logo_off + logo_len]
        self.assertEqual(pack[:4], b'NBR\0')
        own = {n: (wd, blob) for n, wd, blob in BI.images()}
        self.assertEqual(set(own), {x[0] for x in BI.IMAGES})
        for name, (wd, blob) in own.items():
            self.assertGreater(pack.index((name + '.xci').encode()), 0)
            self.assertIn(blob, pack)
            ww, h, lum, al = xci.decode(blob)
            self.assertEqual((ww, h), (wd, 74))
            self.assertTrue((lum == al).all())
        stock_list = BI.stock('menu_cine_timeCode').shape[1]
        for n, _t, tile in BI.FUNCS:
            self.assertIn(n, own, n)                                  # the list image: what the CSV IMAGE names
            _w, _h, _lum, al = xci.decode(own[n][1])
            self.assertEqual(al.shape[1], stock_list, n)
            rows = np.where((al > 0).any(1))[0]
            self.assertGreaterEqual(rows.min(), 24, n)
            self.assertLessEqual(rows.max(), 52, n)
            self.assertIn(tile, own, n)
        icons_off = info['icons_off']
        tiles = {n: g for n, _t, g in BI.FUNCS}
        for i, n in enumerate(info['icons']):
            e = icons_off + i * (Q.ICON_NAME + 16)
            self.assertEqual(b[e:e + len(n) + 1], n.encode() + b'\0')
            img = struct.unpack_from('<I', b, e + Q.ICON_NAME)[0]
            if n in tiles:
                at = e if tiles[n] == n else e + len(n) + 1
                self.assertEqual(img, Q.IMG_OWN | at, n)
                self.assertEqual(b[at:b.index(b'\0', at)].decode(), tiles[n])
                self.assertLess(at + len(tiles[n]), e + Q.ICON_NAME)
            else:
                self.assertFalse(img & Q.IMG_OWN, n)


class CsvRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cam = ready()

    def test_every_cine_list_gets_our_rows_after_the_stock_ones(self):
        for name, addr, size in E.CSVS:
            data = self.cam.csv(addr)
            stock = E.O.at(IMG, addr, size)
            self.assertEqual(data[:len(stock)], stock, name)
            self.assertTrue(data.endswith(b'\r\n'), name)
            head, rows = csv_records(data)
            self.assertEqual(len(rows), 34, name)
            self.assertEqual(rows[32:], [['33', '49', 'menu_crop', 'QS Test A', 'S'],
                                         ['34', '50', 'menu_lock', 'QS Test B', 'S']])

    def test_the_label_is_literal_text_not_an_id(self):
        _h, rows = csv_records(self.cam.csv(E.CSVS[0][1]))
        self.assertFalse(rows[32][3].isdigit())


@SKIP
class EditorPages(unittest.TestCase):
    """E2-E5 and the freeze regression: a data check of the camera's page copies."""
    @classmethod
    def setUpClass(cls):
        cls.cam = ready()
        icons = ['menu_crop', 'menu_wb', 'menu_lock', 'menu_iso', 'menu_cine_fps', 'menu_headPhone']
        # v0.3.6: every third function has a text title (QSC_F_TITLE = 4)
        many = QT.build(funcs=[(f'F{i}', f'Fn {i}', icons[i % len(icons)], 4 if i % 3 == 0 else 0)
                               for i in range(16)])
        cls.full = boot([(CNAME, cblob()[0]), (TNAME, many)])
        cls.full.layout()
        cls.titled = {i for i in range(16) if i % 3 == 0}

    def labels(self, cam):
        """(string id, text) of each function's label copy: its uncached address."""
        base = cam.st() + 56
        return [(base + FN_BYTES * i + 16 - 0x80000000, cstr(cam, base + FN_BYTES * i + 16))
                for i in range(stw(cam, ST_N))]

    def text(self, cam, sid):
        return cstr(cam, cam.call(RESOLVE, r0=F6.READER, r1=sid, thumb=True)[0])

    def ours(self, data, o, t):
        """A record v0.3.6 added: our object, or a record it owns."""
        if t == QP.T_OBJECT:
            return E.be(data, o + 20) >= OBJ_BASE
        return t in QP.OWNER and E.be(data, o + QP.OWNER[t]) >= OBJ_BASE

    def check_page(self, cam, p, titled=frozenset()):
        n = stw(cam, ST_N)
        a, data, hdr, off = cam.page_copy(p)
        self.assertNotEqual(off, E.O.resource_set(E.PAGES[p])[1])
        self.assertEqual(hdr[0], 0x47505346)                         # FSPG: uishare's convention copy
        _sa, _soff, stock = E.page_bytes(E.PAGES[p])
        self.assertEqual(hdr[4], len(stock))
        recs, _objs, ts = copy_tiles(data)
        srecs, _sobjs, sts = copy_tiles(stock)
        self.assertEqual([t for o, t, _s in recs if not self.ours(data, o, t)],
                         [t for _o, t, _s in srecs])                 # the stock records, in order
        self.assertEqual(sum(1 for o, t, _s in recs if t == QP.T_OBJECT and self.ours(data, o, t)), 0)   # 0.0.16test
        self.assertEqual(recs[-1][1], 0xFFFFFFFF)
        _h, rows = csv_records(cam.csv(E.CSVS[E.PAGE_CSV[E.PAGES[p]]][1]))
        labels = self.labels(cam)
        icons = E.icon_table()
        for k, (tl, st) in enumerate(zip(ts, sts)):
            self.assertEqual(tl['upper'], 48.0 + n)
            self.assertEqual(tl['end'], E.t_of(48 + n))
            for i in range(n):
                ui = 49 + i
                got = page_build_state(tl, ui)
                row = next(j for j, r in enumerate(rows) if r[1] == str(ui))
                self.assertTrue(got['fired'], (k, ui))
                self.assertEqual(got['row'], float(row), (k, ui))
                self.assertEqual(got['text'], labels[i][0], (k, ui))
                self.assertEqual(cstr(cam, cam.call(RESOLVE, r0=F6.READER, r1=got['text'], thumb=True)[0]),
                                 rows[row][3])
                look = icons[rows[row][2]]
                self.assertIsNone(tl['title'], k)                     # 0.0.16test: no title object
                if i in titled:                                      # a title with a stock icon: no borrowed icon
                    self.assertEqual((got['image'], got['rect'], got['size'], got['pos']),
                                     (look[0], 0.0, 0.0, f32(look[3])), (k, ui))
                else:
                    self.assertEqual((got['image'], got['rect'], got['size'], got['pos']),
                                     (look[0], f32(look[1]), f32(look[2]), f32(look[3])), (k, ui))
            for ui in range(49):                                     # every stock id as before
                self.assertEqual(page_build_state(tl, ui), page_build_state(st, ui), (k, ui))
        return data, hdr, stock

    def test_both_pages_initialise_every_new_id(self):
        for p in range(2):
            self.check_page(self.cam, p)

    def test_sixteen_functions_incl_the_twin_overwrites(self):
        for p in range(2):
            self.check_page(self.full, p, self.titled)

    def test_editor_adds_no_object(self):
        """0.0.16test (Bei: no added objects): both editor page copies hold exactly the stock records -- the same number of
        each record type, the same objects (id, name, parent) -- with 2 and with 16 functions, titles among them.  Our
        ids live only in keys at t(id) inside stock clips, the event ranges, the interval ends and the counts."""
        for cam in (self.cam, self.full):
            for p, page in enumerate(E.PAGES):
                _a, data, _hdr, _off = cam.page_copy(p)
                _sa, _soff, stock = E.page_bytes(page)
                kinds = []
                for blob in (stock, data):
                    count = {}
                    for _o, t, _s in E.records(blob):
                        count[t] = count.get(t, 0) + 1
                    kinds.append(count)
                self.assertEqual(kinds[1], kinds[0], page)
                objs = [E.objects(b, E.records(b)) for b in (stock, data)]
                self.assertEqual(objs[1], objs[0], page)

    def test_own_title_images(self):
        """0.0.14test (Bei 2026-11-26: private icons): a QSC_F_TITLE function naming one of QS-Share's own images
        (qss_recipe / qss_mbps / qss_qr) gets the tile image in its editor tile's Icon01 -- the image key a string id
        that resolves to the tile image's name and is borrowed (never freed), the stock title look (150 / 86 wide), no
        text title.  0.0.15test: its CSV row's IMAGE (the list strip) is the function's name, our 86-wide list image
        (qss_recipe; the tile draws qss_recipe_qs).  A title function naming a stock icon keeps v0.3.6's text title;
        a non-title one may name our image too.  The same 8 added objects as without."""
        import build_icons as BI
        tile_of = {n: g for n, _t, g in BI.FUNCS}
        funcs = [('R', 'RECIPE', 'qss_recipe', 4), ('M', 'MB/s', 'qss_mbps', 4), ('Q', 'QR', 'qss_qr', 4),
                 ('T', 'Text', 'menu_wb', 4), ('P', 'Plain', 'qss_mbps', 0)]
        cam = boot([(CNAME, cblob()[0]), (TNAME, QT.build(funcs=funcs))])
        cam.layout()
        labels = self.labels(cam)
        for p in range(2):
            _a, data, _hdr, _off = cam.page_copy(p)
            recs, _objs, ts = copy_tiles(data)
            self.assertEqual(sum(1 for o, t, _s in recs if t == QP.T_OBJECT and self.ours(data, o, t)), 0)
            _h, rows = csv_records(cam.csv(E.CSVS[E.PAGE_CSV[E.PAGES[p]]][1]))
            for i, (_n, label, icon, flags) in enumerate(funcs):
                row = next(r for r in rows if r[1] == str(49 + i))
                self.assertEqual(row[2], icon, (p, i))                  # the list strip draws the list image
            for k, tl in enumerate(ts):
                for i, (_n, label, icon, flags) in enumerate(funcs):
                    got = page_build_state(tl, 49 + i)
                    if icon in tile_of:
                        tile = tile_of[icon]
                        name = cam.call(RESOLVE, r0=F6.READER, r1=got['image'], thumb=True)[0]
                        self.assertEqual(cstr(cam, name), tile, (p, k, i))
                        self.assertEqual(cam.call(0xC05E61C8, r0=F6.READER, r1=name, thumb=True)[0], 1, (p, k, i))
                        w = float(BI.WIDTH[tile])
                        self.assertEqual((got['rect'], got['size'], got['pos']), (w, w, float((256 - BI.WIDTH[tile]) // 2)))
                    else:                                            # v0.3.6: text, no borrowed icon
                        self.assertEqual((got['rect'], got['size']), (0.0, 0.0), (p, k, i))

    def test_page_structure_and_budget(self):
        """v0.3.6: the copy's records keep the stock invariants (test_qs_page's
        header check): object / component counts, pair / prop / key budgets, each
        object's local / group / child counts as in stock, local ids unique."""
        from ui import rows as R
        for cam in (self.cam, self.full):
            for p, page in enumerate(E.PAGES):
                _a, data, _hdr, _off = cam.page_copy(p)
                _sa, _soff, stock = E.page_bytes(page)
                sizes, slack = [], []
                for blob in (stock, data):
                    recs = [blob[o:o + sz] for o, _t, sz in E.records(blob)]
                    m = QP.Model(recs, E.pool_str)
                    h = recs[0]
                    comps, arrays = R.header_layout(h)
                    arr = [[E.be(h, c + 4 + 4 * i) for i in range(w * E.be(h, c))] for c, _e, w in arrays]
                    kinds = {E.pool_str(E.be(h, c - 4)): E.be(h, c) for c in comps}
                    self.assertEqual(E.be(h, 8), len(m.objs))
                    count = {}
                    for r in recs:
                        if E.be(r, 0) in (QP.T_COMP, QP.T_DRAW, QP.T_EVENT, QP.T_ACTION, QP.T_CTRL, 0x10007, 0x10008):
                            nm = m.text(E.be(r, 8))
                            count[nm] = count.get(nm, 0) + 1
                    for nm, c in count.items():
                        self.assertEqual(kinds[nm], c, (page, nm))
                    groups = [g for gs in m.groups.values() for g in gs]
                    self.assertEqual(sum(arr[0][2::3]), len(arr[1]))
                    self.assertEqual(kinds['animationClip'], len(arr[1]))
                    self.assertEqual(sum(arr[1]), len(arr[2]))
                    self.assertEqual(len(arr[0]) // 3, len(groups))
                    slack.append(len(arr[1]) - sum(len(g['pairs']) for g in groups))   # the stock page's spare pairs
                    for oid in m.objs:                                # local ids unique per object
                        seen = set()
                        for i in m.own.get(oid, []):
                            t = E.be(m.recs[i], 0)
                            if t in (QP.T_EVENT, QP.T_CLIP):
                                lid = E.be(m.recs[i], QP.LOCAL[t])
                                self.assertNotIn(lid, seen, (page, oid, lid))
                                seen.add(lid)
                    sizes.append({oid: (o['n_local'] - len({E.be(m.recs[i], QP.LOCAL[E.be(m.recs[i], 0)])
                                                            for i in m.own.get(oid, []) if E.be(m.recs[i], 0) in QP.LOCAL}),
                                        o['n_children'] - len(m.children(oid)),
                                        o['n_groups'] - len(m.groups.get(oid, [])))
                                  for oid, o in m.objs.items()})
                    for g in groups:                                  # every pair's clip exists
                        for pair in g['pairs']:
                            self.assertIn(tuple(pair), m.clips, (page, pair))
                    # live 2026-11-03 (SS__3066): a pair outside its group owner's subtree is never played
                    for owner, gs in m.groups.items():
                        for g in gs:
                            for oid, _cid in g['pairs']:
                                up = oid
                                while up != owner and up in m.objs:
                                    up = m.objs[up]['parent']
                                self.assertEqual(up, owner, (page, g['group'], oid))
                self.assertEqual(slack[1], slack[0], page)                   # every new pair budgeted
                self.assertGreaterEqual(slack[0], 0)
                stock_d, ours = sizes
                for oid, d in ours.items():
                    self.assertEqual(d, stock_d.get(oid, (0, 0, 0)), (page, oid))
                self.assertEqual(set(ours), set(stock_d), page)              # 0.0.16test: no object added

    def test_the_freeze_precondition_is_gone(self):
        """Slot 2 holding UI 49, the editor re-entered: on the stock page the tile
        keeps 'xxxx' and list row 90 (OK then focuses a list item that does not
        exist, camera 2026-10-28); on our copy it is our label and row 32."""
        _sa, _soff, stock = E.page_bytes('Y2_3C')
        _r, _o, sts = copy_tiles(stock)
        self.assertEqual(page_build_state(sts[1], 49), {'fired': False, 'text': 'xxxx', 'row': 90.0})
        _a, data, _hdr, _off = self.cam.page_copy(0)
        _r, _o, ts = copy_tiles(data)
        got = page_build_state(ts[1], 49)
        self.assertTrue(got['fired'])
        self.assertEqual(cstr(self.cam, self.cam.call(RESOLVE, r0=F6.READER, r1=got['text'], thumb=True)[0]),
                         'QS Test A')
        self.assertEqual(got['row'], 32.0)
        self.assertLess(got['row'], len(csv_records(self.cam.csv(E.CSVS[0][1]))[1]))

    def test_visible_maximum_and_total_count(self):
        for cam, n in ((self.cam, 2), (self.full, 16)):
            for p, page in enumerate(E.PAGES):
                _a, data, hdr, _off = cam.page_copy(p)
                vm = E.visible_max(page)
                ins = sum(nn for q, nn in self.deltas(cam, hdr) if q <= vm)
                self.assertEqual(struct.unpack_from('>f', data, vm + ins)[0], 31.0 + n)
                for (pos, _old), want in zip(E.total_digits(page), divmod(32 + n, 10)):
                    ins = sum(nn for q, nn in self.deltas(cam, hdr) if q <= pos)
                    self.assertEqual(E.pool_str(E.be(data, pos + ins)), f'font_menu_S_{want}')

    def deltas(self, cam, hdr):
        return [struct.unpack('<2I', bytes(cam.mu.mem_read(hdr[8] + 8 * i, 8))) for i in range(hdr[6])]

    def test_the_delta_table_maps_every_stock_byte(self):
        """uishare's FSPG rule: removing the inserted bytes gives the stock page
        back except at the words we edit -- so another sup's stock coordinates
        still land where they should."""
        for cam in (self.cam, self.full):
            for p, page in enumerate(E.PAGES):
                _a, data, hdr, _off = cam.page_copy(p)
                _sa, _soff, stock = E.page_bytes(page)
                back = bytearray()
                ds = sorted(self.deltas(cam, hdr))
                shift, prev = 0, 0
                for q, n in ds:
                    back += data[prev + shift:q + shift]
                    prev = q
                    shift += n
                back += data[prev + shift:]
                self.assertEqual(len(back), len(stock))
                edited = set()
                for pos, kind, _sel, fi, _a2, _b in E.page_edits(page):
                    if kind != E.K_INS:
                        edited.update(range(pos, pos + 4))
                diff = [i for i in range(len(stock)) if back[i] != stock[i] and i not in edited]
                self.assertEqual(diff, [])


def tp():
    import test_qs_page as P                 # the struct st layout (imported late: it imports this module)
    return P


def table(cam):
    return [cam.w(cam.st() + tp().LAYOUT['tbl'] + 4 * k) for k in range(8)]


def tword(cam, name, i=0):
    return cam.w(cam.st() + tp().LAYOUT[name] + 4 * i)


def put_cine(cam, slots):
    """the user's stock CINE 8 slots in the settings image (before boot: what flash gave)"""
    for k, v in enumerate(slots):
        cam.put(STORE + IMG_A + ARR[1] + 4 * k, v)


USER = [21, 12, 23, 25, 39, 9, 3, 19]


@SKIP
class Table(unittest.TestCase):
    """0.0.8test (notes/PLAN_0.0.8.md step 1): QS-Share's own CINE 8-slot table.  Replaced (C04AC860 and seven
    reads): in CINE with the table on they read / write the table; STILL, no client, before collection: stock.  Not
    replaced: QR export / import, reset defaults, shell -- they reach the stock getter / writer.  The stock settings
    area never changes.  Replaces SaveSwap (0.0.7test's C5 save swap, C6 QR placeholder, C7 restore: removed)."""

    def boot(self, user=USER, client=True, card=None, cine=True, **kw):
        c = std(client=client, cfile=card, cine=cine, prepare=lambda cam: put_cine(cam, user), **kw)
        c.layout()
        return c

    def test_the_site_list_is_every_caller(self):
        """Every ARM bl to FUN_c0061b08 / FUN_c0061ac8 in the image is either replaced or left stock by name; no
        literal pointer to either (tools/blscan.py also finds no Thumb caller)."""
        calls, ptrs = {}, []
        for i, (w,) in enumerate(struct.iter_unpack('<I', IMG[:0xB00000])):
            if (w & 0x0F000000) == 0x0B000000 and (w >> 28) != 0xF:
                imm = w & 0xFFFFFF
                t = (0xC0000000 + 4 * i + 8 + ((imm - (1 << 24) if imm & 0x800000 else imm) << 2)) & 0xFFFFFFFF
                if t in (QS_GET, QS_SET):
                    calls[0xC0000000 + 4 * i] = t
            elif w & ~1 in (QS_GET, QS_SET):
                ptrs.append(0xC0000000 + 4 * i)
        self.assertEqual(ptrs, [])
        self.assertEqual({a for a, t in calls.items() if t == QS_GET}, set(R_SITES + STOCK_R_SITES))
        self.assertEqual({a for a, t in calls.items() if t == QS_SET}, {W_SITE, *STOCK_W_SITES})
        self.assertEqual(len(STOCK_W_SITES), 18)

    def test_first_creation_copies_the_user_and_takes_the_replaced(self):
        import test_api5 as A5
        # SensorLab-like: DC 12, RES 23, FPS 25, FORMAT 21 replaced (test_api5.FUNCS: 54..57), RECIPE, QR
        c = boot([(CNAME, cblob()[0]), (TNAME, A5.client())], prepare=lambda cam: put_cine(cam, USER))
        c.layout()
        self.assertEqual(tword(c, 'tbl_from'), 1)
        self.assertEqual(table(c), [57, 54, 55, 56, 39, 9, 3, 19])
        self.assertEqual([c.slot(1, k) for k in range(8)], USER)          # the user's settings as they were
        e = tp().LAYOUT['tbl_key']
        self.assertEqual(c.w(c.st() + e + 16 * 1), self._id('QSTS'))      # slot 2 keyed on its function
        self.assertEqual(c.w(c.st() + e + 16 * 4), 0)                     # a stock id: no key
        # 0.0.12test: set at once with the app variable setter (FUN_c054dd38 vt +0x2C, the harness's GUID_SETV model) in
        # the layout load, before the stock body builds the page -- not a queued post
        mv = [(n, v) for n, v in c.guid_sets if n.startswith('MV_QSMENU_QS')]
        self.assertEqual(mv, [(f'MV_QSMENU_QS{k + 1}', c.to_ui(v)) for k, v in enumerate([57, 54, 55, 56, 39, 9, 3, 19])])
        self.assertEqual([n for n, _v in c.posts if n.startswith('MV_QSMENU_QS')], [])
        self.assertEqual(tword(c, 'emit_sets'), 1)
        self.assertEqual({b for n, b in c.set_at if n.startswith('MV_QSMENU_QS')}, {0})   # before the page's body ran

    def _id(self, s):
        return int.from_bytes(s.encode(), 'little')

    def test_first_creation_plain_functions_copy_the_user(self):
        c = self.boot()
        self.assertEqual((tword(c, 'tbl_on'), tword(c, 'tbl_from')), (1, 1))
        self.assertEqual(table(c), USER)
        self.assertEqual([n for n, v in c.posts if n.startswith('MV_QSMENU_QS')], [])   # nothing differs: no re-post

    def test_each_replaced_read_site_reads_the_table_in_cine(self):
        c = self.boot()
        for k, v in enumerate([54, 55, 21, 3, 40, 2, 9, 27]):
            c.site_write(W_SITE, v, k)
        c.qs_gets.clear()
        for j, site in enumerate(R_SITES):
            self.assertEqual([c.site_read(site, k) for k in range(8)], [54, 55, 21, 3, 40, 2, 9, 27], hex(site))
            self.assertEqual(tword(c, 'site_ours', j), 8, hex(site))
        self.assertEqual(c.qs_gets, [])                                   # the stock getter never asked
        self.assertEqual(c.qs_sets, [])
        self.assertEqual(tword(c, 'site_ours', 7), 8)
        self.assertEqual([c.slot(1, k) for k in range(8)], USER)

    def test_each_replaced_site_is_stock_in_still(self):
        c = self.boot()
        c.site_write(W_SITE, 54, 1)                                       # CINE: the table
        c.cine = False
        c.put(STORE + IMG_A + ARR[0] + 4 * 2, 11)
        for site in R_SITES:
            c.qs_gets.clear()
            self.assertEqual(c.site_read(site, 2), 11, hex(site))
            self.assertEqual([k for _lr, k in c.qs_gets], [2], hex(site))  # the stock getter (through our layer)
        c.site_write(W_SITE, 20, 3)
        self.assertEqual([x[1:] for x in c.qs_sets], [(20, 3)])
        self.assertEqual(c.slot(0, 3), 20)                                # STILL's own slot, the stock way
        self.assertEqual(table(c)[3], USER[3])
        self.assertEqual(tword(c, 'site_stock', 7), 1)
        c.site_write(W_SITE, 54, 4)                                       # an id of ours never reaches the writer
        self.assertEqual(len(c.qs_sets), 1)
        self.assertEqual((c.slot(0, 4), tword(c, 'tbl_dropped')), (0, 1))
        c.cine = True
        self.assertEqual(c.site_read(R_SITES[0], 1), 54)

    def test_not_replaced_sites_hit_the_stock_area(self):
        c = self.boot()
        for k, v in enumerate([54, 55, 21, 3, 40, 2, 9, 27]):
            c.site_write(W_SITE, v, k)
        for site in STOCK_R_SITES:
            c.qs_gets.clear()
            self.assertEqual([c.site_read(site, k) for k in range(8)], USER, hex(site))
            self.assertEqual(c.qs_gets, [(site + 4, k) for k in range(8)])
        for site in STOCK_W_SITES:
            c.qs_sets.clear()
            c.site_write(site, 2, 5)
            self.assertEqual(c.qs_sets, [(site + 4, 2, 5)], hex(site))
        self.assertEqual(c.slot(1, 5), 2)                                 # the user's settings: reset / QR import
        self.assertEqual(table(c), [54, 55, 21, 3, 40, 2, 9, 27])        # ours: untouched by them

    def test_no_client_or_before_collection_everything_stock(self):
        # 0.0.10test: with a client, a read before the collection already answers from the table (qc_early, below)
        for c in (std(client=False, prepare=lambda cam: put_cine(cam, USER)),   # entry done, not collected, no client
                  self.boot(client=False)):                              # collected, nothing registered
            self.assertEqual(tword(c, 'tbl_on'), 0)
            for site in R_SITES:
                c.qs_gets.clear()
                self.assertEqual(c.site_read(site, 6), 3)
                self.assertEqual([k for _lr, k in c.qs_gets], [6])
            c.site_write(W_SITE, 20, 6)
            self.assertEqual((c.slot(1, 6), [x[1:] for x in c.qs_sets]), (20, [(20, 6)]))

    def test_boot_publish_answers_from_the_table_before_collection(self):
        """0.0.10test: the boot publish (C04CB864) reads the 8 slots before the first layout load (camera 0.0.8test:
        MV_QSMENU_QS1..8 were the stock 20 17 21 22 ... until the collection).  The first replaced read builds the table
        there (qc_early: the clients collected, the record or "learn my layout"), the converter knows our ids already;
        the collection then keeps it -- the same functions, no second collection."""
        import test_api5 as A5
        c = boot([(CNAME, cblob()[0]), (TNAME, A5.client())], prepare=lambda cam: put_cine(cam, USER))
        self.assertEqual((tword(c, 'early_done'), tword(c, 'tbl_on')), (0, 0))
        c.qs_gets.clear()
        self.assertEqual([c.site_read(0xC04CB864, k) for k in range(8)], [57, 54, 55, 56, 39, 9, 3, 19])
        self.assertEqual(c.qs_gets, [])                                   # the stock getter never asked
        self.assertEqual((tword(c, 'early_done'), tword(c, 'early_built'), tword(c, 'tbl_from')), (1, 1, 1))
        self.assertEqual([c.to_ui(i) for i in (54, 57)], [49, 52])        # the converter's pairs already
        c.layout()                                                        # the collection
        self.assertEqual((stw(c, ST_N), stw(c, 44), tword(c, 'collected')), (6, 0, 1))   # n, bad: no double collection
        self.assertEqual(table(c), [57, 54, 55, 56, 39, 9, 3, 19])
        self.assertEqual(tword(c, 'early_dropped'), 0)

    def test_no_early_table_while_entries_run_or_with_zqs(self):
        c = std(prepare=lambda cam: put_cine(cam, USER))
        c.put(0xC072F6FC, 1)                                              # SL_SVC_AT: entries still running
        self.assertEqual(c.site_read(0xC04CB864, 1), USER[1])
        self.assertEqual(tword(c, 'early_done'), 0)
        zqs = QT.build(funcs=[('T', 'Touch', None)], sup_id='QSN1')
        d = boot([(CNAME, cblob()[0]), (TNAME, tblob()), ('ZQS.BIN', zqs)], prepare=lambda cam: put_cine(cam, USER))
        self.assertEqual(d.site_read(0xC04CB864, 1), USER[1])
        self.assertEqual((tword(d, 'early_done'), tword(d, 'early_built'), tword(d, 'tbl_on')), (1, 0, 0))

    def test_early_table_dropped_when_the_functions_fail(self):
        """the collection refuses the functions (here: an editor page that is not the stock bytes) -> the early table
        goes off, the stock ids are posted again"""
        _a, off, _n = E.O.resource_set('Y2_3C')
        pos = next(e[0] for e in E.page_edits('Y2_3C') if e[1] == E.K_SET_END)

        def prep(cam):
            put_cine(cam, USER)
            v = cam.mu.mem_read(_a + pos + 3, 1)[0]
            cam.mu.mem_write(_a + pos + 3, bytes([v ^ 0x40]))
        c = std(prepare=prep)
        self.assertEqual(c.site_read(0xC04CB864, 1), USER[1])             # the table (no replacement: the user's)
        self.assertEqual(tword(c, 'tbl_on'), 1)
        c.posts.clear()
        c.layout()
        self.assertEqual((st_word(c, 'freeze'), tword(c, 'tbl_on'), tword(c, 'early_dropped')), (3, 0, 1))
        c.qs_gets.clear()
        self.assertEqual(c.site_read(0xC04CB864, 1), USER[1])
        self.assertEqual(len(c.qs_gets), 1)                               # stock again
        self.assertEqual([n for n, _v in c.posts if n.startswith('MV_QSMENU_QS')], NAMES)

    def test_stock_area_never_changes_through_qs_open_edit_save(self):
        P = tp()
        c = self.boot()
        before = bytes(c.mu.mem_read(STORE + IMG_A, 0x4F00))
        P.set_cine(c, (21, 54, 23, 25, 39, 9, 55, 19))                   # edit (the editor's write site)
        c.layout()                                                        # QS opens
        c.guid(54)
        P.press(c, 1, 54)                                                 # dial
        P.press(c, 5, 54)                                                 # AEL: the sub-QS
        P.press(c, 5, 70)                                                 # back
        c.layout()                                                        # QS closes
        flash = c.save()
        c.layout()
        self.assertEqual(bytes(c.mu.mem_read(STORE + IMG_A, 0x4F00)), before)
        self.assertEqual(flash, before)                                   # flash = the user's settings
        self.assertEqual(c.qs_sets, [])
        self.assertEqual(table(c), [21, 54, 23, 25, 39, 9, 55, 19])

    def record(self, c):
        return struct.unpack_from('<43I', c.written[CPATH], cblob()[1]['rec_off'])

    def test_record_written_at_save_and_read_next_boot(self):
        P = tp()
        c = self.boot()
        P.set_cine(c, (21, 54, 23, 25, 39, 9, 55, 19))
        flash = c.save()
        self.assertEqual(counter(c, 'writes'), 1)
        rec = self.record(c)
        self.assertEqual(rec[:2], (0x32435351, 2))
        self.assertEqual(rec[2 + 5 + 4], 0)                              # a keyed slot: the key is the function
        self.assertEqual(rec[2 + 5], self._id('QSTS'))
        self.assertEqual(struct.pack('<3I', *rec[2 + 5 + 1:2 + 5 + 4]).rstrip(b'\0'), b'A')
        self.assertEqual(rec[2:7], (0, 0, 0, 0, 21))
        self.assertNotIn(CPATH, c.created)
        self.assertEqual(c.written[CPATH][:cblob()[1]['rec_off']], cblob()[0][:cblob()[1]['rec_off']])
        c.save()
        self.assertEqual(counter(c, 'writes'), 1)                         # unchanged: not written again
        d = std(cfile=c.written[CPATH], prepare=lambda cam: cam.mu.mem_write(STORE + IMG_A, flash))
        d.layout()
        self.assertEqual(tword(d, 'tbl_from'), 3)
        self.assertEqual(table(d), [21, 54, 23, 25, 39, 9, 55, 19])
        self.assertEqual(counter(d, 'restored'), 2)
        self.assertIn(('MV_QSMENU_QS2', 49), d.guid_sets)                # 0.0.12test: set at once
        d.save()
        self.assertEqual(counter(d, 'writes'), 0)                         # the same record: no write

    def test_client_away_shows_the_user_and_comes_back(self):
        P = tp()
        c = self.boot()
        P.set_cine(c, (21, 54, 23, 25, 39, 9, 55, 19))
        c.save()
        card = c.written[CPATH]
        d = self.boot(client=False, card=card)                           # SupManager disabled QSTest: no table
        self.assertEqual(tword(d, 'tbl_on'), 0)
        other = QT.build(funcs=[('X', 'Other X', 'menu_wb')], sup_id='QSTB')
        e = boot([(CNAME, card), ('ZOther_v0.1.0.BIN', other)], prepare=lambda cam: put_cine(cam, USER))
        e.layout()                                                        # another client: the table, A / B away
        self.assertEqual(table(e), [21, 12, 23, 25, 39, 9, 3, 19])
        self.assertEqual(counter(e, 'orphans'), 2)
        e.save()
        self.assertEqual(counter(e, 'writes'), 0)                         # keys kept: the same record
        f = self.boot(card=card)
        self.assertEqual(table(f)[1], 54)                                 # back

    def test_a_record_with_the_replaced_stock_ids_gives_ours(self):
        """0.0.13test (camera 0.0.12test: after MENU and back MV_QSMENU_QS1..4 = 20 17 21 22, the stock FORMAT / DC / RES /
        FPS -- the table came from a record holding the stock ids and only the QS page mapped them): a stock id a
        registered function replaces is never in the table, from a QSC2 record, a QSC1 record or an editor pick; the
        collection sets our UI ids at once."""
        import test_api5 as A5
        words = [0x32435351, 2]
        for v in (21, 12, 23, 25, 39, 9, 3, 19):
            words += [0, 0, 0, 0, v]
        h = 2166136261
        for b in struct.pack(f'<{len(words)}I', *words):
            h = ((h ^ b) * 16777619) & 0xFFFFFFFF
        words.append(h)
        ro = cblob()[1]['rec_off']
        card = bytearray(cblob()[0])
        card[ro:ro + 4 * len(words)] = struct.pack(f'<{len(words)}I', *words)
        c = boot([(CNAME, bytes(card)), (TNAME, A5.client())], prepare=lambda cam: put_cine(cam, USER))
        c.layout()                                                        # a screen change (MENU), not the QS
        self.assertEqual(tword(c, 'tbl_from'), 3)
        self.assertEqual(table(c), [57, 54, 55, 56, 39, 9, 3, 19])
        mv = [v for n, v in c.guid_sets if n.startswith('MV_QSMENU_QS')]
        self.assertEqual(mv, [c.to_ui(v) for v in (57, 54, 55, 56, 39, 9, 3, 19)])
        self.assertEqual(mv[:4], [52, 49, 50, 51])
        c.site_write(W_SITE, 25, 6)                                       # an editor pick of the stock FPS
        self.assertEqual(table(c)[6], 56)

    def test_api10_slot_reads_the_table(self):
        """0.0.13test API 10 slot(k): our table in CINE (a client that looked its tile up with FUN_c0061b08 itself --
        Sensor Lab qr_tile -- finds it here; the stock area never holds our ids), the stock getter in STILL / off;
        -1 past 7."""
        P = tp()
        c = self.boot()
        P.set_cine(c, (21, 54, 23, 25, 39, 9, 55, 19))
        api = c.callsvc('find', 0x54435351)
        self.assertEqual(c.w(api + 4), 10)
        fn = c.w(api + 24)                                # qsc_api.slot

        def slot(k):
            return c.call(fn & ~1, r0=api, r1=k, thumb=bool(fn & 1))[0]
        self.assertEqual([slot(k) for k in range(8)], [21, 54, 23, 25, 39, 9, 55, 19])
        self.assertEqual(slot(8), 0xFFFFFFFF)
        c.cine = False
        c.put(STORE + IMG_A + ARR[0] + 4 * 1, 11)
        self.assertEqual(slot(1), 11)                                     # STILL: the stock getter
        d = std(client=False)
        d.layout()
        fn2 = d.w(d.callsvc('find', 0x54435351) + 24)
        self.assertEqual(d.call(fn2 & ~1, r0=d.callsvc('find', 0x54435351), r1=6, thumb=bool(fn2 & 1))[0], 0)  # off: stock

    def test_qsc1_record_converted(self):
        """0.0.7test's record (QSC1, 16 x {key, placeholder}): CINE slot 2 ours (placeholder 12 still there) -> ours;
        slot 7 ours but the user changed it since (placeholder 3, now 9) -> the user's; slot 4 an orphan -> the user's."""
        words = [0x31435351, 1]
        ent = [[0, 0, 0, 0, 0xFFFFFFFF]] * 16
        ent = [list(e) for e in ent]
        ent[8 + 1] = [self._id('QSTS'), int.from_bytes(b'A', 'little'), 0, 0, 12]
        ent[8 + 6] = [self._id('QSTS'), int.from_bytes(b'B', 'little'), 0, 0, 3]
        ent[8 + 3] = [self._id('QSTX'), int.from_bytes(b'Z', 'little'), 0, 0, 25]
        for e in ent:
            words += e
        h = 2166136261
        for b in struct.pack(f'<{len(words)}I', *words):
            h = ((h ^ b) * 16777619) & 0xFFFFFFFF
        words.append(h)
        ro = cblob()[1]['rec_off']
        card = bytearray(cblob()[0])
        card[ro:ro + 4 * len(words)] = struct.pack(f'<{len(words)}I', *words)
        c = self.boot(user=[21, 12, 23, 25, 39, 9, 9, 19], card=bytes(card))
        self.assertEqual(tword(c, 'tbl_from'), 2)
        self.assertEqual(table(c), [21, 54, 23, 25, 39, 9, 9, 19])
        self.assertEqual((counter(c, 'restored'), counter(c, 'stale'), counter(c, 'orphans')), (1, 1, 1))
        self.assertEqual([c.slot(1, k) for k in range(8)], [21, 12, 23, 25, 39, 9, 9, 19])
        c.save()
        rec = self.record(c)
        self.assertEqual(rec[0], 0x32435351)
        self.assertEqual(rec[2 + 5 * 3:2 + 5 * 4], (self._id('QSTX'), int.from_bytes(b'Z', 'little'), 0, 0, 0))

    def test_a_damaged_record_is_a_first_creation(self):
        P = tp()
        c = self.boot()
        P.set_cine(c, (21, 54, 23, 25, 39, 9, 55, 19))
        c.save()
        bad = bytearray(c.written[CPATH])
        ro = cblob()[1]['rec_off']
        bad[ro + 8 + 20 * 6 + 16] ^= 1                                     # slot 7's id: only the sum tells
        d = self.boot(card=bytes(bad))
        self.assertEqual(tword(d, 'tbl_from'), 1)
        self.assertEqual(table(d), USER)

    def test_never_creates_or_writes_a_file_that_is_not_ours(self):
        P = tp()
        c = self.boot()
        c.files[CPATH] = b'FSB4 something else entirely'.ljust(128, b'\0')
        P.set_cine(c, (21, 54, 23, 25, 39, 9, 55, 19))
        c.save()
        self.assertNotIn(CPATH, c.written)
        del c.files[CPATH]
        c.save()
        self.assertNotIn(CPATH, c.created)

    def test_recording_defers_the_record(self):
        P = tp()
        c = self.boot()
        c.put(0xC35A952C, 1)
        P.set_cine(c, (21, 54, 23, 25, 39, 9, 55, 19))
        c.save()
        self.assertNotIn(CPATH, c.written)
        self.assertEqual(counter(c, 'busy_skips'), 1)
        c.put(0xC35A952C, 0)
        c.save()
        self.assertEqual(counter(c, 'writes'), 1)

    def test_no_record_before_collection(self):
        c = std()
        c.save()
        self.assertNotIn(CPATH, c.written)

    def test_only_one_call_site_feeds_the_flash_buffer(self):
        callers = []
        for off in range(0, 0xB00000, 4):
            w = struct.unpack_from('<I', IMG, off)[0]
            if (w & 0x0E000000) == 0x0A000000 and (w >> 28) != 0xF:
                imm = w & 0xFFFFFF
                t = 0xC0000000 + off + 8 + ((imm - (1 << 24) if imm & 0x800000 else imm) << 2)
                if t == 0xC0088660:
                    callers.append(0xC0000000 + off)
        self.assertEqual(callers, [SAVE_SITE])


@SKIP
class EmuCap(unittest.TestCase):
    """0.0.20test: the harness, not qsct.c.  Sensor Lab's QR.test_auto_main_all_slots_without_focus_or_ael failed on
    0.0.19test under tools/test.py full -j 8 with r0 / sp garbage out of layout(): testcache.emu_start's wall-clock cap
    (count / EMU_IPS = 2 s for 20 M) ran out mid-call -- the first layout() (the collection) is 11.4 M instructions at
    ~14 M/s unloaded, 0.84 s; with 12 runs in parallel it stopped at random pcs (SL_EMU_LOG).  With the counter
    (SL_EMU_COUNT=1) it returns.  emu_start now resumes a run the clock cut short with the counter."""

    def test_layout_returns_when_the_wall_clock_runs_out(self):
        a, b = std(), std()
        a.layout()
        ips = TC.EMU_IPS
        try:
            TC.EMU_IPS = 10 ** 18                               # the clock cap: 1 us, cut short at once
            b.layout()                                          # asserts r0 0x77, sp back
            b.layout()                                          # a second (QS) layout too
        finally:
            TC.EMU_IPS = ips
        a.layout()
        n = cblob()[1]['block_size'] - cblob()[1]['state_off']
        self.assertEqual(bytes(b.mu.mem_read(b.st(), n)), bytes(a.mu.mem_read(a.st(), n)))


@SKIP
class Headphone(unittest.TestCase):
    def test_dial_on_our_tile_does_not_set_the_volume(self):
        c = ready()
        self.assertEqual(c.hp(54), [])
        self.assertEqual(counter(c, 'hp_blocks'), 1)
        self.assertEqual(c.hp(53), [(SETTINGS, 7, 1)])               # the stock headphone tile
        self.assertEqual(c.hp(25), [(SETTINGS, 7, 1)])
        self.assertEqual(c.hp(56), [(SETTINGS, 7, 1)])               # not issued this boot

    def test_before_collection_the_setter_always_runs(self):
        c = std()
        self.assertEqual(c.hp(54), [(SETTINGS, 7, 1)])

    def test_the_callback_is_only_the_quick_set_guis(self):
        """FUN_c0582ab0 is built (movw/movt) only in UicGuiMenuQs v25 (subscribe,
        C05806B8..) and v26 (unsubscribe, C0580D48..); no literal holds it.  So the
        site runs only while the Quick Set GUI is up, where +0xBC is current."""
        self.assertEqual(IMG.find(struct.pack('<I', 0xC0582AB0)), -1)
        hits = []
        for off in range(0, 0xB00000, 4):
            w = struct.unpack_from('<I', IMG, off)[0]
            if w >> 28 == 0xE and w & 0x0FF00000 == 0x03000000 and ((w >> 4) & 0xF000 | w & 0xFFF) == 0x2AB0:
                rd = (w >> 12) & 0xF
                for k in range(1, 8):
                    m = struct.unpack_from('<I', IMG, off + 4 * k)[0]
                    if m >> 28 == 0xE and m & 0x0FF00000 == 0x03400000 and (m >> 12) & 0xF == rd:
                        if ((m >> 4) & 0xF000 | m & 0xFFF) == 0xC058:
                            hits.append(0xC0000000 + off)
                        break
        self.assertEqual(len(hits), 2, [hex(h) for h in hits])
        self.assertTrue(0xC05806B8 <= hits[0] < 0xC0580D48 <= hits[1] < 0xC0581400, [hex(h) for h in hits])
        self.assertEqual(struct.unpack_from('<I', IMG, HP_SITE - 0xC0000000)[0], HP_STOCK)


# ---- mutations: each must make at least one test fail ----------------------------
MUTANTS = [
    ('table not extended', 'qsct.c', 's->tab_n = n + s->n + extra(s);', 's->tab_n = n + extra(s);'),
    ('pairs swapped', 'qsct.c', 's->tab[2u * (n + j)] = INT_BASE + j;', 's->tab[2u * (n + j)] = UI_BASE + j;'),
    ('no collection at the layout load', 'qsct.c', 'if (s->phase == PH_ENTRY && !W(SL_SVC_AT)) qc_freeze(s);', ''),
    ('collected but the layout load not passed on', 'qsct.c', 'u32 r = ((fn1)s->next_lay)(layout);', 'u32 r = 0x77;'),
    ('stale table after collection', 'qsct.c', '&& s->tab_for == s->n && s->tab_extra == extra(s))', ')'),
    ('ZQS ignored', 'qsct.c', 'if (qc_zqs(s)) { s->freeze = F_ZQS; s->phase = PH_DOWN; return; }', ''),
    ('label checks skipped', 'qsct.c', '!(q->flags & QSC_F_CINE) || !label_ok(q->label) ||', '!(q->flags & QSC_F_CINE) ||'),
    ('no limit', 'qsct.c', 'if (s->offered == QSC_MAX) { s->full++; continue; }', 'if (s->offered == 64u) { s->full++; continue; }'),
    ('rows without a CRLF', 'qsct.c', "B8(p + n++) = '\\r'; B8(p + n++) = '\\n';", "B8(p + n++) = '\\n';"),
    ('csv rows not committed', 'qsct.c', '    if (n) qc_csv_commit(&rw);\n', '\n'),
    ('pages not switched', 'qsct.c', '    W(e + ENTRY_OFFSET) = out - NBU_BASE;\n', '\n'),
    ('inserted key at the wrong time', 'qsct.c', 'wr_be(out + o + 2u, c->t_of[x->fi]);', 'wr_be(out + o + 2u, c->t_of[x->fi] + 1u);'),
    ('list row off by one', 'qsct.c', 'fst_int_to_f32((int32_t)s->editor_row[csv][fi], &v);', 'fst_int_to_f32((int32_t)(s->editor_row[csv][fi] + 1u), &v);'),
    ('count/size not adjusted', 'qsct.c', 'wr_be(q, v + x->b * popcount(x->a & mask));', 'wr_be(q, v);'),
    ('delta table not merged', 'qsct.c', 'if (last_pos == x->pos) W(deltas + 8u * (nd - 1u) + 4u) += len;', 'if (0) {}'),
    ('guard ignored', 'qsct.c', 'if (x->kind != K_ADJ && x->kind != K_ADDC && v != x->a) return 5;', ''),
    # 0.0.16test (Bei: no added objects): v0.3.6's editor title objects are gone with their mutants (S_TITLE, the
    # fragment / patch / constant kinds have no edit in the product build); the build can still put the objects back
    ('editor: the v0.3.6 title objects added again', 'env', 'QSCT_MUTATE', 'addtitle'),
    ('title: the borrowed icon stays', 'qsct.c', 'if (title && (sel == S_RECT || sel == S_SIZE)) return 0;', ''),
    # 0.0.14test: own title images (OwnImages, EditorPages.test_own_title_images)
    ('own image: a title function keeps its text', 'qsct.c', 'if (title && qc_own_icon(s, fi)) title = 0;', ''),
    ('own image: editor image word not turned into its string id', 'qsct.c', 'if (sel == S_IMAGE) return qc_img(s, ic->image);',
     'if (sel == S_IMAGE) return ic->image;'),
    ('own image: icon table not borrowed', 'qsct.c',
     '        svc->borrow(svc, s->block + c->icons_off, s->block + c->icons_off + c->n_icons * sizeof(struct icon)) != SL_OK)',
     '        0)'),
    ('own image: no image pack in the go file', 'env', 'QSCT_MUTATE', 'noownpack'),
    # 0.0.15test: list strip images
    ('own image: the tile draws the list image', 'env', 'QSCT_MUTATE', 'ownlistintile'),
    ('own image: no list images in the pack', 'env', 'QSCT_MUTATE', 'nolistimage'),
    # 0.0.8test: 0.0.7test's C5 / C6 / C7 mutants (save swap, placeholders, QSC1 restore, QR reader) went with the
    # code; the table's (class Table, Registration)
    ('read sites serve stock in CINE', 'qsct.c', 'if (k < 8u && qc_live(s)) { s->site_ours[j]++; return s->tbl[k]; }', ''),
    ('write site writes stock in CINE', 'qsct.c',
     'if (k < 8u && qc_live(s)) { s->site_ours[N_RSITE]++; qc_tbl_put(s, k, v); return 0; }', ''),
    ('table regardless of the mode', 'qsct.c', 'return s->tbl_on && ((fn1)IS_CINE)(((fn0)SETTINGS_GET)()) == 1u;',
     'return s->tbl_on;'),
    ('table never on', 'qsct.c', '    s->tbl_on = 1;\n', '\n'),
    ('an id >= 54 reaches the stock writer', 'qsct.c', 'if (foreign_id(v)) { s->tbl_dropped++; return 0; }', ''),
    ('the replaced ids not mapped', 'qsct.c', '    for (u32 i = 0; i < s->n; i++) if (replacement(s->fx[i].flags) == v) return INT_BASE + i;\n    return v;\n}\n\nstatic void qc_tbl_put',
     '    return v;\n}\n\nstatic void qc_tbl_put'),
    ("first creation from STILL's slots", 'qsct.c', 'user[k] = W(img + QS_ARR1 + 4u * k);', 'user[k] = W(img + QS_ARR0 + 4u * k);'),
    ('QSC2 not read', 'qsct.c', 'if (tmp[0] == REC2_MAGIC &&', 'if (0 &&'),
    ('QSC2 checksum not checked', 'qsct.c', ' && tmp[REC2_SUM] == fnv_words(tmp, REC2_SUM)) {', ') {'),
    ('QSC2 orphan key dropped', 'qsct.c', 's->tbl_key[k][j] = e[0] ? e[j] : 0u;', 's->tbl_key[k][j] = 0u;'),
    ('QSC1 not converted', 'qsct.c', '} else if (tmp[0] == REC_MAGIC &&', '} else if (0 &&'),
    ('QSC1 changed slot taken as ours', 'qsct.c', 'if (user[k] != e[4]) { s->stale++; continue; }', ''),
    ('QSC1 orphan key dropped', 'qsct.c', 'for (u32 q = 0; q < 4u; q++) s->tbl_key[k][q] = e[q];', ''),
    ('pick keeps no key', 'qsct.c', 's->tbl_key[k][j] = ours(s, v) ? s->f[v - INT_BASE].key[j] : 0u;', 's->tbl_key[k][j] = 0u;'),
    ('record written at every save', 'qsct.c', '    if (same) return;\n    if (busy())', '    if (busy())'),
    ('record never written', 'qsct.c', 'u32 why = qc_write(s, rec, REC2_WORDS);', 'u32 why = 0;'),
    ('file_is skipped', 'qsct.c', 'if (svc->file_is(svc, s->path, s->block, SL4_HEADER_LEN) != SL_OK) return 2;', ''),
    ('recording not deferred', 'qsct.c', 'if (busy()) { s->busy_skips++; return; }', ''),
    ('save hook drops the stock save', 'qsct.c', 'u32 r = ((fn2)s->next_save)(store, image);', 'u32 r = 0;'),
    ('read sites not replaced', 'qsct.c',
     'for (u32 j = 0; j < N_RSITE; j++) W(s->site_at[j]) = bl_to(s->site_at[j], v + 48u + 8u * j);', ''),
    ('write site not replaced', 'qsct.c', '    W(W_SITE) = bl_to(W_SITE, v + 8u);\n', '\n'),
    ('a read site on the wrong veneer', 'qsct.c', 'static USED u32 qc_r3(u32 a, u32 k) { return qc_read(3, a, k); }',
     'static USED u32 qc_r3(u32 a, u32 k) { return qc_read(2, a, k); }'),
    ("C's own slot reads stock", 'qsct.c', 'return qc_live(s) ? s->tbl[k] : ((fn2)QS_GET)(((fn0)SETTINGS_GET)(), k);',
     'return ((fn2)QS_GET)(((fn0)SETTINGS_GET)(), k);'),
    ('no re-post after creation', 'qsct.c', '        if (diff) qc_emit_now(s);\n', '\n'),
    # 0.0.10test: the early table (the boot publish)
    ('no early table', 'qsct.c', '    if (s->early_done || s->phase != PH_ENTRY || W(SL_SVC_AT)) return;', '    return;'),
    ('early table while entries run', 'qsct.c', 's->early_done || s->phase != PH_ENTRY || W(SL_SVC_AT)) return;',
     's->early_done || s->phase != PH_ENTRY) return;'),
    ('early table with ZQS', 'qsct.c', '    s->early_done = 1;\n    if (qc_zqs(s)) return;', '    s->early_done = 1;'),
    ('collected twice', 'qsct.c', '    if (!s->collected) { qc_collect(s); s->collected = 1; }', '    qc_collect(s);'),
    ('early table kept after a failure', 'qsct.c', '    if (!n && s->tbl_on) {', '    if (0) {'),
    ('the collection posts the ids queued (0.0.11test)', 'qsct.c', '        if (diff) qc_emit_now(s);', '        if (diff) qc_emit(s);'),
    ('a record keeps the replaced stock ids (0.0.12test)', 'qsct.c', '    v = qc_repl(s, v);\n    s->tbl[k] = v;', '    s->tbl[k] = v;'),
    ('API slot off', 'qsct.c', '    s->api.slot = qc_api_slot;\n', '\n'),
    ('API slot reads the stock getter', 'qsct.c', '    return (int)qc_slot(s, k);', '    return (int)((fn2)QS_GET)(((fn0)SETTINGS_GET)(), k);'),
    ('headphone guard off', 'qsct.c', '{ s->hp_blocks++; return 0; }', '{ s->hp_blocks++; }'),
    ('builder: no total digits', 'env', 'QSCT_MUTATE', 'nodigits'),
    ('builder: no interval end', 'env', 'QSCT_MUTATE', 'noend'),
    ('builder: no range / Visible maximum', 'env', 'QSCT_MUTATE', 'norange'),
    ('builder: twin keys keep their flag', 'env', 'QSCT_MUTATE', 'stepflag'),
]


def mutate():
    src = (HERE / 'qsct.c').read_text()
    survived = []
    only = [a for a in sys.argv[1:] if a != '--mutate' and not a.startswith('--part=')]
    part = [a for a in sys.argv[1:] if a.startswith('--part=')]      # k/n: mutant i runs when i % n == k
    k_part, n_part = (int(x) for x in part[0][7:].split('/')) if part else (0, 1)
    for i_m, (label, where, old, new) in enumerate(MUTANTS):
        if (only and not any(o in label for o in only)) or i_m % n_part != k_part:
            continue
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
        if env.get('SL_TESTCACHE', '1') != '0':
            env['SL_TESTCACHE'] = 'ro'              # a mutant's build is a one-off: read the cache, never write it
        with tempfile.TemporaryDirectory(prefix='qsct-mut-') as t:
            env['PYTHONPYCACHEPREFIX'] = t              # an empty bytecode cache: no stale .pyc
            if where == 'qsct.c':
                if src.count(old) != 1:
                    print(f'  BAD MUTANT (pattern x{src.count(old)}): {label}')
                    survived.append(label)
                    continue
                p = pathlib.Path(t) / 'qsct.c'
                p.write_text(src.replace(old, new))
                env['QSCT_SRC'] = str(p)
            else:
                env[old] = new
            r = subprocess.run([sys.executable, '-B', '-m', 'unittest', '-q', *(['-f'] if os.environ.get('SL_MUT_FAILFAST') else []), 'test_qsct'], cwd=HERE,
                               env=env, capture_output=True, text=True)
        failed = r.returncode != 0 and ('FAILED' in r.stderr or 'Error' in r.stderr)
        print(f'  {"caught " if failed else "SURVIVED"}  {label}', flush=True)
        if not failed:
            survived.append(label)
    n = len([m for i_m, m in enumerate(MUTANTS) if i_m % n_part == k_part])
    print(f'{n - len(survived)}/{n} mutants caught' if not only else f'{len(survived)} survived')
    return 1 if survived else 0


if __name__ == '__main__':
    if '--mutate' in sys.argv:
        sys.exit(mutate())
    unittest.main()
