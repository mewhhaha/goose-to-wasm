"""Build the two workers' guarded image in the first child, off the ordered path."""
from pathlib import Path
import sys

source, destination = map(Path, sys.argv[1:])
code = source.read_text()


def replace(old, new):
    global code
    if code.count(old) != 1:
        raise ValueError(f'Expected unique compiler anchor: {old}')
    code = code.replace(old, new)


replace('static pid_t second_worker, prepare_worker;', '''#include <sched.h>
static pid_t second_worker, prepare_worker;
static pid_t *async_second_pid;
static bool async_owns_originals;

// Read after the launcher is reaped. The kernel writes the child's PID
// into shared memory before returning from clone in the launcher.
static void collect_async_second(void) {
    if (!async_second_pid) return;
    SPARSE_REQUIRE(second_worker == 0);
    second_worker = *async_second_pid;
    SPARSE_REQUIRE(munmap(async_second_pid, sizeof *async_second_pid) == 0);
    async_second_pid = NULL;
}''')
replace('''static void stream_reap(void) {
    reap_root_probe();
    reap_second_worker();''', '''static void stream_reap(void) {
    reap_root_probe();
    if (async_second_pid) {
        SPARSE_REQUIRE(look_state.pid > 0);
        pid_t got;
        do { got = waitpid(look_state.pid, NULL, 0); } while (got < 0 && errno == EINTR);
        SPARSE_REQUIRE(got == look_state.pid);
        look_state.pid = 0;
        collect_async_second();
    }
    reap_second_worker();''')
replace('''            else if (launch_mirror_fd >= 0 && h->image)
                mapped = mmap(h->address, h->bytes, PROT_READ | PROT_WRITE,
                              MAP_FIXED_NOREPLACE | MAP_PRIVATE,''', '''            else if (launch_mirror_fd >= 0 && h->image)
                mapped = mmap(h->address, h->bytes, PROT_READ | PROT_WRITE,
                              (async_owns_originals ? MAP_FIXED : MAP_FIXED_NOREPLACE) | MAP_PRIVATE,''')
replace('''                mmap(h->address, h->bytes, PROT_NONE,
                     MAP_FIXED_NOREPLACE | MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);''', '''                mmap(h->address, h->bytes, PROT_NONE,
                     (async_owns_originals ? MAP_FIXED : MAP_FIXED_NOREPLACE) |
                     MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);''')
replace('''        second_worker = fork();
        SPARSE_REQUIRE(second_worker >= 0);''', '''        if (async_owns_originals) {
#if defined(__linux__) && defined(__x86_64__)
            SPARSE_REQUIRE(async_second_pid && !three_checkpoints && !ordered_prelude_mode);
            // No sharing of threads, stacks or descriptors. CLONE_PARENT
            // makes both terminal checkers children of the coordinator.
            second_worker = (pid_t)syscall(SYS_clone, CLONE_PARENT | CLONE_PARENT_SETTID | SIGCHLD,
                                           0, async_second_pid, NULL, NULL);
            if (second_worker > 0) fprintf(stderr, "LIVE_ASYNC_SNAPSHOT_WORKER %d\\n", second_worker);
            if (second_worker == 0) async_owns_originals = false;
#else
            _exit(80);
#endif
        } else second_worker = fork();
        SPARSE_REQUIRE(second_worker >= 0);''')
replace('''    assert(worker == look_state.pid);
    fprintf(stderr, "NATIVE_WORKER_REJECTED''', '''    assert(worker == look_state.pid);
    collect_async_second();
    fprintf(stderr, "NATIVE_WORKER_REJECTED''')
replace('''        const char *dual_plan = getenv("GOOSE_NATIVE_DUAL_SNAPSHOT_PLAN");
        if (stream_plan) {''', '''        const char *dual_plan = getenv("GOOSE_NATIVE_DUAL_SNAPSHOT_PLAN");
        const bool async_image = getenv("GOOSE_EARLY_ASYNC_SNAPSHOT") != NULL;
        if (async_image) {
            SPARSE_REQUIRE(stream_plan && !dual_plan && !stream_snapshot_probe &&
                           independent_complete && !three_checkpoints && !isolated_root &&
                           !early_frontend && !arena_frozen && !dual_access_probe);
            async_second_pid = stream_mapping(sizeof *async_second_pid);
            look_state.pid = fork();
            SPARSE_REQUIRE(look_state.pid >= 0);
            async_owns_originals = look_state.pid == 0;
        }
        if (stream_plan && (!async_image || async_owns_originals)) {''')
replace('''        prefix_part("launch_setup");
        start_complete_worker(base, p, c, check);
        prefix_part("fork_prepare");''', '''        if (!async_owns_originals) prefix_part("launch_setup");
        if (!async_image || async_owns_originals) start_complete_worker(base, p, c, check);
        if (!async_owns_originals) prefix_part("fork_prepare");''')
replace('''        if (!ordered_prelude_mode) {
            look_state.pid = fork();''', '''        if (!ordered_prelude_mode && !async_image) {
            look_state.pid = fork();''')
replace('''                SPARSE_REQUIRE(got == look_state.pid && WIFEXITED(status) && WEXITSTATUS(status) == 0);
                look_state.pid = second_worker;''', '''                SPARSE_REQUIRE(got == look_state.pid && WIFEXITED(status) && WEXITSTATUS(status) == 0);
                collect_async_second();
                SPARSE_REQUIRE(second_worker > 0);
                look_state.pid = second_worker;''')
destination.write_text(code)
