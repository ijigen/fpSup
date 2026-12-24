/* precap_abi.h -- Single source of truth for PreCap v0.2.0 ABI.
 *
 * Shared by:
 *   - precap.S          (ARM32 resident hooks & loader entry)
 *   - precap_ui.c       (Thumb -fropi UI & self-writeback persistence)
 *   - build_precap_sup.py / test_precap_sup.py
 *
 * Memory layout inside the Loader v4 sup block (base = block):
 *   +0x00 .. +0x2F : FSB4 header (SL4_HDR_LEN = 48 B)
 *   +0x30          : precap_entry (`b precap_entry_body`, 4 B)
 *   +0x34          : 4-byte alignment pad (.word 0)
 *   +0x38 .. +0x57 : pc_cfg (32 B persistent config, fixed file offset 0x38!)
 *   +0x58 ..       : ARM32 code, Thumb C blob (.incbin), precap_state, pc_name,
 *                    c_workspace (PC_SCRATCH_SIZE = 2048 B)
 *
 * Every field offset in pc_state fits inside ARM32 12-bit ldr/str immediate.
 */
#ifndef PRECAP_ABI_H
#define PRECAP_ABI_H

/* ---- Loader v4 & file/block fixed offsets -------------------------------- */
#define PC_SL4_HDR_LEN      0x30u
#define PC_CFG_CODE_OFF     0x08u   /* offset from precap_entry               */
#define PC_CFG_FILE_OFF     0x38u   /* offset in PreCap_v0.2.0.BIN (0x30+0x8) */
#define PC_CFG_SIZE         0x20u   /* 32 bytes                               */
#define PC_SCRATCH_SIZE     0x800u  /* 2048 bytes dedicated C/UI/OSD RAM      */

/* ---- Persistent config (pc_cfg) constants & defaults --------------------- */
#define PC_CFG_MAGIC        0x46434350u /* 'PCCF' little-endian               */
#define PC_CFG_VER          2u
#define PC_CFG_CSUM_SEED    0xA55A5AA5u

#define PC_DEF_ENABLED      0u      /* OFF by default on fresh install        */
#define PC_DEF_KEEP_N       6u      /* safe 14-bit DNG default (3 blk margin) */
#define PC_DEF_RATE_IDX     1u      /* 6 fps (167 ms)                         */
#define PC_DEF_TIMEOUT_IDX  1u      /* 30 s                                   */
#define PC_DEF_TRIGGER      0u      /* S1 half-press                          */
#define PC_DEF_OSD          0u      /* reserved (unused)                      */
#define PC_DEF_ALL_CONT     0u      /* High Cont only                         */

/* pc_cfg byte offsets */
#define PC_CFG_OFF_MAGIC    0x00u
#define PC_CFG_OFF_VER      0x04u
#define PC_CFG_OFF_ENABLED  0x08u
#define PC_CFG_OFF_KEEP_N   0x09u
#define PC_CFG_OFF_RATE     0x0Au
#define PC_CFG_OFF_TIMEOUT  0x0Bu
#define PC_CFG_OFF_TRIGGER  0x0Cu
#define PC_CFG_OFF_OSD      0x0Du
#define PC_CFG_OFF_ALL_CONT 0x0Eu
#define PC_CFG_OFF_RES0     0x0Fu
#define PC_CFG_OFF_RES1     0x10u
#define PC_CFG_OFF_RES2     0x14u
#define PC_CFG_OFF_RES3     0x18u
#define PC_CFG_OFF_CSUM     0x1Cu

/* Valid setting ranges & lookup values */
#define PC_RING_MAX         10u     /* max slots in P_KEEP ring               */
#define PC_RING_MIN         4u

#define PC_RATE_COUNT       4u
#define PC_RATE_US_0        250000u /* 0: 4 fps                               */
#define PC_RATE_US_1        167000u /* 1: 6 fps (default)                     */
#define PC_RATE_US_2        100000u /* 2: 10 fps                              */
#define PC_RATE_US_3        55000u  /* 3: 18 fps                              */

#define PC_TMO_COUNT        3u
#define PC_TMO_US_0         10000000u /* 0: 10 s                              */
#define PC_TMO_US_1         30000000u /* 1: 30 s (default)                    */
#define PC_TMO_US_2         60000000u /* 2: 60 s                              */

#define PC_TRIG_S1          0u      /* S1 half-press (4/5)                    */
#define PC_TRIG_AEL         1u      /* AEL back-button (0x24/0x25)            */

/* ---- Runtime state machine (P_STATE) ------------------------------------- */
#define PC_ST_IDLE          0u
#define PC_ST_ACTIVE        1u
#define PC_ST_DRAINING      2u
#define PC_ST_COMMITTING    3u      /* transient while commit_ring enqueues   */

#define PC_DEFER_NONE       0xFFFFFFFFu

/* ---- KeyMon hardware key codes (Sigma fp v5.02) -------------------------- */
#define PC_KEY_S1_ON        4u
#define PC_KEY_S1_OFF       5u
#define PC_KEY_S2_ON        6u
#define PC_KEY_S2_OFF       7u
#define PC_KEY_PLAY_ON      8u
#define PC_KEY_MENU_ON      0x0Au
#define PC_KEY_AEL_ON       0x24u
#define PC_KEY_AEL_OFF      0x25u
#define PC_KEY_MODE_ON      0x28u

/* ---- Gate status codes (P_GATE) ------------------------------------------ */
#define PC_GATE_OK          1u
#define PC_GATE_KIND_BASE   0x100u  /* 0x100 | (F_KIND(3) & 0xFF)             */
#define PC_GATE_CINE        0x200u  /* CINE mode active                       */
#define PC_GATE_NOT_READY   0x300u  /* firmware singleton not initialized     */

/* ---- pc_state field offsets (total P_STATE_N = 0x130 = 304 bytes) -------- */
/* 10-slot ring buffer: 10 * 16 B = 160 B (0x000..0x09F)                      */
/* slot layout: +0 ts_us, +4 job_id, +8 yuv, +12 site                         */
#define P_KEEP              0x000u

/* Core runtime state (0x0A0..0x0C0) */
#define P_STATE             0x0A0u  /* 0=IDLE, 1=PRE_ACTIVE, 2=PRE_DRAINING   */
#define P_DEFER_DROP        0x0A4u  /* 0xFFFFFFFF=none; deferred frame-0 id   */
#define P_HEAD              0x0A8u  /* ring head index [0..P_KEEP_N-1]        */
#define P_N                 0x0ACu  /* current ring occupancy [0..P_KEEP_N]   */
#define P_ORIGIN            0x0B0u  /* ts_us of newest ring slot              */
#define P_T0                0x0B4u  /* ts_us when pre-capture started         */
#define P_TMO               0x0B8u  /* 1 if current session timed out         */
#define P_LAST_COMMIT       0x0BCu  /* ring frames committed in last burst    */
#define P_COMMIT_TS         0x0C0u  /* ts_us of last commit (OSD +N flash)    */

/* Live config mirrors (0x0C4..0x0DC) -- updated from pc_cfg at boot & UI */
#define P_ON                0x0C4u  /* 0=OFF, 1=ON                            */
#define P_KEEP_N            0x0C8u  /* 4, 6, 8, or 10                         */
#define P_INTERVAL_US       0x0CCu  /* 250000 / 167000 / 100000 / 55000       */
#define P_TIMEOUT_US        0x0D0u  /* 10000000 / 30000000 / 60000000         */
#define P_TRIGGER           0x0D4u  /* 0=S1, 1=AEL                            */
#define P_OSD               0x0D8u  /* 0=OFF, 1=ON                            */
#define P_ALL_CONT          0x0DCu  /* 0=High Cont only, 1=High/Med/Low Cont  */

/* Telemetry counters (0x0E0..0x12C) */
#define P_COUNT_A           0x0E0u
#define P_COUNT_B           0x0E4u
#define P_SEQ               0x0E8u
#define P_DISP              0x0ECu
#define P_GATE              0x0F0u
#define P_INJ               0x0F4u
#define P_S1C               0x0F8u
#define P_TMOF              0x0FCu
#define P_HELD              0x100u
#define P_DROPPED           0x104u
#define P_EVICTED           0x108u
#define P_COMMITTED         0x10Cu
#define P_ABANDONED         0x110u
#define P_MUTED             0x114u
#define P_PLAYED            0x118u
#define P_FLICKER_SKIP      0x11Cu
#define P_HC_ENDS           0x120u
#define P_DEFER_HITS        0x124u
#define P_CONT_REROUTE      0x128u
#define P_SESS_KEEP_N       0x12Cu  /* latched keep_n for active ring session */

#define P_STATE_N           0x130u

/* ---- Firmware hook sites & stock instruction words (Sigma fp v5.02) ------ */
#define PC_SITE_A           0xC038F0E8u
#define PC_ORIG_A           0xE12FFF33u /* blx r3                             */
#define PC_SITE_B           0xC038F174u
#define PC_ORIG_B           0xE12FFF33u /* blx r3                             */
#define PC_SITE_D           0xC02DC108u
#define PC_ORIG_D           0xEB00000Au /* bl #0xc02dc138                     */
#define PC_SITE_S           0xC0381824u
#define PC_ORIG_S           0xEB009F55u /* bl #0xc03a9580 (SRec_post_0x2C)    */
#define PC_SITE_F           0xC0452754u
#define PC_ORIG_F           0xEB00F139u /* bl #0xc048ec40 (RecCapacityOsd)    */
#define PC_SITE_E           0xC038F738u
#define PC_ORIG_E           0xEBFF9FB8u /* bl #0xc0377620 (RawStop in HC_end) */
#define PC_SITE_C           0xC03881E8u
#define PC_ORIG_C           0xE92D4010u /* push {r4, lr} (ContSpeedIsHigh)    */

#ifndef __ASSEMBLER__
#include <stdint.h>

struct pc_cfg {
    uint32_t magic;
    uint32_t cfg_ver;
    uint8_t  enabled;
    uint8_t  keep_n;
    uint8_t  rate_idx;
    uint8_t  timeout_idx;
    uint8_t  trigger;
    uint8_t  osd;
    uint8_t  all_cont;
    uint8_t  reserved0;
    uint32_t reserved1;
    uint32_t reserved2;
    uint32_t reserved3;
    uint32_t checksum;
};

struct pc_slot {
    uint32_t ts_us;
    uint32_t job_id;
    uint32_t yuv;
    uint32_t site;
};

struct pc_state {
    struct pc_slot keep[PC_RING_MAX];   /* 0x000..0x09F */
    uint32_t p_state;                   /* 0x0A0 */
    uint32_t p_defer_drop;              /* 0x0A4 */
    uint32_t p_head;                    /* 0x0A8 */
    uint32_t p_n;                       /* 0x0AC */
    uint32_t p_origin;                  /* 0x0B0 */
    uint32_t p_t0;                      /* 0x0B4 */
    uint32_t p_tmo;                     /* 0x0B8 */
    uint32_t p_last_commit;             /* 0x0BC */
    uint32_t p_commit_ts;               /* 0x0C0 */
    uint32_t p_on;                      /* 0x0C4 */
    uint32_t p_keep_n;                  /* 0x0C8 */
    uint32_t p_interval_us;             /* 0x0CC */
    uint32_t p_timeout_us;              /* 0x0D0 */
    uint32_t p_trigger;                 /* 0x0D4 */
    uint32_t p_osd;                     /* 0x0D8 */
    uint32_t p_all_cont;                /* 0x0DC */
    uint32_t p_count_a;                 /* 0x0E0 */
    uint32_t p_count_b;                 /* 0x0E4 */
    uint32_t p_seq;                     /* 0x0E8 */
    uint32_t p_disp;                    /* 0x0EC */
    uint32_t p_gate;                    /* 0x0F0 */
    uint32_t p_inj;                     /* 0x0F4 */
    uint32_t p_s1c;                     /* 0x0F8 */
    uint32_t p_tmof;                    /* 0x0FC */
    uint32_t p_held;                    /* 0x100 */
    uint32_t p_dropped;                 /* 0x104 */
    uint32_t p_evicted;                 /* 0x108 */
    uint32_t p_committed;               /* 0x10C */
    uint32_t p_abandoned;               /* 0x110 */
    uint32_t p_muted;                   /* 0x114 */
    uint32_t p_played;                  /* 0x118 */
    uint32_t p_flicker_skip;            /* 0x11C */
    uint32_t p_hc_ends;                 /* 0x120 */
    uint32_t p_defer_hits;              /* 0x124 */
    uint32_t p_cont_reroute;            /* 0x128 */
    uint32_t p_sess_keep_n;             /* 0x12C */
};

typedef char pc_cfg_size_chk[(sizeof(struct pc_cfg) == PC_CFG_SIZE) ? 1 : -1];
typedef char pc_state_size_chk[(sizeof(struct pc_state) == P_STATE_N) ? 1 : -1];

/* Deterministic rotate-XOR checksum over the first 7 words (28 bytes). */
static inline uint32_t pc_cfg_checksum(const struct pc_cfg *c)
{
    const uint32_t *w = (const uint32_t *)c;
    uint32_t acc = PC_CFG_CSUM_SEED;
    unsigned i;
    for (i = 0; i < 7u; ++i) {
        acc = ((acc << 1) | (acc >> 31)) ^ w[i];
    }
    return acc;
}

static inline uint32_t pc_rate_to_us(uint32_t idx)
{
    if (idx == 0u) return PC_RATE_US_0;
    if (idx == 2u) return PC_RATE_US_2;
    if (idx >= 3u) return PC_RATE_US_3;
    return PC_RATE_US_1;
}

static inline uint32_t pc_timeout_to_us(uint32_t idx)
{
    if (idx == 0u) return PC_TMO_US_0;
    if (idx >= 2u) return PC_TMO_US_2;
    return PC_TMO_US_1;
}

/* C initialization entry point called by precap.S (Thumb entry).
 *   block   : sup block base (FSB4 header at +0x00, pc_cfg at +0x38)
 *   svc     : Loader v4 sl_svc table pointer
 *   state   : live struct pc_state inside the sup block
 *   cfg     : embedded struct pc_cfg inside the sup block (block + 0x38)
 *   scratch : PC_SCRATCH_SIZE (2048 B) dedicated RAM inside the sup block
 * Returns 0 on success (negative error is non-fatal to hooks).
 */
int precap_c_init(void *block, const void *svc,
                  struct pc_state *state, struct pc_cfg *cfg,
                  void *scratch);

#endif /* !__ASSEMBLER__ */
#endif /* PRECAP_ABI_H */
