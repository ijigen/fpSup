#!/usr/bin/env python3
"""LOSS.BIN (build_v4_lossless.py) under the real Loader v4 core (unicorn).

    python3 -B -m unittest test_v4_lossless        (from fpSup/lossless)

The recording code is v3's, covered by test_v3_lossless.py and the native
tests; this checks what v4 changed: the header and cached execution, the ten
claims (no string site), the Lossless RAW row on the fpSup page driving the
value the REC decision reads, the saved record, power-off.
"""
import pathlib, struct, sys, tempfile, unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'loader-v4')]
import build_v4_lossless as L4                           # noqa: E402
import build_card as C                                   # noqa: E402
import build_v4 as B                                     # noqa: E402
import test_v4 as T                                      # noqa: E402

STRING_SITES = C.SHARED_SITES
SITES = {a: s for a, (s, _) in C.SITES.items() if a not in STRING_SITES}
ENGINE = 0x300D0000
ROW = '<HHIIIIIII'                                        # struct sl_row (32 B)


class LosslessCamera(T.Camera):
    """v4's camera, with the IRQ routines lossless reaches at load."""
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        for at, name in ((0xC000EC14, 'IRQ_OFF'), (0xC000EC24, 'IRQ_ON')):
            self.mu.mem_write(at, struct.pack('<I', 0xE12FFF1E))
            self.by_addr[at] = name


class LosslessV4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory(prefix='fpl-v4-test-') as t:
            cls.sup, cls.facts = L4.sup_file(pathlib.Path(t))
        from armasm import symbols
        cls.sym = symbols(HERE / 'native' / 'card.S', cls.facts['defines'])

    def boot(self, *others, sup=None):
        cam = LosslessCamera(*T.card(*others, ('LOSS.BIN', sup or self.sup)))
        cam.boot()
        self.assertIsNone(cam.error)
        return cam

    def stock(self, cam, a):
        return struct.unpack_from('<I', cam.img, a - 0xC0000000)[0]

    def row(self, cam):
        self.assertEqual(cam.callsvc('page_count'), 1)
        p = cam.callsvc('page_row', 0)
        return struct.unpack(ROW, cam.mu.mem_read(p, 32))

    def fn(self, cam, f, *args):
        return cam.call(f & ~1, *args, thumb=bool(f & 1))[0]

    # ---- header and load -------------------------------------------------
    def test_header(self):
        h = struct.unpack_from('<12I', self.sup)
        self.assertEqual((h[0], h[1], h[2]), (B.SL4_MAGIC, 48, len(self.sup)))
        self.assertEqual(h[4], 48)                                         # entry: card.S `entry`
        self.assertEqual(h[8], B.SL_F_CACHED_OK)
        self.assertEqual(h[7], 5)                                          # page_add, file_is
        name = self.sup[h[11]:self.sup.index(b'\0', h[11])]
        self.assertEqual(name, b'Lossless')
        self.assertLessEqual(h[11] + 9, 48 + self.facts['state_off'])      # before the state

    def test_loads_cached_claims_ten_sites_and_the_engine(self):
        cam = self.boot()
        loaded = T.blocks(cam)
        self.assertIn('LOSS.BIN', loaded)
        at = loaded['LOSS.BIN']
        self.assertTrue(at >= 0xC0000000 and at % 64 == 0, hex(at))
        self.assertEqual(sorted(a for a, n, _ in cam.journal()), sorted(SITES))
        for a in STRING_SITES:                                             # the core's alone
            self.assertNotIn(a, [x for x, _, _ in cam.journal()])
        for a in SITES:                                                    # every site armed
            self.assertNotEqual(cam.w(a), SITES[a], hex(a))
        self.assertEqual(cam.tasks[-1] & 0xF0000000, 0xC0000000)           # the codec task, cached

    def test_power_off_puts_every_site_back(self):
        cam = self.boot()
        cam.power_off()
        for a, s in SITES.items():
            self.assertEqual(cam.w(a), s, hex(a))

    # ---- the row ---------------------------------------------------------
    def test_the_row_is_a_toggle_on_the_fpsup_page(self):
        cam = self.boot()
        kind, n, title, value, get, set_, choices, open_, arg = self.row(cam)
        self.assertEqual((kind, n, value, open_), (2, 2, 0, 0))            # SL_ROW_TOGGLE
        self.assertEqual(cam.cstr(title), 'Lossless')                      # user 2026-10-25 (was Lossless-CDNG)
        self.assertEqual([cam.cstr(cam.w(choices + 4 * i)) for i in range(2)], ['OFF', 'ON'])
        at = T.blocks(cam)['LOSS.BIN']
        self.assertTrue(at <= arg < at + struct.unpack_from('<I', self.sup, 12)[0])   # resident
        self.assertEqual(self.fn(cam, get, arg), 1)                        # built ON (user 2026-10-24)

    def test_the_row_sets_what_rec_reads(self):
        cam = self.boot()
        _, _, _, _, get, set_, _, _, arg = self.row(cam)
        menu = arg                                                         # struct fpl_menu
        self.assertEqual(self.fn(cam, set_, arg, 1), 0)
        self.assertEqual(self.fn(cam, get, arg), 1)
        self.assertEqual(cam.w(menu + 4), 1)                               # value
        self.assertEqual(cam.w(menu + 28), 1)                              # sets
        self.assertNotEqual(self.fn(cam, set_, arg, 2), 0)                 # not a choice
        self.assertEqual(self.fn(cam, get, arg), 1)
        self.assertEqual(self.fn(cam, set_, arg, 0), 0)
        self.assertEqual(self.fn(cam, get, arg), 0)

    # ---- room on the card (card.c struct fpl_card room, 2026-12-19) -------
    SITE_DIR, SITE_ROOM = 0xC0378B1C, 0xC0374A38
    SPACE, MEDIA = 0xC359BE2C, 0xC359BD34
    CTX, REQ, SEEN = 0xC3F00100, 0xC3F00400, 0xC3F00800

    def room_cam(self, live=1, limit=216000, cluster=0x20000):
        """A booted camera with the firmware's ceiling and folder maker replaced by
        stubs (C03A48E8 -> limit, seen arguments kept; C03A4D00 keeps r0/r1),
        its free-space count on slot 1, and the card state's hold_live set."""
        cam = self.boot()
        lay = self.facts['layout']
        st = T.blocks(cam)['LOSS.BIN'] + 48 + self.facts['state_off']
        self.assertEqual(cam.w(st + lay['magic']), 0x44524143)
        put = lambda a, *w: cam.mu.mem_write(a, struct.pack(f'<{len(w)}I', *w))
        # C03A48E8: [SEEN+8] = r1, [SEEN+12] = [r0], [SEEN+16] = [r0+4]; r0 = limit
        put(0xC03A48E8, 0xE59F3018, 0xE5831008, 0xE5902000, 0xE583200C,    # ldr r3,=SEEN; str r1; ldr r2,[r0]; str r2
            0xE5902004, 0xE5832010, 0xE59F0004, 0xE12FFF1E,                # ldr r2,[r0,4]; str r2; ldr r0,=limit; bx lr
            self.SEEN, limit)
        # C03A4D00: [SEEN] = r0, [SEEN+4] = r1; r0 = 1
        put(0xC03A4D00, 0xE59F200C, 0xE5820000, 0xE5821004, 0xE3A00001, 0xE12FFF1E, self.SEEN)
        put(self.SEEN, 0, 0, 0, 0, 0)
        put(self.SPACE, 0, 0, 0, 0, 1, 0)
        put(self.MEDIA + 0x28 + 0x10, cluster)
        put(st + lay['hold_live'], live)
        return cam, st, lay, put

    def run_site(self, cam, site, r0, r1, sp=None):
        """Execute the patched site word itself and stop at the next instruction."""
        from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4, UC_ARM_REG_R5,
                                       UC_ARM_REG_R6, UC_ARM_REG_SP, UC_ARM_REG_LR)
        mu = cam.mu
        sp = sp or T.T3.STACK - 0x1004
        for reg, v in ((UC_ARM_REG_R0, r0), (UC_ARM_REG_R1, r1), (UC_ARM_REG_R4, self.REQ),
                       (UC_ARM_REG_R5, 0x55555555), (UC_ARM_REG_R6, self.CTX), (UC_ARM_REG_SP, sp),
                       (UC_ARM_REG_LR, 0xDEAD0000)):
            mu.reg_write(reg, v)
        mu.emu_start(site, site + 4, count=2_000_000)
        if cam.error:
            raise cam.error
        self.assertEqual(mu.reg_read(UC_ARM_REG_SP), sp)
        self.assertEqual(mu.reg_read(UC_ARM_REG_R4), self.REQ)
        self.assertEqual(mu.reg_read(UC_ARM_REG_R5), 0x55555555)
        self.assertEqual(mu.reg_read(UC_ARM_REG_R6), self.CTX)
        return mu.reg_read(UC_ARM_REG_R0)

    def test_an_admitted_takes_folder_is_made_for_eight_times_the_frames(self):
        for sp in (T.T3.STACK - 0x1004, T.T3.STACK - 0x1008):              # both stack alignments
            cam, st, lay, put = self.room_cam()
            put(self.CTX + 0x9C, 1000)
            self.assertEqual(self.run_site(cam, self.SITE_DIR, 0x1234, 1000, sp), 1)
            self.assertEqual((cam.w(self.SEEN), cam.w(self.SEEN + 4)), (0x1234, 8000))
            self.assertEqual(cam.w(self.SEEN + 8), self.REQ + 0x10)        # the format asked about
            self.assertEqual((cam.w(self.SEEN + 12), cam.w(self.SEEN + 16)), (0xFFFFFFFF, 0x7FFFFFFF))
            self.assertEqual(cam.w(self.CTX + 0x9C), 1000)                 # frame_cap itself: stock
            self.assertEqual(cam.w(self.SPACE), 0)                         # the real count: untouched
            for k, v in (('armed', 1), ('stock_cap', 1000), ('limit', 216000), ('dir_cap', 8000),
                         ('cluster', 0x20000), ('last_cap', 1000), ('pending', 0)):
                self.assertEqual(cam.w(st + lay['room.' + k]), v, k)

    def test_the_folder_never_passes_the_firmwares_own_ceiling(self):
        cam, st, lay, put = self.room_cam()
        put(self.CTX + 0x9C, 100000)
        self.run_site(cam, self.SITE_DIR, 0x1234, 100000)
        self.assertEqual(cam.w(self.SEEN + 4), 216000)
        self.assertEqual(cam.w(st + lay['room.dir_cap']), 216000)

    def test_a_take_not_admitted_or_at_the_ceiling_or_odd_is_stock(self):
        for live, cap, ctxcap, limit, cluster in ((0, 1000, 1000, 216000, 0x20000),   # Lossless not holding
                                                  (1, 216000, 216000, 216000, 0x20000),  # already the ceiling
                                                  (1, 1000, 999, 216000, 0x20000),    # not the context we think
                                                  (1, 1000, 1000, 216000, 0x30000),   # cluster not a power of two
                                                  (1, 1000, 1000, 216000, 0)):
            cam, st, lay, put = self.room_cam(live, limit, cluster)
            put(self.CTX + 0x9C, ctxcap)
            put(st + lay['room.armed'], 1)                                 # a previous take's
            self.run_site(cam, self.SITE_DIR, 0x1234, cap)
            self.assertEqual((cam.w(self.SEEN), cam.w(self.SEEN + 4)), (0x1234, cap))
            self.assertEqual(cam.w(st + lay['room.armed']), 0)
            self.assertEqual(cam.w(self.CTX + 0x9C), ctxcap)

    def armed(self, cam, st, lay, put, cap=1000, dir_cap=8000):
        put(self.CTX + 0x9C, cap)
        self.run_site(cam, self.SITE_DIR, 0x1234, cap)
        self.assertEqual(cam.w(st + lay['room.dir_cap']), dir_cap)

    def space(self, cam):
        return cam.w(self.SPACE) | cam.w(self.SPACE + 4) << 32

    def test_saved_clusters_go_back_before_the_frame_is_taken_off(self):
        PF = 0x400000
        cam, st, lay, put = self.room_cam()
        self.armed(cam, st, lay, put)
        put(self.SPACE, 0xFFFFF000, 0)                                     # the give-back carries
        put(st + lay['room.pending'], 2 * PF + 0x1000)
        self.assertEqual(self.run_site(cam, self.SITE_ROOM, self.SPACE, PF), 1)   # the firmware's own answer
        self.assertEqual(self.space(cam), 0xFFFFF000 + 2 * PF + 0x1000 - PF)
        self.assertEqual(cam.w(self.CTX + 0x9C), 1002)
        for k, v in (('pending', 0), ('rem', 0x1000), ('extra', 2), ('last_cap', 1002), ('per_frame', PF)):
            self.assertEqual(cam.w(st + lay['room.' + k]), v, k)
        # nothing new saved: only the firmware's own subtraction
        self.assertEqual(self.run_site(cam, self.SITE_ROOM, self.SPACE, PF), 1)
        self.assertEqual(self.space(cam), 0xFFFFF000 + 2 * PF + 0x1000 - 2 * PF)
        self.assertEqual(cam.w(self.CTX + 0x9C), 1002)
        # the remainder is kept: 0x1000 + (PF - 0x1000) = one more frame
        put(st + lay['room.pending'], PF - 0x1000)
        self.run_site(cam, self.SITE_ROOM, self.SPACE, PF)
        self.assertEqual(cam.w(self.CTX + 0x9C), 1003)
        self.assertEqual(cam.w(st + lay['room.rem']), 0)

    def test_the_cap_stops_at_what_the_folder_was_made_for(self):
        PF = 0x400000
        cam, st, lay, put = self.room_cam()
        self.armed(cam, st, lay, put, cap=10, dir_cap=80)
        put(self.SPACE, 0, 4)
        put(st + lay['room.pending'], 100 * PF)
        self.run_site(cam, self.SITE_ROOM, self.SPACE, PF)
        self.assertEqual(cam.w(self.CTX + 0x9C), 80)
        self.assertEqual(self.space(cam), (4 << 32) + 99 * PF)             # the space is still told the truth

    def test_a_cap_someone_else_changed_is_left_alone(self):
        PF = 0x400000
        cam, st, lay, put = self.room_cam()
        self.armed(cam, st, lay, put)
        put(self.SPACE, 0x10000000, 0)
        put(self.CTX + 0x9C, 0)                                            # the firmware's own reset
        put(st + lay['room.pending'], 2 * PF)
        self.run_site(cam, self.SITE_ROOM, self.SPACE, PF)
        self.assertEqual(self.space(cam), 0x10000000 - PF)
        self.assertEqual(cam.w(self.CTX + 0x9C), 0)
        self.assertEqual((cam.w(st + lay['room.armed']), cam.w(st + lay['room.lost'])), (0, 1))

    def test_a_take_without_lossless_only_gets_the_firmwares_subtraction(self):
        PF = 0x400000
        cam, st, lay, put = self.room_cam(live=0)
        put(self.CTX + 0x9C, 1000)
        self.run_site(cam, self.SITE_DIR, 0x1234, 1000)
        put(self.SPACE, 0x10000000, 0)
        put(st + lay['room.pending'], 2 * PF)                              # stale: must not be used
        self.assertEqual(self.run_site(cam, self.SITE_ROOM, self.SPACE, PF), 1)
        self.assertEqual(self.space(cam), 0x10000000 - PF)
        self.assertEqual(cam.w(self.CTX + 0x9C), 1000)
        put(self.SPACE, PF, 0)                                             # not more than one frame left
        self.assertEqual(self.run_site(cam, self.SITE_ROOM, self.SPACE, PF), 0)

    def with_record(self, on, check=None):
        sup = bytearray(self.sup)
        at = 48 + self.sym['settings']
        magic = 0x54534C46
        chk = magic ^ 1 ^ on ^ 0xFFFFFFFF if check is None else check
        struct.pack_into('<4I', sup, at, magic, 1, on, chk)
        return bytes(sup)

    def test_the_record_is_built_on_at_48_plus_settings(self):
        # v4 installs ON (user 2026-10-24); v3 stays built OFF
        at = 48 + self.sym['settings']
        self.assertEqual(struct.unpack_from('<4I', self.sup, at),
                         (0x54534C46, 1, 1, 0x54534C46 ^ 1 ^ 1 ^ 0xFFFFFFFF))

    def test_a_saved_off_starts_the_row_off(self):
        cam = self.boot(sup=self.with_record(0))
        _, _, _, _, get, _, _, _, arg = self.row(cam)
        self.assertEqual(self.fn(cam, get, arg), 0)                        # the user's OFF wins

    def test_a_saved_on_starts_the_row_on(self):
        cam = self.boot(sup=self.with_record(1))
        _, _, _, _, get, _, _, _, arg = self.row(cam)
        self.assertEqual(self.fn(cam, get, arg), 1)

    def test_a_damaged_record_starts_off(self):
        cam = self.boot(sup=self.with_record(1, check=0x12345678))
        _, _, _, _, get, _, _, _, arg = self.row(cam)
        self.assertEqual(self.fn(cam, get, arg), 0)

    def test_the_fpsup_page_shows_the_row(self):
        import test_ui_v4 as U
        cam_cls = U.Cam

        class PageCamera(cam_cls):
            def __init__(self, *a, **kw):
                super().__init__(*a, **kw)
                for at, name in ((0xC000EC14, 'IRQ_OFF'), (0xC000EC24, 'IRQ_ON')):
                    self.mu.mem_write(at, struct.pack('<I', 0xE12FFF1E))
                    self.by_addr[at] = name
        U.Cam = PageCamera
        try:
            cam = U.boot(('LOSS.BIN', self.with_record(1)))
        finally:
            U.Cam = cam_cls
        self.assertIsNone(cam.error)
        s = U.slot(cam, 0)
        # a TOGGLE's Off / On are the fpSup page's stock texts (localized), shown by FT_Tog / FT_TOn
        self.assertEqual((s['N'], U.shown(s), s['Tog'], s['Visible']), ('Lossless', 'On', 1, 1))


if __name__ == '__main__':
    unittest.main()
