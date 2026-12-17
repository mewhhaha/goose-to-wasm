// Exclude nested class body executions. Keep each discovery iteration separate.
struct lp_body {
    int fn, frame, iteration, redo, dirty, store_ok, recursive, own_change, child_change, certified,
        scc, scc_change;
    uint64_t own;
};
static struct lp_body bodies[1 << 17];
static int nbodies;
static uint64_t children;
static __attribute__((noinline)) struct lp_body *finish_body(int fn, int frame, int iter,
                                                             uint64_t t, uint64_t nested) {
    uint64_t total = lp_read(0) - t;
    if (nbodies >= 1 << 17)
        abort();
    struct lp_body *p = &bodies[nbodies++];
    p->fn = fn;
    p->frame = frame;
    p->iteration = iter;
    p->own = total - (children - nested);
    children = total + nested;
    return p;
}
static __attribute__((noinline)) void save_bodies(void) {
    FILE *f = fopen("bodies.bin", "wb");
    if (!f || fwrite(bodies, sizeof *bodies, nbodies, f) != nbodies || fclose(f))
        abort();
}
