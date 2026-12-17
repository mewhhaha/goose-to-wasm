struct lp_offer {
    int frame, callee, call, site, effect, type, places, holds, reason, step;
    uint64_t before, mapped, end;
};
static struct lp_offer offers[1 << 21], *current;
static int offer_count;
static __attribute__((noinline)) void start_offer(int frame, int callee, int call, int site,
                                                  int effect, int type, int holds) {
    if (current || offer_count >= 1 << 21)
        abort();
    current = &offers[offer_count++];
    *current =
        (struct lp_offer){frame, callee, call, site, effect, type, 0, holds, 0, 0, lp_read(0)};
}
static __attribute__((noinline)) void mapped_offer(int place) {
    current->places = place;
    current->mapped = lp_read(0);
}
static __attribute__((noinline)) void end_offer(void) {
    current->end = lp_read(0);
    current = NULL;
}
static __attribute__((noinline)) void log_reason(int code) {
    if (current)
        current->reason = code;
}
static __attribute__((noinline)) void log_step(int code) {
    if (current)
        current->step = code;
}
static __attribute__((noinline)) void save_offers(void) {
    FILE *f = fopen("offers.bin", "wb");
    if (!f || fwrite(offers, sizeof *offers, offer_count, f) != offer_count || fclose(f))
        abort();
}
