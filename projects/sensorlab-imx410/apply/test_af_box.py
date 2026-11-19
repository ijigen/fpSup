#!/usr/bin/env python3
"""H_AFBOX (2026-11-19, 0.0.14test): the AF-frame conversion FUN_c0686800 when the picture is a pillarbox on the
display (validation/20261119-af/LOG.md; Bei 2026-11-19: AF must work for every aspect Sensor Lab offers).

0.0.13test's hook compared the LV box (LV buffer pixels, up to 1620 x 1080) with D (the display's own size, measured
1024 x 682) and never fired; these tests run every case at the measured D and at two other display sizes, and
test_0_0_13_regression_... is named for that failure.

Offline, unicorn on the real image.  The whole of FUN_c0686800 (C0686800..C0686D30) is the ROM's, entered at its entry
with the product's hook installed by its own ap_init (claim, cave word, veneer, ap_hook).  Also the ROM's: memset
(C0015058), the pair getter FUN_c0436f28, the bin multipliers FUN_c022ee10 / FUN_c022ee90, FUN_c0436120 and
FUN_c0021c40.  Stubbed (AF_STUBS: they need boot-built objects), each with the value written beside it:

    C032C860 (out, 0x77)   the AF sensor grid S = {w, h} (imager mode table +4 / +8)
    C032C900 (0x77)        that mode's +0x54 (2 here: the measured standby path)
    C0436590 ()            the LV manager (0xC375D840; the real one also runs a once-only init)
    C04370E8 (mgr, out)    a handle to the LV snapshot: +0x58 raster w / h, +0x70 / +0x74 margins, +0xA0 / +0xA4 zoom,
                           +0xA8 / +0xAC bin enums
    C0437630 (mgr, out)    a handle FUN_c0436120 reads the "x3" flag from
    C0021C00 ()            the display manager: FUN_c0021c40 -> [+0x5C] -> +0xC0 / +0xC4 = D
    C022ED50 / C022EDB0    the two handles' releases

What is compared: the 14-word result against af_model.geometry (bit-exact, hooked and unhooked); the window
af_model.window makes of the ROM's unhooked result against the eleven windows measured on the camera; and -- the
physical check -- the window of the hooked result against af_model.true_win (the frame's corner in the fitted picture).

NOT covered (see LOG.md): the callers of FUN_c0686800 (C06861B8, C0686364, C0686500) and the writer FUN_c06862b0 are
not executed (window() is the Python model); the AF frame is fitted, not read; true_win places the frame's top-left
corner -- the firmware scales the frame's size by the image and its position by the display, so the window's CENTRE is
not checked (stock letterboxes have the same trait: HD measured 299, not 304); recording, AF-C, face detection, the
magnifier, HDMI's real D; the inlined copy of this arithmetic at 0xC022E7F4.

    cd projects/sensorlab-imx410/apply
    python3 -B -m unittest test_af_box
    python3 -B test_apply.py --mutate          # its MUTANTS list holds this handler's mutants (class AfBoxTests here)
"""
import pathlib, struct, sys, unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_argv = list(sys.argv)
import test_apply as T                                      # noqa: E402
import af_model as AF                                       # noqa: E402
sys.argv[:] = _argv
from unicorn import UC_HOOK_CODE                            # noqa: E402

FN, FN_END, SITE = 0xC0686800, 0xC0686D34, 0xC0686ACC
AF_STUBS = dict(AF_GRID=0xC032C860, AF_ASP=0xC032C900, AF_MGR=0xC0436590, AF_SNAP=0xC04370E8, AF_X3=0xC0437630,
                AF_DISP=0xC0021C00, AF_REL1=0xC022ED50, AF_REL2=0xC022EDB0)
# the ROM routines the conversion may run besides itself (name, begin, end); anything else in the image fails the call
AF_NATIVE = (('FUN_c0686800', FN, FN_END), ('memset', 0xC0015058, 0xC0015200), ('FUN_c0436f28', 0xC0436F28, 0xC0436F8C),
             ('FUN_c022ee10', 0xC022EE10, 0xC022EE90), ('FUN_c022ee90', 0xC022EE90, 0xC022EEF8),
             ('FUN_c0436120', 0xC0436120, 0xC0436134), ('FUN_c0021c40', 0xC0021C40, 0xC0021C50),
             ('cave', T.CAVE_ARENA, T.CAVE_ARENA + 0x1000))
SNAP, X3H, X3P, DISPM, DISP = 0xC3E06000, 0xC3E06400, 0xC3E06480, 0xC3E06800, 0xC3E06900
OUT, FRAME = T.WORK + 0x9000, T.WORK + 0x9100
D, S = AF.LCD, AF.GRID                                      # measured: the LCD's 1024 x 682; the standby grid = the raster
DISPLAYS = (D, (1620, 1080), (1920, 1080))                  # the measured one; 0.0.13test's assumption; a 16:9 display
BIN_ENUM = {1: 0, 3: 1, 5: 2}                               # FUN_c022ee10 / FUN_c022ee90: enum -> multiplier

# (name, LV box, standby visible): visible only sets C, the box's shape sets the geometry
BOXES = (('square', (1072, 1080), (1992, 1328)), ('4:3', (1440, 1080), (1776, 1332)),
         ('5:4', (1344, 1080), (1664, 1331)), ('tall', (800, 1080), (992, 1326)),
         ('3.5K 0.0.11', (1616, 1080), (2000, 1334)), ('near 3:2', (1620, 1080), (2000, 1334)),
         ('16:9', (1620, 912), (2000, 1125)), ('2.39:1', (1620, 678), (1984, 829)))
SQUARE_BOX, SQUARE_VIS = BOXES[0][1:]


def wraps(box, disp):
    """the firmware's own imgH for this pair on this display is past its letterbox term's range (>= D_h + 2)"""
    return (box[1] * disp[0] + (box[0] >> 1)) // box[0] >= disp[1] + 2


def frames(box, disp=D):
    """(name, frame on the S grid): the display's centre, and 64-unit frames 40 units inside the picture's corners"""
    pw, ph = (float(v) for v in AF.picture(disp, box))
    dw, dh = disp
    return (('centre', AF.lcd_frame(S, disp, dw / 2, dh / 2)),
            ('left-top', AF.lcd_frame(S, disp, (dw - pw) / 2 + 40, (dh - ph) / 2 + 40)),
            ('right-bottom', AF.lcd_frame(S, disp, (dw + pw) / 2 - 40, (dh + ph) / 2 - 40)))


class AfCam(T.Cam):
    """Cam + the machine state FUN_c0686800 reads (see the module text for every stub's value)"""
    def __init__(self, **kw):
        super().__init__(**kw)
        for n, a in AF_STUBS.items():
            self.stub(a, n)
        self.grid, self.asp, self.ran = S, 2, set()
        self.put(X3H + 4, X3P)
        self.put(DISPM + 0x5C, DISP)
        self.scene(pair=(1620, 911), vis=(1992, 1328))

    def _hook(self, mu, addr, size, data):
        name = self.by_addr.get(addr)
        if name not in AF_STUBS:
            return T.Cam._hook(self, mu, addr, size, data)
        try:
            r0, r1 = self.r(T.UC_ARM_REG_R0), self.r(T.UC_ARM_REG_R1)
            self.calls.append((name, r0, r1))
            if name == 'AF_GRID':
                assert r1 == 0x77, hex(r1)
                self.put(r0, self.grid[0]); self.put(r0 + 4, self.grid[1])
                return self.ret(0)
            if name == 'AF_ASP':
                assert r0 == 0x77, hex(r0)
                return self.ret(self.asp)
            if name == 'AF_MGR':
                return self.ret(T.LV_MGR)
            if name in ('AF_SNAP', 'AF_X3'):
                assert r0 == T.LV_MGR, hex(r0)
                self.put(r1, SNAP if name == 'AF_SNAP' else X3H)
                return self.ret(0)
            if name == 'AF_DISP':
                return self.ret(DISPM)
            return self.ret(0)                              # the handle releases
        except Exception as e:                              # pragma: no cover
            self.error = e
            mu.emu_stop()

    def scene(self, pair, vis, ras=S, zoom=(1023, 1023), binmul=(1, 1), k3=0, disp=D):
        """the LV state the conversion reads: the manager's pair, the snapshot, the display"""
        self.put(T.LV_MGR + 0x1C, pair[0]); self.put(T.LV_MGR + 0x20, pair[1])
        r4 = SNAP + 0x58
        for off, v in ((0, ras[0]), (4, ras[1]), (0x18, (ras[0] - vis[0]) >> 1), (0x1C, (ras[1] - vis[1]) >> 1),
                       (0x48, zoom[0]), (0x4C, zoom[1]), (0x50, BIN_ENUM[binmul[0]]), (0x54, BIN_ENUM[binmul[1]])):
            self.put(r4 + off, v)
        self.put(X3P + 8, k3)
        self.put(DISP + 0xC0, disp[0]); self.put(DISP + 0xC4, disp[1])
        self.now_scene = dict(pair=pair, vis=vis, ras=ras, zoom=zoom, binmul=binmul, k3=k3)
        self.disp = disp

    def _strict(self, mu, addr, size, data):
        if addr in self.by_addr:                            # a named stub (its bx lr)
            return
        for name, lo, hi in AF_NATIVE:
            if lo <= addr < hi:
                self.ran.add(addr)
                return
        self.error = AssertionError(f'unapproved native execution at {addr:#x}')
        mu.emu_stop()

    def convert(self, frame, flag=1):
        """FUN_c0686800(out, _, frame, 0) from its entry -> the 14 result words as a dict of af_model.WORDS"""
        self.mu.mem_write(OUT, b'\xEE' * 0x40)
        if frame is not None:
            x, y, nx, ny, w, h = frame
            self.mu.mem_write(FRAME, struct.pack('<7I', x, y, nx, ny, w, h, flag))
        self.ran, self.error = set(), None
        hk = self.mu.hook_add(UC_HOOK_CODE, self._strict, begin=0xC0000000, end=0xC2FFFFFF)
        saved = {r: 0x55550000 + i for i, r in enumerate((T.UC_ARM_REG_R4, T.UC_ARM_REG_R5, T.UC_ARM_REG_R6,
                 T.UC_ARM_REG_R7, T.UC_ARM_REG_R8, T.UC_ARM_REG_R9, T.UC_ARM_REG_R10, T.UC_ARM_REG_R11))}
        for r, v in saved.items():
            self.mu.reg_write(r, v)
        try:
            self.call(FN, OUT, 0, FRAME if frame is not None else 0, 0)
        finally:
            self.mu.hook_del(hk)
        for r, v in saved.items():
            assert self.r(r) == v, 'a callee-saved register was not restored'
        assert bytes(self.mu.mem_read(OUT + 0x38, 8)) == b'\xEE' * 8, 'wrote past the 14 words'
        assert {SITE + 4, 0xC0686C58, 0xC0686D30} <= self.ran, 'the site-to-exit instructions were not the ROM\'s'
        return dict(zip(AF.WORDS, struct.unpack('<14I', self.mu.mem_read(OUT, 56))))

    def model(self, frame, flag=1, fix=False):
        return AF.geometry(self.grid, self.disp, frame=frame, flag=flag, asp=self.asp, fix=fix, **self.now_scene)

    # the product state
    def slot(self):
        return T.MEM + self.fn('ap_sizes_t', 6) + (self.w(self.off(10)) & 1) * self.fn('ap_sizes_t', 3)

    def box(self):
        a = self.slot() + self.fn('ap_sizes_t', 20)
        return self.w(a), (self.w(a + 4), self.w(a + 8))

    def set_box(self, box, is169=0):
        """overwrite the live slot's is169 / box_w / box_h (apc_box's outputs): a test fixture, isolating the hook
        from the recipe arithmetic (test_the_square_recipe_s_own_box does not use it)"""
        a = self.slot() + self.fn('ap_sizes_t', 20)
        self.put(a, is169); self.put(a + 4, box[0]); self.put(a + 8, box[1])

    def pb_word(self, key, v):
        pb = self.fn('ap_pb_info', T.MEM) & 0xFFFFFFFF
        self.put(pb + (4 * T.PB_KEYS.index(key) if key != 'pbc' else T.PB_V1_AT + 8), v)


SQUARE = (4032, 4032, 2016, 2016, '2x2', 12)                # a square record: apc_box gives 1072 x 1080 (LOG.md)


def rom():
    """the unhooked ROM: no ap_init, the image's own word at the site"""
    c = AfCam()
    assert c.w(SITE) == 0xE3550000
    return c


def live(args=T.V1_ARGS):
    c = AfCam()
    assert c.init() == T.AP_OK
    assert c.apply(T.recipe(*args)[0]) == T.AP_OK, c.status()
    assert c.w(SITE) >> 24 == 0xEA, 'the site is hooked'
    return c


class AfBoxTests(unittest.TestCase):
    def both(self, box, vis, is169=0, pair=None, disp=D):
        ref, cam = rom(), live()
        cam.set_box(box, is169)
        for c in (ref, cam):
            c.scene(pair=pair or box, vis=vis, disp=disp)
        return ref, cam

    def same_as_rom(self, ref, cam, box, why, disp=D):
        for name, fr in frames(box, disp) + (('no frame', None),):
            for flag in (1, 0):
                with self.subTest(why=why, frame=name, flag=flag):
                    want = ref.convert(fr, flag)
                    self.assertEqual(want, ref.model(fr, flag), 'the model is the ROM')
                    self.assertEqual(cam.convert(fr, flag), want, why)

    def corrected(self, ref, cam, box, disp):
        for fname, fr in frames(box, disp):
            for flag in (1, 0):
                with self.subTest(frame=fname, flag=flag):
                    g = cam.convert(fr, flag)
                    self.assertEqual(g, cam.model(fr, flag, fix=True), 'the ROM from the site on, on our two words')
                    self.assertEqual(g['imgH'], disp[1])
                    self.assertEqual(g['imgW'], (box[0] * disp[1] + box[1] // 2) // box[1])
                    self.assertLessEqual(g['imgW'], disp[0])
                    stock = ref.convert(fr, flag)
                    self.assertNotEqual(g, stock)
                    self.assertEqual({k: g[k] for k in ('Sw', 'Sh', 'Cw', 'Ch', 'biny', 'binx')},
                                     {k: stock[k] for k in ('Sw', 'Sh', 'Cw', 'Ch', 'biny', 'binx')})
                    self.assertEqual(g['offX'], min((disp[0] - g['imgW'] + 1) >> 1, g['X']))
                    self.assertEqual(g['offY'], 0)
                    win, true = AF.window(g, fr), AF.true_win(S, disp, box, (g['Cw'], g['Ch']), fr)
                    self.assertLessEqual(abs(win[2] - true[2]), 1, (win, true))      # y0
                    self.assertLessEqual(abs(win[3] - true[3]), 1, (win, true))      # x0
                    self.assertLessEqual(abs(win[0] - true[0]), 2, (win, true))      # cell w: even, +-1 count
                    self.assertLessEqual(abs(win[1] - true[1]), 2, (win, true))      # cell h
                    sw = AF.window(stock, fr)
                    if fname != 'left-top':                 # the fault this replaces: the ROM's y0 is the top
                        self.assertGreater(abs(sw[2] - true[2]), 50, (sw, true))

    def test_the_unhooked_rom_gives_the_windows_measured_on_the_camera(self):
        """the eleven rows of LOG.md (af_model.MEASURED): pair, D, raster, visible as read back; the frame is fitted"""
        ref = rom()
        self.assertEqual(len(AF.MEASURED), 11)
        for name, pair, vis, want in AF.MEASURED:
            with self.subTest(row=name.strip()):
                ref.scene(pair=pair, vis=vis)
                g = ref.convert(AF.FRAME, 0)                # the camera's flag byte is 0
                self.assertEqual(g, ref.model(AF.FRAME, 0))
                self.assertEqual(AF.window(g, AF.FRAME), want)

    def test_0_0_13_regression_the_square_on_the_measured_display_is_changed(self):
        """0.0.13test: D = 1024 x 682, pair 1072 x 1080, hook armed, window still y0 = 4 (its guard compared the box
        with D).  The hooked result must differ from the unhooked one, and y0 must leave the top."""
        self.assertEqual(D, (1024, 682))
        ref, cam = self.both(SQUARE_BOX, SQUARE_VIS)
        a, g = ref.convert(AF.FRAME, 0), cam.convert(AF.FRAME, 0)
        self.assertEqual(AF.window(a, AF.FRAME), (60, 60, 4, 473), 'the measured, pinned window')
        self.assertNotEqual(g, a)
        self.assertEqual((g['imgW'], g['imgH']), (677, 682))
        win = AF.window(g, AF.FRAME)
        self.assertEqual(win, (62, 60, 305, 456))           # the prediction given to Bei for the camera read-back
        self.assertLessEqual(abs(win[2] - AF.true_win(S, D, SQUARE_BOX, (g['Cw'], g['Ch']), AF.FRAME)[2]), 1)

    def test_every_box_on_every_display(self):
        """a pair whose imgH wraps on that display is converted on both axes; every other one is the ROM bit for bit"""
        seen = set()
        for disp in DISPLAYS:
            for name, box, vis in BOXES:
                with self.subTest(display=disp, box=name):
                    ref, cam = self.both(box, vis, disp=disp)
                    seen.add((disp, box, wraps(box, disp)))
                    if wraps(box, disp):
                        self.corrected(ref, cam, box, disp)
                    else:
                        self.same_as_rom(ref, cam, box, name, disp)
        self.assertIn((D, (1620, 1080), False), seen, 'the 3:2 box on the LCD (imgH 683 = D_h + 1) stays stock')
        self.assertIn((D, (1616, 1080), True), seen, 'imgH 684 = D_h + 2 is the first that wraps')
        self.assertIn(((1920, 1080), (1620, 1080), True), seen, 'a 3:2 box is a pillarbox on a 16:9 display')
        self.assertIn((D, (1620, 912), False), seen)

    def test_the_other_branch_and_no_frame_use_the_fit_too(self):
        """the mode's +0x54 != 2 and the frame's flag 0: X / Y scale by imgW / imgH with no offset (C0686BD8)"""
        ref, cam = self.both(SQUARE_BOX, SQUARE_VIS)
        ref.asp = cam.asp = 0
        fr = frames(SQUARE_BOX)[2][1]
        g = cam.convert(fr, 0)
        self.assertEqual(g, cam.model(fr, 0, fix=True))
        self.assertEqual((g['offX'], g['offY']), (0, 0))
        self.assertNotEqual(g, ref.convert(fr, 0))
        g = cam.convert(None)                               # r5 = 0: the replayed cmp r5, #0 must take the beq
        self.assertEqual(g, cam.model(None, fix=True))
        self.assertEqual({k: v for k, v in g.items() if k not in ('imgW', 'imgH')},
                         {k: v for k, v in ref.convert(None).items() if k not in ('imgW', 'imgH')})

    def test_the_square_recipe_s_own_box(self):
        """no fixture on the slot: the box the product's own commit made for a square record"""
        cam, ref = live(SQUARE), rom()
        is169, box = cam.box()
        self.assertEqual((is169, box), (0, (1072, 1080)))
        for c in (ref, cam):
            c.scene(pair=box, vis=SQUARE_VIS)
        self.corrected(ref, cam, box, D)

    def test_a_16_9_slot_is_the_rom(self):
        ref, cam = self.both((1620, 912), (2000, 1125), is169=1)
        self.same_as_rom(ref, cam, (1620, 912), 'a 16:9 slot, its stock box')
        ref, cam = self.both(SQUARE_BOX, SQUARE_VIS, is169=1)   # is169 with a narrow pair: only the flag refuses it
        self.same_as_rom(ref, cam, SQUARE_BOX, 'is169')

    def test_sensor_lab_inactive_is_the_rom(self):
        box, vis = SQUARE_BOX, SQUARE_VIS
        ref, cam = rom(), AfCam()
        self.assertEqual(cam.init(), T.AP_OK)               # armed, nothing applied
        for c in (ref, cam):
            c.scene(pair=box, vis=vis)
        self.same_as_rom(ref, cam, box, 'armed, nothing applied')
        ref, cam = self.both(box, vis)
        cam.put(cam.off(9), 0)                              # struct ap active = 0 (back on stock), the slot still filled
        self.same_as_rom(ref, cam, box, 'inactive')

    def test_playback_is_the_rom(self):
        for key in ('active', 'pbc'):
            ref, cam = self.both(SQUARE_BOX, SQUARE_VIS)
            cam.pb_word(key, 1)
            self.same_as_rom(ref, cam, SQUARE_BOX, f'playback {key}')

    def test_a_pair_that_is_not_our_box_is_the_rom(self):
        """each of these pairs wraps on the LCD: only `the pair is our box` keeps them stock"""
        for pair in ((1440, 1080), (1072, 1074), (1071, 1080), (800, 1080)):
            self.assertTrue(wraps(pair, D))
            ref, cam = self.both(SQUARE_BOX, SQUARE_VIS, pair=pair)
            self.same_as_rom(ref, cam, SQUARE_BOX, f'pair {pair}')

    def test_no_display_is_the_rom(self):
        for disp in ((1024, 0), (0, 682), (0, 0)):
            ref, cam = self.both(SQUARE_BOX, SQUARE_VIS, disp=disp)
            for fr in (AF.FRAME, None):
                with self.subTest(display=disp, frame=fr):
                    self.assertEqual(cam.convert(fr), ref.convert(fr))

    def test_imgw_is_never_zero(self):
        """a sliver of a box on a low display: the fit rounds to 0, the firmware's own floor of 1 is kept"""
        box, disp = (1, 1080), (1024, 400)
        ref, cam = self.both(box, SQUARE_VIS, disp=disp)
        g = cam.convert(None)
        self.assertEqual((g['imgW'], g['imgH']), (1, 400))
        self.assertEqual(g, cam.model(None, fix=True))

    def test_an_unexpected_imgw_word_is_left_alone(self):
        """entered AT the site with the stack as the function has it there, except imgW (sp+0x9C) is not D_w: the
        guard on the word the hook overwrites.  From the site to the exit it is the ROM (the frame-less path)."""
        box, vis = SQUARE_BOX, SQUARE_VIS
        imgh = (box[1] * D[0] + box[0] // 2) // box[0]      # 1032: what the ROM stored just before the site

        def run(cam, imgw):
            sp = T.STACK - 0x2000
            cam.mu.mem_write(sp, b'\0' * 0xE0)
            for off, v in ((0x14, D[0]), (0x28, D[1]), (0x44, box[1]), (0x9C, imgw), (0xA0, imgh), (0x84, S[0]),
                           (0x88, S[1]), (0x34, vis[0]), (0x38, vis[1]), (0x3C, 0x400), (0x40, 0x400), (0x98, 1),
                           (0x94, 1), (0x4C, OUT), (0xBC + 32, T.DONE)):
                cam.put(sp + off, v)
            mu = cam.mu
            mu.reg_write(T.UC_ARM_REG_SP, sp)
            mu.reg_write(T.UC_ARM_REG_R5, 0)
            mu.reg_write(T.UC_ARM_REG_R11, box[0])
            mu.emu_start(SITE, T.DONE, **T.emu_cap(1_000_000))
            if cam.error:
                raise cam.error
            self.assertEqual(mu.reg_read(T.UC_ARM_REG_PC), T.DONE)
            return struct.unpack('<14I', mu.mem_read(OUT, 56))[6:8]

        ref, cam = self.both(box, vis)
        self.assertEqual(run(ref, D[0]), (D[0], imgh))
        self.assertEqual(run(cam, D[0]), (677, 682), 'the fixture reaches the hook: the expected word is replaced')
        self.assertEqual(run(cam, 1234), (1234, imgh), 'not D_w: untouched')
        self.assertEqual(run(ref, 1234), (1234, imgh))


if __name__ == '__main__':
    unittest.main()
