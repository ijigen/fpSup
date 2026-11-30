#include "core.c"
#include "ap_calc.c"
int apc_build_host(const uint32_t *a, struct apc_work *w, struct apc_out *o)
{
    return apc_build(a[0], a[1], a[2], a[3], (int32_t)a[4], (int32_t)a[5], (int32_t)a[6], a[7], a[8], a[9], a[10],
                     a[11], a[12], a[13], w, o);
}
unsigned apc_f32_host(uint64_t n, uint64_t d) { return apc_f32(n, d); }
unsigned apc_carrier_host(unsigned n, unsigned d) { return apc_carrier(n, d)->en; }
unsigned apc_gate_host(unsigned a, unsigned b, unsigned c, unsigned d, unsigned e, unsigned f) { return apc_standby_ok(a, b, c, d, e, f); }
unsigned apc_route_host(unsigned a, unsigned b, unsigned c, unsigned d, unsigned e, unsigned f) { return apc_route_ok(a, b, c, d, e, f); }
unsigned apc_sizes(int i) { return i == 0 ? sizeof(struct apc_work) : sizeof(struct apc_out); }
void apc_limit_host(uint64_t n, uint64_t d, uint64_t lim, uint32_t *pn, uint32_t *pd) { apc_limit(n, d, lim, pn, pd); }
void apc_display_host(uint64_t an, uint64_t ad, struct apc_out *o) { apc_display(o, an, ad); }
void apc_dng_host(uint32_t hm, uint32_t v, uint32_t sn, uint32_t sd, uint32_t *on, uint32_t *od) { apc_dng_rate(hm, v, sn, sd, on, od); }
