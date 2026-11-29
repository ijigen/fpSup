"""UI Conductor plug-in property schemas: the 18 verified ones (build_menu_candidate.DESCRIPTORS) plus the ones
found 2026-11-29 (UIC_WAY_PLAN T1).  Read-only, offline.

Each native descriptor table is n x {u32 kind, u32 name*, u32 default} (LE) in seg0; serialized values are BE.
Drawables (drawImage / drawRect / drawText and, found here, fill / drawArc / drawScrollbar / drawImageLayout) get the
two common fields rect + layout after their own (FUN_c05d5670 / C05D5E30, see build_menu_candidate).

EVIDENCE for the new tables: [離線] each address holds a run of name strings that matches the plug-in, and with the
length below EVERY record of that plug-in in all 220 parsed pages decodes to its exact end and re-encodes byte-equal
(tools/test_uic_roundtrip.py).  NOT proven: the lengths.  A table longer than any field a page sets also round-trips,
so the counts were checked against the firmware's own declarations: every plug-in constructor calls
FUN_c05d5e30(plugin, count, table); a scan of the BL sites (2026-11-29, 42 calls) gives count and table, and all
counts below are those declared counts.  Which plug-in owns which table is still matched by field names + round-trip.
Not found yet: controlLayout, languageEvent, animationEvent (8 records in all pages)."""
import pathlib
import struct
import sys

QC = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(QC))
import qs_page_data as QP  # noqa: E402

B = 0xC0000000
DRAWABLE_EXTRA = ('rect', 'layout')
# plug-in: (descriptor address, field count, first and last names as a fingerprint)
NEW = {
    'flexBoxItem':     (0xC2E026E8, 5, 'collapse', 'align-self'),
    'toggleVisible':   (0xC2E02BD0, 1, 'select-value', 'select-value'),
    'fill':            (0xC2E03B9C, 6, 'clear-color', 'do-clear-stencil'),
    'scrollEvent':     (0xC2E02EB4, 1, 'type', 'type'),
    'testRandomColor': (0xC2E00F94, 6, 'random-alpha', 'max-difference'),
    'appStateEvent':   (0xC2E02C50, 1, 'state-name', 'state-name'),
    'drawScrollbar':   (0xC2E03A50, 8, 'scrollable-object-id', 'minimum-thumb-size'),
    'drawArc':         (0xC2E02F90, 10, 'color', 'angle-end'),
    'drawImageLayout': (0xC2E060B4, 4, 'text', 'horz-align'),
    'resetObject':     (0xC2E01630, 1, 'target', 'target'),
    'layoutFlexBox':   (0xC2E03DA4, 5, 'direction', 'align-items'),
    'list':            (0xC2E03CB0, 3, 'model', 'buffer-size'),
}
DRAWABLES = {'fill', 'drawScrollbar', 'drawArc', 'drawImageLayout'}
# Unverified candidates seen by the scan, not used by any page record decode yet:
#   0xC2DFF8F4 objectBase3D?, 0xC2DFFF0C viewport? (camera/target-image), 0xC2E00438 animation (animationset/interval/speed)


def _name(seg, ptr):
    o = ptr - B
    if not 0 <= o < len(seg):
        raise ValueError('descriptor name pointer outside seg0')
    return seg[o:seg.index(b'\0', o)].decode('latin1')


def schemas():
    """QP.schemas() (the 18 verified) + NEW.  Mutates QP's cache so QP.fields / QP.encode see them."""
    sch = QP.schemas()
    if 'flexBoxItem' in sch:
        return sch
    seg = (QP.ROOT / 'out/seg0_c0000000.bin').read_bytes()
    extra = [f for f in sch['drawImage'] if f['name'] in DRAWABLE_EXTRA]
    assert [f['name'] for f in extra] == list(DRAWABLE_EXTRA)
    for comp, (addr, n, first, last) in NEW.items():
        t = []
        for i in range(n):
            kind, ptr, default = struct.unpack_from('<III', seg, addr - B + i * 12)
            t.append({'kind': kind, 'name': _name(seg, ptr), 'default_raw': default})
        if (t[0]['name'], t[-1]['name']) != (first, last):
            raise ValueError(f'{comp}: descriptor fingerprint {t[0]["name"]}..{t[-1]["name"]}')
        sch[comp] = t + (extra if comp in DRAWABLES else [])
    return sch


def declarations():
    """[(BL site, declared count, table address)] of every Thumb BL to FUN_c05d5e30 in 0xC05C0000..0xC0700000,
    with r1 (mov #imm) and r2 (movw/movt) read from the 24 bytes before the call.  Sites whose table is computed
    differently come back with None."""
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
    seg = (QP.ROOT / 'out/seg0_c0000000.bin').read_bytes()
    md, out = Cs(CS_ARCH_ARM, CS_MODE_THUMB), []
    for o in range(0x5C0000, 0x700000, 2):
        h1, h2 = struct.unpack_from('<HH', seg, o)
        if (h1 & 0xF800) != 0xF000 or (h2 & 0xD000) != 0xD000:
            continue
        s, j1, j2 = (h1 >> 10) & 1, (h2 >> 13) & 1, (h2 >> 11) & 1
        off = (s << 24) | ((1 ^ (j1 ^ s)) << 23) | ((1 ^ (j2 ^ s)) << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
        if B + o + 4 + off - (s << 25) != 0xC05D5E30:
            continue
        r1 = lo = hi = None
        for i in md.disasm(seg[o - 24:o + 4], B + o - 24):
            if i.mnemonic.startswith('mov') and i.op_str.startswith('r1, #'):
                r1 = int(i.op_str.split('#')[1], 0)
            if i.mnemonic == 'movw' and i.op_str.startswith('r2, #'):
                lo = int(i.op_str.split('#')[1], 0)
            if i.mnemonic == 'movt' and i.op_str.startswith('r2, #'):
                hi = int(i.op_str.split('#')[1], 0)
        out.append((B + o, r1, (hi << 16 | lo) if lo is not None and hi is not None else None))
    return out
