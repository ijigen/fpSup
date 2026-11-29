#!/usr/bin/env python3
"""Stage 2: what the QS container changes in the stock Quick Set page QS_CINE
(GUI 159), worked out from the firmware image (Ver.5.02) at build time, plus
the playback model the tests judge it with.  No device I/O.

The QS page is data.  Every id-keyed behaviour is an animation played at
frame time t(ui) = ui * 100 // 3 by an event on the tile's variable
MV_QSMENU_QSn (Icon01 label, Icon02 value) or on QS_QSMode (the focused tile's
id, written by the tile's focusEvent): the dial's FR/FL/BR/BL key clips, the
AEL button's key clip, the footer.  In stock every one of those stops at UI 48:

  * the tiles' Icon01/Icon02 events have range-upperlimit 48.0;
  * DialKeyEvent's controlValue is -1..48;
  * every interval (Icon01_CINE, Icon02, FR, FL, BR, BL, Btn, Footer) ends at
    1600 = t(48).

So a tile holding UI 49+ is never applied: its frame stays where the PREVIOUS
tile left it.  That is the 2026-10-29 live bug (validation/2026-10-29-live
LOG.md D): focus FORMAT -> our tile -> dial changed FORMAT (its keyEvent 19
stayed enabled); RES -> our tile -> dial changed the resolution; our tiles
drew nothing; and the headphone keyEvent, which the key clips leave ON from
1600 on (no closing key), was never reached either (hp_blocks 0).

Our id space on this page (fixed, so the edits do not depend on N):
  UI 49..64  functions (internal 54..69, stage 1)
  UI 65..71  sub-item tiles of the open function (internal 70..76)
  UI 72      a blank tile (internal 77)

The edits (all through the C05E6400 record layer, qsct.c; stock coordinates):
  R1 every tile: Icon01 and Icon02 event range upper 48 -> 72
  R2 every id interval above ends at t(72)
  R3 DialKeyEvent controlValue max 48 -> 72
  K1 FR/FL/BR/BL/AEL key clips: at t(49) every stock keyEvent is OFF (the
     headphone's closing key) and a new keyEvent of ours is ON (49..72); the
     new keyEvent's one action is controlAppVariable(QSC_Key <- code):
     1 = +1, 2 = -1 (each object's stock direction), 5 = AEL
  K2 the other props of those groups and of Icon02 / Footer take, from t(49),
     the value they have at the neutral stock frame D (an id no CINE function
     uses, where nothing is enabled or visible)
  I1 every tile: Icon01 at t(49+i) = function i's borrowed look (runtime
     relocation); at 65..72 width 0 (no icon)
  I2 every tile: a new clip hides Icon02 (all stock value images) from t(49)
  T1 every tile: two drawText objects, label (QSC_Lk) and value (QSC_Vk),
     bound to private string variables the container posts; their colour
     follows the tile's 'Color' group (grey); a QSC_Gk event plays the tile's
     grey frame (the stock ActDeact form)
  T2 one object of ours: QS_QSMode in 49..72 -> 'Dial' ON (DialKeyEvent)
  H  the allocation header 0x10002: object/component counts, and budget for
     every added pair / prop / key (the arena is sized from these sums)

0.0.7test (Bei 2026-11-25: our functions are added the way stock adds one -- new ids inside the 8 tiles):
  removed  I2 (the Icon02 hide clip: a container hidden), fix 1's Icon02 re-trigger, T1's grey event on a text object
           (ungated: on stock slots it played the tile's grey white -- the white K, SS3659), M, the Option frame 14
  changed  T1's texts and lock images are value objects under Icon02 (colours in the tile Color group, as stock's);
           our grey is an ActDeact-form event in QSMENU gated by our type prop (on at our ids only)
  added    per tile a value group of Icon02 (the stock per-function form) hiding the 19 shared value objects, played by
           an Icon02 event on MV_QSMENU_QSk in 49..72; a re-enable marker in QSMENU (type on at the stock ids) that
           writes QSC_Key 8 + k - 1 (the camera answer to "does a re-enabled event fire"); the retry object (QSC_Rt ->
           QSC_Key 7); QS_AELbtn <- 1 in our holder (dial_on) on our ids
  kept     R1 R2 R3 K1 K1' K2 I1 T2 F, the go object, the dial guide

0.0.8test step 3 (Bei 2026-11-26: inside a tile no object of ours but ONE shared small-line member; nothing stock hidden):
  added    per tile the member 'String' (Icon02's child: drawText 1 the small line, 2 a text title), a pair hiding it in every
           stock value group (40: not the two RES groups uishare's QS recipe serves) and in the id group at stock ids; our
           value group (the stock per-function form: every shared value object, Digits shown with its text keyed to our
           buffers, our member shown, QSMENU 118 / 119 / 150 off) played by a QSMENU event on QSC_F<k>, type-gated to our ids
  removed  T1 (4 texts + 2 lock images per tile), 0.0.7test's value group (hiding the shared objects), the markers

Every new record is copied from a QS_CINE record (fp-native-ui §8b: donors
from the same page)."""
import os
import pathlib
import struct
import sys
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / 'fpSup' / 'lossless' / 'menu'), str(ROOT / 'research/ui/tools/nbu_probe'),
                str(ROOT / 'fpSup' / 'uishare')]
import editor_data as E               # noqa: E402
import build_menu_candidate as BM     # noqa: E402
import nbu_format as NF               # noqa: E402

PAGE = 'QS_CINE'
UI_FN0, UI_SUB0, UI_BLANK = 49, 65, 72
UI_MAIN = UI_SUB0                # v0.2.1: the sub-QS's own function on tile 1 (any function)
UI_ITEM0 = UI_SUB0 + 1           # its sub-items 66..71
N_FN, N_SUB = 16, 6
UI_LAST = UI_BLANK
INT_SUB0, INT_BLANK = 70, 77
D_FRAME = 30                     # neutral: no CINE function uses UI 30 (Y2_3_CINE.cvm)
VALUE_GROUP = 'NoDisp'           # 0.0.7test: our value group's name (a stock pool string no Icon02 group uses)
OBJ_BASE = 30000                 # our object ids (stock max 11686)
CODE_UP, CODE_DOWN, CODE_AEL, CODE_MENU = 1, 2, 5, 6
CODE_REAR = 2            # v0.2.2: the rear dial's codes are the front's + 2 (BL 3 = +1, BR 4 = -1)
# 0.0.7test: QSCT_MENU_BACK (v0.2.1's MENU switch M) is gone; MENU is the stock one everywhere (live run 3 default).
MENU_BACK = False
T_OBJECT, T_COMP, T_DRAW, T_EVENT, T_ACTION, T_CLIP, T_GROUP, T_CTRL = (
    0x10003, 0x10004, 0x10005, 0x10006, 0x10009, 0x1000A, 0x1000B, 0x1000E)
OWNER = {T_COMP: 20, T_DRAW: 20, T_EVENT: 24, T_ACTION: 20, T_CLIP: 20, T_CTRL: 20, T_GROUP: 24, 0x10007: 20,
         0x10008: 20}
LOCAL = {T_COMP: 24, T_DRAW: 24, T_EVENT: 28, T_CLIP: 24, T_CTRL: 24, 0x10007: 24, 0x10008: 24}
WIDTH = {0: 4, 1: 4, 2: 4, 3: 4, 4: 16, 5: 16, 6: 8, 7: 12, 8: 16, 9: 4, 10: 4, 11: 5, 12: 4, 13: 4, 14: 4}
# the footer option strip (v0.2.1): 15 slot positions on a 64 px grid, a slot 128 px wide, so n <= 7
# options are centred whatever n's parity (slot of option j = 8 - n + 2j); box child 15 = no box
N_SLOT, SLOT_GRID, SLOT_W, FOOT_H, BOX_NONE = 15, 64.0, 128.0, 74.0, 15
# 0.0.17test (Bei: option B2): the strip lives in the stock footer's ten slots (footer_strip); the QSC_<role><j>
# variables keep their 15 names, j now the stock slot (0..9; 10..14 are never posted).  QSC_FB: the cursor's frame
# (0 = a stock id: the stock cursor size; 1..31 = its centre at 32 FB px; FB_NONE = no box); QSC_FW: the pitch frame
# (0 = stock, 2..7 = 64 p px slots); QSC_FK: how many slots show (0..QSC_FOOT_SHOWN).
STOCK_SLOTS, PITCHES, QSC_FOOT_SHOWN, FB_STOCK, FB_NONE = 10, (2, 3, 4, 5, 6, 7), 7, 0, 32
GS_SIZE, GS_SHOW, GS_CPOS, GS_CSIZE = 'Width', 'Count', 'Position', 'Size'   # stock pool strings, no group of QSMode
HINT_MORE, HINT_BACK = 1, 14     # QS_FooterGuid1: Footer14_K 'AEL Further Options', ours: Footer03_K 'MENU Back'
# private strings (the container's names; the record fields get their ids at boot)
NAMES = ['QSC_Key'] + [f'QSC_L{k}' for k in range(1, 9)] + [f'QSC_V{k}' for k in range(1, 9)] + \
        [f'QSC_G{k}' for k in range(1, 9)] + [f'QSC_S{k}' for k in range(1, 9)] + \
        [f'QSC_Y{k}' for k in range(1, 9)] + [f'QSC_FL{j}' for j in range(N_SLOT)] + \
        [f'QSC_FS{j}' for j in range(N_SLOT)] + [f'QSC_FY{j}' for j in range(N_SLOT)] + \
        [f'QSC_F{r}{j}' for r in 'GCNMPQR' for j in range(N_SLOT)] + ['QSC_FB', 'QSC_Arw'] + \
        [f'QSC_LW{k}' for k in range(1, 9)] + [f'QSC_SW{k}' for k in range(1, 9)] + ['QSC_Go'] + ['QSC_DH', 'QSC_DHB'] + ['QSC_Rt', 'QSC_Mk'] + \
        [f'QSC_F{k}' for k in range(1, 9)] + ['QSC_FW', 'QSC_FK'] + \
        [f'QSC_{r}{ui}' for r in 'WKB' for ui in range(49, 73)] + ['QSC_PV']
S_KEY, S_L, S_V, S_G, S_S, S_Y = 0, 1, 9, 17, 25, 33
S_FL, S_FS, S_FY = 41, 41 + N_SLOT, 41 + 2 * N_SLOT
S_FG, S_FC, S_FN, S_FM = (41 + r * N_SLOT for r in range(3, 7))   # v0.2.2 roles
S_FP, S_FQ, S_FR = (41 + r * N_SLOT for r in range(7, 10))        # v0.2.3: centred labels (no second line)
S_FB, S_ARW = 41 + 10 * N_SLOT, 42 + 10 * N_SLOT
TEXT_ROLES = {'L': S_L, 'V': S_V, 'S': S_S, 'Y': S_Y}
S_LW = S_ARW + 1  # native QS LOCK image width: 0 hidden / 150 shown; append, preserve older variable ids
S_SW = S_LW + 8   # same asset in the small line: 0 hidden / 120 shown
S_GO = S_SW + 8   # v0.3.7 (API 7): QSC_Go, the go counter; its change event sends the go request
S_DH, S_DHB = S_GO + 1, S_GO + 2   # v0.3.8 (API 8): the dial guide's text (a BIN text or blank), its box (1 = shown)
# 0.0.7test: QSC_Rt -- name: the retry request.  purpose: a text held back (the GUI's text arena full) is posted again
# when the GUI runs a page event of ours on this int (our object's change event writes QSC_Key <- CODE_RETRY from the page,
# and a page write is what calls qc_key; our own C0593F30 post never does: README "子 QS", camera).  basis: page events on
# ints we post fire (QSC_Arw / QSC_G / QSC_Go, camera) and a page controlAppVariable of QSC_Key reaches qc_key (every dial
# and AEL since v0.2.0, camera).  The arena being free at that moment is inferred, not measured.
# QSC_Mk -- name: the re-enable marker's variable (never posted).  purpose: our marker event in each tile's QSMENU is
# type-gated like the stock value events (on at every stock id, off on ours); whether it fires when a stock id comes back
# after the sub-QS is the open question it answers on the camera (qsct.c mk_seen).  basis: no recorded basis -- a probe.
S_RT, S_MK = S_DHB + 1, S_DHB + 2
CODE_RETRY, CODE_MARK0 = 7, 8      # qsct.c: QSC_Key codes from our page objects (the retry; 8.. = 0.0.7test's markers, gone)
# 0.0.8test step 3: QSC_F<k> (int) -- tile k's frame: our value group (one per tile, the stock per-function form) is played
# by our QSMENU event on it; frame 1 / 2 shows the text buffers of selection 0 / 1 (qsct.c S_FRM, P_TXT).
S_FRM = S_MK + 1
S_FW, S_FK = S_FRM + 8, S_FRM + 9   # 0.0.17test: the strip's pitch / shown-count frames (ints)
# 0.0.19test (H1, FOOTER_STOCK_SURVEY.md §5; GUI_ENGINE_RULES R23-R26 camera-measured): the strip's frames are per id --
# QSC_W<ui> (pitch frame 2..7), QSC_K<ui> (shown count 0..7), QSC_B<ui> (box frame 1..32) for ui = 49..72 -- posted by the
# container when the focus enters that id and set to -1 (FRAME_RESET) when it leaves it or QS is left on it (the stock
# FPS holder's QS_EXCL21 <- -1 form), so every entry is a change (R23) and its event plays after the Footer replay (R24).
# QSC_FW / QSC_FK (0.0.17/18) stay registered, unposted (variable ids unchanged).
N_IDS = 72 - 49 + 1
S_IDW = S_FK + 1                       # QSC_W49..72, then QSC_K49..72, then QSC_B49..72
S_IDK, S_IDB = S_IDW + N_IDS, S_IDW + 2 * N_IDS
FRAME_RESET = 0xFFFFFFFF
W_OFF, B_OFF = 8, 33                   # the 'OFF' intervals of Width / Size: the stock geometry (played on stock ids)
INT_NAMES = {S_KEY, S_FB, S_ARW, S_GO, S_DHB, S_RT, S_MK} | set(range(S_G, S_G + 8)) | set(range(S_LW, S_SW + 8)) | \
    set(range(S_FRM, S_FRM + 8)) | {S_FW, S_FK} | set(range(S_IDW, S_IDW + 3 * N_IDS))
# qsprobe P9 (TEST ONLY; projects/qs-container/notes/GUI_ENGINE_RULES.md "P9"): QSC_PV (int, registered 0, never posted).
# Events on our tile members (the String each Icon02 id group hides at stock ids and shows at ours), each writing
# QSC_Key <- code (AEL's controlAppVariable form, as probe1/2; qsct.c logs codes 27..29 in the ring):
#   E27 tile 7, type 0x01 (on-visible only)   E28 tile 7, type 0x02 (value-change only: QSC_PV never changes -> never)
#   E29 tile 1, type 0x01 (on-visible only: the control that fires at a page build with tile 1 ours)
S_PV = S_IDW + 3 * N_IDS
INT_NAMES = INT_NAMES | {S_PV}
PROBE_EVENTS = {7: ((27, 0x01), (28, 0x02)), 1: ((29, 0x01),)}    # tile k -> ((code, type), ...)
# E26: the same on-visible event on the retry object (under Root, visible from the build, no group shows it) -- the
# baseline "on-visible fires at a page build" (E29's member is hidden by its objectBase and shown by the id group then)
PROBE_ROOT = (26, 0x01)
# patch kinds (qsct.c P_*); P_GO: the go request text's private id (a buffer in the BIN, not a name)
P_STR, P_LOOK, P_GO, P_TXT = 1, 2, 3, 4   # P_TXT (0.0.8test): arg k*8 + role*2 + sel, a tile text buffer
# v0.3.7 (API 7, QSC_F_GO): AEL on a function's tile opens a stock page through the stock state machine.
# The request text is a private string the container fills only for a go (empty otherwise: the change
# event also fires whenever the QS page is built, and an empty request asks for nothing -- loader v4's
# T_GO rule, camera 2026-10-25).  The transition from QS_CINE comes in a private state machine (an FT4S
# file installed with fpsup-ui at entry): the stock machines have none to Y5_ReadQR from QS_CINE.
GO_TEXT_BYTES = 32                # qsct.c GO_TEXT
GO_MACHINE = 'TransQscGo'
GO_PACK_PAGE = 'QSC_GoPack'      # the pack's one page: never shown (fpsup-ui packs always carry a page)
GO_TARGETS = {1: 'Y5_ReadQR'}    # qsc.h QSC_GO_READQR: SIGMA's "Load from QR Code" page
# v0.3.8 (API 8, QSC_F_DIAL_HINT): the dial guide, written the way the stock footer guide strings are (English.nloc:
# 0759 "<!font_G_dial_front,CENTER>Front Dial", 0760 "<!font_G_dial_rear,CENTER>Rear Dial", 0738..0743
# "<!font_G_plusminus,CENTER>5%" ..., Footer42 "...Ch.2<!44sp,CENTER><!font_G_bt_AEL_K187,CENTER>Further Options").
# Two texts (the rear dial's step: +-10 for API 4 tables, +-1 for API 3 / 2), each in a DIAL_TEXT_BYTES slot of the
# BIN right after the go text (the borrowed range: the GUI keeps the pointer).
DIAL_TEXT_BYTES = 128             # qsct.c DH_BYTES
DIAL_IMAGES = ('font_G_dial_front', 'font_G_dial_rear', 'font_G_plusminus', '44sp')


def dial_text(rear_step):
    pm = '<!font_G_plusminus,CENTER>'
    return f'<!font_G_dial_front,CENTER>{pm}1<!44sp,CENTER><!font_G_dial_rear,CENTER>{pm}{rear_step}'


DIAL_TEXTS = (dial_text(10), dial_text(1))   # qsct.c dh 1, 2
# The stock guide 'Option' (8512, under Footer): 1024 x 69 at Footer (0, -69) = screen y 539..608 (the tiles end at
# 531, the strip starts at 608), drawText rect (0, 8, 969, 54), size 54, right-aligned, its BG child a 60 % black
# 1200 x 69 box started 43 px left of the text.  Ours: the same object / drawText / BG form at the band's LEFT end,
# left-aligned from x 55 (the stock right margin, mirrored).  A line's top is its rect y + (h - size) / 2 (README
# live 3: an inline image is drawn from the line top at its own size) -- the dial glyphs are 88 x 76 (opaque rows
# 6..67), taller than the band's 54-px line, so the line sits at band y 1: opaque glyph rows at screen 546..607,
# inside the band.  The box: from the screen's left edge to 43 px past the estimated text end.
DIAL_RECT = (55.0, 1.0, 914.0, 54.0)
DIAL_TEXT_W = 352                 # 88 + 36 + ~20 ("1") + 44 + 88 + 36 + ~40 ("10"): digits ~0.37 em of the plain font
DIAL_BOX_RIGHT = DIAL_RECT[0] + DIAL_TEXT_W + 43.0
LOOK_IMAGE, LOOK_RECT, LOOK_SIZE, LOOK_POS = 0, 1, 2, 3
# op kinds (qsct.c Q_*)
Q_SET, Q_ADD, Q_INS, Q_APP = 1, 2, 3, 4
# a tile is 256 x 223: title / icon row, the big value, the small second line (stock FORMAT tile:
# title centre y 62, value 127, "12bit" 169 -- screenshots 2026-10-29 024040)
TEXT_RECT = {'L': (0.0, 38.0, 256.0, 48.0), 'V': (0.0, 96.0, 256.0, 62.0),
             'S': (24.0, 150.0, 208.0, 40.0), 'Y': (24.0, 150.0, 208.0, 40.0)}   # v0.2.2: clear of the arrows
TEXT_SIZE = {'L': 40, 'V': 54, 'S': 30, 'Y': 30}
# colour of the small lines: the tile's white/grey Color clip scaled (RGB) -- grey, and "approximate" yellow
TEXT_TINT = {'L': None, 'V': None, 'S': (0.62, 0.62, 0.62), 'Y': (0.94, 0.71, 0.30)}
TILE_SIZE = (256.0, 223.0)
# 0.0.8test step 3 (Bei 2026-11-26, notes/QS_TILE_DRAWING.md §4c option (b) for the small line only): per tile ONE object of
# ours, a member of the shared value set like TC / HeadphoneVol: SMALL_NAME under Icon02, drawText 1 = the small line
# (font_S glyph images, grey), drawText 2 = a text title (API 4 QSC_F_TITLE / sub-items / a lock image), hidden by every
# stock value group (a pair is-visible 0 in each), shown only by ours.  The big value: the stock shared drawImageLayout
# BIG_OBJECT (13 glyph slots), its text keyed by our group.
SMALL_NAME = 'String'               # a stock pool string (0.0.7test's text objects had it)
BIG_OBJECT = 'Digits'
BIG_X = 0x421C0000                  # 39.0: the x every stock group showing Digits sets
R_L, R_V, R_S, R_Y = 0, 1, 2, 3    # qsct.c roles (txt[k][role][sel])
# 0.0.9test (Bei 2026-11-26 after SS3670, QS_TILE_DRAWING.md §7): the member's three drawTexts -- 1 the small line (the
# plain font, grey: 0.0.7test's tint, camera-seen), 2 a text title, 3 the big value (inline font_menu_LB glyph markup,
# the 0.0.4..0.0.7 look; Digits' drawImageLayout has no letters / ×: its glyph list in seg0 0xC2E06508..).  Digits hidden.
MEMBER_TEXTS = ((1, 'S'), (2, 'L'), (3, 'V'), (4, 'Y'))
# 0.0.10test (Bei after SS3671/72): the Color group clip times 0.62 did not grey the drawText (camera: white) -> the two
# small drawTexts carry their own colour field (the drawText 'color', the footer's form, camera-seen): 1 grey (0.0.7test's
# 0.62 of white), 4 yellow (0.0.7test's approximate tint of white) -- the yellow is Sensor Lab's warning (QSC_T_APPROX:
# a short recipe, MB/s over 75 % of the card); no Color clip props for them.  The title / value keep the tile Color clip.
SMALL_RGBA = {'S': 0x9E9E9EFF, 'Y': 0xF0B54CFF}
# 0.0.11test: the member's local ids -- components and clips share ONE numbering (stock: no object has a clip id equal to a
# component / event local, 955 objects of QS_CINE; fp-native-ui §8b).  0.0.9test's colour clip 3 sat on drawText 3 (the
# small line stayed white, SS3672), 0.0.10test's group clip 4 on drawText 4 (no texts, no member: SS3673).  objectBase 0,
# drawTexts 1..4, then the clips.
CLIP_COLOR, CLIP_OURS, CLIP_STOCK0 = 5, 6, 7
FRAMES = (1, 2)                     # QSC_F<k> = 1 + sel
TITLE_LOCK_IMAGE = 'menu_lock_qs'
TITLE_LOCK_RECT = (53.0, 42.0, 150.0, 74.0)  # exact native image bounds centred in a 256 px tile
SMALL_LOCK_RECT = (68.0, 147.0, 120.0, 59.2)  # 0.8 scale; opaque y 158.2..186.2 within the small row
FOOT_ROLES = ('FL', 'FS', 'FY', 'FG', 'FC', 'FN', 'FM', 'FP', 'FQ', 'FR')   # qsct.c N_FROLE order
# v0.2.3 (live run 4): an option without a second line (FPS, RES) sat in the top 42 px of the 74 px box like a
# two-line one, and the mark under it looked like a second line.  FP / FQ / FR: the same white / grey / yellow
# label centred in the box (the stock K spinner's height); the mark: a thin dotted line low in the box.
FOOT_RECT = {'FL': (0.0, 2.0, SLOT_W, 42.0), 'FS': (0.0, 42.0, SLOT_W, 30.0), 'FY': (0.0, 42.0, SLOT_W, 30.0),
             'FG': (0.0, 2.0, SLOT_W, 42.0), 'FC': (0.0, 2.0, SLOT_W, 42.0), 'FN': (0.0, 42.0, SLOT_W, 30.0),
             'FM': (0.0, 56.0, SLOT_W, 12.0),
             'FP': (0.0, 16.0, SLOT_W, 42.0), 'FQ': (0.0, 16.0, SLOT_W, 42.0), 'FR': (0.0, 16.0, SLOT_W, 42.0)}
FOOT_SIZE = {'FL': 34, 'FS': 24, 'FY': 24, 'FG': 34, 'FC': 34, 'FN': 24, 'FM': 12, 'FP': 34, 'FQ': 34, 'FR': 34}
# preview/dcres.html: grey #55595e, custom #ffd66b, the reason #8a6f3a, the mark in the focus colour #45b8e3
FOOT_COLOR = {'FL': 0xFFFFFFFF, 'FS': 0x9AA3ABFF, 'FY': 0xF0B44CFF, 'FG': 0x55595EFF, 'FC': 0xFFD66BFF,
              'FN': 0x8A6F3AFF, 'FM': 0x45B8E3FF, 'FP': 0xFFFFFFFF, 'FQ': 0x55595EFF, 'FR': 0xFFD66BFF}
MARK_TEXT = '. . . . . . . .'                  # v0.2.3: 12 px (was 16 px, six dots)
BOX_W = 120.0

check = E.check
DataError = E.DataError


def t_of(ui):
    return ui * 100 // 3


def be(d, o):
    return struct.unpack_from('>I', d, o)[0]


def f32(v):
    return struct.unpack('>I', struct.pack('>f', v))[0]


def unf32(w):
    return struct.unpack('>f', struct.pack('>I', w))[0]


_SCH = {}


def schemas():
    if not _SCH:
        _SCH.update(BM.load_property_schemas((ROOT / 'out/seg0_c0000000.bin').read_bytes()))
    return _SCH


def fields(rec):
    """{name: (offset, width, kind)} of a component/event/action record."""
    tag = be(rec, 0)
    comp = E.pool_str(be(rec, 8))
    cur = BM.MASK_OFFSETS[tag]
    out, mask = {}, 0
    for i, p in enumerate(schemas()[comp]):
        if i % 32 == 0:
            mask = be(rec, cur)
            out['_mask%d' % (i // 32)] = (cur, 4, None)
            cur += 4
        if (mask >> (i % 32)) & 1:
            out[p['name']] = (cur, WIDTH[p['kind']], p['kind'])
            cur += WIDTH[p['kind']]
    check(cur == len(rec), f'{comp}: fields end at {cur}, record is {len(rec)}')
    return comp, out


def encode(donor, values, drop=(), add=()):
    """A record like `donor` (same header words, same fields) with field
    values replaced (bytes, the field's width), `drop` fields removed and `add`
    (name -> bytes) fields added in schema order."""
    tag = be(donor, 0)
    comp, f = fields(donor)
    names = [p['name'] for p in schemas()[comp]]
    have = {n: donor[o:o + w] for n, (o, w, _k) in f.items() if not n.startswith('_')}
    for n in drop:
        have.pop(n)
    have.update(dict(add))
    have.update(values)
    body, mask, words = bytearray(), 0, []
    for i, n in enumerate(names):
        if i % 32 == 0 and i:
            words.append((mask, bytes(body)))
            body, mask = bytearray(), 0
        if n in have:
            k = schemas()[comp][i]['kind']
            check(len(have[n]) == WIDTH[k], f'{comp}.{n}: {len(have[n])} bytes, width {WIDTH[k]}')
            mask |= 1 << (i % 32)
            body += have[n]
    words.append((mask, bytes(body)))
    out = bytearray(donor[:BM.MASK_OFFSETS[tag]])
    for mask, b in words:
        out += struct.pack('>I', mask) + b
    struct.pack_into('>I', out, 4, len(out))
    return bytes(out)


def str5(off, flag=0):
    return struct.pack('>IB', off, flag)


class Page:
    """The stock QS_CINE records, indexed."""

    def __init__(self, data=None, name=PAGE):
        if data is None:
            self.addr, self.entry, data = E.page_bytes(name)
        self.data = bytes(data)
        self.recs = E.records(self.data)
        self.at = {o: (t, s) for o, t, s in self.recs}
        self.objs = {}
        self.obj_rec = {}
        for o, t, s in self.recs:
            if t == T_OBJECT:
                self.objs[be(self.data, o + 20)] = (E.pool_str(be(self.data, o + 28)), be(self.data, o + 24))
                self.obj_rec[be(self.data, o + 20)] = o
        self.clips, self.groups, self.by_owner = {}, [], {}
        for o, t, s in self.recs:
            if t in OWNER:
                self.by_owner.setdefault(be(self.data, o + OWNER[t]), []).append(o)
            if t == T_CLIP:
                self.clips[(be(self.data, o + 20), be(self.data, o + 24))] = o
            elif t == T_GROUP:
                self.groups.append(o)

    def rec(self, o):
        return self.data[o:o + self.at[o][1]]

    def comp(self, o):
        return E.pool_str(be(self.data, o + 8))

    def group(self, o):
        t, s = self.at[o]
        d = NF.decode_image_array(NF.Record(t, o, self.data[o + 8:o + s]), pool())
        n_a, n_b = be(self.data, o + 8), be(self.data, o + 12)
        cur = o + 28 + 21 * n_a
        for _ in range(n_b):
            cur += 9 + (4 if self.data[cur + 8] else 0)
        d['pairs_at'] = cur                      # first pair
        d['pairs_end'] = cur + 8 * len(d['pairs'])
        d['n_c_at'] = o + 16
        check(d['pairs_end'] + 8 == o + s, f'group at +0x{o:X}: tail not where expected')
        d['at'] = o
        return d

    def groups_of(self, owner, name=None):
        out = [self.group(o) for o in self.groups if be(self.data, o + 24) == owner]
        return [g for g in out if name is None or g['group'] == name]

    def clip(self, owner, cid):
        return E.Clip(self.data, self.clips[(owner, cid)])

    def children(self, parent, name):
        hits = [i for i, (n, p) in self.objs.items() if p == parent and n == name]
        check(len(hits) == 1, f'{len(hits)} children {name!r} of {parent}')
        return hits[0]

    def named(self, name, parent=None):
        hits = [i for i, (n, p) in self.objs.items() if n == name and (parent is None or p == parent)]
        check(len(hits) == 1, f'{len(hits)} objects {name!r}')
        return hits[0]

    def records_of(self, owner, comp=None, tag=None):
        return [o for o in self.by_owner.get(owner, []) if (tag is None or self.at[o][0] == tag)
                and (comp is None or (self.at[o][0] != T_CLIP and self.comp(o) == comp))]

    def recs_of_comp(self, comp):
        return [o for o, t, s in self.recs if t in (T_ACTION, T_EVENT, T_COMP, T_DRAW, T_CTRL) and self.comp(o) == comp]

    def local_max(self, owner):
        m = -1
        for o in self.by_owner.get(owner, []):
            t = self.at[o][0]
            if t in LOCAL:
                m = max(m, be(self.data, o + LOCAL[t]))
        return m

    def events(self, owner):
        """[(record offset, local id, instance name)] of an object's events."""
        return [(o, be(self.data, o + 28), E.pool_str(be(self.data, o + 20)))
                for o in self.records_of(owner, tag=T_EVENT)]

    def actions_of(self, owner, event_id):
        return [o for o in self.records_of(owner, tag=T_ACTION) if be(self.data, o + 24) == event_id]

    def field(self, o, name):
        _c, f = fields(self.rec(o))
        off, w, _k = f[name]
        return o + off, self.data[o + off:o + off + w]


_POOL = []


def pool():
    if not _POOL:
        img = E.O.image()
        _POOL.append(img[E.POOL - 0xC0000000:E.POOL - 0xC0000000 + E.POOL_LEN])
    return _POOL[0]


def pstr(text):
    return E.pool_offset(text)


# ---------------------------------------------------------------------------
class Edits:
    """Ops on stock records, in each record's own coordinates, and new records
    appended after an anchor record.  A patch is (where, kind, arg): `where` is
    ('stock', record, offset) or ('frag', fragment key, offset)."""

    def __init__(self, page):
        self.page = page
        self.ops = {}                         # record -> [(at, kind, a, frag)]
        self.after = {}                       # record -> [fragment bytes]
        self.patches = {}                     # record -> [(region, at, kind, arg)]
        self.frags = []

    def _o(self, rec):
        check(rec in self.page.at, f'+0x{rec:X} is not a record')
        return self.ops.setdefault(rec, [])

    def set(self, rec, at, value):
        self._o(rec).append((at, Q_SET, value & 0xFFFFFFFF, None))

    def add(self, rec, at, delta):
        self._o(rec).append((at, Q_ADD, delta & 0xFFFFFFFF, None))

    def ins(self, rec, at, data, patches=()):
        self._o(rec).append((at, Q_INS, 0, bytes(data)))
        idx = len(self._o(rec)) - 1
        for off, kind, arg in patches:
            self.patches.setdefault(rec, []).append((('ins', idx), off, kind, arg))

    def patch_stock(self, rec, at, kind, arg):
        self.patches.setdefault(rec, []).append((('stock',), at, kind, arg))

    def append(self, rec, data, patches=()):
        self._o(rec)
        lst = self.after.setdefault(rec, [])
        lst.append(bytes(data))
        for off, kind, arg in patches:
            self.patches.setdefault(rec, []).append((('after', len(lst) - 1), off, kind, arg))

    def build(self, rec):
        """(output bytes with patch fields as they stand, [(out offset, kind, arg)])."""
        stock = self.page.rec(rec)
        ops = sorted(enumerate(self.ops.get(rec, [])), key=lambda x: (x[1][0], 0 if x[1][1] == Q_INS else 1, x[0]))
        out, pos, ins_at = bytearray(), 0, {}
        cur = bytearray(stock)
        # SET/ADD act on the stock bytes; INS splice in at stock offsets
        for _i, (at, kind, a, _f) in ops:
            if kind == Q_SET:
                struct.pack_into('>I', cur, at, a)
            elif kind == Q_ADD:
                struct.pack_into('>I', cur, at, (be(cur, at) + a) & 0xFFFFFFFF)
        grow = 0
        for i, (at, kind, a, frag) in ops:
            if kind != Q_INS:
                continue
            out += cur[pos:at]
            pos = at
            ins_at[i] = len(out)
            out += frag
            grow += len(frag)
        out += cur[pos:]
        struct.pack_into('>I', out, 4, len(stock) + grow)
        after_at = []
        for frag in self.after.get(rec, []):
            after_at.append(len(out))
            out += frag

        def stock_to_out(at):
            return at + sum(len(f) for _i, (a, k, _v, f) in ops if k == Q_INS and a <= at)
        patches = []
        for region, off, kind, arg in self.patches.get(rec, []):
            if region[0] == 'stock':
                o = stock_to_out(off)
            elif region[0] == 'ins':
                o = ins_at[region[1]] + off
            else:
                o = after_at[region[1]] + off
            patches.append((o, kind, arg))
        return bytes(out), sorted(patches)

    def targets(self):
        return sorted(set(self.ops) | set(self.after))


# ---------------------------------------------------------------------------
def prop_value_at(p, t):
    """Playback (editor_data.Prop) incl. a time before the first key (= its value)."""
    if p.keys and t < p.keys[0][2]:
        k = p.keys[0]
        return unf32(k[3]) if p.kind == 1 else k[3]
    return p.value_at(t)


def key_bytes(t, value, flag=0):
    return struct.pack('>HII', flag, t, value)


def keys_after(p, wants):
    """Keys to append to prop `p` so that from t(49) on it holds `wants`:
    [(ui, raw value or None=reloc)], ascending ui.  A key is added only where
    the held value changes (relocated values always)."""
    check(all(k[2] <= t_of(48) for k in p.keys), f'prop {p.name}: a key after t(48)')
    held = p.keys[-1][3] if p.keys else None
    out = []
    for ui, v, reloc in wants:
        if reloc is not None or v != held:
            out.append((ui, v if v is not None else 0, reloc))
            held = v if reloc is None else None
    return out


def raw_at(p, t):
    """The raw word a prop holds at t (float props: interpolated, re-encoded)."""
    v = prop_value_at(p, t)
    return f32(v) if p.kind == 1 else v


RECIPE = ROOT / 'fpSup' / 'uishare' / 'ui' / 'qs_recipe.json'


def shared_recipe_records(page):
    """The QS_CINE records uishare's QS recipe (res-custom's record layer) edits,
    as page offsets: the container leaves them alone."""
    import json
    d = json.loads(RECIPE.read_text())
    return {int(r['address'], 16) - page.addr for r in d['records'] if r['set'] == PAGE}


MUTATIONS = (
    'nostrip', 'stripobject', 'stripnoresize', 'stripnocollapse', 'cursorgrid', 'cursornoon', 'stripimagehidden', 'h1sharedvar', 'h1norestore', 'h1minus1', 'h1nooff', 'noclose', 'norange', 'nodialmax', 'nointerval', 'noourkey', 'nobind',
    'noheader', 'nodialon', 'aelcode', 'nolook', 'footershared', 'footertop', 'fatmark',
    # 0.0.7test (Bei 2026-11-25: ours the way stock adds a function): no value group; the value group leaves one shared
    # object shown; our grey not type-gated (0.0.5's form: it played stock tiles' grey -- the white K); the marker gated
    # like ours; no retry event; no QS_AELbtn write on our ids; our texts outside Icon02
    'greyungated', 'noretry', 'noaelbtn',
    # 0.0.8test step 3: one stock value group without our member's hide; our group without Digits / without showing our
    # member; QSMENU 150 not off; 118 / 119 / 150 not off; our frame event not type-gated
    'stockshows', 'digitsshown', 'nosmallshow', 'no150', 'noformatoff', 'frameungated', 'noidhide', 'smallwhite', 'noidplay', 'clipclash', 'nogreyreplay',
    # v0.3.7 (API 7 go): no go object; the request is a variable name; the event watches QSC_Key;
    # the private machine without the transition / with it from live view
    'nogo', 'goreqname', 'gowatchkey', 'gonotrans', 'gotransfrom',
    # v0.3.8 (API 8 dial guide): no guide object; right-aligned (over the stock guide); the stock guide's
    # line (y 8: the glyphs run into the option strip); the box bound to the text; the box always shown
    'nodialhint', 'dialright', 'dialline', 'dialboxbind', 'dialboxalways',
    # qsprobe P9: no probe events; E27 with the change bit too (fires on nothing different, but not on-visible-only);
    # E29 on tile 2 instead of 1; the probe events' local on a clip of the member (R11 collision)
    'noprobe', 'probetype', 'probetile', 'probelocal')


class Design:
    """Everything stage 2 adds, computed once from the stock page.  `mutate`
    (tests only) leaves one edit out (MUTATIONS)."""

    def __init__(self, page=None, mutate=None):
        check(mutate is None or mutate in MUTATIONS, f'unknown mutation {mutate}')
        self.mutate = mutate
        # 0.0.11test: the member's clip ids; 'clipclash' = 0.0.10test's (3, 4, 5: on drawTexts 3 / 4)
        self.clip_ids = (3, 4, 5) if mutate == 'clipclash' else (CLIP_COLOR, CLIP_OURS, CLIP_STOCK0)
        self.page = P = page or Page()
        self.ed = Edits(P)
        self.added = {'objects': 0, 'kinds': {}, 'pairs': [], 'props': [], 'keys': 0, 'groups': []}
        self.tiles = []
        self.notes = {}
        self.root = P.named('Root')
        for k in range(1, 9):
            tile = P.named(f'QS_CINE{k}')
            self.tiles.append(dict(k=k, tile=tile, icon01=P.children(tile, 'Icon01'),
                                   icon02=P.children(tile, 'Icon02')))
        self.dial = P.named('DialKeyEvent')
        self.dirs = {n: P.children(self.dial, n) for n in ('FR', 'FL', 'BR', 'BL')}
        self.button = P.named('Button', self.root)
        self.ael = P.children(self.button, 'AEL')
        self.qsmode = P.named('QSMode')
        self._ids = iter(range(OBJ_BASE, OBJ_BASE + 256))
        self.extra_locals = {}                # stock object -> locals of ours added so far
        self.make()

    # -- bookkeeping -------------------------------------------------------
    def kind(self, name, n=1):
        self.added['kinds'][name] = self.added['kinds'].get(name, 0) + n

    def new_pair(self, group, clip_props):
        """A pair added to `group`: the header gets its budget."""
        self.added['pairs'].append((group['at'], [p for p in clip_props]))

    def budget_keys(self, group_at, n_keys):
        """Keys added to existing props of a clip in `group_at`: one budget pair."""
        if n_keys:
            self.added['pairs'].append((group_at, [n_keys]))

    # -- the edits -----------------------------------------------------------
    def make(self):
        P, ed = self.page, self.ed
        # R3: the dial's range
        cv = P.records_of(self.dial, 'controlValue')
        check(len(cv) == 1, 'DialKeyEvent controlValue')
        at, old = P.field(cv[0], 'max-value')
        check(old == struct.pack('>f', 48.0) and P.field(cv[0], 'min-value')[1] == struct.pack('>f', -1.0),
              'DialKeyEvent is not -1..48')
        if self.mutate != 'nodialmax':
            ed.set(cv[0], at - cv[0], f32(float(UI_LAST)))
        self.notes['dial_range'] = cv[0]
        # D must be neutral in every group we make hold it
        self.id_groups = []
        for t in self.tiles:
            self.tile_edits(t)
        for n, o in self.dirs.items():
            self.key_object(o, n)
        self.key_object(self.ael, 'AEL')
        self.footer()
        if self.mutate != 'nostrip':
            self.footer_strip()
        if self.mutate != 'nodialon':
            self.dial_on()
        if self.mutate != 'nogo':
            self.go_event()
        if self.mutate != 'nodialhint':
            self.dial_hint()
        if self.mutate != 'noretry':
            self.retry_event()
        if self.mutate != 'noheader':
            self.header()
        self.check_neutral()

    def check_neutral(self):
        """D must be a frame where every group we make hold it shows and enables
        nothing (is-visible / type all 0)."""
        P = self.page
        t = Fraction(D_FRAME * 100, 3)
        for g_at in self.id_groups:
            for ob, cid in P.group(g_at)['pairs']:
                for p in P.clip(ob, cid).props:
                    if p.name in ('is-visible', 'type'):
                        check(not prop_value_at(p, t), f'D={D_FRAME} is not neutral: {ob}/{cid} {p.name}')

    def interval(self, g):
        """R2: the group's (single) interval ends at t(72)."""
        check(len(g['entries']) == 1 and g['entries'][0]['a'] == 0 and g['entries'][0]['b'] == 1600,
              f"group {g['group']}: not one interval 0..1600")
        if not (self.mutate == 'nointerval' and g['group'] in ('FR', 'FL', 'BR', 'BL', 'Btn')):
            self.ed.set(g['at'], 36, t_of(UI_LAST))
        self.id_groups.append(g['at'])

    def range_event(self, owner, var):
        P = self.page
        hits = [o for o, _lid, _n in P.events(owner)
                if P.comp(o) == 'appVariableChangeEvent' and E.pool_str(be(P.data, P.field(o, 'variable-name')[0])) == var]
        check(len(hits) == 1, f'{owner}: {len(hits)} events on {var}')
        at, old = P.field(hits[0], 'range-upperlimit-value')
        check(old == struct.pack('>f', 48.0), f'{owner}: range upper is not 48')
        if self.mutate != 'norange':
            self.ed.set(hits[0], at - hits[0], f32(float(UI_LAST)))
        return hits[0]

    def hold_from_d(self, g, override=None, skip=()):
        """K2: every prop of every pair clip of group g takes its value at
        t(D) from t(49) on (override(prop) -> raw value or None = the D rule)."""
        P = self.page
        t_d = Fraction(D_FRAME * 100, 3)
        for ob, cid in g['pairs']:
            if (ob, cid) in skip:
                continue
            c = P.clip(ob, cid)
            added = 0
            for p in c.props:
                v = override(ob, cid, p) if override else None
                if v is None:
                    v = raw_at(p, t_d)
                ks = keys_after(p, [(UI_FN0, v, None)])
                if ks:
                    self.ed.ins(c.at, p.end - c.at, b''.join(key_bytes(t_of(u), x) for u, x, _r in ks))
                    self.ed.add(c.at, p.at - c.at, len(ks))
                    added += len(ks)
            if added:
                self.budget_keys(g['at'], added)

    def tile_edits(self, t):
        P, ed = self.page, self.ed
        k = t['k']
        var = f'MV_QSMENU_QS{k}'
        # R1
        self.range_event(t['icon01'], var)
        self.range_event(t['icon02'], var)
        # R2 + I1: Icon01 (its one group, one clip)
        g1, = P.groups_of(t['icon01'], 'Icon01_CINE')
        self.interval(g1)
        (ob, cid), = g1['pairs']
        c = P.clip(ob, cid)
        added = 0
        for p in c.props:
            sel = {('image', 0): LOOK_IMAGE, ('rect', 2): LOOK_RECT, ('size', 0): LOOK_SIZE,
                   ('position', 0): LOOK_POS}[(p.name, p.dim)]
            keys = [(UI_FN0 + i, 0, (P_LOOK, i << 2 | sel)) for i in range(N_FN if self.mutate != 'nolook' else 0)]
            if sel in (LOOK_RECT, LOOK_SIZE):
                keys.append((UI_SUB0, f32(0.0), None))       # no icon on sub-item / blank tiles
            frag, patches = bytearray(), []
            for ui, v, reloc in keys:
                if reloc:
                    patches.append((len(frag) + 6, reloc[0], reloc[1]))
                frag += key_bytes(t_of(ui), v)
            ed.ins(c.at, p.end - c.at, frag, patches)
            ed.add(c.at, p.at - c.at, len(keys))
            added += len(keys)
        self.budget_keys(g1['at'], added)
        # R2 + K2: Icon02 (its group at D from t(49): every stock value / grey event of QSMENU off, 24_CalcValue /
        # 28_ColorEffect / the headphone exclusion hidden -- what the id of a function that is not there shows)
        g2, = P.groups_of(t['icon02'], 'Icon02')
        self.interval(g2)
        self.hold_from_d(g2)
        # 0.0.8test step 3 (Bei 2026-11-26): no object of ours in the tile but the one small-line member; nothing stock
        # hidden from outside.  Our function = a value group of Icon02 in the stock form (pairs on every shared value
        # object, QSMENU 118 / 119 / 150 off), played by our QSMENU event on QSC_F<k>, enabled at our ids only.
        anchor = self.tile_anchor(t['tile'])
        t['anchor'] = anchor
        shared = self.shared_value_objects(t['icon02'])
        oid = next(self._ids)
        t['small'] = oid
        gc, = P.groups_of(t['tile'], 'Color')
        color = P.clip(*gc['pairs'][0])
        check(gc['pairs'][0][0] == t['icon01'] and all(p.name == 'color' for p in color.props), 'Color group')
        value_groups = self.value_groups(t['icon02'])
        # the RES groups 20_MV_Resolution / 21_MV_Resolution are uishare's QS recipe's (res-custom's record layer): a
        # record two layers serve loses one layer's edit, so not ours (the id group below hides our member at stock ids)
        theirs = shared_recipe_records(P) if self.mutate != 'footershared' else set()
        t['skipped_groups'] = [g['group'] for g in value_groups if g['at'] in theirs]
        value_groups = [g for g in value_groups if g['at'] not in theirs]
        if self.mutate == 'stockshows':
            value_groups = value_groups[1:]
        probes = () if self.mutate == 'noprobe' else PROBE_EVENTS.get(
            {1: 2, 2: 1}.get(k, k) if self.mutate == 'probetile' else k, ())
        frags = self.small_object(t, oid, color, n_clips=3 + len(value_groups) + len(probes))   # colour, ours, stock .., id group (+ probe events)
        self.pair(gc, oid, self.clip_ids[0], [p.count for p in color.props] * len([r for _l, r in MEMBER_TEXTS if r not in SMALL_RGBA]))
        # every stock value group: our member is-visible 0 (each group's first frame on; a key at 0 holds for all)
        t['stock_pairs'] = []
        for i, g in enumerate(value_groups):
            cid = self.clip_ids[2] + i
            frags.append((self.clip_record(oid, cid, [('is-visible', 0, 0, 0, [(0, 0)])]), []))
            self.pair(g, oid, cid, [1])
            t['stock_pairs'].append((g['group'], cid))
        frags += self.our_group(t, shared, oid)
        if self.mutate != 'noidplay':
            frags += self.id_player(t)
        # the id group Icon02 (played on every id change, range 0..72): our member hidden at the stock ids, shown at ours
        # -- the same form as its stock pairs (the Icon02 group sets QSMENU's types per id)
        g2, = P.groups_of(t['icon02'], 'Icon02')
        cid = self.clip_ids[2] + len(value_groups)
        keys = [(0, 0)] if self.mutate == 'noidhide' else [(0, 0), (t_of(UI_FN0), 1)]
        frags.append((self.clip_record(oid, cid, [('is-visible', 0, 0, 0, keys)]), []))
        self.pair(g2, oid, cid, [len(keys)])
        frags += self.probe_events(t, oid, probes, self.clip_ids[0] + 3 + len(value_groups))
        for data, patches in frags:
            ed.append(anchor, data, patches)
        ed.add(P.obj_rec[t['icon02']], 16, 1)                       # the one new child
        self.qsmenu_events(t)

    def probe_events(self, t, oid, probes, lid0):
        """qsprobe P9 (TEST ONLY): on our tile member `oid`, one event per (code, type) at locals lid0.. (after every clip
        of the member: R11), the 45-byte {variable-name, type} appVariableChangeEvent (retry_event's form) on QSC_PV with
        `type`, its one action QSC_Key <- code (AEL's CM_TransitionFlag controlAppVariable, as the retry)."""
        P = self.page
        if not probes:
            return []
        ev_o = next(o for o, tt, sz in P.recs if tt == T_EVENT and sz == 45 and P.comp(o) == 'appVariableChangeEvent'
                    and set(fields(P.rec(o))[1]) == {'_mask0', 'type', 'variable-name'})
        cav_o = [o for o in P.records_of(self.ael, 'controlAppVariable')
                 if E.pool_str(be(P.data, P.field(o, 'destination-variable')[0])) == 'CM_TransitionFlag'][0]
        recs, notes = [], []
        for i, (code, typ) in enumerate(probes):
            lid = (CLIP_COLOR if self.mutate == 'probelocal' else lid0) + i
            if self.mutate == 'probetype' and code == 27:
                typ = 0x03
            ev = bytearray(encode(P.rec(ev_o), {'variable-name': str5(0, 0), 'type': struct.pack('>I', typ)}))
            struct.pack_into('>IIII', ev, 16, 1, 0xFFFFFFFF, oid, lid)
            cav = bytearray(encode(P.rec(cav_o), {'destination-variable': str5(0, 0), 'value': str5(pstr(str(code)), 0)}))
            struct.pack_into('>III', cav, 20, oid, lid, 1)
            _c, ef = fields(bytes(ev))
            _c, cf = fields(bytes(cav))
            recs.append((bytes(ev), [(ef['variable-name'][0], P_STR, S_PV)]))
            recs.append((bytes(cav), [(cf['destination-variable'][0], P_STR, S_KEY)]))
            self.kind('appVariableChangeEvent'); self.kind('controlAppVariable')
            notes.append(dict(k=t['k'], member=oid, local=lid, code=code, type=typ))
        self.notes.setdefault('probe', []).extend(notes)
        return recs

    def id_player(self, t):
        """0.0.10test: our value group played also when the tile's id becomes ours -- an event of Icon02 on MV_QSMENU_QSk,
        range 49..72 (Icon02's own id event copied, the lower limit added; 0.0.7test's form), its action Icon02's own
        controlAnimation with our group at frame QSC_F<k>.  Why: our QSMENU frame event runs only when QSC_F<k> changes;
        when the id changes on a live page (the boot publish's stock ids, the sub-QS) a stock value group that played
        before keeps its frame, our member hidden and QSMENU 118 / 119 / 150 possibly on (SS3671: FHD / OFF / 29.97p on
        our tiles).  The stock id event plays the id group the same way on every id change."""
        P = self.page
        ic2, k = t['icon02'], t['k']
        var = f'MV_QSMENU_QS{k}'
        ev_o = [o for o, _l, _n in P.events(ic2) if P.comp(o) == 'appVariableChangeEvent'
                and E.pool_str(be(P.data, P.field(o, 'variable-name')[0])) == var][0]
        act_o, = P.actions_of(ic2, be(P.data, ev_o + 28))
        lid = P.local_max(ic2) + 1 + self.extra_locals.get(ic2, 0)
        self.extra_locals[ic2] = self.extra_locals.get(ic2, 0) + 1
        ev = bytearray(encode(P.rec(ev_o), {'range-upperlimit-value': struct.pack('>f', float(UI_LAST))},
                              add=[('range-lowerlimit-value', struct.pack('>f', float(UI_FN0)))]))
        grey = self.mutate != 'nogreyreplay'
        struct.pack_into('>IIII', ev, 16, 2 if grey else 1, 0xFFFFFFFF, ic2, lid)
        act = bytearray(encode(P.rec(act_o), {'animationset': str5(pstr(VALUE_GROUP), 0),
                                              'interval': str5(pstr(VALUE_GROUP), 0), 'apply-frame': str5(0, 0)}))
        struct.pack_into('>III', act, 20, ic2, lid, 1)
        _c, af = fields(bytes(act))
        recs = [(bytes(ev), []), (bytes(act), [(af['apply-frame'][0], P_STR, S_FRM + k - 1)])]
        # 0.0.12test: the tile's grey too -- the tile root's Color group at t(QSC_G<k>), ActDeact00's action as our grey
        # event plays it (qsmenu_events).  Why: a tile built on a stock id whose ActDeact grey is on (SS3676: RECIPE on the
        # boot publish's stock EIS 39) keeps that grey when the id becomes ours -- our grey event runs only when QSC_G<k>
        # changes, the id group only switches the ActDeact events' types.
        if grey:
            qm = P.children(ic2, 'QSMENU')
            ev00 = [o for o, _l, n in P.events(qm) if n == 'ActDeact00'][0]
            a00, = P.actions_of(qm, be(P.data, ev00 + 28))
            ga = bytearray(encode(P.rec(a00), {'apply-frame': str5(0, 0)}))
            struct.pack_into('>III', ga, 20, ic2, lid, 2)
            _c, gf = fields(bytes(ga))
            recs.append((bytes(ga), [(gf['apply-frame'][0], P_STR, S_G + k - 1)]))
            self.kind('controlAnimation')
        self.ed.add(P.obj_rec[ic2], 8, 1)                            # n_local: the event
        self.kind('appVariableChangeEvent'); self.kind('controlAnimation')
        self.notes.setdefault('idplay', []).append(dict(k=k, event=lid))
        return recs

    def value_groups(self, icon02):
        """Every stock value group of Icon02: the groups (other than the id group 'Icon02') that set the is-visible of a
        shared value object (42 per tile)."""
        P = self.page
        shared = set(self.shared_value_objects(icon02))
        out = [g for g in P.groups_of(icon02) if g['group'] != 'Icon02' and
               any(ob in shared and any(p.name == 'is-visible' for p in P.clip(ob, cid).props) for ob, cid in g['pairs'])]
        check(len(out) == 42, f'{len(out)} stock value groups')
        return out

    def small_object(self, t, oid, color, n_clips):
        """Our one object (SMALL_NAME, a child of Icon02, hidden until our group shows it): objectBase, MEMBER_TEXTS'
        drawTexts (1 small line, 2 title, 3 value: TEXT_RECT / TEXT_SIZE), their colour clip (cid 3, a pair of the tile
        Color group; the small line tinted grey), cid 4 = our group's clip, 5.. = the stock groups'.
        Donors: Icon02's object / objectBase, LockMessage's drawText (QS_CINE)."""
        P = self.page
        obj = self.obj_record(oid, t['icon02'], SMALL_NAME, self.clip_ids[0] + n_clips)
        base_donor = P.rec(P.records_of(self.tiles[0]['icon02'], 'objectBase')[0])
        ob = bytearray(encode(base_donor, {'size': struct.pack('>ff', *TILE_SIZE)},
                              add=[('is-visible', struct.pack('>I', 0))]))
        struct.pack_into('>II', ob, 20, oid, 0)
        lock = P.named('LockMessage')
        dt_donor = P.rec(P.records_of(lock, 'drawText')[0])
        recs = [(bytes(obj), []), (bytes(ob), [])]
        for local, role in MEMBER_TEXTS:
            vals = {'text': str5(0, 0), 'rect': struct.pack('>4f', *TEXT_RECT[role]),
                    'font-size': struct.pack('>I', TEXT_SIZE[role])}
            add = [('color', struct.pack('>I', SMALL_RGBA[role]))] if role in SMALL_RGBA and self.mutate != 'smallwhite' else ()
            dt = bytearray(encode(dt_donor, vals, add=add))
            struct.pack_into('>II', dt, 20, oid, local)
            recs.append((bytes(dt), []))
            self.kind('drawText')
        # 0.0.9test: every text's colour from the tile's Color group clip (0.0.7test's form, camera-seen): the small line
        # tinted grey (TEXT_TINT S), the title and the value white / grey with the tile
        props = []
        for local, role in MEMBER_TEXTS:
            if role in SMALL_RGBA:
                continue                                   # 0.0.10test: their own colour field
            for p in color.props:
                props.append((p.name, p.dim, p.kind, local, [(kk[2], kk[3]) for kk in p.keys]))
        cc = self.clip_record(oid, self.clip_ids[0], props, donor=P.rec(color.at))
        recs.append((cc, []))
        self.kind('objectBase')
        self.added['objects'] += 1
        return recs

    def our_group(self, t, shared, oid):
        """Tile k's value group of ours (owned by Icon02, the stock per-function form): every shared value object
        is-visible 0 (0.0.9test: BIG_OBJECT Digits too -- 0.0.8test showed it, SS3670: no letters / x in its glyph list);
        our member is-visible 1, its three texts = the small / title / value buffers; QSMENU's 118 / 119 (19_MV_RecordingFormat's) and
        150 (18_CM_WhiteBalance_Value's) events off -- every stock value group sets the first two (FORMAT's own events),
        and ours also 150: the sub-QS changes ids on a live page (QS_TILE_DRAWING.md §4b).  Frames 1 / 2 (t 33 / 66)."""
        P, ed = self.page, self.ed
        k = t['k']
        ic2 = t['icon02']
        qm = P.children(ic2, 'QSMENU')
        big = P.children(ic2, BIG_OBJECT)
        pairs, recs = [], []

        def buf(role, sel):
            return (P_TXT, (k - 1) * 8 + role * 2 + sel)

        def text_prop(c, role):
            keys = [(t_of(f), 0) for f in FRAMES]
            patches = [buf(role, f - 1) for f in FRAMES]
            return ('text', 0, 2, c, keys), patches

        def clip_with_patches(owner, cid, props):
            """clip_record, and the P_TXT patches of its text keys (key value at +6 of each key)"""
            plain = [(n, d, kd, c, keys) for (n, d, kd, c, keys), _pp in props]
            data = self.clip_record(owner, cid, plain)
            patches, cur = [], 28
            for (n, d, kd, c, keys), pp in props:
                cur += 20
                for j in range(len(keys)):
                    if pp:
                        patches.append((cur + 10 * j + 6, pp[j][0], pp[j][1]))
                cur += 10 * len(keys)
            return data, patches

        for ob in shared:
            cid = P.local_max(ob) + 1 + self.extra_locals.get(ob, 0)
            self.extra_locals[ob] = self.extra_locals.get(ob, 0) + 1
            ed.add(P.obj_rec[ob], 8, 1)
            show = ob == big and self.mutate == 'digitsshown'          # 0.0.9test: Digits hidden like the others
            props = [(('is-visible', 0, 0, 0, [(0, 1 if show else 0)]), None)]
            recs.append(clip_with_patches(ob, cid, props))
            pairs.append((ob, cid))
            self.added['pairs'].append((None, [len(pr[0][4]) for pr in props]))
        props = [(('is-visible', 0, 0, 0, [(0, 0 if self.mutate == 'nosmallshow' else 1)]), None),
                 text_prop(1, R_S), text_prop(2, R_L), text_prop(3, R_V), text_prop(4, R_Y)]
        recs.append(clip_with_patches(oid, self.clip_ids[1], props))
        pairs.append((oid, self.clip_ids[1]))
        self.added['pairs'].append((None, [1, 2, 2, 2, 2]))
        # QSMENU: the FORMAT / colour temperature events off (each stock value group's 118 / 119 form)
        cid = P.local_max(qm) + 1 + self.extra_locals.get(qm, 0)
        self.extra_locals[qm] = self.extra_locals.get(qm, 0) + 1
        ed.add(P.obj_rec[qm], 8, 1)
        lids = (118, 119, 150) if self.mutate != 'no150' else (118, 119)
        if self.mutate == 'noformatoff':
            lids = ()
        tp = [('type', 0, 0, lid, [(0, 0)]) for lid in lids]
        if tp:
            recs.append((self.clip_record(qm, cid, tp), []))
            pairs.append((qm, cid))
            self.added['pairs'].append((None, [1] * len(tp)))
        g2, = P.groups_of(ic2, 'Icon02')
        head = bytearray(P.data[g2['at']:g2['pairs_at']])
        tail = P.data[g2['pairs_end']:g2['pairs_end'] + 8]
        struct.pack_into('>I', head, 16, len(pairs))
        struct.pack_into('>I', head, 20, pstr(VALUE_GROUP))
        struct.pack_into('>I', head, 28, pstr(VALUE_GROUP))          # the one interval's name
        struct.pack_into('>I', head, 36, t_of(FRAMES[-1]))
        grp = bytearray(head + b''.join(struct.pack('>II', ob, c) for ob, c in pairs) + tail)
        struct.pack_into('>I', grp, 4, len(grp))
        self.added['groups'].append((be(head, 8), be(head, 12), len(pairs)))
        ed.add(P.obj_rec[ic2], 12, 1)                                # n_groups
        t['value_group'] = pairs
        self.notes.setdefault('value', []).append(dict(k=k, pairs=pairs, small=oid, big=big))
        return recs + [(bytes(grp), [])]

    def shared_value_objects(self, icon02):
        """The objects (any depth under Icon02, outside QSMENU) whose is-visible a stock function group of Icon02 sets:
        the shared value objects every function shows or hides (the page data; 19 per tile)."""
        P = self.page
        qm = P.children(icon02, 'QSMENU')
        sub, grew = {qm}, True
        while grew:
            grew = False
            for i, (_n, p) in P.objs.items():
                if p in sub and i not in sub:
                    sub.add(i)
                    grew = True
        out = set()
        for g in P.groups_of(icon02):
            if g['group'] == 'Icon02':
                continue
            for ob, cid in g['pairs']:
                if ob not in sub and any(p.name == 'is-visible' for p in P.clip(ob, cid).props):
                    out.add(ob)
        check(len(out) == 19, f'{len(out)} shared value objects')
        return sorted(out, key=lambda o: P.obj_rec[o])

    def qsmenu_events(self, t):
        """Two events of ours in the tile's QSMENU, gated per id by type props of ours in QSMENU's type clip (the Icon02
        group's pair) -- the stock ActDeactNN / value-event form: type 0 at every stock id, on from t(49):
          grey   QSC_G<k> -> the tile root's grey animation at t(QSC_G<k>) (ActDeact00's event and action, 0.0.7test)
          frame  QSC_F<k> -> our value group at t(QSC_F<k>) (ActDeact00's event; its controlAnimation with our group,
                 owner Icon02 -- stock QSMENU events play Icon02's groups the same way, e.g. 21_MV_FrameRate).
        0.0.8test: 0.0.7test's re-enable marker (a probe) is gone."""
        P, ed = self.page, self.ed
        k = t['k']
        qm = P.children(t['icon02'], 'QSMENU')
        g2, = P.groups_of(t['icon02'], 'Icon02')
        (ob, cid), = [p for p in g2['pairs'] if p[0] == qm]
        clip = P.clip(ob, cid)
        ev00 = [o for o, _l, n in P.events(qm) if n == 'ActDeact00'][0]
        a00, = P.actions_of(qm, be(P.data, ev00 + 28))
        p00 = [p for p in clip.props if p.c == be(P.data, ev00 + 28)][0]
        on = p00.keys[0][3]
        check([kk[3] for kk in p00.keys] == [on, 0] and on, 'ActDeact00 type keys')
        base = P.local_max(qm) + 1 + self.extra_locals.get(qm, 0)
        self.extra_locals[qm] = self.extra_locals.get(qm, 0) + 2
        grey_lid, frame_lid = base, base + 1
        recs = []
        for lid, var, owner, group in ((grey_lid, S_G + k - 1, None, None),
                                       (frame_lid, S_FRM + k - 1, t['icon02'], VALUE_GROUP)):
            ev = bytearray(encode(P.rec(ev00), {'variable-name': str5(0, 0)}))
            struct.pack_into('>IIII', ev, 16, 1, 0xFFFFFFFF, qm, lid)
            vals = {'apply-frame': str5(0, 0)}
            if group:
                vals.update({'animationset-owner': struct.pack('>I', owner), 'animationset': str5(pstr(group), 0),
                             'interval': str5(pstr(group), 0)})
            act = bytearray(encode(P.rec(a00), vals))
            struct.pack_into('>III', act, 20, qm, lid, 1)
            _c, ef = fields(bytes(ev))
            _c, af = fields(bytes(act))
            recs += [(bytes(ev), [(ef['variable-name'][0], P_STR, var)]), (bytes(act), [(af['apply-frame'][0], P_STR, var)])]
        anchor = max(P.by_owner[qm])
        for data, patches in recs:
            ed.append(anchor, data, patches)
        ed.add(P.obj_rec[qm], 8, 2)
        self.kind('appVariableChangeEvent', 2); self.kind('controlAnimation', 2)
        grey_keys = [(0, on)] if self.mutate == 'greyungated' else [(0, 0), (t_of(UI_FN0), on)]
        frame_keys = [(0, on)] if self.mutate == 'frameungated' else [(0, 0), (t_of(UI_FN0), on)]
        props = b''
        for lid, keys in ((grey_lid, grey_keys), (frame_lid, frame_keys)):
            props += struct.pack('>5I', len(keys), 0, lid, pstr('type'), 0) + b''.join(key_bytes(tt, v) for tt, v in keys)
            self.added['pairs'].append((g2['at'], [len(keys)]))
        ed.ins(clip.at, clip.size, props)
        ed.add(clip.at, 12, 2)
        self.notes.setdefault('qsmenu', []).append(dict(k=k, qsmenu=qm, grey=grey_lid, frame=frame_lid, on=on))

    def tile_anchor(self, tile):
        """The last record of the tile's subtree (stock order)."""
        P = self.page
        ids = {tile}
        grew = True
        while grew:
            grew = False
            for i, (_n, p) in P.objs.items():
                if p in ids and i not in ids:
                    ids.add(i)
                    grew = True
        last = 0
        for o, t, s in P.recs:
            if t == T_OBJECT and be(P.data, o + 20) in ids:
                last = max(last, o)
            elif t in OWNER and be(P.data, o + OWNER[t]) in ids:
                last = max(last, o)
        return last

    def pair(self, g, owner, cid, prop_keys):
        P, ed = self.page, self.ed
        ed.ins(g['at'], g['pairs_end'] - g['at'], struct.pack('>II', owner, cid))
        ed.add(g['at'], 16, 1)
        self.added['pairs'].append((g['at'], list(prop_keys)))

    def clip_record(self, owner, cid, props, donor=None):
        """A clip record: props = [(name, dim, kind, c, [(t, raw)])]."""
        P = self.page
        donor = donor or P.rec(P.clips[(self.tiles[0]['icon01'], 48)])
        out = bytearray(donor[:28])
        struct.pack_into('>III', out, 12, len(props), 0xFFFFFFFF, owner)
        struct.pack_into('>I', out, 24, cid)
        for name, dim, kind, c, keys in props:
            out += struct.pack('>5I', len(keys), kind, c, pstr(name), dim)
            for tt, v in keys:
                out += key_bytes(tt, v)
        struct.pack_into('>I', out, 4, len(out))
        return bytes(out)

    def obj_record(self, oid, parent, name, n_local):
        t1 = self.tiles[0]
        obj = bytearray(self.page.rec(self.page.obj_rec[t1['icon02']]))
        struct.pack_into('>IIIIII', obj, 8, n_local, 0, 0, oid, parent, pstr(name))
        return obj

    def base_record(self, oid, size, pos=None):
        P = self.page
        base_donor = P.rec(P.records_of(self.tiles[0]['icon02'], 'objectBase')[0])
        add = [('position', struct.pack('>ff', *pos))] if pos is not None else []
        ob = bytearray(encode(base_donor, {'size': struct.pack('>ff', *size)}, add=add))
        struct.pack_into('>II', ob, 20, oid, 0)
        return bytes(ob)

    def text_records(self, oid, rect, size, var, color=None):
        """drawText (local 1, LockMessage's) bound to private string `var` (appVariableEvent local 2,
        48_EXCL_HeadphoneVolume's, component-id 1, property 'text')."""
        P = self.page
        lock = P.named('LockMessage')
        dt_donor = P.rec(P.records_of(lock, 'drawText')[0])
        vals = {'text': str5(0, 0), 'rect': struct.pack('>4f', *rect), 'font-size': struct.pack('>I', size)}
        dt = bytearray(encode(dt_donor, vals, add=[('color', struct.pack('>I', color))] if color is not None else ()))
        struct.pack_into('>II', dt, 20, oid, 1)
        t1 = self.tiles[0]
        hp = P.named('48_EXCL_HeadphoneVolume', P.children(t1['icon02'], 'QSMENU'))
        bind_donor = P.rec([o for o, _l, _n in P.events(hp) if P.comp(o) == 'appVariableEvent'][0])
        bind = bytearray(encode(bind_donor, {'variable-name': str5(0, 0),
                                             'component-id': struct.pack('>I', 0 if self.mutate == 'nobind' else 1),
                                             'property-name': str5(pstr('text'), 0)}))
        struct.pack_into('>III', bind, 16, 0, 0xFFFFFFFF, oid)
        struct.pack_into('>I', bind, 28, 2)
        _c, bf = fields(bytes(bind))
        self.kind('drawText'); self.kind('appVariableEvent')
        return [(bytes(dt), []), (bytes(bind), [(bf['variable-name'][0], P_STR, var)])]

    def key_object(self, obj, name):
        """K1: one keyEvent of ours in FR/FL/BR/BL/AEL, ON from t(49); every
        stock keyEvent OFF there (the closing keys); the group's other props
        hold D's value."""
        P, ed = self.page, self.ed
        g = P.groups_of(self.button, 'Btn') if name == 'AEL' else P.groups_of(obj, name)
        check(len(g) == 1, f'{name}: its id group')
        g = g[0]
        self.interval(g)
        kc = [(ob, cid) for ob, cid in g['pairs'] if ob == obj]
        check(len(kc) == 1, f'{name}: key clip')
        clip = P.clip(*kc[0])
        check(all(p.name == 'keys' for p in clip.props), f'{name}: not a keys clip')
        # every stock key event OFF from t(49)
        if self.mutate == 'noclose':
            self.hold_from_d(g, skip=[(ob, cid) for ob, cid in g['pairs'] if ob == obj])
        else:
            self.hold_from_d(g, override=lambda ob, cid, p: 0 if ob == obj else None)
        lid = P.local_max(obj) + 1
        self.notes.setdefault('keys', {})[name] = (obj, lid, kc[0])
        # our prop at the end of the key clip
        prop = struct.pack('>5I', 2, 0, lid, pstr('keys'), 0) + key_bytes(0, 0) + \
            key_bytes(t_of(UI_FN0), 0 if self.mutate == 'noourkey' else 1)
        ed.ins(clip.at, clip.size, prop)
        ed.add(clip.at, 12, 1)
        self.added['pairs'].append((g['at'], [2]))           # budget: one prop of 2 keys
        # the keyEvent (a copy of this object's last one) and its one action
        evs = [(o, l, n) for o, l, n in P.events(obj) if P.comp(o) == 'keyEvent']
        donor_o, _l, donor_n = evs[-1]
        acts = P.actions_of(obj, _l)
        anchor = max([donor_o] + acts)
        if name == 'AEL':
            code = CODE_UP if self.mutate == 'aelcode' else CODE_AEL
        else:
            formula = [E.pool_str(be(P.data, P.field(a, 'formula')[0])) for a in acts if P.comp(a) == 'changePropertyByControl']
            check(formula in (['dst + 1'], ['dst - 1']), f'{name}: donor formula {formula}')
            code = (CODE_UP if formula == ['dst + 1'] else CODE_DOWN) + (CODE_REAR if name in ('BR', 'BL') else 0)
        self.notes.setdefault('codes', {})[name] = code
        kev = bytearray(P.rec(donor_o))
        struct.pack_into('>IIII', kev, 16, 1, 0, obj, lid)            # one action, instance name patched
        cav_o = [o for o in P.records_of(self.ael, 'controlAppVariable')
                 if E.pool_str(be(P.data, P.field(o, 'destination-variable')[0])) == 'CM_TransitionFlag'][0]
        cav = bytearray(encode(P.rec(cav_o), {'destination-variable': str5(0, 0),
                                              'value': str5(pstr(str(code)), 0)}))
        struct.pack_into('>III', cav, 20, obj, lid, 1)
        _c, cf = fields(bytes(cav))
        ed.append(anchor, bytes(kev), [(20, P_STR, S_KEY)])
        ed.append(anchor, bytes(cav), [(cf['destination-variable'][0], P_STR, S_KEY)])
        ed.add(P.obj_rec[obj], 8, 1)
        self.kind('keyEvent'); self.kind('controlAppVariable')

    def footer(self):
        """The footer holds D from t(49) -- except the clips the shared QS recipe
        (uishare/res-custom's record layer) edits: a record both layers serve
        would lose one layer's edit (each passes another layer's copy)."""
        g, = self.page.groups_of(self.qsmode, 'Footer')
        self.interval(g)
        theirs = shared_recipe_records(self.page) if self.mutate != 'footershared' else set()
        skip = [pr for pr in g['pairs'] if pr in self.page.clips and self.page.clips[pr] in theirs]
        self.notes['footer_skipped'] = len(skip)
        # 0.0.17test: the strip is drawn in the stock slots, so their parent Image (9148, is-visible 0 at D) is shown on
        # our ids (its Footer clip is not one of the shared recipe's)
        img = self.page.children(self.qsmode, 'Image')

        def show_image(ob, _cid, p):
            return 1 if ob == img and p.name == 'is-visible' and self.mutate not in ('nostrip', 'stripimagehidden') else None
        self.hold_from_d(g, override=show_image, skip=skip)

    def footer_strip(self):
        """0.0.17test (Bei: option B2 -- the stock footer's own slots, today's geometry, no object of ours).
        The stock strip: QSMode > Image 9148 > Image 9149 (layoutFlexBox: its children side by side, centred) > the ten
        slots '1'..'10' (objectBase 92 x 74, drawImage, flexBoxItem), the stock Cursor 9113 (drawRect 92 x 74) under
        QSMode.  Ours, all records in stock objects:
          * every slot q: N_FROLE drawTexts (FOOT_RECT / FOOT_SIZE / FOOT_COLOR, 128 wide) bound to QSC_<role><q>;
          * group Width (QSMode) at t(QSC_FW): frame 0 = the stock geometry (92 wide, the stock drawImage rect: posted on
            stock ids), frame p = 2..7 = our pitch: every slot 64 p wide, its drawImage 0 x 0, the texts centred
            (x 32 p - 64);
          * group Count (QSMode) at t(QSC_FK): slot q collapsed unless q < QSC_FK (the options shown) -- the flex box
            centres them, so slot q's centre is 512 + 32 p (2 q - m + 1), today's 64 px grid;
          * groups Position / Size (QSMode): the stock Cursor at t(QSC_FB): x = 32 FB - 60 (1..31), 120 wide (FB >= 1;
            92, its stock size, at FB 0);
          * QSMode events (0.0.18test): QS_QSMode in 49..72 -> our four frames replayed from QSC_FK / QSC_FW / QSC_FB
            (after the stock QS_QSMode event's Footer replay, which collapses the slots on our ids); QSC_Arw 1 / 0 ->
            Arrow ON / OFF (v0.2.1's); QSC_FW / QSC_FK in 0..7 -> the two slot groups; QSC_FB in 1..31 or == 32 -> the
            cursor groups (Position carries the box's is-visible: off at 0 and 32), == 0 -> the stock cursor size.
        The Footer group itself holds D from t(49) (footer()), with the Image 9148 visible there."""
        P, ed = self.page, self.ed
        qsmode = self.qsmode
        holder = P.named('19', qsmode)
        greater = [o for o, _l, _n in P.events(holder) if P.comp(o) == 'appVariableChangeEvent'
                   and 'greater-than-value' in fields(P.rec(o))[1]]
        check(len(greater) == 1, 'holder 19: one greater-than event')
        off_acts = P.actions_of(holder, be(P.data, greater[0] + 28))
        names = [E.pool_str(be(P.data, P.field(a, 'animationset')[0])) for a in off_acts]
        check(names == ['Cursor', 'Arrow'], f'holder 19 OFF actions {names}')
        excl = P.named('EXCLChk', holder)
        on_ev = [o for o, _l, n in P.events(excl) if P.comp(o) == 'controlValueEvent' and n == '0'][0]
        on_arrow = [a for a in P.actions_of(excl, be(P.data, on_ev + 28))
                    if 'animationset' in fields(P.rec(a))[1]
                    and E.pool_str(be(P.data, P.field(a, 'animationset')[0])) == 'Arrow']
        check(len(on_arrow) == 1, 'EXCLChk: one Arrow ON')
        on_cursor = [a for a in P.actions_of(excl, be(P.data, on_ev + 28))
                     if 'animationset' in fields(P.rec(a))[1]
                     and E.pool_str(be(P.data, P.field(a, 'animationset')[0])) == 'Cursor'
                     and E.pool_str(be(P.data, P.field(a, 'interval')[0])) == 'ON']
        check(len(on_cursor) == 1, 'EXCLChk: one Cursor ON (the named-interval play form)')
        eq_o = [o for o, _l, _n in P.events(excl) if P.comp(o) == 'appVariableChangeEvent'][0]
        check('equal-value' in fields(P.rec(eq_o))[1], 'EXCLChk equal event')
        foot_play = [o for o in P.records_of(qsmode, 'controlAnimation')
                     if E.pool_str(be(P.data, P.field(o, 'animationset')[0])) == 'Footer'
                     and 'apply-frame' in fields(P.rec(o))[1]]
        check(len(foot_play) == 1, "QSMode's Footer play (apply-frame QS_QSMode)")
        img = P.children(qsmode, 'Image')
        flex = P.children(img, 'Image')
        slots = sorted([i for i, (_n, par) in P.objs.items() if par == flex], key=lambda o: P.obj_rec[o])
        check([P.objs[o][0] for o in slots] == [str(j) for j in range(1, 11)], 'the ten stock footer slots')
        check(len(slots) == STOCK_SLOTS, 'ten stock slots')
        cursor = P.named('Cursor', qsmode)
        rect_o, = P.records_of(cursor, 'drawRect')
        donor_g = [g for g in P.groups_of(qsmode) if g['group'] == 'Cursor2'][0]
        check(len(donor_g['entries']) == 1, 'Cursor2: one interval')
        self.notes['footer'] = dict(slots=slots, cursor=cursor, groups={}, events={}, texts={})
        lock = P.named('LockMessage')
        dt_donor = P.rec(P.records_of(lock, 'drawText')[0])
        hp = P.named('48_EXCL_HeadphoneVolume', P.children(self.tiles[0]['icon02'], 'QSMENU'))
        bind_donor = P.rec([o for o, _l, _n in P.events(hp) if P.comp(o) == 'appVariableEvent'][0])
        groups = {GS_SIZE: [], GS_SHOW: [], GS_CPOS: [], GS_CSIZE: []}
        for q, slot in enumerate(slots):
            base = P.local_max(slot) + 1
            recs, txt_locals = [], []
            for r, role in enumerate(FOOT_ROLES):
                lt, lb = base + r, base + len(FOOT_ROLES) + r
                rect, size = FOOT_RECT[role], FOOT_SIZE[role]
                if self.mutate == 'footertop' and role in ('FP', 'FQ', 'FR'):
                    rect = FOOT_RECT['FL']                       # v0.2.2: one-line labels at the top
                if self.mutate == 'fatmark' and role == 'FM':
                    rect, size = (0.0, 34.0, SLOT_W, 16.0), 16    # v0.2.2's mark
                dt = bytearray(encode(dt_donor, {'text': str5(0, 0), 'rect': struct.pack('>4f', *rect),
                                                 'font-size': struct.pack('>I', size)},
                                      add=[('color', struct.pack('>I', FOOT_COLOR[role]))]))
                struct.pack_into('>II', dt, 20, slot, lt)
                var = S_FL + N_SLOT * r + q
                bind = bytearray(encode(bind_donor, {'variable-name': str5(0, 0),
                                                     'component-id': struct.pack('>I', 0 if self.mutate == 'nobind' else lt),
                                                     'property-name': str5(pstr('text'), 0)}))
                struct.pack_into('>III', bind, 16, 0, 0xFFFFFFFF, slot)
                struct.pack_into('>I', bind, 28, lb)
                _c, bf = fields(bytes(bind))
                recs += [(bytes(dt), []), (bytes(bind), [(bf['variable-name'][0], P_STR, var)])]
                self.kind('drawText'); self.kind('appVariableEvent')
                txt_locals.append(lt)
                self.notes['footer']['texts'][var] = (slot, lt)
            c_size, c_show = base + 2 * len(FOOT_ROLES), base + 2 * len(FOOT_ROLES) + 1
            di_o, = P.records_of(slot, 'drawImage')
            di_rect = struct.unpack('>4f', P.field(di_o, 'rect')[1])
            di_local = be(P.data, di_o + 24)
            fb_o, = [o for o in P.records_of(slot) if P.at[o][0] != T_CLIP and P.comp(o) == 'flexBoxItem']
            fb_local = be(P.data, fb_o + 24)
            # the size group: frame 0 stock, frame p ours
            # 0.0.19test: + frame W_OFF = the stock geometry again (the 'OFF' interval, played on stock ids)
            frames = [0] + list(PITCHES) + ([] if self.mutate == 'h1nooff' else [W_OFF])
            stockf = (0, W_OFF)
            props = [('size', 0, 1, 0, [(t_of(f), f32(92.0 if f in stockf else 64.0 * f)) for f in frames]),
                     ('rect', 2, 1, di_local, [(t_of(f), f32(di_rect[2] if f in stockf else 0.0)) for f in frames]),
                     ('rect', 3, 1, di_local, [(t_of(f), f32(di_rect[3] if f in stockf else 0.0)) for f in frames])]
            for lt, role in zip(txt_locals, FOOT_ROLES):
                x0 = FOOT_RECT[role][0]
                props.append(('rect', 0, 1, lt, [(t_of(f), f32(x0 if f in stockf else x0 + 32.0 * f - SLOT_W / 2))
                                                 for f in frames]))
            if self.mutate == 'stripnoresize':
                props = props[:1]
            recs.append((self.clip_record(slot, c_size, [pp for pp in props]), []))
            groups[GS_SIZE].append(((slot, c_size), [len(pp[4]) for pp in props]))
            # the shown group: slot q collapsed at frames m <= q
            show = [(0, 1)] + ([(t_of(q + 1), 0)] if q + 1 <= QSC_FOOT_SHOWN else [])
            if self.mutate == 'stripnocollapse':
                show = [(0, 0)]
            recs.append((self.clip_record(slot, c_show, [('collapse', 0, 0, fb_local, show)]), []))
            groups[GS_SHOW].append(((slot, c_show), [len(show)]))
            anchor = max(P.by_owner[slot])
            for data, patches in recs:
                ed.append(anchor, data, patches)
            ed.add(P.obj_rec[slot], 8, 2 * len(FOOT_ROLES) + 2)            # n_local
        # the cursor: position and size clips
        cb = P.local_max(cursor) + 1
        c_pos, c_sz = cb, cb + 1
        pos_keys = [(t_of(b), f32(32.0 * b - BOX_W / 2)) for b in range(1, FB_NONE)]
        if self.mutate == 'cursorgrid':
            pos_keys = [(t_of(b), f32(64.0 * b - BOX_W / 2)) for b in range(1, FB_NONE)]
        # 0.0.18test: the box's visibility is the Position frame's too (0 / FB_NONE: off, 1..31: on), so replaying the
        # frame (the QS_QSMode event below) restores it -- no stock Cursor ON / OFF interval on our ids
        vis_keys = [(0, 0), (t_of(1), 1), (t_of(FB_NONE), 0)]
        rect = struct.unpack('>4f', P.field(rect_o, 'rect')[1])
        sz = [(0, f32(92.0)), (t_of(1), f32(BOX_W))] + ([] if self.mutate == 'h1nooff' else [(t_of(B_OFF), f32(92.0))])
        rr = [(0, f32(rect[2])), (t_of(1), f32(BOX_W))] + ([] if self.mutate == 'h1nooff' else [(t_of(B_OFF), f32(rect[2]))])
        rl = be(P.data, rect_o + 24)
        crecs = [(self.clip_record(cursor, c_pos, [('position', 0, 1, 0, pos_keys), ('is-visible', 0, 0, 0, vis_keys)]), []),
                 (self.clip_record(cursor, c_sz, [('size', 0, 1, 0, sz), ('rect', 2, 1, rl, rr)]), [])]
        groups[GS_CPOS].append(((cursor, c_pos), [len(pos_keys), len(vis_keys)]))
        groups[GS_CSIZE].append(((cursor, c_sz), [len(sz), len(rr)]))
        for data, patches in crecs:
            ed.append(max(P.by_owner[cursor]), data, patches)
        ed.add(P.obj_rec[cursor], 8, 2)
        # the four groups of QSMode
        ends = {GS_SIZE: t_of(max(PITCHES)), GS_SHOW: t_of(QSC_FOOT_SHOWN), GS_CPOS: t_of(FB_NONE), GS_CSIZE: t_of(FB_NONE)}
        # 0.0.19test: Width / Size get a second interval 'OFF' at W_OFF / B_OFF (the stock geometry) -- the stock 'Cursor'
        # group's form (OFF 0..33, ON 66..100), played by name like the stock 'Cursor ON' action
        offs = {GS_SIZE: W_OFF, GS_CSIZE: B_OFF}
        two_g = [g for g in P.groups_of(qsmode) if g['group'] == 'Cursor'][0]
        check([e['name'] for e in two_g['entries']] == ['OFF', 'ON'], "QSMode's Cursor group: OFF / ON")
        grecs = []
        for name, members in groups.items():
            pairs = [pc for pc, _k in members]
            dg = two_g if name in offs else donor_g
            head = bytearray(P.data[dg['at']:dg['pairs_at']])
            tail = P.data[dg['pairs_end']:dg['pairs_end'] + 8]
            struct.pack_into('>I', head, 16, len(pairs))
            struct.pack_into('>I', head, 20, pstr(name))
            struct.pack_into('>I', head, 28, pstr(name))
            struct.pack_into('>I', head, 32, 0)
            struct.pack_into('>I', head, 36, ends[name])
            if name in offs:                                              # entry 2 (21 bytes on): 'OFF'
                struct.pack_into('>III', head, 49, pstr('OFF'), t_of(offs[name]), t_of(offs[name] + 1))
            grp = bytearray(head + b''.join(struct.pack('>II', ob, c) for ob, c in pairs) + tail)
            struct.pack_into('>I', grp, 4, len(grp))
            grecs.append(bytes(grp))
            self.added['groups'].append((be(head, 8), be(head, 12), len(pairs)))
            for _pc, keys in members:
                self.added['pairs'].append((None, keys))
            self.notes['footer']['groups'][name] = pairs
        ed.add(P.obj_rec[qsmode], 12, len(groups))                       # n_groups
        # QSMode's events: each with its own local, its actions copied from stock ones
        lid0 = P.local_max(qsmode) + 1 + self.extra_locals.get(qsmode, 0)
        ev_rng = [o for o, _l, _n in P.events(self.tiles[0]['icon01']) if P.comp(o) == 'appVariableChangeEvent'][0]
        play = P.rec(foot_play[0])

        def range_ev(var_name, var_idx, lo, hi):
            vals = {'variable-name': str5(pstr(var_name) if var_name else 0, 0),
                    'range-upperlimit-value': struct.pack('>f', float(hi))}
            return bytearray(encode(P.rec(ev_rng), vals, add=[('range-lowerlimit-value', struct.pack('>f', float(lo)))]))

        def eq_ev(value):
            e = bytearray(encode(P.rec(eq_o), {'variable-name': str5(0, 0)}, drop=() if value else ('equal-value',)))
            if value:
                e = bytearray(encode(bytes(e), {'equal-value': struct.pack('>f', float(value))}))
            return e

        def play_act(group, var):
            a = bytearray(encode(play, {'animationset': str5(pstr(group), 0), 'interval': str5(pstr(group), 0),
                                        'apply-frame': str5(0, 0)}))
            _c, af = fields(bytes(a))
            return a, [(af['apply-frame'][0], P_STR, var)]

        evs = []                      # (event bytes, event patches, [(action bytes, action patches)])
        # 0.0.19test (H1; GUI_ENGINE_RULES R23-R26, camera 2026-11-28 probe2): no QS_QSMode replay (0.0.18test relied on
        # the order of our range event against the stock mask-0 Footer event: never measured).  Instead, per id ui of
        # ours, its own three frame variables, which the container sets to -1 whenever the focus leaves ui (and when QS
        # is left on it): entering ui always changes them, so their events fire (R23) and play after the Footer replay
        # that collapsed the slots (R24).  The stock geometry on stock ids: a QS_QSMode 0..48 event (R26) plays the
        # 'OFF' interval of Width and Size (the stock cursor's 92 px); a stock id's slot collapse / images / cursor place
        # are the stock Footer's and holders' own.
        off_play = P.rec(on_cursor[0])

        def named_act(group, interval):
            return bytearray(encode(off_play, {'animationset': str5(pstr(group), 0), 'interval': str5(pstr(interval), 0)})), []
        evs.append((eq_ev(1), S_ARW, [(bytearray(P.rec(on_arrow[0])), [])]))
        evs.append((eq_ev(0), S_ARW, [(bytearray(P.rec(off_acts[1])), [])]))
        if self.mutate != 'h1norestore':
            evs.append((range_ev('QS_QSMode', None, 0, UI_FN0 - 1), [],
                        [named_act(GS_SIZE, 'OFF'), named_act(GS_CSIZE, 'OFF')]))
        lo = -1 if self.mutate == 'h1minus1' else 0
        for j in range(N_IDS):
            w, k, b = (S_FW, S_FK, S_FB) if self.mutate == 'h1sharedvar' else (S_IDW + j, S_IDK + j, S_IDB + j)
            evs.append((range_ev(None, w, lo, max(PITCHES)), w, [play_act(GS_SIZE, w)]))
            evs.append((range_ev(None, k, lo, QSC_FOOT_SHOWN), k, [play_act(GS_SHOW, k)]))
            evs.append((range_ev(None, b, max(lo, 1) if lo >= 0 else lo, FB_NONE), b,
                        ([] if self.mutate == 'cursornoon' else [play_act(GS_CPOS, b)]) + [play_act(GS_CSIZE, b)]))
        recs = []
        for i, (ev, var, acts) in enumerate(evs):
            lid = lid0 + i
            struct.pack_into('>IIII', ev, 16, len(acts), 0xFFFFFFFF, qsmode, lid)
            eps = []
            if var is not None and not isinstance(var, list):
                _c, ef = fields(bytes(ev))
                eps = [(ef['variable-name'][0], P_STR, var)]
            recs.append((bytes(ev), eps))
            for j, (a, aps) in enumerate(acts):
                a = bytearray(a)
                struct.pack_into('>III', a, 20, qsmode, lid, j + 1)
                recs.append((bytes(a), aps))
                self.kind('controlAnimation')
            self.kind('appVariableChangeEvent')
            self.notes['footer']['events'][lid] = len(acts)
        self.extra_locals[qsmode] = self.extra_locals.get(qsmode, 0) + len(evs)
        ed.add(P.obj_rec[qsmode], 8, len(evs))                           # n_local
        anchor = max(P.by_owner[qsmode])
        for data, patches in recs + [(g, []) for g in grecs]:
            ed.append(anchor, data, patches)
        if self.mutate == 'stripobject':                                  # the mutant: one object of ours in the strip
            oid = next(self._ids)
            ed.append(self.tile_anchor(qsmode), bytes(self.obj_record(oid, qsmode, 'String', 1)))
            ed.append(self.tile_anchor(qsmode), self.base_record(oid, (1024.0, FOOT_H), (0.0, 0.0)))
            ed.add(P.obj_rec[qsmode], 16, 1)
            self.added['objects'] += 1
            self.kind('objectBase')

    def dial_on(self):
        """T2: QS_QSMode in 49..72 -> the 'Dial' ON interval of DialKeyEvent
        (the FR..BL objects visible; a stock holder does it for its own id)."""
        P, ed = self.page, self.ed
        oid = next(self._ids)
        self.notes['dial_on'] = oid
        t1 = self.tiles[0]
        obj = bytearray(P.rec(P.obj_rec[t1['icon02']]))
        struct.pack_into('>IIIIII', obj, 8, 2, 0, 0, oid, self.root, pstr('Check'))
        ob = bytearray(encode(P.rec(P.records_of(t1['icon02'], 'objectBase')[0]),
                              {'size': struct.pack('>ff', 0.0, 0.0)}))
        struct.pack_into('>II', ob, 20, oid, 0)
        ev_o = [o for o, _l, _n in P.events(t1['icon01']) if P.comp(o) == 'appVariableChangeEvent'][0]
        ev = bytearray(encode(P.rec(ev_o), {'variable-name': str5(pstr('QS_QSMode'), 0),
                                            'range-upperlimit-value': struct.pack('>f', float(UI_LAST))},
                              add=[('range-lowerlimit-value', struct.pack('>f', float(UI_FN0)))]))
        holder = next(i for i, (n, p) in P.objs.items() if n == '0' and p == self.qsmode)
        on = P.records_of(holder, 'controlAnimation')
        on = [o for o in on if 'animationset-owner' in fields(P.rec(o))[1]
              and be(P.data, P.field(o, 'animationset-owner')[0]) == self.dial
              and E.pool_str(be(P.data, P.field(o, 'interval')[0])) == 'ON'][0]
        act = bytearray(P.rec(on))
        struct.pack_into('>III', act, 20, oid, 1, 1)
        recs = [bytes(act)]
        # 0.0.7test: QS_AELbtn <- 1 on our ids, as a stock holder writes it for its own id (FooterGuidChk's
        # controlAppVariable QS_AELbtn <- '1', copied): our AEL keyEvent lives in the stock AEL object (K1), which is
        # visible only while QS_AELbtn == 1.  v0.3.2 .. 0.0.5test posted it from C (qsct.c).
        if self.mutate != 'noaelbtn':
            w = [o for o in P.recs_of_comp('controlAppVariable')
                 if 'destination-variable' in fields(P.rec(o))[1]
                 and E.pool_str(be(P.data, P.field(o, 'destination-variable')[0])) == 'QS_AELbtn'
                 and 'value' in fields(P.rec(o))[1] and E.pool_str(be(P.data, P.field(o, 'value')[0])) == '1']
            check(w, 'a stock QS_AELbtn <- 1')
            a2 = bytearray(P.rec(w[0]))
            struct.pack_into('>III', a2, 20, oid, 1, 2)
            recs.append(bytes(a2))
            self.kind('controlAppVariable')
        struct.pack_into('>IIII', ev, 16, len(recs), 0xFFFFFFFF, oid, 1)
        anchor = self.tiles[-1]['anchor']
        for r in [bytes(obj), bytes(ob), bytes(ev)] + recs:
            ed.append(anchor, r)
        ed.add(P.obj_rec[self.root], 16, 1)
        self.added['objects'] += 1
        self.kind('objectBase'); self.kind('appVariableChangeEvent'); self.kind('controlAnimation')

    def retry_event(self):
        """0.0.7test: the text retry.  One object of ours under Root (go_event's form): an any-change event on QSC_Rt
        (the 45-byte {variable-name, type 3} event, loader v4's FT_Go form) whose one action writes QSC_Key <- 7 (AEL's
        CM_TransitionFlag controlAppVariable copied, as our keyEvents' actions).  The container posts QSC_Rt when it
        held a text back; the GUI runs this event when it takes that post, and the page write calls qc_key."""
        P, ed = self.page, self.ed
        oid = next(self._ids)
        self.notes['retry'] = oid
        t1 = self.tiles[0]
        obj = bytearray(P.rec(P.obj_rec[t1['icon02']]))
        e26 = self.mutate != 'noprobe'
        struct.pack_into('>IIIIII', obj, 8, 3 if e26 else 2, 0, 0, oid, self.root, pstr('ChangeScreen'))
        ob = bytearray(encode(P.rec(P.records_of(t1['icon02'], 'objectBase')[0]), {'size': struct.pack('>ff', 0.0, 0.0)}))
        struct.pack_into('>II', ob, 20, oid, 0)
        ev_o = next(o for o, t, s in P.recs if t == T_EVENT and s == 45 and P.comp(o) == 'appVariableChangeEvent'
                    and set(fields(P.rec(o))[1]) == {'_mask0', 'type', 'variable-name'})
        ev = bytearray(encode(P.rec(ev_o), {'variable-name': str5(0, 0), 'type': struct.pack('>I', 3)}))
        struct.pack_into('>IIII', ev, 16, 1, 0xFFFFFFFF, oid, 1)
        cav_o = [o for o in P.records_of(self.ael, 'controlAppVariable')
                 if E.pool_str(be(P.data, P.field(o, 'destination-variable')[0])) == 'CM_TransitionFlag'][0]
        cav = bytearray(encode(P.rec(cav_o), {'destination-variable': str5(0, 0), 'value': str5(pstr(str(CODE_RETRY)), 0)}))
        struct.pack_into('>III', cav, 20, oid, 1, 1)
        _c, ef = fields(bytes(ev))
        _c, cf = fields(bytes(cav))
        anchor = self.tiles[-1]['anchor']
        ed.append(anchor, bytes(obj))
        ed.append(anchor, bytes(ob))
        ed.append(anchor, bytes(ev), [(ef['variable-name'][0], P_STR, S_RT)])
        ed.append(anchor, bytes(cav), [(cf['destination-variable'][0], P_STR, S_KEY)])
        if e26:                                                     # qsprobe P9: E26 at local 2
            code, typ = PROBE_ROOT
            ev2 = bytearray(encode(P.rec(ev_o), {'variable-name': str5(0, 0), 'type': struct.pack('>I', typ)}))
            struct.pack_into('>IIII', ev2, 16, 1, 0xFFFFFFFF, oid, 2)
            cav2 = bytearray(encode(P.rec(cav_o), {'destination-variable': str5(0, 0), 'value': str5(pstr(str(code)), 0)}))
            struct.pack_into('>III', cav2, 20, oid, 2, 1)
            _c, ef2 = fields(bytes(ev2))
            _c, cf2 = fields(bytes(cav2))
            ed.append(anchor, bytes(ev2), [(ef2['variable-name'][0], P_STR, S_PV)])
            ed.append(anchor, bytes(cav2), [(cf2['destination-variable'][0], P_STR, S_KEY)])
            self.kind('appVariableChangeEvent'); self.kind('controlAppVariable')
            self.notes.setdefault('probe', []).append(dict(k=0, member=oid, local=2, code=code, type=typ))
        ed.add(P.obj_rec[self.root], 16, 1)
        self.added['objects'] += 1
        self.kind('objectBase'); self.kind('appVariableChangeEvent'); self.kind('controlAppVariable')

    def go_event(self):
        """v0.3.7 (API 7): one object of ours under Root (dial_on's form) with an appVariableChangeEvent on
        QSC_Go (a QS_CINE "any change" event: variable-name + type 3, loader v4's FT_Go form) whose one action
        is the stock AEL's controlAppState (sync-request, app-sync-request 0, view-state-event 1: the record
        that opens B2_5 from QS) with the request = the go text (P_GO, filled by qsct.c qc_go only for a go)."""
        P, ed = self.page, self.ed
        oid = next(self._ids)
        self.notes['go'] = oid
        t1 = self.tiles[0]
        obj = bytearray(P.rec(P.obj_rec[t1['icon02']]))
        struct.pack_into('>IIIIII', obj, 8, 2, 0, 0, oid, self.root, pstr('ChangeScreen'))
        ob = bytearray(encode(P.rec(P.records_of(t1['icon02'], 'objectBase')[0]),
                              {'size': struct.pack('>ff', 0.0, 0.0)}))
        struct.pack_into('>II', ob, 20, oid, 0)
        # QS_CINE has no type-3 event of its own: a 45-byte {variable-name, type} one with type 3 (= MainY5's
        # submenu_width record, the FT_Go event proven on the camera 2026-10-25)
        ev_o = next(o for o, t, s in P.recs if t == T_EVENT and s == 45 and P.comp(o) == 'appVariableChangeEvent'
                    and set(fields(P.rec(o))[1]) == {'_mask0', 'type', 'variable-name'})
        ev = bytearray(encode(P.rec(ev_o), {'variable-name': str5(0, 0), 'type': struct.pack('>I', 3)}))
        struct.pack_into('>IIII', ev, 16, 1, 0xFFFFFFFF, oid, 1)
        _l = next(l for o, l, _n in P.events(self.ael) if any(
            P.comp(a) == 'controlAppState' for a in P.actions_of(self.ael, l)))
        st_o = next(a for a in P.actions_of(self.ael, _l) if P.comp(a) == 'controlAppState')
        check(be(P.data, st_o + 32) == 0x23, 'AEL controlAppState is not sync-request + app-sync + view-state')
        act = bytearray(encode(P.rec(st_o), {'sync-request': str5(0, 0)}))
        struct.pack_into('>III', act, 20, oid, 1, 1)
        _c, ef = fields(bytes(ev))
        _c, af = fields(bytes(act))
        watch = S_KEY if self.mutate == 'gowatchkey' else S_GO
        req = (P_STR, S_GO) if self.mutate == 'goreqname' else (P_GO, 0)
        anchor = self.tiles[-1]['anchor']
        ed.append(anchor, bytes(obj))
        ed.append(anchor, bytes(ob))
        ed.append(anchor, bytes(ev), [(ef['variable-name'][0], P_STR, watch)])
        ed.append(anchor, bytes(act), [(af['sync-request'][0], req[0], req[1])])
        ed.add(P.obj_rec[self.root], 16, 1)
        self.added['objects'] += 1
        self.kind('objectBase'); self.kind('appVariableChangeEvent'); self.kind('controlAppState')

    def dial_hint(self):
        """v0.3.8 (API 8): the dial guide.  An object of ours under Footer, the stock guide 'Option' (8512) and its
        BG child (8462) copied: 'String' (Option's objectBase at (0, -69) 1024 x 69, Option's drawText -- its font,
        size 54, vert-align centre -- left-aligned at DIAL_RECT, its text bound to QSC_DH) > 'BG', a toggleVisible
        bound to QSC_DHB (48_EXCL_HeadphoneVolume's form, as the strip's box) > child 0 none, child 1 the stock BG's
        objectBase (60 % opacity) and drawRect, moved so the box ends at DIAL_BOX_RIGHT.  The same parent / child
        shape as the stock text over its box."""
        P, ed = self.page, self.ed
        opt = P.named('Option')
        footer = P.objs[opt][1]
        check(P.objs[footer][0] == 'Footer' and P.objs[footer][1] == self.root, 'Option is not under Root/Footer')
        bg = P.children(opt, 'BG')
        oid, tog, none, box = (next(self._ids) for _ in range(4))
        self.notes['dial'] = dict(text=oid, toggle=tog, none=none, box=box)
        ob_o, = P.records_of(opt, 'objectBase')
        _c, f = fields(P.rec(ob_o))
        check(P.data[ob_o + f['position'][0]:ob_o + f['position'][0] + 8] == struct.pack('>ff', 0.0, -69.0) and
              P.data[ob_o + f['size'][0]:ob_o + f['size'][0] + 8] == struct.pack('>ff', 1024.0, 69.0), 'Option base')
        ob = bytearray(P.rec(ob_o))
        struct.pack_into('>II', ob, 20, oid, 0)
        dt_o, = P.records_of(opt, 'drawText')
        rect = DIAL_RECT if self.mutate != 'dialline' else (DIAL_RECT[0], 8.0, DIAL_RECT[2], DIAL_RECT[3])
        align = 3 if self.mutate == 'dialright' else 1                 # horz-align: inherit/left/center/right
        dt = bytearray(encode(P.rec(dt_o), {'text': str5(0, 0), 'rect': struct.pack('>4f', *rect),
                                            'horz-align': struct.pack('>I', align)}))
        struct.pack_into('>II', dt, 20, oid, 1)
        recs = [(bytes(self.obj_record(oid, footer, 'String', 3)), []), (bytes(ob), []), (bytes(dt), [])]
        recs += self.text_records(oid, rect, 54, S_DH)[1:]            # the binding only (local 2, property text)
        # text_records counted one drawText and one appVariableEvent: Option's drawText stands for its own
        # the box toggle: child 1 (the box) while QSC_DHB == 1, child 0 (nothing) otherwise
        hp = P.named('48_EXCL_HeadphoneVolume', P.children(self.tiles[0]['icon02'], 'QSMENU'))
        tv_o, = P.records_of(hp, tag=T_CTRL)
        bind_o, = [o for o, _l, _n in P.events(hp) if P.comp(o) == 'appVariableEvent']
        recs.append((bytes(self.obj_record(tog, oid, 'BG', 3)), []))
        recs.append((self.base_record(tog, (1024.0, 69.0), (0.0, 0.0)), []))
        tv = bytearray(P.rec(tv_o))
        struct.pack_into('>II', tv, 20, tog, 1)
        bind = bytearray(encode(P.rec(bind_o), {'variable-name': str5(0, 0), 'component-id': struct.pack('>I', 1)}))
        struct.pack_into('>III', bind, 16, 0, 0xFFFFFFFF, tog)
        struct.pack_into('>I', bind, 28, 2)
        _c, bf = fields(bytes(bind))
        recs += [(bytes(tv), []), (bytes(bind), [(bf['variable-name'][0], P_STR, S_DH if self.mutate == 'dialboxbind'
                                                  else S_DHB)])]
        self.kind(E.pool_str(be(P.data, tv_o + 8))); self.kind('appVariableEvent')
        kids = [(none, None), (box, True)] if self.mutate != 'dialboxalways' else [(box, True), (none, None)]
        for k, is_box in kids:
            if not is_box:
                recs.append((bytes(self.obj_record(k, tog, 'BG', 1)), []))
                recs.append((self.base_record(k, (0.0, 0.0), (0.0, 0.0)), []))
                continue
            recs.append((bytes(self.obj_record(k, tog, 'BG', 2)), []))
            bob, = P.records_of(bg, 'objectBase')
            _c, bfl = fields(P.rec(bob))
            w = struct.unpack('>ff', P.data[bob + bfl['size'][0]:bob + bfl['size'][0] + 8])[0]
            b = bytearray(P.rec(bob))
            struct.pack_into('>II', b, 20, k, 0)
            struct.pack_into('>f', b, bfl['position'][0], DIAL_BOX_RIGHT - w)
            dr_o, = P.records_of(bg, 'drawRect')
            dr = bytearray(P.rec(dr_o))
            struct.pack_into('>II', dr, 20, k, 1)
            recs += [(bytes(b), []), (bytes(dr), [])]
            self.kind('drawRect')
        self.kind('objectBase', 4)
        self.added['objects'] += 4
        o = bytearray(recs[0][0]); struct.pack_into('>I', o, 16, 1); recs[0] = (bytes(o), [])     # String > BG
        i_tog = [i for i, (r, _p) in enumerate(recs) if be(r, 0) == T_OBJECT and be(r, 20) == tog][0]
        o = bytearray(recs[i_tog][0]); struct.pack_into('>I', o, 16, 2); recs[i_tog] = (bytes(o), [])
        anchor = self.tile_anchor(footer)
        for data, patches in recs:
            ed.append(anchor, data, patches)
        ed.add(P.obj_rec[footer], 16, 1)

    def header(self):
        """H: the allocation header (record 0) carries the budget of every
        addition: invariants sum(groups' nC) == pair entries == animationClip,
        sum(pair entries) == key entries (QS_CINE, Y2_3C, MainB2, B2_5 hold them)."""
        P, ed = self.page, self.ed
        h0 = 0
        check(P.at[0][0] == 0x10002, 'record 0 is not the allocation header')
        from ui import rows as R
        h = P.rec(0)
        comps, arrays = R.header_layout(h)
        kinds = {E.pool_str(be(h, c - 4)): c for c in comps}
        ed.add(h0, 8, self.added['objects'])
        n_pairs = len(self.added['pairs'])
        kc = dict(self.added['kinds'])
        kc['animationClip'] = n_pairs
        for name, n in kc.items():
            if n:
                check(name in kinds, f'header has no {name}')
                ed.add(h0, kinds[name], n)
        (c0, e0, _w0), (c1, e1, _w1), (c2, e2, _w2), _a3 = arrays
        group_index = {o: i for i, o in enumerate(P.groups)}
        per_group = {}
        for g_at, _props in self.added['pairs']:
            if g_at is not None:                  # None: a pair of a new group of ours (its own entry below)
                per_group[g_at] = per_group.get(g_at, 0) + 1
        for g_at, n in sorted(per_group.items()):
            ed.add(h0, c0 + 4 + 12 * group_index[g_at] + 8, n)
        # 0.0.7test: our new groups (the value groups) -- their (nA, nB, nC) appended to the group array
        a0 = b''.join(struct.pack('>III', *g) for g in self.added['groups'])
        if a0:
            ed.ins(h0, e0, a0)
            ed.add(h0, c0, len(self.added['groups']))
        pair_props = [len(props) for _g, props in self.added['pairs']]
        prop_keys = [k for _g, props in self.added['pairs'] for k in props]
        a1 = b''.join(struct.pack('>I', n) for n in pair_props)
        a2 = b''.join(struct.pack('>I', n) for n in prop_keys)
        ed.ins(h0, e1, a1)
        ed.add(h0, c1, len(pair_props))
        ed.ins(h0, e2, a2)
        ed.add(h0, c2, len(prop_keys))
        self.notes['header'] = dict(objects=self.added['objects'], kinds=kc, pairs=n_pairs, props=len(prop_keys))


def go_transitions(mutate=None):
    """The private machine's transitions (from, to, request): QS_CINE -> each target page on its own name.
    Nothing else: the way back is the stock one (README v0.3.7)."""
    if mutate == 'gonotrans':
        return ()
    src = 'LV_CINE_LARGE' if mutate == 'gotransfrom' else PAGE
    return tuple((src, page, page) for _t, page in sorted(GO_TARGETS.items()))


def go_file(mutate=None, images=()):
    """The FT4S file qsct.c installs at entry with fpsup-ui (fpui_install): one never-shown page (an END
    record only) and the machine GO_MACHINE; no variables, no strings, no texts.  0.0.14test: `images`
    [(name, xci bytes)] -- QS-Share's own title images -- as the file's image pack (the logo slot: fpui_install
    loads it into the GUI app before the page pack, as LOADER.BIN's fpSup page logo)."""
    tab = ROOT / 'fpSup' / 'uishare' / 'tab'
    if str(tab) not in sys.path:
        sys.path.insert(0, str(tab))
    import build_fp4 as FP4
    import nbr as NBR
    import sl_pages as SL
    pack = NBR.build([NBR.Resource(n, n + '.xci', b) for n, b in images]) if images else b''
    return FP4.ft4_file([(GO_PACK_PAGE, (SL.END, []))], go_transitions(mutate), GO_MACHINE, [], [],
                        logo_pack=pack)[0]


def qs_icon_looks(names, page=None):
    """[(image, rect, size, position) raw BE words] per list icon name: the
    QS Icon01 look of the CINE functions whose list row uses that image, the
    same in all eight tiles (else the name is refused: None)."""
    P = page or Page()
    rows = E.csv_rows(0)
    clips = []
    for k in range(1, 9):
        ic = P.children(P.named(f'QS_CINE{k}'), 'Icon01')
        g, = P.groups_of(ic, 'Icon01_CINE')
        clips.append(P.clip(*g['pairs'][0]))
    out = []
    for name in names:
        looks = set()
        for ui, img in rows:
            if img != name:
                continue
            t = Fraction(ui * 100, 3)
            for c in clips:
                looks.add(tuple(raw_at(c.prop(n, dim), t) for n, dim in
                                (('image', 0), ('rect', 2), ('size', 0), ('position', 0))))
        out.append(looks.pop() if len(looks) == 1 else None)
    return out


# ---------------------------------------------------------------------------
def fnv(data):
    h = 2166136261
    for b in data:
        h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    return h


QT_FMT = '<9I'        # pos, len, fnv, out_len, op_first, op_n, patch_first, patch_n, n_out_records
OP_FMT = '<IBBHII'    # at, kind, 0, 0, a, b: SET/ADD value a; INS/APP length a, fragment offset b
PATCH_FMT = '<IHH'    # out offset, kind, arg
QT_BYTES, OP_BYTES, PATCH_BYTES = 36, 16, 8


def ordered_ops(ed, rec):
    """The order qsct.c applies them in: stock offset, inserts first at one
    offset (in the order made), then the appended records."""
    lst = sorted(enumerate(ed.ops.get(rec, [])), key=lambda x: (x[1][0], 0 if x[1][1] == Q_INS else 1, x[0]))
    ops = [op for _i, op in lst]
    ins = [a for a, k, _v, _f in ops if k == Q_INS]
    for a, k, _v, _f in ops:
        if k in (Q_SET, Q_ADD):
            check(not any(a < q < a + 4 for q in ins), f'+0x{rec:X}: an edit at +{a} straddles an insert')
    n = len(ed.page.rec(rec))
    return ops + [(n, Q_APP, 0, f) for f in ed.after.get(rec, [])]


def table(design=None):
    """The QS table the camera applies: (bytes, info).  Layout (LE):
    {targets QT_FMT} {ops OP_FMT} {patches PATCH_FMT} {fragments, 4-aligned}."""
    d = design or Design()
    ed = d.ed
    targets, ops, patches, frags = [], [], [], bytearray()
    for rec in ed.targets():
        stock = d.page.rec(rec)
        out, pl = ed.build(rec)
        o_first, p_first = len(ops), len(patches)
        for at, kind, a, frag in ordered_ops(ed, rec):
            if kind in (Q_INS, Q_APP):
                frags.extend(bytes(-len(frags) % 4))
                ops.append((at, kind, len(frag), len(frags)))
                frags += frag
            else:
                ops.append((at, kind, a, 0))
        patches += pl
        targets.append((rec, len(stock), fnv(stock), len(out), o_first, len(ops) - o_first, p_first,
                        len(patches) - p_first, len(E.records(out))))
    blob = bytearray()
    for t in targets:
        blob += struct.pack(QT_FMT, *t)
    ops_off = len(blob)
    for at, kind, a, b in ops:
        blob += struct.pack(OP_FMT, at, kind, 0, 0, a, b)
    patches_off = len(blob)
    for o, kind, arg in patches:
        blob += struct.pack(PATCH_FMT, o, kind, arg)
    blob.extend(bytes(-len(blob) % 4))
    frags_off = len(blob)
    blob += frags
    info = dict(n_targets=len(targets), ops_off=ops_off, n_ops=len(ops), patches_off=patches_off,
                n_patches=len(patches), frags_off=frags_off, out_total=sum(t[3] for t in targets),
                out_max=max(t[3] for t in targets), targets=[t[0] for t in targets])
    return bytes(blob), info


def apply_table(blob, info, src_rec, values):
    """The reference of qsct.c qc_qs_build: {stock offset: output bytes}, from
    the stock records (src_rec(offset)) and the patch values {(kind, arg): word}."""
    out = {}
    for i in range(info['n_targets']):
        pos, n, h, out_len, of, on, pf, pn, _nr = struct.unpack_from(QT_FMT, blob, QT_BYTES * i)
        stock = src_rec(pos)
        check(len(stock) == n and fnv(stock) == h, 'stock record changed')
        res, p, grow, sized = bytearray(), 0, 0, False
        for j in range(of, of + on):
            at, kind, _z0, _z1, a, b = struct.unpack_from(OP_FMT, blob, info['ops_off'] + OP_BYTES * j)
            if kind in (Q_INS, Q_APP):
                if kind == Q_APP and not sized:
                    res += stock[p:n]
                    p = n
                    struct.pack_into('>I', res, 4, n + grow)
                    sized = True
                res += stock[p:at]
                p = at
                res += blob[info['frags_off'] + b:info['frags_off'] + b + a]
                if kind == Q_INS:
                    grow += a
                continue
            if p < at + 4:
                res += stock[p:at + 4]
                p = at + 4
            o = len(res) - (p - at)
            v = a if kind == Q_SET else (be(res, o) + a) & 0xFFFFFFFF
            struct.pack_into('>I', res, o, v)
        if not sized:
            res += stock[p:n]
            struct.pack_into('>I', res, 4, n + grow)
        for j in range(pf, pf + pn):
            o, kind, arg = struct.unpack_from(PATCH_FMT, blob, info['patches_off'] + PATCH_BYTES * j)
            struct.pack_into('>I', res, o, values[(kind, arg)])
        check(len(res) == out_len, 'output length')
        out[pos] = bytes(res)
    return out


# ---------------------------------------------------------------------------
class Model:
    """The QS page as a list of records (what the parser gets: the stock page,
    or the stream the camera's record layer fed), with the playback model the
    tests judge it by.  `text(offset)` resolves a string field (the stock pool,
    or a private id).  [model: frame = UI * 100 // 3; a key holds (or a LINEAR
    float key interpolates); an animation is applied only when its trigger
    admits the id (an event's value-range, DialKeyEvent's controlValue range)
    and t(id) lies in the interval -- otherwise the object keeps the frame the
    previous tile left (camera 2026-10-29 D, and stage 1's editor freeze)]"""

    RANGE = 0x20                 # appVariableChangeEvent type bit: value-range

    def __init__(self, recs, text):
        self.recs = [bytes(r) for r in recs]
        self.text = text
        self.objs, self.own, self.clips, self.groups = {}, {}, {}, {}
        for i, r in enumerate(self.recs):
            t = be(r, 0)
            if t == T_OBJECT:
                self.objs[be(r, 20)] = dict(name=text(be(r, 28)), parent=be(r, 24), rec=i,
                                            n_local=be(r, 8), n_groups=be(r, 12), n_children=be(r, 16))
            elif t in OWNER:
                self.own.setdefault(be(r, OWNER[t]), []).append(i)
                if t == T_CLIP:
                    self.clips[(be(r, 20), be(r, 24))] = E.Clip(r, 0)
                elif t == T_GROUP:
                    d = NF.decode_image_array(NF.Record(t, 0, r[8:]), pool())
                    d['group'] = text(be(r, 20))
                    self.groups.setdefault(be(r, 24), []).append(d)

    def named(self, name, parent=None):
        hits = [i for i, o in self.objs.items() if o['name'] == name and (parent is None or o['parent'] == parent)]
        check(len(hits) == 1, f'{len(hits)} objects {name!r}')
        return hits[0]

    def children(self, parent):
        return [i for i, o in self.objs.items() if o['parent'] == parent]

    def comp(self, i):
        return self.text(be(self.recs[i], 8))

    def values(self, i):
        """{field: value}: strings resolved, floats as float, the rest raw."""
        comp, f = fields(self.recs[i])
        out = {}
        for n, (o, w, k) in f.items():
            if n.startswith('_'):
                continue
            raw = self.recs[i][o:o + w]
            out[n] = (self.text(be(raw, 0)) if k in (11, 12, 13) else unf32(be(raw, 0)) if k == 1
                      else be(raw, 0) if w == 4 else raw)
        return out

    def comps(self, owner, comp=None, tag=None):
        return [i for i in self.own.get(owner, []) if (tag is None or be(self.recs[i], 0) == tag)
                and (comp is None or (be(self.recs[i], 0) not in (T_CLIP, T_GROUP) and self.comp(i) == comp))]

    def events(self, owner, comp=None):
        """{local id: record index}."""
        return {be(self.recs[i], 28): i for i in self.comps(owner, comp, T_EVENT)}

    def actions(self, owner, lid):
        return [i for i in self.comps(owner, tag=T_ACTION) if be(self.recs[i], 24) == lid]

    def group(self, owner, name):
        g = [d for d in self.groups.get(owner, []) if d['group'] == name]
        check(len(g) == 1, f'{len(g)} groups {name} of {owner}')
        return g[0]

    # -- triggers ----------------------------------------------------------------
    def event_admits(self, owner, var, ui):
        evs = [i for i in self.events(owner, 'appVariableChangeEvent').values()
               if self.values(i).get('variable-name', self.text(be(self.recs[i], 20))) == var]
        # (no variable-name field: the event's instance name is the variable, as Button's 'QS_QSMode')
        if len(evs) > 1:              # 0.0.7test: Icon02's own event and our value-group event (range from 49): the own one
            evs = [i for i in evs if 'range-lowerlimit-value' not in self.values(i)]
        check(len(evs) == 1, f'{owner}: {len(evs)} events on {var}')
        v = self.values(evs[0])
        if not (v.get('type', 0) & self.RANGE):
            return True
        return v.get('range-lowerlimit-value', 0.0) <= ui <= v.get('range-upperlimit-value', 0.0)

    def interval_admits(self, owner, name, ui):
        g = self.group(owner, name)
        return any(e['a'] <= t_of(ui) <= e['b'] for e in g['entries'])

    def dial_admits(self, ui):
        dial = self.named('DialKeyEvent')
        cv, = self.comps(dial, 'controlValue')
        v = self.values(cv)
        return v.get('min-value', 0.0) <= ui <= v.get('max-value', 0.0)

    def key_gate(self, obj_name, ui):
        """Is frame t(ui) applied to the key clip of FR / FL / BR / BL / AEL?"""
        if obj_name == 'AEL':
            b = self.named('Button', 1)
            return self.event_admits(b, 'QS_QSMode', ui) and self.interval_admits(b, 'Btn', ui)
        o = self.named(obj_name, self.named('DialKeyEvent'))
        return self.dial_admits(ui) and self.interval_admits(o, obj_name, ui)

    def frame_after(self, gate, seq):
        """The frame an object is at after the focus visited `seq` (UI ids) --
        the last one its gate admitted (None: never applied)."""
        t = None
        for ui in seq:
            if gate(ui):
                t = Fraction(ui * 100, 3)
        return t

    # -- keys ---------------------------------------------------------------------
    def key_object(self, name):
        return self.named('AEL', self.named('Button', 1)) if name == 'AEL' else \
            self.named(name, self.named('DialKeyEvent'))

    def key_clip(self, name):
        obj = self.key_object(name)
        owner = self.named('Button', 1) if name == 'AEL' else obj
        g = self.group(owner, 'Btn' if name == 'AEL' else name)
        cs = [self.clips[p] for p in g['pairs'] if p[0] == obj]
        check(len(cs) == 1, f'{name}: key clip')
        return obj, cs[0]

    def active_keys(self, name, t):
        """{local id} of the keyEvents of `name` its key clip enables at frame t."""
        obj, clip = self.key_clip(name)
        if t is None:
            return set()
        return {p.c for p in clip.props if prop_value_at(p, t)}

    def key_actions(self, name, lid):
        obj = self.key_object(name)
        return [(self.comp(i), self.values(i)) for i in self.actions(obj, lid)]

    def key_name(self, name, lid):
        obj = self.key_object(name)
        return self.text(be(self.recs[self.events(obj)[lid]], 20))

    def prop_at(self, owner, cid, pname, dim, t):
        c = self.clips[(owner, cid)]
        return prop_value_at(c.prop(pname, dim), t)


if __name__ == '__main__':
    d = Design()
    blob, info = table(d)
    print(PAGE, 'targets', info['n_targets'], 'ops', info['n_ops'], 'patches', info['n_patches'],
          'table bytes', len(blob), 'output bytes', info['out_total'], 'largest', info['out_max'])
    print('header', d.notes['header'])
    print('codes', d.notes['codes'])
