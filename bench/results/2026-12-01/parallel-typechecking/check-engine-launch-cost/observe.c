/* The idle child holds the same COW image while the parent checks. */
static bool engine_first_annotation;

static void engine_idle_worker(void) {
    SPARSE_REQUIRE(close(engine_idle_pipes[1]) == 0);
    uint8_t ignored;
    ssize_t result;
    do { result = read(engine_idle_pipes[0], &ignored, sizeof ignored); }
    while (result < 0 && errno == EINTR);
    _exit(result == 0 ? 0 : 1);
}

static void engine_lifetime_mark(const char *event) {
    static int enabled = -1;
    if (enabled < 0) enabled = getenv("GOOSE_ENGINE_LANE_RUSAGE") != NULL;
    if (!enabled) return;
    struct rusage usage;
    SPARSE_REQUIRE(getrusage(RUSAGE_SELF, &usage) == 0);
    fprintf(stderr, "LIVE_ENGINE_LANE_MARK %s %" PRIu64 " %" PRIu64 " %" PRIu64 " %ld %ld %ld\n",
            event, delta_ns(), engine_clock_us(usage.ru_utime), engine_clock_us(usage.ru_stime),
            usage.ru_minflt, usage.ru_nvcsw, usage.ru_nivcsw);
}
