"""UIC_WAY_PLAN T1: field-level decode / encode of the NBU record kinds that are not plug-in property records.
Offline.  Every decoder must consume its record exactly; every encoder must give the same bytes back
(tools/test_uic_roundtrip.py runs both over every stock page).

Layouts (BE).  Sources: [fw] = the firmware's record interpreter reads it this way (tools/uic_tokens.py, unicorn);
[py] = the existing decoders (editor_data.Clip, nbu_format.decode_image_array) that the QS-Share build already
relies on; the interpreter reads only the header of 0x1000A / 0x1000B and skips the rest (parsed later).
  0x10003 object      [fw] tag size n_local n_groups n_children id parent name extra        (9 words)
  0x1000A clip        [fw hdr, py body] tag size w8 n_props w16 owner id, n_props x
                          {count kind c name dim, count x {u16 flag, u32 time, u32 value}}
  0x1000B anim. set   [fw hdr, py body] tag size nA nB nC group owner, nA x {name a b c d, u8 e},
                          nB x {name value, u8 flag, [u32 extra if flag]}, nC x {object clip}, name2, tail
Not decoded here (header + opaque rest): 0x10007 layoutFlexBox, 0x10008 list -- their bodies are parsed after
the interpreter (skip at +28) by code not yet read."""
import struct

T_OBJECT, T_CLIP, T_GROUP = 0x10003, 0x1000A, 0x1000B


class R:
    def __init__(self, b, at=0):
        self.b, self.at = b, at

    def w(self):
        v = struct.unpack_from('>I', self.b, self.at)[0]
        self.at += 4
        return v

    def h(self):
        v = struct.unpack_from('>H', self.b, self.at)[0]
        self.at += 2
        return v

    def u8(self):
        v = self.b[self.at]
        self.at += 1
        return v


def _done(r, kind):
    if r.at != len(r.b):
        raise ValueError(f'{kind}: decoded {r.at} of {len(r.b)} bytes')


def dec_object(b):
    r = R(b)
    keys = ('tag', 'size', 'n_local', 'n_groups', 'n_children', 'id', 'parent', 'name', 'extra')
    d = {k: r.w() for k in keys}
    _done(r, 'object')
    return d


def enc_object(d):
    return struct.pack('>9I', *(d[k] for k in ('tag', 'size', 'n_local', 'n_groups', 'n_children', 'id', 'parent',
                                               'name', 'extra')))


def dec_clip(b):
    r = R(b)
    d = {'tag': r.w(), 'size': r.w(), 'w8': r.w()}
    n = r.w()
    d.update(w16=r.w(), owner=r.w(), id=r.w(), props=[])
    for _ in range(n):
        p = {'count': r.w(), 'kind': r.w(), 'c': r.w(), 'name': r.w(), 'dim': r.w()}
        p['keys'] = [(r.h(), r.w(), r.w()) for _ in range(p['count'])]
        d['props'].append(p)
    _done(r, 'clip')
    return d


def enc_clip(d):
    out = struct.pack('>7I', d['tag'], d['size'], d['w8'], len(d['props']), d['w16'], d['owner'], d['id'])
    for p in d['props']:
        out += struct.pack('>5I', len(p['keys']), p['kind'], p['c'], p['name'], p['dim'])
        out += b''.join(struct.pack('>HII', *k) for k in p['keys'])
    return _sized(out)


def dec_group(b, version=0x01090000):
    r = R(b)
    d = {'tag': r.w(), 'size': r.w()}
    na, nb, nc = r.w(), r.w(), r.w()
    d.update(group=r.w(), owner=r.w(), entries=[], extras=[], pairs=[])
    for _ in range(na):
        d['entries'].append({'name': r.w(), 'a': r.w(), 'b': r.w(), 'c': r.w(), 'd': r.w(), 'e': r.u8()})
    for _ in range(nb):
        x = {'name': r.w(), 'value': r.w(), 'flag': r.u8()}
        x['extra'] = r.w() if x['flag'] else None
        d['extras'].append(x)
    d['pairs'] = [(r.w(), r.w()) for _ in range(nc)]
    d['name2'], d['tail'] = r.w(), r.w()
    _done(r, 'group')
    return d


def enc_group(d):
    out = struct.pack('>7I', d['tag'], d['size'], len(d['entries']), len(d['extras']), len(d['pairs']),
                      d['group'], d['owner'])
    for e in d['entries']:
        out += struct.pack('>5IB', e['name'], e['a'], e['b'], e['c'], e['d'], e['e'])
    for x in d['extras']:
        out += struct.pack('>IIB', x['name'], x['value'], x['flag'])
        if x['flag']:
            out += struct.pack('>I', x['extra'])
    out += b''.join(struct.pack('>II', *p) for p in d['pairs'])
    out += struct.pack('>II', d['name2'], d['tail'])
    return _sized(out)


def _sized(out):
    out = bytearray(out)
    struct.pack_into('>I', out, 4, len(out))
    return bytes(out)


CODECS = {T_OBJECT: (dec_object, enc_object), T_CLIP: (dec_clip, enc_clip), T_GROUP: (dec_group, enc_group)}


def page_bytes(name):
    """(address, bytes) of a resource set.  editor_data.page_bytes sizes a set by the next set's address, so it
    fails on the last one ('still'); here the last set runs to its own terminator record FFFFFFFF 00000008."""
    import editor_data as E
    try:
        a, _off, data = E.page_bytes(name)
        return a, data
    except ValueError:
        import json
        sets = json.loads(E.O.SETS.read_text())['sets']
        a = int(next(s for s in sets if s['name'] == name)['address'], 16)
        img, o = E.O.image(), a - 0xC0000000
        at = o
        while True:
            tag, size = struct.unpack_from('>II', img, at)
            at += size
            if tag == 0xFFFFFFFF:
                return a, img[o:at]
            if size < 8 or at - o > 0x1000000:
                raise ValueError(f'{name}: no terminator')


# 0x10002 allocation header [fw: FUN_c05e6400 case 1, version >= 0x1060000; every word is read]
#   objects, second, n1, n1 x {class name, count}, n2, n2 x {a, b, c}, n3, n3 x {w}, n4, n4 x {w}, n5, n5 x {w}
# The interpreter only SUMS these into the arena size:
#   sum(count_i * sizeof(class_i)) + sum(a*0x38 + 0xA0 + b*0x4C + c*8) + sum(w3*0x24) + sum(w4*0x38 + 0x20)
#   + sum(w5*0x20) + second*0x160 + objects*0x128 + sum(count_i)*4 - 4 + n2*4
T_ALLOC = 0x10002


def dec_alloc(b):
    r = R(b)
    d = {'tag': r.w(), 'size': r.w(), 'objects': r.w(), 'second': r.w()}
    d['classes'] = [(r.w(), r.w()) for _ in range(r.w())]
    d['s2'] = [(r.w(), r.w(), r.w()) for _ in range(r.w())]
    d['s3'] = [r.w() for _ in range(r.w())]
    d['s4'] = [r.w() for _ in range(r.w())]
    d['s5'] = [r.w() for _ in range(r.w())]
    _done(r, 'alloc')
    return d


def enc_alloc(d):
    w = [d['tag'], d['size'], d['objects'], d['second'], len(d['classes'])]
    for c in d['classes']:
        w += list(c)
    w.append(len(d['s2']))
    for e in d['s2']:
        w += list(e)
    for k in ('s3', 's4', 's5'):
        w += [len(d[k])] + d[k]
    return _sized(struct.pack('>%dI' % len(w), *w))


CODECS[T_ALLOC] = (dec_alloc, enc_alloc)


# 0x10007 layoutFlexBox [fw hdr: 7 words then skip at +28; body: py, 211/211 records end exactly]
#   7 header words, 37 bytes of a fixed prefix (not decoded; same length in every record, a 1.0f at +53),
#   then one mask word + the layoutFlexBox properties (descriptor 0xC2E03DA4, 5 declared at 0xC0600D90).
T_LAYOUT = 0x10007
LAYOUT_PREFIX = 37


def _layout_schema():
    import uic_schema as US
    return US.schemas()['layoutFlexBox'] if 'layoutFlexBox' in US.schemas() else None


def dec_layout(b):
    import qs_page_data as QP
    sch = _layout_schema()
    r = R(b)
    d = {'hdr': [r.w() for _ in range(7)], 'prefix': bytes(b[28:28 + LAYOUT_PREFIX])}
    r.at = 28 + LAYOUT_PREFIX
    mask = r.w()
    d['mask'], d['props'] = mask, {}
    for i, p in enumerate(sch):
        if (mask >> i) & 1:
            w = QP.WIDTH[p['kind']]
            d['props'][p['name']] = bytes(b[r.at:r.at + w])
            r.at += w
    _done(r, 'layoutFlexBox')
    return d


def enc_layout(d):
    sch = _layout_schema()
    out = struct.pack('>7I', *d['hdr']) + d['prefix'] + struct.pack('>I', d['mask'])
    for i, p in enumerate(sch):
        if (d['mask'] >> i) & 1:
            out += d['props'][p['name']]
    return _sized(out)


CODECS[T_LAYOUT] = (dec_layout, enc_layout)


# 0x10008 list [fw hdr: 7 words then skip at +28; body: py, 164/164 records = 77 + 20n + 12 bytes]
#   7 header words, the same 37-byte prefix as layoutFlexBox, u32 +65 (the ListItem template, per the
#   fp-native-ui skill 2026-11-03 LUT note), u32 +69 n, u32 +73, n x 5 words (first word = object id), 3 tail words.
T_LIST = 0x10008


def dec_list(b):
    r = R(b)
    d = {'hdr': [r.w() for _ in range(7)], 'prefix': bytes(b[28:65])}
    r.at = 65
    d['item'], n, d['w73'] = r.w(), r.w(), r.w()
    d['rows'] = [[r.w() for _ in range(5)] for _ in range(n)]
    d['tail'] = [r.w() for _ in range(3)]
    _done(r, 'list')
    return d


def enc_list(d):
    w = struct.pack('>7I', *d['hdr']) + d['prefix'] + struct.pack('>3I', d['item'], len(d['rows']), d['w73'])
    w += b''.join(struct.pack('>5I', *row) for row in d['rows']) + struct.pack('>3I', *d['tail'])
    return _sized(w)


CODECS[T_LIST] = (dec_list, enc_list)
