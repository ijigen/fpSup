/* precap.S -- PreCap v0.2.0 resident ARM32 hooks & Loader v4 entry.
 *
 * Fixed block layout (base = block):
 *   +0x00 .. +0x2F : FSB4 header (48 B)
 *   +0x30          : precap_entry (`b precap_entry_body`, 4 B)
 *   +0x34          : alignment pad (4 B)
 *   +0x38 .. +0x57 : pc_cfg_blob (32 B persistent config, fixed file off 0x38)
 *   +0x58 ..       : ARM32 entry, 7 hook stubs, helpers
 *                    c_unit (.incbin C_BIN: precap_ui.c, Thumb)
 *                    precap_state (304 B = 0x130)
 *                    pc_name ("PreCap\0")
 *                    c_workspace (2048 B = 0x800)
 *
 * Position-independent: PC-relative `mov rX, pc` + symbol delta only; no
 * absolute data relocations.  Zero single-core spinlocks: critical sections
 * mask IRQ+FIQ via CPSR strictly around pure-RAM state/ring updates and NEVER
 * call firmware routines while masked.
 */
.syntax unified
.arm
.text

/* ---- Loader v4 constants ------------------------------------------------- */
.equ SL4_HDR_LEN,    0x30
.equ SL_OK,          0
.equ SL_KEEP,        0
.equ SL_RELEASE,     1
.equ SL_EXCL,        2

.equ SVC_CLAIM,      8
.equ SVC_CAVE,       20
.equ SVC_PUBLISH,    24

/* ---- Firmware routines (Sigma fp v5.02) ---------------------------------- */
.equ F_TICK_US,      0xC002B6E0
.equ F_KIND,         0xC0397B30
.equ F_KEYMON,       0xC02DBAF0
.equ F_ENQ,          0xC02DBBE8
.equ F_DISP,         0xC02DC138
.equ F_JOBDB,        0xC0374220
.equ F_JOBGET,       0xC03753C0
.equ F_CAP,          0xC03A4620
.equ F_REFUND,       0xC03A46B8
.equ F_RAWOBJ,       0xC0377348
.equ F_DROPRW,       0xC0377730
.equ F_DROPJB,       0xC0375030
.equ F_ENQUEUE,      0xC037AF20
.equ F_SREC_ENQ,     0xC03A9580     /* SITE_S orig: SRec_post_0x2C enqueue */
.equ F_OSD_CAP,      0xC048EC40     /* SITE_F orig: RecCapacityOsdUpdater  */
.equ F_RAWSTOP,      0xC0377620     /* SITE_E orig: RawStop in HC_end      */
.equ F_CONT_CONT,    0xC03881EC     /* SITE_C continuation after push      */
.equ F_SETTINGS,     0xC0057AE8     /* Settings singleton                  */
.equ F_IS_CINE,      0xC0058340     /* is_cine(settings)                   */
.equ F_MOVREC,       0xC0388990     /* XC_MovRecFunc::Instance             */
.equ F_GET_STATE,    0xC0389888     /* XC_MovRecFunc::GetState             */
.equ F_ICACHE,       0xC000EABC

/* ---- Firmware BSS singleton guards (Sigma fp v5.02) ---------------------- */
.equ SSTACK,         0xC3075670
.equ GUARD_SETTINGS, 0xC31AC570     /* C0057AE8 guard                      */
.equ GUARD_MOVREC,   0xC358DB0C     /* C0388990 guard                      */
.equ GUARD_JOBDB,    0xC35200D8     /* C0374220 guard                      */
.equ GUARD_RAWOBJ,   0xC35201D4     /* C0377348 guard                      */
.equ GUARD_CAP,      0xC359BE44     /* C03A4620 guard                      */

/* ---- Hook sites & verified stock instruction words ----------------------- */
.equ SITE_A,         0xC038F0E8
.equ SITE_B,         0xC038F174
.equ SITE_D,         0xC02DC108
.equ SITE_S,         0xC0381824
.equ SITE_F,         0xC0452754
.equ SITE_E,         0xC038F738
.equ SITE_C,         0xC03881E8

.equ ORIG_A,         0xE12FFF33     /* blx r3                              */
.equ ORIG_B,         0xE12FFF33     /* blx r3                              */
.equ ORIG_D,         0xEB00000A     /* bl #0xc02dc138                      */
.equ ORIG_S,         0xEB009F55     /* bl #0xc03a9580                      */
.equ ORIG_F,         0xEB00F139     /* bl #0xc048ec40                      */
.equ ORIG_E,         0xEBFF9FB8     /* bl #0xc0377620                      */
.equ ORIG_C,         0xE92D4010     /* push {r4, lr}                       */

.equ VENEER_N,       7
.equ JOB_RESV,       0xFFC
.equ JOB_ID,         0x10FC
.equ HC_STATE_ID,    0x11           /* XC_MovRecFunc HIGHCONT state        */

/* ---- Config & ABI constants (must match precap_abi.h) -------------------- */
.equ OFFS_CODE,      SL4_HDR_LEN
.equ PC_CFG_MAGIC,   0x46434350
.equ PC_CFG_VER,     2
.equ PC_CFG_CSUM_SEED, 0xA55A5AA5
.equ PC_CFG_DEF_CSUM,  0x2DEDE683
.equ PC_SCRATCH_SIZE,  0x800
.equ PC_RING_MAX,    10
.equ PC_RING_MIN,    4

.equ PC_RATE_US_0,   250000
.equ PC_RATE_US_1,   167000
.equ PC_RATE_US_2,   100000
.equ PC_RATE_US_3,   55000

.equ PC_TMO_US_0,    10000000
.equ PC_TMO_US_1,    30000000
.equ PC_TMO_US_2,    60000000

.equ PC_ST_IDLE,     0
.equ PC_ST_ACTIVE,   1
.equ PC_ST_DRAINING, 2
.equ PC_ST_COMMITTING, 3

.equ PC_TRIG_S1,     0
.equ PC_TRIG_AEL,    1

.equ KEY_S1_ON,      4
.equ KEY_S1_OFF,     5
.equ KEY_S2_ON,      6
.equ KEY_S2_OFF,     7
.equ KEY_PLAY_ON,    8
.equ KEY_MENU_ON,    0x0A
.equ KEY_AEL_ON,     0x24
.equ KEY_AEL_OFF,    0x25
.equ KEY_MODE_ON,    0x28

/* ---- pc_state offsets (must match precap_abi.h exactly) ------------------ */
.equ P_KEEP,         0x000          /* 10 slots * 16 B = 0x0A0             */
.equ P_STATE,        0x0A0
.equ P_DEFER_DROP,   0x0A4
.equ P_HEAD,         0x0A8
.equ P_N,            0x0AC
.equ P_ORIGIN,       0x0B0
.equ P_T0,           0x0B4
.equ P_TMO,          0x0B8
.equ P_LAST_COMMIT,  0x0BC
.equ P_COMMIT_TS,    0x0C0
.equ P_ON,           0x0C4
.equ P_KEEP_N,       0x0C8
.equ P_INTERVAL_US,  0x0CC
.equ P_TIMEOUT_US,   0x0D0
.equ P_TRIGGER,      0x0D4
.equ P_OSD,          0x0D8
.equ P_ALL_CONT,     0x0DC
.equ P_COUNT_A,      0x0E0
.equ P_COUNT_B,      0x0E4
.equ P_SEQ,          0x0E8
.equ P_DISP,         0x0EC
.equ P_GATE,         0x0F0
.equ P_INJ,          0x0F4
.equ P_S1C,          0x0F8
.equ P_TMOF,         0x0FC
.equ P_HELD,         0x100
.equ P_DROPPED,      0x104
.equ P_EVICTED,      0x108
.equ P_COMMITTED,    0x10C
.equ P_ABANDONED,    0x110
.equ P_MUTED,        0x114
.equ P_PLAYED,       0x118
.equ P_FLICKER_SKIP, 0x11C
.equ P_HC_ENDS,      0x120
.equ P_DEFER_HITS,   0x124
.equ P_CONT_REROUTE, 0x128
.equ P_SESS_KEEP_N,  0x12C
.equ P_STATE_N,      0x130

/* Block-relative offsets (include OFFS_CODE = 0x30!) */
.equ OFFS_STATE,     (OFFS_CODE + (precap_state - precap_entry))
.equ OFFS_CFG,       (OFFS_CODE + (pc_cfg_blob - precap_entry))
.equ OFFS_WORKSPACE, (OFFS_CODE + (c_workspace - precap_entry))

.macro LDA reg, value
    movw    \reg, #:lower16:(\value)
    movt    \reg, #:upper16:(\value)
.endm

/* ==== Entry & Fixed Embedded Persistent Config ============================ */
precap_entry:
    b       precap_entry_body           @ +0x00 (file 0x30)
    .word   0                           @ +0x04 (file 0x34) pad for 8-B align

pc_cfg_blob:                            @ +0x08 (file 0x38, 32 B = 0x20)
    .word   PC_CFG_MAGIC                @ +0x00 magic = 'PCCF'
    .word   PC_CFG_VER                  @ +0x04 cfg_ver = 2
    .byte   0                           @ +0x08 enabled = 0 (default OFF)
    .byte   6                           @ +0x09 keep_n  = 6
    .byte   1                           @ +0x0A rate_idx = 1 (6 fps / 167 ms)
    .byte   1                           @ +0x0B timeout_idx = 1 (30 s)
    .byte   0                           @ +0x0C trigger = 0 (S1)
    .byte   0                           @ +0x0D osd = 0 (reserved/unused)
    .byte   0                           @ +0x0E all_cont = 0 (High only)
    .byte   0                           @ +0x0F reserved0 = 0
    .word   0                           @ +0x10 reserved1 = 0
    .word   0                           @ +0x14 reserved2 = 0
    .word   0                           @ +0x18 reserved3 = 0
    .word   PC_CFG_DEF_CSUM             @ +0x1C checksum

/* stage2: r0 = block, r1 = svc. */
precap_entry_body:
    push    {r4-r11, lr}                @ 9 regs = 36 B
    sub     sp, sp, #12                 @ +12 B = 48 B (8-byte aligned!)

    mov     r8, r0                      @ r8  = block
    mov     r5, r1                      @ r5  = svc
    ldr     r9, [r5]                    @ svc->version
    cmp     r9, #5
    blo     e_release

    add     r10, r8, #OFFS_CODE         @ r10 = code start (precap_entry)
    LDA     r4, (precap_state - precap_entry)
    add     r4, r10, r4                 @ r4  = &precap_state (block+0x30+sym)
    LDA     r11, (pc_cfg_blob - precap_entry)
    add     r11, r10, r11               @ r11 = &pc_cfg_blob (block+0x38)

    /* Initialize sentinel & sync validated pc_cfg into live pc_state */
    mvn     r0, #0                      @ PC_DEFER_NONE = 0xFFFFFFFF
    str     r0, [r4, #P_DEFER_DROP]
    mov     r0, r11                     @ cfg
    mov     r1, r4                      @ state
    bl      sync_cfg_to_state

    /* Claim all 7 sites SL_EXCL before modifying any firmware instruction */
    LDA     r1, SITE_A
    LDA     r2, ORIG_A
    bl      claim_one
    cmp     r0, #SL_OK
    bne     e_release

    LDA     r1, SITE_B
    LDA     r2, ORIG_B
    bl      claim_one
    cmp     r0, #SL_OK
    bne     e_release

    LDA     r1, SITE_D
    LDA     r2, ORIG_D
    bl      claim_one
    cmp     r0, #SL_OK
    bne     e_release

    LDA     r1, SITE_S
    LDA     r2, ORIG_S
    bl      claim_one
    cmp     r0, #SL_OK
    bne     e_release

    LDA     r1, SITE_F
    LDA     r2, ORIG_F
    bl      claim_one
    cmp     r0, #SL_OK
    bne     e_release

    LDA     r1, SITE_E
    LDA     r2, ORIG_E
    bl      claim_one
    cmp     r0, #SL_OK
    bne     e_release

    LDA     r1, SITE_C
    LDA     r2, ORIG_C
    bl      claim_one
    cmp     r0, #SL_OK
    bne     e_release

    /* Allocate 7 * 8 = 56 bytes of cave veneers */
    mov     r0, r5
    mov     r1, #(VENEER_N * 8)
    ldr     ip, [r5, #SVC_CAVE]
    blx     ip
    cmp     r0, #0
    beq     e_release
    mov     r7, r0                      @ r7 = cave base

    LDA     r9, 0xE51FF004              @ ldr pc, [pc, #-4]
    str     r9, [r7, #0]
    str     r9, [r7, #8]
    str     r9, [r7, #16]
    str     r9, [r7, #24]
    str     r9, [r7, #32]
    str     r9, [r7, #40]
    str     r9, [r7, #48]

    LDA     r9, (stub_a - precap_entry)
    add     r9, r10, r9
    str     r9, [r7, #4]

    LDA     r9, (stub_b - precap_entry)
    add     r9, r10, r9
    str     r9, [r7, #12]

    LDA     r9, (disp_stub - precap_entry)
    add     r9, r10, r9
    str     r9, [r7, #20]

    LDA     r9, (mute_stub - precap_entry)
    add     r9, r10, r9
    str     r9, [r7, #28]

    LDA     r9, (flicker_stub - precap_entry)
    add     r9, r10, r9
    str     r9, [r7, #36]

    LDA     r9, (hc_end_stub - precap_entry)
    add     r9, r10, r9
    str     r9, [r7, #44]

    LDA     r9, (cont_mode_stub - precap_entry)
    add     r9, r10, r9
    str     r9, [r7, #52]

    /* Patch call sites A,B,D,S,F,E with `bl veneer`, prologue C with `b veneer` */
    LDA     r1, SITE_A
    add     r2, r7, #0
    bl      arm_site_bl

    LDA     r1, SITE_B
    add     r2, r7, #8
    bl      arm_site_bl

    LDA     r1, SITE_D
    add     r2, r7, #16
    bl      arm_site_bl

    LDA     r1, SITE_S
    add     r2, r7, #24
    bl      arm_site_bl

    LDA     r1, SITE_F
    add     r2, r7, #32
    bl      arm_site_bl

    LDA     r1, SITE_E
    add     r2, r7, #40
    bl      arm_site_bl

    LDA     r1, SITE_C
    add     r2, r7, #48
    bl      arm_site_b                  @ MUST be `b` (not `bl`) to preserve lr!

    mov     r0, r5
    ldr     ip, [r5, #SVC_PUBLISH]
    blx     ip
    LDA     ip, F_ICACHE
    blx     ip

    /* Call C init: precap_c_init(block, svc, state, cfg, workspace) */
    LDA     r6, (c_workspace - precap_entry)
    add     r6, r10, r6
    str     r6, [sp, #0]                @ 5th arg: scratch (PC_SCRATCH_SIZE B)
    mov     r0, r8                      @ 1st arg: block
    mov     r1, r5                      @ 2nd arg: svc
    mov     r2, r4                      @ 3rd arg: state
    mov     r3, r11                     @ 4th arg: cfg
    bl      c_thunk

    mov     r0, #SL_KEEP
    add     sp, sp, #12
    pop     {r4-r11, pc}

e_release:
    mov     r0, #SL_RELEASE
    add     sp, sp, #12
    pop     {r4-r11, pc}

/* ---- Entry helpers ------------------------------------------------------- */
/* claim_one: r5 = svc, r1 = addr, r2 = stock word.  Uses [sp,#0..#4]. */
claim_one:
    push    {r6, lr}
    sub     sp, sp, #8                  @ local [sp,#0]=SL_EXCL, [sp,#4]=stock
    str     r2, [sp, #4]
    mov     r3, #SL_EXCL
    str     r3, [sp, #0]
    add     r3, sp, #4
    mov     r0, r5
    mov     r2, #4
    ldr     ip, [r5, #SVC_CLAIM]
    blx     ip
    add     sp, sp, #8
    pop     {r6, pc}

/* arm_site_bl: patch [r1] with `bl r2` (0xEBxxxxxx) */
arm_site_bl:
    sub     r2, r2, r1
    sub     r2, r2, #8
    asr     r2, r2, #2
    bic     r2, r2, #0xFF000000
    orr     r2, r2, #0xEB000000
    str     r2, [r1]
    bx      lr

/* arm_site_b: patch [r1] with `b r2` (0xEAxxxxxx) */
arm_site_b:
    sub     r2, r2, r1
    sub     r2, r2, #8
    asr     r2, r2, #2
    bic     r2, r2, #0xFF000000
    orr     r2, r2, #0xEA000000
    str     r2, [r1]
    bx      lr

/* sync_cfg_to_state(r0 = cfg, r1 = state):
 * Validates magic, cfg_ver, and rotate-XOR checksum.  On mismatch, resets cfg
 * in RAM to safe defaults (enabled=0, keep_n=6, 6fps, 30s, S1, High). */
sync_cfg_to_state:
    push    {r4-r7, lr}
    mov     r4, r0                      @ r4 = cfg
    mov     r5, r1                      @ r5 = state

    ldr     r2, [r4, #0]
    LDA     r3, PC_CFG_MAGIC
    cmp     r2, r3
    bne     cfg_reset
    ldr     r2, [r4, #4]
    cmp     r2, #PC_CFG_VER
    bne     cfg_reset

    /* Compute rotate-XOR checksum over words [0..6] */
    LDA     r0, PC_CFG_CSUM_SEED
    mov     r2, #0
1:  ldr     r3, [r4, r2]
    eor     r0, r3, r0, ror #31
    add     r2, r2, #4
    cmp     r2, #28
    blo     1b
    ldr     r3, [r4, #28]
    cmp     r0, r3
    beq     cfg_apply

cfg_reset:
    LDA     r0, PC_CFG_MAGIC
    str     r0, [r4, #0]
    mov     r0, #PC_CFG_VER
    str     r0, [r4, #4]
    mov     r0, #0
    strb    r0, [r4, #8]                @ enabled = 0
    mov     r1, #6
    strb    r1, [r4, #9]                @ keep_n = 6
    mov     r1, #1
    strb    r1, [r4, #10]               @ rate_idx = 1 (6fps)
    strb    r1, [r4, #11]               @ timeout_idx = 1 (30s)
    strb    r0, [r4, #12]               @ trigger = 0 (S1)
    strb    r0, [r4, #13]               @ osd = 0 (reserved/unused)
    strb    r0, [r4, #14]               @ all_cont = 0
    strb    r0, [r4, #15]
    str     r0, [r4, #16]
    str     r0, [r4, #20]
    str     r0, [r4, #24]
    LDA     r0, PC_CFG_DEF_CSUM
    str     r0, [r4, #28]

cfg_apply:
    ldrb    r0, [r4, #8]                @ enabled
    cmp     r0, #0
    movne   r0, #1
    str     r0, [r5, #P_ON]

    ldrb    r0, [r4, #9]                @ keep_n -> clamp [4..10]
    cmp     r0, #PC_RING_MIN
    movlo   r0, #6
    cmp     r0, #PC_RING_MAX
    movhi   r0, #6
    str     r0, [r5, #P_KEEP_N]

    ldrb    r0, [r4, #10]               @ rate_idx
    cmp     r0, #0
    beq     2f
    cmp     r0, #2
    beq     3f
    cmp     r0, #3
    bhs     4f
    LDA     r1, PC_RATE_US_1
    b       5f
2:  LDA     r1, PC_RATE_US_0
    b       5f
3:  LDA     r1, PC_RATE_US_2
    b       5f
4:  LDA     r1, PC_RATE_US_3
5:  str     r1, [r5, #P_INTERVAL_US]

    ldrb    r0, [r4, #11]               @ timeout_idx
    cmp     r0, #0
    beq     6f
    cmp     r0, #2
    bhs     7f
    LDA     r1, PC_TMO_US_1
    b       8f
6:  LDA     r1, PC_TMO_US_0
    b       8f
7:  LDA     r1, PC_TMO_US_2
8:  str     r1, [r5, #P_TIMEOUT_US]

    ldrb    r0, [r4, #12]               @ trigger
    cmp     r0, #0
    movne   r0, #1
    str     r0, [r5, #P_TRIGGER]

    ldrb    r0, [r4, #13]               @ osd
    cmp     r0, #0
    movne   r0, #1
    str     r0, [r5, #P_OSD]

    ldrb    r0, [r4, #14]               @ all_cont
    cmp     r0, #0
    movne   r0, #1
    str     r0, [r5, #P_ALL_CONT]

    pop     {r4-r7, pc}

/* ==== Zero-deadlock IRQ-mask critical section ============================= */
/* Mask IRQ+FIQ strictly around pure-RAM ring/state updates (no FW calls!). */
irq_save:
    mrs     r0, cpsr
    orr     r1, r0, #0xC0
    msr     cpsr_c, r1
    bx      lr

irq_restore:
    msr     cpsr_c, r0
    bx      lr

/* ==== SITE_A / SITE_B: HIGHCONT frame intercept =========================== */
/* Entry: r0 = Yuv*, r1 = job_id, r2 = 1, r3 = orig_enqueue_fn, r4 = HIGHCONT*.
 * Preserves ALL callee-saved regs r4-r11 and restores r0-r3 on pass-through! */
stub_a:
    push    {r0-r11, ip, lr}            @ 14 regs = 56 B (8-byte aligned)
    mov     r10, #0                     @ site = 0 (SITE_A)
1:  mov     r5, pc
    LDA     r9, (1b - precap_entry + 8)
    b       frame_common

stub_b:
    push    {r0-r11, ip, lr}            @ 14 regs = 56 B (8-byte aligned)
    mov     r10, #1                     @ site = 1 (SITE_B)
2:  mov     r5, pc
    LDA     r9, (2b - precap_entry + 8)

frame_common:
    sub     r5, r5, r9                  @ r5  = code start (precap_entry)
    LDA     r9, (precap_state - precap_entry)
    add     r5, r5, r9                  @ r5  = &precap_state
    ldr     r7, [sp, #0]                @ r7  = Yuv*
    ldr     r6, [sp, #4]                @ r6  = job_id
    ldr     r11, [sp, #16]              @ r11 = entry r4 (HIGHCONT*)

    LDA     ip, F_TICK_US
    blx     ip
    mov     r8, r0                      @ r8  = now (us)

    /* Update per-site & total frame counters */
    add     r2, r5, r10, lsl #2
    ldr     r1, [r2, #P_COUNT_A]
    add     r1, r1, #1
    str     r1, [r2, #P_COUNT_A]
    ldr     r1, [r5, #P_SEQ]
    add     r1, r1, #1
    str     r1, [r5, #P_SEQ]

    /* If a previous frame-0 defer-drop is pending and frame 0 finished, drop it */
    cmp     r11, #0
    beq     1f
    ldrb    r0, [r11, #0x16]
    cmp     r0, #0
    beq     2f                          @ still on frame 0; wait
1:  bl      flush_defer_drop
2:
    /* Dispatch on state machine (0=IDLE, 1=ACTIVE, 2=DRAINING, 3=COMMITTING) */
    ldr     r1, [r5, #P_STATE]
    cmp     r1, #PC_ST_IDLE
    beq     f_pass
    cmp     r1, #PC_ST_ACTIVE
    bne     f_drain                     @ DRAINING or COMMITTING -> drop frame

    /* PC_ST_ACTIVE: check timeout first */
    ldr     r1, [r5, #P_TMO]
    cmp     r1, #0
    bne     f_keep
    ldr     r2, [r5, #P_T0]
    sub     r2, r8, r2
    ldr     r3, [r5, #P_TIMEOUT_US]
    cmp     r3, #0
    bne     3f
    LDA     r3, PC_TMO_US_1
3:  cmp     r2, r3
    blo     f_keep

    /* Timeout reached: atomically switch ACTIVE -> DRAINING & increment stats */
    bl      irq_save
    mov     r9, r0
    ldr     r1, [r5, #P_STATE]
    cmp     r1, #PC_ST_ACTIVE
    bne     f_tmo_abort                 @ state changed concurrently (e.g. S2 ON)
    mov     r1, #1
    str     r1, [r5, #P_TMO]
    ldr     r1, [r5, #P_TMOF]
    add     r1, r1, #1
    str     r1, [r5, #P_TMOF]
    mov     r1, #PC_ST_DRAINING
    str     r1, [r5, #P_STATE]
    mov     r0, r9
    bl      irq_restore

    /* Drop current frame (with frame-0 guard), abandon ring, enqueue S2 OFF */
    mov     r0, r6
    bl      safe_drop_cur
    ldr     r1, [r5, #P_DROPPED]
    add     r1, r1, #1
    str     r1, [r5, #P_DROPPED]
    bl      abandon_ring                @ solely updates P_ABANDONED by ring n
    LDA     ip, F_KEYMON
    blx     ip
    mov     r1, #KEY_S2_OFF
    LDA     ip, F_ENQ
    blx     ip
    ldr     r1, [r5, #P_TRIGGER]
    cmp     r1, #PC_TRIG_AEL
    bne     f_skip
    LDA     ip, F_KEYMON
    blx     ip
    mov     r1, #KEY_S1_OFF
    LDA     ip, F_ENQ
    blx     ip
    b       f_skip

f_tmo_abort:
    mov     r0, r9
    bl      irq_restore
    ldr     r1, [r5, #P_STATE]
    cmp     r1, #PC_ST_IDLE
    beq     f_pass
    b       f_drain

f_drain:
    /* Drop EVERY arriving frame while PRE_DRAINING (handles 0, 1, 2+ in flight) */
    mov     r0, r6
    bl      safe_drop_cur
    ldr     r1, [r5, #P_DROPPED]
    add     r1, r1, #1
    str     r1, [r5, #P_DROPPED]
    b       f_skip

f_keep:
    bl      keep_or_drop
    cmp     r0, #0                      @ 0 => state turned IDLE concurrently
    beq     f_pass

f_skip:
    mov     r0, #1                      @ non-zero => HIGHCONT_raw_event OK
    str     r0, [sp, #0]                @ return r0 = 1 after pop
    pop     {r0-r11, ip, lr}
    bx      lr

f_pass:
    pop     {r0-r11, ip, lr}
    bx      r3

/* safe_drop_cur: r0 = cur_id, r5 = state, r11 = HIGHCONT* (entry r4).
 * Prevents 0xC038F1D0 NULL deref: if [r11, #0x16] == 0 (frame 0), defer drop
 * into P_DEFER_DROP instead of freeing JobDB synchronously! */
safe_drop_cur:
    push    {r4, r6, r9, lr}
    mov     r4, r0                      @ cur_id
    cmp     r11, #0
    beq     sdc_now
    ldrb    r1, [r11, #0x16]
    cmp     r1, #0
    bne     sdc_now

    bl      irq_save
    mov     r9, r0
    ldr     r6, [r5, #P_DEFER_DROP]
    str     r4, [r5, #P_DEFER_DROP]
    ldr     r1, [r5, #P_DEFER_HITS]
    add     r1, r1, #1
    str     r1, [r5, #P_DEFER_HITS]
    mov     r0, r9
    bl      irq_restore

    cmn     r6, #1                      @ previous P_DEFER_DROP != 0xFFFFFFFF?
    beq     sdc_done
    mov     r0, r6
    bl      drop_one
    b       sdc_done

sdc_now:
    mov     r0, r4
    bl      drop_one
sdc_done:
    pop     {r4, r6, r9, pc}

/* flush_defer_drop: r5 = state.  Atomically takes P_DEFER_DROP and drops it
 * outside IRQ mask. */
flush_defer_drop:
    push    {r4, r9, lr}
    sub     sp, sp, #4                  @ keep 8-byte alignment
    bl      irq_save
    mov     r9, r0
    ldr     r4, [r5, #P_DEFER_DROP]
    mvn     r1, #0
    str     r1, [r5, #P_DEFER_DROP]
    mov     r0, r9
    bl      irq_restore
    cmn     r4, #1
    beq     1f
    mov     r0, r4
    bl      drop_one
1:  add     sp, sp, #4
    pop     {r4, r9, pc}

/* keep_or_drop: r5 = state, r6 = id, r7 = yuv, r8 = now, r10 = site.
 * Returns r0 = 1 if frame was kept/handled, 0 if state became IDLE before lock.
 * Updates ring strictly inside irq_save/irq_restore; calls drop_one OUTSIDE! */
keep_or_drop:
    push    {r4, r9, lr}
    sub     sp, sp, #4                  @ 8-byte alignment
    mvn     r4, #0                      @ r4 = evicted/replaced id (none)

    bl      irq_save
    mov     r9, r0

    ldr     r0, [r5, #P_STATE]
    cmp     r0, #PC_ST_ACTIVE
    bne     k_not_active

    /* Use latched session keep_n (fallback to P_KEEP_N if 0) clamped [1..10] */
    ldr     r3, [r5, #P_SESS_KEEP_N]
    cmp     r3, #0
    ldreq   r3, [r5, #P_KEEP_N]
    cmp     r3, #1
    movlo   r3, #6
    cmp     r3, #PC_RING_MAX
    movhi   r3, #PC_RING_MAX

    ldr     r0, [r5, #P_N]
    cmp     r0, #0
    beq     k_add

    ldr     r1, [r5, #P_ORIGIN]
    sub     r1, r8, r1
    ldr     r2, [r5, #P_INTERVAL_US]
    cmp     r1, r2
    bhs     k_add

    /* Inside interval: replace newest slot (head + n - 1) mod keep_n */
    ldr     r1, [r5, #P_HEAD]
    add     r1, r1, r0
    sub     r1, r1, #1
1:  cmp     r1, r3
    subhs   r1, r1, r3
    bhs     1b
    add     r2, r5, #P_KEEP
    add     r2, r2, r1, lsl #4
    ldr     r4, [r2, #4]                @ save old id to drop after unmask
    ldr     r0, [r5, #P_DROPPED]
    add     r0, r0, #1
    str     r0, [r5, #P_DROPPED]
    b       k_store

k_add:
    ldr     r0, [r5, #P_N]
    cmp     r0, r3                      @ n >= keep_n?
    blo     k_push
    /* Evict oldest slot at head */
    ldr     r1, [r5, #P_HEAD]
    cmp     r1, r3
    movhs   r1, #0
    add     r2, r5, #P_KEEP
    add     r2, r2, r1, lsl #4
    ldr     r4, [r2, #4]                @ save evicted id to drop after unmask
    ldr     r2, [r5, #P_EVICTED]
    add     r2, r2, #1
    str     r2, [r5, #P_EVICTED]
    add     r1, r1, #1
    cmp     r1, r3
    subhs   r1, r1, r3
    str     r1, [r5, #P_HEAD]
    sub     r0, r0, #1
    str     r0, [r5, #P_N]

k_push:
    str     r8, [r5, #P_ORIGIN]
    ldr     r0, [r5, #P_N]
    ldr     r1, [r5, #P_HEAD]
    add     r1, r1, r0
2:  cmp     r1, r3
    subhs   r1, r1, r3
    bhs     2b
    add     r0, r0, #1
    str     r0, [r5, #P_N]
    ldr     r0, [r5, #P_HELD]
    add     r0, r0, #1
    str     r0, [r5, #P_HELD]

k_store:
    add     r2, r5, #P_KEEP
    add     r2, r2, r1, lsl #4
    str     r8, [r2, #0]
    str     r6, [r2, #4]
    str     r7, [r2, #8]
    str     r10, [r2, #12]

    mov     r0, r9
    bl      irq_restore

    /* Drop evicted/replaced old slot OUTSIDE IRQ mask! */
    cmn     r4, #1
    beq     3f
    mov     r0, r4
    bl      drop_one
3:  mov     r0, #1
    add     sp, sp, #4
    pop     {r4, r9, pc}

k_not_active:
    mov     r0, r9
    bl      irq_restore
    mov     r0, #0
    add     sp, sp, #4
    pop     {r4, r9, pc}

/* ==== Ring snapshot drop / commit (NEVER hold IRQ mask across FW calls!) == */
/* abandon_ring: r5 = state.  Copies job_ids onto stack under IRQ mask, zeros
 * ring, unmasks, then calls drop_one on each saved id. */
abandon_ring:
    push    {r4, r6, r7, r8, r9, lr}    @ 6 regs = 24 B
    sub     sp, sp, #48                 @ 40 B ids[10] + 8 B align (total 72 B)

    bl      irq_save
    mov     r9, r0

    ldr     r3, [r5, #P_SESS_KEEP_N]
    cmp     r3, #0
    ldreq   r3, [r5, #P_KEEP_N]
    cmp     r3, #1
    movlo   r3, #6
    cmp     r3, #PC_RING_MAX
    movhi   r3, #PC_RING_MAX

    ldr     r4, [r5, #P_N]
    cmp     r4, #PC_RING_MAX
    movhi   r4, #PC_RING_MAX
    ldr     r6, [r5, #P_HEAD]
    mov     r8, #0
1:  cmp     r8, r4
    bhs     2f
    add     r1, r6, r8
3:  cmp     r1, r3
    subhs   r1, r1, r3
    bhs     3b
    add     r2, r5, #P_KEEP
    add     r2, r2, r1, lsl #4
    ldr     r0, [r2, #4]                @ job_id
    str     r0, [sp, r8, lsl #2]
    add     r8, r8, #1
    b       1b
2:  mov     r0, #0
    str     r0, [r5, #P_N]
    str     r0, [r5, #P_HEAD]
    str     r0, [r5, #P_SESS_KEEP_N]
    ldr     r1, [r5, #P_ABANDONED]
    add     r1, r1, r4
    str     r1, [r5, #P_ABANDONED]

    mov     r0, r9
    bl      irq_restore

    /* Now drop all snapshotted ids OUTSIDE IRQ mask */
    mov     r8, #0
4:  cmp     r8, r4
    bhs     5f
    ldr     r0, [sp, r8, lsl #2]
    bl      drop_one
    add     r8, r8, #1
    b       4b
5:  add     sp, sp, #48
    pop     {r4, r6, r7, r8, r9, pc}

/* commit_ring: r5 = state.  Reads timestamp first, snapshots {yuv, id} pairs
 * onto stack under IRQ mask, updates P_COMMITTED / P_LAST_COMMIT / P_COMMIT_TS,
 * unmasks, then calls commit_one in FIFO order. */
commit_ring:
    push    {r4, r6, r7, r8, r9, r10, lr} @ 7 regs = 28 B
    sub     sp, sp, #84                 @ 80 B pairs[10] + 4 B align (total 112 B)

    LDA     ip, F_TICK_US
    blx     ip
    mov     r10, r0                     @ r10 = commit timestamp (us)

    bl      irq_save
    mov     r9, r0

    ldr     r3, [r5, #P_SESS_KEEP_N]
    cmp     r3, #0
    ldreq   r3, [r5, #P_KEEP_N]
    cmp     r3, #1
    movlo   r3, #6
    cmp     r3, #PC_RING_MAX
    movhi   r3, #PC_RING_MAX

    ldr     r4, [r5, #P_N]
    cmp     r4, #PC_RING_MAX
    movhi   r4, #PC_RING_MAX
    ldr     r6, [r5, #P_HEAD]
    mov     r8, #0
1:  cmp     r8, r4
    bhs     2f
    add     r1, r6, r8
3:  cmp     r1, r3
    subhs   r1, r1, r3
    bhs     3b
    add     r2, r5, #P_KEEP
    add     r2, r2, r1, lsl #4
    ldr     r0, [r2, #8]                @ yuv
    ldr     r7, [r2, #4]                @ job_id
    add     r1, sp, r8, lsl #3
    str     r0, [r1, #0]
    str     r7, [r1, #4]
    add     r8, r8, #1
    b       1b
2:  mov     r0, #0
    str     r0, [r5, #P_N]
    str     r0, [r5, #P_HEAD]
    str     r0, [r5, #P_SESS_KEEP_N]
    ldr     r1, [r5, #P_COMMITTED]
    add     r1, r1, r4
    str     r1, [r5, #P_COMMITTED]
    cmp     r4, #0
    beq     4f
    str     r4, [r5, #P_LAST_COMMIT]
    str     r10, [r5, #P_COMMIT_TS]
4:
    mov     r0, r9
    bl      irq_restore

    /* Enqueue all snapshotted frames to YUV OUTSIDE IRQ mask */
    mov     r8, #0
5:  cmp     r8, r4
    bhs     6f
    add     r2, sp, r8, lsl #3
    ldr     r0, [r2, #0]                @ yuv
    ldr     r1, [r2, #4]                @ job_id
    bl      commit_one
    add     r8, r8, #1
    b       5b
6:  add     sp, sp, #84
    pop     {r4, r6, r7, r8, r9, r10, pc}

/* ---- Firmware drop_one / commit_one (with BSS singleton guards!) --------- */
/* drop_one(r0 = job_id): verbatim 3-step raw-error cleanup */
drop_one:
    push    {r4, r5, r6, lr}
    mov     r4, r0
    cmp     r4, #0x60
    bhs     d9
    /* Guard JobDB / RawObj / Cap singletons */
    LDA     r0, GUARD_JOBDB
    ldr     r0, [r0]
    cmp     r0, #1
    bne     d9
    LDA     r0, GUARD_RAWOBJ
    ldr     r0, [r0]
    cmp     r0, #1
    bne     d9
    LDA     r0, GUARD_CAP
    ldr     r0, [r0]
    cmp     r0, #1
    bne     d9

    LDA     ip, F_JOBDB
    blx     ip
    mov     r5, r0
    cmp     r5, #0
    beq     d9
    mov     r1, r4
    LDA     ip, F_JOBGET
    blx     ip
    cmp     r0, #0
    beq     d9
    mov     r6, r0
    LDA     r1, JOB_ID
    ldr     r1, [r6, r1]
    cmp     r1, r4
    bne     d9
    LDA     ip, F_CAP
    blx     ip
    LDA     r1, JOB_RESV
    ldr     r1, [r6, r1]
    mov     r2, #0
    LDA     ip, F_REFUND
    blx     ip
    LDA     ip, F_RAWOBJ
    blx     ip
    mov     r1, r4
    LDA     ip, F_DROPRW
    blx     ip
    mov     r0, r5
    mov     r1, r4
    LDA     ip, F_DROPJB
    blx     ip
d9: pop     {r4, r5, r6, pc}

/* commit_one(r0 = yuv, r1 = job_id) */
commit_one:
    push    {r4, r5, r6, lr}
    mov     r4, r0
    mov     r5, r1
    cmp     r5, #0x60
    bhs     c9
    LDA     r0, GUARD_JOBDB
    ldr     r0, [r0]
    cmp     r0, #1
    bne     c9
    LDA     ip, F_JOBDB
    blx     ip
    cmp     r0, #0
    beq     c9
    mov     r1, r5
    LDA     ip, F_JOBGET
    blx     ip
    cmp     r0, #0
    beq     c9
    mov     r6, r0
    LDA     r1, JOB_ID
    ldr     r1, [r6, r1]
    cmp     r1, r5
    bne     c9
    mov     r0, r4
    mov     r1, r5
    mov     r2, #1
    LDA     ip, F_ENQUEUE
    blx     ip
c9: pop     {r4, r5, r6, pc}

/* ==== SITE_D (0xC02DC108): KeyMon key dispatch ============================ */
/* Entry: r0 = keymon*, r1 = key_code.  Preserves ALL r4-r11! */
disp_stub:
    push    {r3-r11, lr}                @ 10 regs = 40 B (8-byte aligned!)
    mov     r4, r0                      @ r4 = keymon*
    mov     r5, r1                      @ r5 = key_code
1:  mov     r6, pc
    LDA     r9, (1b - precap_entry + 8)
    sub     r6, r6, r9                  @ code start
    LDA     r9, (precap_state - precap_entry)
    add     r6, r6, r9                  @ r6 = &precap_state

    ldr     r0, [r6, #P_DISP]
    add     r0, r0, #1
    str     r0, [r6, #P_DISP]

    /* Stale-drain cleanup BEFORE checking P_ON / P_TRIGGER / F_KIND:
     * - Physical S2 ON (6): UNCONDITIONAL DRAINING -> IDLE + flush defer-drop
     *   (guarantees zero lost first frame on direct full-press).
     * - Physical S1 ON (4): clear DRAINING -> IDLE ONLY if guarded
     *   F_GET_STATE() != 0x11 (HIGHCONT has exited), preventing a fast
     *   re-half-press from leaking trailing frames to SD with a shutter click! */
    cmp     r5, #KEY_S2_ON
    beq     20f
    cmp     r5, #KEY_S1_ON
    bne     2f
    ldr     r0, [r6, #P_STATE]
    cmp     r0, #PC_ST_DRAINING
    bne     2f
    LDA     r0, GUARD_MOVREC
    ldr     r0, [r0]
    cmp     r0, #1
    bne     20f                         @ MovRec not built -> safe to clear
    LDA     ip, F_MOVREC
    blx     ip
    cmp     r0, #0
    beq     20f
    LDA     ip, F_GET_STATE
    blx     ip
    cmp     r0, #HC_STATE_ID            @ still in HIGHCONT (0x11)?
    beq     2f                          @ keep DRAINING until HC_end finishes!
20: bl      irq_save
    mov     r9, r0
    ldr     r0, [r6, #P_STATE]
    cmp     r0, #PC_ST_DRAINING
    moveq   r0, #PC_ST_IDLE
    streq   r0, [r6, #P_STATE]
    mov     r0, r9
    bl      irq_restore
    mov     r7, r5                      @ save key_code
    mov     r5, r6                      @ state for flush_defer_drop
    bl      flush_defer_drop
    mov     r5, r7                      @ restore key_code
2:
    cmp     r5, #KEY_S1_ON
    beq     d_s1on
    cmp     r5, #KEY_S1_OFF
    beq     d_s1off
    cmp     r5, #KEY_S2_ON
    beq     d_s2on
    cmp     r5, #KEY_S2_OFF
    beq     d_s2off
    cmp     r5, #KEY_AEL_ON
    beq     d_aelon
    cmp     r5, #KEY_AEL_OFF
    beq     d_aeloff
    cmp     r5, #KEY_PLAY_ON
    cmpne   r5, #KEY_MENU_ON
    cmpne   r5, #KEY_MODE_ON
    beq     d_abort_key
    b       d_orig

/* Physical S2 ON: transition ACTIVE -> COMMITTING, enqueue ring in FIFO order,
 * THEN transition COMMITTING -> IDLE and forward S2 ON so no in-flight frame
 * can overtake the ring and claim an earlier SDIMxxxx number! */
d_s2on:
    bl      irq_save
    mov     r9, r0
    ldr     r0, [r6, #P_STATE]
    cmp     r0, #PC_ST_ACTIVE
    bne     1f
    mov     r0, #PC_ST_COMMITTING
    str     r0, [r6, #P_STATE]
    mov     r0, r9
    bl      irq_restore
    mov     r5, r6
    bl      commit_ring
    bl      irq_save
    mov     r9, r0
    ldr     r0, [r6, #P_STATE]
    cmp     r0, #PC_ST_COMMITTING
    moveq   r0, #PC_ST_IDLE
    streq   r0, [r6, #P_STATE]
    mov     r0, r9
    bl      irq_restore
    mov     r5, #KEY_S2_ON
    b       d_orig
1:  mov     r0, r9
    bl      irq_restore
    b       d_orig

/* Physical S2 OFF while still PRE_ACTIVE: cancel & forward [7] */
d_s2off:
    ldr     r0, [r6, #P_STATE]
    cmp     r0, #PC_ST_ACTIVE
    bne     d_orig
    bl      d_stop_active
    b       d_orig

/* S1 ON: arm only when P_TRIGGER == PC_TRIG_S1 (0) */
d_s1on:
    ldr     r0, [r6, #P_TRIGGER]
    cmp     r0, #PC_TRIG_S1
    bne     d_orig
    b       d_arm_common

/* S1 OFF: cancel only when P_TRIGGER == PC_TRIG_S1 (0) && PRE_ACTIVE */
d_s1off:
    ldr     r0, [r6, #P_TRIGGER]
    cmp     r0, #PC_TRIG_S1
    bne     d_orig
    b       d_cancel_and_fwd

/* AEL ON (0x24): arm only when P_TRIGGER == PC_TRIG_AEL (1) */
d_aelon:
    ldr     r0, [r6, #P_TRIGGER]
    cmp     r0, #PC_TRIG_AEL
    bne     d_orig
    b       d_arm_common

/* AEL OFF (0x25): cancel only when P_TRIGGER == PC_TRIG_AEL (1) && PRE_ACTIVE */
d_aeloff:
    ldr     r0, [r6, #P_TRIGGER]
    cmp     r0, #PC_TRIG_AEL
    bne     d_orig
    b       d_cancel_and_fwd

/* PLAY (8) / MENU (0x0A) / MODE (0x28): auto-abort PRE_ACTIVE cleanly */
d_abort_key:
    ldr     r0, [r6, #P_STATE]
    cmp     r0, #PC_ST_ACTIVE
    bne     d_orig
    b       d_cancel_and_fwd

/* Shared cancel helper: transition ACTIVE -> DRAINING/IDLE, abandon ring,
 * send synthetic S2 OFF [7] (plus synthetic S1 OFF [5] in AEL mode so MovRec
 * sees the exact camera-proven [7]->[5] teardown!), then forward key in r5. */
d_cancel_and_fwd:
    ldr     r0, [r6, #P_STATE]
    cmp     r0, #PC_ST_ACTIVE
    bne     d_orig
    ldr     r0, [r6, #P_S1C]
    add     r0, r0, #1
    str     r0, [r6, #P_S1C]
    bl      d_stop_active
    mov     r0, r4
    mov     r1, #KEY_S2_OFF
    LDA     ip, F_DISP
    blx     ip
    ldr     r0, [r6, #P_TRIGGER]
    cmp     r0, #PC_TRIG_AEL
    bne     d_orig
    mov     r0, r4
    mov     r1, #KEY_S1_OFF
    LDA     ip, F_DISP
    blx     ip
    b       d_orig

/* d_stop_active: r6 = state, preserves r4, r5, r6.
 * Checks XC_MovRecFunc::GetState() == 0x11 (HIGHCONT); sets DRAINING if in
 * HIGHCONT else IDLE (so AF-never-locked release never leaves DRAINING!). */
d_stop_active:
    push    {r4, r5, r7, r9, lr}
    sub     sp, sp, #4                  @ 8-byte aligned
    mov     r7, #PC_ST_IDLE             @ default next state = IDLE
    LDA     r0, GUARD_MOVREC
    ldr     r0, [r0]
    cmp     r0, #1
    bne     1f
    LDA     ip, F_MOVREC
    blx     ip
    cmp     r0, #0
    beq     1f
    LDA     ip, F_GET_STATE
    blx     ip
    cmp     r0, #HC_STATE_ID            @ 0x11 = HIGHCONT?
    moveq   r7, #PC_ST_DRAINING
1:  bl      irq_save
    mov     r9, r0
    ldr     r0, [r6, #P_STATE]
    cmp     r0, #PC_ST_ACTIVE
    streq   r7, [r6, #P_STATE]
    mov     r0, r9
    bl      irq_restore
    mov     r5, r6
    bl      abandon_ring
    add     sp, sp, #4
    pop     {r4, r5, r7, r9, pc}

/* Shared arm helper: r4 = keymon*, r5 = trigger key (4 or 0x24), r6 = state */
d_arm_common:
    ldr     r0, [r6, #P_STATE]
    cmp     r0, #PC_ST_IDLE
    bne     d_orig
    ldr     r0, [r6, #P_ON]
    cmp     r0, #0
    beq     d_orig

    /* Guard Settings singleton + refuse CINE mode (is_cine != 0) */
    mov     r2, #0x300                  @ PC_GATE_NOT_READY
    LDA     r0, GUARD_SETTINGS
    ldr     r0, [r0]
    cmp     r0, #1
    bne     d_refuse
    LDA     ip, F_SETTINGS
    blx     ip
    cmp     r0, #0
    beq     d_refuse
    LDA     ip, F_IS_CINE
    blx     ip
    cmp     r0, #0
    movne   r2, #0x200                  @ PC_GATE_CINE
    bne     d_refuse

    /* Guard StillRec / F_KIND singletons + SSTACK (camera-proven from P4) */
    mov     r2, #0x300                  @ PC_GATE_NOT_READY
    adr     r7, kind_guards
3:  ldr     r0, [r7], #4
    cmp     r0, #0
    beq     4f
    ldr     r1, [r0]
    cmp     r1, #1
    bne     d_refuse
    b       3b
4:  LDA     r0, SSTACK
    ldr     r1, [r0, #0x0C]
    cmp     r1, #1
    bne     d_refuse
    ldr     r1, [r0, #0x10]
    cmp     r1, #3
    bhs     d_refuse
    ldr     r1, [r0, r1, lsl #2]
    cmp     r1, #0
    beq     d_refuse

    /* Check F_KIND(3, 0) == 9 (HIGHCONT; SITE_C maps Med/Low here if enabled) */
    mov     r0, #3
    mov     r1, #0
    LDA     ip, F_KIND
    blx     ip
    cmp     r0, #9
    beq     5f
    and     r2, r0, #0xFF
    orr     r2, r2, #0x100              @ PC_GATE_KIND_BASE | kind
    b       d_refuse

5:  mov     r0, #1                      @ PC_GATE_OK
    str     r0, [r6, #P_GATE]

    /* Forward the physical trigger key (S1 ON or AEL ON) first; in AEL mode
     * also inject synthetic S1 ON [4] so MovRec follows the camera-proven
     * [4] -> [6] -> [7] -> [5] state sequence! */
    mov     r0, r4
    mov     r1, r5
    LDA     ip, F_DISP
    blx     ip
    cmp     r5, #KEY_AEL_ON
    bne     6f
    mov     r0, r4
    mov     r1, #KEY_S1_ON
    LDA     ip, F_DISP
    blx     ip
6:
    /* Read start timestamp OUTSIDE IRQ mask, then arm state atomically */
    LDA     ip, F_TICK_US
    blx     ip
    mov     r7, r0                      @ start timestamp (us)

    bl      irq_save
    mov     r9, r0
    mov     r0, #0
    str     r0, [r6, #P_N]
    str     r0, [r6, #P_HEAD]
    str     r0, [r6, #P_ORIGIN]
    str     r0, [r6, #P_TMO]
    str     r7, [r6, #P_T0]
    /* Latch session keep_n so mid-session UI edits cannot corrupt ring stride */
    ldr     r0, [r6, #P_KEEP_N]
    cmp     r0, #1
    movlo   r0, #6
    cmp     r0, #PC_RING_MAX
    movhi   r0, #PC_RING_MAX
    str     r0, [r6, #P_SESS_KEEP_N]
    mov     r0, #PC_ST_ACTIVE
    str     r0, [r6, #P_STATE]
    ldr     r0, [r6, #P_INJ]
    add     r0, r0, #1
    str     r0, [r6, #P_INJ]
    mov     r0, r9
    bl      irq_restore

    /* Inject synthetic S2 ON [6] to start HIGHCONT */
    mov     r0, r4
    mov     r1, #KEY_S2_ON
    LDA     ip, F_DISP
    blx     ip
    b       d_done

d_refuse:
    str     r2, [r6, #P_GATE]
d_orig:
    mov     r0, r4
    mov     r1, r5
    LDA     ip, F_DISP
    blx     ip
d_done:
    pop     {r3-r11, pc}

.align 2
kind_guards:
    .word   0xC35A9530                  /* StillRecSetting                     */
    .word   0xC31F8C90
    .word   0xC358CB48                  /* StillContSetting                    */
    .word   0xC3074980
    .word   0xC3075684
    .word   0

/* ==== SITE_S (0xC0381824): 100% leak-free silence at SRec_post_0x2C ======= */
/* Entry: r0 = SRec*, r1 = &stack_msg.  Return value ignored.
 * Uses ONLY caller-saved r2, r3, ip (r0, r1, r4-r11 untouched!). */
mute_stub:
1:  mov     r2, pc
    LDA     r3, (1b - precap_entry + 8)
    sub     r2, r2, r3                  @ code start
    LDA     r3, (precap_state - precap_entry)
    add     r2, r2, r3                  @ &precap_state
    ldr     r3, [r2, #P_STATE]
    cmp     r3, #PC_ST_IDLE
    bne     m_mute
    ldr     r3, [r2, #P_PLAYED]
    add     r3, r3, #1
    str     r3, [r2, #P_PLAYED]
    LDA     ip, F_SREC_ENQ
    bx      ip
m_mute:
    ldr     r3, [r2, #P_MUTED]
    add     r3, r3, #1
    str     r3, [r2, #P_MUTED]
    bx      lr

/* ==== SITE_F (0xC0452754): Suppress 18 Hz RecCapacityOsdUpdater flicker === */
/* Entry: r0 = RecCapacityOsdUpdater*.  Void return.
 * Uses ONLY caller-saved r1, r2, r3, ip (r0, r4-r11 untouched!). */
flicker_stub:
1:  mov     r2, pc
    LDA     r3, (1b - precap_entry + 8)
    sub     r2, r2, r3                  @ code start
    LDA     r3, (precap_state - precap_entry)
    add     r2, r2, r3                  @ &precap_state
    ldr     r3, [r2, #P_STATE]
    cmp     r3, #PC_ST_IDLE
    bne     f_suppress
    LDA     ip, F_OSD_CAP
    bx      ip
f_suppress:
    ldr     r3, [r2, #P_FLICKER_SKIP]
    add     r3, r3, #1
    str     r3, [r2, #P_FLICKER_SKIP]
    bx      lr

/* ==== SITE_E (0xC038F738): HIGHCONT_end RawStop hook ====================== */
/* Entry: r0 = RawObj*.  Runs F_RAWSTOP first, then closes PRE_DRAINING -> IDLE
 * and flushes any deferred frame-0 drop!  Preserves ALL r4-r11! */
hc_end_stub:
    push    {r4-r11, ip, lr}            @ 10 regs = 40 B (8-byte aligned)
    LDA     ip, F_RAWSTOP
    blx     ip

1:  mov     r5, pc
    LDA     r9, (1b - precap_entry + 8)
    sub     r5, r5, r9                  @ code start
    LDA     r9, (precap_state - precap_entry)
    add     r5, r5, r9                  @ r5 = &precap_state

    bl      irq_save
    mov     r9, r0
    ldr     r0, [r5, #P_STATE]
    cmp     r0, #PC_ST_DRAINING
    bne     2f
    mov     r0, #PC_ST_IDLE
    str     r0, [r5, #P_STATE]
    ldr     r1, [r5, #P_HC_ENDS]
    add     r1, r1, #1
    str     r1, [r5, #P_HC_ENDS]
2:  mov     r0, r9
    bl      irq_restore

    bl      flush_defer_drop
    pop     {r4-r11, ip, pc}

/* ==== SITE_C (0xC03881E8): ContSpeedIsHigh prologue hook (`b veneer`) ===== */
/* Entry: r0 = StillContSetting*, lr = caller's return address!
 * Patched via `b veneer` (NOT `bl`), so lr is intact.
 * Uses ONLY caller-saved r1, r2, r3, ip (r0, r4-r11, lr untouched!). */
cont_mode_stub:
1:  mov     r2, pc
    LDA     r3, (1b - precap_entry + 8)
    sub     r2, r2, r3                  @ code start
    LDA     r3, (precap_state - precap_entry)
    add     r2, r2, r3                  @ r2 = &precap_state

    ldr     r3, [r2, #P_ON]
    cmp     r3, #0
    beq     c_stock
    ldr     r3, [r2, #P_ALL_CONT]
    cmp     r3, #0
    beq     c_stock
    cmp     r0, #0
    beq     c_stock
    ldr     r1, [r0]                    @ setting snapshot ptr
    cmp     r1, #0
    beq     c_stock
    ldr     r3, [r1, #0x48]             @ drive_mode == 1 (Continuous)?
    cmp     r3, #1
    bne     c_stock

    ldr     r3, [r2, #P_CONT_REROUTE]
    add     r3, r3, #1
    str     r3, [r2, #P_CONT_REROUTE]
    mov     r0, #1
    bx      lr

c_stock:
    push    {r4, lr}                    @ displaced instruction at 0xC03881E8
    LDA     ip, F_CONT_CONT             @ resume at 0xC03881EC
    bx      ip

/* ==== Embedded Thumb C unit (precap_ui.c + precap_osd.c) ================== */
.align 2
c_unit:
    .incbin C_BIN
.align 2
c_thunk:
    ldr     ip, c_target_rel
c_thunk_here:
    add     ip, pc, ip
    bx      ip
c_target_rel:
    .word   C_DELTA

/* ==== Resident data (in .text so it travels with the sup block) =========== */
.align 3
precap_state:
    .space  P_STATE_N

.align 2
pc_name:
    .asciz  "PreCap"

.align 3
c_workspace:
    .space  PC_SCRATCH_SIZE
