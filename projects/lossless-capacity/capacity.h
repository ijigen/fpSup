#ifndef FPSUP_CAPACITY_H
#define FPSUP_CAPACITY_H
#include <stdint.h>

/* No compression-ratio prediction. Credits come from a successfully submitted
 * file becoming smaller, after rounding BOTH sizes to media clusters.
 * Keep 5% of each saving and initially withhold max(256 MiB, eight RAW frames).
 * Pending captures already cost a full RAW frame in the original allowance.
 * All calls are serialized by the adapter, not by this arithmetic policy. */
struct capacity {
    uint32_t active, initial, limit, ceiling, price, cluster;
    uint32_t reserve, remainder, credited_files, extra_frames;
    uint64_t pending, credited;
};

static inline void capacity_begin(struct capacity *s, uint32_t initial,
                                 uint32_t price, uint32_t cluster, uint32_t ceiling) {
    s->active = 0;
    s->initial = s->limit = initial;
    s->ceiling = ceiling;
    s->price = price;
    s->cluster = cluster;
    s->reserve = s->remainder = s->credited_files = s->extra_frames = 0;
    s->pending = s->credited = 0;
    /* Reject unknown/unreasonable inputs; never substitute a guessed format. */
    if (!initial || initial >= ceiling || ceiling > 2073601u ||
        price < 512u || price > 0x08000000u || cluster < 512u ||
        cluster > 0x02000000u || (cluster & (cluster - 1u))) return;
    s->reserve = price * 8u;
    if (s->reserve < 0x10000000u) s->reserve = 0x10000000u;
    s->active = 1;
}

static inline void capacity_credit(struct capacity *s, uint32_t raw, uint32_t actual) {
    uint32_t before, after, saving;
    if (!s->active || !actual || actual >= raw || raw > s->price ||
        s->limit >= s->ceiling) return;
    before = (raw + s->cluster - 1u) & ~(s->cluster - 1u);
    after = (actual + s->cluster - 1u) & ~(s->cluster - 1u);
    if (before <= after || before > s->price) return;
    saving = before - after;
    saving -= (saving + 19u) / 20u;  /* floor(95%); 32-bit bounded */
    if (saving <= s->reserve) { s->reserve -= saving; return; }
    saving -= s->reserve;
    s->reserve = 0;
    s->pending += saving;
    s->credited += saving;
    ++s->credited_files;
    s->remainder += saving;         /* each credit < price; sum < 2*price */
    if (s->remainder >= s->price) {
        s->remainder -= s->price;
        ++s->limit;
        ++s->extra_frames;
    }
}

/* Keep the stock reservation routine and its failure result. Only consume
 * credits if that routine succeeds. A minimum one-byte debit avoids changing
 * the original routine's zero-budget semantics. */
static inline uint32_t capacity_debit(const struct capacity *s, uint32_t price) {
    uint32_t credit;
    if (!s->active || price != s->price) return price;
    credit = s->pending >= price ? price - 1u : (uint32_t)s->pending;
    return price - credit;
}

static inline void capacity_debited(struct capacity *s, uint32_t price,
                                   uint32_t charged, uint32_t success) {
    if (success && charged < price) s->pending -= price - charged;
}
#endif
