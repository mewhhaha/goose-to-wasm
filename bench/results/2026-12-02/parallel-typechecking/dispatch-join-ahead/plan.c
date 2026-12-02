/* Prepare sorted choices and matches using sealed worker tapes only. */
#include <poll.h>

typedef struct {
    const OwnedTape *worker, *compile;
    ChoiceList open, complete, choices;
    OwnerPair *open_pairs, *complete_pairs, *compile_pairs;
    size_t open_count, complete_count, compile_count;
    int64_t base;
    uint64_t started, finished;
} DispatchChoicePlan;

static DispatchChoicePlan dispatch_choices;
static pthread_t dispatch_choices_thread;
static bool dispatch_choices_running;

static void *prepare_dispatch_choices(void *context) {
    DispatchChoicePlan *plan = context;
    plan->started = delta_ns();
    plan->choices = new_choices(plan->worker, plan->base);
    size_t bytes = ((size_t)plan->worker->count + 1) * sizeof(OwnerPair);
    plan->open_pairs = malloc(bytes);
    plan->complete_pairs = malloc(bytes);
    plan->compile_pairs = malloc(bytes);
    assert(plan->open_pairs && plan->complete_pairs && plan->compile_pairs);
    plan->open_count = match_choices(plan->open_pairs, plan->choices, plan->open);
    plan->complete_count = match_choices(plan->complete_pairs, plan->choices, plan->complete);
    ChoiceList earlier = new_choices(plan->compile, plan->base);
    plan->compile_count = match_choices(plan->compile_pairs, plan->choices, earlier);
    free(earlier.rows);
    plan->finished = delta_ns();
    return NULL;
}

static void begin_dispatch_choices(void) {
    if (!getenv("GOOSE_DISPATCH_EARLY_CHOICES") || !reuse_join_choices ||
        join_jobs <= 1 || !combined_compile_tape || profile_worker_overlap ||
        !accepted_open_choices.rows || !accepted_complete_choices.rows) return;
    assert(!dispatch_choices_running);
    struct pollfd read_end = {owned_fd[0], POLLIN, 0};
    int ready;
    do { ready = poll(&read_end, 1, 0); } while (ready < 0 && errno == EINTR);
    if (ready != 1 || !(read_end.revents & POLLIN)) {
        fputs("LIVE_DISPATCH_PLAN_LATE\n", stderr);
        return;
    }
    dispatch_choices = (DispatchChoicePlan){
        .worker = &owned->side[WORKER], .compile = combined_compile_tape,
        .open = accepted_open_choices, .complete = accepted_complete_choices,
        .base = owned->base[O_NODES],
    };
    dispatch_choices_running = pthread_create(&dispatch_choices_thread, NULL,
                                              prepare_dispatch_choices, &dispatch_choices) == 0;
}

static DispatchChoicePlan take_dispatch_choices(const OwnedTape *worker) {
    if (!dispatch_choices_running) return (DispatchChoicePlan){0};
    uint64_t start = delta_ns();
    assert(pthread_join(dispatch_choices_thread, NULL) == 0);
    dispatch_choices_running = false;
    DispatchChoicePlan plan = dispatch_choices;
    dispatch_choices = (DispatchChoicePlan){0};
    fprintf(stderr, "LIVE_DISPATCH_PLAN %" PRIu64 " %" PRIu64 " %" PRIu64
            " %zu %zu %zu\n", plan.finished - plan.started,
            delta_ns() - start, start >= plan.finished ? start - plan.finished : 0,
            plan.open_count, plan.complete_count, plan.compile_count);
    assert(plan.worker == worker);
    return plan;
}

static void discard_dispatch_choices(void) {
    if (!dispatch_choices_running) return;
    DispatchChoicePlan plan = take_dispatch_choices(dispatch_choices.worker);
    free(plan.choices.rows);
    free(plan.open_pairs);
    free(plan.complete_pairs);
    free(plan.compile_pairs);
}
