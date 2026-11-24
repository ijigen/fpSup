#!/usr/bin/env python3
"""The live view's frame rate, drawn from SensorLab's own rate (0.0.7test, Bei 11-15).

python3 -B slm_lv_page.py       # deterministic slm_lv_page.h, included by slqs.c

Stock draws the frame rate at the foot of the live view as one of ten bitmaps
(object "FrameRate": a drawImage keyed by LV_FrameRate).  Under SensorLab that
variable follows the carrier, the stock rate under the real one, so the number
on screen is the nearest stock rate, not the rate being recorded -- and a rate
like 57.123 has no bitmap at all.

Each CINE live-view page gets, as one FPUI block (a page copy; nothing is
patched in place):

  * the stock FrameRate object moved off the screen (its base rect's y);
  * (0.0.16test) SLOTS groups of objects under the same parent, one group per (integer digits, decimals) shape
    of the rate text -- 1..4 digits x 0 / 2 / 3 decimals.  Each group is
      - the integer and the decimal point: a copy of the page's own "RemainingTimeString" object (a drawText whose
        text is an app string variable, the stock digits as images, <!font_S_5,BOTTOM>...), bound to
        SLM_Lv<S|M>I<a..l>;
      - the decimals: the same kind of object, its images the stock font_S3_ digits -- the very glyphs of the
        stock bitmap's fraction, black edge included -- bound to SLM_Lv<S|M>F<a..l>;
      - the unit "FPS": a plain-font text in RES-Custom's drawText layout (no stock image has these letters at
        this size), white, over EDGE_OFFSETS black copies of itself -- every one its own object -- all bound to
        SLM_Lv<S|M>U<a..l>;
    placed by the stock bitmaps' own rule (MEDIUM: centred on the stock centre; LARGE: from the stock left edge).
    slm_runtime.h slm_lv_post writes the group that matches the rate and blanks the one it left.

The image objects are the donor's records byte for byte except: the object id, the parent, the object name, the
base rect, the drawText's rect / first text / horz-align (the decimals: font-size too), and the variable name.

Only the two CINE pages: the STILL-like pages animate the object's position.
"""
import functools
import math
import pathlib
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT / 'projects/open-gate/build'),
               str(ROOT / 'fpSup/uishare'), str(ROOT / 'research/ui/tools')]
import b25_plan as B
import imx410_rate_lv as R
import sl_b25_page as S
import slm_page as SP
from ui import fpui

u32, put = B.u32, S.put
# page -> (the page's letter in the variable names, the digit images' prefix)
PAGES = {'LV_CINE_MEDIUM': ('S', 'font_S_'), 'LV_CINE_LARGE': ('M', 'font_M_')}
DONOR = 'RemainingTimeString'
OFF_SCREEN = 4000.0
TEXT_LEN = 192                      # slm_state.h SLM_LVTEXT: up to seven images (four are used)

# ---- the rate as "29" (stock digit images) + ".97 FPS" (plain text), laid out as the stock bitmap ----------------
# History / basis of the structure: Bei 2026-11-19 option B ("smaller decimals plus a text FPS"), "after RES-Custom"
# (projects/open-gate/build/res-custom-v4/vr_ui.py:311-329 LV_LABELS / LV_STYLE, :405-423 its drawText records).
# 0.0.16test, Bei 2026-11-24 after seeing 0.0.15test (SS3582) and the stock bitmap (SS3588, a boot straight into
# CINE still shows the stock page): the stock bitmap "looks good"; of ours: "29 太靠近左邊了已經碰到邊邊了",
# ".97 FPS 應該再大一點點", ".97 FPS 現在看起來比 29 還低", the dot equidistant from the digits on both sides.
# So the target is the stock bitmaps' geometry (M_fps_* / L_fps_* in out/seg0, measured at brightness > 170 by
# test_lv_page.StockBitmaps), for every rate, with the parts we have.
#
# A string variable cannot move a rect, so each shape of the text has its own pair of objects:
SLOT_DIGITS = 4                     # integer digits 1..4 (the FPS list ends at 1000; QS_DC_RES_SPEC "FPS")
SLOT_FRAC = (0, 2, 3)               # decimals the FPS tile's text can have: "30", "29.97", "23.976" / a tuned rate
SLOTS = SLOT_DIGITS * len(SLOT_FRAC)   # slot = (digits - 1) * 3 + SLOT_FRAC.index(decimals)  (slm_runtime.h slm_lv_text)
SLOT_UNUSED = ((1, 0), (1, 2), (4, 2))
#   name: the (integer digits, decimals) shapes that get no objects (their slot numbers and variables stay).
#   purpose: the page block may name at most 64 private strings (fpSup/fpsup-ui/fpui_stock.c MAX_STRINGS; every
#   object's variable is one) and all twelve shapes need 65.  basis: the FPS tile's text is a standard label
#   (slqs.c STD_S: 23.976 .. 1000 -- two or three integer digits with 0 / 2 / 3 decimals, or "1000") or a
#   three-decimal number (f3_put), and in MOV a stock rate (slm_runtime.h SLM_STOCK_RATE): no one-digit rate without
#   three decimals, no four-digit rate with two.  Such a text would draw nothing.
UNIT_FONT = 'Other_fontsetting'     # font-setting: RES-Custom's "stock Latin font" (vr_ui.py:354)
UNIT_PX, ALIGN_LEFT, ALIGN_BOTTOM = 1, 1, 3                # unit / horz-align / vert-align: RES-Custom's drawText (vr_ui.py:421)
UNIT_COLOUR = 0xFFFFFFFF            # white: RES-Custom's centre text (vr_ui.py:416)
EDGE_COLOUR = 0x000000FF            # the black of RES-Custom's edge copies (vr_ui.py:414)
EDGE_OFFSETS = ((-2, 0), (2, 0), (0, -2), (0, 2), (-1, -1), (1, -1), (-1, 1), (1, 1))
#   name: where the black copies of "FPS" sit around the white text, px.  purpose: the stock bitmap's black edge
#   (Bei 2026-11-24: ours has none / a thinner one).  basis: (a) the target -- M_fps_* / L_fps_* carry a black
#   (luminance 0) edge of 2 px at alpha 240..255 plus a third px at ~128..176 around the fraction digits and "FPS";
#   bright ink dilated by a 3 x 3 px square covers all of it, by 2 leaves 4..8 % (test_lv_page.StockBitmaps);
#   (b) the copies -- RES-Custom's LV_EDGE_OFFSETS (vr_ui.py:319-322), of which these are the first eight, its
#   inner ring: the four at 2 px give the 2 px of full black on straight sides and stroke ends, the four diagonal
#   ones at 1 px close the 1 px seam a thin stroke would leave and round the corners (the plain font's stems are
#   2 px bright + 1 px soft on the camera at size 26, SS3595).  RES-Custom's outer eight (3 px) are NOT taken: a
#   solid third px is more than the stock's half-transparent one, and every copy is an object of its own.
#   NOT seen on the camera.
UNIT_FLAGS = 0x4000203F             # the drawText property mask of that record layout (vr_ui.py:420)
DIGIT_W = {'LV_CINE_MEDIUM': 23, 'LV_CINE_LARGE': 29}      # px, font_S_0..9 / font_M_0..9: the XCI headers (test_lv_page)
DIGIT_INK = {'LV_CINE_MEDIUM': (4, 3), 'LV_CINE_LARGE': (5, 4)}
#   name: a digit image's blank columns left / right of its ink.  purpose: gaps and centring count ink, not boxes.
#   basis: MEDIUM SS3589 (box x 4: "2" ink 8-22, "9" 30-46 -> 4 left, 3 right); LARGE not seen on the camera:
#   MEDIUM's x 29 / 23 rounded
UNIT_SIZE = 26                      # font-size px of the fraction-and-unit text, both pages.
#   purpose: the fraction digits and "FPS" as high as the stock bitmap's.  basis: stock M_fps_* and L_fps_* draw them
#   18..19 px high on both pages (rows 12..29/30 and 20..37/38) beside 27..28 / 34 px integers.  The plain font's
#   capitals MEASURED ON THE CAMERA (MEDIUM, our page): 18 px at size 25 (SS3582, y 651-668), 20 px at 28 (SS3589,
#   y 645-664), 28 px at 38 (SS3593, y 636-663) -> ~0.72 px per size -> 19 px at 26.  Bei 2026-11-24: "應該再大一點點"
#   at 25, and the stock bitmap looks good.  (0.0.16test's first build used 38 from a wrong "12 px at 25" reading:
#   28 px high on the camera, SS3593.)  LARGE never seen on the camera at any size.
INT_DROP = {'LV_CINE_MEDIUM': 3.0, 'LV_CINE_LARGE': 4.0}   # px every box of ours sits below the donor-derived top.
#   purpose: our integer on the stock bitmap's rows.  basis: MEDIUM on the camera, 29.97: stock ink y 641-667/668
#   (SS3590), ours 638-664/665 (SS3593) -> 3; with 3: 641-668 both (SS3594 / SS3595).  The same follows from the
#   images alone: M_fps_* integers are bright on rows 3..30 of a bitmap at y 638, font_S_ digits on rows 3..30 of
#   a box at 635.  LARGE not seen on the camera: by that arithmetic -- L_fps_* integers on rows 4..38 at y 634,
#   font_M_ digits on rows 4..38 of a box at 630 -> 4.
# The decimals as images (Bei 2026-11-24 asked why only the integer uses stock images): font_S3_0..9 are the stock
# bitmap's own fraction glyphs (the "9" of M_fps_3 is font_S3_9 on 98 % of its pixels, bright 11 x 19 px, black
# edge included: test_lv_page.StockBitmaps).  No stock image has a decimal point or F / P / S at that size
# (font_S3_ has no kigou_01; its letters are R, H, S, A, B, G, M), so the point is the integer font's own
# (font_S_ / font_M_kigou_01, the pair 0.0.7test .. 0.0.14test drew on the camera) and "FPS" stays text.
FRAC_FONT = 'font_S3_'              # the decimals' digit images, both pages (the stock fraction is one size on both)
FRAC_W, FRAC_H = 17, 25             # px, a font_S3_ digit image (XCI headers; test_lv_page)
FRAC_INK = (3, 3)                   # px blank left / right of a font_S3_ digit's ink (bright columns 3..13 of 17)
FRAC_FOOT = 21                      # the last bright row of the font_S3_ digits (0, 3, 5, 6, 8, 9; the others 20)
INT_FOOT = {'LV_CINE_MEDIUM': 30, 'LV_CINE_LARGE': 38}     # the same of font_S_ / font_M_ digits
#   purpose of the two: the decimals' feet on the integer's feet row, as in the stock bitmaps -> the decimals' box
#   top = the integer's + INT_FOOT - FRAC_FOOT.  basis: the images (test_lv_page); MEDIUM gives y 650-668, the
#   stock fraction's rows on the camera (SS3594).  The box is FRAC_H high and the font-size FRAC_H: the image as
#   high as the font and the box, the relation the integer's object has on the camera (38 / 38 / 38) -- how a
#   lower image sits in a higher line was never looked at, so it is not used.
DOT = {'LV_CINE_MEDIUM': ('font_S_kigou_01', 11), 'LV_CINE_LARGE': ('font_M_kigou_01', 14)}
#   name: the decimal point's image and its width, drawn after the integer in the integer's own text.
#   basis: 0.0.7test (Bei 11-15) .. 0.0.14test drew exactly this pair on the camera; widths: the XCI headers.
FRAC_GAP = -1.0                     # px from the point's image box to the decimals' box.
#   purpose: stock's gaps around the point: 6..7 px clear before it, 5 after (test_lv_page.StockBitmaps).
#   basis: the images -- a digit ends 3 px inside its box and the point begins 3 px inside its own -> 6 before;
#   the point ends 3 px inside its box and a font_S3_ digit begins 3 px inside its own -> 3 + gap + 3 = 5.
#   Bei 2026-11-24: "the dot equidistant from the digits on both sides".  NOT seen on the camera.
UNIT_SIZE_MIN = 20                  # px: the smallest size "FPS" may fall back to when the stock size does not fit
#   before the next field (LARGE, 3-digit integers with decimals); a shape where even that does not fit has no
#   unit at all (the number comes first).  No recorded basis: below RES-Custom's 25 / 26, still legible by estimate;
#   not seen on the camera.
# The plain font's metrics: name TEXT_CAL, purpose: predict the text's ink to place and size the boxes.  basis: the
# camera, MEDIUM, size 28, text box at x 50, "29.97" (SS3589): "." 53-54, "9" 57-66, "7" 68-77, "F" 86-96, "P" 99-110,
# "S" 113-124; at size 25 (SS3582) the same text is ~25 / 28 of it (digits 8 px, "FPS" 81-112).  Taken as linear in
# the size.  'bare': where "FPS" alone begins in its box -- NOT measured (an integer rate was never looked at).
TEXT_CAL = dict(size=28, dot=3, first=7, pitch=11, before_f=7, fps=39, bare=1)
UNIT_GAP = {'LV_CINE_MEDIUM': 6.0, 'LV_CINE_LARGE': 6.0}
#   name: px from the last digit image's box (integer or decimals) to the "FPS" text's box.  purpose: stock's clear
#   gap before "FPS".  basis: M_fps_*: 10..11 px clear between the last digit and "F" (L_fps_*: 11..12) -> 10 - 3
#   (the image's blank columns) - 1 (TEXT_CAL bare, NOT measured).
UNIT_RAISE = {'LV_CINE_MEDIUM': 4.0, 'LV_CINE_LARGE': 5.0}   # px the text's box sits above the integer's.
#   purpose: the text's feet on the digits' feet, as in the stock bitmaps (feet rows equal).  basis: MEDIUM SS3582
#   (size 25, no raise: text feet y 668, images' 664) and SS3589 (size 28, raise 4: level) -- the offset did not change
#   with the size.  LARGE not seen on the camera: 4 + 1 because font_M's ink ends 6 px above its image's bottom, font_S's 5
CENTRE = {'LV_CINE_MEDIUM': 104.0}
#   name: the x the whole rate is centred on.  purpose / basis: THE STOCK RULE, MEDIUM: the FrameRate clip gives every
#   rate its own x and width, and x + width / 2 = 103.0 .. 104.5 for all ten (35 + 139 / 2, 54.5 + 99 / 2, 53 + 100 / 2,
#   ... 56 + 94 / 2: test_lv_page.StockBitmaps) -- the bitmap is centred, its ink 3 px inside both ends.
#   LARGE: the clip has a width key only, x stays the object's (6): from the left.  No entry = from the stock left.
INT_LEFT = 4.0                      # px: the least x of the integer's box (MEDIUM; the centre rule may ask for less).
#   basis: Bei 2026-11-24 "應該要與邊緣等距"; SS3582: the "2" began at x 4 with the box at 0, the battery icon at 7, the
#   card icon ends 8 px from the right edge -> ink at 8.  The stock keys never go below 27.
#   With the decimals as images no shape asks for less than 4 any more (the widest, "1000.000", lands on 4).
BOX_SLACK = 8.0                     # px a text box is wider than its predicted ink (when the next field leaves room);
#   no recorded basis: a margin for the estimate; the box never passes the next field
NEXT_FIELD = ('ShutterSpeed', 'ShutterAngle')   # the status field to the right: every box ends before it


def var(name, kind, slot):
    """the string variable of a slot: SLM_Lv + the page's letter + I (the integer's images and the point) / F (the
    decimals' images) / U (the unit text and its edge copies) + a..l"""
    return 'SLM_Lv%s%s%s' % (PAGES[name][0], kind, chr(ord('a') + slot))


def unit_ink(size):
    """[(ink start, ink end)] of F, P, S from the "FPS" text box's x, predicted from TEXT_CAL (linear in the size)"""
    k, f = size / TEXT_CAL['size'], TEXT_CAL['bare']
    return [(a * k, b * k) for a, b in ((f, f + 10), (f + 13, f + 24), (f + 27, f + TEXT_CAL['fps'] - 1))]


def unit_w(size):
    return math.ceil(unit_ink(size)[-1][1]) + 1


def place(name, digits, frac, stock_x, limit):
    """one slot's geometry: dict(ix, iw: the integer's box; fx, fw: the decimals' box or None; ux, uw, size: the
    "FPS" text's box and font size or None).  The stock rule for x (CENTRE: the ink centred; else from the stock
    left edge).  "FPS" at the stock size unless it would pass the next field (`limit`, in the object's own
    coordinates), then the largest size that fits, then no unit at all."""
    dw, (ink_l, _ink_r) = DIGIT_W[name], DIGIT_INK[name]
    number = digits * dw + ((DOT[name][1] + FRAC_GAP + frac * FRAC_W) if frac else 0)   # box start -> last digit box end
    for size in list(range(UNIT_SIZE, UNIT_SIZE_MIN - 1, -1)) + [0]:
        span = number + (UNIT_GAP[name] + unit_w(size) if size else -(FRAC_INK[1] if frac else _ink_r))
        x = stock_x
        if name in CENTRE:
            x = max(INT_LEFT, float(round(CENTRE[name] - (ink_l + span) / 2)))
        if x + span <= limit or not size:
            g = dict(ix=x, iw=float(digits * dw + (DOT[name][1] if frac else 0) + dw), fx=None, fw=None,
                     ux=None, uw=None, size=None, end=x + span)
            if frac:
                g['fx'] = x + digits * dw + DOT[name][1] + FRAC_GAP
                g['fw'] = float((frac + 1) * FRAC_W)
            if size:
                g['ux'] = x + number + UNIT_GAP[name]
                g['uw'] = min(unit_w(size) + BOX_SLACK, limit - g['ux'])
                g['size'] = size
            return g


def _set(name):
    s = next(x for x in R.SETS if x['name'] == name)
    B.SETS[name] = (s['start'], s['end'])
    return s


def edit(im, pool, name):
    s = _set(name)
    p = SP.Page(im, name, pool)
    fr = s['owner']
    assert p.objs[fr][1] == 'FrameRate'
    parent = p.objs[fr][0]
    fr_base = next(r for r in p.records(fr, 0x10004))
    x, y, w, h = struct.unpack_from('>4f', fr_base, 32)
    clip = next(r for r in p.records(fr, 0x1000A))
    import native_ui_audit as A
    props = A.parse_clip(A.Record(0, bytes(clip)), im.text)['properties']
    assert all(q['name'] in ('image', 'rect') and q['component_ref'] == 3 for q in props), props
    struct.pack_into('>f', fr_base, 36, OFF_SCREEN)

    donor = next(o for o, (_par, nm) in sorted(p.objs.items()) if nm == DONOR)
    src = p.records(donor)
    assert [u32(r, 0) for r in src] == [0x10003, 0x10004, 0x10005, 0x10006], [hex(u32(r, 0)) for r in src]
    assert (u32(src[0], 8), u32(src[0], 12), u32(src[0], 16)) == (3, 0, 0)
    # the donor's own height (= its font size), the bottom edge where the stock bitmap's was.  A box lower than
    # the font draws only the first image (live 11-17: "2" of 29.97 at the stock 35; whole at 38, SS3532).
    dh = struct.unpack_from('>f', src[1], 44)[0]
    assert dh >= UNIT_SIZE, (name, dh)
    top = y - (dh - h)
    fields = {q: at for at, q, _k, _c in B.fields(im, bytes(src[2]))}
    assert list(fields) == ['text', 'font-size', 'horz-align', 'rect'] and len(src[2]) == 61, fields
    ev = {q: at for at, q, _k, _c in B.fields(im, bytes(src[3]))}
    assert list(ev) == ['variable-name', 'property-name', 'decimal-places'] and len(src[3]) == 50, ev
    assert pool.text(u32(src[3], ev['variable-name'])).startswith('LV_RemainingRecTimeString')
    assert pool.text(u32(src[3], ev['property-name'])) == 'text'
    limit = min(_abs_x(p, o) for o, (_par, nm) in p.objs.items() if nm in NEXT_FIELD) - (_abs_x(p, fr) - x)
    font = p.pool.intern(UNIT_FONT)[0]
    added = []
    p.slots = []

    def image_object(variable, bx, by, bw, bh, size):
        """a copy of the donor's four records: an image text from the left, bound to `variable`"""
        obj, base, text, event = (bytearray(r) for r in src)
        oid = p.next
        p.next += 1
        put(obj, 20, oid); put(obj, 24, parent)
        p.text(obj, 28, variable)
        put(base, 20, oid)
        struct.pack_into('>4f', base, 32, bx, by, bw, bh)
        put(text, 20, oid)
        p.text(text, fields['text'], ' ', True)
        put(text, fields['font-size'], size)
        put(text, fields['horz-align'], ALIGN_LEFT)      # RES-Custom's horz-align 1; the donor's 3 is from the right
        struct.pack_into('>4f', text, fields['rect'], 0.0, 0.0, bw, bh)
        put(event, 24, oid)
        p.text(event, ev['variable-name'], variable)
        return [obj, base, text, event]

    def text_object(variable, bx, by, bw, bh, size, colour):
        """the donor's object, base and event with RES-Custom's drawText (text, font-setting, font-size, unit,
        horz-align, vert-align, color, rect), bound to `variable`"""
        uobj, ubase, uevent = bytearray(src[0]), bytearray(src[1]), bytearray(src[3])
        uid = p.next
        p.next += 1
        put(uobj, 20, uid); put(uobj, 24, parent)
        p.text(uobj, 28, variable)
        put(ubase, 20, uid)
        struct.pack_into('>4f', ubase, 32, bx, by, bw, bh)
        utext = bytearray(src[2][:28]) + struct.pack('>I', UNIT_FLAGS) + bytes(5) + struct.pack(
            '>6I', font, size, UNIT_PX, ALIGN_LEFT, ALIGN_BOTTOM, colour) + struct.pack('>4f', 0.0, 0.0, bw, bh)
        put(utext, 4, len(utext)); put(utext, 20, uid)
        uf = {q: at for at, q, _k, _c in B.fields(im, bytes(utext))}
        assert list(uf) == ['text', 'font-setting', 'font-size', 'unit', 'horz-align', 'vert-align', 'color', 'rect'], uf
        p.text(utext, uf['text'], ' ', True)
        put(uevent, 24, uid)
        p.text(uevent, ev['variable-name'], variable)
        return [uobj, ubase, utext, uevent]

    donor_size = u32(src[2], fields['font-size'])
    assert donor_size == dh, (donor_size, dh)             # the integer: image, font and box one height
    itop = top + INT_DROP[name]
    for slot in range(SLOTS):
        digits, frac = slot // len(SLOT_FRAC) + 1, SLOT_FRAC[slot % len(SLOT_FRAC)]
        g = place(name, digits, frac, x, limit)
        p.slots.append(g)
        if (digits, frac) in SLOT_UNUSED:
            continue
        added += image_object(var(name, 'I', slot), g['ix'], itop, g['iw'], dh, donor_size)
        if frac:                                          # the decimals: their feet on the integer's feet row
            added += image_object(var(name, 'F', slot), g['fx'], itop + INT_FOOT[name] - FRAC_FOOT, g['fw'],
                                  float(FRAC_H), FRAC_H)
        if g['size']:                                     # "FPS": the white text, then its black copies
            uy = itop - UNIT_RAISE[name]
            # ORDER, measured on the camera 2026-11-24: among sibling objects the EARLIER one draws on top.  White last
            # (RES-Custom's order inside one object) showed only the black copies (SS3640); white first is right (SS3642).
            added += text_object(var(name, 'U', slot), g['ux'], uy, g['uw'], dh, g['size'], UNIT_COLOUR)
            for dx, dy in EDGE_OFFSETS:
                added += text_object(var(name, 'U', slot), g['ux'] + dx, uy + dy, g['uw'], dh, g['size'], EDGE_COLOUR)
    p.after(p.records(fr)[-1], added)
    par = p.obj(parent)
    put(par, 16, u32(par, 16) + p.next - p.first)
    p.budgets()
    return p


def _abs_x(p, oid):
    """an object's x on the screen: its base rect's x plus its ancestors'"""
    x = 0.0
    while oid in p.objs:
        r = next(iter(p.records(oid, 0x10004)), None)
        if r is not None and len(r) >= 48:
            x += struct.unpack_from('>f', r, 32)[0]
        oid = p.objs[oid][0]
    return x


@functools.lru_cache(None)
def pages():
    im = B.Image()
    pool = S.Pool(im.pool)
    return [edit(im, pool, name) for name in PAGES]


def build():
    return SP.build(pages(), batch=True)      # one INSERT per new object: slm_page.build


def applied(blob=None):
    pp = pages()
    pool = fpui.Strings(pp[0].im.pool)
    target = {p.name: fpui.PageCopy(p.stock, len(p.stock), p.first) for p in pp}
    fpui.apply(build() if blob is None else blob, target, pool)
    return target, pool


def header():
    data = build()
    lines = ['/* generated by menu/slm_lv_page.py -- do not edit */', '#ifndef SLM_LV_PAGE_H', '#define SLM_LV_PAGE_H',
             '#include <stdint.h>',
             '/* the rate text\'s shapes: integer digits 1..SLM_LV_DIGITS x decimals SLM_LV_FRAC[]; slot = (digits - 1) *',
             ' * SLM_LV_NFRAC + the decimals\' index.  SLM_LV_VAR[page S / M][0 integer images, 1 decimals\' images, 2 the',
             ' * unit text][slot]: the string',
             ' * variables the page objects are bound to (whole constant names: the registry keeps the pointer). */',
             '#define SLM_LV_DIGITS %du' % SLOT_DIGITS, '#define SLM_LV_NFRAC %du' % len(SLOT_FRAC),
             '#define SLM_LV_SLOTS %du' % SLOTS,
             'static const uint8_t SLM_LV_FRAC[SLM_LV_NFRAC] = {%s};' % ', '.join(map(str, SLOT_FRAC)),
             '/* the images\' names for slm_lv_text: the decimals\' digits and, per page, the decimal point */',
             '#define SLM_LV_FRAC_FONT "%s"' % FRAC_FONT,
             'static const char SLM_LV_DOT[2][20] = {%s};' % ', '.join('"%s"' % DOT[n][0] for n in PAGES),
             'static const char SLM_LV_VAR[2][3][SLM_LV_SLOTS][12] = {']
    for name in PAGES:
        lines.append('    {' + ',\n     '.join(
            '{' + ', '.join('"%s"' % var(name, kind, k) for k in range(SLOTS)) + '}' for kind in 'IFU') + '},')
    lines += ['};', 'static const uint8_t SLM_LV_PAGE[%d] = {' % len(data)]
    lines += ['    ' + ', '.join(str(v) for v in data[i:i + 20]) + ',' for i in range(0, len(data), 20)]
    return '\n'.join(lines + ['};', '#endif', ''])


if __name__ == '__main__':
    (HERE / 'slm_lv_page.h').write_text(header())
    targets, _pool = applied()
    print('SLM_LV_PAGE %d bytes' % len(build()))
    for p in pages():
        print(p.name, len(p.stock), '->', len(targets[p.name].data), 'objects +', p.next - p.first)
