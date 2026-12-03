"""0.1.8test (Bei 2026-12-02): the input-range setting, host twin of native/import.c imp_author / imp_fp_apply and
library4.c lib_fp.

An author puts the "fp range node" on node 1 in DaVinci and exports Generate LUT (a plain 0..1 3D cube, no
INPUT_RANGE line).  With the setting at "fp latitude" (the default) the sup reads that file as
projects/lut-sup/assets/davinci-range-nodes/fp_finish_lut.py would have rewritten it:
  - Gamma 2.4 / 2.6, sRGB, Rec.709, Adobe RGB, Blackmagic Design Film (0.1.9test, Bei 2026-12-03): LUT_3D_INPUT_RANGE
    lo hi (the gamma's ends, fp_range_ends.json, %.7f);
  - Linear: a 4096-point 1D shaper, linear 0..16 -> the Gamma 2.4 grid (%.8f), then the 3D table at 0..1.
"0-1" reads it as written.  A cube with its own range or a 1D stage is read as written.
0.1.9test: Blackmagic Design (its one gamma, Film) gets the same rule -- DaVinci's Camera Raw BMD Film passes values
above 1.0 (measured 2026-12-03: linear 6 -> 1.000, 8 -> 1.063, validation/20261124-resolve-ref lut_tone_bmd16.py), so a
0..1 export clips above ~linear 5.8; its ends are bmd-film(ISO100 noise floor) .. bmd-film(16).
0.1.12test: Film Gen 4 (Pocket 6K) too -- its ends are bmd_p6k.film(c 5) at the same linear ends (0.0737049 .. 1.0806072).

finish() is that rewrite (fp_finish_lut.py's numbers and formatting); the camera does the same on its asset, and
test_fp_range checks that a plain export with the setting on converts to the same .JFT bytes as fp_finish_lut.py's
file of it."""
import numpy as np

# fp_range_ends.json (projects/lut-sup/assets/davinci-range-nodes; test_fp_range compares) -- the node's 0..1 ends
ENDS = {
    'Linear': (0.00017263349150062197, 16.0),
    'Gamma2.4': (0.027048017531441967, 3.174802103936399),
    'Gamma2.6': (0.03570593462289899, 2.9048457122286497),
    'sRGB': (0.002230424710188036, 3.2944162196529008),
    'Rec709': (0.0007768507117527989, 3.7279402762497615),
    'AdobeRGB': (0.019453363234744395, 3.527944117160749),
    'BMDFilm': (0.036242290791510416, 1.1896093492396786),
    'P6KFilmGen4': (0.07370486049150315, 1.0806071757537152),   # 0.1.12test: Pocket 6K Film Gen 4 (bmd_p6k c 5) at the same linear ends
}
NODE = {'linear': 'Linear', 'gamma24': 'Gamma2.4', 'gamma26': 'Gamma2.6', 'srgb': 'sRGB', 'rec709': 'Rec709',
        'adobe-rgb': 'AdobeRGB', 'blackmagic-film': 'BMDFilm', 'blackmagic-p6k-film-gen4': 'P6KFilmGen4'}   # cinemadng gamma key -> fp_finish_lut.py's GAMMA
SHAPER_N = 4096
LABELS = ('fp latitude', '0-1', 'As in file')   # the settings row (build_sup strings 128..130, settings_y51.RANGE)
VALUES = ('fp', 'unit')                          # # FPSUP_INPUT_RANGE, library.py 'input_range'
# native/library4.h lib_entry.range
KNOWN, PLAIN, A_SET, A_UNIT, U_SET, U_UNIT = 1, 2, 4, 8, 16, 32
Q20 = 1 << 20


def q20(token):
    """native/import.c imp_q20 on a decimal text: round(value * 2^20), ties to even."""
    from fractions import Fraction
    return round(Fraction(token) * Q20)


def ends_q20(gamma):
    """(lo, hi) of the 3D range the camera's asset holds for a non-Linear gamma (cinemadng key): the %.7f text, Q20."""
    lo, hi = ENDS[NODE[gamma]]
    return q20(f'{lo:.7f}'), q20(f'{hi:.7f}')


def shaper_values():
    """fp_finish_lut.py's Linear shaper, u for each of the 4096 points (floats, before printing)."""
    lo, hi = ENDS['Gamma2.4']
    x = np.linspace(0, 16, SHAPER_N)
    return np.clip((x ** (1 / 2.4) - lo) / (hi - lo), 0, 1)


def shaper_q20():
    """... as the camera's asset holds them: the %.8f text, Q20 (native/import.c imp_fp_shaper)."""
    return [q20(f'{v:.8f}') for v in shaper_values()]


def finish(source, gamma):
    """A plain 0..1 3D cube's text (bytes or str) -> fp_finish_lut.py's file of it for `gamma` (cinemadng key), as text.
    Its TITLE and FPSUP_* lines are not added (they do not reach the tables)."""
    text = source.decode('utf-8-sig') if isinstance(source, bytes) else source
    lines = text.splitlines()
    if not plain_text(lines):
        raise ValueError('not a plain 0..1 3D cube')
    size = next(int(l.split()[1]) for l in lines if l.strip().startswith('LUT_3D_SIZE'))
    rows = [l for l in lines if l and (l[0].isdigit() or l[0] == '-')]
    if len(rows) != size ** 3:
        raise ValueError('3D rows')
    if gamma == 'linear':
        head = ['LUT_1D_SIZE 4096', 'LUT_1D_INPUT_RANGE 0 16', f'LUT_3D_SIZE {size}', 'LUT_3D_INPUT_RANGE 0 1', '']
        shaper = ''.join(f'{v:.8f} {v:.8f} {v:.8f}\n' for v in shaper_values())
    else:
        lo, hi = ENDS[NODE[gamma]]
        head = [f'LUT_3D_SIZE {size}', f'LUT_3D_INPUT_RANGE {lo:.7f} {hi:.7f}', '']
        shaper = ''
    return '\n'.join(head) + '\n' + shaper + '\n'.join(rows) + '\n'


def plain_text(lines):
    """fp_finish_lut.py's test, over the whole file: no LUT_1D_SIZE, every LUT_3D_INPUT_RANGE 0 1 -- and here also
    DOMAIN_MIN 0 0 0 / DOMAIN_MAX 1 1 1 if given, a 3D size, no 1D range (the camera's rule, imp_asset)."""
    three = False
    for l in lines:
        w = l.split()
        if not w:
            continue
        if w[0] in ('LUT_1D_SIZE', 'LUT_1D_INPUT_RANGE'):
            return False
        if w[0] == 'LUT_3D_SIZE':
            three = True
        if w[0] in ('LUT_3D_INPUT_RANGE', 'DOMAIN_MIN', 'DOMAIN_MAX'):
            want = [0, Q20] if w[0] == 'LUT_3D_INPUT_RANGE' else [Q20 if w[0] == 'DOMAIN_MAX' else 0] * 3
            try:
                if [q20(v) for v in w[1:1 + len(want)]] != want or len(w) < 1 + len(want):
                    return False
            except (ValueError, ZeroDivisionError):
                return False
    return three


def head_word(source):
    """native/import.c imp_author's RNG_KNOWN / PLAIN / A_* bits from the file's first 4095 bytes (a UTF-8 BOM
    first): what LUT.BIN's record holds for the file (library.binary)."""
    head = source[:4095]
    if head[:3] == b'\xef\xbb\xbf':
        head = head[3:]
    lines = head.decode('latin-1').split('\n')
    word, three, flat = KNOWN, False, True
    for raw in lines:
        l = raw.rstrip('\r')
        s = l.lstrip(' \t')
        if s.startswith('LUT_3D_SIZE'):
            three = True
        elif s.startswith('LUT_1D_SIZE') or s.startswith('LUT_1D_INPUT_RANGE'):
            flat = False
        elif s.startswith(('LUT_3D_INPUT_RANGE', 'DOMAIN_MIN', 'DOMAIN_MAX')):
            key = next(k for k in ('LUT_3D_INPUT_RANGE', 'DOMAIN_MIN', 'DOMAIN_MAX') if s.startswith(k))
            want = [0, Q20] if key == 'LUT_3D_INPUT_RANGE' else [Q20 if key == 'DOMAIN_MAX' else 0] * 3
            vals = s[len(key):].split()
            try:
                if len(vals) < len(want) or [q20(v) for v in vals[:len(want)]] != want:
                    flat = False
            except (ValueError, ZeroDivisionError):
                flat = False
        if l.startswith('# FPSUP_INPUT_RANGE '):
            v = l[len('# FPSUP_INPUT_RANGE '):]
            v = v.split(' ')[0] if v else v
            if v == 'fp':
                word = (word & ~(A_SET | A_UNIT)) | A_SET
            elif v == 'unit':
                word |= A_SET | A_UNIT
    return word | (PLAIN if three and flat else 0)


def unit(word):
    """native lib_unit: 1 = "0-1" (the user's choice, else the author's, else fp)."""
    return bool(word & U_UNIT) if word & U_SET else bool(word & A_UNIT) if word & A_SET else False


def applies(word, color):
    """native lib_range_applies: a plain 0..1 3D file (KNOWN and PLAIN), any colour space (0.1.9test: Blackmagic
    Design too)."""
    return (word & (KNOWN | PLAIN)) == (KNOWN | PLAIN) and 0 <= color < 8


def fp(word, color, gamma_set=True):
    """native lib_fp: the cube is read with the fp range (and its .JFT is the _fp one)."""
    return applies(word, color) and not unit(word) and gamma_set
