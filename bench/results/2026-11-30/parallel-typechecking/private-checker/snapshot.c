/* Appended to the generated native C for this Linux-only measurement. */
#include <errno.h>
#include <inttypes.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

enum { SNAPSHOT_WORKERS = 32, SNAPSHOT_PLAN = 16384, SNAPSHOT_BODIES = 32768 };
enum { SNAPSHOT_OFFER = 1, SNAPSHOT_DONE = 2 };

struct snapshot_message {
    int64_t kind, slot, node, signature, result;
};

struct snapshot_root {
    int64_t node, ns, nodes, symbols, types, scopes, specs, diagnostics;
};

struct snapshot_body { int64_t id, origin; };

static int64_t snapshot_plan[SNAPSHOT_PLAN];
static struct snapshot_root snapshot_roots[SNAPSHOT_PLAN];
static struct snapshot_body snapshot_bodies[SNAPSHOT_BODIES];
static int64_t snapshot_plan_count, snapshot_root_count, snapshot_body_count;
static pid_t snapshot_pids[SNAPSHOT_WORKERS];
static int snapshot_notices[2], snapshot_replies[SNAPSHOT_WORKERS][2];
static int snapshot_slots, snapshot_live, snapshot_child = -1;
static int snapshot_attempts, snapshot_accepted, snapshot_closed;
static int64_t snapshot_cpu_begin, snapshot_child_begin, snapshot_begin, snapshot_offer_ns;
static struct snapshot_message snapshot_current;

static int64_t snapshot_clock(clockid_t timer) {
    struct timespec t;
    if (clock_gettime(timer, &t) != 0) return 0;
    return (int64_t)t.tv_sec * INT64_C(1000000000) + t.tv_nsec;
}

static int snapshot_io(int fd, void *buffer, size_t size, int sending) {
    char *p = buffer;
    while (size != 0) {
        ssize_t n = sending ? write(fd, p, size) : read(fd, p, size);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return 0;
        p += n;
        size -= (size_t)n;
    }
    return 1;
}

int64_t gt_snapshot_setup(int64_t jobs) {
    const char *path = getenv("GOOSE_COW_CHECK_PLAN");
    FILE *plan = path == NULL ? NULL : fopen(path, "r");
    if (plan == NULL) return -1;
    while (snapshot_plan_count < SNAPSHOT_PLAN &&
           fscanf(plan, "%" SCNd64, &snapshot_plan[snapshot_plan_count]) == 1) {
        ++snapshot_plan_count;
    }
    fclose(plan);
    if (snapshot_plan_count == 0 || jobs < 1) return -1;
    snapshot_begin = snapshot_clock(CLOCK_MONOTONIC);
    /* Complete and join parser workers before taking snapshots. */
    g_cpool_shutdown();
    snapshot_slots = (int)(jobs > SNAPSHOT_WORKERS ? SNAPSHOT_WORKERS : jobs);
    if (snapshot_slots > snapshot_plan_count) snapshot_slots = (int)snapshot_plan_count;
    if (pipe(snapshot_notices) != 0) {
        perror("checker snapshot notices");
        return -1;
    }
    for (int i = 0; i < snapshot_slots; ++i) {
        if (pipe(snapshot_replies[i]) != 0) {
            perror("checker snapshot replies");
            for (int j = 0; j < i; ++j) {
                close(snapshot_replies[j][0]);
                close(snapshot_replies[j][1]);
            }
            close(snapshot_notices[0]);
            close(snapshot_notices[1]);
            return -1;
        }
    }
    return snapshot_slots;
}

int64_t gt_snapshot_spawn(int64_t slot) {
    pid_t child = fork();
    if (child < 0) {
        perror("checker snapshot fork");
        return -1;
    }
    if (child == 0) {
        snapshot_child = (int)slot;
        close(snapshot_notices[0]);
        for (int i = 0; i < snapshot_slots; ++i) {
            close(snapshot_replies[i][1]);
            if (i != slot) close(snapshot_replies[i][0]);
        }
        snapshot_cpu_begin = snapshot_clock(CLOCK_PROCESS_CPUTIME_ID);
        snapshot_child_begin = snapshot_clock(CLOCK_MONOTONIC);
    } else {
        snapshot_pids[slot] = child;
        ++snapshot_live;
    }
    return child;
}

int64_t gt_snapshot_count(void) { return snapshot_plan_count; }
int64_t gt_snapshot_plan(int64_t index) { return snapshot_plan[index]; }
int64_t gt_snapshot_assignment(int64_t index, int64_t slots) { return index % slots; }

void gt_snapshot_offer(int64_t node, int64_t signature, int64_t result) {
    if (snapshot_child < 0 || snapshot_accepted || snapshot_attempts >= 4) return;
    struct snapshot_message message = { SNAPSHOT_OFFER, snapshot_child, node, signature, result };
    int64_t reply = 0;
    ++snapshot_attempts;
    int64_t started = snapshot_clock(CLOCK_MONOTONIC);
    if (snapshot_io(snapshot_notices[1], &message, sizeof message, 1) &&
        snapshot_io(snapshot_replies[snapshot_child][0], &reply, sizeof reply, 0) && reply == 1) {
        snapshot_accepted = 1;
    }
    snapshot_offer_ns += snapshot_clock(CLOCK_MONOTONIC) - started;
}

void gt_snapshot_result(int64_t node, int64_t ns, int64_t nodes, int64_t symbols, int64_t types,
                        int64_t scopes, int64_t specs, int64_t diagnostics) {
    if (snapshot_root_count < SNAPSHOT_PLAN) {
        snapshot_roots[snapshot_root_count++] =
            (struct snapshot_root){ node, ns, nodes, symbols, types, scopes, specs, diagnostics };
    }
}

void gt_snapshot_body(int64_t id, int64_t origin) {
    if (snapshot_body_count < SNAPSHOT_BODIES) {
        snapshot_bodies[snapshot_body_count++] = (struct snapshot_body){ id, origin };
    }
}

void gt_snapshot_state(int64_t nodes, int64_t symbols, int64_t types, int64_t scopes,
                       int64_t specs, int64_t diagnostics) {
    fprintf(stderr, "SNAPSHOT_BASE %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
            nodes, symbols, types, scopes, specs, diagnostics);
}

static int64_t deferred_calls;

void gt_snapshot_finish(int64_t checked) {
    int64_t cpu = snapshot_clock(CLOCK_PROCESS_CPUTIME_ID) - snapshot_cpu_begin;
    int64_t wall = snapshot_clock(CLOCK_MONOTONIC) - snapshot_child_begin;
    dprintf(STDERR_FILENO, "SNAPSHOT_WORKER %d %" PRId64 " %" PRId64 " %" PRId64
            " %d %d %" PRId64 " %" PRId64 "\n", snapshot_child, checked, cpu, wall,
            snapshot_attempts, snapshot_accepted, snapshot_offer_ns, snapshot_body_count);
    dprintf(STDERR_FILENO, "SNAPSHOT_DEFERRED %d %" PRId64 "\n", snapshot_child, deferred_calls);
    for (int64_t i = 0; i < snapshot_root_count; ++i) {
        struct snapshot_root r = snapshot_roots[i];
        dprintf(STDERR_FILENO, "SNAPSHOT_ROOT %d %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
                " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n", snapshot_child,
                r.node, r.ns, r.nodes, r.symbols, r.types, r.scopes, r.specs, r.diagnostics);
    }
    for (int64_t i = 0; i < snapshot_body_count; ++i) {
        struct snapshot_body r = snapshot_bodies[i];
        dprintf(STDERR_FILENO, "SNAPSHOT_BODY %d %" PRId64 " %" PRId64 "\n", snapshot_child, r.id, r.origin);
    }
    struct snapshot_message message = { SNAPSHOT_DONE, snapshot_child, 0, 0, 0 };
    snapshot_io(snapshot_notices[1], &message, sizeof message, 1);
    _exit(0);
}

int64_t gt_snapshot_next(void) {
    if (!snapshot_closed) {
        close(snapshot_notices[1]);
        for (int i = 0; i < snapshot_slots; ++i) close(snapshot_replies[i][0]);
        snapshot_closed = 1;
    }
    while (snapshot_live > 0 && snapshot_io(snapshot_notices[0], &snapshot_current, sizeof snapshot_current, 0)) {
        if (snapshot_current.kind == SNAPSHOT_OFFER) return snapshot_current.slot;
        if (snapshot_current.kind == SNAPSHOT_DONE) --snapshot_live;
    }
    return -1;
}

int64_t gt_snapshot_get(int64_t field) {
    if (field == 0) return snapshot_current.node;
    if (field == 1) return snapshot_current.signature;
    return snapshot_current.result;
}

void gt_snapshot_answer(int64_t slot, int64_t status) {
    if (slot < 0 || slot >= snapshot_slots) return;
    snapshot_io(snapshot_replies[slot][1], &status, sizeof status, 1);
    fprintf(stderr, "SNAPSHOT_OFFER %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
            slot, snapshot_current.node, snapshot_current.signature, snapshot_current.result, status);
}

void gt_snapshot_join(void) {
    int failures = 0;
    for (int i = 0; i < snapshot_slots; ++i) {
        close(snapshot_replies[i][1]);
        if (snapshot_pids[i] <= 0) { ++failures; continue; }
        int status = 0;
        pid_t pid;
        do { pid = waitpid(snapshot_pids[i], &status, 0); } while (pid < 0 && errno == EINTR);
        if (pid < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0) ++failures;
    }
    close(snapshot_notices[0]);
    fprintf(stderr, "SNAPSHOT_JOIN %d %d %" PRId64 "\n",
            snapshot_slots, failures, snapshot_clock(CLOCK_MONOTONIC) - snapshot_begin);
}
