/* One logical checker on two native stacks. The lock protects transfer of
   exclusive ownership, including the region registry and active frames. */
enum ResumeState { RUN_BODY, RUN_CALL, BODY_DONE };

typedef struct {
    LeaseContext lease;
    GActivation *activation;
    GReturnFrame *return_target;
} ResumeContext;

typedef struct {
    int64_t base, node, expected, result;
    GRef p, c;
} ResumeCall;

typedef struct {
    pthread_mutex_t lock;
    pthread_cond_t changed;
    enum ResumeState state;
    ResumeCall request;
    ResumeContext context;
    GRef p, c;
    int64_t base, function;
    int64_t selected[8];
    size_t selected_count, calls;
    uint64_t body_ns, ordered_ns, handoff_ns, elapsed_ns;
} ResumeBody;

static GS_TLS ResumeBody *resume_worker;
static bool resume_running, resume_trace_calls;

static int64_t resume_spec_count(GRef p, GRef c) {
    return owner_table(p, c, T_C_specializations).len;
}

static bool resume_trace_call(GRef c) {
    return resume_trace_calls &&
           ((const DeltaChecker *)g_address(c))->C_function_node == 632173;
}

static void resume_trace_return(GRef p, GRef c, int64_t node, int64_t old_specs,
                                uint64_t began) {
    const uint64_t duration = delta_ns() - began;
    const g_t17 syntax = look_node((DeltaProgram *)g_address(p), node);
    fprintf(stderr, "LIVE_ENGINE_PROFILE %" PRId64 " %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRIu64 "\n",
            node, (int64_t)syntax.f3, old_specs, resume_spec_count(p, c), duration);
}

static void resume_dump_specs(const char *path, GRef p, GRef c) {
    if (!path) return;
    FILE *file = fopen(path, "wb");
    SPARSE_REQUIRE(file);
    const int tables[] = {T_C_specializations, T_C_bindings, T_C_specialization_rows};
    for (size_t i = 0; i < sizeof tables / sizeof *tables; ++i) {
        const OwnerRows rows = owner_table(p, c, tables[i]);
        const int64_t header[] = {tables[i], rows.len, rows.width};
        SPARSE_REQUIRE(fwrite(header, sizeof header, 1, file) == 1);
        if (rows.len && rows.width)
            SPARSE_REQUIRE(fwrite(rows.data, (size_t)rows.width, (size_t)rows.len, file)
                           == (size_t)rows.len);
    }
    SPARSE_REQUIRE(fclose(file) == 0);
}

static void resume_save(ResumeContext *context) {
    lease_context_save(&context->lease);
    context->activation = g_activation_top;
    context->return_target = g_return_top;
}

static void resume_load(const ResumeContext *context) {
    lease_context_load(&context->lease);
    g_activation_top = context->activation;
    g_return_top = context->return_target;
}

static bool resume_ordered_call(int64_t base, GRef p, GRef c, int64_t node,
                                int64_t expected, int64_t *result) {
    ResumeBody *body = resume_worker;
    if (!body || !body->selected_count) return false;
    size_t i = 0;
    while (i < body->selected_count && body->selected[i] != node) ++i;
    if (i == body->selected_count) return false;
    if (p != body->p || c != body->c ||
        ((const DeltaChecker *)g_address(c))->C_function_node != body->function)
        return false;

    uint64_t began = delta_ns();
    SPARSE_REQUIRE(pthread_mutex_lock(&body->lock) == 0);
    SPARSE_REQUIRE(body->state == RUN_BODY && !g_return_top && !g_transfer_pending);
    resume_save(&body->context);
    body->request = (ResumeCall){.base = base, .node = node, .expected = expected, .p = p, .c = c};
    body->state = RUN_CALL;
    SPARSE_REQUIRE(pthread_cond_signal(&body->changed) == 0);
    while (body->state == RUN_CALL)
        SPARSE_REQUIRE(pthread_cond_wait(&body->changed, &body->lock) == 0);
    SPARSE_REQUIRE(body->state == RUN_BODY);
    resume_load(&body->context);
    *result = body->request.result;
    SPARSE_REQUIRE(pthread_mutex_unlock(&body->lock) == 0);
    body->handoff_ns += delta_ns() - began;
    return true;
}

static void *resume_run_body(void *argument) {
    ResumeBody *body = argument;
    gs_native_stack_init();
    g_stack_check_init();
    lease_active = 1;
    resume_worker = body;
    resume_load(&body->context);
    g_lease_fixed_pointer = body->context.lease.fixed;
    GActivation *entry_activation = g_activation_top;
    GPublication *entry_publication = g_publication_top;
    uint64_t began = delta_ns();
    g_fn145270(body->base, body->p, body->c, body->function);
    body->body_ns = delta_ns() - began - body->handoff_ns;
    SPARSE_REQUIRE(g_activation_top == entry_activation &&
                   g_publication_top == entry_publication && !g_return_top && !g_transfer_pending);
    SPARSE_REQUIRE(pthread_mutex_lock(&body->lock) == 0);
    resume_save(&body->context);
    body->state = BODY_DONE;
    SPARSE_REQUIRE(pthread_cond_signal(&body->changed) == 0);
    SPARSE_REQUIRE(pthread_mutex_unlock(&body->lock) == 0);
    g_lease_fixed_pointer = NULL;
    gs_native_stack_free();
    return NULL;
}

static bool resume_engine(int64_t base, GRef p, GRef c, int64_t fn) {
    if (resume_running || lease_active || delta_child || owned_side >= 0 ||
        gs_contain || g_return_top || g_transfer_pending || g_cpool_scratch_count)
        return false;
    const char *mode = getenv("GOOSE_RESUME_CHECK_ENGINE");
    const char *dump = getenv("GOOSE_RESUME_SPEC_DUMP");
    const bool profiling = getenv("GOOSE_RESUME_PROFILE_CALLS") != NULL;
    if ((!mode && !dump && !profiling) ||
        (look_node((DeltaProgram *)g_address(p), fn).f1 & 256)) return false;
    if (!mode) {
        resume_running = true;
        resume_trace_calls = profiling;
        g_fn145270(base, p, c, fn);
        resume_trace_calls = false;
        resume_dump_specs(dump, p, c);
        resume_running = false;
        return true;
    }
    const bool call_mode = !strcmp(mode, "calls");
    SPARSE_REQUIRE(call_mode || !strcmp(mode, "whole"));
    ResumeBody body = {
        .lock = PTHREAD_MUTEX_INITIALIZER, .changed = PTHREAD_COND_INITIALIZER,
        .state = RUN_BODY, .p = p, .c = c, .base = base, .function = fn
    };
    if (call_mode) {
        const char *selected = getenv("GOOSE_RESUME_CALLS");
        if (!selected) selected = "632209,1077398,633966,1080482";
        do {
            char *end;
            SPARSE_REQUIRE(body.selected_count < sizeof body.selected / sizeof *body.selected);
            long long node = strtoll(selected, &end, 10);
            SPARSE_REQUIRE(end != selected && node >= 0 && (*end == 0 || *end == ','));
            body.selected[body.selected_count++] = node;
            if (!*end) break;
            selected = end + 1;
        } while (true);
    }
    GActivation *entry_activation = g_activation_top;
    GPublication *entry_publication = g_publication_top;
    resume_save(&body.context);
    resume_running = true;
    pthread_t thread;
    uint64_t began = delta_ns();
    if (pthread_create(&thread, NULL, resume_run_body, &body) != 0) {
        resume_running = false;
        pthread_cond_destroy(&body.changed);
        pthread_mutex_destroy(&body.lock);
        return false;
    }

    SPARSE_REQUIRE(pthread_mutex_lock(&body.lock) == 0);
    while (body.state != BODY_DONE) {
        if (body.state == RUN_BODY) {
            SPARSE_REQUIRE(pthread_cond_wait(&body.changed, &body.lock) == 0);
            continue;
        }
        SPARSE_REQUIRE(body.state == RUN_CALL);
        ResumeCall request = body.request;
        resume_load(&body.context);
        size_t ordinal = body.calls++;
        int64_t before_specs = dump ? resume_spec_count(p, c) : -1;
        uint64_t ordered_start = delta_ns();
        lease_active = 1;
        body.request.result = g_fn107284(request.base, request.p, request.c,
                                        request.node, request.expected);
        lease_active = 0;
        uint64_t duration = delta_ns() - ordered_start;
        body.ordered_ns += duration;
        fprintf(stderr, "LIVE_ENGINE_CALL %zu %" PRId64 " %" PRId64 " %" PRIu64
                        " %" PRId64 " %" PRId64 "\n",
                ordinal, request.node, body.request.result, duration,
                before_specs, dump ? resume_spec_count(p, c) : -1);
        resume_save(&body.context);
        body.state = RUN_BODY;
        SPARSE_REQUIRE(pthread_cond_signal(&body.changed) == 0);
    }
    resume_load(&body.context);
    SPARSE_REQUIRE(pthread_mutex_unlock(&body.lock) == 0);
    SPARSE_REQUIRE(pthread_join(thread, NULL) == 0);
    SPARSE_REQUIRE(pthread_cond_destroy(&body.changed) == 0);
    SPARSE_REQUIRE(pthread_mutex_destroy(&body.lock) == 0);
    body.elapsed_ns = delta_ns() - began;
    SPARSE_REQUIRE(g_activation_top == entry_activation &&
                   g_publication_top == entry_publication && !g_return_top);
    fprintf(stderr, "LIVE_ENGINE_RESUMED %zu %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
            body.calls, body.body_ns, body.ordered_ns, body.handoff_ns, body.elapsed_ns);
    resume_dump_specs(dump, p, c);
    resume_running = false;
    return true;
}
