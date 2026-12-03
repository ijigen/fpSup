"""What DaVinci Resolve 21.0.4 does with an fp CinemaDNG disguised as a Blackmagic Pocket Cinema Camera 6K
(UniqueCameraModel 'Blackmagic Pocket Cinema Camera 6K', ProfileName ending 'Color Science Gen 4'), decoded
Blackmagic Design / Blackmagic Design Film (2026-12-04; projects/lut-sup/validation/20261204-p6k-gen4, notes/BMD_DNG_DISGUISE.md).

    v (white-balanced sensor value, black 0, white 1 -- what DaVinci divides by AsShotNeutral)
      -> x = v * gain, gain = 2^be_eff(BE, AB) / AB   exposure: ISO (x AnalogBalance) snapped to the Pocket 6K table
      -> M(CCT) @ x                              the Gen 4 matrix, CCT from AsShotNeutral + the DNG ColorMatrix
      -> film(x, c)                              Pocket 6K Film Gen 4, the curve of the GAIN: c = round(3 (log2 gain - (k-1)))
                                                 (third stops from ISO 100; below 100 not clamped)

Measured / derived:
- be_eff, the ISO table, k: DaVinci's camera table (0x102623818 / 0x1026234f0, run under unicorn); the gain
  2^(be_eff - BE) measured on synthetic DNGs (x1.08095 at BE 3, x4.3239 at BE 5).
- gen4_matrix: 0x102622290(14, 4, ., CCT) = the two matrices below blended linearly in 1/CCT between 2856 K and
  6500 K, clamped (max difference to DaVinci's function 3e-8 over 2500..6600 K).  Fitted from renders at four white
  balances: <= 1e-4.
- cct: the DNG SDK's NeutralToXY + Robertson temperature; equals DaVinci's only with ONE ColorMatrix (CM1 = CM2,
  measured 5910.0 / 3630.0 K); with two DaVinci differs by 5..131 K (rule not found) -> the disguise writes one.
- AnalogBalance (three equal values AB): the ISO is multiplied by AB, the gain divided by it; the curve follows the
  gain, not the ISO shown (AB 0.5 / 2.5 / 4 at BE 3: ISO 160 / 800 / 1250, curve 320 each time).  AB = ISO /
  (200 * 2^(BE - k)) gives gain = 2^BE exactly (the fp's own) with DaVinci showing that ISO.
- film: per-ISO fits to renders of neutral ramps (y = A ln(x + B) + C above x_toe, a line from the black Y0 below);
  ISO 100..1600: max |error| 0.04 (100) .. 0.8 (1600) /255; c = -1..-6 (ISO 79..25, AB renders) <= 0.03/255.  Above 1600 DaVinci's dark end is not neutral (not modelled).
"""
import numpy as np

K = 2.445631504058838                         # Pocket 6K's ISO base (DaVinci's table; P4K 1.987451195716858)
ISOS = [100, 125, 160, 200, 250, 320, 400, 500, 640, 800, 1000, 1250, 1600, 2000, 2500, 3200, 4000, 5000, 6400,
        8000, 10000, 12800, 16000, 20000, 25600]
MAT_A = np.array([0.70330810546875, 0.365509033203125, -0.068817138671875, -0.19793701171875, 0.9979248046875,
                  0.20001220703125, 0.00103759765625, -0.40704345703125, 1.406005859375]).reshape(3, 3)   # <= 2856 K
MAT_D = np.array([0.986663818359375, 0.126220703125, -0.112884521484375, -0.083282470703125, 1.06683349609375,
                  0.016448974609375, 0.040924072265625, -0.15673828125, 1.115814208984375]).reshape(3, 3)  # >= 6500 K
T_A, T_D = 2856.0, 6500.0
Y0 = 0.072917                                 # Film output at x = 0 (all ISOs <= 1600)
# per table ISO: A, B, C, x_toe (validation/20261204-p6k-gen4/fitcurve; ISO 100..1600 only)
FILM = {100: (0.191388, 0.04406, 0.669407, 0.005364), 125: (0.184868, 0.041012, 0.662187, 0.004996),
        160: (0.17857, 0.038113, 0.655039, 0.004998), 200: (0.172489, 0.035359, 0.647969, 0.005285),
        250: (0.166612, 0.03274, 0.640985, 0.005081), 320: (0.160937, 0.030258, 0.634091, 0.0046),
        400: (0.155455, 0.027903, 0.627292, 0.004659), 500: (0.150159, 0.025677, 0.620591, 0.00461),
        640: (0.145042, 0.023567, 0.613996, 0.004582), 800: (0.140103, 0.021582, 0.607505, 0.004267),
        1000: (0.135328, 0.019701, 0.601129, 0.004335), 1250: (0.130719, 0.017938, 0.594862, 0.004167),
        1600: (0.126267, 0.016279, 0.588712, 0.00392)}
# the same curves by third-stop index c from ISO 100 (c = 0 .. 12 above), and c = -1 .. -6 (ISO 79.4 .. 25)
FILM_C = {i: FILM[iso] for i, iso in enumerate(ISOS[:13])}
FILM_C.update({-1: (0.198137, 0.047257, 0.676696, 0.004993), -2: (0.205124, 0.050611, 0.684043, 0.004992),
               -3: (0.212357, 0.054126, 0.691444, 0.004825), -4: (0.219847, 0.057807, 0.698887, 0.004995),
               -5: (0.227598, 0.061659, 0.706363, 0.005), -6: (0.235621, 0.065687, 0.713862, 0.004999)})


def iso_index(be, ab0=1.0):
    """DaVinci 0x1026234f0: round(200 * 2^(BE - k) * AB0) -> the nearest table ISO (ties to the lower)."""
    iso = int(np.float32(200.0) * np.float32(2.0) ** np.float32(np.float32(be) - np.float32(K)) * np.float32(ab0) + 0.5)
    j = int(np.searchsorted(ISOS, iso))
    if j == 0: return 0
    if j == len(ISOS): return len(ISOS) - 1
    return j if ISOS[j] - iso < iso - ISOS[j - 1] else j - 1


def be_eff(be, ab0=1.0):
    """The exposure DaVinci uses: the table ISO's BaselineExposure, k - 1 + i/3."""
    return K - 1 + iso_index(be, ab0) / 3


def be_for_iso(iso):
    """The BaselineExposure that lands exactly on a table ISO (no rounding gain)."""
    return K - 1 + ISOS.index(iso) / 3


def gain(be, ab=1.0):
    """DaVinci's linear gain on the white-balanced sensor value: 2^be_eff / AB."""
    return 2.0 ** be_eff(be, ab) / ab


def curve_index(g):
    """The Film curve DaVinci uses for gain g: third stops from ISO 100 (k - 1), not clamped below."""
    return int(np.floor(3 * (np.log2(g) - (K - 1)) + 0.5))


def ab_for_iso(be, iso):
    """AnalogBalance (all three) that makes DaVinci show table ISO `iso` and keeps the gain at 2^BE exactly: the
    product lands on the exact third stop 100 * 2^(i/3) (1269.9 for 1250 -> rounds and snaps to 1250), so
    gain = 2^(k - 1 + i/3) / AB = 2^BE."""
    i = ISOS.index(iso)
    return 100.0 * 2.0 ** (i / 3) / (200.0 * 2.0 ** (be - K))


def gen4_matrix(cct):
    t = 1.0 / float(cct)
    w = np.clip((t - 1 / T_A) / (1 / T_D - 1 / T_A), 0.0, 1.0)
    return w * MAT_D + (1 - w) * MAT_A


def film(x, iso=None, c=None):
    a, b, c, xt = FILM[iso] if c is None else FILM_C[c]
    x = np.asarray(x, float)
    yt = a * np.log(xt + b) + c
    return np.where(x < xt, Y0 + (yt - Y0) * x / xt, a * np.log(np.maximum(x, xt) + b) + c)


def decode(v, be, cct, matrix=True, ab=1.0):
    """DaVinci's Blackmagic Design / Film output for white-balanced values v (..., 3), 0..1 at the sensor white.
    The output is not clipped at 0 (DaVinci's toe line goes on below 0; a 0..1 export clips it)."""
    g = gain(be, ab)
    x = np.clip(np.asarray(v, float), None, 1.0) * g
    if matrix:
        x = x @ gen4_matrix(cct).T
    return film(x, c=curve_index(g))
