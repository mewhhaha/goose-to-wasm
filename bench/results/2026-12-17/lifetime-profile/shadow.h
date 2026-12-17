// Shadow lookup only. Always run the real local-holder predicate and compare.
struct lp_decision {
    uint64_t replay, array, before, after, baseline;
    int answer;
};
static struct lp_decision checks[1 << 18];
static int check_count;
static uint64_t replay_id, current_type;
static __attribute__((noinline)) void lp_enter_replay(void) { replay_id++; }
static __attribute__((noinline)) void lp_array(uint64_t type) { current_type = type + 1; }
static __attribute__((noinline)) void lp_reset(void) { current_type = 0; }
static __attribute__((noinline)) void lp_begin_check(void) {
    if (check_count >= 1 << 18)
        abort();
    struct lp_decision *c = &checks[check_count];
    c->replay = replay_id;
    c->array = current_type;
    uint64_t t0 = lp_read(0);
    c->baseline = lp_read(0) - t0;
    c->before = lp_read(0);
}
static __attribute__((noinline)) void lp_end_check(int answer) {
    uint64_t t1 = lp_read(0);
    struct lp_decision *c = &checks[check_count++];
    c->after = t1;
    c->answer = answer;
}
static __attribute__((noinline)) void lp_finish(void) {
    FILE *f = fopen("decisions.bin", "wb");
    if (!f || fwrite(checks, sizeof *checks, check_count, f) != check_count || fclose(f))
        abort();
}
