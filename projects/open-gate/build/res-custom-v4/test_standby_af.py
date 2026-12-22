#!/usr/bin/env python3
"""The half-press profiles of a format file (rcd.standby_af; Bei 2026-12-23: S16 showed the full frame while focusing).

    python3 -B -m unittest test_standby_af

Not tested: which MOVAF profile the camera picks in a given light, and the picture itself (camera only)."""
import pathlib, struct, unittest
import rcd
import jose_formats as J

IMAGE = next(p / 'out/MAIN_c0000000.bin' for p in pathlib.Path(__file__).resolve().parents
             if (p / 'out/MAIN_c0000000.bin').exists())
RATE_WORDS = {0x30, 0xB0, 0xC0}                    # the only words these profiles differ in


def records(pids):
    """FUN_c0439d18, the firmware's own gather, for each profile id"""
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
    from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP
    d = IMAGE.read_bytes()
    mu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    mu.mem_map(0xC0000000, (len(d) + 0x1FFFFF) & ~0xFFFFF); mu.mem_write(0xC0000000, d)
    mu.mem_map(0x10000000, 0x20000)
    out = {}
    for p in pids:
        mu.mem_write(0x10000000, bytes(0x200))
        mu.reg_write(UC_ARM_REG_SP, 0x1001E000); mu.reg_write(UC_ARM_REG_LR, 0x1001F000)
        mu.reg_write(UC_ARM_REG_R0, 0x10000000)
        mu.reg_write(UC_ARM_REG_R1, struct.unpack_from('<I', d, 0xBD05D4 + 4 * p)[0])
        mu.emu_start(0xC0439D18, 0x1001F000, count=20000)
        out[p] = struct.unpack('<67I', mu.mem_read(0x10000000, 268))
    return out


class StandbyAF(unittest.TestCase):
    def test_the_added_profiles_have_the_geometry_of_the_one_they_follow(self):
        for ref, more in ((5, rcd.AF_LIKE_5), (7, rcd.AF_LIKE_7)):
            r = records((ref, *more))
            self.assertEqual(r[ref][8], {5: 2000, 7: 1280}[ref], 'the gather ran')
            for p in more:
                diff = {4 * k for k, (a, b) in enumerate(zip(r[ref], r[p])) if a != b}
                self.assertLessEqual(diff, RATE_WORDS, p)

    def test_every_listed_format_covers_the_half_press(self):
        for name in ('s16', 'og4k', 'og35k'):
            groups = J.ROWS[name]['standby']
            out = rcd.standby_af(groups)
            for crop in (1, 2):
                before, after = {}, {}
                for gs, dst in ((groups, before), (out, after)):
                    for g in gs:
                        if (g[2] if len(g) > 2 else 0) in (0, crop):
                            dst.update({p: g[1] for p in g[0]})
                self.assertEqual({p: after.get(p) for p in before}, before, 'what a file lists stays')
                ref, more = (5, rcd.AF_LIKE_5) if crop == 1 else (7, rcd.AF_LIKE_7)
                if ref in before:
                    for p in more:
                        self.assertEqual(after.get(p), before[ref], (name, crop, p))
                allowed = set(before) | set(rcd.AF_LIKE_5) | set(rcd.AF_LIKE_7)
                self.assertLessEqual(set(after), allowed)
            self.assertLessEqual(len(out), rcd.L.MAX_SBY_GROUPS)
            self.assertLessEqual(max(len(g[0]) for g in out), rcd.L.MAX_SBY_PIDS)
            self.assertEqual([(list(a[0]), a[2]) for a in rcd.standby_af(out)], [(list(a[0]), a[2]) for a in out], 'once')


if __name__ == '__main__':
    unittest.main()
