/* Scratch-only experiment. The coordinator loans its checker and native
 * regions to one persistent native thread, with exclusive ownership. */
#include <pthread.h>

#define LEASE_CONTEXT(X) \
    X(gs_stks) X(gs_nstks) X(gs_gl) X(gs_regions) X(gs_nregions) X(gs_regions_cap) \
    X(gs_current_thread_id) X(g_regions) X(g_region_count) X(g_region_peak) \
    X(g_allocations) X(g_legacy_bytes) X(g_publication_top)

typedef struct {
#define LEASE_FIELD(name) __typeof__(name) ctx_##name;
    LEASE_CONTEXT(LEASE_FIELD)
#undef LEASE_FIELD
    GRegion *fixed;
} LeaseContext;

typedef struct {
    LeaseContext context;
    LeaseCheck check;
    int64_t base, call, target;
    GRef program, checker;
    uint64_t check_ns;
} LeaseTask;

static pthread_mutex_t lease_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t lease_request = PTHREAD_COND_INITIALIZER;
static pthread_cond_t lease_result = PTHREAD_COND_INITIALIZER;
static pthread_t lease_thread;
static GS_TLS int lease_active;
static int lease_started, lease_has_task, lease_done, lease_stop, lease_mode;
static LeaseTask lease_task;

static void lease_context_save(LeaseContext *context) {
#define LEASE_SAVE(name) context->ctx_##name = name;
    LEASE_CONTEXT(LEASE_SAVE)
#undef LEASE_SAVE
    context->fixed = &g_fixed_region;
}

static void lease_context_load(const LeaseContext *context) {
#define LEASE_LOAD(name) name = context->ctx_##name;
    LEASE_CONTEXT(LEASE_LOAD)
#undef LEASE_LOAD
}

static void *lease_run(void *unused) {
    (void)unused;
    lease_active = 1;
    gs_native_stack_init();
    g_stack_check_init();

    pthread_mutex_lock(&lease_lock);
    for (;;) {
        while (!lease_has_task && !lease_stop)
            pthread_cond_wait(&lease_request, &lease_lock);
        if (lease_stop) break;
        LeaseTask task = lease_task;
        lease_has_task = 0;
        pthread_mutex_unlock(&lease_lock);

        lease_context_load(&task.context);
        g_lease_fixed_pointer = task.context.fixed;
        uint64_t start = delta_ns();
        task.check(task.base, task.program, task.checker, task.target);
        task.check_ns = delta_ns() - start;
        if (g_activation_top || g_return_top || g_transfer_pending ||
            g_publication_top != task.context.ctx_g_publication_top)
            abort();
        lease_context_save(&task.context);
        g_lease_fixed_pointer = NULL;

        pthread_mutex_lock(&lease_lock);
        lease_task = task;
        lease_done = 1;
        pthread_cond_signal(&lease_result);
    }
    pthread_mutex_unlock(&lease_lock);
    gs_native_stack_free();
    return NULL;
}

static void lease_shutdown(void) {
    if (!lease_started) return;
    pthread_mutex_lock(&lease_lock);
    lease_stop = 1;
    pthread_cond_signal(&lease_request);
    pthread_mutex_unlock(&lease_lock);
    pthread_join(lease_thread, NULL);
}

static int64_t lease_begin_native(int64_t base, GRef p, GRef c, int64_t node, int64_t target,
                                  LeaseCheck check) {
    if (lease_active || delta_child) return 0;
    if (!lease_mode)
        lease_mode = getenv("GOOSE_DELTA_LEASE") ? 2 : 1;
    if (lease_mode == 1)
        return delta_begin_native(g_address(p), g_address(c), node, target);
    if (!delta_ready) {
        delta_init();
        delta_ready = 1;
    }
    if (delta_trace)
        return delta_begin_native(g_address(p), g_address(c), node, target);
    size_t selected = 0;
    while (selected < (size_t)delta_count && delta_targets[selected] != node) selected++;
    if (selected == (size_t)delta_count) return 0;
    if (gs_contain || g_transfer_pending || g_cpool_scratch_count) return 0;
    delta_targets[selected] = -1;
    uint64_t start = delta_ns();
    if (!lease_started) {
        if (pthread_create(&lease_thread, NULL, lease_run, NULL) != 0) return 0;
        lease_started = 1;
        if (atexit(lease_shutdown) != 0) abort();
    }

    LeaseTask task = {.check = check, .base = base, .call = node, .target = target,
                      .program = p, .checker = c};
    lease_context_save(&task.context);
    pthread_mutex_lock(&lease_lock);
    lease_task = task;
    lease_done = 0;
    lease_has_task = 1;
    pthread_cond_signal(&lease_request);
    while (!lease_done) pthread_cond_wait(&lease_result, &lease_lock);
    task = lease_task;
    pthread_mutex_unlock(&lease_lock);
    lease_context_load(&task.context);

    uint64_t total = delta_ns() - start;
    fprintf(stderr, "DELTA_APPLIED %" PRId64 " %" PRId64 " %" PRIu64 " 0 %" PRIu64
            " 0 0 0 0 0 0 0 0\n", task.call, task.target, total, task.check_ns);
    return -1;
}
