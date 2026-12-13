"""COL-Share(colshare.c)+ LUT(lut/native/cols.c)在 unicorn 上跑真的 ARM、真的韌體映像(DESIGN.md §11)。

沿用 lut/test_clist_native.py 的相機模型(LUT 那邊的斷言在那裡移植成「COL-Share + LUT」);
這裡是 COL-Share 本身:安裝與 claim、兩種載入順序、setter 依記錄寫 root、記錄越界、±框範圍、
錄影延後(兩個旗標落點)、舊 RAW-View 退出、LUT 單獨、關機寫回、暖開機殘留、大小。
不代表相機上的畫面、清單繪製或圖示快取(要上機,§12)。

    cd fpSup/colshare && python3 -B -m unittest test_colshare
    python3 -B mutate_colshare.py          # 突變:每個都要讓某個測試失敗
"""
import struct
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'lut'), str(HERE.parent / 'loader-v4')]
import build_colshare as CS          # noqa: E402
import colshare_ui as CU             # noqa: E402
import test_clist_native as CN       # noqa: E402
import test_library_native as LN     # noqa: E402
import test_sup_native as NS         # noqa: E402
import test_sup_ui as U              # noqa: E402

COLS_ID = 0x534C4F43
LUT_ID = 0x3454554C
ROOT = 0xC2F1A064
# colshare.c struct cols offsets (build_colshare.layout = the C's _Static_asserts; checked against the api magic)
_LAY = CS.layout(CU.ROWS_PRODUCT)
O_REC, O_SHOWN, O_SHOWN_REC, O_DOWN, O_EFFMIN, O_EFFMAX, O_STOCK = (_LAY[k] for k in ('rec', 'shown', 'shown_rec', 'down',
                                                                                     'effmin', 'effmax', 'root_stock'))
O_API = _LAY['api']
O_PEND_PICK, O_POFFS, O_DEFERRED = _LAY['pend_pick'], _LAY['poffs'], _LAY['deferred']
ROOT_STOCK = {0x08: (0xC0B39CC8, 35), 0x10: (0xC0B3A010, 34), 0x28: (0xC2F1AAE8, 35), 0x48: (0xC0B3AAEC, 12),
              0x50: (0xC0B3AB1C, 36), 0x70: (0xC0B3D670, 36)}
LUT_ORDER = [0x10, 0x08, 0x28, 0x50, 0x70, 0x48, 0x4C]          # lvb.c lvb_rec: clist_stub_mc's "ours"
KEYS = (0xC3414D14, 0xC2F19D44, 0xC2F19D48)
# today's (clist.c) sixteen site writes, normalised: a bl to veneer slot k (16 B each), the vtable words
# v + 112 / + 128, the getter's movw/movt on the GUI table, mov r2, #16 + rows, BE 15.0 + rows (11-07 old-vs-new dump;
# 12 rows since 11-10: #28, 27.0)
SITE_SHAPE = {'MA1': 0, 'MA2': 0, 'MA3': 0, 'MJ': 16, 'MB': 32, 'ML': 48, 'MC': 64, 'EF': 80, 'EN': 96, 'ENF': 96}
MOV_SITES = {'GMOVW': 0xC06C07CC, 'GMOVT': 0xC06C07D0}
WORD_SITES = {0xC06C07D8: 0xE3A02000 | (16 + CU.ROWS_PRODUCT), 0xC1D6ED48: CS.adv_word(CU.ROWS_PRODUCT)}
V25, V26, FV = 0xC0D119FC, 0xC0D11A00, 0xC05E5BEC
COLS_FILE = '\\fpSup\\' + CS.NV.file_name('COLS')
OTHER_SITES = {**CN.SITES, 'GMOVW': 0xC06C07CC, 'GMOVT': 0xC06C07D0, 'GCNT': 0xC06C07D8, 'V25': V25, 'V26': V26,
               'ADV': 0xC1D6ED48, 'AI': 0xC05E2200}
DNG_SITES = (0xC02C6920, 0xC02C6940, 0xC02C6950, 0xC02C7620, 0xC02C7640, 0xC02C7650,
             0xC02C5450, 0xC02C5E18, 0xC02CC1A0, 0xC02C55B4)
IMAGE = U.N.T3.IMAGE
GS_SITE, GS_WORD = 0xC0313244, 0xE595200C           # v4 gain site A (FUN_c03131e0 ldr r2, [r5, #0xc])
DG_SITE, DG_WORD = 0xC032F728, 0xE59C6000           #            B (ldr r6, [ip], RAW_CORR's digital gain)


def stock(a):
    return struct.unpack_from('<I', IMAGE.read_bytes(), a - 0xC0000000)[0]


class Camera(CN.Camera):
    residue = None                       # {addr: word} put in memory before the boot (a past boot's)

    def page_entries(self):
        super().page_entries()
        for a, w in (self.residue or {}).items():
            self.put(a, w)

    # ---- COL-Share ----
    def api(self):
        return self.callsvc('find', r1=COLS_ID)

    def cs(self, off, n=1):
        ctx = self.stub_ctx()
        assert self.w(ctx + O_API) == 0x31414C43, 'struct cols layout moved (O_API)'
        return self.w(ctx + off) if n == 1 else [self.w(ctx + off + 4 * i) for i in range(n)]

    def api_call(self, slot, r1=0, r2=0, r3=0):
        api = self.api()
        fn = self.w(api + slot)
        self.mu.reg_write(U.N.T4.UC_ARM_REG_R3, r3 & 0xFFFFFFFF)
        r, _sp = self.call(fn & ~1, r0=api, r1=r1, r2=r2, thumb=bool(fn & 1))
        return r - (1 << 32) if r >> 31 else r

    def set_record(self, key, rec, sup=LUT_ID):
        return self.api_call(16, sup, key, rec)

    SCRATCH = U.U.F6.FAKE + 0xE800

    def record(self, words, n=None):
        """A struct cols_rec in scratch memory: words = [(off, val), ...]."""
        blob = struct.pack('<I', len(words) if n is None else n)
        for off, val in words[:12]:
            blob += struct.pack('<HHI', off, 0, val)
        self.mu.mem_write(self.SCRATCH, blob.ljust(100, b'\0'))
        return self.SCRATCH

    def root_writes(self):
        """Arm a write log on the root's first 0x90 bytes: [(offset, value)]."""
        from unicorn import UC_HOOK_MEM_WRITE
        log = []
        NS.ORIGINAL_HOOK(self.mu, UC_HOOK_MEM_WRITE, lambda mu, acc, a, size, v, d: log.append((a - ROOT, v & 0xFFFFFFFF)),
                         None, ROOT, ROOT + 0x8F)
        return log

    def roots(self):
        return {o: (self.w(ROOT + o), self.w(ROOT + o + 4)) for o in ROOT_STOCK}

    def power_off(self):
        for o, _ in list(self.registered):
            self.call(self.w(self.w(o) + 12), r0=o, r1=4)

    def lut_gain_result(self):
        _api, state = self.lut()
        blob = bytes(self.mu.mem_read(state, 4096))
        at = next(i for i in range(0, 4096, 4) if struct.unpack_from('<I', blob, i)[0] == 0x3142564C)   # LVB1 (lvb.c LVB_MAGIC)
        return struct.unpack_from('<I', blob, at + 4 * 72)[0]           # test_lvb_native.gain_result's offset

    def log_lines(self):
        return self.written.get('\\fpSup\\LOAD.LOG', b'').decode('latin-1').splitlines()


@unittest.skipIf(U.N.T4.Uc is None or not IMAGE.exists(), 'requires Unicorn and firmware; skipped is unverified')
class ColShareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        LN.LibraryNativeTests.setUpClass.__func__(cls)            # COL-Share + LUT (A, B on; A active)
        cls.ui = CN.ClistNativeTests('test_install_patches_every_site_and_sync_fills_two_rows')

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    def cam(self, files=None, residue=None, color=None):
        c = Camera.__new__(Camera); c.residue = residue
        Camera.__init__(c, files or self.files, self.ar)
        return c

    def pick(self, c, gui, site='MA2'): return self.ui.pick_row(c, gui, site)

    def close(self, c):
        c.run(c.w(V25), r0=0); c.run(c.w(V26), r0=0)

    # ------------------------------------------------------------------ install
    def test_the_sixteen_site_writes_are_todays(self):
        """One client: byte for byte the clist.c writes (bl targets normalised to the veneer slots)."""
        c = self.cam()
        v = c.stub_at(CN.SITES['MA1'])
        ctx = c.stub_ctx()
        for name, slot in SITE_SHAPE.items():
            self.assertEqual(c.stub_at(CN.SITES[name]) - v, slot, name)
        for k in range(9):
            self.assertEqual((c.w(v + 16 * k), c.w(v + 16 * k + 4), c.w(v + 16 * k + 8)), (0xE59FC000, 0xE59FF000, ctx), k)
        self.assertEqual((c.w(V25) - v, c.w(V26) - v), (112, 128))
        tab = ctx + _LAY['guitab']
        for name, a in MOV_SITES.items():
            w = c.w(a)
            self.assertEqual(w & 0xFFF0F000, stock(a) & 0xFFF0F000, name)
            self.assertEqual(((w >> 4) & 0xF000) | (w & 0xFFF), (tab >> 16 if name == 'GMOVT' else tab) & 0xFFFF, name)
        for a, w in WORD_SITES.items():
            self.assertEqual(c.w(a), w, hex(a))

    def test_claims_in_load_log_and_the_api(self):
        c = self.cam()
        lines = c.log_lines()
        mine = [l for l in lines if CS.NV.file_name('COLS') in l]
        self.assertTrue(mine and mine[-1].split()[0] == '%02X' % 10, lines)         # L_LOADED
        self.assertEqual(int(mine[-1].split()[2], 16), 16 + 1 + 6 + 1 + 2)         # sites, C05E5BEC, root pairs, the v2 glyph site, v4 gain A / B
        lut = [l for l in lines if 'LUT_v' in l and '.BIN' in l]
        self.assertEqual(int(lut[-1].split()[2], 16), 6 + 2 + 5 + 6)               # DNG 6 + 2 tables, lvb 5, CKNEE 3 desc + 3 tables (JFIT v6): no root, no gain (0.2.8test)
        api = c.api()
        self.assertEqual((c.w(api), c.w(api + 4)), (0x31414C43, 4))
        self.assertEqual(c.w(c.w(api + 28) + 8), ROOT_STOCK[0x08][0])               # stock_root

    def test_a_refused_claim_releases_and_writes_nothing(self):
        """Another sup holds the AEL page word: COL-Share does not load, every site stays stock, LUT has no rows."""
        src = Path(self.temp.name) / 'holder.c'
        src.write_text('#include "sloader4.h"\nint sup_entry(void *b, const struct sl_svc *svc, const char *p) {\n'
                       '    (void)b; (void)p; uint32_t w = 0x00004041u;\n'
                       '    return svc->claim(svc, 0xC1D6ED48u, 4u, &w, SL_EXCL) == SL_OK ? SL_KEEP : SL_RELEASE; }\n')
        holder = CS.B.c_sup(src, 'HOLD', name='Holder')
        files = dict(self.files); files['\\fpSup\\AAHOLD.BIN'] = holder
        c = self.cam(files)
        self.assertEqual(c.api(), 0)
        for name, a in OTHER_SITES.items():
            self.assertEqual(c.w(a), stock(a), name)
        self.assertEqual(c.w(FV), 0x60681840)
        api, _ = c.lut()
        self.assertEqual(c.w(api + 9 * 4), 8)
        for a in DNG_SITES:
            self.assertEqual(c.w(a), stock(a), hex(a))

    def test_no_client_keeps_the_stock_sixteen_rows(self):
        files = {p: d for p, d in self.files.items() if p != LN.BIN}
        c = self.cam(files)
        table = self.ui.redirect_table(c)                             # no rows: no copies (Bei 11-10), the stock files
        self.assertEqual(set(table) & {a for _n, a, _s in CU.CSV} | set(table) & {d[1] for d in CU.ALL_DONORS}, set())
        self.assertEqual(c.w(c.stub_ctx() + _LAY['heap']), 0)
        self.assertEqual(c.clist()['n'], 0)
        self.pick(c, 16)                                              # GUI 16 is no row: not a pick
        self.assertEqual((c.clist()['active'], c.clist()['pend']), (0, 0))

    # ------------------------------------------------------------------ registration
    def state(self, c):
        L = c.clist()
        return dict(n=L['n'], active=L['active'], eff=L['eff'], tab=c.table(),
                    csv=[bytes(c.mu.mem_read(*self.ui.redirect_table(c)[a])) for _n, a, _s in CU.CSV])

    def test_both_load_orders_give_the_same_rows_table_and_active(self):
        """COL-Share before LUT (add) and after it (LUT provides COLS_TAG, COL-Share's entry collects it)."""
        off = {0xC31B32BC + 0x12C: 0xC}                               # the saved COLOR mode: OFF (a LUT row)
        a = self.cam(residue=off)
        files = dict(self.files); files['\\fpSup\\ZZ' + CS.NV.file_name('COLS')] = files.pop(COLS_FILE)
        b = self.cam(files, residue=off)
        sa, sb = self.state(a), self.state(b)
        self.assertEqual(sa, sb)
        self.assertEqual((sa['n'], sa['active']), (2, 1))
        api, _ = b.lut()
        self.assertEqual(b.w(api + 9 * 4), 0)                        # attached later
        for site in DNG_SITES:                                        # LUT's own points, from attached()
            self.assertEqual(b.w(site) >> 24, 0xEB, hex(site))
        ra, rb = a.roots(), b.roots()                                 # both show A (their own copies: other addresses)
        self.assertEqual({o: n for o, (_p, n) in ra.items()}, {o: n for o, (_p, n) in rb.items()})
        self.assertEqual(rb[0x48][1], 13)
        self.assertTrue(all(rb[o][0] != ROOT_STOCK[o][0] for o in (0x08, 0x10, 0x48, 0x70)))
        self.assertEqual((a.cs(O_SHOWN), b.cs(O_SHOWN)), (1, 1))

    # ------------------------------------------------------------------ the setter
    def test_the_setter_writes_the_record_in_order_and_stock_in_reverse(self):
        c = self.cam()
        self.pick(c, 15)                                              # OFF first: stock shown
        self.assertEqual(c.cs(O_SHOWN_REC), 0)
        log = c.root_writes()
        self.pick(c, 17)                                              # B
        self.assertEqual([o for o, _ in log], LUT_ORDER)
        rec = c.cs(O_REC + 8)
        self.assertEqual(c.cs(O_SHOWN_REC), rec)
        self.assertEqual([c.w(k) for k in KEYS], [0xFFFFFFFF] * 3)
        del log[:]
        for k in KEYS: c.put(k, 0x1234)
        self.pick(c, 15)                                              # OFF: the stock values, reverse order
        self.assertEqual([o for o, _ in log], LUT_ORDER[::-1])
        self.assertEqual(c.roots(), ROOT_STOCK)
        self.assertEqual(c.w(ROOT + 0x4C), 12)
        self.assertEqual([c.w(k) for k in KEYS], [0xFFFFFFFF] * 3)
        del log[:]
        self.pick(c, 16); self.ui.setter(c, 3)                        # a row, then a stock mode: stock again
        self.assertEqual(c.roots(), ROOT_STOCK)

    def test_a_row_without_a_record_leaves_the_root_and_a_later_record_shows_at_once(self):
        c = self.cam()
        self.pick(c, 15)
        b_rec = c.cs(O_REC + 8)
        self.assertEqual(c.set_record(1, 0), 0)                       # B's record withdrawn (key = library index 1)
        self.assertEqual(c.cs(O_REC + 8), 0)
        log = c.root_writes()
        self.pick(c, 17)
        self.assertEqual((c.clist()['active'], log), (2, []))         # active moved, root untouched
        self.assertEqual(c.set_record(1, b_rec), 0)                   # selected: written now
        self.assertEqual([o for o, _ in log], LUT_ORDER)
        self.assertEqual(c.cs(O_SHOWN), 2)

    def test_a_record_outside_the_claimed_words_is_refused(self):
        c = self.cam()
        self.assertEqual(c.set_record(0, c.record([(0x40, 1)])), -3)          # +0x40: not claimed
        self.assertEqual(c.set_record(0, c.record([(0x09, 1)])), -3)          # unaligned
        self.assertEqual(c.set_record(0, c.record([(0x10, 1)] * 12, n=13)), -3)
        self.assertEqual(c.set_record(0, c.record([], n=0)), -3)
        self.assertEqual(c.set_record(0, c.record([(0x10, 1)]), sup=0x12345678), -3)   # not a client
        self.assertEqual(c.set_record(0, c.record([(0x74, ROOT_STOCK[0x70][1])])), 0)   # in the set: taken
        self.assertEqual(c.cs(O_REC + 4), c.SCRATCH)

    # ------------------------------------------------------------------ the box
    def test_the_box_clamps_to_each_rows_range_and_close_saves_once(self):
        c = self.cam()
        self.pick(c, 16)
        ctx = c.stub_ctx()
        c.put(ctx + O_EFFMIN + 4, (-2) & 0xFFFFFFFF); c.put(ctx + O_EFFMAX + 4, 3)   # row 1: -2 .. +3
        self.assertEqual(c.run(c.stub_at(CN.SITES['EF']), r1=5), 0)
        self.assertEqual(c.clist()['eff'][1], 3)
        c.run(c.stub_at(CN.SITES['EF']), r1=-4 & 0xFFFFFFFF)
        self.assertEqual(c.clist()['eff'][1], -2)
        c.put(ctx + O_EFFMIN + 4, (-5) & 0xFFFFFFFF); c.put(ctx + O_EFFMAX + 4, 0)
        c.run(c.stub_at(CN.SITES['EF']), r1=-1 & 0xFFFFFFFF)
        before = c.bin_writes
        s0 = c.status()['strength']
        c.run(c.w(V26), r0=0)
        self.assertEqual(c.status()['strength'], s0)                  # LUT 0.2.3test: the box is the window, not the strength
        data = c.written[LN.BIN]; p = struct.unpack_from('<I', data, 76)[0] + 64
        self.assertEqual(struct.unpack_from('<I', data, p + 164)[0], 1)   # lib_entry.window: -1 kept as 1
        self.assertEqual(c.bin_writes - before, 1)                    # one save: strength_set once (pick: same cube)
        c.run(c.w(V25), r0=0); c.run(c.w(V26), r0=0)                  # nothing changed: nothing saved
        self.assertEqual(c.bin_writes - before, 1)

    # ------------------------------------------------------------------ recording
    def recording_case(self, flag, selector):
        c = self.cam()
        c.put(0xC347D1D4, selector)
        c.mu.mem_write(flag, b'\1')
        c.run(c.w(V25), r0=0)
        self.pick(c, 17)                                              # B while recording
        c.run(c.w(V26), r0=0)
        self.assertEqual(c.cs(O_PEND_PICK), 1)                        # not delivered
        self.assertGreaterEqual(c.cs(O_DEFERRED), 1)
        self.assertEqual(LN.L.recover(self.doc, c.written.get(LN.BIN, c.files[LN.BIN]))['active'], self.doc['luts'][0]['id'])
        c.mu.mem_write(flag, b'\0')
        self.close(c)                                                 # the next close after the take
        self.assertEqual(c.cs(O_PEND_PICK), 0)
        self.assertEqual(LN.L.recover(self.doc, c.written.get(LN.BIN, c.files[LN.BIN]))['active'], self.doc['luts'][1]['id'])

    def test_recording_defers_the_callbacks_flag_at_0x157(self):
        self.recording_case(0xC347E08F, 0)

    def test_recording_defers_the_callbacks_flag_at_0x3d(self):
        self.recording_case(0xC3476609, 0x21)

    # ------------------------------------------------------------------ old RAW-View, LUT alone
    def test_old_raw_view_releases_col_share_and_nothing_is_written(self):
        files = dict(self.files); files['\\fpSup\\RAWV.BIN'] = CN.ClistNativeTests.old_rawview_header()
        c = self.cam(files)
        self.assertEqual(c.api(), 0)
        for name, a in OTHER_SITES.items():
            self.assertEqual(c.w(a), stock(a), name)
        self.assertEqual(c.w(FV), 0x60681840)
        self.assertTrue(any('old RAW-View' in l for l in c.log_lines()), c.log_lines())

    def test_a_raw_view_client_or_a_disabled_old_one_keeps_col_share(self):
        new = dict(self.files); new['\\fpSup\\RAWV.BIN'] = CN.ClistNativeTests.old_rawview_header(CU.RAWVIEW_CLIENT)
        self.assertNotEqual(self.cam(new).api(), 0)
        both = dict(new); both['\\fpSup\\RAW-View_v0.3.1.BIN'] = CN.ClistNativeTests.old_rawview_header()
        self.assertNotEqual(self.cam(both).api(), 0)                   # the newer one loads (and is a client)
        off = dict(self.files); off['\\fpSup\\RAWV.BIN'] = CN.ClistNativeTests.old_rawview_header()
        off['\\fpSup\\LOADER.BIN'] = CS.B.with_disabled(off['\\fpSup\\LOADER.BIN'], ['RAWV'])
        c = self.cam(off)
        self.assertNotEqual(c.api(), 0)
        self.assertEqual(c.clist()['n'], 2)

    def test_lut_alone_writes_no_colour_root_or_dng_point_and_the_manager_works(self):
        files = {p: d for p, d in self.files.items() if p != COLS_FILE}
        c = self.cam(files)
        self.assertEqual(c.api(), 0)
        for name, a in OTHER_SITES.items():
            self.assertEqual(c.w(a), stock(a), name)
        for a in DNG_SITES + (0xC010A160, 0xC096FD74, 0xC096FCE4):
            self.assertEqual(c.w(a), stock(a), hex(a))
        lut = [l for l in c.log_lines() if 'LUT_v' in l and '.BIN' in l]
        self.assertEqual(int(lut[-1].split()[2], 16), 0)             # LOADED, no claim
        api, _ = c.lut()
        self.assertEqual(c.w(api + 9 * 4), 8)
        c.open_color()
        self.assertEqual(c.vars['LC_Header'][1], 'LUT (2/12)')
        self.assertEqual(c.vars['LC_OK'][1], 'COLOR list needs COL-Share')
        self.assertEqual(c.invoke(8, 1), 0)                           # library_pick still works

    # ------------------------------------------------------------------ power-off, warm boot
    def test_power_off_puts_every_word_back_and_the_setter_stays_stock(self):
        c = self.cam()
        self.pick(c, 16)                                              # A: the library's active row, its set held
        self.assertNotEqual(c.roots(), ROOT_STOCK)
        for k in KEYS: c.put(k, 0x1234)
        ctx = c.stub_ctx()
        c.power_off()
        self.assertEqual(c.roots(), ROOT_STOCK)
        for name, a in OTHER_SITES.items():
            self.assertEqual(c.w(a), stock(a), name)
        self.assertEqual(c.w(FV), 0x60681840)
        self.assertEqual([c.w(k) for k in KEYS], [0xFFFFFFFF] * 3)
        self.assertEqual((c.w(ctx + O_DOWN), c.w(ctx + O_POFFS) >= 1), (1, True))

    def test_power_off_routine_alone_restores_the_root(self):
        """COL-Share's own routine (without the loader's journal): the root and the caches."""
        c = self.cam()
        self.pick(c, 16)
        po = c.stub_ctx() + _LAY['pend_pick'] + 20                   # struct cols .poff
        self.assertEqual(c.w(po), po - 8)
        c.call(c.w(c.w(po) + 12), r0=po, r1=4, sp=(U.N.T3.STACK - 0x1000) & ~7 | 4)
        self.assertEqual(c.roots(), ROOT_STOCK)
        log = c.root_writes()
        self.pick(c, 17)                                              # after it: no root write
        self.assertEqual(log, [])

    def test_a_warm_boots_residue_is_repaired_by_the_claims(self):
        """A past boot's words (no power-off ran): the claim writes stock first, the boot is as a cold one."""
        res = {CN.SITES['MC']: 0xEB000000, ROOT + 0x08: 0x40404040, ROOT + 0x4C: 13, 0xC1D6ED48: 0x00009841, FV: 0xF000B800}
        c = self.cam(residue=res)
        self.assertEqual(c.api() != 0, True)
        rep = [l for l in c.log_lines() if l.startswith('%02X' % 12)]   # L_REPAIRED
        self.assertGreaterEqual(len(rep), 4, c.log_lines())
        self.assertEqual(c.cs(O_STOCK + 8), ROOT_STOCK[0x08][0])        # the snapshot is stock
        self.assertEqual(self.state(c), self.state(self.cam()))
        c.power_off()
        self.assertEqual(c.w(CN.SITES['MC']), stock(CN.SITES['MC']))
        self.assertEqual(c.roots(), ROOT_STOCK)

    def test_full_power_off_lists_leave_lut_ready_and_col_share_loaded(self):
        """Camera 2026-11-08: XC_PowerOffMgr's lists (ten slots each) were full -> LUT's own registration failed,
        lvb_install returned 7, no records, no grading.  LUT registers nothing now; COL-Share's is optional."""
        ref = self.cam()
        base = len([o for o, _ in ref.registered if o != ref.stub_ctx() + _LAY['pend_pick'] + 20])   # the loader's own

        class Full(Camera):
            def _hook(self, mu, addr, size, data):
                if addr == 0xC0024118 and len(self.registered) >= base:
                    return self._ret(0)                               # the list is full
                return super()._hook(mu, addr, size, data)
        c = Full.__new__(Full); c.residue = None
        Full.__init__(c, self.files, self.ar)
        self.assertNotEqual(c.api(), 0)
        self.assertEqual(c.cs(_LAY['pend_pick'] + 52), 3)            # poff_missing: both lists
        lv = [w for w in struct.unpack('<1024I', bytes(c.mu.mem_read(c.lut()[1], 4096)))]
        at = lv.index(0x3142564C)
        self.assertEqual(lv[at + 1], 1)                               # lvb ready
        self.assertEqual(lv[at + 61], 0)                              # lvb_result 0 (after lvb's 11-10 counters)
        self.assertEqual(c.cs(O_REC + 4, 2) != [0, 0], True)          # the records are in
        self.pick(c, 16)                                              # A, the picked one (11-10: only its set exists)
        self.assertNotEqual(c.roots(), ROOT_STOCK)                    # and a row grades

    def test_lut_registers_no_power_off_routine(self):
        c = self.cam()
        _api, state = c.lut()
        self.assertFalse(any(state <= o < state + 4096 for o, _ in c.registered))

    # ------------------------------------------------------------------ v4: the gain sites (Bei 12-11)
    def gain_state(self, c):
        ctx = c.stub_ctx()
        n = c.w(ctx + _LAY['ngent'])
        ents = [struct.unpack('<4I', bytes(c.mu.mem_read(ctx + _LAY['gent'] + 16 * i, 16))) for i in range(n)]
        return dict(held=c.w(c.api() + 44), ents=ents, veneer=c.w(ctx + _LAY['gain_veneer']),
                    row_g=[c.w(ctx + _LAY['row_g'] + 4 * j) for j in range(CU.ROWS_PRODUCT + 1)])

    def test_the_gain_sites_are_col_shares_and_lut_hands_its_two_stubs_in(self):
        c = self.cam()
        g = self.gain_state(c)
        self.assertEqual(g['held'], 0)
        for site, off in ((GS_SITE, 0), (DG_SITE, 16)):
            v = c.stub_at(site)
            self.assertEqual(v, g['veneer'] + off)
            self.assertEqual((c.w(v), c.w(v + 4), c.w(v + 8)), (0xE59F0000, 0xE59FF000, c.stub_ctx()))   # r0 = struct cols
        self.assertEqual(len(g['ents']), 1)
        ctx, gs, dg, sup = g['ents'][0]
        self.assertEqual(sup, LUT_ID)
        self.assertEqual(c.w(ctx), 0x314E4147)                          # LUT's gain block (lvb.c LVB_GN_MAGIC)
        self.assertEqual((c.w(gs), c.w(dg)), (GS_WORD, DG_WORD))         # lvb_gs_stub / lvb_dg_stub start with the original
        self.assertEqual(c.lut_gain_result(), 0)
        rows = c.clist()['n']
        self.assertEqual(g['row_g'][1:rows + 1], [c.stub_ctx() + _LAY['gent']] * rows)   # every LUT row -> LUT's entry
        self.assertEqual(set(g['row_g'][rows + 1:]) | {g['row_g'][0]}, {0})

    def test_raw_view_0_4_0_keeps_the_gain_sites_and_col_share_still_loads(self):
        """RAW-View 0.4.0test claims A / B itself (SL_EXCL; a refusal RELEASEs it whole): COL-Share leaves them, LUT's
        gain rule is off (1), the list works.  0.4.1 (RAWVIEW_GAIN) hands its stubs in: COL-Share claims."""
        files = dict(self.files); files['\\fpSup\\RAWV.BIN'] = CN.ClistNativeTests.old_rawview_header(CU.RAWVIEW_CLIENT)
        c = self.cam(files)
        self.assertNotEqual(c.api(), 0)
        g = self.gain_state(c)
        self.assertEqual((g['held'], g['ents'], g['veneer']), (1, [], 0))
        self.assertEqual((c.w(GS_SITE), c.w(DG_SITE)), (GS_WORD, DG_WORD))
        self.assertEqual(c.lut_gain_result(), 1)
        self.assertEqual(c.clist()['n'], 2)
        files['\\fpSup\\RAW-View_v0.4.1test.BIN'] = CN.ClistNativeTests.old_rawview_header(CU.RAWVIEW_GAIN)
        c = self.cam(files)
        self.assertEqual(self.gain_state(c)['held'], 0)                    # the newest loads: a gain() client
        self.assertEqual(c.w(GS_SITE) >> 24, 0xEB)
        off = dict(self.files); off['\\fpSup\\RAWV.BIN'] = CN.ClistNativeTests.old_rawview_header(CU.RAWVIEW_CLIENT)
        off['\\fpSup\\LOADER.BIN'] = CS.B.with_disabled(off['\\fpSup\\LOADER.BIN'], ['RAWV'])
        self.assertEqual(self.gain_state(self.cam(off))['held'], 0)        # off in SupManager: ours

    def test_a_site_held_by_another_sup_leaves_col_share_and_the_list_working(self):
        src = Path(self.temp.name) / 'gainhold.c'
        src.write_text('#include "sloader4.h"\nint sup_entry(void *b, const struct sl_svc *svc, const char *p) {\n'
                       '    (void)b; (void)p; uint32_t w = 0xE59C6000u;\n'
                       '    return svc->claim(svc, 0xC032F728u, 4u, &w, SL_EXCL) == SL_OK ? SL_KEEP : SL_RELEASE; }\n')
        files = dict(self.files); files['\\fpSup\\AAHOLD.BIN'] = LN.P.B.c_sup(src, 'HOLD', name='Holder')
        c = self.cam(files)
        g = self.gain_state(c)
        self.assertEqual((g['held'], g['ents'], g['veneer']), (5, [], 0))
        self.assertEqual((c.w(GS_SITE), c.w(DG_SITE)), (GS_WORD, DG_WORD))   # A claimed, never armed
        self.assertEqual(c.lut_gain_result(), 5)
        self.assertEqual(c.clist()['n'], 2)

    def test_a_warm_restarts_residue_on_the_gain_sites_is_repaired_then_armed(self):
        c = self.cam(residue={GS_SITE: 0xEB0DEAD0, DG_SITE: 0xE1A00000})  # a past boot's bl / anything
        rep = [l for l in c.log_lines() if l.startswith('0C')]
        for a in (GS_SITE, DG_SITE):
            self.assertTrue(any('%08X' % a in l and 'COL-Share' in l for l in rep), (hex(a), rep))
        g = self.gain_state(c)
        self.assertEqual((g['held'], len(g['ents'])), (0, 1))
        self.assertEqual((c.stub_at(GS_SITE), c.stub_at(DG_SITE)), (g['veneer'], g['veneer'] + 16))
        self.assertEqual(c.lut_gain_result(), 0)

    # fake clients' code: outside the firmware's range (the harness refuses unmodelled 0xC... code), below the stack
    FAKE_CODE = 0x45FF0100
    SEQ = 0x45FF0F00

    def fake_gs(self, c, at, k, r2=None):
        """gs k: SEQ = SEQ << 4 | k; the original ldr r2, [r5, #0xc]; r2 = r2 if given; r3 / ip trashed."""
        words = [0xE5901000, 0xE5913000, 0xE1A03203, 0xE3833000 | k, 0xE5813000, 0xE595200C]
        words += [0xE3A02000 | r2] if r2 is not None else []
        words += [0xE3A03000, 0xE3A0C000, 0xE12FFF1E]
        c.mu.mem_write(at, struct.pack(f'<{len(words)}I', *words))
        return at

    def fake_dg(self, c, at, val):
        """dg: the original ldr r6, [ip]; r6 = val."""
        c.mu.mem_write(at, struct.pack('<3I', 0xE59C6000, 0xE3A06000 | val, 0xE12FFF1E))
        return at

    def add_fakes(self, c, ents):
        """Append gent entries [(ctx, gs, dg, sup)] after LUT's (as gain() would)."""
        ctx = c.stub_ctx()
        n = c.w(ctx + _LAY['ngent'])
        for i, e in enumerate(ents):
            c.mu.mem_write(ctx + _LAY['gent'] + 16 * (n + i), struct.pack('<4I', *e))
        c.put(ctx + _LAY['ngent'], n + len(ents))

    def site_a(self, c, state=0):
        from unicorn import arm_const as A
        keep = {A.UC_ARM_REG_R4: 0x44444444, A.UC_ARM_REG_R7: 0x77777777, A.UC_ARM_REG_R8: 0x88888888,
                A.UC_ARM_REG_R9: 0x99999999, A.UC_ARM_REG_R10: 0xAAAAAAAA, A.UC_ARM_REG_R11: 0xBBBBBBBB}
        helper = U.U.F6.FAKE + 0xA800
        c.put(helper + 0xC, state)
        for r, v in {**keep, A.UC_ARM_REG_R5: helper, A.UC_ARM_REG_R6: 936}.items():
            c.mu.reg_write(r, v)
        c.put(self.SEQ, 0)
        sp = (U.N.T3.STACK - 0x1000) & ~7
        _r0, sp_after = c.call(c.stub_at(GS_SITE), r0=0x0BADF00D, r2=0x12345678, sp=sp)
        self.assertEqual(sp_after, sp)
        self.assertEqual({r: c.mu.reg_read(r) for r in keep}, keep)
        self.assertEqual((c.mu.reg_read(A.UC_ARM_REG_R5), c.mu.reg_read(A.UC_ARM_REG_R6)), (helper, 936))
        return c.r(U.N.T3.UC_ARM_REG_R2), c.w(self.SEQ)

    def test_site_a_runs_every_clients_gs_in_order_and_the_first_change_wins(self):
        c = self.cam()
        F = self.FAKE_CODE
        seqp = self.SEQ + 0x10; c.put(seqp, self.SEQ)                    # the fakes' ctx: a pointer to SEQ
        self.add_fakes(c, [(seqp, 0, self.fake_dg(c, F + 0x40, 0x55), 0x32414B46),   # dg only: A skips it
                           (seqp, self.fake_gs(c, F + 0x80, 2, r2=9), 0, 0x33414B46),
                           (seqp, self.fake_gs(c, F + 0xC0, 3, r2=5), 0, 0x34414B46)])   # CS_CLIENTS (4) with LUT's
        r2, seq = self.site_a(c, 0)
        self.assertEqual(seq, 0x23)                                        # 2 then 3, in gain() order, after LUT's
        self.assertEqual(r2, 9)                                            # LUT kept the firmware's 0, 2's 9 is the first change
        r2, seq = self.site_a(c, 3)                                        # recording: every gs runs, LUT keeps 3
        self.assertEqual((r2, seq), (9, 0x23))
        self.add_fakes(c, [])
        ctx = c.stub_ctx()
        c.put(ctx + _LAY['ngent'], 3)                                      # without 3: 2's alone
        self.assertEqual(self.site_a(c, 1), (9, 0x2))
        c.put(c.stub_ctx() + _LAY['ngent'], 1)
        self.assertEqual(self.site_a(c, 0), (0, 0))                        # LUT alone: the firmware's

    def site_b(self, c, gain=0x2000):
        from unicorn import arm_const as A
        w = U.U.F6.FAKE + 0xA900
        c.put(w, gain)
        c.mu.reg_write(A.UC_ARM_REG_R12, w); c.mu.reg_write(A.UC_ARM_REG_R5, 0); c.mu.reg_write(A.UC_ARM_REG_R6, 0x5A5A5A5A)
        sp = (U.N.T3.STACK - 0x1000) & ~7 | 4
        _r0, sp_after = c.call(c.stub_at(DG_SITE), r0=0x0BADF00D, sp=sp)
        self.assertEqual(sp_after, sp)
        return c.mu.reg_read(A.UC_ARM_REG_R6)

    def test_site_b_goes_only_to_the_shown_rows_client(self):
        c = self.cam()
        ctx = c.stub_ctx()
        self.add_fakes(c, [(0, 0, self.fake_dg(c, self.FAKE_CODE + 0x40, 0x55), 0x31414B46)])
        fake = ctx + _LAY['gent'] + 16
        self.assertEqual(self.site_b(c), 0x2000)                           # stock root or LUT's row: never the fake's
        shown, rec = c.w(ctx + O_SHOWN), c.w(ctx + O_SHOWN_REC)
        row = shown or 1
        c.put(ctx + O_SHOWN, row); c.put(ctx + O_SHOWN_REC, rec or 0x45FF0E00)
        c.put(ctx + _LAY['row_g'] + 4 * row, fake)
        self.assertEqual(self.site_b(c), 0x55)                             # the shown row's client's dg
        c.put(ctx + O_SHOWN_REC, 0)
        self.assertEqual(self.site_b(c), 0x2000)                           # the root stock: the original
        c.put(ctx + O_SHOWN_REC, rec or 0x45FF0E00); c.put(ctx + _LAY['row_g'] + 4 * row, 0)
        self.assertEqual(self.site_b(c), 0x2000)                           # a row whose client has no gain()

    def test_power_off_puts_the_gain_sites_back(self):
        c = self.cam()
        self.assertEqual(c.w(GS_SITE) >> 24, 0xEB)
        c.power_off()
        self.assertEqual((c.w(GS_SITE), c.w(DG_SITE)), (GS_WORD, DG_WORD))

    # ------------------------------------------------------------------ size
    def test_resident_sizes(self):
        _blob, facts = CS.build()
        self.assertLessEqual(facts['block_bytes'], CS.RESIDENT_MAX)
        _lut, lf = LN.P.build_sup(collection=self.doc)
        self.assertLessEqual(lf['block_bytes'], LUT_BLOCK_BEFORE)        # LUT's resident must not grow
        # file_bytes vs LUT_FILE_BEFORE dropped (2026-12-12, 0.2.8test): the file grew with LUT 0.2.x's own window tables
        # (666400 B), not with COL-Share; the resident block (what the camera holds) is still checked above


# LUT.BIN for this class's library before COL-Share (the clist.c build, 2026-11-07 backup), measured
# (lut-before-colshare: block 748416 B, file 603396 B; after: 723520 / 578516)
LUT_BLOCK_BEFORE, LUT_FILE_BEFORE = 748416, 603396


if __name__ == '__main__':
    unittest.main()
