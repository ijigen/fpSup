/* AFTAP -- see aftap.h and README.md.  One -fropi Thumb unit (build.py), the
 * two site stubs ARM.  Nothing here waits or touches USB in hook context. */
#include "sloader4.h"
#include "aftap.h"
#include "ix_push.c"                     /* projects/isp-lab/sup, unchanged */

typedef uint32_t u32;
typedef uint8_t u8;

#ifndef AFTAP_LEVEL
#define AFTAP_LEVEL LV_COUNT             /* 0.0.1test ships counting only (first live step) */
#endif

#define XSTR(x) STR(x)
#define STR(x) #x
#define O_NEXT_S 132
#define O_NEXT_P 136
#define O_FN_S   140
#define O_FN_P   144
#define O_RUN    172
_Static_assert(__builtin_offsetof(struct aftap, next_s) == O_NEXT_S, "stub offsets");
_Static_assert(__builtin_offsetof(struct aftap, next_p) == O_NEXT_P, "stub offsets");
_Static_assert(__builtin_offsetof(struct aftap, fn_s) == O_FN_S, "stub offsets");
_Static_assert(__builtin_offsetof(struct aftap, fn_p) == O_FN_P, "stub offsets");
_Static_assert(__builtin_offsetof(struct aftap, run) == O_RUN, "stub offsets");
_Static_assert(__builtin_offsetof(struct aftap, w) % 64 == 0, "engine alignment");
_Static_assert(__builtin_offsetof(wr_t, px) % 64 == 0, "engine alignment");
_Static_assert(R_L + 4 * N_AREA <= R_COMMIT, "record layout");
_Static_assert(R_MPOSM + 4 * MPOSM_WIN <= R_LENS && R_LENS + 4 * LENS_WORDS <= R_SLOT0, "record layout");

/* The stubs.  Entered from the site's bl through an 8-byte cave veneer (ldr pc):
 * every register, SP and the native's stack arguments are as the site left them.
 * The native runs first with exactly that state, returns to 1:, then our C runs
 * at the site's SP (below it: as deep as any callee) with the native's r0/r1 kept,
 * and we leave to the site's continuation.  r2, r3, ip, lr: dead after a call.
 * C entry: (state, site SP, r4). */
__asm__(
"   .text\n"
"   .balign 4\n"
"   .arm\n"
"   .type   aftap_stub_s, %function\n"
"aftap_stub_s:\n"
"   adr     lr, 1f\n"
"   ldr     ip, aftap_ctx\n"
"   ldr     pc, [ip, #" XSTR(O_NEXT_S) "]\n"
"1: mov     r2, sp\n"
"   push    {r0, r1}\n"
"   ldr     r0, aftap_ctx\n"
"   mov     r1, r2\n"
"   mov     r2, r4\n"
"   ldr     ip, [r0, #" XSTR(O_FN_S) "]\n"
"   blx     ip\n"
#ifndef AFTAP_MUT_DROP_R0
"   pop     {r0, r1}\n"
#else
"   add     sp, sp, #8\n"
#endif
"   ldr     pc, 2f\n"
"2: .word   0xC023E760\n"                /* SITE_S + 4 */
"   .size   aftap_stub_s, . - aftap_stub_s\n"
"   .type   aftap_stub_p, %function\n"
"aftap_stub_p:\n"
"   adr     lr, 1f\n"
"   ldr     ip, aftap_ctx\n"
"   ldr     pc, [ip, #" XSTR(O_NEXT_P) "]\n"
"1: mov     r2, sp\n"
"   push    {r0, r1}\n"
"   ldr     r0, aftap_ctx\n"
"   mov     r1, r2\n"
"   mov     r2, r4\n"
"   ldr     ip, [r0, #" XSTR(O_FN_P) "]\n"
"   blx     ip\n"
"   pop     {r0, r1}\n"
"   ldr     pc, 2f\n"
"2: .word   0xC023EB78\n"                /* SITE_P + 4 */
/* the task: the OS starts it in ARM state, exinf (the state) in r1 (AF Monitor's entry) */
"   .size   aftap_stub_p, . - aftap_stub_p\n"
"   .type   aftap_task_entry, %function\n"
"aftap_task_entry:\n"
"   mov     r0, r1\n"
"   ldr     ip, [r0, #" XSTR(O_RUN) "]\n"
"   bx      ip\n"
"   .size   aftap_task_entry, . - aftap_task_entry\n"
"aftap_ctx:\n"                           /* data, after the code: written once by sup_entry before arming */
"   .word   0\n"
"   .thumb\n");
extern const u8 aftap_stub_s[], aftap_stub_p[], aftap_task_entry[];
extern const u32 aftap_ctx[];                    /* const for -fropi (PC-relative); written once below */
_Static_assert(SITE_S + 4 == 0xC023E760u && SITE_P + 4 == 0xC023EB78u, "continuations in the stubs");

static inline u32 rd(u32 a) { return *(volatile const u32 *)(uintptr_t)a; }
static inline u32 rd8(u32 a) { return *(volatile const u8 *)(uintptr_t)a; }
static inline void wr(u32 a, u32 v) { *(volatile u32 *)(uintptr_t)a = v; }
static inline void dmb(void) { __asm__ volatile("dmb" ::: "memory"); }
static u32 tick(void) { return ((u32 (*)(void))TICK_US)(); }
static u32 recording(void) { return rd8(MOVIE_REC) != 0; }
static u32 level_of(const struct aftap *a) {
    u32 lv = *(volatile const u32 *)&a->level;
    return lv <= LV_PUSH ? lv : LV_OFF;              /* a damaged word fails closed */
}
static u32 slot_addr(const struct aftap *a, u32 i) { return a->ring + (i & (a->ring_cap - 1u)) * RECORD_BYTES; }

/* S: stock has just copied the three planes (FUN_c023e1a0).  The table it read
 * is the one FUN_c02aa8f8 rebuilt for its last lookup; we read it, call nothing. */
__attribute__((noinline, used)) static void aftap_on_s(struct aftap *a, u32 sp, u32 r4) {
    (void)r4;
    u32 lv = level_of(a);
    if (lv < LV_COUNT) return;
    if (a->in_s) { a->overlaps = 1; return; }        /* never join a running body */
    a->in_s = 1;
    dmb();
    a->hits_s++;
    if (lv >= LV_RECORD && !a->overlaps && a->gate && a->ring
#ifndef AFTAP_MUT_NO_REC_GATE
        && !recording()
#endif
#ifndef AFTAP_MUT_NO_FULL_CHECK
        && a->head - a->tail < a->ring_cap
#endif
        ) {
        u32 t0 = tick();
        u32 r = slot_addr(a, a->head);
        wr(r + R_MAGIC, 0);                          /* uncommitted until P */
        wr(r + R_COMMIT, 0); wr(r + R_COMMIT_NOT, 0);
        u32 valid = 0;
        for (u32 j = 0; j < 3; j++) {
            u32 id = j == 2u ? 5u : j, dst = R_SLOT0 + 0x400u * j, kind = 0, ptr = 0;
            for (u32 i = 0; i < SLOT_ENTRIES; i++) {         /* FUN_c02aa930: the first match */
                u32 e = SLOT_TABLE + 16u * i;
                if (rd(e) == id) { kind = rd(e + 8); ptr = rd(e + 12); break; }
            }
            wr(r + R_SLOT_PTR + 4 * j, ptr);
            wr(r + R_SLOT_KIND + 4 * j, kind);
            if (!ptr) continue;
            valid |= F_SLOT0 << j;
#ifndef AFTAP_MUT_SLOT5_FULL
            u32 n = (j == 2 && kind == 0) ? 0x200u : 0x400u;  /* stock: slot 5 kind 0 = u16[256] */
#else
            u32 n = 0x400u;
#endif
            for (u32 k = 0; k < n; k += 4) wr(r + dst + k, rd(ptr + k));
        }
        wr(r + R_FLAGS, valid);
        wr(r + R_HITS_S, a->hits_s);
        wr(r + R_T_S, t0);
        u32 us = tick() - t0;
        wr(r + R_COPY_US, us);
        if (us > a->copy_us_max) a->copy_us_max = us;
        a->pend_sp = sp;
        a->pend_t = t0;
        a->pend = 1u + a->head & (a->ring_cap - 1u);
    }
    dmb();
    a->in_s = 0;
}

/* P: C023E9D0 has published H/L and the aggregates; its frame is at sp. */
__attribute__((noinline, used)) static void aftap_on_p(struct aftap *a, u32 sp, u32 model) {
    u32 lv = level_of(a);
    if (lv < LV_COUNT) return;
    if (a->in_p) { a->overlaps = 1; return; }
    a->in_p = 1;
    dmb();
    a->hits_p++;
    if (lv >= LV_RECORD && !a->overlaps && a->gate && a->ring) {
        u32 pend = a->pend;
        a->pend = 0;
        if (
#ifndef AFTAP_MUT_NO_REC_GATE
            recording()
#else
            0
#endif
            ) a->rec_skip++;
#ifndef AFTAP_MUT_NO_FULL_CHECK
        else if (a->head - a->tail >= a->ring_cap) a->drops++;
#endif
        else {
            u32 idx = a->head & (a->ring_cap - 1u), r = slot_addr(a, a->head);
            u32 flags = 0;
            if (pend == idx + 1u) {
#ifndef AFTAP_MUT_NO_SP_PAIR
                if (a->pend_sp + S_BELOW_P == sp) flags = F_SLOTS | (rd(r + R_FLAGS) & (F_SLOT0 | F_SLOT1 | F_SLOT5));
                else { a->unpaired++; flags = F_UNPAIRED; }
#else
                flags = F_SLOTS | (rd(r + R_FLAGS) & (F_SLOT0 | F_SLOT1 | F_SLOT5));
#endif
            } else {
                wr(r + R_MAGIC, 0);
                wr(r + R_COMMIT, 0); wr(r + R_COMMIT_NOT, 0);
                wr(r + R_HITS_S, 0); wr(r + R_T_S, 0); wr(r + R_COPY_US, 0);
            }
            u32 p3 = rd8(sp + P_PARAM3);
            if (p3 != 1u) flags |= F_PUBLISHED;
            u32 seq = a->hits_p;
            wr(r + R_SEQ, seq);
            wr(r + R_HITS_P, seq);
            wr(r + R_T_P, tick());
            wr(r + R_FLAGS, flags);
            wr(r + R_CALLER, rd(sp + P_CALLER));
            wr(r + R_MODEL, model);
            wr(r + R_PARAM2, rd(sp + P_PARAM2));
            wr(r + R_PARAM3, p3);
            wr(r + R_DROPS, a->drops);
            wr(r + R_REC_SKIP, a->rec_skip);
            wr(r + R_ROUTE, rd(ROUTE));
            wr(r + R_AFPOS, rd(AFPOS));
            for (u32 k = 0; k < 4; k++) wr(r + R_AGG + 4 * k, rd(AGG + 4 * k));
            wr(r + R_AGG_A8, rd(AGG_A8));
            wr(r + R_AREA, rd(AREA));
            u32 mi = rd(MPOSM_IDX);
            wr(r + R_MPOSM_IDX, mi);
            for (u32 k = 0; k < MPOSM_WIN; k++) {
                u32 i = mi - (MPOSM_WIN - 1u) + k;            /* idx-7 .. idx */
                wr(r + R_MPOSM + 4 * k, (mi < MPOSM_MAX && i <= mi) ? rd(MPOSM + 4 * i) : 0);
            }
            for (u32 k = 0; k < LENS_WORDS; k++) wr(r + R_LENS + 4 * k, 0);
            for (u32 k = 0; k < N_AREA; k++) {
                wr(r + R_H + 4 * k, rd(H_ARR + 4 * k));
                wr(r + R_L + 4 * k, rd(L_ARR + 4 * k));
            }
#ifdef AFTAP_MUT_COMMIT_EARLY
            a->head++;
#endif
            wr(r + R_COMMIT, seq);
            wr(r + R_COMMIT_NOT, ~seq);
            dmb();
            wr(r + R_MAGIC, REC_MAGIC);
            dmb();
#ifndef AFTAP_MUT_COMMIT_EARLY
            a->head++;                                       /* the task may push it from here */
#endif
        }
    }
    dmb();
    a->in_p = 0;
}

/* ---- the task -------------------------------------------------------------- */
static u32 want_ring(const struct aftap *a) {
    u32 lv = level_of(a);
    return (lv == LV_RECORD || lv == LV_PUSH) && !recording();
}

static void ring_start(struct aftap *a) {
    u32 n = a->ring_want ? a->ring_want : RING_DEFAULT;
    if (n < RING_MIN) n = RING_MIN;
    if (n > RING_MAX) n = RING_MAX;
    while (n & (n - 1u)) n &= n - 1u;                /* a power of two: index = count & (cap - 1) */
    void *h = ((void *(*)(u32))MEM_HEAP)(0);
    u32 raw = h ? (u32)(uintptr_t)((void *(*)(void *, u32, u32, u32, u32))MEM_GET)(h, n * RECORD_BYTES + 64u, 0, 0, 0) : 0;
    if (!raw) {
        a->n_alloc_fail++;
        a->level = LV_COUNT;                         /* no retry loop: the host raises it again */
        return;
    }
    u32 un = raw >= 0xC0000000u ? raw - 0x80000000u : raw;   /* the ring is written and DMA'd uncached */
    a->ring_raw = raw;
    a->ring_cap = n;
    a->head = a->tail = a->inflight = 0;
    a->pend = 0;
    a->ring = (un + 63u) & ~63u;
    a->n_alloc++;
    dmb();
    a->gate = 1;
}

/* 1 when the ring is gone.  The hooks mark themselves before they read the gate,
 * so after gate = 0 a clear mark means no body can still be using the ring. */
static u32 ring_stop(struct aftap *a) {
    if (!a->ring) return 1;
    a->gate = 0;
    dmb();
#ifndef AFTAP_MUT_FREE_NO_WAIT
    if (a->in_s || a->in_p || (a->inflight && px_busy(&a->w))) { a->n_free_wait++; return 0; }
#endif
    a->ring = 0;
    dmb();
    void *h = ((void *(*)(u32))MEM_HEAP)(0);
    if (h) ((void (*)(void *, void *))MEM_FREE)(h, (void *)(uintptr_t)a->ring_raw);
    a->ring_raw = 0;
    a->head = a->tail = a->inflight = 0;
    a->pend = 0;
    a->n_free++;
    return 1;
}

static void push_some(struct aftap *a) {
    if (a->inflight) {
#ifndef AFTAP_MUT_ADVANCE_EARLY
        if (px_busy(&a->w)) return;                  /* those records are still the DMA's */
#endif
        a->tail += a->inflight;
        a->inflight = 0;
    }
    u32 n = a->head - a->tail;
    if (!n) return;
    u32 first = a->tail & (a->ring_cap - 1u), run = a->ring_cap - first;
    if (run > n) run = n;
    if (run > PUSH_MAX_REC) run = PUSH_MAX_REC;
    u32 base = slot_addr(a, a->tail);
    ix_push_req q;
    q.mode = 0;                                      /* never waits */
    q.source = AFTAP_SOURCE;
    q.frame_no = rd(base + R_SEQ);
    q.w = run;
    q.h = 0;
    q.fmt = AFTAP_FMT;
    q.stride = RECORD_BYTES;
    q.flags = 0;
    q.aux0 = a->drops;
    q.aux1 = a->hits_p;
    q.nseg = 1;
    q.seg[0].addr = base;
    q.seg[0].len = run * RECORD_BYTES;
    for (u32 k = 1; k < 4; k++) { q.seg[k].addr = 0; q.seg[k].len = 0; }
    u32 rc = ix_push(&a->w, &q, 0);
    if (rc == PX_SENT) { a->inflight = run; a->n_push++; }
    else if (rc == PX_SKIPPED) a->n_push_skip++;
    else a->n_push_err++;
#ifdef AFTAP_MUT_ADVANCE_EARLY
    if (rc == PX_SENT) { a->tail += a->inflight; a->inflight = 0; }
#endif
}

static int heap(u32 p) { return p >= HEAP_LO && p < HEAP_HI && !(p & 3u); }

static void dp_step(struct aftap *a, u32 now) {
    if (a->dp_state != DP_WAIT) return;
    if (!a->dp_t0) { a->dp_t0 = now | 1u; return; }
#ifndef AFTAP_MUT_DP_NO_FIX_CHECK
    if (rd(USBFIX_AT) != USBFIX_WORD || rd(TPL_EP83) != EP83_BULK) {
        if (now - a->dp_t0 >= DP_GIVEUP_MS * 1000u) a->dp_state = DP_NOFIX;
        return;
    }
#endif
    u32 why = 0, dev = rd(USB_DEVP), cfg = 0, ifc = 0, ep = 0, comp = 0;
    if (!heap(dev)) why = 1;
    else if (!heap(cfg = rd(dev + 0x20u))) why = 2;
    else if (!heap(ifc = rd(cfg + 0x20u))) why = 3;
    else if (!heap(ep = rd(ifc + 0xCu))) why = 4;
    else if (!heap(comp = rd(ifc + 0x10u))) why = 5;
    a->dp_ep = ep;
    if (why) { a->dp_why = why; a->dp_state = DP_PRE_FAIL; return; }
    u32 e = rd(ep + 0x10u), c0 = rd(comp + 0x10u), c1 = rd(comp + 0x14u);
    if (e == EP83_BULK && c0 == COMP_BULK && c1 == 0u) { a->dp_state = DP_ALREADY; return; }
#ifndef AFTAP_MUT_DP_NO_SHAPE_CHECK
    why = rd(ifc + 4u) != USB_IF_PTP ? 6u : e != EP83_INTR ? 7u : (c0 != COMP_INTR || c1 != COMP_BPI_INTR) ? 8u : 0u;
    if (why) { a->dp_why = why; a->dp_state = DP_PRE_FAIL; return; }
#endif
    wr(ep + 0x10u, EP83_BULK);
    wr(comp + 0x10u, COMP_BULK);
#ifndef AFTAP_MUT_DP_HALF
    wr(comp + 0x14u, 0u);
#endif
    dmb();
    if (rd(ep + 0x10u) != EP83_BULK || rd(comp + 0x10u) != COMP_BULK || rd(comp + 0x14u) != 0u) {
        a->dp_why = 9; a->dp_state = DP_PRE_FAIL; return;
    }
#ifndef AFTAP_MUT_DP_REPEAT
    a->dp_state = DP_DONE;
#endif
}

__attribute__((noinline, used)) static void aftap_step(struct aftap *a) {
    a->task_steps++;
    dp_step(a, tick());
    if (!want_ring(a)) {
        if (ring_stop(a) && a->w.px.owns && !px_busy(&a->w)) { ix_push_release(&a->w); a->n_release++; }
        return;
    }
    if (!a->ring) ring_start(a);
    if (!a->ring) return;
    if (!a->gate) { dmb(); a->gate = 1; }            /* a stop that waited, then wanted again */
    if (level_of(a) == LV_PUSH) push_some(a);
    else if (a->w.px.owns && !a->inflight && !px_busy(&a->w)) { ix_push_release(&a->w); a->n_release++; }
}

__attribute__((noinline, used)) static void aftap_run(struct aftap *a) {
    for (;;) {
        aftap_step(a);
        ((void (*)(u32))SLEEP_MS)(TASK_MS);
    }
}

static int task_start(struct aftap *a) {
    volatile u32 d[8];
    d[0] = (u32)(uintptr_t)a;
    d[1] = 0x41u;                                    /* TA_HLNG | TA_DSNAME */
    d[2] = (u32)(uintptr_t)aftap_task_entry;          /* ARM */
    d[3] = TASK_PRI;
    d[4] = TASK_STACK;
    d[5] = 0x50544641u;                              /* "AFTP" */
    d[6] = d[7] = 0;
    int id = ((int (*)(volatile u32 *))TK_CRE_TSK)(d);
    if (id < 1) return 0;
    a->task_id = (u32)id;
    return ((int (*)(int, u32))TK_STA_TSK)(id, 0) == 0;
}

static int supported_camera(void) {                 /* AF Monitor's fixed descriptor check */
    return rd(0xC0725FC8u) == 0x4D474953u && rd(0xC0725FCCu) == 0x70662041u && rd(0xC0725FD0u) == 0 &&
           rd(0xC0725FD4u) == 0x32302E35u && rd(0xC0725FD8u) == 0x0000302Eu;
}

static u32 bl_to(u32 site, u32 dest) { return 0xEB000000u | (((dest - site - 8u) >> 2) & 0xFFFFFFu); }

__attribute__((used)) int sup_entry(void *block, const struct sl_svc *svc, const char *path) {
    (void)path;
    if (!block || !svc || svc->version < 5u || !supported_camera()) return SL_RELEASE;
    const struct sl4_header *h = block;
    u32 off = (h->file_len + 63u) & ~63u;
    if (off < h->file_len || off > h->block_size || sizeof(struct aftap) > h->block_size - off) return SL_RELEASE;
    struct aftap *a = (struct aftap *)((uintptr_t)block + off);
    u32 sw = SITE_S_WORD, pw = SITE_P_WORD;
    if (svc->claim(svc, SITE_S, 4u, &sw, SL_EXCL) != SL_OK) return SL_RELEASE;
    if (svc->claim(svc, SITE_P, 4u, &pw, SL_EXCL) != SL_OK) return SL_RELEASE;   /* the core undoes S */
    a->next_s = svc->chain_next(svc, SITE_S, 0);
    a->next_p = svc->chain_next(svc, SITE_P, 0);
    if (a->next_s != SITE_S_NEXT || a->next_p != SITE_P_NEXT) return SL_RELEASE;
    u32 v = svc->cave_alloc(svc, 16u);
    if (!v || (v & 7u)) return SL_RELEASE;
    wr(v, 0xE51FF004u); wr(v + 4u, (u32)(uintptr_t)aftap_stub_s);   /* ldr pc, [pc, #-4]; .word */
    wr(v + 8u, 0xE51FF004u); wr(v + 12u, (u32)(uintptr_t)aftap_stub_p);
    a->magic = AFTAP_MAGIC;
    a->layout = AFTAP_LAYOUT;
    a->level = AFTAP_LEVEL;
    a->ring_want = RING_DEFAULT;
    a->fn_s = (u32)(uintptr_t)&aftap_on_s;
    a->fn_p = (u32)(uintptr_t)&aftap_on_p;
    a->run = (u32)(uintptr_t)&aftap_run;
    a->w.fw.dly = (void (*)(u32))SLEEP_MS;
    a->w.fw.tick_us = (u32 (*)(void))TICK_US;
    a->w.fw.start_xfer = (int (*)(u32))START_XFER;
    a->w.fw.end_xfer = (void (*)(u32))END_XFER;
    wr((u32)(uintptr_t)aftap_ctx, (u32)(uintptr_t)a);
    if (!task_start(a)) return SL_RELEASE;          /* nothing armed yet */
    svc->publish(svc);                               /* stubs, veneers, ctx before the sites */
    wr(SITE_S, bl_to(SITE_S, v));
    wr(SITE_P, bl_to(SITE_P, v + 8u));
    svc->publish(svc);
    return SL_KEEP;
}
