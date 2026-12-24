/* precap_ui.c -- PreCap v0.2.0 Loader v4 UI and self-writeback persistence.
 *
 * Compiled as one strict -fropi Thumb translation unit (no linker, no .rodata,
 * no writable globals, no string literals, no compiler libcalls) via
 * build_v4.compile_unit(), and .incbin'd into precap.S.
 *
 * Includes fpsup_ui.c (Loader v4 private FT4S page library).
 *
 * Flagship UI (when \fpSup\UI\PRECAP.BIN is present and svc->version >= 6):
 *   - One clean SL_ROW_JUMP row "PreCap" on the fpSup Home page with live
 *     right-hand summary (e.g. "OFF", "ON 6f/6fps", "ON 8f/10f AEL").
 *   - Opens a single-page Y5_1 settings UI (FT_PRECAP) with scrolling lists
 *     for all 6 settings:
 *       PreCap, Frames, Rate, Trigger, Timeout, Drive Mode.
 *
 * Graceful fallback (single-file .BIN install without PRECAP.BIN, or svc v5):
 *   - Registers 4 compact rows directly on the fpSup Home page:
 *       "PreCap"        (SL_ROW_TOGGLE: Off / On)
 *       "PreCap Frames" (SL_ROW_LIST:   4 / 6 / 8)
 *       "PreCap Rate"   (SL_ROW_LIST:   4 fps / 6 fps / 10 fps)
 *       "PreCap Trig"   (SL_ROW_LIST:   S1 / AEL)
 *
 * Safe self-writeback persistence:
 *   - Persists the 32-byte checksummed struct pc_cfg in place at
 *     PC_CFG_FILE_OFF (0x38) inside PreCap_vX.Y.Z.BIN.
 *   - Always verifies svc->file_is(svc, path, block, 48) == SL_OK before
 *     opening mode 7, refuses while capturing/recording, uses uncached alias +
 *     dcache() + read-back verification (same pattern as Gyro2 gyr2_row4.c).
 */
#include <stdint.h>
#include "sloader4.h"
#include "fpsup_ui.c"
#include "precap_abi.h"

typedef uint32_t u32;
typedef uint8_t  u8;

/* Firmware file I/O & busy-state addresses (Sigma fp Ver.5.02). */
#define PC_F_CTOR         0xC0365E90u
#define PC_F_OPEN         0xC0365FB0u
#define PC_F_READ         0xC0366060u
#define PC_F_WRITE        0xC03660E8u
#define PC_F_SEEK         0xC03661E0u
#define PC_F_CLOSE        0xC0366020u
#define PC_F_DTOR         0xC0365ED0u
#define PC_F_DCACHE       0xC000E91Cu

#define PC_MOV_SELECTOR   0xC347D1D4u
#define PC_MOVREC_DEFAULT 0xC347E08Fu
#define PC_MOVREC_SEL21   0xC3476609u
#define PC_XMP_FOBJ_PTR   0xC358E140u
#define PC_MOV_ACTIVE     0xC35A952Cu

#define PC_W(a)           (*(volatile u32 *)(uintptr_t)(a))
#define PC_B8(a)          (*(volatile u8 *)(uintptr_t)(a))

typedef u32 (*pc_fw1)(u32);
typedef u32 (*pc_fw2)(u32, u32);
typedef u32 (*pc_fw3)(u32, u32, u32);
typedef u32 (*pc_fw4)(u32, u32, u32, u32);

/* Must match build_precap_ui.py variables() order exactly! */
enum pc_var_id {
    PV_KEY = 0,
    PV_FOCUS,
    PV_BACK,
    PV_ROW0_P1,
    PV_ON_V,
    PV_FRM_V,
    PV_RAT_V,
    PV_TRG_V,
    PV_TMO_V,
    PV_DRV_V,
    PV_ON_T,
    PV_FRM_T,
    PV_RAT_T,
    PV_TRG_T,
    PV_TMO_T,
    PV_DRV_T,
    PV_COUNT
};

/* Must match build_precap_ui.py TEXTS order exactly! */
enum pc_text_id {
    T_BLANK = 0,
    T_PAGE1,
    T_BACK,
    T_RETURN,
    T_OFF,
    T_ON,
    T_F4,
    T_F6,
    T_F8,
    T_F10,
    T_R4,
    T_R6,
    T_R10,
    T_R18,
    T_TRG_S1,
    T_TRG_AEL,
    T_T10,
    T_T30,
    T_T60,
    T_DRV_HI,
    T_DRV_ALL,
    T_COUNT
};

#define PC_KEY_MENU       70u
#define PC_VIEW_HOME      0u
#define PC_VIEW_PAGE1     1u

/* Resident UI + fallback context (lives in scratch + 0x000..0x3FF).
 * scratch + 0x400..0x7FF (1024 B) is dedicated to XC_File + I/O readback. */
struct pc_ui_ctx {
    const struct sl_svc *svc;
    void *block;
    struct pc_state *state;
    struct pc_cfg *cfg;
    const void *ui;              /* installed FT4S PRECAP.BIN, or 0 if fallback */
    u32 fobj_cached;             /* scratch + 0x400 (1024 B file I/O area)      */
    int home_row;                /* row index returned by svc->page_add         */
    u32 view;                    /* PC_VIEW_*                                   */
    u32 goseq;                   /* monotonic counter for PC_Back               */
    u32 saves;
    u32 save_fails;
    u32 refused;
    u32 fallback_mode;           /* 1 if running without PRECAP.BIN             */

    /* Home page rows (slot 0 used for JUMP or fallback Toggle; 1..3 fallback) */
    struct sl_row rows[4];
    const char *fb_frm_choices[3];
    const char *fb_rat_choices[3];
    const char *fb_trg_choices[2];

    /* Resident ASCII strings (populated from immediates, zero .rodata) */
    char path[64];               /* self .BIN path from svc->self_path          */
    char summary[24];            /* dynamic Home row right-hand value           */
    u32 s_title[2];              /* "PreCap"                                    */
    u32 s_t_frm[4];              /* "PreCap Frames"                             */
    u32 s_t_rat[4];              /* "PreCap Rate"                               */
    u32 s_t_trg[4];              /* "PreCap Trig"                               */
    u32 s_lbl[12];               /* choice strings for fallback lists           */
};

typedef char pc_ui_ctx_fit_chk[(sizeof(struct pc_ui_ctx) <= 0x400u) ? 1 : -1];

/* Inline writable pointer in .text (same pattern as fpSup/lut/native/color_ui.c).
 * Written once at init while running at cached alias, followed by svc->publish(). */
__attribute__((noinline)) static u32 pc_ctx_at(void)
{
    u32 at;
    __asm__ volatile("adr %0, 1f\n\tb 2f\n\t.balign 4\n1:\t.word 0\n2:" : "=r"(at));
    return at;
}

static struct pc_ui_ctx *pc_ctx(void)
{
    return (struct pc_ui_ctx *)(uintptr_t)(*(volatile u32 *)(uintptr_t)pc_ctx_at());
}

/* Firmware UI thread may enter callbacks with sp = 4 mod 8; align to 8 before
 * calling file I/O or deeper firmware routines (color_ui.c aligned_call). */
static u32 pc_aligned_call(u32 (*fn)(uintptr_t), uintptr_t arg)
{
    u32 r;
    __asm__ volatile(
        "mov r4, sp\n\t"
        "bic r5, r4, #7\n\t"
        "mov sp, r5\n\t"
        "mov r0, %2\n\t"
        "blx %1\n\t"
        "mov sp, r4\n\t"
        "mov %0, r0"
        : "=r"(r)
        : "r"(fn), "r"(arg)
        : "r0", "r1", "r2", "r3", "r4", "r5", "r12", "lr", "cc", "memory");
    return r;
}

static u32 pc_aligned_call2(u32 (*fn)(uintptr_t, int), uintptr_t arg, int v)
{
    u32 r;
    __asm__ volatile(
        "mov r4, sp\n\t"
        "bic r5, r4, #7\n\t"
        "mov sp, r5\n\t"
        "mov r0, %2\n\t"
        "mov r1, %3\n\t"
        "blx %1\n\t"
        "mov sp, r4\n\t"
        "mov %0, r0"
        : "=r"(r)
        : "r"(fn), "r"(arg), "r"(v)
        : "r0", "r1", "r2", "r3", "r4", "r5", "r12", "lr", "cc", "memory");
    return r;
}

static void pc_zero(void *dst, u32 n)
{
    volatile u8 *p = (volatile u8 *)dst;
    while (n--) *p++ = 0u;
}

static void pc_strcpy(char *dst, const char *src, u32 cap)
{
    u32 i = 0u;
    if (!cap) return;
    if (src) {
        while (src[i] && i + 1u < cap) {
            dst[i] = src[i];
            ++i;
        }
    }
    dst[i] = 0;
}

static u32 pc_uca(const struct sl_svc *svc, u32 a)
{
    if (svc && svc->version >= 5u && svc->uncached)
        return (u32)(uintptr_t)svc->uncached(svc, (const void *)(uintptr_t)a);
    return a >= 0xC0000000u ? (a - SL_ALIAS) : a;
}

/* Map keep_n <-> list index (0:4, 1:6, 2:8, 3:10). */
static u32 pc_keep_to_idx(u32 n)
{
    if (n <= 4u) return 0u;
    if (n <= 6u) return 1u;
    if (n <= 8u) return 2u;
    return 3u;
}

static u32 pc_idx_to_keep(u32 idx)
{
    if (idx == 0u) return 4u;
    if (idx == 1u) return 6u;
    if (idx == 2u) return 8u;
    return 10u;
}

/* Validate cfg on boot (magic/ver/checksum); reset to safe defaults if invalid. */
static void pc_validate_cfg(struct pc_cfg *c)
{
    int valid = (c->magic == PC_CFG_MAGIC && c->cfg_ver == PC_CFG_VER
                 && c->checksum == pc_cfg_checksum(c));
    if (!valid) {
        c->magic = PC_CFG_MAGIC;
        c->cfg_ver = PC_CFG_VER;
        c->enabled = PC_DEF_ENABLED;
        c->keep_n = PC_DEF_KEEP_N;
        c->rate_idx = PC_DEF_RATE_IDX;
        c->timeout_idx = PC_DEF_TIMEOUT_IDX;
        c->trigger = PC_DEF_TRIGGER;
        c->osd = PC_DEF_OSD;
        c->all_cont = PC_DEF_ALL_CONT;
        c->reserved0 = 0u;
        c->reserved1 = 0u;
        c->reserved2 = 0u;
        c->reserved3 = 0u;
    }
}

/* Clamp fields, update checksum, and mirror all 7 settings into live pc_state. */
static void pc_mirror_cfg(struct pc_cfg *c, struct pc_state *st)
{
    c->magic = PC_CFG_MAGIC;
    c->cfg_ver = PC_CFG_VER;
    c->enabled = c->enabled ? 1u : 0u;
    if (c->keep_n != 4u && c->keep_n != 6u && c->keep_n != 8u && c->keep_n != 10u)
        c->keep_n = PC_DEF_KEEP_N;
    if (c->rate_idx >= PC_RATE_COUNT) c->rate_idx = PC_DEF_RATE_IDX;
    if (c->timeout_idx >= PC_TMO_COUNT) c->timeout_idx = PC_DEF_TIMEOUT_IDX;
    c->trigger = c->trigger ? 1u : 0u;
    c->osd = 0u;
    c->all_cont = c->all_cont ? 1u : 0u;
    c->checksum = pc_cfg_checksum(c);

    st->p_on = c->enabled;
    st->p_keep_n = c->keep_n;
    st->p_interval_us = pc_rate_to_us(c->rate_idx);
    st->p_timeout_us = pc_timeout_to_us(c->timeout_idx);
    st->p_trigger = c->trigger;
    st->p_osd = 0u;
    st->p_all_cont = c->all_cont;
}

/* Format dynamic Home row right-hand summary: "OFF" or e.g. "ON 6f/6fps" / "ON 8f/10f AEL". */
static void pc_format_summary(struct pc_ui_ctx *u)
{
    char *p = u->summary;
    const struct pc_cfg *c = u->cfg;
    if (!c->enabled) {
        p[0] = 'O'; p[1] = 'F'; p[2] = 'F'; p[3] = 0;
        return;
    }
    u32 i = 0u;
    p[i++] = 'O'; p[i++] = 'N'; p[i++] = ' ';
    if (c->keep_n >= 10u) { p[i++] = '1'; p[i++] = '0'; }
    else { p[i++] = (char)('0' + c->keep_n); }
    p[i++] = 'f'; p[i++] = '/';
    if (c->rate_idx == 0u) { p[i++] = '4'; }
    else if (c->rate_idx == 1u) { p[i++] = '6'; }
    else if (c->rate_idx == 2u) { p[i++] = '1'; p[i++] = '0'; }
    else { p[i++] = '1'; p[i++] = '8'; }
    if (c->trigger == PC_TRIG_AEL) {
        p[i++] = 'f'; p[i++] = ' '; p[i++] = 'A'; p[i++] = 'E'; p[i++] = 'L';
    } else {
        p[i++] = 'f'; p[i++] = 'p'; p[i++] = 's';
    }
    p[i] = 0;
}

static int pc_busy(const struct pc_ui_ctx *u)
{
    if (!u || !u->state || u->state->p_state != PC_ST_IDLE) return 1;
    u32 sel = PC_W(PC_MOV_SELECTOR) == 0x21u ? PC_MOVREC_SEL21 : PC_MOVREC_DEFAULT;
    if (PC_B8(sel) || PC_W(PC_XMP_FOBJ_PTR) || PC_B8(PC_MOV_ACTIVE)) return 1;
    return 0;
}

/* Safe in-place 32-byte pc_cfg writeback into PreCap's own .BIN at PC_CFG_FILE_OFF. */
static u32 pc_save_cfg(struct pc_ui_ctx *u)
{
    if (pc_busy(u)) { u->refused++; return 0u; }
    if (!u->path[0] || !u->svc || u->svc->version < 5u || !u->svc->file_is) {
        u->save_fails++;
        return 0u;
    }
    /* Mandatory safety gate: never create or overwrite a renamed/replaced file. */
    if (u->svc->file_is(u->svc, u->path, u->block, PC_SL4_HDR_LEN) != SL_OK) {
        u->save_fails++;
        return 0u;
    }

    u->cfg->checksum = pc_cfg_checksum(u->cfg);
    u32 fo = pc_uca(u->svc, u->fobj_cached);
    u32 back_c = u->fobj_cached + 0x300u;     /* cached alias for CPU writes   */
    u32 back_u = pc_uca(u->svc, back_c);      /* uncached alias for file DMA   */
    const u32 *src = (const u32 *)u->cfg;
    for (u32 i = 0u; i < PC_CFG_SIZE / 4u; ++i)
        PC_W(back_c + 0x40u + 4u * i) = src[i];
    ((void (*)(void))PC_F_DCACHE)();

    u32 ok = 0u;
    ((pc_fw2)PC_F_CTOR)(fo, 1u);
    if (((pc_fw3)PC_F_OPEN)(fo, (u32)(uintptr_t)u->path, 7u)) {
        if (((pc_fw3)PC_F_SEEK)(fo, PC_CFG_FILE_OFF, 0u)
            && ((pc_fw3)PC_F_WRITE)(fo, back_u + 0x40u, PC_CFG_SIZE)
            && ((pc_fw3)PC_F_SEEK)(fo, PC_CFG_FILE_OFF, 0u)) {
            PC_W(back_c + 0x20u) = 0u;        /* bytes-read output word        */
            ((void (*)(void))PC_F_DCACHE)();
            ((pc_fw4)PC_F_READ)(fo, back_u, PC_CFG_SIZE, back_u + 0x20u);
            ((void (*)(void))PC_F_DCACHE)();
            ok = (PC_W(back_c + 0x20u) == PC_CFG_SIZE) ? 1u : 0u;
            for (u32 i = 0u; ok && i < PC_CFG_SIZE / 4u; ++i) {
                if (PC_W(back_c + 4u * i) != src[i]) ok = 0u;
            }
        }
        ((pc_fw1)PC_F_CLOSE)(fo);
    }
    ((pc_fw2)PC_F_DTOR)(fo, 2u);

    if (ok) u->saves++;
    else u->save_fails++;
    return ok;
}

static void pc_apply_and_save(struct pc_ui_ctx *u)
{
    pc_mirror_cfg(u->cfg, u->state);
    pc_save_cfg(u);
    pc_format_summary(u);
    if (u->svc && u->svc->page_refresh && u->home_row >= 0)
        u->svc->page_refresh(u->svc, u->home_row);
}

/* ---- Flagship Y5_1 FT4S single-page callbacks (FT_PRECAP) ------------------ */
static void pc_set_req_text(struct pc_ui_ctx *u, u32 tid, const char *s)
{
    char *dst = (char *)fpui_text(u->ui, tid);
    if (!dst) return;
    pc_strcpy(dst, s, 32u);
}

static void pc_refresh_pages(struct pc_ui_ctx *u)
{
    const void *ui = u->ui;
    const struct pc_cfg *c = u->cfg;
    if (!ui) return;

    u32 fidx = pc_keep_to_idx(c->keep_n);
    fpui_set(ui, PV_ON_V, c->enabled);
    fpui_set(ui, PV_FRM_V, fidx);
    fpui_set(ui, PV_RAT_V, c->rate_idx);
    fpui_set(ui, PV_TRG_V, c->trigger);
    fpui_set(ui, PV_TMO_V, c->timeout_idx);
    fpui_set(ui, PV_DRV_V, c->all_cont);

    fpui_set_text(ui, PV_ON_T, fpui_text(ui, c->enabled ? T_ON : T_OFF));
    fpui_set_text(ui, PV_FRM_T, fpui_text(ui, T_F4 + fidx));
    fpui_set_text(ui, PV_RAT_T, fpui_text(ui, T_R4 + c->rate_idx));
    fpui_set_text(ui, PV_TRG_T, fpui_text(ui, c->trigger ? T_TRG_AEL : T_TRG_S1));
    fpui_set_text(ui, PV_TMO_T, fpui_text(ui, T_T10 + c->timeout_idx));
    fpui_set_text(ui, PV_DRV_T, fpui_text(ui, c->all_cont ? T_DRV_ALL : T_DRV_HI));
}

static u32 pc_ui_key_body(uintptr_t desc)
{
    struct pc_ui_ctx *u = pc_ctx();
    if (!u || !u->ui) return 0u;
    u32 key = fpui_value(desc);
    if (!key) return 0u;

    if (key == PC_KEY_MENU) {
        u->view = PC_VIEW_HOME;
        if (u->svc && u->svc->page_refresh && u->home_row >= 0)
            u->svc->page_refresh(u->svc, u->home_row);
        pc_set_req_text(u, T_BACK, fpui_text(u->ui, T_RETURN));
        fpui_set(u->ui, PV_BACK, ++u->goseq);
    }
    fpui_set(u->ui, PV_KEY, 0u);
    return 0u;
}
static u32 pc_ui_key(uintptr_t d) { return pc_aligned_call(pc_ui_key_body, d); }

static u32 pc_ui_var_changed(uintptr_t desc, int which)
{
    struct pc_ui_ctx *u = pc_ctx();
    if (!u || !u->ui || !u->cfg) return 0u;
    u32 v = fpui_value(desc);
    struct pc_cfg *c = u->cfg;
    int changed = 0;

    if (which == 0 && v <= 1u && c->enabled != (u8)v) { c->enabled = (u8)v; changed = 1; }
    else if (which == 1 && v <= 3u) {
        u8 kn = (u8)pc_idx_to_keep(v);
        if (c->keep_n != kn) { c->keep_n = kn; changed = 1; }
    }
    else if (which == 2 && v < PC_RATE_COUNT && c->rate_idx != (u8)v) { c->rate_idx = (u8)v; changed = 1; }
    else if (which == 3 && v <= 1u && c->trigger != (u8)v) { c->trigger = (u8)v; changed = 1; }
    else if (which == 4 && v < PC_TMO_COUNT && c->timeout_idx != (u8)v) { c->timeout_idx = (u8)v; changed = 1; }
    else if (which == 5 && v <= 1u && c->all_cont != (u8)v) { c->all_cont = (u8)v; changed = 1; }

    if (changed) pc_apply_and_save(u);
    pc_refresh_pages(u);
    return 0u;
}

static u32 pc_w_on(uintptr_t d)  { return pc_aligned_call2(pc_ui_var_changed, d, 0); }
static u32 pc_w_frm(uintptr_t d) { return pc_aligned_call2(pc_ui_var_changed, d, 1); }
static u32 pc_w_rat(uintptr_t d) { return pc_aligned_call2(pc_ui_var_changed, d, 2); }
static u32 pc_w_trg(uintptr_t d) { return pc_aligned_call2(pc_ui_var_changed, d, 3); }
static u32 pc_w_tmo(uintptr_t d) { return pc_aligned_call2(pc_ui_var_changed, d, 4); }
static u32 pc_w_drv(uintptr_t d) { return pc_aligned_call2(pc_ui_var_changed, d, 5); }

static u32 pc_jump_open_body(uintptr_t arg)
{
    struct pc_ui_ctx *u = (struct pc_ui_ctx *)arg;
    if (!u || !u->ui) return (u32)SL_BADARG;
    u->view = PC_VIEW_PAGE1;
    pc_refresh_pages(u);
    pc_set_req_text(u, T_BACK, 0);
    fpui_set(u->ui, PV_FOCUS, fpui_first(u->ui, PV_ROW0_P1));
    return (u32)fpui_open(u->svc, fpui_text(u->ui, T_PAGE1));
}
static int pc_jump_open(void *arg) { return (int)pc_aligned_call(pc_jump_open_body, (uintptr_t)arg); }

/* Build "<dir>\UI\PRECAP.BIN" from self path (zero string literals). */
static void pc_build_ui_path(char *out, const char *self)
{
    u32 n = 0u, cut = 0u;
    if (self) {
        while (self[n] && n < 44u) {
            if (self[n] == '\\') cut = n;
            ++n;
        }
    }
    u32 o = 0u;
    if (cut) {
        for (u32 i = 0u; i <= cut; ++i) out[o++] = self[i];
    } else {
        out[o++] = '\\'; out[o++] = 'f'; out[o++] = 'p';
        out[o++] = 'S';  out[o++] = 'u'; out[o++] = 'p'; out[o++] = '\\';
    }
    out[o++] = 'U'; out[o++] = 'I'; out[o++] = '\\';
    out[o++] = 'P'; out[o++] = 'R'; out[o++] = 'E'; out[o++] = 'C';
    out[o++] = 'A'; out[o++] = 'P'; out[o++] = '.'; out[o++] = 'B';
    out[o++] = 'I'; out[o++] = 'N'; out[o] = 0;
}

/* ---- Graceful fallback rows (when PRECAP.BIN absent or svc < 6) ------------ */
static int pc_fb_on_get(void *arg)  { return ((struct pc_ui_ctx *)arg)->cfg->enabled ? 1 : 0; }
static int pc_fb_frm_get(void *arg)
{
    u32 idx = pc_keep_to_idx(((struct pc_ui_ctx *)arg)->cfg->keep_n);
    return (int)(idx > 2u ? 2u : idx);        /* Home list cap is 3: 4 / 6 / 8 */
}
static int pc_fb_rat_get(void *arg)
{
    u32 idx = ((struct pc_ui_ctx *)arg)->cfg->rate_idx;
    return (int)(idx > 2u ? 2u : idx);        /* 4 fps / 6 fps / 10 fps */
}
static int pc_fb_trg_get(void *arg) { return ((struct pc_ui_ctx *)arg)->cfg->trigger ? 1 : 0; }

static u32 pc_fb_on_set_body(uintptr_t arg, int v)
{
    struct pc_ui_ctx *u = (struct pc_ui_ctx *)arg;
    if (v != 0 && v != 1) return 1u;
    if (u->cfg->enabled != (u8)v) { u->cfg->enabled = (u8)v; pc_apply_and_save(u); }
    return 0u;
}
static u32 pc_fb_frm_set_body(uintptr_t arg, int v)
{
    struct pc_ui_ctx *u = (struct pc_ui_ctx *)arg;
    if (v < 0 || v > 2) return 1u;
    u8 kn = (u8)pc_idx_to_keep((u32)v);
    if (u->cfg->keep_n != kn) { u->cfg->keep_n = kn; pc_apply_and_save(u); }
    return 0u;
}
static u32 pc_fb_rat_set_body(uintptr_t arg, int v)
{
    struct pc_ui_ctx *u = (struct pc_ui_ctx *)arg;
    if (v < 0 || v > 2) return 1u;
    if (u->cfg->rate_idx != (u8)v) { u->cfg->rate_idx = (u8)v; pc_apply_and_save(u); }
    return 0u;
}
static u32 pc_fb_trg_set_body(uintptr_t arg, int v)
{
    struct pc_ui_ctx *u = (struct pc_ui_ctx *)arg;
    if (v != 0 && v != 1) return 1u;
    if (u->cfg->trigger != (u8)v) { u->cfg->trigger = (u8)v; pc_apply_and_save(u); }
    return 0u;
}

static int pc_fb_on_set(void *a, int v)  { return (int)pc_aligned_call2(pc_fb_on_set_body, (uintptr_t)a, v); }
static int pc_fb_frm_set(void *a, int v) { return (int)pc_aligned_call2(pc_fb_frm_set_body, (uintptr_t)a, v); }
static int pc_fb_rat_set(void *a, int v) { return (int)pc_aligned_call2(pc_fb_rat_set_body, (uintptr_t)a, v); }
static int pc_fb_trg_set(void *a, int v) { return (int)pc_aligned_call2(pc_fb_trg_set_body, (uintptr_t)a, v); }

static int pc_install_fallback(struct pc_ui_ctx *u)
{
    const struct sl_svc *svc = u->svc;
    u->fallback_mode = 1u;

    /* Titles via immediates (zero .rodata). */
    u->s_t_frm[0] = 0x43657250u; u->s_t_frm[1] = 0x46207061u; /* "PreCap F" */
    u->s_t_frm[2] = 0x656D6172u; u->s_t_frm[3] = 0x00000073u; /* "rames"    */
    u->s_t_rat[0] = 0x43657250u; u->s_t_rat[1] = 0x52207061u; /* "PreCap R" */
    u->s_t_rat[2] = 0x00657461u; u->s_t_rat[3] = 0u;          /* "ate"      */
    u->s_t_trg[0] = 0x43657250u; u->s_t_trg[1] = 0x54207061u; /* "PreCap T" */
    u->s_t_trg[2] = 0x00676972u; u->s_t_trg[3] = 0u;          /* "rig"      */

    /* Choice labels via immediates: "4", "6", "8", "4 fps", "6 fps", "10 fps", "S1", "AEL" */
    u->s_lbl[0]  = 0x00000034u;                                /* "4"       */
    u->s_lbl[1]  = 0x00000036u;                                /* "6"       */
    u->s_lbl[2]  = 0x00000038u;                                /* "8"       */
    u->s_lbl[3]  = 0x70662034u; u->s_lbl[4]  = 0x00000073u;    /* "4 fps"   */
    u->s_lbl[5]  = 0x70662036u; u->s_lbl[6]  = 0x00000073u;    /* "6 fps"   */
    u->s_lbl[7]  = 0x66203031u; u->s_lbl[8]  = 0x00007370u;    /* "10 fps"  */
    u->s_lbl[9]  = 0x00003153u;                                /* "S1"      */
    u->s_lbl[10] = 0x004C4541u;                                /* "AEL"     */

    u->fb_frm_choices[0] = (const char *)&u->s_lbl[0];
    u->fb_frm_choices[1] = (const char *)&u->s_lbl[1];
    u->fb_frm_choices[2] = (const char *)&u->s_lbl[2];
    u->fb_rat_choices[0] = (const char *)&u->s_lbl[3];
    u->fb_rat_choices[1] = (const char *)&u->s_lbl[5];
    u->fb_rat_choices[2] = (const char *)&u->s_lbl[7];
    u->fb_trg_choices[0] = (const char *)&u->s_lbl[9];
    u->fb_trg_choices[1] = (const char *)&u->s_lbl[10];

    u->rows[0].kind = SL_ROW_TOGGLE;
    u->rows[0].n_choices = 0u;
    u->rows[0].title = (const char *)u->s_title;
    u->rows[0].value = 0;
    u->rows[0].get = pc_fb_on_get;
    u->rows[0].set = pc_fb_on_set;
    u->rows[0].choices = 0;
    u->rows[0].open = 0;
    u->rows[0].arg = u;

    u->rows[1].kind = SL_ROW_LIST;
    u->rows[1].n_choices = 3u;
    u->rows[1].title = (const char *)u->s_t_frm;
    u->rows[1].value = 0;
    u->rows[1].get = pc_fb_frm_get;
    u->rows[1].set = pc_fb_frm_set;
    u->rows[1].choices = u->fb_frm_choices;
    u->rows[1].open = 0;
    u->rows[1].arg = u;

    u->rows[2].kind = SL_ROW_LIST;
    u->rows[2].n_choices = 3u;
    u->rows[2].title = (const char *)u->s_t_rat;
    u->rows[2].value = 0;
    u->rows[2].get = pc_fb_rat_get;
    u->rows[2].set = pc_fb_rat_set;
    u->rows[2].choices = u->fb_rat_choices;
    u->rows[2].open = 0;
    u->rows[2].arg = u;

    u->rows[3].kind = SL_ROW_LIST;
    u->rows[3].n_choices = 2u;
    u->rows[3].title = (const char *)u->s_t_trg;
    u->rows[3].value = 0;
    u->rows[3].get = pc_fb_trg_get;
    u->rows[3].set = pc_fb_trg_set;
    u->rows[3].choices = u->fb_trg_choices;
    u->rows[3].open = 0;
    u->rows[3].arg = u;

    u->home_row = svc->page_add(svc, &u->rows[0]);
    (void)svc->page_add(svc, &u->rows[1]);
    (void)svc->page_add(svc, &u->rows[2]);
    (void)svc->page_add(svc, &u->rows[3]);
    return u->home_row;
}

/* ---- Main C entry called by precap.S (Thumb) ------------------------------- */
int precap_c_init(void *block, const void *svc_ptr,
                  struct pc_state *state, struct pc_cfg *cfg,
                  void *scratch)
{
    const struct sl_svc *svc = (const struct sl_svc *)svc_ptr;
    if (!block || !svc || !state || !cfg || !scratch) return SL_BADARG;

    struct pc_ui_ctx *u = (struct pc_ui_ctx *)scratch;
    pc_zero(u, sizeof(*u));
    u->svc = svc;
    u->block = block;
    u->state = state;
    u->cfg = cfg;
    u->fobj_cached = (u32)(uintptr_t)scratch + 0x400u;
    u->home_row = -1;
    u->view = PC_VIEW_HOME;

    /* 1. Validate/sanitize persistent config and mirror into live pc_state. */
    pc_validate_cfg(cfg);
    pc_mirror_cfg(cfg, state);

    /* 2. Capture own file path for safe self-writeback & UI\PRECAP.BIN lookup. */
    if (svc->version >= 5u && svc->self_path) {
        const char *p = svc->self_path(svc, block);
        if (p) pc_strcpy(u->path, p, sizeof(u->path));
    }
    u->s_title[0] = 0x43657250u;              /* "PreC" */
    u->s_title[1] = 0x00007061u;              /* "ap"   */
    pc_format_summary(u);

    /* 3. Register UI: try flagship FT4S sub-page (svc >= 6), else fallback rows. */
    int ui_rc = SL_BADARG;
    if (svc->version >= 5u && svc->page_add) {
        const void *ui = 0;
        if (svc->version >= 6u && svc->file_read && svc->borrow) {
            char ui_path[64];
            pc_build_ui_path(ui_path, u->path);
            ui = fpui_read(svc, ui_path);
            if (ui) {
                const struct fpui_file *f = (const struct fpui_file *)ui;
                if (f->n_vars != PV_COUNT || f->n_texts != T_COUNT || fpui_install(svc, ui) != 0u)
                    ui = 0;
            }
        }

        if (ui) {
            u->ui = ui;
            *(volatile u32 *)(uintptr_t)pc_ctx_at() = (u32)(uintptr_t)u;
            if (svc->publish) svc->publish(svc);

            pc_set_req_text(u, T_BACK, 0);
            fpui_watch(ui, PV_KEY, &pc_ui_key);
            fpui_watch(ui, PV_ON_V, &pc_w_on);
            fpui_watch(ui, PV_FRM_V, &pc_w_frm);
            fpui_watch(ui, PV_RAT_V, &pc_w_rat);
            fpui_watch(ui, PV_TRG_V, &pc_w_trg);
            fpui_watch(ui, PV_TMO_V, &pc_w_tmo);
            fpui_watch(ui, PV_DRV_V, &pc_w_drv);
            pc_refresh_pages(u);

            u->rows[0].kind = SL_ROW_JUMP;
            u->rows[0].n_choices = 0u;
            u->rows[0].title = (const char *)u->s_title;
            u->rows[0].value = u->summary;
            u->rows[0].get = 0;
            u->rows[0].set = 0;
            u->rows[0].choices = 0;
            u->rows[0].open = &pc_jump_open;
            u->rows[0].arg = u;
            u->home_row = svc->page_add(svc, &u->rows[0]);
            ui_rc = u->home_row >= 0 ? SL_OK : u->home_row;
        } else {
            ui_rc = pc_install_fallback(u);
            if (ui_rc >= 0) ui_rc = SL_OK;
        }
    }

    return ui_rc;
}
