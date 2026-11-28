#!/usr/bin/env python3
"""QS-Share 0.0.19test: long option texts in the QS option strip -- what they cost, and shortened wordings for Bei to
choose from (nothing is decided here).  Offline; writes wording_0019.png next to this file.

The widths are qsct.c's own estimate (qc_small_w: digits 9, capitals 10 (I 4, M/W 13), lower case 8 (i/l/j 4, f/t/r 5,
m/w 12), space 6, '.,:;' 4, '[]()/|' 5, U+2192 18, U+00D7 9; a label counts 4/3 of it) and its pitch rule (qc_focus:
p = 2 -> 7 options of 128 px, 3 -> 5 of 192, 4 -> 4 of 256, 5..7 -> 3; the widest line + 10 must fit 64 p).  The texts
are Sensor Lab's (projects/sensorlab-imx410/qs/slqs.c sq_footer / why_not / short_name); the reasons shown are examples
of what why_not() writes, not a list read from the camera.  The drawing uses a desktop font, not the camera's."""
import pathlib
from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
CJK = ImageFont.truetype('/System/Library/Fonts/STHeiti Medium.ttc', 22)
CJK_S = ImageFont.truetype('/System/Library/Fonts/STHeiti Light.ttc', 18)
LAT = ImageFont.truetype('/Library/Fonts/Arial Unicode.ttf', 22)
LAT_S = ImageFont.truetype('/Library/Fonts/Arial Unicode.ttf', 16)


def small_w(t):
    w = 0
    for ch in t:
        if ch.isdigit():
            w += 9
        elif 'A' <= ch <= 'Z':
            w += 4 if ch == 'I' else 13 if ch in 'MW' else 10
        elif 'a' <= ch <= 'z':
            w += 4 if ch in 'ilj' else 5 if ch in 'ftr' else 12 if ch in 'mw' else 8
        elif ch == ' ':
            w += 6
        elif ch in '.,:;':
            w += 4
        elif ch in '[]()/|':
            w += 5
        elif ch == '→':
            w += 18
        elif ch == '×':
            w += 9
        else:
            w += 14 if ord(ch) >= 0x80 else 8
    return w


def pitch(opts):
    """qc_focus's rule for a window of options [(label, small)]: (p, shown)"""
    n, p = len(opts), 2
    while True:
        mx = 7 if p == 2 else 5 if p == 3 else 4 if p == 4 else 3
        m = min(n, mx)
        if p % 2 and not m % 2 and p < 7:
            p += 1
            continue
        wmax = max(max(small_w(s) if s else 0, (small_w(l) * 4) // 3 if l else 0) for l, s in opts[:m])
        if wmax + 10 <= 64 * p or p >= 7:
            return p, m, wmax
        p += 1


ISP = ['1'] + [f'3[{k}]' for k in ('1,1,1', '1,2,1', '1,4,1', '1,6,1', '1,14,1', '0,1,0')]
CASES = [
    ('RECIPE 預設（兩行）', [('12b 2x1', '25.3ms H2004'), ('12b 1x1', '12.6ms'), ('14b 1x2', '7.4ms'),
                            ('12b 2x2', '6.3ms H1003'), ('14b 1x1', '25.3ms'), ('12b 1x2', '8.1ms'), ('14b 2x1', '19.0ms')],
     None),
    ('ISP 合併：不能選的原因（一個差異）', [(l, 'SOFT →12bit S.HBIN2' if i % 2 else 'SOFT') for i, l in enumerate(ISP)],
     [('甲 縮寫：S.HBIN2 → SH2、12bit → 12b', [(l, 'SOFT →12b SH2' if i % 2 else 'SOFT') for i, l in enumerate(ISP)]),
      ('乙 只寫第一個差異（「…」相機字型有沒有：沒驗）', [(l, 'SOFT →12b…' if i % 2 else 'SOFT') for i, l in enumerate(ISP)]),
      ('丙 不能選時不寫 SOFT／STD', [(l, '→12bit S.HBIN2' if i % 2 else 'SOFT') for i, l in enumerate(ISP)])]),
    ('ISP 合併：不能選的原因（兩個差異）', [(l, 'SOFT →12bit S.HBIN2 I.VBIN3' if i % 2 else 'SOFT') for i, l in enumerate(ISP)],
     [('甲 縮寫', [(l, 'SOFT →12b SH2 IV3' if i % 2 else 'SOFT') for i, l in enumerate(ISP)]),
      ('甲＋丙', [(l, '→12b SH2 IV3' if i % 2 else 'SOFT') for i, l in enumerate(ISP)])]),
    ('ISP 合併：這個 RES 沒有', [(l, 'SOFT not at this RES' if i % 2 else 'SOFT') for i, l in enumerate(ISP)],
     [('丁 改成「no RES」', [(l, 'SOFT no RES' if i % 2 else 'SOFT') for i, l in enumerate(ISP)]),
      ('丁＋丙', [(l, 'no RES' if i % 2 else 'SOFT') for i, l in enumerate(ISP)])]),
]

W, ROW_H = 1100, 112


def strip(d, y, opts, p, m, title, note):
    d.text((10, y), title, font=CJK, fill='#e8e8e8')
    d.text((10, y + 26), note, font=CJK_S, fill='#9aa3ab')
    y0 = y + 50
    d.rectangle([38, y0, 38 + 1024, y0 + 56], outline='#444', fill='#111')
    x = 38 + 512 - 32 * p * m
    for k in range(m):
        l, s = opts[k]
        x0 = x + 64 * p * k
        d.rectangle([x0, y0, x0 + 64 * p, y0 + 56], outline='#555')
        for txt, fnt, dy, est, col in ((l, LAT, 2, (small_w(l) * 4) // 3, '#ffffff'), (s, LAT_S, 32, small_w(s or ''), '#9aa3ab')):
            if not txt:
                continue
            cx = x0 + 32 * p
            over = est + 10 > 64 * p
            d.text((cx - est / 2, y0 + dy), txt, font=fnt, fill='#ff5050' if over else col)
    return y0 + 56


def main():
    rows = sum(1 + 2 * (c[2] is not None) + len(c[2] or []) for c in CASES)
    img = Image.new('RGB', (W, 90 + rows * ROW_H), '#000000')
    d = ImageDraw.Draw(img)
    d.text((10, 8), 'QS-Share 0.0.19test 選項列：字太長時（請 Bei 選，沒有預設）', font=CJK, fill='#ffd66b')
    d.text((10, 40), '字寬是 qsct.c 的估算；字長 → 格子變寬、一次看得到的選項變少（7 → 5 → 4 → 3）。紅字＝放在 128 px 格會擠到旁邊。',
           font=CJK_S, fill='#9aa3ab')
    y = 80
    for title, opts, props in CASES:
        p, m, wmax = pitch(opts)
        y = strip(d, y, opts, 2, min(7, len(opts)), f'{title}：硬塞 128 px 格（不會這樣，只是看哪裡擠）', '紅字超出自己的格子') + 20
        y = strip(d, y, opts, p, m, f'{title}：現在的規則', f'格寬 {64 * p} px、一次 {m} 個（最寬一行約 {wmax} px）') + 20
        for name, alt in props or []:
            pa, ma, wa = pitch(alt)
            y = strip(d, y, alt, pa, ma, f'  提案 {name}', f'格寬 {64 * pa} px、一次 {ma} 個（最寬一行約 {wa} px）') + 20
    img = img.crop((0, 0, W, y + 10))
    out = HERE / 'wording_0019.png'
    img.save(out)
    print(out, img.size)


if __name__ == '__main__':
    main()
