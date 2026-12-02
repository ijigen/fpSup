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
           'B': ('menu_wb', 1), '/': ('menu_face_eye_qs', 4), 'O': ('menu_cine_color_qs', 1),
           'A': ('menu_audio_qs', 0), 'S': ('menu_cine_fps', 2), 'T': ('menu_cine_timeCode', 0)}   # 0.1.9test ASPECT
# name, text, image width (the stock title widths: 150 for the long ones, 86 for FPS / RES.)
# 0.1.9test (Bei 12-03): Sensor Lab's display-shape function, named ASPECT (was DESQUEEZE: it is for non-1:1 formats)
ICONS = (('qss_recipe', 'RECIPE', 150), ('qss_mbps', 'MB/s', 150), ('qss_qr', 'QR', 86), ('qss_aspect', 'ASPECT', 150))
NAMES = tuple(n for n, _t, _w in ICONS)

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


def render(text, width):
    glyphs = [letter(c) for c in text]
    total = sum(g.shape[1] for g in glyphs) + GAP * (len(glyphs) - 1)
    assert total <= width - 8, (text, total, width)
    out = np.zeros((HEIGHT, width))
    x = (width - total) // 2
    for g in glyphs:
        out[:, x:x + g.shape[1]] = np.maximum(out[:, x:x + g.shape[1]], g)
        x += g.shape[1] + GAP
    # premultiplied white ARGB4444, as the stock title images (lum = alpha)
    return (((out.clip(0, 255).astype(np.uint16) * 15 + 127) // 255) * 17).astype(np.uint8)


def images():
    out = []
    for name, text, width in ICONS:
        a = render(text, width)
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


if __name__ == '__main__':
    preview()
    for name, width, blob in images():
        print(name, width, len(blob), 'B')
