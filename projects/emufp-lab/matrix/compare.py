"""Pixel comparison of two matrix runs, step by step, with known-flaky regions masked (FINDINGS F6).
    python3 matrix/compare.py A B"""
import sys, pathlib
from PIL import Image, ImageChops, ImageDraw
OUT = pathlib.Path(__file__).resolve().parents[1] / 'runs/matrix'
MASKS = [(56, 586, 98, 608)]            # F6: transient half glyph, old and new versions alike
LV_MASKS = [(517, 641, 599, 669)]       # live view only: the blinking exposure-compensation field (emu.settle note)
LV_STEPS = {'lv', 'closed'}
STEPS = ['lv', 'qs', 't2', 't3', 't4', 't4-ael', 't4-back', 't8', 't7', 't6', 't5', 't1', 'closed', 'reopen']
def diff(a, b, step=''):
    A = Image.open(a).convert('RGB'); B = Image.open(b).convert('RGB')
    for m in MASKS + (LV_MASKS if step in LV_STEPS else []):
        ImageDraw.Draw(A).rectangle(m, fill=0); ImageDraw.Draw(B).rectangle(m, fill=0)
    d = ImageChops.difference(A, B).convert('L')
    return sum(1 for v in d.getdata() if v), d.getbbox()
if __name__ == '__main__':
    x, y = sys.argv[1:3]
    steps = sorted(p.stem for p in (OUT / x).glob('*.png') if '.' not in p.stem and 'sheet' not in p.stem) if len(sys.argv) > 3 else STEPS
    bad = 0
    for s in steps:
        n, box = diff(OUT / x / f'{s}.png', OUT / y / f'{s}.png', s)
        bad += n > 0
        print(s, 'same' if not n else f'DIFF {n} px {box}')
    print('RESULT', 'IDENTICAL' if not bad else f'{bad} steps differ')
