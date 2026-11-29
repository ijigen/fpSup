import sys,struct
img=open('/Users/dido/Developer.localized/SIGMAfp_re/out/MAIN_c0000000.bin','rb').read(); BASE=0xC0000000
targets={int(a,16) for a in sys.argv[1:]}
def s(v,b): return v-(1<<b) if v&(1<<(b-1)) else v
hits=[]
# Thumb-2 BL/BLX (halfword aligned)
for off in range(0,len(img)-4,2):
    h1,h2=struct.unpack_from('<HH',img,off)
    if (h1&0xF800)==0xF000 and (h2&0xD000) in (0xD000,0xC000):
        S_=(h1>>10)&1; imm10=h1&0x3FF; J1=(h2>>13)&1; J2=(h2>>11)&1; imm11=h2&0x7FF
        I1=1-(J1^S_); I2=1-(J2^S_)
        imm=s((S_<<24)|(I1<<23)|(I2<<22)|(imm10<<12)|(imm11<<1),25)
        pc=BASE+off+4
        t=pc+imm if (h2&0x1000) else ((pc&~3)+imm)
        if t in targets or (t|1) in targets: hits.append((BASE+off,'T',t))
# ARM BL/BLX
for off in range(0,len(img)-4,4):
    w,=struct.unpack_from('<I',img,off)
    if (w&0x0F000000)==0x0B000000 and (w>>28)!=0xF:
        t=BASE+off+8+s(w&0xFFFFFF,24)*4
        if t in targets: hits.append((BASE+off,'A',t))
    elif (w>>25)==0x7D:
        t=BASE+off+8+s(w&0xFFFFFF,24)*4+((w>>24)&1)*2
        if t in targets: hits.append((BASE+off,'AX',t))
# literal pointers
for off in range(0,len(img)-4,4):
    w,=struct.unpack_from('<I',img,off)
    if w in targets or (w&~1) in targets: hits.append((BASE+off,'PTR',w))
for h in sorted(hits): print('%08X %-3s -> %08X'%h)
