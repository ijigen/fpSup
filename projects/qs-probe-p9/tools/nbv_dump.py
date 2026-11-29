"""Offline, read-only: the firmware's app-variable table "NBV" (Ver.5.02, out/seg0_c0000000.bin).
    0xC2D8CF40 'NBV\0' v1.0; tag 1 @0xC2D8CF4C = string pool (315,356 B: names + Lua);
    tag 0x60001 @0xC2DD9F28 = u32 n1, u32 n2, n1 x {name, type, init} (12 B), n2 x {trigger, dest, cond, expr} (16 B).
    python3 -B tools/nbv_dump.py QS_SCROLL      -> plain variables and calculated rules whose names contain the text
Located 2026-11-28 for notes/FOOTER_STOCK_SURVEY.md; the field meaning of a rule (trigger/dest/cond/expr) is read from
the data, the firing semantics are not measured."""
import struct, sys
img=open(__import__('pathlib').Path(__file__).resolve().parents[3] / 'out/seg0_c0000000.bin','rb').read()
P=0xc2d8cf4c-0xC0000000+8
def ps(off):
    if off>=315356: return None
    a=P+off; e=img.index(b'\0',a); return img[a:e].decode('utf-8','replace')
o=0xc2dd9f28-0xC0000000
body=img[o+8:o+40424]
n1,n2=struct.unpack_from('>II',body,0)
plain=[struct.unpack_from('>III',body,8+12*i) for i in range(n1)]
cur=8+12*n1
calc=[struct.unpack_from('>IIII',body,cur+16*i) for i in range(n2)]
assert cur+16*n2==len(body), (cur+16*n2, len(body))
if __name__=='__main__':
    pat=sys.argv[1] if len(sys.argv)>1 else ''
    for (nm,t,v) in plain:
        if pat in (ps(nm) or ''): print('VAR', ps(nm), t, v if t!=2 else repr(ps(v)))
    for (a,b,c,d) in calc:
        s=[ps(a),ps(b),ps(c),ps(d)]
        if pat in str(s[0]) or pat in str(s[1]):
            print('RULE trigger', s[0], '-> dest', s[1], '| cond', repr(s[2])[:120], '| expr', repr(s[3])[:300])
