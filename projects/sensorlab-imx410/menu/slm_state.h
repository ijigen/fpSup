/* SensorLab's private stock-menu model. Resident, owned by the client sup. */
#ifndef SLM_STATE_H
#define SLM_STATE_H
#define SLM_ROWS 50u
#define SLM_TEXT 32u
#define SLM_LVTEXT 192u       /* seven images, at most 25 characters each ("<!font_S_kigou_01,BOTTOM>") */
/* 0.0.15test / 0.0.16test (Bei 2026-11-19 option B after RES-Custom; 11-24 the stock bitmap's geometry, the
 * decimals as stock images, a black edge on "FPS": menu/slm_lv_page.py).
 * SLM_LVFRAC:   the decimals' buffer: three images "<!font_S3_9,BOTTOM>" (19 bytes each) + NUL = 58, rounded up.
 * SLM_LVUNIT_S: the unit, the stock bitmaps' own word (M_fps_* / L_fps_*: "29.97 FPS"). */
#define SLM_LVFRAC 60u
#define SLM_LVUNIT_S "FPS"
struct slm_row {
    uint32_t a, b, enabled, custom;
    char text[SLM_TEXT];
};
struct slm_state {
    uint32_t ready, attempted, result, updates, picks, rejected, opened, go;
    uint32_t count[3], current[3], sent[3], sending, bank;
    uintptr_t desc[3], reader;
    struct slm_row row[3][SLM_ROWS];
    char summary[2][3][SLM_TEXT];
    uint32_t owed;            /* v0.7.1test: picks recorded in a change event, applied at the next leave() */
    /* 0.0.7test: the live view's frame rate (slm_lv_page.py) -- the integer as the stock digit images.  lv_result is
     * fpui_stock_apply's; lv_on is 1 once every variable exists and the two pages are ours. */
    uint32_t lv_result, lv_on, lv_bank, lv_posts;
    char lvfps[2][2][SLM_LVTEXT];             /* [bank][page S / M]: the integer's images and the decimal point's */
    /* 0.0.16test: the decimals' images, [bank][page].  After lvfps: the tests read lvfps at its old place.
     * lv_slot[page]: 1 + the slot (slm_lv_page.h) whose variables hold these buffers and the unit now, 0 = none --
     * every other slot's variables hold the constant " ". */
    char lvff[2][2][SLM_LVFRAC];
    uint32_t lv_slot[2];
    /* 0.0.17test: text posts held back because the GUI's pending-text arena had no room under our line (a count),
     * an SLM_Again is on its way (1), its last value, rounds in a row that still held texts back, rounds run */
    uint32_t text_owed, again, again_seq, again_run, agains;
};
#endif
