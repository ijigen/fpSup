/* library.py: one mutable per-cube record inside our own LUT.BIN. */
#define LIB_MAGIC 0x31424C43u
#define LIB_NONE 0xFFFFFFFFu
#define LIB_MAX 32u
#define LIB_ENABLED 1u
#define LIB_SPACE 2u
#define LIB_GAMMA 4u
#define LIB_MATRIX 8u                  /* the color matrix resolves (a bad custom one does not) */
#define LIB_READY (LIB_SPACE|LIB_GAMMA|LIB_MATRIX)
#define LIB_ALL (LIB_ENABLED|LIB_READY)
#define AUTH_CUSTOM 16u                /* author_flags: the author's custom matrices parsed */
/* 0.1.8test (Bei 2026-12-02): the input range.  "fp latitude" (the default) reads a plain 0..1 3D cube -- a DaVinci
 * Generate LUT export made with the fp range node on (projects/lut-sup/assets/davinci-range-nodes/GUIDE.md) -- as
 * fp_finish_lut.py would have written it: its Gamma's lo..hi (Linear: a 4096-point shaper from linear 0..16 first,
 * import.c imp_fp_apply); "0-1" reads it as written (the rule before).  A cube with its own range or a 1D stage,
 * and every Blackmagic Design one, is read as written whatever the setting.  lib_entry.range (the word was
 * source_hash, never written but 0 and never read -- an older sup keeps it as it is):
 *   RNG_KNOWN  imp_author looked at the file's first 4 KiB (0.1.8test+; library_init / imp_scan look again until then)
 *   RNG_PLAIN  ... and saw a 3D size, no 1D size or range, the 3D range and DOMAIN_MIN / MAX (if any) 0 .. 1
 *   RNG_A_*    the author's # FPSUP_INPUT_RANGE fp | unit; RNG_U_* the user's choice (none = the author's, else fp) */
#define RNG_KNOWN  1u
#define RNG_PLAIN  2u
#define RNG_A_SET  4u
#define RNG_A_UNIT 8u
#define RNG_U_SET  16u
#define RNG_U_UNIT 32u
#define RNG_ALL    63u
enum { MAT_STANDARD, MAT_OFF, MAT_CUSTOM, MAT_P6K, MAT_N };   /* the DNG profile the LUT was made on; MAT_P6K (0.1.12test,
                                                    * Bei 12-04): "Pocket 6K", the one matrix of Gamma Film Gen 4 (global 8)
                                                    * and of no other -- lib_resolve; the DNG stays stock with it (dng.c) */
#define G_NONE 0xFFu
#define ORIGIN_CAMERA 1u               /* import.c: a .cube copied to the folder */
#define ORIGIN_GONE   2u               /* ... whose file is no longer there */
enum { VIEW_LEGACY, VIEW_COLOR, VIEW_MANAGER, VIEW_PICKER, VIEW_SETTINGS };
/* v3 (user 2026-11-03): the author's values and the user's are kept apart.
 * flags/color/gamma/matrix are the effective values, always lib_resolve() of
 * the two layers: the user's where user_flags has the bit, else the author's.
 * Gammas in the layers are the global index (6 = Blackmagic Design Film; 7, read as 6,
 * was its Extended Video until 2026-11-18; 8 = Film Gen 4 (Pocket 6K), 0.1.12test); the effective
 * gamma is the index within its family, as before.  cm: the author's custom
 * ColorMatrix1 (A) / 2 (D65), XYZ -> camera before the body's calibration, Q20. */
struct lib_entry {
    u8 sha[32]; char name[64];
    u32 flags, color, gamma, amount;
    u32 source_len, range, source_options, origin;   /* range: RNG_* (0.1.8test) */   /* import.c ORIGIN_*: 0 = prepared on a computer */
    u32 matrix, author_flags, author_color, author_gamma, author_matrix, user_flags, user_color, user_gamma;
    u32 user_matrix, reserved0[3];
    i32 cm[2][9];
    u32 reserved1[2];
};
struct lib_header {
    u32 magic, version, header_len, record_len, count, active, checksum, reserved;
    u8 identity[32];
};
struct lib_catalog { struct lib_header h; struct lib_entry entries[LIB_MAX]; };
_Static_assert(sizeof(struct lib_header)==64,"library header");
_Static_assert(sizeof(struct lib_entry)==256,"library record");
struct lut4_state;
static int imp_scan(struct lut4_state *);
static void imp_icons(struct lut4_state *);
static int imp_asset(struct lut4_state *,unsigned);
static int library_save(struct lut4_state *);
