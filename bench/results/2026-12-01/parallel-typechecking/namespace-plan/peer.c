/* A late receipt can duplicate a callee in the early worker. Bound the wait
   and report a missing receipt before using that worker's allocation plan. */
static int64_t build_peer_wait_us, build_peer_test_delay_us;

static int64_t peer_delay_setting(const char *name) {
    const char *value = getenv(name);
    if (!value) return 0;
    char *end;
    const int64_t delay = strtoll(value, &end, 10);
    if (end == value || *end || delay < 0 || delay > 50000) abort();
    return delay;
}

static int peer_wait_for(PeerSlot *slot, int64_t micros) {
    struct timespec deadline;
    if (clock_gettime(CLOCK_MONOTONIC, &deadline) != 0) abort();
    deadline.tv_nsec += (long)micros * 1000;
    if (deadline.tv_nsec >= 1000000000) {
        deadline.tv_sec++;
        deadline.tv_nsec -= 1000000000;
    }
    int status;
    do { status = sem_clockwait(&slot->ready, CLOCK_MONOTONIC, &deadline); }
    while (status < 0 && errno == EINTR);
    return status;
}

static void test_late_peer(PeerSlot *slot) {
    const uint64_t limit = delta_ns() + 100000000;
    const struct timespec poll = {.tv_nsec = 100000};
    while (!__atomic_load_n(&slot->requested, __ATOMIC_ACQUIRE)) {
        if (delta_ns() >= limit) {
            fputs("LIVE_BUILD_PEER_TEST_INACTIVE\n", stderr);
            return;
        }
        nanosleep(&poll, NULL);
    }
    struct timespec remaining = {.tv_nsec = (long)build_peer_test_delay_us * 1000};
    while (nanosleep(&remaining, &remaining) < 0 && errno == EINTR) {}
    fprintf(stderr, "LIVE_BUILD_PEER_TEST_LATE %" PRId64 "\n", build_peer_test_delay_us);
}
