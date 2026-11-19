#!/usr/bin/env python3
"""Offline model of the SIGMA fp 5.02 AF evaluation-window arithmetic (u32, as the firmware computes it).

    geometry()  FUN_c0686800 (param_4 == 0 path): the AF frame -> the 14-word result it copies out
    window()    FUN_c06862b0's use of that result: -> (cell w, cell h, y0, x0), the words of 0x30050010 / 18
    conv()      both
    picture()   the picture's rectangle on the display: the pair's shape fitted into D, centred (exact rationals)
    true_win()  where a display-relative frame really is for that picture -- the physical reference

Two coordinate spaces (2026-11-19, the reason 0.0.13test's hook never fired): the PAIR is the LV buffer box (up to
1620 x 1080, FUN_c0436f28(LV manager, 0) +4 / +8); D is the display object's own size (+0xC0 / +0xC4), 1024 x 682 on
the LCD.  Only the pair's shape matters to the conversion.

fix=True is H_AFBOX (ap.c, the K_MID hook at C0686ACC): when the firmware's imgH = (pair_h * D_w + pair_w / 2) / pair_w
is >= D_h + 2 (its `(D_h - imgH + 1) >> 1` would wrap), imgH = D_h and imgW = (pair_w * D_h + pair_h / 2) / pair_h.

Inputs, by how they are known (validation/20261119-af/LOG.md):
  measured on the camera 2026-11-19 (mem get): D = 1024 x 682 (standby, SQ 2016x2016); the pair 1072 x 1080 for that
    format; the raster 2016 x 1344 and each row's visible size; the windows in MEASURED (the first three rows: 0.0.11 / 0.0.12test, their pairs
    not read back; the other eight: 0.0.13test, everything but the frame read back).
  inferred from the firmware read offline: the arithmetic itself; S = the raster in mode 8; zoom / bin / x3 neutral.
  fitted (NOT measured): the AF frame FRAME = (945, 608) 124 x 124 on the S grid, one 1 x 1 cell (the only frame within
    +-15 that gives all eleven measured rows at D = 1024 x 682; y 608 / 609 and sizes 122..125 fit equally;
    the camera's flag byte is 0 and it runs 16 x 16 cells -- the model's nx = ny = 0 is part of the fit); div = (2, 2);
    the pairs of the first three rows (1616x1080, 1620x1074: apc_box's outputs, not read back).
`python3 -B af_model.py` prints the eleven measured rows.  test_af_box.py runs the ROM's FUN_c0686800 against geometry();
window() is NOT executed from the ROM anywhere.
"""
M = 0xFFFFFFFF
WORDS = ('Sw', 'Sh', 'Cw', 'Ch', 'biny', 'binx', 'imgW', 'imgH', 'X', 'Y', 'Wd', 'Hd', 'offX', 'offY')   # sp+0x84..


def geometry(S, D, pair, ras, vis, zoom=(1023, 1023), binmul=(1, 1), k3=0, frame='fitted', flag=1,
             asp=2, fix=False):
    """-> dict of WORDS (frame None: X .. offY stay 0, as the function's memset leaves them)"""
    if frame == 'fitted': frame = FRAME
    Sw, Sh = max(1, S[0]), max(1, S[1]); Dw, Dh = D; pw, ph = max(1, pair[0]), max(1, pair[1])
    k = 3 if k3 else 1
    if k != 1 and k * ras[1] > Sh: k = 1
    mx, my = (ras[0] - vis[0]) >> 1, (ras[1] - vis[1]) >> 1          # snapshot +0x70 / +0x74 (FUN_c0436138)
    vw, vh = (ras[0] - 2 * mx) & M, (k * ras[1] - 2 * my) & M
    zx, zy = max(0x400, zoom[0]), max(0x400, zoom[1])
    Cw = min(Sw, ((((zx * vw + 0x200) & M) >> 10) * binmul[0]) & M)
    Ch = min(Sh, ((((zy * vh + 0x200) & M) >> 10) * binmul[1]) & M)
    imgW = max(1, Dw); imgH = max(1, (ph * Dw + (pw >> 1)) // pw)
    if fix and Dw and Dh and imgH >= Dh + 2: imgW, imgH = max(1, (pw * Dh + (ph >> 1)) // ph), Dh
    X = Y = Wd = Hd = offX = offY = 0
    if frame is not None:
        x, y, _, _, w, h = frame
        if asp == 2 or flag:
            X = (x * Dw + (Sw >> 1)) // Sw; Y = (Dh * y + (Sh >> 1)) // Sh
            offX = min(((Dw - imgW + 1) & M) >> 1, X); offY = min(((Dh - imgH + 1) & M) >> 1, Y)
        else:
            X = (x * imgW + (Sw >> 1)) // Sw; Y = (y * imgH + (Sh >> 1)) // Sh
        Wd = (w * imgW + (Sw >> 1)) // Sw; Hd = (h * imgH + (Sh >> 1)) // Sh
    return dict(Sw=Sw, Sh=Sh, Cw=Cw, Ch=Ch, biny=binmul[1], binx=binmul[0], imgW=imgW, imgH=imgH, X=X, Y=Y, Wd=Wd, Hd=Hd,
                offX=offX, offY=offY)


def window(g, frame, div=(2, 2), vdiv=False):
    """the writer's arithmetic on a result g (a dict of WORDS) -> (cell w, cell h, y0, x0) as LOG.md prints them"""
    nx, ny = frame[2], frame[3]
    Sw, Sh, Cw, Ch, imgW, imgH = g['Sw'], g['Sh'], g['Cw'], g['Ch'], g['imgW'], g['imgH']
    dx, dy = div
    xr = ((((g['X'] - g['offX']) * Cw + (imgW >> 1)) // imgW + ((Sw - Cw) >> 1)) // dx)
    yr = ((((g['Y'] - g['offY']) * Ch + (imgH >> 1)) // imgH + ((Sh - Ch) >> 1)) // dy)
    cw = ((g['Wd'] * Cw + (imgW >> 1)) // imgW) // dx; ch = ((g['Hd'] * Ch + (imgH >> 1)) // imgH) // dy
    if Cw <= ((dx * (cw * (nx + 1) + xr) - ((Sw - Cw) >> 1)) & M):
        cw = max(1, ((((Cw - dx * xr) & M) // (nx + 1) - 1) & M) // dx)
    if Ch <= ((dy * (ch * (ny + 1) + yr) - ((Sh - Ch) >> 1)) & M):
        ch = max(1, ((((Ch - dy * yr) & M) // (ny + 1) - 1) & M) // dy)
    if vdiv: ch //= g['biny']                                       # only when *(imager)+0x1C == 0 (not determined)
    cw = max(2, cw) & ~1; ch = max(2, ch) & ~1
    return (cw & 0xFFFF, ch & 0xFFFF, yr & 0xFFFF, xr & 0xFFFF)


def conv(S, D, pair, ras, vis, zoom=(1023, 1023), binmul=(1, 1), k3=0, frame='fitted', flag=1,
         asp=2, div=(2, 2), vdiv=False, fix=False):
    if frame == 'fitted': frame = FRAME
    g = geometry(S, D, pair, ras, vis, zoom, binmul, k3, frame, flag, asp, fix)
    return dict(g, win=window(g, frame, div, vdiv))


def picture(D, box):
    """(w, h) of the picture on the display: the box's shape fitted into D (exact; the centred rectangle)"""
    from fractions import Fraction as Fr
    (Dw, Dh), (bw, bh) = D, box
    return (Fr(bw * Dh, bh), Fr(Dh)) if bw * Dh < bh * Dw else (Fr(Dw), Fr(bh * Dw, bw))


def true_win(S, D, box, C, frame, div=(2, 2)):
    """the window of a display-relative frame for the centred picture() (exact rationals, floor at the end)"""
    from fractions import Fraction as Fr
    x, y, nx, ny, w, h = frame; (Sw, Sh), (Dw, Dh), (Cw, Ch) = S, D, C
    pw, ph = picture(D, box)
    X, Y = Fr(x * Dw, Sw), Fr(y * Dh, Sh)
    xs = min(max(X - (Dw - pw) / 2, 0), pw) * Cw / pw + Fr(Sw - Cw, 2)
    ys = min(max(Y - (Dh - ph) / 2, 0), ph) * Ch / ph + Fr(Sh - Ch, 2)
    # the cell: the firmware scales the frame's SIZE by the image (w / S of the crop), not by the display -- every
    # measured row has 60 x 60 whatever the pair; only the POSITION is display-relative
    return (int(Fr(w * Cw, Sw) / div[0]) & ~1, int(Fr(h * Ch, Sh) / div[1]) & ~1, int(ys / div[1]), int(xs / div[0]))


def lcd_frame(S, D, cx, cy, n=64):
    """an n-unit display frame centred at (cx, cy) display units, on the S grid: (x, y, nx, ny, w, h)"""
    return (round((cx - n / 2) * S[0] / D[0]), round((cy - n / 2) * S[1] / D[1]), 0, 0,
            round(n * S[0] / D[0]), round(n * S[1] / D[1]))


LCD = (1024, 682)                       # D, measured 2026-11-19 ([[0xC3075230] + 0xC0] / + 0xC4, standby, the LCD)
GRID = (2016, 1344)                     # S = the raster, mode 8 (MONIT1_60), measured
FRAME = (945, 608, 0, 0, 124, 124)      # fitted, see the module text
# the camera's rows (LOG.md, standby, raster 2016 x 1344): name, pair, visible, measured (cell w, cell h, y0, x0)
MEASURED = (('0.0.11 OG3.5K 1x1 pair 1616x1080', (1616, 1080), (2000, 1334), (60, 60, 2, 473)),
            ('same, visible still stock      ', (1616, 1080), (2000, 1125), (60, 52, 54, 473)),
            ('OG3K 1x2 pair 1620x1074        ', (1620, 1074), (2000, 1322), (60, 60, 304, 473)),
            # 0.0.13test, its hook inert = unhooked (base13.sweep.json / s1.sweep.json): pair, D, raster, visible read
            # back in every row; the standby visible stayed 1992 x 1328 (recipes set over USB, sq_test 41 / 19)
            ('OG 3584x2394 12b 1x1           ', (1620, 1080), (1992, 1328), (60, 60, 304, 473)),
            ('OG 3024x2020 12b 1x2           ', (1620, 1074), (1992, 1328), (60, 60, 304, 473)),
            ('HD 1920x1080 12b 1x1           ', (1620, 911), (1992, 1328), (60, 60, 299, 473)),
            ('SQ 4032x4032 12b 1x1           ', (1072, 1080), (1992, 1328), (60, 60, 4, 473)),
            ('SQ 1344x1344 12b 1x1           ', (1072, 1080), (1992, 1328), (60, 60, 4, 473)),
            ('SQ 2016x2016 12b 1x1           ', (1072, 1080), (1992, 1328), (60, 60, 4, 473)),
            ('S16 2096x412 12b 1x1           ', (1620, 316), (1992, 1328), (60, 60, 230, 473)),
            ('OG 6048x1346 12b 1x1           ', (1620, 360), (1992, 1328), (60, 60, 243, 473)))

if __name__ == '__main__':
    for name, pair, vis, want in MEASURED:
        r = conv(GRID, LCD, pair, GRID, vis)
        print(name, r['win'], 'want', want, 'OK' if want == r['win'] else 'MISMATCH')
    print('--- predictions, standby, mode 8, raster 2016 x 1344, D 1024 x 682, the fitted frame: unhooked / H_AFBOX / true')
    for name, pair, vis in (('SQ (4032 / 2016 / 1344) 12b 1x1', (1072, 1080), (1992, 1328)),
                            ('OG 3584x2394 12b 1x1', (1620, 1080), (1992, 1328)),
                            ('HD 1920x1080 (16:9) ', (1620, 911), (1992, 1328))):
        a, b = conv(GRID, LCD, pair, GRID, vis), conv(GRID, LCD, pair, GRID, vis, fix=True)
        print(name, 'pair', pair, 'visible', vis, a['win'], b['win'], true_win(GRID, LCD, pair, (a['Cw'], a['Ch']), FRAME))
