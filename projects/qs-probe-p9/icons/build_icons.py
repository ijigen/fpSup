#!/usr/bin/env python3
"""QS-Share's private title icons (0.0.14test, Bei 2026-11-26: RECIPE / MB/s / QR titles as our own icons, the stock
style): the stock QS title images (menu_cine_format_qs "FORMAT", menu_cine_fps "FPS" ...: white text, 74 px high, cap
rows 24..49) re-cut letter by letter from the firmware's own images and set again -- the same glyphs, the same baseline,
the stock letter gaps.  Letters the stock titles lack: 'Q' = the stock 'O' with a tail of its own stroke width; the
lower-case 's' = the stock 'S' (FPS) scaled to a lower-case height (19 of the cap 26).

    python3 -B icons/build_icons.py          # writes icons/<name>.png previews (and checks the encode round trip)

images() -> [(name, width, xci bytes)] is what build_qsct.py packs (an NBR image pack in the go FT4S file's logo
slot, loaded by fpui_install like the fpSup page's logo).  No device I/O."""
import pathlib
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT / 'research' / 'ui' / 'tools')]
import nbr_stock as N                      # noqa: E402
import xci                                 # noqa: E402

HEIGHT = 74
GAP = 3                                    # the stock gap between letters (FORMAT: 3 / 4 / 3 / 3 px)
# (source image, its text, the letter's index in the column runs of that image)
LETTERS = {'R': ('menu_cine_format_qs', 2), 'E': ('menu_preAF_qs', 2), 'C': ('menu_cine_color_qs', 0),
           'I': ('menu_audio_qs', 3), 'P': ('menu_preAF_qs', 0), 'M': ('menu_cine_format_qs', 3),
           'B': ('menu_wb', 1), '/': ('menu_face_eye_qs', 4), 'O': ('menu_cine_color_qs', 1)}
# The images: name, text, width, face, letter gap.  Tile (QS page / editor grid Icon01) images in the stock title
# widths (150 like FORMAT, 86 like FPS); 0.0.15test: list strip images 86 wide like every stock list image.
TILE = (('qss_recipe_qs', 'RECIPE', 150, 'title', GAP), ('qss_mbps_qs', 'MB/s', 150, 'title', GAP),
        ('qss_qr', 'QR', 86, 'title', GAP))
LIST = (('qss_recipe', 'RECIPE', 86, 'small', 2), ('qss_mbps', 'MB/s', 86, 'title', 2))
IMAGES = TILE + LIST
# What a client names (its icon = the CSV IMAGE: the list strip image), its text, the tile image (stock: menu_audio
# in the list, menu_audio_qs in the tile; QR's 86-wide image is both, as stock FPS's).
FUNCS = (('qss_recipe', 'RECIPE', 'qss_recipe_qs'), ('qss_mbps', 'MB/s', 'qss_mbps_qs'), ('qss_qr', 'QR', 'qss_qr'))
NAMES = tuple(n for n, _t, _g in FUNCS)
WIDTH = {n: w for n, _t, w, _f, _g in IMAGES}
WIDTH_LIST = {n: w for n, _t, w, _f, _g in LIST}

_NBR = []


def nbr():
    if not _NBR:
        _NBR.append(N.StockNbr((ROOT / 'out' / 'seg0_c0000000.bin').read_bytes()))
    return _NBR[0]


def stock(name):
    by = {e.path.rsplit('/', 1)[-1][:-4]: e for e in nbr().entries if e.path.endswith('.xci')}
    _w, _h, lum, al = xci.decode(nbr().read(by[name].path))
    return np.asarray(al, dtype=np.float64)


def runs(al):
    cols = (al > 0).any(0)
    out, i = [], 0
    while i < len(cols):
        if cols[i]:
            j = i
            while j < len(cols) and cols[j]:
                j += 1
            out.append((i, j))
            i = j
        else:
            i += 1
    return out


def letter(ch):
    """the glyph's alpha columns at its own rows (74 high)"""
    if ch == 'Q':
        o = letter('O')
        h, w = o.shape
        pad = 3
        big = Image.new('L', ((w + pad) * 4, h * 4), 0)
        d = ImageDraw.Draw(big)
        # the tail: from inside the bowl's lower right out past it, the 'O' stroke width (3 px), drawn at 4x and
        # box-filtered down (antialiased like the stock glyph edges)
        d.line([((w * 0.58) * 4, 41.5 * 4), ((w + 1.5) * 4, 51.5 * 4)], fill=255, width=3 * 4)
        tail = np.asarray(big.resize((w + pad, h), Image.Resampling.BOX), dtype=np.float64)
        out = np.zeros((h, w + pad))
        out[:, :w] = o
        return np.maximum(out, tail)
    if ch == 's':
        # the stock 'S' (FPS) scaled to a lower-case height: x-height 19 of the cap 26 (the stock title font has no
        # lower case; the plain UI font's 's' sits at about 0.73 of its caps), width 0.85, on the baseline row 49
        src = stock('menu_cine_fps')
        a, b = runs(src)[2]
        cap = src[24:50, a:b]
        im = Image.fromarray(cap.astype(np.uint8)).resize((round((b - a) * 0.85), 19), Image.Resampling.LANCZOS)
        g = np.asarray(im, dtype=np.float64)
        out = np.zeros((HEIGHT, g.shape[1]))
        out[50 - 19:50] = g
        return out
    src, k = LETTERS[ch]
    al = stock(src)
    a, b = runs(al)[k]
    return al[:, a:b]


def scaled(g, cap, top):
    """a cap-26 title glyph (rows 24..49) at cap height `cap`, its cap line at row `top` (box-filtered at 4x, so
    the stroke scales with it: the stock list font's cap-20 'I' is 3 px, the title's cap-26 'I' 4 px)"""
    rows = np.where((g > 0).any(1))[0]
    y0 = 24
    y1 = max(50, rows.max() + 1)
    src = g[y0:y1]
    f = cap / 26
    w, h = max(1, round(src.shape[1] * f)), max(1, round(src.shape[0] * f))
    im = Image.fromarray(src.clip(0, 255).astype(np.uint8)).resize((w * 4, h * 4), Image.Resampling.LANCZOS)
    a = np.asarray(im.resize((w, h), Image.Resampling.BOX), dtype=np.float64)
    out = np.zeros((HEIGHT, w))
    out[top:top + h] = a[:HEIGHT - top]
    return out


# 0.0.15test (Bei after SS3684): the editor's list strip draws a function's CSV IMAGE -- stock gives each list row an
# 86x74 image of its own (menu_audio "AUDIO", menu_focus "FOCUS": a smaller cap-20 face, rows 27..46, 2 px gaps;
# short words in the title face: menu_cine_resolution "RES.", menu_cine_timeCode "TC") beside the wide _qs title
# image the QS tile uses (menu_audio_qs).  The stock list face's own letters where a stock list image has them alone
# in a column run; the others are the title face scaled to cap 20.
SMALL = {'R': ('menu_cine_color', 2), 'C': ('menu_focus', 2), 'I': ('menu_audio', 3), 'S': ('menu_focus', 4),
         'F': ('menu_focus', 0), 'O': ('menu_focus', 1), 'U': ('menu_focus', 3), 'A': ('menu_audio', 0),
         'D': ('menu_audio', 2)}
SMALL_TOP, SMALL_CAP, SMALL_GAP = 27, 20, 2


def letter_small(ch):
    if ch in SMALL:
        src, k = SMALL[ch]
        al = stock(src)
        a, b = runs(al)[k]
        return al[:, a:b]
    return scaled(letter(ch), SMALL_CAP, SMALL_TOP)


def render(text, width, face='title', gap=GAP):
    glyphs = [letter(c) if face == 'title' else letter_small(c) for c in text]
    total = sum(g.shape[1] for g in glyphs) + gap * (len(glyphs) - 1)
    assert total <= width - 6, (text, total, width)
    out = np.zeros((HEIGHT, width))
    x = (width - total) // 2
    for g in glyphs:
        out[:, x:x + g.shape[1]] = np.maximum(out[:, x:x + g.shape[1]], g)
        x += g.shape[1] + gap
    # premultiplied white ARGB4444, as the stock title images (lum = alpha)
    return (((out.clip(0, 255).astype(np.uint16) * 15 + 127) // 255) * 17).astype(np.uint8)


def images():
    out = []
    for name, text, width, face, gap in IMAGES:
        a = render(text, width, face, gap)
        blob = xci.encode(a, a)
        w, h, lum, al = xci.decode(blob)
        assert (w, h) == (width, HEIGHT) and np.array_equal(lum, a) and np.array_equal(al, a)
        out.append((name, width, blob))
    return out


def preview(path=HERE):
    """<name>.png at 2x on the QS tile's dark grey, and a sheet next to the stock FORMAT / FPS for comparison"""
    tiles = []
    for name, width, blob in images():
        _w, _h, _lum, al = xci.decode(blob)
        img = Image.new('RGBA', (width, HEIGHT), (40, 40, 40, 255))
        img.alpha_composite(Image.fromarray(np.dstack([np.full_like(al, 255)] * 3 + [al]).astype(np.uint8)))
        img = img.convert('RGB').resize((width * 2, HEIGHT * 2), Image.Resampling.NEAREST)
        img.save(path / f'{name}.png')
        tiles.append(img)
    for n in ('menu_cine_format_qs', 'menu_cine_fps'):
        al = stock(n).astype(np.uint8)
        img = Image.new('RGBA', (al.shape[1], HEIGHT), (40, 40, 40, 255))
        img.alpha_composite(Image.fromarray(np.dstack([np.full_like(al, 255)] * 3 + [al])))
        tiles.append(img.convert('RGB').resize((al.shape[1] * 2, HEIGHT * 2), Image.Resampling.NEAREST))
    sheet = Image.new('RGB', (sum(t.width for t in tiles) + 12 * len(tiles), HEIGHT * 2), (255, 0, 255))
    x = 0
    for t in tiles:
        sheet.paste(t, (x, 0))
        x += t.width + 12
    sheet.save(path / 'sheet_with_stock_FORMAT_FPS.png')


SS3684 = HERE.parent / 'validation' / '20261127-v014test' / '141222-qs014_editor-SS3684.jpg'


def preview_list(path=HERE, shot=SS3684):
    """list_strip_vs_SS3684.png: the editor's list strip as the camera drew it with 0.0.14test (SS3684, the 150-wide tile
    images squeezed into the 86-wide cells), the same strip with 0.0.15test's list images put in the last three
    cells, and a stock list image (menu_cine_timeCode "TC") put the same way over its own cell as the placement check.
    Placement measured on SS3684: cells 92 px apart (centres x 97 + 92 i), drawn 1:1 (TC's cap rows 24..49 at
    y 531..556: the image top at y 507)."""
    shot_im = Image.open(shot).convert('RGB')
    y0, y1 = 500, 588
    real = shot_im.crop((0, y0, shot_im.width, y1))
    ours = real.copy()
    by = {n: (w, b) for n, w, b in images()}

    def put(img, k, al, bg):
        cx = 97 + 92 * k
        w = al.shape[1]
        box = (cx - 43, 507 - y0, cx + 43, 507 - y0 + HEIGHT)
        if bg is not None:                              # the cell's own background, from the screenshot
            img.paste(bg, (box[0] + 2, box[1] + 2, box[2] - 2, box[3] - 2))
        layer = Image.new('RGBA', (w, HEIGHT), (0, 0, 0, 0))
        layer.putalpha(Image.fromarray(al.astype(np.uint8)))
        white = Image.new('RGBA', (w, HEIGHT), (255, 255, 255, 255))
        white.putalpha(Image.fromarray(al.astype(np.uint8)))
        base = img.convert('RGBA')
        base.alpha_composite(white, (cx - w // 2, 507 - y0))
        img.paste(base.convert('RGB'))
    for k, name in ((7, 'qss_recipe'), (8, 'qss_mbps'), (9, 'qss_qr')):
        _w, _h, _lum, al = xci.decode(by[name][1])
        bg = shot_im.getpixel((97 + 92 * k - 30, 520))
        put(ours, k, al, bg)
    check = real.copy()
    put(check, 3, stock('menu_cine_timeCode'), shot_im.getpixel((97 + 92 * 3 - 30, 520)))
    put(check, 6, stock('menu_focus'), shot_im.getpixel((97 + 92 * 6 - 30, 520)))   # a stock 5-letter list word
    rows = [real, ours, check]
    notes = ('SS3684: 0.0.14test on the camera', '0.0.15test list images in cells 8-10',
             'check: stock TC (cell 4) and FOCUS (cell 7) placed the same way')
    zoom = ours.crop((0, 0, ours.width, ours.height)).resize((ours.width * 2, ours.height * 2), Image.Resampling.LANCZOS)
    zoom = zoom.crop((92 * 2 * 2, 0, zoom.width, zoom.height))
    sheet = Image.new('RGB', (max(zoom.width, real.width), sum(r.height + 8 for r in rows) + zoom.height), (255, 0, 255))
    y = 0
    d = ImageDraw.Draw(sheet)
    for i, r in enumerate(rows + [zoom]):
        sheet.paste(r, (0, y))
        if i < len(notes):
            d.rectangle((real.width + 8, y + 30, sheet.width, y + 52), fill=(0, 0, 0))
            d.text((real.width + 14, y + 34), notes[i], fill=(255, 255, 255))
        y += r.height + 8
    sheet.save(path / 'list_strip_vs_SS3684.png')


if __name__ == '__main__':
    preview()
    preview_list()
    for name, width, blob in images():
        print(name, width, len(blob), 'B')
