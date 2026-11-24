#!/usr/bin/env python3
"""Offline checks of the live-view frame-rate page edit (slm_lv_page.py).

The stock firmware's own record parser runs over both edited pages (unicorn);
nothing is rendered.  What it looks like on the camera is not covered here.
"""
import struct
import unittest

import slm_lv_page as LV
import test_page as TP

P = TP.P
u32 = P.u32


def records(page):
    return [r.to_bytes() for r in P.B.N.split(page)]


# 0.0.16test: what the layout must be, stated here and not read from the builder (Mutants below changes the builder's)
SLOTS, FRAC = 12, (0, 2, 3)                              # 1..4 integer digits x 0 / 2 / 3 decimals
UNUSED = {(1, 0), (1, 2), (4, 2)}                        # shapes the FPS tile's text cannot have: no objects
LETTER = {'LV_CINE_MEDIUM': 'S', 'LV_CINE_LARGE': 'M'}
DIGITS = {'LV_CINE_MEDIUM': 23, 'LV_CINE_LARGE': 29}     # font_S_ / font_M_ digit images, px
DOTW = {'LV_CINE_MEDIUM': 11, 'LV_CINE_LARGE': 14}       # font_S_ / font_M_kigou_01
NEXT = {'LV_CINE_MEDIUM': 218.0, 'LV_CINE_LARGE': 181.0}  # the shutter value's x on the screen
RAISE = {'LV_CINE_MEDIUM': 4.0, 'LV_CINE_LARGE': 5.0}
SIZE = 26                                                 # the stock text height (19 px) in the plain font: camera, SS3582 / SS3589 / SS3593
DROP = {'LV_CINE_MEDIUM': 3.0, 'LV_CINE_LARGE': 4.0}      # our boxes below the donor-derived top (camera M; image rows L)
FRAC_TOP = {'LV_CINE_MEDIUM': 9.0, 'LV_CINE_LARGE': 17.0}  # the decimals' box below the integer's: foot rows 30 - 21, 38 - 21
EDGE = [(-2, 0), (2, 0), (0, -2), (0, 2), (-1, -1), (1, -1), (-1, 1), (1, 1)]   # RES-Custom's inner ring
# per slot: (integer box x, decimals' box x or None, "FPS" box x or None, its font size or None) -- the stock rule
# worked by hand: the number = n digit images + (the point's image - 1 + d x 17 with decimals); "FPS" 6 px after it,
# its ink 38 px wide at size 26 (ceil(39 x 26 / 28) + 1); MEDIUM: the ink (4 px into the first image .. the "S")
# centred on 104; LARGE: from the stock x 6, "FPS" smaller (not under 20) or left out where it would pass 181
WANT = {
    'LV_CINE_MEDIUM': [None, None, (38, 71, 128, 26), (57, None, 109, 26), (35, 91, 131, 26), (26, 82, 139, 26),
                       (46, None, 121, 26), (24, 103, 143, 26), (15, 94, 151, 26), (34, None, 132, 26), None,
                       (4, 106, 163, 26)],
    'LV_CINE_LARGE': [None, None, (6, 48, 105, 26), (6, None, 70, 26), (6, 77, 117, 26), (6, 77, 134, 26),
                      (6, None, 99, 26), (6, 106, 146, 24), (6, 106, None, None), (6, None, 128, 26), None,
                      (6, 135, None, None)],
}


def unit_end(size):
    """the "FPS" text's predicted last ink column + 1 from its box, from the camera's size-28 measurement (SS3589:
    "FPS" 39 px wide), linear in the size, 1 px into the box (not measured)"""
    import math
    return math.ceil((1 + 38) * size / 28) + 1


class LvPage(unittest.TestCase):
    def test_header_is_current(self):
        self.assertEqual((LV.HERE / 'slm_lv_page.h').read_text(), LV.header())
        # fpui_stock.c MAX_STRINGS: a block naming more private strings is refused on the camera
        self.assertLessEqual(len(P.fpui.decode(LV.build())[0]), 64)
        h = LV.header()
        self.assertIn('#define SLM_LV_DIGITS 4u', h)
        self.assertIn('static const uint8_t SLM_LV_FRAC[SLM_LV_NFRAC] = {0, 2, 3};', h)
        self.assertIn('#define SLM_LV_FRAC_FONT "font_S3_"', h)
        self.assertIn('static const char SLM_LV_DOT[2][20] = {"font_S_kigou_01", "font_M_kigou_01"};', h)
        self.assertIn('static const char SLM_LV_VAR[2][3][SLM_LV_SLOTS][12] = {', h)
        self.assertIn('{"SLM_LvSIa", "SLM_LvSIb",', h)
        self.assertIn('{"SLM_LvSFa", "SLM_LvSFb",', h)
        self.assertIn('"SLM_LvMUl"}', h)

    def test_one_insert_per_new_object_not_per_record(self):
        """the applier moves the rest of the page for every INSERT (113 KB here), so the new records go in batched
        (slm_page.build batch): at most one INSERT per new object, every op within the applier's 24 argument words"""
        _strings, ops, _frag = P.fpui.decode(LV.build())
        inserts = [a for code, a in ops if code == P.fpui.OP_INSERT]
        objects = sum(p.next - p.first for p in LV.pages())
        self.assertEqual(objects, 96 + 78)
        self.assertLessEqual(len(inserts), objects)
        self.assertEqual(len(inserts), 105)
        self.assertTrue(all(len(a) <= 24 for _code, a in ops))
        self.assertEqual(sum(a[2] for a in inserts), sum(len(p.assemble()) - len(p.stock) for p in LV.pages()))

    def split(self, p):
        """(the stock FrameRate's rect, the donor's four records, the parent, {object id: its records}) of a page,
        after the checks that nothing else changed"""
        s = LV._set(p.name)
        old, new = records(p.stock), records(p.assemble())
        at = next(i for i, r in enumerate(new) if i >= len(old) or r != old[i] and u32(r, 0) == 0x10003
                  and u32(r, 20) == p.first)
        n = len(new) - len(old)
        added, rest = new[at:at + n], new[:at] + new[at + n:]
        changed = [(a, b) for a, b in zip(old, rest) if a != b]
        # the header's budgets, the parent's child count, the stock object's base rect: nothing else
        self.assertEqual(sorted(u32(a, 0) for a, _b in changed), [0x10002, 0x10003, 0x10004], p.name)
        parent = p.objs[s['owner']][0]
        self.assertEqual(n % 4, 0)
        for a, b in changed:
            if u32(a, 0) == 0x10003:
                self.assertEqual((u32(a, 20), u32(b, 16)), (parent, u32(a, 16) + n // 4))
                self.assertEqual(a[:16] + a[20:], b[:16] + b[20:])
            elif u32(a, 0) == 0x10004:
                self.assertEqual(u32(a, 20), s['owner'])
                self.assertEqual(struct.unpack_from('>f', b, 36)[0], LV.OFF_SCREEN)
                self.assertEqual(a[:36] + a[40:], b[:36] + b[40:])
        rect = struct.unpack_from('>4f', next(a for a, _b in changed if u32(a, 0) == 0x10004), 32)
        donor = next(o for o, (_par, nm) in sorted(p.objs.items()) if nm == LV.DONOR)
        d = [r for r in old if P.B.owner(r) == donor]
        self.assertTrue(p.pool.text(u32(d[3], 36)).startswith('LV_RemainingRecTimeString'))
        groups = [added[i:i + 4] for i in range(0, n, 4)]
        for k, g in enumerate(groups):                       # every added object: object, base, drawText, event
            self.assertEqual([u32(r, 0) for r in g], [0x10003, 0x10004, 0x10005, 0x10006])
            self.assertEqual((u32(g[0], 20), u32(g[0], 24)), (p.first + k, parent))
            self.assertEqual([P.B.owner(r) for r in g[1:]], [p.first + k] * 3)
            self.assertEqual(g[0][:20] + g[0][32:], d[0][:20] + d[0][32:])
            self.assertEqual(g[1][:20] + g[1][24:32], d[1][:20] + d[1][24:32])
            self.assertEqual(g[3][:24] + g[3][28:36] + g[3][40:], d[3][:24] + d[3][28:36] + d[3][40:])
            self.assertEqual(p.pool.text(u32(g[3], 41)), 'text')
            self.assertEqual(p.pool.text(u32(g[0], 28)), p.pool.text(u32(g[3], 36)))     # named after its variable
        return rect, d, groups

    def test_only_the_frame_rate_moves_and_the_text_objects_are_added(self):
        for p in LV.pages():
            (x, y, w, h), (d_obj, d_base, d_text, d_event), groups = self.split(p)
            dh = struct.unpack_from('>f', d_base, 44)[0]
            self.assertEqual(u32(d_text, 37), dh)                # the donor: font as high as its box
            nxt = min(LV._abs_x(p, o) for o, (_par, nm) in p.objs.items() if nm in ('ShutterSpeed', 'ShutterAngle'))
            self.assertEqual((nxt, LV._abs_x(p, LV._set(p.name)['owner']) - x), (NEXT[p.name], 0.0))
            itop = y + h - dh + DROP[p.name]
            by_var = {}
            for g in groups:
                by_var.setdefault(p.pool.text(u32(g[3], 36)), []).append(g)
            seen = 0
            for slot in range(SLOTS):
                digits, frac = slot // 3 + 1, FRAC[slot % 3]
                letter = 'abcdefghijkl'[slot]
                ivar, fvar, uvar = ('SLM_Lv%s%s%s' % (LETTER[p.name], k, letter) for k in 'IFU')
                want = WANT[p.name][slot]
                self.assertEqual(want is None, (digits, frac) in UNUSED)
                if want is None:
                    self.assertFalse({ivar, fvar, uvar} & set(by_var), (p.name, slot))
                    continue
                ix, fx, ux, size = want
                # ---- the integer (and the point): the donor's records but for id, parent, name, rect, first text,
                # align, variable.  The 0.0.10test fix: as high as the donor's font (a box lower than the font draws
                # only the first image)
                (obj, base, text, event), = by_var[ivar]
                bx, by, bw, bh = struct.unpack_from('>4f', base, 32)
                self.assertEqual((bx, by, bh), (float(ix), itop, dh), (p.name, slot))
                self.assertGreaterEqual(bw, digits * DIGITS[p.name] + (DOTW[p.name] if frac else 0))
                self.assertEqual(struct.unpack_from('>4f', text, len(text) - 16), (0.0, 0.0, bw, dh))
                self.assertEqual((u32(text, 41), u32(d_text, 41)), (1, 3))   # from the left (the donor's 3: from the right)
                self.assertEqual(text[:20] + text[24:32] + text[37:41], d_text[:20] + d_text[24:32] + d_text[37:41])
                self.assertGreaterEqual(bx, 4.0)                             # never on the left edge (Bei 11-24)
                end = bx + digits * DIGITS[p.name] - 3                       # the last digit's ink ends 3 px inside
                # ---- the decimals: the same kind of object, 25 px high with a 25 px font, their feet row the integer's
                self.assertEqual(fvar in by_var, bool(frac))
                if frac:
                    (obj, base, text, event), = by_var[fvar]
                    gx, gy, gw, gh = struct.unpack_from('>4f', base, 32)
                    self.assertEqual((gx, gy, gh), (float(fx), itop + FRAC_TOP[p.name], 25.0), (p.name, slot))
                    self.assertEqual(gx, bx + digits * DIGITS[p.name] + DOTW[p.name] - 1.0)
                    self.assertGreaterEqual(gw, frac * 17)
                    self.assertEqual(struct.unpack_from('>4f', text, len(text) - 16), (0.0, 0.0, gw, 25.0))
                    self.assertEqual((u32(text, 37), u32(text, 41)), (25, 1))
                    self.assertEqual(text[:20] + text[24:32], d_text[:20] + d_text[24:32])
                    self.assertEqual(len(text), len(d_text))
                    end = gx + frac * 17 - 3
                self.assertLessEqual(end, nxt + 2, (p.name, slot))           # the number: LARGE "1000.000" 2 px over
                if (p.name, digits, frac) != ('LV_CINE_LARGE', 4, 3):
                    self.assertLessEqual(end, nxt)
                # ---- "FPS": the white text FIRST, then eight black copies (camera 11-24: an earlier object draws on top --
                # white last showed black only, SS3640; white first is right, SS3642), RES-Custom's drawText, one variable
                self.assertEqual(uvar in by_var, ux is not None)
                if ux is None:
                    self.assertGreater(end + 3 + 6 + unit_end(20), nxt, (p.name, slot))   # not even size 20 fits
                    seen += 1 + bool(frac)
                    continue
                units = by_var[uvar]
                self.assertEqual(len(units), 9)
                at = [groups.index(g) for g in units]
                self.assertEqual(at, list(range(at[0], at[0] + 9)))          # together, in this order (drawn in it)
                uy = itop - RAISE[p.name]
                boxes = []
                for k, (uobj, ubase, utext, uevent) in enumerate(units):
                    tx, ty, tw, th = struct.unpack_from('>4f', ubase, 32)
                    dx, dy = EDGE[k - 1] if k else (0, 0)
                    self.assertEqual((tx, ty, th), (ux + dx, uy + dy, dh), (p.name, slot, k))
                    self.assertEqual(utext[:4] + utext[8:20] + utext[24:28], d_text[:4] + d_text[8:20] + d_text[24:28])
                    self.assertEqual((u32(utext, 4), u32(utext, 28)), (len(utext), 0x4000203F))
                    names = [q for _at, q, _k, _c in P.B.fields(p.im, bytes(utext))]
                    self.assertEqual(names, ['text', 'font-setting', 'font-size', 'unit', 'horz-align', 'vert-align', 'color', 'rect'])
                    self.assertEqual((p.pool.text(u32(utext, 32)), utext[36]), (' ', 0))
                    self.assertEqual(p.pool.text(u32(utext, 37)), 'Other_fontsetting')
                    self.assertEqual(struct.unpack_from('>5I', utext, 41),
                                     (size, 1, 1, 3, 0x000000FF if k else 0xFFFFFFFF), (p.name, slot, k))
                    self.assertEqual(struct.unpack_from('>4f', utext, 61), (0.0, 0.0, tw, dh))
                    boxes.append(tw)
                self.assertEqual(len(set(boxes)), 1)
                uw = boxes[0]
                self.assertEqual(ux, end + 3 + 6.0)                          # 6 px after the last digit image's box
                self.assertLessEqual(size, dh)                               # the font never higher than its box
                # clear of the shutter value: the white box, and the ink the camera's measurement predicts
                self.assertLessEqual(ux + uw, nxt, (p.name, slot))
                self.assertLessEqual(ux + unit_end(size), nxt, (p.name, slot))
                self.assertGreaterEqual(uw, unit_end(size), (p.name, slot))
                if size < SIZE:                                              # a fallback only where 26 cannot fit
                    self.assertGreater(ux + unit_end(size + 1), nxt, (p.name, slot))
                if p.name == 'LV_CINE_MEDIUM' and bx > 4.0:                  # the stock rule: the ink centred on 104
                    self.assertLessEqual(abs((bx + 4 + ux + unit_end(size)) / 2 - 104.0), 0.5, slot)
                seen += 10 + bool(frac)
            self.assertEqual(seen, len(groups), p.name)                      # and no other object was added
            if p.name == 'LV_CINE_MEDIUM':                                   # MEDIUM: the stock size everywhere
                self.assertEqual({w_[3] for w_ in WANT[p.name] if w_}, {26})

    def test_image_sizes_and_feet_are_the_stock_images(self):
        """DIGIT_W / DOT / FRAC_W / FRAC_H / INT_FOOT / FRAC_FOOT / the blank columns: the stock images themselves"""
        import sys
        sys.path.insert(0, str(LV.ROOT / 'research' / 'ui' / 'tools'))
        import numpy as np
        import xci
        nbr, by = stock_images()

        def box(name):
            e = by[name]
            w, h, lum, alpha = xci.decode(nbr._bytes(e.data_address, e.size))
            lit = (lum.astype(int) * alpha // 255) > 170
            xs, ys = np.where(lit.any(axis=0))[0], np.where(lit.any(axis=1))[0]
            dark = int(((alpha > 200) & (lum < 64)).sum())
            return w, h, int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max()), dark
        for prefix, w, h, foot, right in (('font_S_', 23, 38, 30, 3), ('font_M_', 29, 47, 38, 3), ('font_S3_', 17, 25, 21, 3)):
            b = [box('%s%d' % (prefix, d)) for d in range(10)]
            self.assertEqual({(x[0], x[1]) for x in b}, {(w, h)}, prefix)
            self.assertEqual(max(x[5] for x in b), foot, prefix)
            self.assertEqual(min(w - 1 - x[3] for x in b), right, prefix)        # the widest digits end 3 px inside
            self.assertEqual(min(x[2] for x in b), 3, prefix)
            self.assertTrue(all(x[6] > 50 for x in b), prefix)                   # a black edge in every one
        self.assertEqual(box('font_S_kigou_01')[:4], (11, 38, 3, 7))
        self.assertEqual(box('font_M_kigou_01')[:4], (14, 47, 4, 9))
        self.assertNotIn('font_S3_kigou_01', by)                                 # no point at the fraction's size
        self.assertFalse([n for n in by if n.startswith('font_S3_') and n[-2:] in ('_F', '_P')])   # nor F, P


    def test_one_variable_many_objects_is_a_stock_form(self):
        """how "FPS" reaches its nine objects: each has its own appVariableEvent naming the same variable -- what the
        stock page itself does (LV_RemainingRecTimeStringS drives the text of three objects through three events of
        the donor's very form).  A precedent in the stock data: the event's dispatch into a drawText is NOT executed
        by any test here (the offline parser stubs component construction)."""
        for p in LV.pages():
            old = [r for r in records(p.stock) if u32(r, 0) == 0x10006 and p.pool.text(u32(r, 8)) == 'appVariableEvent'
                   and u32(r, 32) == 0x2A and len(r) == 50 and p.pool.text(u32(r, 41)) == 'text']
            by = {}
            for r in old:
                by.setdefault(p.pool.text(u32(r, 36)), set()).add(P.B.owner(r))
            many = {v: o for v, o in by.items() if len(o) > 1}
            self.assertTrue(many, p.name)
            if p.name == 'LV_CINE_MEDIUM':
                self.assertEqual(len(by['LV_RemainingRecTimeStringS']), 3)
            ours = {}
            for r in records(p.assemble()):
                if u32(r, 0) == 0x10006 and P.B.owner(r) >= p.first:
                    self.assertEqual((u32(r, 32), len(r), p.pool.text(u32(r, 41))), (0x2A, 50, 'text'))
                    ours.setdefault(p.pool.text(u32(r, 36)), set()).add(P.B.owner(r))
            self.assertEqual({len(o) for v, o in ours.items() if v[7] == 'U'}, {9})
            self.assertEqual({len(o) for v, o in ours.items() if v[7] != 'U'}, {1})

    def test_budgets_and_object_graph(self):
        for p in LV.pages():
            old = P.S.page_shape(p.stock, p.pool)
            new = P.S.page_shape(p.assemble(), p.pool)
            self.assertEqual(old['header_minus_actual'], new['header_minus_actual'], p.name)
            self.assertEqual((new['orphans'], new['bad_child_counts']), ([], []))
            self.assertEqual(set(new['objects']) - set(old['objects']), set(range(p.first, p.next)))
            self.assertEqual(p.next - p.first, {'LV_CINE_MEDIUM': 96, 'LV_CINE_LARGE': 78}[p.name])

    def test_reference_applier_matches_builder(self):
        target, pool = LV.applied()
        for p in LV.pages():
            self.assertEqual(TP.semantic(bytes(target[p.name].data), pool, p.im.schemas),
                             TP.semantic(p.assemble(), p.pool, p.im.schemas))


def stock_images():
    import sys
    sys.path.insert(0, str(LV.ROOT / 'research' / 'ui' / 'tools'))
    import nbr_stock as NS
    nbr = NS.StockNbr((LV.ROOT / 'out' / 'seg0_c0000000.bin').read_bytes())
    return nbr, {e.path.rsplit('/', 1)[-1][:-4]: e for e in nbr.entries}


class StockBitmaps(unittest.TestCase):
    """The stock geometry the constants cite, measured from the stock resources (ink = luminance x alpha > 170, the
    threshold of the camera screenshots' measurements)."""

    def glyphs(self, name):
        import sys
        sys.path.insert(0, str(LV.ROOT / 'research' / 'ui' / 'tools'))
        import numpy as np
        import xci
        nbr, by = stock_images()
        e = by[name]
        w, h, lum, alpha = xci.decode(nbr._bytes(e.data_address, e.size))
        lit = (lum.astype(int) * alpha // 255) > 170
        out, start = [], None
        for x, c in enumerate(list(lit.any(axis=0)) + [False]):
            if c and start is None:
                start = x
            if not c and start is not None:
                rows = np.where(lit[:, start:x].any(axis=1))[0]
                out.append((start, x - 1, int(rows.min()), int(rows.max())))
                start = None
        return w, out

    def clip(self, p):
        import native_ui_audit as A
        s = LV._set(p.name)
        stock = [r for r in records(p.stock) if P.B.owner(r) == s['owner'] and u32(r, 0) == 0x1000A]
        props = A.parse_clip(A.Record(0, stock[0]), p.im.text)['properties']
        return [p.pool.text(k['value']) for k in props[0]['keys']], {
            q['dimension']: [k['value'] for k in q['keys']] for q in props[1:]}

    def test_medium_is_centred_and_large_is_from_the_left(self):
        """CENTRE: on MEDIUM the clip gives each of the ten rates x and width with x + width / 2 = 103..104.5; on
        LARGE it gives a width only (the object's x 6 stays)"""
        for p in LV.pages():
            images, keys = self.clip(p)
            self.assertEqual(len(images), 10)
            if p.name == 'LV_CINE_MEDIUM':
                self.assertEqual(sorted(keys), [0, 2])
                mids = [x + w / 2 for x, w in zip(keys[0], keys[2])]
                self.assertTrue(all(103.0 <= m <= 104.5 for m in mids), mids)
                self.assertEqual(round(sum(mids) / 10), 104)
                self.assertEqual(min(keys[0]), 27.0)
                self.assertEqual(images[3], 'M_fps_3')
            else:
                self.assertEqual(sorted(keys), [2])
                self.assertEqual(images[3], 'L_fps_3')

    def test_fraction_and_unit_height_gaps_and_feet(self):
        """UNIT_SIZE / UNIT_GAP / UNIT_RAISE bases: in every stock bitmap the fraction digits and "FPS" are 18..19 px
        high on both pages, their feet on the integer's feet row; 10..11 (M) / 11..12 (L) px clear before "FPS" after
        an integer; 6 before and 5 after the dot (M)"""
        for p in LV.pages():
            images, _keys = self.clip(p)
            for name in images:
                w, g = self.glyphs(name)
                fps = g[-3:]
                dot = next((i for i, (a, b, t, _f) in enumerate(g) if b - a <= 2 and t >= 27), None)
                small = fps + (g[dot + 1:-3] if dot is not None else [])
                self.assertTrue(all(18 <= f - t + 1 <= 19 for _a, _b, t, f in small), (name, small))
                feet = {f for _a, _b, _t, f in g}
                self.assertLessEqual(max(feet) - min(feet), 1, name)
                self.assertIn(g[0][0], (3, 4), name)                         # the ink 3..4 px inside both ends
                self.assertIn(w - 1 - g[-1][1], (3, 4), name)
                if dot is None:
                    self.assertIn(fps[0][0] - g[-4][1] - 1, (10, 11) if name[0] == 'M' else (11, 12), name)
                elif name[0] == 'M':
                    self.assertIn(g[dot][0] - g[dot - 1][1] - 1, (6, 7), name)
                    self.assertEqual(g[dot + 1][0] - g[dot][1] - 1, 5, name)
        self.assertEqual([c[:2] for c in self.glyphs('M_fps_3')[1]],
                         [(3, 17), (25, 40), (47, 49), (55, 65), (71, 81), (92, 102), (108, 119), (123, 135)])


class StockEdge(unittest.TestCase):
    def test_black_edge_is_two_solid_pixels_and_a_soft_third(self):
        """EDGE_OFFSETS' target: around the fraction digits and "FPS" of the stock bitmaps the non-bright opaque
        pixels are black (luminance 0); bright ink grown by 3 px (a square) covers every one of alpha >= 128, grown
        by 2 px leaves a few (the third, half-transparent px), by 1 leaves about half"""
        import sys
        sys.path.insert(0, str(LV.ROOT / 'research' / 'ui' / 'tools'))
        import numpy as np
        import xci
        nbr, by = stock_images()

        def grow(m, r):
            out = np.zeros_like(m)
            hh, ww = m.shape
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    out[max(0, dy):hh + min(0, dy), max(0, dx):ww + min(0, dx)] |= \
                        m[max(0, -dy):hh + min(0, -dy), max(0, -dx):ww + min(0, -dx)]
            return out
        for name, x0 in (('M_fps_3', 44), ('M_fps_7', 58), ('M_fps_24', 48), ('L_fps_3', 55), ('L_fps_24', 60)):
            e = by[name]
            w, h, lum, alpha = xci.decode(nbr._bytes(e.data_address, e.size))
            bright = (lum.astype(int) * alpha // 255) > 170
            edge = (alpha >= 128) & ~bright
            edge[:, :x0] = False                                   # the fraction and "FPS" only
            self.assertEqual(int(np.median(lum[edge & (alpha > 200)])), 0, name)
            left = [int((edge & ~grow(bright, r)).sum()) for r in (1, 2, 3)]
            self.assertEqual(left[2], 0, name)
            self.assertTrue(0 < left[1] < 0.25 * edge.sum(), (name, left, int(edge.sum())))
            self.assertTrue(left[0] > 0.4 * edge.sum(), (name, left))
            col = next(x for x in range(x0, w) if bright[:, x].any() and bright[:, x].sum() > 8)   # a stem
            top = int(np.where(bright[:, col])[0].min())
            above = [int(alpha[top - k, col]) if top - k >= 0 else 0 for k in (1, 2, 3, 4, 5)]
            self.assertTrue(above[0] >= 200 and above[1] >= 200 and above[4] < 64, (name, above))   # 2 solid, gone by 5
        e = by['M_fps_3']
        w, h, lum, alpha = xci.decode(nbr._bytes(e.data_address, e.size))
        self.assertEqual([int(alpha[r, 97]) for r in (11, 10, 9, 8)], [240, 240, 128, 0])   # above the "F"'s top bar (row 12)


class Mutants(unittest.TestCase):
    """each builder constant changed must fail the layout test (the test states the values itself)"""
    CASES = (('UNIT_SIZE', 28), ('UNIT_SIZE', 25), ('INT_DROP', {'LV_CINE_MEDIUM': 0.0, 'LV_CINE_LARGE': 4.0}),
             ('INT_DROP', {'LV_CINE_MEDIUM': 3.0, 'LV_CINE_LARGE': 3.0}), ('UNIT_SIZE_MIN', 25), ('UNIT_SIZE_MIN', 12),
             ('ALIGN_LEFT', 3), ('ALIGN_BOTTOM', 1), ('UNIT_PX', 0), ('UNIT_COLOUR', 0xFF), ('UNIT_FONT', 'text'),
             ('EDGE_COLOUR', 0xFFFFFFFF), ('EDGE_COLOUR', 0),
             ('EDGE_OFFSETS', ((-2, 0), (2, 0), (0, -2), (0, 2))), ('EDGE_OFFSETS', ()),
             ('EDGE_OFFSETS', ((-3, 0), (3, 0), (0, -3), (0, 3), (-1, -1), (1, -1), (-1, 1), (1, 1))),
             ('EDGE_OFFSETS', ((-2, 0), (2, 0), (0, -2), (0, 2), (-1, -1), (1, -1), (-1, 1), (1, 1), (0, 0))),
             ('UNIT_GAP', {'LV_CINE_MEDIUM': 0.0, 'LV_CINE_LARGE': 0.0}), ('FRAC_GAP', 0.0),
             ('UNIT_RAISE', {'LV_CINE_MEDIUM': 0.0, 'LV_CINE_LARGE': 0.0}), ('UNIT_RAISE', {'LV_CINE_MEDIUM': 4.0, 'LV_CINE_LARGE': 4.0}),
             ('DIGIT_W', {'LV_CINE_MEDIUM': 29, 'LV_CINE_LARGE': 23}),
             ('DIGIT_INK', {'LV_CINE_MEDIUM': (0, 3), 'LV_CINE_LARGE': (5, 4)}),
             ('DOT', {'LV_CINE_MEDIUM': ('font_S_kigou_01', 14), 'LV_CINE_LARGE': ('font_M_kigou_01', 11)}),
             ('FRAC_W', 23), ('FRAC_H', 38), ('FRAC_FOOT', 30),
             ('INT_FOOT', {'LV_CINE_MEDIUM': 38, 'LV_CINE_LARGE': 30}),
             ('SLOT_DIGITS', 3), ('SLOT_FRAC', (0, 2)), ('SLOT_FRAC', (0, 3, 2)), ('SLOT_UNUSED', ()),
             ('SLOT_UNUSED', ((1, 0), (1, 2), (4, 2), (2, 2))),
             ('CENTRE', {}), ('CENTRE', {'LV_CINE_MEDIUM': 100.0}), ('CENTRE', {'LV_CINE_MEDIUM': 104.0, 'LV_CINE_LARGE': 104.0}),
             ('INT_LEFT', 8.0), ('BOX_SLACK', -4.0), ('NEXT_FIELD', ('Footer_',)),
             ('TEXT_CAL', dict(size=25, dot=3, first=7, pitch=11, before_f=7, fps=39, bare=1)),
             ('TEXT_CAL', dict(size=28, dot=3, first=7, pitch=11, before_f=7, fps=30, bare=1)),
             ('PAGES', {'LV_CINE_MEDIUM': ('M', 'font_S_'), 'LV_CINE_LARGE': ('S', 'font_M_')}))

    def test_each_changed_constant_fails_the_layout_test(self):
        import io
        from unittest.mock import patch
        name = 'test_only_the_frame_rate_moves_and_the_text_objects_are_added'
        try:
            for attr, value in self.CASES:
                with self.subTest(attr=attr, value=value), patch.object(LV, attr, value):
                    if attr.startswith('SLOT_'):
                        patch.object(LV, 'SLOTS', LV.SLOT_DIGITS * len(LV.SLOT_FRAC)).start()
                    LV.pages.cache_clear()
                    r = unittest.TextTestRunner(stream=io.StringIO()).run(LvPage(name))
                    self.assertTrue(r.failures or r.errors, 'not caught: %s = %r' % (attr, value))
        finally:
            patch.stopall()
            LV.pages.cache_clear()


class BatchMutant(unittest.TestCase):
    def test_unbatched_inserts_fail_the_insert_test(self):
        import io
        from unittest.mock import patch
        orig = LV.SP.build
        with patch.object(LV.SP, 'build', lambda pp=None, batch=False: orig(pp, batch=False)):
            r = unittest.TextTestRunner(stream=io.StringIO()).run(LvPage('test_one_insert_per_new_object_not_per_record'))
        self.assertTrue(r.failures, 'one INSERT per record was not caught')


class Native(unittest.TestCase):
    def test_native_firmware_parses_both_pages(self):
        for p in LV.pages():
            q = P.S.native_parse(p.assemble(), bytes(p.pool.data), p.im.img)
            self.assertFalse(q.error_flag(), p.name)
            self.assertEqual(len(q.traces), len(records(p.assemble())), p.name)


if __name__ == '__main__':
    unittest.main()
