/* fp 5.02 / Loader v4 companion to Lossless. Experimental; camera results in README.
 * Three sites only: CDNG setup estimate, CDNG writer call, kind-1 reservation.
 * No flash, filesystem writes, new worker, or changes to first-frame handling.
 */
#include <stdint.h>
#include "sloader4.h"
#include "capacity.h"
#define USED __attribute__((used))
#define WORD(a) (*(volatile uint32_t *)(uintptr_t)(a))
#define SETUP_SITE 0xc0378ae8u
#define WRITE_SITE 0xc03a5490u
#define DEBIT_SITE 0xc0374a38u
#define MAGIC 0x4350534cu /* LSPC */

struct bridge {
    uintptr_t state, setup, before, after, debit, original_write;
    uintptr_t clock, setup_shim, write_shim, debit_shim;
};
struct state {
    uint32_t magic, generation;
    uintptr_t recorder, context;
    struct capacity cap;
    uint32_t observations, rejected, reservations, failed_reservations;
};
struct ticket { uint32_t generation, raw; uintptr_t buffer; };
_Static_assert(sizeof(struct capacity) == 56, "capacity ABI");
_Static_assert(sizeof(struct state) == 88, "state ABI");
_Static_assert(sizeof(struct ticket) == 12, "ticket ABI");

static uint32_t irq_off(void) { return ((uint32_t (*)(void))0xc000ec14u)(); }
static void irq_restore(uint32_t m) { ((void (*)(uint32_t))0xc000ec24u)(m); }
static int live(struct state *s) {
    return s->magic == MAGIC && s->cap.active && s->recorder &&
        WORD(s->recorder + 0xa0u) == 1u &&
        !*(volatile uint8_t *)(s->recorder + 0x78u) &&
        WORD(s->recorder + 0x9cu) == s->cap.limit;
}

/* Called after the original estimator, in its setup task context. Native
 * media-info and per-frame-price routines use the same arguments as stock.
 * clock() reproduces the separate stock two-hour/FPS arithmetic in ARM/VFP. */
USED static uint32_t space_setup(uintptr_t context, uintptr_t format,
                                uintptr_t recorder, struct bridge *b) {
    struct state *s = (struct state *)b->state;
    uint32_t cap = ((uint32_t (*)(uintptr_t, uintptr_t, uint32_t))0xc03a48e8u)
                      (context, format, 1);
    uint32_t info[10], price, ceiling, mask;
    uintptr_t media;
    /* At this site recorder+0xA0 still holds constructor kind 13; stock sets
     * it to 1 later at C0379154. Authenticate the CURRENT request instead:
     * format = frame+0x10, and frame+4 is its kind (C0374418/C0377C90).
     * live() checks the recorder's kind only when frames actually arrive. */
    if (context != 0xc359be2cu || !recorder || (recorder & 3u) ||
        !format || (format & 3u) || WORD(format - 0xcu) != 1u) {
        mask = irq_off();
        ++s->generation;
        s->cap.active = 0;
        irq_restore(mask);
        return cap;
    }
    price = ((uint32_t (*)(uintptr_t, uintptr_t))0xc03a4b00u)(context, format);
    media = ((uintptr_t (*)(void))0xc03a43b8u)();
    ((void (*)(uint32_t *, uintptr_t, uint32_t))0xc03a43f0u)
        (info, media, WORD(context + 0x10u));
    ceiling = ((uint32_t (*)(void))b->clock)();
    mask = irq_off();
    ++s->generation;
    s->recorder = recorder;
    s->context = context;
    s->observations = s->rejected = s->reservations = s->failed_reservations = 0;
    capacity_begin(&s->cap, cap, price, info[5] ? 0u : info[4], ceiling);
    irq_restore(mask);
    return cap;                    /* initial cap / directory setup unchanged */
}

USED static void space_before(uintptr_t writer, uintptr_t frame,
                              struct state *s, struct ticket *t) {
    uint32_t mask = irq_off();
    t->generation = s->generation;
    t->raw = 0;
    t->buffer = 0;
    if (live(s) && writer && !(writer & 3u) && frame && !(frame & 3u) &&
        WORD(frame + 4u) == 1u && WORD(writer + 0x90u) == 1u &&
        WORD(writer + 0x8cu) == writer + 0xcu) {
        t->raw = WORD(writer + 0x14u);
        t->buffer = WORD(writer + 0x10u);
        if (!t->buffer || t->raw > s->cap.price) t->raw = 0;
    }
    irq_restore(mask);
}

/* A native success is submission, not durable storage. The length reduction
 * is nevertheless committed to this submitted file; no prediction of later
 * frames is used. Failed/partial writes, retries with unchanged lengths and
 * observations from another take receive no credit. */
USED static void space_after(uintptr_t writer, uint32_t low, uint32_t high,
                             struct state *s, const struct ticket *t) {
    uint32_t mask = irq_off();
    ++s->observations;
    if (live(s) && t->raw && t->generation == s->generation && !high && low &&
        WORD(writer + 0x90u) == 1u && WORD(writer + 0x8cu) == writer + 0xcu &&
        WORD(writer + 0x10u) == t->buffer && WORD(writer + 0x14u) == low) {
        capacity_credit(&s->cap, t->raw, low);
        WORD(s->recorder + 0x9cu) = s->cap.limit;
    } else ++s->rejected;
    irq_restore(mask);
}

USED static uint32_t space_debit(uintptr_t context, uint32_t price, struct state *s) {
    uint32_t mask = irq_off(), charged = price, result;
    if (live(s) && context == s->context) charged = capacity_debit(&s->cap, price);
    /* This exact native routine has no calls, I/O or waits: a bounded 64-bit
     * subtract. Keep the credit update and subtraction in one critical section. */
    result = ((uint32_t (*)(uintptr_t, uint32_t))0xc03a4660u)(context, charged);
    capacity_debited(&s->cap, price, charged, result);
    ++s->reservations;
    if (!result) ++s->failed_reservations;
    irq_restore(mask);
    return result;
}

static uint32_t branch(uintptr_t from, uintptr_t to) {
    return 0xeb000000u | (((to - from - 8u) >> 2) & 0x00ffffffu);
}

USED static int space_entry(void *block, const struct sl_svc *svc,
                            const char *path, struct bridge *b) {
    struct state *s = (struct state *)((uintptr_t)block + STATE_OFF);
    uint32_t setup_word = 0xeb00af7eu, write_word = 0xeb0bd652u;
    uint32_t debit_word = 0xeb00bf08u;
    uintptr_t cave, next;
    (void)path;
    if (!svc || svc->version < 5u) return SL_RELEASE;
    /* Require an already installed writer layer; the supplied filename sorts
     * after Lossless. Never run as an unexplained standalone capacity bypass. */
    if (!svc->holder(svc, WRITE_SITE, 0)) return SL_RELEASE;
    if (svc->claim(svc, SETUP_SITE, 4, &setup_word, SL_EXCL) ||
        svc->claim(svc, DEBIT_SITE, 4, &debit_word, SL_EXCL) ||
        svc->claim(svc, WRITE_SITE, 4, &write_word, SL_CHAIN)) return SL_RELEASE;
    next = svc->chain_next(svc, WRITE_SITE, 0);
    if (!next || next == 0xc069ade0u) return SL_RELEASE;
    cave = svc->cave_alloc(svc, 24);
    if (!cave) return SL_RELEASE;
    b->state = (uintptr_t)s;
    b->setup = (uintptr_t)space_setup;
    b->before = (uintptr_t)space_before;
    b->after = (uintptr_t)space_after;
    b->debit = (uintptr_t)space_debit;
    b->original_write = next;
    b->clock += (uintptr_t)b;
    b->setup_shim += (uintptr_t)b;
    b->write_shim += (uintptr_t)b;
    b->debit_shim += (uintptr_t)b;
    s->magic = MAGIC;
    WORD(cave) = WORD(cave + 8) = WORD(cave + 16) = 0xe51ff004u;
    WORD(cave + 4) = b->setup_shim;
    WORD(cave + 12) = b->write_shim;
    WORD(cave + 20) = b->debit_shim;
    svc->publish(svc);               /* all code/state ready before arming */
    WORD(SETUP_SITE) = branch(SETUP_SITE, cave);
    WORD(WRITE_SITE) = branch(WRITE_SITE, cave + 8);
    WORD(DEBIT_SITE) = branch(DEBIT_SITE, cave + 16);
    svc->publish(svc);
    return SL_KEEP;
}
