/* Select the sender layout before either side reads its node or checker rows. */
typedef struct {
    void (*node_open)(void);
    void (*core_open)(void);
    void (*install_open)(GRef, GRef);
    void (*hash)(GRef, GRef);
    bool (*entry)(GRef, GRef, bool);
    bool (*worker_shape)(GRef, GRef, bool);
    void (*before)(GRef, GRef);
    void (*after)(GRef, GRef);
    int64_t (*commit)(GRef, GRef, int64_t, GRef, int64_t);
    void (*call)(int64_t, int64_t, int64_t, int64_t, int64_t);
    bool *recording;
    unsigned (*fingerprint)(void);
    void (*share_fingerprint)(unsigned);
} CliVariant;

#define CLI_FINGERPRINT_ACCESS(i) \
    static unsigned shape##i##_fingerprint(void) { \
        return shape##i##_cli_install_packet ? __atomic_load_n( \
                &shape##i##_cli_install_packet->fingerprint, __ATOMIC_ACQUIRE) : 0; \
    } \
    static void shape##i##_share_fingerprint(unsigned value) { \
        if (shape##i##_cli_install_packet) __atomic_store_n( \
                &shape##i##_cli_install_packet->fingerprint, value, __ATOMIC_RELEASE); \
    }
CLI_FINGERPRINT_FUNCTIONS
#undef CLI_FINGERPRINT_ACCESS

#define CLI_VARIANT(i) {shape##i##_cli_transfer_open, shape##i##_cli_core_open, \
    shape##i##_cli_install_open, shape##i##_cli_install_hash, shape##i##_cli_same_entry, \
    shape##i##_cli_core_worker_shape, shape##i##_cli_transfer_before, shape##i##_cli_transfer_after, \
    shape##i##_cli_install_commit, shape##i##_cli_core_call, &shape##i##_core_worker_active, \
    shape##i##_fingerprint, shape##i##_share_fingerprint}
static const CliVariant cli_variants[] = {
CLI_VARIANT_ENTRIES
};
#undef CLI_VARIANT
#define CLI_VARIANT_COUNT (sizeof cli_variants / sizeof *cli_variants)

static unsigned *cli_shared_variant;
static const CliVariant *cli_current_variant;

static void cli_transfer_open(void) {
    if (!combined_first_getenv("GOOSE_CLI_TRANSFER")) return;
    void *state = mmap(NULL, sizeof *cli_shared_variant, PROT_READ | PROT_WRITE,
                       MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (state == MAP_FAILED) return;
    cli_shared_variant = state;
    for (size_t i = 0; i < CLI_VARIANT_COUNT; ++i) cli_variants[i].node_open();
}

static void cli_core_open(void) {
    if (!cli_shared_variant) return;
    for (size_t i = 0; i < CLI_VARIANT_COUNT; ++i) cli_variants[i].core_open();
}

static void cli_install_open(GRef p, GRef c) {
    if (!cli_shared_variant) return;
    for (size_t i = 0; i < CLI_VARIANT_COUNT; ++i) cli_variants[i].install_open(p, c);
}

static void cli_install_hash(GRef p, GRef c) {
    if (!cli_shared_variant) return;
    cli_variants[0].hash(p, c);
    const unsigned value = cli_variants[0].fingerprint();
    if (value == 1 || value == 2)
        for (size_t i = 1; i < CLI_VARIANT_COUNT; ++i) cli_variants[i].share_fingerprint(value);
}

static void cli_transfer_before(GRef p, GRef c) {
    if (!cli_shared_variant) return;
    if (first_cli_speculating) {
        for (size_t i = 0; i < CLI_VARIANT_COUNT; ++i) {
            const CliVariant *variant = &cli_variants[i];
            if (!variant->entry(p, c, true) || !variant->worker_shape(p, c, false)) continue;
            cli_current_variant = variant;
            __atomic_store_n(cli_shared_variant, i + 1, __ATOMIC_RELEASE);
            fprintf(stderr, "LIVE_CLI_VARIANT W %zu\n", i + 1);
            break;
        }
        if (!cli_current_variant) fputs("LIVE_CLI_VARIANT_UNAVAILABLE\n", stderr);
    } else {
        unsigned selected = __atomic_load_n(cli_shared_variant, __ATOMIC_ACQUIRE);
        if (selected == 0 && combined_first_getenv("GOOSE_CLI_TRANSFER_WAIT")) {
            const uint64_t deadline = first_delta_ns() + 10000000;
            do {
                sched_yield();
                selected = __atomic_load_n(cli_shared_variant, __ATOMIC_ACQUIRE);
            } while (selected == 0 && first_delta_ns() < deadline);
        }
        if (selected == 0 || selected > CLI_VARIANT_COUNT) return;
        cli_current_variant = &cli_variants[selected - 1];
        fprintf(stderr, "LIVE_CLI_VARIANT P %u\n", selected);
    }
    if (cli_current_variant) cli_current_variant->before(p, c);
}

static void cli_transfer_after(GRef p, GRef c) {
    if (!cli_current_variant) return;
    cli_current_variant->after(p, c);
    cli_current_variant = NULL;
}

static int64_t cli_install_commit(GRef p, GRef c, int64_t target, GRef list, int64_t token) {
    if (!cli_current_variant) return -1;
    int64_t result = cli_current_variant->commit(p, c, target, list, token);
    if (result >= 0) cli_current_variant = NULL;
    return result;
}

static bool cli_core_is_active(void) {
    return cli_current_variant && *cli_current_variant->recording;
}

static void cli_core_call(int64_t target, int64_t token, int64_t frame, int64_t before, int64_t after) {
    if (cli_current_variant) cli_current_variant->call(target, token, frame, before, after);
}
