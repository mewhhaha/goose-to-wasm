#!/usr/bin/env python3
"""Give the worker time to detach each still-shared window before the first parent write."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace(
    """static bool inherit_sparse, hybrid_sparse, hybrid_worker;
static int64_t hybrid_jobs;""",
    """static bool inherit_sparse, hybrid_sparse, hybrid_worker;
static int64_t hybrid_jobs;

#include <linux/futex.h>
#include <sys/syscall.h>

typedef struct {
    uintptr_t begin;
    size_t bytes;
    volatile sig_atomic_t armed;
} WindowGate;

static WindowGate window_gates[sizeof inherited_holes / sizeof *inherited_holes];
static uint32_t *window_ready;
static size_t window_gate_count;
static struct sigaction window_previous_sigsegv;
static bool window_handler_installed;
static uint64_t window_gate_deadline, window_gate_wait_ns;
static unsigned window_gate_faults, window_gate_expired, window_gate_protected;

static size_t window_ready_bytes(void) {
    return sizeof window_gates / sizeof *window_gates * sizeof *window_ready;
}

static void close_window_gates(void) {
    if (window_handler_installed) {
        for (size_t i = 0; i < window_gate_count; ++i) {
            WindowGate *g = &window_gates[i];
            if (g->armed)
                SPARSE_REQUIRE(mprotect((void *)g->begin, g->bytes, PROT_READ | PROT_WRITE) == 0);
        }
        SPARSE_REQUIRE(sigaction(SIGSEGV, &window_previous_sigsegv, NULL) == 0);
        window_handler_installed = false;
        fprintf(stderr, "LIVE_WINDOW_GATE_STOP %u %u %" PRIu64 "\\n",
                window_gate_faults, window_gate_expired, window_gate_wait_ns);
    }
    if (window_ready) {
        SPARSE_REQUIRE(munmap(window_ready, window_ready_bytes()) == 0);
        window_ready = NULL;
    }
    window_gate_count = 0;
}

static void window_gate_fault(int sig, siginfo_t *info, void *context) {
    uintptr_t address = (uintptr_t)info->si_addr;
    if (info->si_code == SEGV_ACCERR) {
        for (size_t i = 0; i < window_gate_count; ++i) {
            WindowGate *g = &window_gates[i];
            if (!g->armed || address < g->begin || address - g->begin >= g->bytes) continue;
            int saved_errno = errno;
            uint64_t began = delta_ns();
            while (!__atomic_load_n(&window_ready[i], __ATOMIC_ACQUIRE)) {
                uint64_t now = delta_ns();
                if (now >= window_gate_deadline) {
                    ++window_gate_expired;
                    break;
                }
                uint64_t remaining = window_gate_deadline - now;
                struct timespec wait = {
                    .tv_sec = (time_t)(remaining / UINT64_C(1000000000)),
                    .tv_nsec = (long)(remaining % UINT64_C(1000000000)),
                };
                if (syscall(SYS_futex, &window_ready[i], FUTEX_WAIT, 0, &wait, NULL, 0) < 0 &&
                    errno != EINTR && errno != EAGAIN && errno != ETIMEDOUT)
                    break;
            }
            window_gate_wait_ns += delta_ns() - began;
            ++window_gate_faults;
            if (mprotect((void *)g->begin, g->bytes, PROT_READ | PROT_WRITE) != 0) _exit(98);
            g->armed = false;
            errno = saved_errno;
            return;
        }
    }
    window_previous_sigsegv.sa_sigaction(sig, info, context);
}

static void prepare_window_gates(void) {
    const char *wait_ms = getenv("GOOSE_NATIVE_WINDOW_WAIT_MS");
    if (!hybrid_worker || !wait_ms) return;
    if (sigaction(SIGSEGV, NULL, &window_previous_sigsegv) != 0 ||
        !(window_previous_sigsegv.sa_flags & SA_SIGINFO) ||
        window_previous_sigsegv.sa_handler == SIG_DFL || window_previous_sigsegv.sa_handler == SIG_IGN)
        return;

    char *end;
    unsigned long wait = strtoul(wait_ms, &end, 10);
    if (end == wait_ms || *end || wait > 20) return;
    uint32_t *ready = mmap(NULL, window_ready_bytes(), PROT_READ | PROT_WRITE,
                           MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (ready == MAP_FAILED) return;
    window_ready = ready;
    window_gate_count = inherited_hole_count;
    window_gate_deadline = wait * UINT64_C(1000000);
}

static void arm_window_gates(void) {
    if (!window_ready) return;
    uint64_t start = delta_ns();
    window_gate_deadline += start;
    struct sigaction handler = window_previous_sigsegv;
    handler.sa_sigaction = window_gate_fault;
    if (sigaction(SIGSEGV, &handler, NULL) != 0) { close_window_gates(); return; }
    window_handler_installed = true;
    if (atexit(close_window_gates) != 0) { close_window_gates(); return; }
    for (size_t i = 0; i < window_gate_count; ++i) {
        const InheritedHole *h = &inherited_holes[i];
        if (!h->populated || __atomic_load_n(&window_ready[i], __ATOMIC_ACQUIRE)) continue;
        if (mprotect(h->address, h->bytes, PROT_READ) != 0) continue;
        window_gates[i] = (WindowGate){(uintptr_t)h->address, h->bytes, true};
        ++window_gate_protected;
    }
    fprintf(stderr, "LIVE_WINDOW_GATE_START %u %" PRIu64 "\\n",
            window_gate_protected, delta_ns() - start);
}

static void publish_window(size_t index) {
    if (!window_ready) return;
    __atomic_store_n(&window_ready[index], 1, __ATOMIC_RELEASE);
    syscall(SYS_futex, &window_ready[index], FUTEX_WAKE, 1, NULL, NULL, 0);
}""",
)
replace(
    """            h->installed = true;
        }
    }
}

static void copy_hybrid_windows""",
    """            h->installed = true;
            publish_window(index);
        }
    }
}

static void copy_hybrid_windows""",
)
replace(
    """        second_worker = fork();
        SPARSE_REQUIRE(second_worker >= 0);
        if (second_worker != 0) {
            if (sparse) drop_worker_replicas();""",
    """        if (sparse) prepare_window_gates();
        second_worker = fork();
        SPARSE_REQUIRE(second_worker >= 0);
        if (second_worker != 0) {
            arm_window_gates();
            if (sparse) drop_worker_replicas();""",
)
replace(
    """    if (node == look_state.demand && look_state.pid > 0) {
        if (prelude_only) coordinator_finish_pages();""",
    """    if (node == look_state.demand && look_state.pid > 0) {
        close_window_gates();
        if (prelude_only) coordinator_finish_pages();""",
)
args.output.write_text(source)
