/* The active LUT on the camera's own ISP: Live View, and -- the user's choice
 * (2026-11-04) -- MOV and JPG too.  The DNGs keep the stock tags.
 *
 * Measured on the camera (projects/lut-sup/validation/20261103-lv-isp-01..05):
 * COLOR OFF's pipeline is c (white-balanced camera RGB, tone index / 1918)
 * -> RGBLMAT group 1 (root+0x10, luma) and group 2 (root+0x08, chroma), each
 * one 3x3 entry per colour mode, Q9 in table order R(R,G,B) G(G,R,B) B(B,R,G)
 * -> three 2048-point tone tables (root+0x70 base, root+0x48 three-channel list)
 * -> the 601 luma of the group-1 path with the chroma of the group-2 path.
 * The same 3x3 in both groups is a plain tone(M.c); five live frames matched
 * that model to 0.2 / 0.35 code, the ARRI Classic cube to dE 0.88.
 *
 * lvb_fit() makes M and the tables from render() (the cube as the monitor
 * shows it), the algorithm of projects/lut-sup/probes/lv_fit.py fit_isp in
 * integers: tone = the neutral axis; M = per row an inverse-curve weighted
 * least squares, then Gauss-Newton.  Only the OFF (0x24) entries of copies of
 * the stock tables change, and the root words point at the copies while a
 * LUT row of the COLOR list (= stock OFF + the active row, COL-Share) is active.
 * Since 2026-11-07 the root words are COL-Share's (fpSup/colshare, Bei §9.1): we hand
 * it each row's record (struct cols_rec) and it writes them, from the setter too.
 *
 * DNG: MakerNote 0x124 reads root+0x08 through FUN_c02d5df0 in FUN_c02c5440
 * (site LVB_S124), 0x12D picks its tone slot through FUN_c02d2f40 in
 * FUN_c02c5df0 (site LVB_S12D); both functions are reached only from those two
 * MakerNote producers.  While ours are in, the first returns a root whose
 * +0x08 is stock and the second answers OFF as stock does (base 82 + contrast,
 * one channel) without touching FUN_c02cf490's cache.  MakerNote 0x34 (camera,
 * 2026-11-04: it carried the LUT's matrix) reads the PQ object's live block through
 * FUN_c02d3a90 in FUN_c02cc130 (LVB_S34; the DNG writers' and two more callers):
 * a copy whose 9-word sets equal to ours are the stock OFF identity.
 *
 * No set per row (Bei 2026-11-10, "沒用掉的東西不要佔用記憶體"): at most two sets (~26 KB each), borrowed from the
 * allocator (borrow.c): the active (picked) row's (s->b_set, made at the pick from its .JFT, or fitted) and, while
 * the COLOR menu is open, the one under the cursor (s->b_prev, lvb_preview: COL-Share's v3 preview() after each
 * cursor step -- read the row's .JFT, build, set_record: the row shows its LUT at once, as before 11-10).  The
 * cursor leaving a previewed row gives its set back; the close's pick keeps the previewed set as the active one.
 * Every other row's record is the stock one.  A row with no current .JFT (its strength moved since the conversion)
 * is not fitted at the cursor (seconds): stock until it is picked.  While recording: no preview (no file read);
 * a row shows its set if one is held (the active row, the last previewed one), else stock; a pick waits for the
 * take's end (COL-Share defers it, library_busy refuses any borrow).
 *
 * No division instruction and no EABI helpers here: lvb_udivq does the divides. */
#define LVB_ROOT      0xC2F1A064u
#define LVB_P08       (LVB_ROOT + 0x08u)
#define LVB_P10       (LVB_ROOT + 0x10u)
#define LVB_P48       (LVB_ROOT + 0x48u)
#define LVB_P70       (LVB_ROOT + 0x70u)
#define LVB_T08       0xC0B39CC8u           /* stock {table, count} at each root word */
#define LVB_N08       35u
#define LVB_T10       0xC0B3A010u
#define LVB_N10       34u
#define LVB_T48       0xC0B3AAECu
#define LVB_N48       12u
#define LVB_T70       0xC0B3D670u
#define LVB_N70       36u
#define LVB_CURVES    0xC0971114u           /* curve list: *(+idx*8+4) = table */
#define LVB_KEY       0xC2F19D44u           /* FUN_c02d29e0 ctx0 cache key */
#define LVB_KEY1      0xC2F19D48u           /* ... ctx1's (stills): 11-05 JPEGs kept the previous LUT's tone */
#define LVB_CACHE3    0xC3414D14u           /* FUN_c02cf490's last mode */
#define LVB_CONTRAST  0xC02D25E8u           /* FUN_c02d25e8: {key, value} lookup */
#define LVB_GETTONE   0xC02D2F40u
#define LVB_S124      0xC02C5450u           /* bl FUN_c02d5df0 */
#define LVB_W124      0xEB004266u
#define LVB_S12D      0xC02C5E18u           /* bl FUN_c02d2f40 */
#define LVB_W12D      0xEB003448u
#define LVB_S34       0xC02CC1A0u           /* bl FUN_c02d3a90 in FUN_c02cc130 (MakerNote 0x34) */
#define LVB_W34       0xEB001E3Au
#define LVB_LIVE      0xC02D3A90u           /* PQ object -> its live parameter block (+0x1C / +0x110) */
#define LVB_LIVE_N    0x3Du                 /* words the block holds (FUN_c02d3aa0) */
#define LVB_OFF       0x24u
#define LVB_OFF_BASE  82u
#define LVB_REC       0x18u
#define LVB_WHITE     1918
#define LVB_N         2048u
#define LVB_TMAX      8190
#define LVB_GRID      11u
#define LVB_S         (LVB_GRID * LVB_GRID * LVB_GRID)
#define LVB_Q9        512
#define LVB_CAP       0x400u                /* the resident part (struct lvb_mem); build_sup.LVB_CAP (was 0x1D000: 4 sets) */
/* the joint-fit tables (jft.py, native/jfit.c): YCMAT root+0x28 (RAM .data, filled at boot), CEQ root+0x50,
 * the YGAM writer FUN_c010a160 (Thumb entry hooked: our words after it, ctx 0 only), MakerNote 0x129's root
 * read FUN_c02c55a0 -> FUN_c02d5df0 at 0xC02C55B4 (FUN_c02d2818 indexes root+0x28 there) */
#define LVB_P28       (LVB_ROOT + 0x28u)
#define LVB_T28       0xC2F1AAE8u
#define LVB_N28       35u
#define LVB_R28       0x14u
#define LVB_P50       (LVB_ROOT + 0x50u)
#define LVB_T50       0xC0B3AB1Cu
#define LVB_N50       36u
#define LVB_R50       0x124u
#define LVB_S129      0xC02C55B4u
#define LVB_W129      0xEB00420Du
#define LVB_YGW       0xC010A160u           /* FUN_c010a160, Thumb: push {r4-r7}; mov r4, r0 */
#define LVB_YGW_W     0x4604B4F0u
#define LVB_YG_SHADOW 0x30212140u           /* + (&DAT_c07d4360)[ctx] */
#define LVB_CTXBASE   0xC07D4360u
#define LVB_ROOTW     36u                   /* root words the DNG copy holds (+0x00..+0x8C) */
#define JFT_MAGIC     0x3154464Au           /* 'JFT1' (jft.py) */
#define JFT_BYTES     (64u + 12580u)      /* = jft.HEADER + jft.PAYLOAD (v5: + m1, 20 bytes; v6: + the CKNEE, 16; older are shorter) */
#define JFT_PAY_M1    12544u              /* the payload's m1 (9 x i16 + 2 pad, v5), after the v4 payload (jfit.c JF_PAY_M1) */
#define JFT_PAY_KN    12564u              /* the payload's CKNEE block (v6, jfit.c JF_PAY_KN): u32 on (0 / 1), then the 12 bytes
                                           * of the PQ table record's +4 .. +15 (lvb_knee) */
#define JFT_JFIT      8u                  /* jft.JFIT_VERSION, header +40: the fit that made the file (2026-11-07: v2 =
                                           * jfit.c jf_fit_direct "direct10+144", v3 = "xlm10+144": jf_fit 2 x 20, then
                                           * jf_fit_direct 10 from the cheaper; 11-10: v4 = v3 + the CEQ hue order --
                                           * a v3 file may hold a decreasing hue pair, magenta in greens on camera;
                                           * 11-11: v5 = v4 + the untied refine, M1 (set 1, root+0x10) its own table
                                           * at the payload's end; v6 = v5 + the CKNEE; v7 = v6 with the slope read / 16, not / 19); any other = stale, converted again */
/* The chart block (Bei 2026-11-07, conv.c conv_seal; jft.py CHART_*): appended after the 64 + payload the header's
 * +12 counts, so a v2 file without it stays valid and the ISP read (lvb_jft: the first JFT_BYTES) never sees it.
 *   +0 'JFC1', +4 JFC_BYTES, +8 the match %, +12 the core's fnv (header +56), +16 48 x 0xRRGGBBAA (LC_P00..47:
 *   patch p's target then its fit, the 0 EV ColorChecker as the conversion's overlay left it), +208 fnv1a(+0..+207) */
#define JFC_MAGIC     0x3143464Au           /* 'JFC1' */
#define JFC_BYTES     212u
#define JFT_FILE      (JFT_BYTES + JFC_BYTES)  /* a file with its chart block: what conv.c writes since 11-07 */
#define LVB_MAGIC     0x3142564Cu           /* "LVB1" */
/* CKNEE (JFIT v6; research/imaging-hw/isp-colour-blocks-20260927/blocks-20261104/cknee-write-point.md §4.1, candidate A;
 * the values camera-read 2026-11-11).  No hook: the three PQ parameter objects (Acq = JPG / ctx1, Monit = STILL LV, Movie
 * = CINE LV and MOV / ctx0) each read a table {pointer, count} of 16-byte records ({u32 ISO threshold, then the 12 bytes
 * c010c6c8 parses}) and desc 0x1F's en / up bytes; with en 0 (stock) the ISP gets knee 0x1FF / slope 0x10 = no knee.
 * Ours: the pointers at our own resident record (thr 0), en 1, and up 1 for Monit / Movie (their periodic post rewrites
 * it, so a change shows in LV within a cycle).  Only the four words 10C0/C8/D0/D8; never the second group (10C4..DC). */
#define LVB_KN_ACQ    0xC0B38B84u           /* Acq {table, count}: stock {0xC0B39078, 1} */
#define LVB_KN_MON    0xC0B3F094u           /* Monit: stock {0xC3424E48, 1} */
#define LVB_KN_MOV    0xC0B3F8F4u           /* Movie: stock {0xC34251F0, 1} */
#define LVB_KE_ACQ    0xC0B39B04u           /* desc 0x1F's word +4: en, +5: up, +6 / +7 0 -- stock 0 (Acq's up stays 0: its
                                             * write is forced on every still) */
#define LVB_KE_MON    0xC0B3F6C0u
#define LVB_KE_MOV    0xC0B3FEF8u
#define LVB_KN_MAGIC  0x31454E4Bu           /* "KNE1" */
#define LVB_KN_HOLD   2000u                 /* ms after en goes 0 that up stays 1 (the periodic post writes the stock knee
                                             * into ctx0 meanwhile, ~1 s), before the pointers go back and up goes 0 */
#define LVB_MS        0xC002B920u           /* ms since boot (conv.c MS_CLOCK) */

/* 0.1.6test (Bei 2026-11-30): each set holds its curve table G (tone, from the .JFT or the fit) and, when the big area
 * could be borrowed, nine more after the struct -- the ten tables T_k[i] = G(min(i D_k / axis, 2047)) for D_k = 1, 1.25,
 * 1.6, 2, 2.5, 3.2, 4, 5, 6.4, 8 (lvb_tables; jft.range_tables the host twin).  lvb_dg_stub points the 33 slots at T_k
 * for the firmware's own digital gain (RAW_CORR's, before the hook makes it 1x) while the gain rule is on, at T_0 (D 1:
 * the firmware's RAW_CORR did the gain) otherwise, and clears the ctx0 tone key -- the stock PQ path reloads, as for
 * RAW-View's per-ISO tables.  axis 1 (today's): G = T_0; axis 8 (the cube reaches past CMAX): G = T_9.
 * A set borrowed without the nine (the area refused): G alone, never switched (axis 1: today's table; axis 8: D 8's). */
#define LVB_NTAB      10u
#define LVB_AXIS_WIDE 8u
#define LVB_TABB      (3u * LVB_N * 2u)     /* one table: 3 channels x 2048 u16 */
#define LVB_EXTRA     ((LVB_NTAB - 1u) * LVB_TABB)
/* 0.2.2test (WINDOW_STAGE2_PLAN.md 1, step 2): the ten tables are slots, each tagged with the firmware digital gain D (Q10)
 * it is exact for and the roles it serves -- LV (bank 0, standby) and / or OUT (bank 0 while recording, the stills' two
 * JPEG passes).  lvb_dg_stub takes the slot whose tag is D | role, else the nearest D (and records the miss); the writer
 * (the UI thread while a set is made, the worker -- conv.c conv_task, woken every LVB_WIN_MS -- after) puts the exact
 * table of a missed / wanted D into a slot the stub does not show, then tags it.  A set starts with 0.2.1test's ten
 * (D 1, 1.25 .. 8): nothing is less exact than before.  Slot 0 is the m = 1 table (the gain rule off: the firmware's
 * RAW_CORR did the gain), never rewritten; on axis 8 slot 9 is G itself (D 8), never rewritten either. */
#define LVB_ROLE_LV   0x10000u
#define LVB_ROLE_OUT  0x20000u
#define LVB_WIN_MS    100                   /* the worker's sleep between two looks (conv.c conv_task) */
struct lvb_gsel {                           /* what lvb_dg_stub reads in a set (offsets in its asm): +0 .. +131 */
    u32 cur;                                /* +0: the slot k the 33 slots point at */
    u32 ntab;                               /* +4: 10, or 1 (G alone) */
    u32 slots;                              /* +8: lvb_slots(S): 33 {0, table} */
    u32 tab[LVB_NTAB];                      /* +12: slot k's table (channel 0; 1, 2 at +0x1000, +0x2000) */
    u32 tag[LVB_NTAB];                      /* +52: D (Q10, 16 bits) | LVB_ROLE_*; 0 = not to be taken (being written) */
    u32 used[LVB_NTAB];                     /* +92: gn.tick at the stub's last pick of the slot (the writer's LRU) */
    /* the writer's alone (the stub never reads them) */
    u32 mq[LVB_NTAB];                       /* slot k's multiplier, Q16: T[i] = G(min(i, cap) m / axis) */
    u32 cap[LVB_NTAB];                      /* its index cap (LVB_N - 1: none) */
    u32 pin;                                /* bit k: slot k is never rewritten */
    u32 shift, axis, g;                     /* the set's hardware shift, axis (1 / 8) and G (S->tone: the source) */
    i32 win;                                /* 0.2.3test: the window setting 0 .. -5 (0.2.2test: always 0) */
};
struct lvb_set {
    u16 tone[3][LVB_N];                     /* read by the ISP: written, then publish() */
    u32 slots_raw[2u * 33u + 2u];           /* 33 {0, table}; the used start is = 4 (mod 8) */
    u32 modes[2u * LVB_N70];
    u8 mat10[LVB_N10 * LVB_REC], mat08[LVB_N08 * LVB_REC];
    i32 mat[9];                             /* set 2 (root+0x08, the chroma): table order, Q9 */
    i32 mat1[9];                            /* set 1 (root+0x10, the luma): = mat unless a v5 .JFT unties it (11-11) */
    u32 shift, keyed, ok, key[7];           /* key: library index, sha[0..7], color, gamma, amount, matrix */
    struct cols_rec crec;                   /* COL-Share's record: +10 +08 +28 +50 +70 +48 +4C, in that order */
    u32 jft, jstats[3];                     /* 1 = from a .JFT; its dE mean/p95/max x100 ("還原度") */
    u32 knee, krec[4], kpad[3];             /* JFIT v6: 1 = the file's CKNEE on; its 16-byte PQ record (thr 0, the file's codes);
                                             * copied to lvb_mem's resident one when shown (lvb_knee: a set is given back) */
    u32 ygam[18];                           /* the YGAM words (jft only) */
    u8 ycm[LVB_N28 * LVB_R28];              /* YCMAT copy, OFF record ours */
    u8 ceq[LVB_N50 * LVB_R50];              /* CEQ copy, OFF TGT ours */
    u32 axis;                               /* 0.1.6test: 1, or LVB_AXIS_WIDE (the .JFT's, or the fit's lvb_axis) */
    struct lvb_gsel gs;
    u32 pad2[13];
};
_Static_assert(sizeof(struct lvb_set) % 32u == 0, "lvb_set keeps the tone tables aligned");

/* LUT 0.1.5test: on CinemaDNG 12-bit with a LUT set shown, the RAW-View gain rule (projects/rawview/build/
 * rv_resident.S stub_gs / stub_dg, COLS; README「增益 hook 設計」): the standby gain state 0 becomes 7 (12-bit
 * recording's analog / digital split) and bank 0's final RAW_CORR digital gain 1x, so the sensor's saturation is
 * tone index 1918 = the cube's 1.0 (stock clips at 1/1.067 of it).  Tone tables, the conversion, .JFT: unchanged.
 *   site A 0xC0313244 `ldr r2, [r5, #0xc]` (FUN_c03131e0; r0 r1 r3 ip free, sp 8-aligned) -> lvb_gs_stub
 *   site B 0xC032F728 `ldr r6, [ip]` (RAW_CORR Q10; r0..r3 free, ip the input, sp NOT 8-aligned: leaf) -> lvb_dg_stub
 * Each through a cave veneer `ldr r0, [pc]; ldr pc, [pc]; &M->gn; stub`.  eff (lvb_gs_stub, standby only, every
 * FUN_c03131e0 run -- the next run after a change, as RAW-View) = root+0x08 is one of our two sets' (p08[]: lvb_cur's
 * test, lvb_gain_sync) && the camera's runtime state says CINE standby (0.1.18test: CameraMgr's applied copy and
 * LiveViewModeMgr's key, not the menu settings bank; 0.1.19test: any CINE format, not CinemaDNG 12-bit alone -- see the
 * stubs) && the PQ manager's last command not playback / develop (0xB..0xD).  B: eff == 1 && bank 0 && not playback -> 0x400.  Claimed SL_EXCL; a refusal (RAW-View holds
 * them) or a site that is not stock leaves both stock: gain_result says why, the rest of LUT runs as before. */
struct lvb_gain {
    u32 magic;                              /* LVB_GN_MAGIC once the two sites are ours */
    u32 eff;                                /* +4: lvb_gs_stub's last standby answer (B reads it) */
    u32 p08[2];                             /* +8 / +12: the held set's and the preview set's mat08, 0 = none */
    u32 na, nb;                             /* +16 / +20: times A gave 7 / B gave 1x (host / tests) */
    u32 sel[2];                             /* +24 / +28: &set->gs of p08[0] / p08[1]'s set (0.1.6test) */
    u32 draw;                               /* +32: the last bank-0 digital gain the firmware made (Q10, before B) */
    u32 nsw;                                /* +36: table switches */
    /* 0.2.2test (B writes them; the writer reads) */
    u32 sb;                                 /* +40: the last standby (role LV) D -- the worker's D_lv */
    u32 cal[2][2];                          /* +44: self-calibration, per eff (CINE, STILL): {sb, D} at the last OUT pass */
    u32 miss, miss_sel, nmiss;              /* +60: the last key no slot had (D | role), the set's gsel; count */
    u32 best, bestd;                        /* +72: B's scratch (the nearest slot so far, its |D - tag|) */
    u32 tick;                               /* +80: B's picks (the slots' used[] stamps) */
    u32 role;                               /* +84: B's scratch: this pass's role */
    u32 busy;                               /* +88: the gsel the worker is writing (lvb_win_tick; lvb_retire waits on it) */
    u32 nwin, nwake, nstuck;                /* +92: tables the writer made; worker looks; sets lvb_retire could not give back */
    /* 0.2.5test (Bei 2026-12-11; WINDOW_DOUT_PREDICT_RE.md 上機): the output's D predicted in standby (lvb_predict, the worker) */
    u32 pst;                                /* +104: the gain state the prediction is for: 1 STILL, 3 MOV; 0 none */
    u32 pd;                                 /* +108: the predicted D_out, Q10 (0 = none) */
    u32 piso, pseen;                        /* +112: the last ISO read and its state (two equal reads in a row adopt it) */
    u32 pcalls, padopt, pmis;               /* +120: predictions made; tables made with one; disagreements with the calibration */
    u32 pmis_cal, pmis_pred;                /* +132: the last disagreement: the self-calibration's D, the prediction's (Q10) */
    u32 pskip;                              /* +140: why not now: 1 not STILL / MOV standby, 2 a guard, 3 the state override,
                                             * 4 a forced rel, 5 the ISO not yet read twice the same, 6 D out of range; 0 predicted */
};
#define LVB_GN_MAGIC  0x314E4147u           /* "GAN1" */
#define LVB_GS_SITE   0xC0313244u
#define LVB_GS_W      0xE595200Cu           /* ldr r2, [r5, #0xc] */
#define LVB_DG_SITE   0xC032F728u
#define LVB_DG_W      0xE59C6000u           /* ldr r6, [ip] */
#define VENEER_R0     0xE59F0000u           /* ldr r0, [pc] */

/* The lvb region of the block (cfg->lvb_off): what the ISP / DNG hooks read at any time.  The set and a
 * .JFT being read (s->b_jbuf, lvb_jbuf) are borrowed. */
struct lvb_mem {
    u32 list48[LVB_N48 + 1u];
    u32 shadow[LVB_ROOTW];                  /* the root 0x124 / 0x129 see: the stock root as at the entry */
    struct cols_rec stock;                  /* the stock values: every row that is not the shown one */
    char jpath[48];
    u32 live[LVB_LIVE_N];                   /* the live block 0x34 sees: our matrix sets stock */
    struct {                                /* JFIT v6: the CKNEE (lvb_knee), resident: the PQ objects may read the record
                                             * at any time, and a borrowed set goes back */
        u32 magic, claimed;                 /* LVB_KN_MAGIC; 1 = the 9 words are ours (lvb_install) */
        u32 on, pend, buf, t_off;           /* on: en 1, the pointers at rec[buf]; pend: en 0 since t_off, pointers and up
                                             * still ours (LVB_KN_HOLD) */
        u32 rec[2][4];                      /* the record the ISP reads; a new one goes into the other */
        u32 enables, switches, offs, restores;   /* counts (tests) */
    } kn;
    struct lvb_gain gn;                     /* 0.1.5test: the RAW-View gain rule (lvb_gs_stub / lvb_dg_stub read it) */
    struct cols_gain gx;                    /* 0.2.8test: the two stubs, handed to COL-Share (api v4 gain()) */
};
_Static_assert(sizeof(struct lvb_mem) <= LVB_CAP, "lvb region");
/* lvb_fit's samples: borrowed for a fit (borrow.c, s->b_fit), never resident (2026-11-07) */
struct lvb_fitmem {
    i32 curve[3][LVB_N];                    /* the fitted curves, Q20 code (monotone) */
    i32 x[LVB_S][3], y[LVB_S][3];           /* samples: camera RGB, target code (Q20) */
    i32 w[LVB_S];                           /* weight, Q16 */
};

static u32 lvb_rd(u32 a) { return *(volatile const u32 *)(uintptr_t)a; }
static void lvb_wr(u32 a, u32 v) { *(volatile u32 *)(uintptr_t)a = v; }
/* the CKNEE's words (JFIT v6, lvb_knee): {table, count}, its stock table, desc 0x1F's en / up word -- Acq, Monit, Movie */
static u32 lvb_kptr(u32 i) { return i == 0u ? LVB_KN_ACQ : i == 1u ? LVB_KN_MON : LVB_KN_MOV; }
static u32 lvb_kstock(u32 i) { return i == 0u ? 0xC0B39078u : i == 1u ? 0xC3424E48u : 0xC34251F0u; }
static u32 lvb_kdesc(u32 i) { return i == 0u ? LVB_KE_ACQ : i == 1u ? LVB_KE_MON : LVB_KE_MOV; }
static void lvb_kb(u32 a, u32 v) { if (*(volatile const u8 *)(uintptr_t)a != (u8)v) *(volatile u8 *)(uintptr_t)a = (u8)v; }
static void lvb_kw(u32 a, u32 v) { if (lvb_rd(a) != v) lvb_wr(a, v); }   /* (a sync that changes nothing writes nothing) */

static struct lvb_mem *lvb_mem(struct lut4_state *s) {
    return s->cfg->lvb_off ? (struct lvb_mem *)((u8 *)s->block + s->cfg->lvb_off) : 0;
}
static struct lvb_set *lvb_held(struct lut4_state *s) { return s->b_set.raw ? (struct lvb_set *)(void *)s->b_set.p : 0; }
/* a .JFT's bytes: borrowed for the read, back right after (lvb_jbuf_done) */
static u8 *lvb_jbuf(struct lut4_state *s) { return lut_borrow(s, &s->b_jbuf, JFT_FILE); }
static void lvb_jbuf_done(struct lut4_state *s) { lut_return(s, &s->b_jbuf); }
static u32 *lvb_slots(struct lvb_set *m) {
    u32 *p = m->slots_raw;
    return ((uintptr_t)p & 7u) == 4u ? p : p + 1;
}

/* ours: matrices, YCMAT, CEQ, base (still one channel), then the list -- clist_stub_mc's order; COL-Share
 * puts stock back in reverse (the list's count before its pointer: never 13 entries on the stock 12) */
static void lvb_rec(struct cols_rec *r, u32 p10, u32 p08, u32 p28, u32 p50, u32 p70, u32 p48, u32 n48) {
    r->w[0].off = 0x10u; r->w[0].val = p10; r->w[1].off = 0x08u; r->w[1].val = p08;
    r->w[2].off = 0x28u; r->w[2].val = p28; r->w[3].off = 0x50u; r->w[3].val = p50;
    r->w[4].off = 0x70u; r->w[4].val = p70; r->w[5].off = 0x48u; r->w[5].val = p48;
    r->w[6].off = 0x4Cu; r->w[6].val = n48;
    for (u32 k = 0; k < 7u; k++) r->w[k]._r = 0;
    r->n = 7u;
}
/* (n << frac) / d, n >= 0, d > 0, n < d << 31 (restoring division) */
static u64 lvb_udivq(u64 n, u64 d, u32 frac) {
    u64 q = 0, r = 0;
    for (u32 i = 64u; i--;) {
        r = r << 1 | (n >> i & 1u); q <<= 1;
        if (r >= d) { r -= d; q |= 1u; }
    }
    for (u32 i = 0; i < frac; i++) {
        r <<= 1; q <<= 1;
        if (r >= d) { r -= d; q |= 1u; }
    }
    return q;
}
static i64 lvb_divq(i64 n, i64 d, u32 frac) {
    u32 neg = (n < 0) != (d < 0);
    u64 q = lvb_udivq(n < 0 ? (u64)-n : (u64)n, d < 0 ? (u64)-d : (u64)d, frac);
    return neg ? -(i64)q : (i64)q;
}

/* camera RGB (Q20) -> XYZ D65 (Q20), by the entry's Color matrix (2026-11-24: until then always Standard's, whatever
 * the setting -- so a cube made on OFF material, which Resolve decodes with the OFF matrices the DNG carries, came out
 * about a fifth more saturated on the camera; projects/lut-sup/validation/20261124-resolve-ref).
 *   Standard  rv_color.cam_to_709() then 709 -> XYZ (lv_fit.C2R, M709): the non-OFF base matrix at D65
 *   OFF       709 -> XYZ alone: the OFF base matrix at D65 is the Rec.709 primaries (camera RGB = linear Rec.709)
 *   Custom    the author's D65 matrix (XYZ -> camera, e->cm[1]) the same way: (cm . M709) with each row summing to 1,
 *             inverted, then 709 -> XYZ (lv_fit.camera_to_709)
 * One matrix per conversion: Resolve moves between the A and D65 matrices with the white balance, this does not. */
/* (no constant tables in this file: the block is position-independent and has no data relocations -- values are set in code) */
static void lvb_c2x_std(i32 *m) {
    m[0] = 570889; m[1] = 124374; m[2] = 301362; m[3] = 238996; m[4] = 755001; m[5] = 54578; m[6] = 76447; m[7] = -296584; m[8] = 1362098;
}
static void lvb_c2x_off(i32 *m) {                       /* linear 709 -> XYZ D65, Q20 */
    m[0] = 432423; m[1] = 374954; m[2] = 189248; m[3] = 222968; m[4] = 749909; m[5] = 75699; m[6] = 20270; m[7] = 124985; m[8] = 996705;
}
static int lvb_c2x_custom(const i32 *cm, i32 *out) {
    i32 q[9]; float X[9], a[9], v[9];
    lvb_c2x_off(q);
    for (u32 k = 0; k < 9u; k++) X[k] = (float)q[k] * 9.5367431640625e-07f;
    for (u32 r = 0; r < 3u; r++) {
        float sum = 0;
        for (u32 c = 0; c < 3u; c++) {
            float x = 0;
            for (u32 k = 0; k < 3u; k++) x += (float)cm[3u * r + k] * 9.5367431640625e-07f * X[3u * k + c];
            a[3u * r + c] = x; sum += x;
        }
        if (sum > -1e-4f && sum < 1e-4f) return 0;
        for (u32 c = 0; c < 3u; c++) a[3u * r + c] /= sum;
    }
    float d = a[0] * (a[4] * a[8] - a[5] * a[7]) - a[1] * (a[3] * a[8] - a[5] * a[6]) + a[2] * (a[3] * a[7] - a[4] * a[6]);
    if (d > -1e-4f && d < 1e-4f) return 0;
    v[0] = (a[4] * a[8] - a[5] * a[7]) / d; v[1] = (a[2] * a[7] - a[1] * a[8]) / d; v[2] = (a[1] * a[5] - a[2] * a[4]) / d;
    v[3] = (a[5] * a[6] - a[3] * a[8]) / d; v[4] = (a[0] * a[8] - a[2] * a[6]) / d; v[5] = (a[2] * a[3] - a[0] * a[5]) / d;
    v[6] = (a[3] * a[7] - a[4] * a[6]) / d; v[7] = (a[1] * a[6] - a[0] * a[7]) / d; v[8] = (a[0] * a[4] - a[1] * a[3]) / d;
    for (u32 r = 0; r < 3u; r++) for (u32 c = 0; c < 3u; c++) {
        float x = 0;
        for (u32 k = 0; k < 3u; k++) x += X[3u * r + k] * v[3u * k + c];
        if (x > 15.9f || x < -15.9f) return 0;
        out[3u * r + c] = (i32)(x < 0 ? x * 1048576.0f - 0.5f : x * 1048576.0f + 0.5f);
    }
    return 1;
}
/* before a render: the matrix of the entry whose cube was loaded (conv_start, lvb_refresh_sets).  A Custom whose
 * matrix does not invert renders as Standard (library4.c keeps such an entry from being ready at all). */
static void lvb_c2x(struct lut4_state *s, const struct lib_entry *e) {
    if (e->color == 2u) lvb_c2x_std(s->lvb.c2x);       /* Blackmagic Design: Resolve takes the sensor RGB with no colour
                                                        * matrix, whatever the DNG's; that gamut is this matrix's inverse
                                                        * (color.py FP_SENSOR_XYZ), so the two cancel -- only with this one */
    else if (e->matrix == MAT_OFF) lvb_c2x_off(s->lvb.c2x);
    else if (e->matrix != MAT_CUSTOM || !lvb_c2x_custom(e->cm[1], s->lvb.c2x)) lvb_c2x_std(s->lvb.c2x);
}
static void lvb_xyz(const i32 *m, const i32 *c, i32 *out) {
    i64 r = c[0], g = c[1], b = c[2];
    out[0] = (i32)((m[0] * r + m[1] * g + m[2] * b) >> 20);
    out[1] = (i32)((m[3] * r + m[4] * g + m[5] * b) >> 20);
    out[2] = (i32)((m[6] * r + m[7] * g + m[8] * b) >> 20);
}
static i32 lvb_clip(i32 v) { return v < 0 ? 0 : v > Q ? Q : v; }

/* render() count samples of camera RGB in place: buf holds RGB in, clipped code out */
static int lvb_render(struct lut4_state *s, i32 (*buf)[3], u32 count) {
    if (!s->lvb.c2x[4]) lvb_c2x_std(s->lvb.c2x);                       /* never set: Standard */
    i32 ax = s->lvb.axis == LVB_AXIS_WIDE ? (i32)LVB_AXIS_WIDE : 1;     /* 0.1.6test: the cube sees linear = axis * z */
    for (u32 i = 0; i < count; i++) { i32 c[3] = {buf[i][0] * ax, buf[i][1] * ax, buf[i][2] * ax}; lvb_xyz(s->lvb.c2x, c, buf[i]); }
    int rc = lut4_render(s, &buf[0][0], &buf[0][0], count);
    if (rc != OK) return rc;
    for (u32 i = 0; i < count; i++) for (u32 c = 0; c < 3; c++) buf[i][c] = lvb_clip(buf[i][c]);
    return OK;
}

/* 0.1.6test: the loaded asset's curve-table axis (jft.axis_of): 8 when the cube's input range (the 1D shaper's if any,
 * else the 3D's; the largest channel's top) is above its Gamma's curve at CMAX -- the asset's own Q20 curve, no
 * formula here --, else 1 */
static u32 lvb_axis(struct lut4_state *s) {
    const struct asset *a = s->asset;
    if (!a) return 1u;
    const i32 *r = a->n1 ? a->range1 : a->range3;
    i32 hi = r[3];
    if (r[4] > hi) hi = r[4];
    if (r[5] > hi) hi = r[5];
    return hi > curve(s, (i32)lvb_divq((i64)(LVB_N - 1u) << 20, LVB_WHITE, 0), a->gamma) ? LVB_AXIS_WIDE : 1u;
}

/* the curve at z (Q20 camera value; index z * 1918, clamped like np.interp), and its slope */
static i32 lvb_at(const i32 *g, i64 z, i32 *slope) {
    i64 pos = z * LVB_WHITE;
    if (pos <= 0) { if (slope) *slope = 0; return g[0]; }
    u32 i = (u32)(pos >> 20), f = (u32)(pos & (Q - 1));
    if (i >= LVB_N - 1u) { if (slope) *slope = 0; return g[LVB_N - 1u]; }
    if (slope) {                                    /* np.gradient: central, one-sided at the ends */
        i32 s0 = i ? (g[i + 1] - g[i - 1]) / 2 : g[1] - g[0];
        i32 s1 = i + 2u < LVB_N ? (g[i + 2] - g[i]) / 2 : g[i + 1] - g[i];
        *slope = (i32)(((i64)s0 * (Q - f) + (i64)s1 * f) >> 20);   /* code per index step */
    }
    return (i32)(g[i] + (((i64)(g[i + 1] - g[i]) * f) >> 20));
}
/* the inverse: the camera value (Q20) whose curve value is y (g monotone) */
static i32 lvb_inverse(const i32 *g, i32 y) {
    u32 lo = 0, hi = LVB_N - 1u;
    while (hi - lo > 1u) { u32 mid = (lo + hi) >> 1; if (g[mid] <= y) lo = mid; else hi = mid; }
    i64 span = g[hi] - g[lo], idx = (i64)lo << 20;
    if (span > 0) idx += lvb_divq((i64)(y - g[lo]), span, 20);
    return (i32)lvb_divq(idx, LVB_WHITE, 0);
}

/* [a b; b d] [s0 s1] = [e f], s in Q20 */
static int lvb_solve(i64 a, i64 b, i64 d, i64 e, i64 f, i32 *s0, i32 *s1) {
    i64 big = 0, v[5] = {a, b, d, e, f};
    for (u32 k = 0; k < 5; k++) { i64 m = v[k] < 0 ? -v[k] : v[k]; if (m > big) big = m; }
    while (big >= ((i64)1 << 28)) { for (u32 k = 0; k < 5; k++) v[k] >>= 1; big >>= 1; }
    i64 det = v[0] * v[2] - v[1] * v[1];
    if (det <= 0) return 0;
    i64 n0 = v[3] * v[2] - v[1] * v[4], n1 = v[0] * v[4] - v[1] * v[3];
    *s0 = (i32)lvb_divq(n0, det, 20); *s1 = (i32)lvb_divq(n1, det, 20);
    return 1;
}

/* one row c: y_c = G_c(m0 (x0-x2) + m1 (x1-x2) + x2); m in Q20 */
static void lvb_row(struct lvb_fitmem *M, u32 c, i32 *m) {
    const i32 *g = M->curve[c];
    i32 lo = g[0] + 105, hi = g[LVB_N - 1u] - 105;              /* lv_fit's 1e-4 */
    i64 a = 0, b = 0, d = 0, e = 0, f = 0;
    for (u32 j = 0; j < LVB_S; j++) {
        i32 y = M->y[j][c];
        if (y <= lo || y >= hi) continue;
        i64 w = M->w[j] >> 8, A0 = (M->x[j][0] - M->x[j][2]) >> 4, A1 = (M->x[j][1] - M->x[j][2]) >> 4;
        i64 t = (lvb_inverse(g, y) - M->x[j][2]) >> 4, ww = w * w;
        a += ww * A0 * A0 >> 16; b += ww * A0 * A1 >> 16; d += ww * A1 * A1 >> 16;
        e += ww * A0 * t >> 16; f += ww * A1 * t >> 16;
    }
    if (!lvb_solve(a, b, d, e, f, &m[0], &m[1])) { m[0] = c == 0 ? Q : 0; m[1] = c == 1 ? Q : 0; }
    for (u32 it = 0; it < 12u; it++) {
        a = b = d = e = f = 0;
        for (u32 j = 0; j < LVB_S; j++) {
            i64 A0 = M->x[j][0] - M->x[j][2], A1 = M->x[j][1] - M->x[j][2];
            i64 z = M->x[j][2] + ((m[0] * A0 + m[1] * A1) >> 20);
            i32 slope, G = lvb_at(g, z, &slope);
            i64 w = M->w[j] >> 8;
            i64 r = ((i64)(G - M->y[j][c]) >> 4) * w >> 8;           /* Q16 */
            i64 sl = (i64)slope * LVB_WHITE >> 8;                     /* dG/dz, Q12 */
            i64 J0 = ((A0 >> 4) * sl >> 12) * w >> 8, J1 = ((A1 >> 4) * sl >> 12) * w >> 8;
            a += J0 * J0; b += J0 * J1; d += J1 * J1; e -= J0 * r; f -= J1 * r;
        }
        i64 damp = (a + d) >> 20; if (damp < 1) damp = 1;
        i32 s0, s1;
        if (!lvb_solve(a + damp, b, d + damp, e, f, &s0, &s1)) break;
        m[0] += s0; m[1] += s1;
        if (s0 > -2 && s0 < 2 && s1 > -2 && s1 < 2) break;
    }
}

/* lv_fit.quantise_rows: round, then the largest entry takes the row's remainder */
static void lvb_quantise(const i32 (*M)[3], u32 shift, i32 (*q)[3]) {
    for (u32 r = 0; r < 3; r++) {
        i32 sum = 0, big = 0;
        for (u32 k = 0; k < 3; k++) {
            i64 v = (i64)M[r][k] * LVB_Q9 >> shift;
            q[r][k] = (i32)((v + (1 << 19)) >> 20); sum += q[r][k];
            i32 mag = M[r][k] < 0 ? -M[r][k] : M[r][k], best = M[r][big] < 0 ? -M[r][big] : M[r][big];
            if (mag > best) big = (i32)k;
        }
        q[r][big] += (LVB_Q9 >> shift) - sum;         /* rows sum to 1 / 2^shift: the tone index is 2^shift wider */
    }
}
static void lvb_order(const i32 (*q)[3], int16_t *t) {          /* lv_fit.table_order */
    t[0] = (int16_t)q[0][0]; t[1] = (int16_t)q[0][1]; t[2] = (int16_t)q[0][2];
    t[3] = (int16_t)q[1][1]; t[4] = (int16_t)q[1][0]; t[5] = (int16_t)q[1][2];
    t[6] = (int16_t)q[2][2]; t[7] = (int16_t)q[2][0]; t[8] = (int16_t)q[2][1];
}
static int lvb_in_range(const int16_t *t) {                    /* the hardware halves, then must fit 11 bits */
    for (u32 k = 0; k < 9u; k += 3u) {
        if (t[k] < -1024 || t[k] > 2047) return 0;
        for (u32 j = 1; j < 3u; j++) if (t[k + j] < -1022 || t[k + j] > 2047) return 0;
    }
    return 1;
}

/* a sample's weight (Q16) from its stock-look render: (1 - 2.5 sat / 8)^8 ~ exp(-2.5 sat) */
static i32 lvb_weight(const i32 *y) {
    i32 hi = y[0], lo = hi;
    for (u32 c = 1; c < 3; c++) { if (y[c] > hi) hi = y[c]; if (y[c] < lo) lo = y[c]; }
    i64 sat = hi > 1 ? lvb_divq((i64)(hi - lo), hi, 16) : 0;
    i64 v = 65536 - (sat * 5 >> 4);
    for (u32 k = 0; k < 3; k++) v = v * v >> 16;
    return (i32)v;
}

/* the fit for the loaded entry at its strength: tables and M into the row's set (M: the borrowed samples).  cube
 * (0.1.15test, conv.c: an axis-8 conversion's) -- the grid's levels (k/10)^3, not ^2 (jft.lvb_samples(8)). */
static int lvb_fit(struct lut4_state *s, struct lvb_fitmem *M, struct lvb_set *S, u32 cube, u32 shift0) {
    /* the neutral axis, two batches of 1024 (x holds LVB_S * 3 >= 3072 words) */
    for (u32 half = 0; half < 2u; half++) {
        for (u32 i = 0; i < 1024u; i++) {
            i32 t = (i32)lvb_divq((i64)(half * 1024u + i) << 20, LVB_WHITE, 0);
            M->x[i][0] = M->x[i][1] = M->x[i][2] = t;
        }
        int rc = lvb_render(s, M->x, 1024u);
        if (rc != OK) return rc;
        for (u32 i = 0; i < 1024u; i++) for (u32 c = 0; c < 3; c++) M->curve[c][half * 1024u + i] = M->x[i][c];
    }
    for (u32 c = 0; c < 3; c++) for (u32 i = 1; i < LVB_N; i++)
        if (M->curve[c][i] < M->curve[c][i - 1]) M->curve[c][i] = M->curve[c][i - 1];
    /* samples: CMAX (k/10)^2 per channel, 11^3 (cube: (k/10)^3) */
    for (u32 j = 0; j < LVB_S; j++) {
        u32 k[3] = {j / 121u, j / 11u % 11u, j % 11u};
        for (u32 c = 0; c < 3; c++)
            M->x[j][c] = M->y[j][c] = cube ? (i32)lvb_divq((i64)2047 * k[c] * k[c] * k[c] << 20, (i64)LVB_WHITE * 1000, 0)
                                           : (i32)lvb_divq((i64)2047 * k[c] * k[c] << 20, (i64)LVB_WHITE * 100, 0);
    }
    u32 amount = s->amount;
    s->amount = 0;                                      /* the weights: saturation of the stock look */
    int rc = lvb_render(s, M->y, LVB_S);
    s->amount = amount;
    if (rc != OK) return rc;
    for (u32 j = 0; j < LVB_S; j++) {
        M->w[j] = lvb_weight(M->y[j]);
        for (u32 c = 0; c < 3; c++) M->y[j][c] = M->x[j][c];
    }
    rc = lvb_render(s, M->y, LVB_S);
    if (rc != OK) return rc;
    i32 F[3][3];
    for (u32 c = 0; c < 3; c++) {
        i32 m[2]; lvb_row(M, c, m);
        F[c][0] = m[0]; F[c][1] = m[1]; F[c][2] = Q - m[0] - m[1];
    }
    i32 q[3][3]; int16_t t[9]; u32 shift = shift0;     /* 0.2.2test: 1 for an axis-8 set the ISP shows (jft.min_shift) */
    for (;; shift++) {
        lvb_quantise((const i32 (*)[3])F, shift, q); lvb_order((const i32 (*)[3])q, t);
        if (lvb_in_range(t) || shift == 2u) break;
    }
    if (!lvb_in_range(t)) return BAD_INPUT;
    for (u32 c = 0; c < 3; c++) for (u32 i = 0; i < LVB_N; i++) {
        u32 at = i << shift; if (at > LVB_N - 1u) at = LVB_N - 1u;
        S->tone[c][i] = (u16)(((i64)M->curve[c][at] * LVB_TMAX + (1 << 19)) >> 20);
    }
    for (u32 k = 0; k < 9u; k++) S->mat[k] = S->mat1[k] = t[k];   /* lvb's own fit: both sets the one matrix */
    S->shift = shift; S->knee = 0; S->axis = s->lvb.axis == LVB_AXIS_WIDE ? LVB_AXIS_WIDE : 1u;
    return OK;
}

/* jft.DGRID_Q10[k] (no constant tables in this file): the ten a set starts with */
static u32 lvb_dq10(u32 k) {
    switch (k) {
    case 0: return 1024u; case 1: return 1280u; case 2: return 1638u; case 3: return 2048u; case 4: return 2560u;
    case 5: return 3277u; case 6: return 4096u; case 7: return 5120u; case 8: return 6554u; default: return 8192u;
    }
}
/* 0.2.2test: one table T[c][i] = G[c](min(i, cap) mq / axis), G's entries apart linearly, rounded (jft.window_table).
 * G and T are in hardware index units, the set's shift in both: no shift here.  cap = LVB_N - 1: none. */
static void lvb_win_table(const u16 *G, u16 *T, u32 mq, u32 wide, u32 cap) {
    for (u32 c = 0; c < 3u; c++) {
        const u16 *g = G + c * LVB_N;
        for (u32 i = 0; i < LVB_N; i++) {
            u64 pos = ((u64)(i < cap ? i : cap) * mq) >> (wide ? 3 : 0);
            u32 idx = (u32)(pos >> 16), f = (u32)(pos & 0xFFFFu);
            i32 v;
            if (idx >= LVB_N - 1u) v = g[LVB_N - 1u];
            else v = (i32)g[idx] + (i32)((((i64)g[idx + 1] - g[idx]) * f + 0x8000) >> 16);
            T[c * LVB_N + i] = (u16)v;
        }
    }
}
/* the standby table's cap (WINDOW_DESIGN_20261210 4: D_lv > D_out -> the standby shows no more than the output can hold):
 * the hardware index of x = D_out / D_lv, i.e. (1918 D_out / D_lv) >> shift; none when D_out is unknown (0) or >= D_lv.
 * Each channel on its own index, after the white balance and the matrix: an approximation (WINDOW_STAGE1_DOUT.md). */
static u32 lvb_win_cap(u32 dout, u32 dlv, u32 shift) {
    if (!dout || !dlv || dout >= dlv) return LVB_N - 1u;
    u32 c = (u32)lvb_udivq((u64)LVB_WHITE * dout, dlv, 0) >> shift;
    return c < LVB_N - 1u ? c : LVB_N - 1u;
}
/* the multiplier (Q16) of a pass with digital gain d (Q10): m = d f, f = dref^(win / 5) (0.2.3test, WINDOW_DESIGN_20261210
 * 3: dref the output's D -- the standby's when the output's is not known yet; win 0 .. -5: -5 = the output at x 1).
 * Float; the fifth root by Newton from above (jft.window_mq the host twin, within a unit). */
static i32 lvb_win_of(const struct lib_entry *e) { return e->window <= 5u ? -(i32)e->window : 0; }   /* 0.2.3test */
static float lvb_root5(float x) {
    float r = 1.0f + (x - 1.0f) * 0.2f;                  /* >= x^(1/5) for x >= 1 (Bernoulli): Newton comes down */
    for (u32 k = 0; k < 24u; k++) { float r2 = r * r, r4 = r2 * r2; r -= (r4 * r - x) / (5.0f * r4); }
    return r;
}
static u32 lvb_win_mq(const struct lvb_gsel *g, u32 d, u32 dref) {
    i32 w = g->win;
    if (w >= 0 || w < -5 || dref <= 1024u) return d << 6;
    float r = lvb_root5((float)dref * (1.0f / 1024.0f)), p = 1.0f;
    for (i32 k = 0; k < -w; k++) p *= r;
    return (u32)((float)(d << 6) / p + 0.5f);
}
/* 0.2.2test: the set's slots, its first ten tables (0.2.1test's: D 1, 1.25 .. 8, every role) -- the UI thread, before the
 * set is anyone's; gs.tab, cur 0, slots (the caller points them).  ntab 1: G alone, slot 0, never switched. */
static void lvb_tables(struct lvb_set *S) {
    u16 *dt = (u16 *)(void *)(S + 1);                    /* the nine after the struct (borrowed with it: gs.ntab 10) */
    struct lvb_gsel *g = &S->gs;
    u32 wide = S->axis == LVB_AXIS_WIDE, kg = wide ? LVB_NTAB - 1u : 0u;
    g->cur = 0; g->slots = (u32)(uintptr_t)lvb_slots(S);
    g->shift = S->shift; g->axis = wide ? LVB_AXIS_WIDE : 1u; g->g = (u32)(uintptr_t)&S->tone[0][0]; g->win = 0;
    g->pin = 1u | (wide ? 1u << kg : 0u);
    for (u32 k = 0; k < LVB_NTAB; k++) {
        u16 *T = g->ntab < LVB_NTAB || k == kg ? &S->tone[0][0] : dt + (k < kg ? k : k - 1u) * 3u * LVB_N;
        u32 d = lvb_dq10(k);
        g->tab[k] = (u32)(uintptr_t)T; g->used[k] = 0; g->cap[k] = LVB_N - 1u; g->mq[k] = d << 6;
        g->tag[k] = g->ntab < LVB_NTAB ? 0u : d | LVB_ROLE_LV | LVB_ROLE_OUT;
        if (T != &S->tone[0][0]) lvb_win_table(&S->tone[0][0], T, d << 6, wide, LVB_N - 1u);
    }
}
/* a set's area: with the nine tables, else G alone (Bei 2026-11-30: never no LUT for want of the big one) */
static struct lvb_set *lvb_borrow_set(struct lut4_state *s, struct lut_area *a) {
    struct lvb_set *N = (struct lvb_set *)(void *)lut_borrow(s, a, sizeof(struct lvb_set) + LVB_EXTRA);
    if (N) { N->gs.ntab = LVB_NTAB; s->lvb.wide_sets++; return N; }
    if (library_busy()) return 0;                        /* recording: no second ask */
    N = (struct lvb_set *)(void *)lut_borrow(s, a, sizeof(struct lvb_set));
    if (N) { N->gs.ntab = 1u; s->lvb.narrow_sets++; }
    return N;
}

/* stock copies with the OFF entries ours; nothing is pointed at yet */
static int lvb_build(struct lvb_mem *M, struct lvb_set *S) {
    for (u32 g = 0; g < 2u; g++) {
        u8 *dst = g ? S->mat08 : S->mat10;
        u32 src = g ? LVB_T08 : LVB_T10, n = g ? LVB_N08 : LVB_N10, off = n;
        copy(dst, (const void *)(uintptr_t)src, n * LVB_REC);
        for (u32 i = 0; i < n; i++) if (*(u32 *)(dst + i * LVB_REC) == LVB_OFF) off = i;
        if (off == n) return 2;
        int16_t *e = (int16_t *)(dst + off * LVB_REC + 4u);
        if (e[0] != LVB_Q9 || e[1] || e[2] || e[3] != LVB_Q9 || e[4] || e[5] || e[6] != LVB_Q9 || e[7] || e[8]) return 3;
        for (u32 k = 0; k < 9u; k++) e[k] = (int16_t)(g ? S->mat[k] : S->mat1[k]);   /* root+0x10 set 1, root+0x08 set 2 */
    }
    u32 *slots = lvb_slots(S);
    lvb_tables(S);                                       /* 0.1.6test: the slots at T_0 until lvb_dg_stub says otherwise */
    for (u32 j = 0; j < 33u; j++) { slots[2u * j] = 0; slots[2u * j + 1u] = S->gs.tab[0] + (j % 3u) * (LVB_N * 2u); }
    u32 base = ((((u32)(uintptr_t)slots - LVB_CURVES)) >> 3) + 15u;   /* idx = base + 3 contrast + ch */
    copy(S->modes, (const void *)(uintptr_t)LVB_T70, LVB_N70 * 8u);
    u32 hit = 0;
    for (u32 i = 0; i < LVB_N70; i++)
        if (S->modes[2u * i] == LVB_OFF && S->modes[2u * i + 1u] == LVB_OFF_BASE) { S->modes[2u * i + 1u] = base; hit++; }
    if (hit != 1u) return 4;
    copy(M->list48, (const void *)(uintptr_t)LVB_T48, LVB_N48 * 4u);
    M->list48[LVB_N48] = LVB_OFF;
    lvb_rec(&S->crec, (u32)(uintptr_t)S->mat10, (u32)(uintptr_t)S->mat08, S->jft ? (u32)(uintptr_t)S->ycm : LVB_T28,
            S->jft ? (u32)(uintptr_t)S->ceq : LVB_T50, (u32)(uintptr_t)S->modes, (u32)(uintptr_t)M->list48, LVB_N48 + 1u);
    return 0;
}
static struct lvb_set *lvb_prevset(struct lut4_state *s) { return s->b_prev.raw ? (struct lvb_set *)(void *)s->b_prev.p : 0; }
/* The set the roots show now (read from root+0x08: the stub may have moved it), or 0. */
static struct lvb_set *lvb_cur(struct lut4_state *s) {
    u32 p08 = lvb_rd(LVB_P08);
    struct lvb_set *S = lvb_held(s), *V = lvb_prevset(s);
    if (S && S->ok && p08 == (u32)(uintptr_t)S->mat08) return S;
    return V && V->ok && p08 == (u32)(uintptr_t)V->mat08 ? V : 0;
}
static void lvb_stockrec(struct cols_rec *r) {
    lvb_rec(r, LVB_T10, LVB_T08, LVB_T28, LVB_T50, LVB_T70, LVB_T48, LVB_N48);
}

/* the DNG sites, through dng.c's stub: (ctx, p1, p2, p3) */
static USED u32 lvb_root(const struct dng_ctx *d, u32 p1, u32 p2, u32 p3) {
    (void)p1; (void)p2; (void)p3;
    struct lut4_state *s = d->s; struct lvb_mem *M = lvb_mem(s);
    s->lvb.calls124++;
    return lvb_cur(s) ? (u32)(uintptr_t)M->shadow : LVB_ROOT;
}
static USED u32 lvb_tone_slot(const struct dng_ctx *d, u32 p1, u32 mode, u32 p3) {
    struct lut4_state *s = d->s;
    s->lvb.calls12d++;
    if (mode == LVB_OFF && lvb_cur(s)) {            /* stock: base 82, OFF not three-channel */
        u32 root = lvb_rd(p1);
        u32 c = FW(LVB_CONTRAST, u32 (*)(u32, u32, u32, u32))(p1, p3, lvb_rd(root + 0x78u), lvb_rd(root + 0x7Cu));
        return c + LVB_OFF_BASE;
    }
    return FW(LVB_GETTONE, u32 (*)(u32, u32, u32))(p1, mode, p3);
}

/* One live set (9 words, 11-bit signed) is ours: the record's values as they are, or (camera 2026-11-11, a v5
 * .JFT with shift 1: record 441 -> live 220, -109 -> -54; stock OFF stays 512) divided by 2^shift toward zero.
 * +-1 for the rounding. */
static int lvb_s11(u32 x) { x &= 0x7FFu; return (x & 0x400u) ? (int)x - 2048 : (int)x; }
static int lvb_live_is(const u32 *w, const i32 *m, u32 shift) {
    for (u32 j = 0; j <= shift; j++) {
        u32 k = 0;
        while (k < 9u) {
            int v = (int)m[k], q = v < 0 ? -((-v) >> j) : v >> j, d = lvb_s11(w[k]) - q;
            if (d < -1 || d > 1) break;
            k++;
        }
        if (k == 9u) return 1;
    }
    return 0;
}

static USED u32 lvb_live(const struct dng_ctx *d, u32 obj, u32 which, u32 p3) {
    (void)p3;
    struct lut4_state *s = d->s; struct lvb_mem *M = lvb_mem(s);
    u32 live = FW(LVB_LIVE, u32 (*)(u32, u32))(obj, which);
    s->lvb.calls34++;
    const struct lvb_set *S = lvb_cur(s);
    if (!S) return live;
    copy(M->live, (const void *)(uintptr_t)live, sizeof M->live);
    for (u32 at = 0; at + 9u <= LVB_LIVE_N; at++) {       /* each set as the hardware holds it: 11 bits; */
        if (!lvb_live_is(M->live + at, S->mat, S->shift) && !lvb_live_is(M->live + at, S->mat1, S->shift))
            continue;                                      /* set 2 or (v5, untied) set 1 */
        for (u32 k = 0; k < 9u; k++) M->live[at + k] = (k % 3u) ? 0u : (u32)LVB_Q9;
        at += 8u;
    }
    return (u32)(uintptr_t)M->live;
}

/* No power-off routine of our own any more (camera 2026-11-08: XC_PowerOffMgr's lists were full with
 * COL-Share's object added, the registration failed and lvb never became ready).  The root words and the
 * PQ caches are COL-Share's (journal + cs_poweroff); our own sites go back by the loader's journal; after
 * a power-off COL-Share writes no record, so a late refresh changes nothing on the ISP.  lvb.poff / poffs
 * stay in the struct, unused (the layout the tests read). */

/* The YGAM writer FUN_c010a160(struct, ctx) is entered here (site B.W -> cave veneer -> this): run the original
 * through its trampoline (the two moved instructions, then fn+4), then lvb_ygam_post(ctx) on an 8-aligned stack.
 * The trampoline and post addresses are words in this code, set at the entry (no symbol references). */
__asm__(
"   .thumb\n"
"   .global lvb_ygam_stub\n"
"lvb_ygam_stub:\n"
"   push    {r1, lr}\n"
"   ldr     r2, 1f\n"
"   blx     r2\n"                       /* the original: r0, r1 as the caller gave them */
"   pop     {r1, r2}\n"
"   push    {r0, r2}\n"
"   mov     r0, r1\n"
"   mov     r3, sp\n"
"   bic     r2, r3, #7\n"
"   mov     sp, r2\n"
"   sub     sp, #8\n"
"   str     r3, [sp]\n"
"   ldr     r2, 2f\n"
"   blx     r2\n"                       /* lvb_ygam_post(ctx) */
"   ldr     r3, [sp]\n"
"   mov     sp, r3\n"
"   pop     {r0, pc}\n"
"   .balign 4\n"
"   .global lvb_ygam_words\n"
"lvb_ygam_words:\n"
"1: .word 0\n"                          /* the trampoline (Thumb, +1) */
"2: .word 0\n"                          /* lvb_ygam_post (Thumb, +1) */
"   .thumb\n");
extern const u8 lvb_ygam_stub[], lvb_ygam_words[];



/* The gain rule's two stubs (struct lvb_gain above): entered by `bl` -> veneer (r0 = &M->gn), the original
 * instruction redone first.  Data only, no call, no stack (B's sp is not 8-aligned).  Constants by movw / movt:
 *   root+0x08 0xC2F1A06C; PQ_LASTCMD 0xC3413CF4.
 * 0.1.18test (2026-12-09, Bei): eff from the camera's runtime state, not the menu settings bank (in STILL the bank
 * still says CinemaDNG 12-bit, so the rule ran there: the stills JPG then got the firmware digital gain AND the
 * T_k table's -- JPEG ~D x too bright, validation/20261209-lv-vs-jpg).  research/imaging-hw/notes/
 * GAIN_STATE_RUNTIME_VARS.md; values read on the camera in STILL LV and CINE standby (same doc):
 *   CameraMgr applied copy: guard 0xC31F8C90 == 1, +0x44 0xC31F86E0 == 1 (CINE standby; STILL 0, recording 2);
 *   LiveViewModeMgr: guard 0xC375D838 == 1, key.mode 0xC375D7D4 == 1 (CINE; STILL 0).
 * 0.1.19test (Bei 12-09 "照初衷把所有模式的高光收回做完"; HIGHLIGHT_GAIN_PLAN.md, Bei 11-24 "切 cdng 切 mov 都不該變化"):
 * every CINE format -- MOV, CinemaDNG 8 / 10 / 12-bit -- takes the 12-bit rule with a LUT shown, not 12-bit alone.
 * 0.1.23test (Bei 12-09 "原廠增益本來就不可以亂改 那不是LUT該做的事"): lvb_gs_stub never changes the gain state any
 * more -- no 7 at CINE standby (0.1.19), no 3 / 5 / 6 -> 7 while recording (0.1.20): the analog gain / HCG are the
 * firmware's in every mode.  The stub only decides eff at standby (CINE 1, STILL 2) for lvb_dg_stub, which keeps the
 * LUT's own part: the firmware's digital gain to 1x and its factor into T_k (LV, MOV, the stills' JPEG passes).
 * 0.1.22test (step 3, Bei 12-09 "本來就不該改變RAW"): STILL too, gain states all stock (the DNG untouched): the LV's
 * bank-0 D picks T_k and goes 1x; the capture's two bank-1 JPEG writes (callers 0xC039AF50 / 0xC02C0978, not the DNG
 * pass 0xC02C0A08) pick T_k from the capture's own D, go 1x and clear the ctx1 tone key too -- highlights to the
 * sensor's (STILLS_DIGITAL_GAIN_PATH.md 13).  A first try (0.1.21test) kept STILL's standby on the stills rule (1) and
 * left the capture on the LV's table: its JPG topped out at ~98 against the LV's 161 -- dropped.  (The LV's bank 0 sat
 * at 2x at every ISO at 1/6 s: the slow-shutter LV, stock, not rule 1.)  eff: 1 CINE, 2 STILL.
 * 0.1.20test (step 2): while recording, eff (kept from standby) turns the firmware's MOV / CinemaDNG 8 / 10-bit rule
 * (3 / 5 / 6, FUN_c039dde8) into 7 too, so the recorded MOV is what the standby showed; 7, 1 and the rest untouched.
 * 0.2.1test (Bei 2026-12-10, projects/lut-sup/notes/WINDOW_DESIGN_20261210.md): the 0.1.23test rule plus one state
 * change Bei allowed: CINE standby on CinemaDNG 12-bit with our set shown -> 7 (0.1.18test's narrow condition), so the
 * standby LV has the recording's analog gain and highlights; recording states (3 / 5 / 6 / 7), STILL, MOV and CinemaDNG
 * 10 / 8-bit standby keep the firmware's. */
__asm__(
"   .arm\n"
"   .global lvb_gs_stub\n"
"lvb_gs_stub:\n"
"   ldr     r2, [r5, #0xc]\n"           /* the original: gain_state */
"   cmp     r2, #0\n"
"   bxne    lr\n"                       /* not standby: the firmware's gain state, always (0.1.23test) */
"9: mov     r1, #0\n"
"   movw    ip, #0xA06C\n"
"   movt    ip, #0xC2F1\n"
"   ldr     ip, [ip]\n"                 /* root+0x08 */
"   ldr     r3, [r0, #8]\n"
"   cmp     ip, r3\n"
"   ldrne   r3, [r0, #12]\n"
"   cmpne   ip, r3\n"
"   bne     1f\n"                       /* not one of our sets: stock */
"   movw    r3, #0x8C90\n"
"   movt    r3, #0xC31F\n"
"   ldr     ip, [r3]\n"
"   cmp     ip, #1\n"
"   bne     1f\n"                       /* CameraMgr's applied copy not valid */
"   ldr     ip, [r3, #-0x5B0]\n"       /* 0xC31F86E0 (+0x44): 1 = CINE standby (STILL 0, recording 2) */
"   cmp     ip, #1\n"
"   moveq   r2, #1\n"                   /* r2 (0 here) as the mode: 1 CINE ... */
"   beq     3f\n"
"   cmp     ip, #0\n"
"   bne     1f\n"
"   mov     r2, #2\n"                   /* ... 2 STILL (0.1.21test) */
"3: movw    r3, #0xD838\n"
"   movt    r3, #0xC375\n"
"   ldr     ip, [r3]\n"
"   cmp     ip, #1\n"
"   bne     1f\n"                       /* LiveViewModeMgr's key not valid */
"   ldr     ip, [r3, #-0x64]\n"        /* 0xC375D7D4 key.mode: 1 = CINE, 0 = STILL -- must agree */
"   cmp     r2, #1\n"
"   addne   ip, ip, #1\n"              /* STILL: 0 -> 1 */
"   cmp     ip, #1\n"
"   bne     1f\n"
"   movw    ip, #0x3CF4\n"
"   movt    ip, #0xC341\n"
"   ldr     ip, [ip]\n"
"   sub     ip, ip, #0xB\n"
"   cmp     ip, #2\n"
"   movhi   r1, r2\n"                   /* not playback / develop: eff = 1 CINE, 2 STILL */
"1: str     r1, [r0, #4]\n"
"   mov     r2, #0\n"                   /* the firmware's standby gain state (0) ... */
"   cmp     r1, #1\n"
"   bxne    lr\n"                       /* ... STILL / not ours / playback: always 0 */
"   movw    r3, #0x86A8\n"               /* 0.2.1test (Bei 2026-12-10, WINDOW_DESIGN_20261210.md 5): CINE standby on */
"   movt    r3, #0xC31F\n"               /* CinemaDNG 12-bit alone takes 12-bit recording's state 7 (0.1.18test's */
"   ldr     ip, [r3]\n"                 /* narrow rule, RAW-View stub_gs): 0xC31F86A8 (+0xC) 0 = CinemaDNG, */
"   cmp     ip, #0\n"
"   ldreq   ip, [r3, #-4]\n"            /* 0xC31F86A4 (+8) 0 = 12-bit (the applied copy: guard checked above) */
"   cmpeq   ip, #0\n"
"   bxne    lr\n"                       /* MOV, CinemaDNG 10 / 8-bit: the firmware's 0 */
"   ldr     r3, [r0, #16]\n"
"   add     r3, r3, #1\n"
"   str     r3, [r0, #16]\n"            /* na: times A gave 7 */
"   mov     r2, #7\n"                   /* movie_raw_12bit; recording states are never touched (bxne above) */
"   bx      lr\n"
"   .global lvb_dg_stub\n"
"lvb_dg_stub:\n"
"   ldr     r6, [ip]\n"                 /* the original: the clamped RAW_CORR digital gain, Q10 */
"   cmp     r5, #0\n"
"   beq     0f\n"
"   cmp     r5, #1\n"
"   bxne    lr\n"                       /* other banks: untouched */
"   ldr     r1, [r0, #4]\n"             /* bank 1 (the capture; 0.1.22test): STILL with the rule on -- the JPEG pass's */
"   cmp     r1, #2\n"                   /* own D picks T_k, then 1x (the DNG pass is 0x400: T_0 / 1x, the DNG */
"   bxne    lr\n"                       /* is developed later from its own pass) */
"   ldr     r1, [sp, #0x58]\n"          /* the caller: the two JPEG writes (0xC039AF50, 0xC02C0978), not the DNG */
"   movw    r3, #0xAF50\n"               /* pass (0xC02C0A08, 0x400 anyway) -- STILLS_DIGITAL_GAIN_PATH.md 13.2 */
"   movt    r3, #0xC039\n"
"   cmp     r1, r3\n"
"   movwne  r3, #0x0978\n"
"   movtne  r3, #0xC02C\n"
"   cmpne   r1, r3\n"
"   bxne    lr\n"
"   b       7f\n"
"0: str     r6, [r0, #32]\n"            /* draw: the firmware's own gain (host reads it) */
"7: movw    r1, #0x3CF4\n"
"   movt    r1, #0xC341\n"
"   ldr     r1, [r1]\n"
"   sub     r1, r1, #0xB\n"
"   cmp     r1, #2\n"
"   bxls    lr\n"                       /* CinemaDNG playback: the clip's own ISO gain, the tables as they are */
"   movw    ip, #0xA06C\n"
"   movt    ip, #0xC2F1\n"
"   ldr     ip, [ip]\n"                 /* root+0x08: which of our sets is shown */
"   ldr     r1, [r0, #8]\n"
"   cmp     ip, r1\n"
"   ldreq   r1, [r0, #24]\n"
"   beq     2f\n"
"   ldr     r1, [r0, #12]\n"
"   cmp     ip, r1\n"
"   ldreq   r1, [r0, #28]\n"
"   movne   r1, #0\n"
"2: cmp     r1, #0\n"
"   beq     8f\n"                       /* none: no table to choose */
"   ldr     r2, [r1, #4]\n"
"   cmp     r2, #1\n"
"   bls     8f\n"                       /* G alone (the big area refused): never switched */
"   mov     r2, #0\n"                   /* k: the gain rule off -> slot 0, m 1 (the firmware's RAW_CORR did the gain) */
"   ldr     r3, [r0, #4]\n"
"   cmp     r3, #0\n"
"   beq     5f\n"
"   mov     ip, #0x20000\n"             /* 0.2.2test: the pass's role -- OUT: bank 1 (the capture's JPEG passes) ... */
"   cmp     r5, #0\n"
"   bne     3f\n"
"   movw    r3, #0x86E0\n"
"   movt    r3, #0xC31F\n"
"   ldr     r3, [r3]\n"                 /* ... or bank 0 while recording (CameraMgr's applied copy +0x44: 2) */
"   cmp     r3, #2\n"
"   movne   ip, #0x10000\n"             /* LV: bank 0 at standby -- its D is the writer's D_lv */
"   strne   r6, [r0, #40]\n"
"3: str     ip, [r0, #84]\n"            /* role */
"   cmp     ip, #0x20000\n"
"   bne     1f\n"
"   ldr     r3, [r0, #4]\n"             /* OUT: self-calibration -- cal[eff - 1] = {the last standby D, this D} */
"   add     r3, r0, r3, lsl #3\n"
"   ldr     r2, [r0, #40]\n"
"   str     r2, [r3, #36]\n"
"   str     r6, [r3, #40]\n"
"1: movw    r3, #0xFFFF\n"
"   cmp     r6, r3\n"
"   movhi   r6, r3\n"                   /* D's 16 bits (r6 is 1x below whatever it holds) */
"   mov     r2, #0\n"
"   str     r2, [r0, #72]\n"            /* best: slot 0 ... */
"   mvn     r3, #0\n"
"   str     r3, [r0, #76]\n"            /* ... at no distance yet */
"4: add     r3, r1, r2, lsl #2\n"
"   ldr     r3, [r3, #52]\n"            /* tag[k]: D | roles, 0 = being written */
"   cmp     r3, #0\n"
"   beq     9f\n"
"   tst     r3, ip\n"
"   beq     10f\n"                      /* not this role: only the nearest */
"   eor     r3, r3, r6\n"
"   lsls    r3, r3, #16\n"
"   beq     5f\n"                       /* D | role: this slot */
"   add     r3, r1, r2, lsl #2\n"
"   ldr     r3, [r3, #52]\n"
"10: lsl    r3, r3, #16\n"
"   lsr     r3, r3, #16\n"
"   subs    r3, r3, r6\n"
"   rsbmi   r3, r3, #0\n"               /* |tag's D - D| */
"   ldr     ip, [r0, #76]\n"
"   cmp     r3, ip\n"
"   strlo   r3, [r0, #76]\n"
"   strlo   r2, [r0, #72]\n"
"   ldr     ip, [r0, #84]\n"
"9: add     r2, r2, #1\n"
"   ldr     r3, [r1, #4]\n"
"   cmp     r2, r3\n"
"   blo     4b\n"
"   orr     r3, ip, r6\n"               /* no slot for D | role: the nearest D, and the miss for the writer */
"   str     r3, [r0, #60]\n"
"   str     r1, [r0, #64]\n"
"   ldr     r3, [r0, #68]\n"
"   add     r3, r3, #1\n"
"   str     r3, [r0, #68]\n"
"   ldr     r2, [r0, #72]\n"
"5: add     r3, r1, r2, lsl #2\n"
"   ldr     ip, [r0, #80]\n"
"   add     ip, ip, #1\n"
"   str     ip, [r0, #80]\n"
"   str     ip, [r3, #92]\n"            /* used[k]: the writer's LRU */
"   ldr     r3, [r1]\n"
"   cmp     r3, r2\n"
"   beq     8f\n"                       /* the slots show slot k already */
"   str     r2, [r1]\n"
"   add     r3, r1, #12\n"
"   ldr     r3, [r3, r2, lsl #2]\n"     /* slot k's table, channel 0 */
"   ldr     r1, [r1, #8]\n"             /* the 33 slots {0, table}: 11 contrasts x 3 channels */
"   mov     r2, #11\n"
"6: str     r3, [r1, #4]\n"
"   add     ip, r3, #0x1000\n"
"   str     ip, [r1, #12]\n"
"   add     ip, ip, #0x1000\n"
"   str     ip, [r1, #20]\n"
"   add     r1, r1, #24\n"
"   subs    r2, r2, #1\n"
"   bne     6b\n"
"   movw    ip, #0x9D44\n"
"   movt    ip, #0xC2F1\n"
"   mvn     r2, #0\n"
"   str     r2, [ip]\n"                 /* the ctx0 tone key: the stock PQ path reads the slots again */
"   str     r2, [ip, #4]\n"             /* 0xC2F19D48, ctx1's (the capture's develop; 0.1.22test) */
"   ldr     r2, [r0, #36]\n"
"   add     r2, r2, #1\n"
"   str     r2, [r0, #36]\n"
"8: ldr     r1, [r0, #4]\n"
"   cmp     r1, #0\n"
"   bxeq    lr\n"
"   ldr     r1, [r0, #20]\n"
"   add     r1, r1, #1\n"
"   str     r1, [r0, #20]\n"
"   mov     r6, #0x400\n"               /* 1.0x */
"   bx      lr\n"
"   nop\n"                             /* placement only: unicorn skipped a Thumb it/strne at a page start in lvb_knee (0.1.21test build) */
"   .thumb\n");
extern const u8 lvb_gs_stub[], lvb_dg_stub[];

/* The sets lvb_cur would answer (root+0x08 = their mat08) for lvb_gs_stub; after every record move. */
static void lvb_gain_sync(struct lut4_state *s) {
    struct lvb_mem *M = lvb_mem(s);
    if (!M || M->gn.magic != LVB_GN_MAGIC) return;
    struct lvb_set *S = lvb_held(s), *V = lvb_prevset(s);
    volatile u32 *g = &M->gn.p08[0];
    g[0] = g[1] = 0;                                     /* never a p08 with another set's sel (lvb_dg_stub) */
    M->gn.sel[0] = S && S->ok ? (u32)(uintptr_t)&S->gs : 0;
    M->gn.sel[1] = V && V->ok ? (u32)(uintptr_t)&V->gs : 0;
    __asm__ volatile("" ::: "memory");
    g[0] = S && S->ok ? (u32)(uintptr_t)S->mat08 : 0;
    g[1] = V && V->ok ? (u32)(uintptr_t)V->mat08 : 0;
}

/* 0.2.2test, the writer (WINDOW_STAGE2_PLAN.md 1): the slot of D for `roles`, its table (mq, cap) exact -- found, or made in
 * the slot B has not shown for longest (never a pinned one, the one the slots show, or one in `keep`), then tagged.
 * Untagged first, and checked again that B did not take it meanwhile (B runs at a higher priority than the worker: it
 * either finished before the untag or sees 0); its table published (the ISP reads memory) before the tag.  A slot that
 * had D for these roles with other values loses them after.  -> the slot, or LVB_NTAB (none free). */
static u32 lvb_win_make(struct lut4_state *s, struct lvb_gsel *g, u32 d, u32 roles, u32 mq, u32 cap, u32 keep) {
    struct lvb_mem *M = lvb_mem(s);
    u32 stale = LVB_NTAB, v = LVB_NTAB;
    for (u32 k = 0; k < g->ntab; k++) {
        u32 t = g->tag[k];
        if (!t || (t & 0xFFFFu) != d || !(t & roles)) continue;
        if (g->mq[k] == mq && g->cap[k] == cap) return k;
        stale = k;
    }
    for (u32 k = 0; k < g->ntab; k++)
        if (!(g->pin >> k & 1u) && k != g->cur && !(keep >> k & 1u) && (v == LVB_NTAB || g->used[k] < g->used[v])) v = k;
    if (v == LVB_NTAB) return v;
    u32 old = g->tag[v];
    g->tag[v] = 0;
    __asm__ volatile("dmb" ::: "memory");
    if (g->cur == v) { g->tag[v] = old; return LVB_NTAB; }
    lvb_win_table((const u16 *)(uintptr_t)g->g, (u16 *)(uintptr_t)g->tab[v], mq, g->axis == LVB_AXIS_WIDE, cap);
    g->mq[v] = mq; g->cap[v] = cap;
    s->svc->publish(s->svc);                             /* the table in memory before B may take it */
    __asm__ volatile("dmb" ::: "memory");
    g->tag[v] = d | roles;
    if (stale < LVB_NTAB && stale != v) { u32 t = g->tag[stale] & ~roles;   /* 0.2.5test: not the slot just made */
        g->tag[stale] = t & (LVB_ROLE_LV | LVB_ROLE_OUT) ? t : 0u; }
    if (M) M->gn.nwin++;
    return v;
}
/* 0.2.5test (Bei 2026-12-11): the output's D in standby, before any shot / take told it (the self-calibration) --
 * the firmware's own three calls (PQ request C02BB1C4: iso = C0208370(), rel = C00B8860(iso), D % = C030C930(0, rel,
 * state); camera 2026-12-11 STILL ISO 800 -> 800 / 936 / 125, ISO 3200 -> 200, CINE MOV ISO 800 state 3 -> 125).
 * All ARM, read-only but their own stacks, no locks (the guards' "locks" are bx lr).  Only STILL (state 1) and MOV
 * (state 3) standby: CinemaDNG 12-bit standby is state 7 already (D_lv = D_out), CinemaDNG 10 / 8-bit stays with the
 * self-calibration (its Sv read 1 stop high on the camera, cause unknown).  Not when the firmware itself would not use
 * (ISO, state): an object not built (three guards), the state override, a forced rel.  G+0x18 is NOT used (standby's
 * live AE, it moves).  The Sv settles after an ISO change: a value is taken when two reads in a row agree. */
#define LVB_PR_ISO     0xC0208370u          /* C04D0138([0xC3202CA0]): the AE's Sv -> ISO (uses the VFP) */
#define LVB_PR_REL     0xC00B8860u          /* ISO -> rel (ROM table 0xC0746728) */
#define LVB_PR_DIG     0xC030C930u          /* (_, rel, gain state) -> D % (v31 on C0313130's stack) */
#define LVB_PR_GUARD_G 0xC343B664u          /* G+0xDC */
#define LVB_PR_GUARD_R 0xC31CC040u          /* the remap singleton */
#define LVB_PR_GUARD_H 0xC343A6B8u          /* H */
#define LVB_PR_OV_ON   0xC343A920u          /* the gain-state override object built ... */
#define LVB_PR_OV      0xC343A790u          /* ... and set: the firmware uses state 8 */
#define LVB_PR_FREL    0xC343A6B0u          /* H+0x10: a forced rel (-1 = none) */
#define LVB_CAM_FMT    0xC31F86A8u          /* CameraMgr's applied copy +0xC: 0 = CinemaDNG (lvb_gs_stub reads it too) */
/* A firmware routine without arguments that uses the VFP (C0208370), d0-d15 and FPSCR kept around it (the kernel
 * saves them on a switch -- jfit.c; this is only so that nothing of ours depends on the callee keeping AAPCS). */
static u32 lvb_vfp_call0(u32 fn) {
    u64 d[16]; u32 fpscr, r;
    __asm__ volatile("vstmia %1, {d0-d15}\n\tvmrs %0, fpscr" : "=r"(fpscr) : "r"(d) : "memory");
    r = FW(fn, u32 (*)(void))();
    __asm__ volatile("vmsr fpscr, %1\n\tvldmia %0, {d0-d15}" : : "r"(d), "r"(fpscr)
                     : "memory", "d0", "d1", "d2", "d3", "d4", "d5", "d6", "d7", "d8", "d9", "d10", "d11", "d12", "d13", "d14", "d15");
    return r;
}
static void lvb_predict(struct lvb_gain *n) {
    u32 eff = n->eff, why = 0;
    u32 st = eff == 2u ? 1u : eff == 1u && lvb_rd(LVB_CAM_FMT) != 0u ? 3u : 0u;
    if (!st) why = 1u;
    else if (lvb_rd(LVB_PR_GUARD_G) != 1u || lvb_rd(LVB_PR_GUARD_R) != 1u || lvb_rd(LVB_PR_GUARD_H) != 1u) why = 2u;
    else if (lvb_rd(LVB_PR_OV_ON) == 1u && lvb_rd(LVB_PR_OV) != 0u) why = 3u;
    else if (lvb_rd(LVB_PR_FREL) != 0xFFFFFFFFu) why = 4u;
    if (why) { n->pd = 0; n->pst = 0; n->piso = 0; n->pseen = 0; n->pskip = why; return; }
    u32 iso = lvb_vfp_call0(LVB_PR_ISO);
    if (iso != n->piso || st != n->pseen) { n->piso = iso; n->pseen = st; n->pd = 0; n->pst = 0; n->pskip = 5u; return; }
    u32 rel = FW(LVB_PR_REL, u32 (*)(u32))(iso);
    u32 d = FW(LVB_PR_DIG, u32 (*)(u32, u32, u32))(0u, rel, st);
    n->pcalls++;
    if (d < 100u || d > 6400u) { n->pd = 0; n->pst = 0; n->pskip = 6u; return; }
    n->pd = (d * 1024u + 50u) / 100u; n->pst = st; n->pskip = 0;
}
/* The tables a set should hold now: the standby's (D_lv = the last LV D B saw; capped at the output's saturation when the
 * self-calibration knows the output's D for it: cal = {D_lv, D_out} of the last OUT pass) and the output's (that D_out).
 * At window 0 a table without a cap serves both roles. */
static void lvb_win_service(struct lut4_state *s, struct lvb_gsel *g) {
    struct lvb_mem *M = lvb_mem(s);
    if (!M || g->ntab < LVB_NTAB) return;
    struct lvb_gain *n = &M->gn;
    u32 eff = n->eff;
    if (eff < 1u || eff > 2u) return;
    u32 dlv = n->sb & 0xFFFFu, cl = n->cal[eff - 1u][0], co = n->cal[eff - 1u][1] & 0xFFFFu;
    u32 dout = dlv && cl == n->sb ? co : 0u, keep = 0;
    u32 both = LVB_ROLE_LV | LVB_ROLE_OUT;
    u32 pr = n->pd && n->pst == (eff == 2u ? 1u : 3u) ? n->pd & 0xFFFFu : 0u;   /* 0.2.5test: the prediction for this mode */
    if (dlv && pr) {
        if (!dout) { dout = pr; n->padopt++; }                      /* no shot / take since this standby D: the prediction */
        else if (dout != pr) { n->pmis++; n->pmis_cal = dout; n->pmis_pred = pr; }   /* the real one wins; noted */
    }
    if (dlv) {
        u32 cap = lvb_win_cap(dout, dlv, g->shift), mq = lvb_win_mq(g, dlv, dout ? dout : dlv);
        u32 k = lvb_win_make(s, g, dlv, cap == LVB_N - 1u && !g->win ? both : LVB_ROLE_LV, mq, cap, keep);
        if (k < LVB_NTAB) keep |= 1u << k;
    }
    if (dout) {
        u32 k = lvb_win_make(s, g, dout, !g->win ? both : LVB_ROLE_OUT, lvb_win_mq(g, dout, dout), LVB_N - 1u, keep);
        if (k < LVB_NTAB) keep |= 1u << k;
    }
    /* (B's miss is always one of these two: an LV miss is sb, an OUT miss sets cal to {sb, its D}; it stays for the host) */
}
/* The worker, every LVB_WIN_MS (conv.c conv_task): each set B may show, held while it is written -- busy = the set first,
 * then the set checked to be still B's (lvb_retire clears sel, then waits while busy is it: one of the two sees the
 * other).  Not while recording (no table moves under a take; B still picks among the tables there are). */
/* 0.2.4test (Bei 2026-12-11: the box live): the set's row's box value, as COL-Share's stub wrote it this step (cols.c
 * lc_box), becomes its window before the tables are made -- no refit, nothing saved (strength_set saves at the close).
 * Only a word whose key is the set's, read twice around the value (lc_box withdraws the key while it sets the word). */
static void lvb_win_live(struct lut4_state *s, struct lvb_gsel *g) {
    struct lvb_set *S = (struct lvb_set *)((u8 *)g - __builtin_offsetof(struct lvb_set, gs));
    struct lut_cols *L = &s->cols;
    if (!S->ok || !S->keyed || !L->attached) return;
    u32 key = S->key[0];
    for (u32 j = 0; j < CL_MAX; j++) {
        if (L->live_key[j] != key) continue;
        __asm__ volatile("dmb" ::: "memory");
        i32 v = L->live[j];
        __asm__ volatile("dmb" ::: "memory");
        if (L->live_key[j] != key || v < -5 || v > 0) return;
        if (g->win != v) { g->win = v; s->lvb.lives++; }
        return;
    }
}
static void lvb_win_tick(struct lut4_state *s) {
    struct lvb_mem *M = lvb_mem(s);
    if (!M || M->gn.magic != LVB_GN_MAGIC) return;
    M->gn.nwake++;
    if (library_busy()) return;
    if (M->gn.sel[0] || M->gn.sel[1]) lvb_predict(&M->gn);      /* 0.2.5test: standby's D_out from the firmware's own calls */
    for (u32 j = 0; j < 2u; j++) {
        volatile u32 *sel = &M->gn.sel[j];
        u32 g = *sel;
        if (!g) continue;
        M->gn.busy = g;
        __asm__ volatile("dmb" ::: "memory");
        if (*sel == g) { lvb_win_live(s, (struct lvb_gsel *)(uintptr_t)g); lvb_win_service(s, (struct lvb_gsel *)(uintptr_t)g); }
        __asm__ volatile("dmb" ::: "memory");
        M->gn.busy = 0;
    }
}
/* tests (test_lvb_native WindowNativeTests): one look of the worker's */
USED void lut4_win_tick(struct lut4_state *s) { lvb_win_tick(s); }
/* Before a set B may show goes back to the allocator (the UI thread): B's and the worker's pointers to it cleared, then
 * no worker in it.  0 = still being written after LVB_RETIRE_MS (never seen: the set is kept, counted in nstuck). */
#define LVB_SLEEP_MS  0xC01F89C4u           /* tk_dly_tsk(ms) (fpsup_ui.c FPUI_SLEEP_MS) */
#define LVB_RETIRE_MS 50u
static int lvb_retire(struct lut4_state *s, const struct lvb_set *X) {
    struct lvb_mem *M = lvb_mem(s);
    if (!M || !X || M->gn.magic != LVB_GN_MAGIC) return 1;
    u32 g = (u32)(uintptr_t)&X->gs;
    for (u32 j = 0; j < 2u; j++) if (M->gn.sel[j] == g) { M->gn.p08[j] = 0; M->gn.sel[j] = 0; }
    __asm__ volatile("dmb" ::: "memory");
    for (u32 t = 0; *(volatile u32 *)&M->gn.busy == g; t++) {
        if (t >= LVB_RETIRE_MS) { M->gn.nstuck++; return 0; }
        FW(LVB_SLEEP_MS, int (*)(int))(1);
    }
    return 1;
}

/* From lvb_install, after its own sites: the gain rule's two.  0.2.8test (Bei 12-11, COL-Share api v4): COL-Share
 * holds both sites and calls lvb_gs_stub (every FUN_c03131e0 run, with the other clients') and lvb_dg_stub (while a
 * LUT row is shown) with r0 = &M->gn, as the veneers did; LUT claims nothing there any more.  0 = handed in;
 * COL-Share's gain_held when it has no sites (1 an old RAW-View 0.4.0 holds them, 4 a site not stock, 5 refused,
 * 6 no cave), 7 a COL-Share before api v4, 8 gain() refused.  Anything but 0: only the gain rule is off. */
static u32 lvb_gain_install(struct lut4_state *s, struct lvb_mem *M) {
    const struct sl_svc *svc = s->svc;
    const struct cols_api *api = s->cols.api;
    M->gn.magic = 0; M->gn.eff = 0; M->gn.p08[0] = M->gn.p08[1] = 0; M->gn.na = M->gn.nb = 0;
    M->gn.sel[0] = M->gn.sel[1] = 0; M->gn.draw = M->gn.nsw = 0;
    {   /* 0.2.2test: B's and the writer's words */
        u32 *w = &M->gn.sb, *end = &M->gn.nstuck + 1;
        while (w < end) *w++ = 0;
    }
    if (!api || api->version < COLS_API_V4 || !api->gain) return 7;
    if (api->gain_held != COLS_GAIN_HELD) return api->gain_held;
    M->gn.magic = LVB_GN_MAGIC;
    lvb_gain_sync(s);
    M->gx.magic = COLS_GAIN_MAGIC; M->gx.ctx = &M->gn; M->gx.gs = lvb_gs_stub; M->gx.dg = lvb_dg_stub;
    svc->publish(svc);
    if (api->gain(api, API_ID, &M->gx) != SL_OK) { M->gn.magic = 0; return 8; }
    return 0;
}

static u32 lvb_bw(u32 site, u32 to) {                  /* Thumb B.W site -> to (fpui_stock fst_hook_fv) */
    u32 off = to - (site + 4u), s = off >> 31, i1 = (off >> 23) & 1u, i2 = (off >> 22) & 1u;
    u32 j1 = (1u ^ i1) ^ s, j2 = (1u ^ i2) ^ s;
    u32 hw1 = 0xF000u | s << 10 | ((off >> 12) & 0x3FFu), hw2 = 0x9000u | j1 << 13 | j2 << 11 | ((off >> 1) & 0x7FFu);
    return hw1 | hw2 << 16;
}

/* after the stock YGAM write: ctx 0 (LV) or 1 (stills; 11-05 JPEGs came out red without it -- the joint fit
 * counts on YGAM) and a row from a .JFT on -> its words */
static USED void lvb_ygam_post(u32 ctx) {
    struct lut4_state *s = color_ctx();
    ctx &= 0xFFu;
    if (!s || !s->lvb.ready || ctx > 1u) return;
    const struct lvb_set *S = lvb_cur(s);
    if (!S || !S->jft) return;
    u32 base = lvb_rd(LVB_CTXBASE + 4u * ctx) + LVB_YG_SHADOW;
    for (u32 k = 0; k < 18u; k++) lvb_wr(base + 4u * k, S->ygam[k]);
    s->lvb.ygam_posts++;
}

static u32 lvb_fnv(const u8 *p, u32 n) { u32 h = 2166136261u; for (u32 i = 0; i < n; i++) h = (h ^ p[i]) * 16777619u; return h; }
static int16_t lvb_s16(const u8 *p) { return (int16_t)(p[0] | p[1] << 8); }
static u32 lvb_u16(const u8 *p) { return (u32)(p[0] | p[1] << 8); }
static u32 lvb_u32(const u8 *p) { return (u32)p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 | (u32)p[3] << 24; }
/* a .JFT header's version (+4) and axis (+60): 5 / 1 -> 1, 5 / 8 -> 8; anything else 0 = stale, converted again.
 * 0.2.2test (camera 2026-12-10, validation/20261210-lut021-cam 4): a file never said which axis it was made on when it
 * was axis 1 (version 1, +60 0) -- also every file the 0.2.0test line wrote for a wide cube (BMD Film): read as axis 1,
 * its tables clip at x D = 1.067 like stock.  Which cube is wide is known only with the cube parsed (lvb_axis), not
 * from the header or the catalogue, so every file older than version 5 is stale: each cube converts once more (the
 * Manager's On), then its file names its axis.  Version 4 / 8 (0.1.15 .. 0.2.1test) too: made without the axis-8
 * shift (jft.min_shift).  jft.py VERSION / unpack: the same rule. */
#define JFT_VER       5u
static u32 lvb_jft_ver(const u8 *b) {
    u32 v = lvb_u32(b + 4), a = lvb_u32(b + 60);
    return v == JFT_VER && (a == 1u || a == LVB_AXIS_WIDE) ? a : 0u;
}

/* \fpSup\LUTDATA\<sha[:8] hex>.JFT into p (>= 36 bytes); dir_only: just the folder.  The sup's own
 * files stay out of \fpSup\LUT\, which is the user's cubes alone (2026-11-06) */
static void lvb_jpath(char *p, const u8 *sha, int dir_only) {
    const char *pre = "\\fpSup\\LUTDATA\\";
    u32 n = 0;
    while (pre[n]) { p[n] = pre[n]; n++; }
    if (dir_only) { p[n - 1u] = 0; return; }
    /* 2026-11-10: a camera identity ("CAM1" + size, ..., +20 the name's fnv: import.c imp_identity) by its size AND
     * name -- sha[0..7] alone named two cubes of one size (Resolve's 33^3 exports) the same file: one LUT's tables
     * under the other's row.  Others (host sha256) as before.  jft.py path_for: the same rule. */
    u32 cam = sha[0] == 'C' && sha[1] == 'A' && sha[2] == 'M' && sha[3] == '1';
    for (u32 k = 0; k < 8u; k++) for (u32 h = 0; h < 2u; h++) {
        u32 i = cam ? (k < 4u ? 4u + k : 16u + k) : k;
        u32 d = (sha[i] >> (h ? 0 : 4)) & 15u; p[n++] = (char)(d < 10u ? '0' + d : 'a' + d - 10u);
    }
    p[n++] = '.'; p[n++] = 'J'; p[n++] = 'F'; p[n++] = 'T'; p[n] = 0;
}
/* The row's .JFT (jft.py, conv.c) into its set: 1 = used, 0 = none / stale / damaged */
static int lvb_jft_in(struct lut4_state *s, struct lvb_mem *M, struct lvb_set *S, const struct lib_entry *e, const u8 *b);
static int lvb_jft(struct lut4_state *s, struct lvb_mem *M, struct lvb_set *S, const struct lib_entry *e) {
    lvb_jpath(M->jpath, e->sha, 0);
    u32 *why = &s->lvb.jft_why[0];
    *why = 0;
    u8 *b = lvb_jbuf(s);
    if (!b) return *why = 0x20000u, 0;                   /* 2xxxx: no buffer */
    int got = s->svc->file_read(s->svc, M->jpath, b, JFT_BYTES);
    int used = got == (int)JFT_BYTES ? lvb_jft_in(s, M, S, e, b) : (*why = 0x10000u | ((u32)got & 0xFFFFu), 0);   /* 1xxxx: read */
    lvb_jbuf_done(s);
    return used;
}
static int lvb_jft_in(struct lut4_state *s, struct lvb_mem *M, struct lvb_set *S, const struct lib_entry *e, const u8 *b) {
    (void)M;
    u32 *why = &s->lvb.jft_why[0];
    const u8 *y = b + 64u;
    if (lvb_u32(b) != JFT_MAGIC || !lvb_jft_ver(b) || lvb_u32(b + 8) != 64u || lvb_u32(b + 12) != JFT_BYTES) return *why = 2, 0;
    S->axis = lvb_jft_ver(b);
    for (u32 i = 0; i < 8u; i++) if (b[16 + i] != e->sha[i]) return *why = 3, 0;
    if (lvb_u32(b + 24) != e->color || lvb_u32(b + 28) != e->gamma || lvb_u32(b + 32) != e->amount ||
        lvb_u32(b + 36) != e->matrix || lvb_u32(b + 40) != JFT_JFIT) return *why = 4, 0;
    if (lvb_fnv(y, JFT_BYTES - 64u) != lvb_u32(b + 56)) return *why = 5, 0;
    u32 shift = lvb_u32(y);
    if (shift > 2u || (S->axis == LVB_AXIS_WIDE && !shift)) return *why = 6, 0;   /* 0.2.2test: axis 8 has shift >= 1 */
    S->shift = shift;
    for (u32 k = 0; k < 9u; k++) { S->mat[k] = lvb_s16(y + 4 + 2 * k); S->mat1[k] = lvb_s16(y + JFT_PAY_M1 + 2 * k); }
    for (u32 c = 0; c < 3u; c++) for (u32 i = 0; i < LVB_N; i++) S->tone[c][i] = (u16)lvb_u16(y + 24 + 2 * (c * LVB_N + i));
    const u8 *yc = y + 24 + 6 * LVB_N, *cq = yc + 16, *yg = cq + 144;
    copy(S->ycm, (const void *)(uintptr_t)LVB_T28, LVB_N28 * LVB_R28);           /* the live YCMAT table (boot-filled Y) */
    u32 at = LVB_N28;
    for (u32 i = 0; i < LVB_N28; i++) if (lvb_u32(S->ycm + i * LVB_R28) == LVB_OFF) at = i;
    if (at == LVB_N28) return *why = 7, 0;
    copy(S->ycm + at * LVB_R28 + 4u, yc, 14u);
    copy(S->ceq, (const void *)(uintptr_t)LVB_T50, LVB_N50 * LVB_R50);
    at = LVB_N50;
    for (u32 i = 0; i < LVB_N50; i++) if (lvb_u32(S->ceq + i * LVB_R50) == LVB_OFF) at = i;
    if (at == LVB_N50) return *why = 8, 0;
    copy(S->ceq + at * LVB_R50 + 4u + 144u, cq, 144u);
    for (u32 k = 0; k < 18u; k++) S->ygam[k] = lvb_u32(yg + 4 * k);
    for (u32 k = 0; k < 3u; k++) S->jstats[k] = lvb_u32(b + 44 + 4 * k);
    {   /* JFIT v6: the CKNEE -- off, or the record's codes within their 9 / 5 bits */
        const u8 *kb = y + JFT_PAY_KN; u32 on = lvb_u32(kb);
        if (on > 1u) return *why = 9, 0;
        S->knee = 0;
        if (on) {
            for (u32 h = 0; h < 2u; h++)                              /* +4 kA +6 kC (+10 kB +12 kD): 9 bits; +8 sA +9 sC ...: 5 */
                if (lvb_u16(kb + 4 + 6 * h) > 0x1FFu || lvb_u16(kb + 6 + 6 * h) > 0x1FFu || kb[8 + 6 * h] > 31u || kb[9 + 6 * h] > 31u)
                    return *why = 9, 0;
            S->krec[0] = 0;                                           /* thr 0: every ISO (a key below it would assert) */
            for (u32 k = 1; k < 4u; k++) S->krec[k] = lvb_u32(kb + 4 * k);
            S->knee = 1;
        }
    }
    S->jft = 1;
    return 1;
}

/* From lc_attached (cols.c): claim our own sites -- MakerNote 0x124 / 0x12D / 0x34 / 0x129 and the YGAM
 * writer (one refusal: nothing written; the root words are COL-Share's), veneers, patches.  0 = ready. */
static int lvb_install(struct lut4_state *s) {
    const struct sl_svc *svc = s->svc;
    struct lvb_mem *M = lvb_mem(s);
    s->lvb.magic = LVB_MAGIC;
    if (!M || svc->version < 6u) return 1;
    if (!s->cols.attached) return 2;                     /* no COL-Share: no LUT row would turn it on */
    u32 stock[2];
    if (lvb_rd(LVB_S124) != LVB_W124 || lvb_rd(LVB_S12D) != LVB_W12D || lvb_rd(LVB_S34) != LVB_W34) return 4;
    if (lvb_rd(LVB_S129) != LVB_W129 || lvb_rd(LVB_YGW) != LVB_YGW_W) return 4;
    for (u32 k = 0; k < LVB_ROOTW; k++)                  /* the DNG's root: all stock (COL-Share's snapshot) */
        M->shadow[k] = s->cols.api->stock_root ? s->cols.api->stock_root[k] : lvb_rd(LVB_ROOT + 4u * k);
    stock[0] = LVB_W124; if (svc->claim(svc, LVB_S124, 4u, stock, SL_EXCL) != SL_OK) return 5;
    stock[0] = LVB_W12D; if (svc->claim(svc, LVB_S12D, 4u, stock, SL_EXCL) != SL_OK) return 5;
    stock[0] = LVB_W34; if (svc->claim(svc, LVB_S34, 4u, stock, SL_EXCL) != SL_OK) return 5;
    stock[0] = LVB_W129; if (svc->claim(svc, LVB_S129, 4u, stock, SL_EXCL) != SL_OK) return 5;
    stock[0] = LVB_YGW_W; if (svc->claim(svc, LVB_YGW, 4u, stock, SL_EXCL) != SL_OK) return 5;
    {   /* JFIT v6, the CKNEE: the three desc 0x1F words (en, up) first, then the three {table, count} -- the loader's
         * journal writes back in claim order, so at power-off en is 0 before a pointer goes back to the stock record
         * (with en 1 the stock record's zeros would be knee 0 / slope 0).  A refusal leaves only the CKNEE stock. */
        u32 ok = 1;
        for (u32 i = 0; i < 3u && ok; i++) { stock[0] = 0; ok = svc->claim(svc, lvb_kdesc(i), 4u, stock, SL_EXCL) == SL_OK; }
        for (u32 i = 0; i < 3u && ok; i++) {
            stock[0] = lvb_kstock(i); stock[1] = 1u;
            ok = svc->claim(svc, lvb_kptr(i), 8u, stock, SL_EXCL) == SL_OK;
        }
        M->kn.magic = LVB_KN_MAGIC; M->kn.claimed = ok; M->kn.on = M->kn.pend = M->kn.buf = 0;
    }
    u32 v = svc->cave_alloc(svc, 64u + 24u);
    if (!v || (v & 7u)) return 6;
    for (u32 k = 0; k < 4u; k++) {
        struct dng_ctx *c = &s->lvb.ctx[k];
        c->s = s; c->wrap = (u32)(uintptr_t)(k == 2u ? (void *)&lvb_live : k == 1u ? (void *)&lvb_tone_slot : (void *)&lvb_root);
        c->original = k == 2u ? LVB_LIVE : k == 1u ? LVB_GETTONE : 0xC02D5DF0u; c->kind = 0x10u + k;   /* 3: 0x129's root */
        lvb_wr(v + 16u * k, VENEER_IP); lvb_wr(v + 16u * k + 4u, VENEER_PC);
        lvb_wr(v + 16u * k + 8u, (u32)(uintptr_t)c); lvb_wr(v + 16u * k + 12u, (u32)(uintptr_t)dng_stub & ~1u);
    }
    {   /* YGAM: cave veneer (Thumb ldr.w pc, [pc]) and trampoline (push {r4-r7}; mov r4, r0; ldr.w pc, [pc]; fn+4) */
        u32 ve = v + 64u, tr = v + 72u;
        lvb_wr(ve, 0xF000F8DFu); lvb_wr(ve + 4u, ((u32)(uintptr_t)lvb_ygam_stub & ~1u) | 1u);
        lvb_wr(tr, LVB_YGW_W); lvb_wr(tr + 4u, 0xF000F8DFu); lvb_wr(tr + 8u, (LVB_YGW + 4u) | 1u);
        u32 w = (u32)(uintptr_t)lvb_ygam_words & ~1u;
        lvb_wr(w, tr | 1u); lvb_wr(w + 4u, ((u32)(uintptr_t)&lvb_ygam_post & ~1u) | 1u);
    }
    svc->publish(svc);
    lvb_wr(LVB_S124, cl_bl(LVB_S124, v)); lvb_wr(LVB_S12D, cl_bl(LVB_S12D, v + 16u));
    lvb_wr(LVB_S34, cl_bl(LVB_S34, v + 32u)); lvb_wr(LVB_S129, cl_bl(LVB_S129, v + 48u));
    lvb_wr(LVB_YGW, lvb_bw(LVB_YGW, v + 64u));
    svc->publish(svc);
    s->lvb.ready = 1;
    s->lvb.gain_result = LUT_BISECT == 4 ? 0x99u : lvb_gain_install(s, M);   /* a refusal: only the gain rule is off */
    return 0;
}

/* JFIT v6: the CKNEE follows the set the roots show (lvb_cur, root+0x08), from the UI thread only (the one writer:
 * lvb_refresh, lvb_preview -- every place a record moves).  On: our record first (into the one the ISP is not reading),
 * published, then the three pointers, then en = 1, up = 1 (Monit, Movie).  Off: en = 0 first -- the stock path writes
 * 0x1FF / 0x10, whatever the pointer -- with up still 1 so the periodic post puts that into ctx0; at a later call, at
 * least LVB_KN_HOLD after, the stock pointers back, then up = 0.  The pointers only ever point at the stock record or
 * one of ours (resident, thr 0), and en is 1 only while they point at ours: never en 1 on the stock zeros. */
static void lvb_knee(struct lut4_state *s) {
    struct lvb_mem *M = lvb_mem(s);
    if (!M || M->kn.magic != LVB_KN_MAGIC || !M->kn.claimed) return;
    const struct lvb_set *S = lvb_cur(s);
    if (S && S->jft && S->knee) {
        u32 b = M->kn.buf;
        if (!(M->kn.on || M->kn.pend) || !library_same(M->kn.rec[b], S->krec, 16u)) {
            if (M->kn.on || M->kn.pend) b ^= 1u;                      /* the pointers may be on rec[buf]: the other one */
            copy(M->kn.rec[b], S->krec, 16u);
            s->svc->publish(s->svc);
            M->kn.switches++;
        }
        u32 at = (u32)(uintptr_t)M->kn.rec[b];
        for (u32 i = 0; i < 3u; i++) { lvb_kw(lvb_kptr(i), at); lvb_kw(lvb_kptr(i) + 4u, 1u); }
        __asm__ volatile("dmb" ::: "memory");
        for (u32 i = 0; i < 3u; i++) lvb_kb(lvb_kdesc(i), 1u);
        lvb_kb(LVB_KE_MON + 1u, 1u); lvb_kb(LVB_KE_MOV + 1u, 1u);
        if (!M->kn.on) M->kn.enables++;
        M->kn.buf = b; M->kn.on = 1; M->kn.pend = 0;
        return;
    }
    if (M->kn.on) {
        for (u32 i = 0; i < 3u; i++) lvb_kb(lvb_kdesc(i), 0u);
        M->kn.on = 0; M->kn.pend = 1; M->kn.offs++;
        M->kn.t_off = FW(LVB_MS, u32 (*)(void))();
        return;
    }
    if (M->kn.pend && FW(LVB_MS, u32 (*)(void))() - M->kn.t_off >= LVB_KN_HOLD) {
        for (u32 i = 0; i < 3u; i++) { lvb_kw(lvb_kptr(i), lvb_kstock(i)); lvb_kw(lvb_kptr(i) + 4u, 1u); }
        __asm__ volatile("dmb" ::: "memory");
        lvb_kb(LVB_KE_MON + 1u, 0u); lvb_kb(LVB_KE_MOV + 1u, 0u);
        M->kn.pend = 0; M->kn.restores++;
    }
}

/* After every state change (choices(), cols_sync(), a pick): the set of the active row -- made if the row,
 * its colour, gamma, strength or matrix moved -- and the records: that row's set, every other row stock.
 * A set comes from the row's .JFT; a row without a current one (its strength moved since the conversion:
 * the file's key holds the strength, conv_ok's does not) is fitted from its cube, loaded into a borrowed asset
 * area with borrowed samples (borrow.c) -- both returned before this returns.  The set itself is borrowed first
 * (small, before the big areas take the first hole) and kept while it is the shown one; the previous set is
 * given back only after COL-Share holds no record in it (its root then points at the new set or stock).
 * Never while recording. */
static int lvb_borrow_fit(struct lut4_state *s) {               /* the largest first: it takes the first big hole */
    if (!lut_borrow(s, &s->b_asset, s->cfg->asset_cap)) return 0;
    if (lut_borrow(s, &s->b_fit, sizeof(struct lvb_fitmem))) return 1;
    lut_return(s, &s->b_asset);
    return 0;
}
static void lvb_refresh_sets(struct lut4_state *s);
static void lvb_gain_sync(struct lut4_state *s);
/* 0.2.3test: the COLOR box moved entry `index`'s window (cols.c lc_strength_set, saved): its sets B may show take it, the
 * writer (woken) makes their tables again -- a set the writer is in only changes win (an i32 it reads once per table) */
#define LVB_WUP_TSK 0xC01F8ED4u             /* tk_wup_tsk (conv.c TK_WUP_TSK) */
static void lvb_window(struct lut4_state *s, u32 index) {
    struct lvb_set *X[2] = {lvb_held(s), lvb_prevset(s)};
    if (!s->library || index >= s->library->h.count) return;
    i32 w = lvb_win_of(&s->library->entries[index]);
    for (u32 j = 0; j < 2u; j++) if (X[j] && X[j]->ok && X[j]->key[0] == index) X[j]->gs.win = w;
    if (s->conv.tid > 0) FW(LVB_WUP_TSK, int (*)(int))(s->conv.tid);
}
static int conv_worker(struct lut4_state *s);
/* 0.2.2test: the worker (conv.c) is the window's writer too -- started once a set is shown with the gain rule ours */
static void lvb_writer(struct lut4_state *s) {
    struct lvb_mem *M = lvb_mem(s);
    if (M && M->gn.magic == LVB_GN_MAGIC && (M->gn.sel[0] || M->gn.sel[1])) conv_worker(s);
}
static void lvb_refresh(struct lut4_state *s) { lvb_refresh_sets(s); lvb_knee(s); lvb_gain_sync(s); lvb_writer(s); }   /* the CKNEE, the gain rule's sets after the records */
static void lvb_refresh_sets(struct lut4_state *s) {
    struct lvb_mem *M = lvb_mem(s);
    struct lut_cols *L = &s->cols;
    if (!s->lvb.ready || !M || !s->library || !L->attached || library_busy()) return;
    if (s->b_asset.raw || s->b_fit.raw) return;         /* inside someone's load (none does): theirs, not ours to return */
    u32 active = s->library->h.active, n = L->n, err = 0, row = 0;
    for (u32 j = 0; j < n; j++) if (L->map[j] == active) row = j + 1u;
    /* the active entry as it runs now (lut4_strength moves s->amount alone), put back after */
    u32 k_color = s->color, k_gamma = s->gamma, k_amount = s->amount;
    int k_status = s->file_status;
    struct lvb_set *S = lvb_held(s), *V = lvb_prevset(s), *keep = 0, *N = 0;
    struct lut_area nb = {0, 0, 0};
    if (row) {
        const struct lib_entry *e = &s->library->entries[active];
        u32 now = s->file_status == OK;
        u32 key[7] = {active, 0, 0, now ? k_color : e->color, now ? k_gamma : e->gamma, now ? k_amount : e->amount, e->matrix};
        copy(&key[1], e->sha, 8u);
        if (S && S->keyed && library_same(key, S->key, sizeof key)) keep = S->ok ? S : 0;   /* held already */
        else if (V && V->ok && library_same(key, V->key, sizeof key)) keep = V;   /* the cursor's preview: picked */
        else if (s->lvb.failed && library_same(key, s->lvb.fail_key, sizeof key)) err = s->lvb.result;   /* failed: not again */
        else if (!(N = lvb_borrow_set(s, &nb))) err = 0x600u;   /* again next time */
        else {
            s->lvb.sets++;
            copy(N->key, key, sizeof key); N->keyed = 1; N->ok = 0; N->jft = 0; N->knee = 0;
            if (lvb_jft(s, M, N, e)) {                     /* converted: the file's tables, no fit */
                int rc = lvb_build(M, N);
                if (rc) { err = (u32)(0x400 | rc); N->jft = 0; }
                else { N->ok = 1; s->lvb.jfts++; N->gs.win = lvb_win_of(e); lvb_win_service(s, &N->gs); }
            } else if (!lvb_borrow_fit(s)) err = 0x500u;    /* no area: again at the next refresh */
            else {
                int rc = library_load_index(s, active);
                if (rc != OK) err = (u32)(0x300 | (rc & 0xFF));
                else {
                    s->color = key[3]; s->gamma = key[4]; s->amount = key[5];
                    lvb_c2x(s, e);
                    s->lvb.fits++;
                    s->lvb.axis = lvb_axis(s);
                    rc = lvb_fit(s, (struct lvb_fitmem *)(void *)s->b_fit.p, N, 0u,   /* the grid as before (0.1.15test); */
                                 s->lvb.axis == LVB_AXIS_WIDE ? 1u : 0u);              /* 0.2.2test: axis 8 shift >= 1 */
                    s->lvb.axis = 1u;
                    if (rc != OK) err = (u32)(0x100 | (rc & 0xFF));
                    else if ((rc = lvb_build(M, N)) != 0) err = (u32)(0x200 | rc);
                    else { N->ok = 1; N->gs.win = lvb_win_of(e); lvb_win_service(s, &N->gs); }
                }
            }
            if (N->ok) keep = N;
            else if (err != 0x500u) { copy(s->lvb.fail_key, key, sizeof key); s->lvb.failed = 1; }   /* done, or failed: not again */
        }
    }
    if (keep) s->lvb.failed = 0;
    lut_return(s, &s->b_asset); lut_return(s, &s->b_fit);
    s->asset = 0; s->file_status = k_status;
    s->color = k_color; s->gamma = k_gamma; s->amount = k_amount;
    lvb_stockrec(&M->stock);
    const struct cols_api *api = L->api;
    for (u32 k = 0; k < L->nrecd; k++) {                 /* keys no longer rows: their records withdrawn */
        u32 still = 0;
        for (u32 j = 0; j < n; j++) still |= L->map[j] == L->recd[k];
        if (!still) api->set_record(api, API_ID, L->recd[k], 0);
    }
    s->svc->publish(s->svc);                             /* the tables reach memory before the ISP is told */
    for (u32 j = 0; j < n; j++) {                        /* the active row first: the root moves off the old set */
        u32 jj = row ? (j == 0 ? row - 1u : j <= row - 1u ? j - 1u : j) : j;
        api->set_record(api, API_ID, L->map[jj], keep && jj + 1u == row ? &keep->crec : &M->stock);
        L->recd[j] = L->map[jj];
    }
    L->nrecd = n;
    /* nothing of COL-Share's points into a set we do not keep now: give it back */
    /* 0.2.2test: lvb_retire first -- B's and the worker's pointers off it, no worker in it (never seen: kept, not freed) */
    if (S && S != keep) { if (lvb_retire(s, S)) { lut_return(s, &s->b_set); s->lvb.set_returns++; } else s->b_set.raw = 0; }
    if (V && V == keep) { s->b_set = s->b_prev; s->b_prev.raw = 0; s->b_prev.p = 0; s->b_prev.n = 0; }   /* promoted */
    else if (V) { if (lvb_retire(s, V)) { lut_return(s, &s->b_prev); s->lvb.set_returns++; } else s->b_prev.raw = 0; }
    if (N && N != keep) { lut_return(s, &nb); s->lvb.set_returns++; }
    if (N && N == keep) s->b_set = nb;
    s->lvb.keyed = 1;
    u32 sup = 0, key = COLS_NONE, shown = 0;
    if (api->shown(api, &sup, &key) && sup == API_ID)
        for (u32 j = 0; j < n; j++) if (L->map[j] == key) shown = j + 1u;
    s->lvb.installed = shown && shown == row && keep;
    if (s->lvb.installed) { copy(s->lvb.mat, keep->mat, sizeof keep->mat); s->lvb.shift = keep->shift; }
    if (err) s->lvb.result = err;                       /* the last failure stays until a row shows */
    else if (!row) s->lvb.result = 0;
    if (s->lvb.installed) s->lvb.result = 1;
}

/* COL-Share's v3 preview (cs_cursor, after the setter's root write; UI thread, menu open, not recording): the
 * cursor is on our row `key` (a library index) or off our rows (COLS_NONE).  The row's set from its .JFT only
 * (a fit takes seconds: such a row stays stock until it is picked), into a new borrowed area, handed to COL-Share
 * (the root moves to it at once); the previous preview set goes back after its record is the stock one.  Held at
 * most: the active row's set + this one (+ the new one while it is made).  Cost a step: one .JFT read (12.8 KB)
 * and ~26 KB of table copies (test_capacity counts the instructions). */
static void lvb_preview_set(struct lut4_state *s, u32 key);
static void lvb_preview(struct lut4_state *s, u32 key) { lvb_preview_set(s, key); lvb_knee(s); lvb_gain_sync(s); lvb_writer(s); }
static void lvb_preview_set(struct lut4_state *s, u32 key) {
    struct lvb_mem *M = lvb_mem(s);
    struct lut_cols *L = &s->cols;
    if (!s->lvb.ready || !M || !s->library || !L->attached || library_busy()) return;
    if (s->b_asset.raw || s->b_fit.raw) return;
    const struct cols_api *api = L->api;
    struct lvb_set *S = lvb_held(s), *V = lvb_prevset(s), *N = 0;
    struct lut_area nb = {0, 0, 0};
    u32 want = key != COLS_NONE && key < s->library->h.count && lc_row_of(s, key);
    u32 k[7] = {0, 0, 0, 0, 0, 0, 0};
    if (want) {
        const struct lib_entry *e = &s->library->entries[key];
        k[0] = key; copy(&k[1], e->sha, 8u); k[3] = e->color; k[4] = e->gamma; k[5] = e->amount; k[6] = e->matrix;
        if (S && S->ok && library_same(k, S->key, sizeof k)) want = 0;          /* the active row: its set is shown */
        else if (V && V->ok && library_same(k, V->key, sizeof k)) return;     /* shown already */
        else if (!(N = lvb_borrow_set(s, &nb))) { s->lvb.preview_fail++; want = 0; }
        else {
            copy(N->key, k, sizeof k); N->keyed = 1; N->ok = 0; N->jft = 0; N->knee = 0;
            if (lvb_jft(s, M, N, e) && !lvb_build(M, N)) {
                N->ok = 1; s->lvb.previews++; s->lvb.jfts++;
                N->gs.win = lvb_win_of(e);                /* 0.2.3test: the cube's window */
                lvb_win_service(s, &N->gs);               /* 0.2.2test: the exact tables B saw last (nobody's yet) */
                s->svc->publish(s->svc);                  /* the tables reach memory before the ISP is told */
                api->set_record(api, API_ID, key, &N->crec);   /* the cursor's row (active in COL-Share): shown now */
            } else { s->lvb.preview_fail++; lut_return(s, &nb); N = 0; }
        }
    }
    if (V) {                                              /* the old preview: stock record first, then back */
        u32 vk = V->key[0];
        if (lc_row_of(s, vk)) api->set_record(api, API_ID, vk, &M->stock);
        if (lvb_retire(s, V)) { lut_return(s, &s->b_prev); s->lvb.set_returns++; } else s->b_prev.raw = 0;
    }
    if (N) s->b_prev = nb;
}
