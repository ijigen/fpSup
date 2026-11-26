/* AFTAP -- the AF statistics tap (fp 5.02, loader v4).  Design: README.md here,
 * plan notes/AFTAP_PLAN_2026-11-26.md.
 *
 * Two call sites inside the stock AF evaluation C023E9D0 (every one of its 11
 * callers goes through both, in this order, in the same task):
 *   S  C023E75C  bl C023E1A0  (in C023E6F8): the three AF-engine source planes
 *                were just memcpy'd by stock -- we copy the same DRAM buffers
 *   P  C023EB74  bl C023EC28  (in C023E9D0): H[51]/L[51] and the aggregates
 *                were just published -- we add them and commit the record
 * The hooks only copy into a bounded ring; our own task pushes it out of EP83
 * (FPP1, projects/isp-lab/notes/PUSH_PROTOCOL.md) with isp-lab's engine,
 * projects/isp-lab/sup/ix_push.c, compiled here unchanged.
 *
 * This header also stands in for isp-lab's ix_wr.h (same include guard): the
 * engine needs only wr_t.fw (dly, tick_us, start_xfer, end_xfer) and wr_t.px.
 * The PX_* values and the engine structs are copied from ix_wr.h;
 * test_aftap.py checks they still match it. */
#ifndef AFTAP_H
#define AFTAP_H
#include <stdint.h>

/* ---- the push engine's view of ix_wr.h (do not change: test_aftap checks) ---- */
#define REC_CORE_WR_H 1                  /* ix_push.c's #include "ix_wr.h" is then empty */
typedef struct {
    void     (*dly)(uint32_t ms);
    uint32_t (*tick_us)(void);
    int      (*start_xfer)(uint32_t phys);
    void     (*end_xfer)(uint32_t ctx);
} wr_fw;
typedef struct { uint32_t addr, len; } ix_seg;
typedef struct {
    uint32_t mode, source, frame_no, w, h, fmt, stride, flags, aux0, aux1, nseg;
    ix_seg   seg[4];
} ix_push_req;
#define PX_CTX        3u
#define PX_PHYS       7u
#define PX_TRB_DMA    0xC31E3238u
#define PX_TRB_CPU    0xC31E3264u
#define PX_DEAF       0xC31E38FCu
#define PX_DEPCMD     (0x2100C80Cu + 0x10u * PX_PHYS)
#define PX_CMD_START  6u
#define PX_CMD_UPDATE 7u
#define PX_MAX_TRB    64u
#define PX_MAX_SEG    4u
#define PX_TRB_MAX_LEN 0xFFFC00u
#define PX_HDR        256u
#define PX_MAGIC      0x31505046u
#define PX_TRB_MID    0x15u
#define PX_TRB_LAST   0x813u
enum { PX_SENT = 0, PX_SKIPPED = 1, PX_ERR_BAD = 2, PX_ERR_TIMEOUT = 3, PX_ERR_START = 4 };
typedef struct { uint32_t lo, hi, size, ctrl; } px_trb;
typedef struct {
    uint8_t  hdr[PX_HDR];
    px_trb   trb[PX_MAX_TRB];
    uint32_t armed;
    uint32_t last_trb;
    uint32_t saved_dma, saved_cpu;
    uint32_t owns;
    uint32_t seq[8], n_skip[8];
    uint32_t n_sent, n_bad, n_timeout, n_start_err, n_deaf, last_rc;
    uint32_t n_lost;
    uint64_t bytes;
} __attribute__((aligned(64))) ix_px_t;
typedef struct {
    wr_fw    fw;
    uint32_t pad[12];                    /* px on its own 64-byte lines */
    ix_px_t  px;
} wr_t;
/* static first: ix_push.c's definitions then have internal linkage (C11 6.2.2p4),
 * so the unit needs no relocation */
static uint32_t ix_push(wr_t *w, const volatile ix_push_req *q, uint32_t timeout_ms);
static void     ix_push_release(wr_t *w);

/* ---- fp 5.02 ---------------------------------------------------------------- */
#define SITE_S        0xC023E75Cu        /* bl C023E1A0, in C023E6F8 */
#define SITE_S_WORD   0xEBFFFE8Fu
#define SITE_S_NEXT   0xC023E1A0u
#define SITE_P        0xC023EB74u        /* bl C023EC28, in C023E9D0 */
#define SITE_P_WORD   0xEB00002Bu
#define SITE_P_NEXT   0xC023EC28u
/* C023E9D0's frame at P (push {r4,r5,r6,r7,sl,lr}; sub sp,#0x518): */
#define P_PARAM2      0x510u             /* str r5, [sp,#0x510]  (C023EA34) */
#define P_PARAM3      0x515u             /* strb r6, [sp,#0x515] (C023EA40) */
#define P_CALLER      0x52Cu             /* the saved lr: which of the 11 callers */
/* C023E6F8's SP at S, below C023E9D0's SP at P (push 7 regs; sub sp,#0xD2C) */
#define S_BELOW_P     0xD48u

#define SLOT_TABLE    0xC340474Cu        /* FUN_c02aa8f8 rebuilds it on every call; 12 x 16 B */
#define SLOT_ENTRIES  12u                /* {id, index, kind (+8), ptr (+C)}; FUN_c02aa930 */
#define H_ARR         0xC32985E8u        /* saf_jdat_h[51] */
#define L_ARR         0xC32986B4u        /* saf_jdat_l[51] */
#define N_AREA        51u
#define AGG           0xC32915C4u        /* small H, main H, small L, main L */
#define AGG_A8        0xC32915A8u
#define ROUTE         0xC32915B0u
#define AFPOS         0xC32914E0u        /* g_afpos */
#define AREA          0xC3291514u        /* chosen area */
#define MPOSM         0xC3291958u        /* i32[<=1000] sweep history */
#define MPOSM_IDX     0xC329153Cu
#define MPOSM_MAX     1000u
#define MOVIE_REC     0xC30338D0u        /* byte: MovieRecording (AF_HIGHRATE_RECORDER_CONTRACT) */

#define TICK_US       0xC002B6E0u
#define SLEEP_MS      0xC03705D8u
#define TK_CRE_TSK    0xC0016A58u
#define TK_STA_TSK    0xC0016BC0u
#define MEM_HEAP      0xC001CF78u        /* class 0 (USER), as colshare / lut */
#define MEM_GET       0xC001D038u
#define MEM_FREE      0xC001D2B8u
#define START_XFER    0xC01E6B81u        /* Thumb */
#define END_XFER      0xC01E6D49u        /* Thumb; ix_push.c never calls it (no mutant) */

/* ---- the record (one per C023E9D0 call, RECORD_BYTES) ---------------------- */
#define REC_MAGIC     0x31524641u        /* "AFR1" */
#define RECORD_BYTES  4096u
enum {
    R_MAGIC = 0x000, R_SEQ = 0x004, R_HITS_S = 0x008, R_HITS_P = 0x00C, R_T_S = 0x010, R_T_P = 0x014,
    R_COPY_US = 0x018, R_FLAGS = 0x01C, R_CALLER = 0x020, R_MODEL = 0x024, R_PARAM2 = 0x028,
    R_PARAM3 = 0x02C, R_SLOT_PTR = 0x030, R_SLOT_KIND = 0x03C, R_DROPS = 0x048, R_REC_SKIP = 0x04C,
    R_ROUTE = 0x050, R_AFPOS = 0x054, R_AGG = 0x058, R_AGG_A8 = 0x068, R_AREA = 0x06C,
    R_MPOSM_IDX = 0x070, R_MPOSM = 0x074,           /* 8 x i32: mposm[idx-7 .. idx], 0 below 0 */
    R_LENS = 0x094,                                 /* 6 words, phase 2 (CmdFocus C0356328): zero */
    R_SLOT0 = 0x100, R_SLOT1 = 0x500, R_SLOT5 = 0x900, /* 0x400 each; kind 0 = u16[256] in the first 0x200 */
    R_H = 0xD00, R_L = 0xDCC,
    R_COMMIT = 0xFF8, R_COMMIT_NOT = 0xFFC,
};
#define MPOSM_WIN     8u
#define LENS_WORDS    6u
enum {
    F_SLOTS = 1u << 0,                   /* S ran for this evaluation (paired by SP) */
    F_PUBLISHED = 1u << 1,               /* param3 != 1: stock wrote H/L this time */
    F_SLOT0 = 1u << 2, F_SLOT1 = 1u << 3, F_SLOT5 = 1u << 4,   /* that pointer was non-zero */
    F_UNPAIRED = 1u << 5,                /* an S was pending but its SP did not match */
};

/* ---- the state (in the block's BSS) ---------------------------------------- */
#define AFTAP_MAGIC   0x50544641u        /* "AFTP" */
#define AFTAP_LAYOUT  3u             /* 2: ur_* in the old pad (0.0.2test); 3: ur_func (0.0.3test) */
enum { LV_OFF = 0, LV_COUNT = 1, LV_RECORD = 2, LV_PUSH = 3 };
#define RING_MIN      4u
#define RING_MAX      64u
#define RING_DEFAULT  32u
#define PUSH_MAX_REC  16u                /* records per FPP1 image */
#define AFTAP_SOURCE  6u                 /* FPP1 source (1..5 are isp-lab's) */
#define AFTAP_FMT     7u
#define TASK_PRI      28u                /* AF Monitor's */
#define TASK_STACK    0x2000u
#define TASK_MS       20u
/* One USB reconnect after boot so the dev shell's EP83 bulk shape (USBFIX, isp-lab/cards/build_devshell.py)
 * reaches the host: at boot the camera has enumerated before the shell sup loaded.
 * 0.0.2test sent the shell lines "usb off" / "usb on": off dropped the device, on never brought it back
 * (live 2026-11-26, validation/20261126-aftap-v002/LOG.md).  Why (offline, notes/USB_SOFT_RECONNECT_RE_2026-11-26.md):
 * "on" only clears the disable value; the core keeps the null function object until something calls the
 * re-select entry C002C2A8 -- stock does that from the UI's UsbDoConnect1 on a cable plug.  So 0.0.3test calls
 * the stock entries itself: disable(1), wait, disable(0), re-select.  Not yet on the camera. */
enum { UR_WAIT = 0, UR_OFF = 1, UR_DONE = 2, UR_NOFIX = 3, UR_CHECK = 4, UR_PRE_FAIL = 5 };
#define UR_AFTER_MS   3000u              /* after the task's first step: every sup has loaded (isp-lab value) */
#define UR_OFF_MS     1500u              /* disable .. enable (the RE note's value; never measured) */
#define UR_CHECK_MS   2000u              /* after re-select: record the function object */
#define UR_GIVEUP_MS  30000u             /* no USBFIX by then: a release shell, never reconnect */
#define USBFIX_AT     0xC0032808u        /* the dev shell's first USBFIX word */
#define USBFIX_WORD   0xE3A03B01u        /* mov r3, #0x400: EP83 MPS 1024 */
#define USB_GET       0xC002C268u        /* (): the USB control object, initialised on first use (stock on/off call it first) */
#define USB_OBJ       0xC30783D8u        /* what it returns -- precheck */
#define USB_DISABLE   0xC002C420u        /* (obj, v): v 1 = disable ("usb off" C0418990), 0 = enable ("usb on" C04189C0) */
#define USB_RESELECT  0xC002C2A8u        /* (obj): re-select the function (UsbDoConnect1's call, C04BBB60) */
#define USB_CLASS     0xC307841Cu        /* vSts+0x34: 2 = PTP (the shell's interface) -- precheck */
#define USB_FUNC      0xC307851Cu        /* core+0xE8: the current function object */
#define USB_FUNC_PTP  0xC307AE88u        /* the PTP object -- precheck and success */
#define USB_DISVAL    0xC3078428u        /* vSts+0x40: the disable value, 0 -- precheck */

struct aftap {
    /* host-readable, fixed offsets (build.json "state") */
    uint32_t magic, layout;
    uint32_t level;                      /* host-written: LV_*; anything else = off */
    uint32_t ring_want;                  /* host-written: slots (RING_MIN..RING_MAX; 0 = default) */
    uint32_t hits_s, hits_p;             /* hook returns seen at level >= count */
    uint32_t in_s, in_p, overlaps;       /* re-entry marks; overlaps latches recording off */
    uint32_t rec_skip;                   /* evaluations while MovieRecording */
    uint32_t drops;                      /* ring full at S/P: evaluation not recorded */
    uint32_t unpaired;                   /* S pending with a foreign SP at P */
    uint32_t head, tail, inflight;       /* records: committed / pushed+done / in the pending push */
    uint32_t ring, ring_raw, ring_cap;   /* uncached ring, the allocator's pointer, slots */
    uint32_t gate;                       /* 1: hooks may write the ring */
    uint32_t pend, pend_sp, pend_t;      /* S done for slot `pend` (1 + index; 0 none) */
    uint32_t copy_us_max;
    uint32_t n_alloc, n_alloc_fail, n_free, n_free_wait;
    uint32_t n_push, n_push_skip, n_push_err, n_release;
    uint32_t task_id, task_steps;
    uint32_t next_s, next_p;             /* the native targets (the stock words' targets) */
    uint32_t fn_s, fn_p;                 /* our C entries (Thumb) for the ARM stubs */
    uint32_t lens[LENS_WORDS];           /* phase 2, unused */
    uint32_t run;                        /* the task body (Thumb), for the ARM task entry */
    uint32_t ur_state, ur_t0, ur_t;      /* the one USB reconnect after boot: UR_*, first step / last action tick_us */
    uint32_t ur_func;                    /* USB_FUNC 2 s after re-select; at UR_PRE_FAIL: which check (1 class, 2 func, 3 disable, 4 object) */
    wr_t     w;                          /* the push engine; px 64-aligned */
};

#endif
