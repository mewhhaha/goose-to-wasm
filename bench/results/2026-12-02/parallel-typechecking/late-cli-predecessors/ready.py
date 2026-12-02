#!/usr/bin/env python3
"""Decline a late terminal prepare packet before touching ordered state."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


anchor = "static int64_t reject_checker_worker(bool packet_read) {"
replace("static void first_cli_finish(void);", "static void first_cli_finish(void);\nstatic void reap_late_prepare(void);")
replace("    first_cli_finish();\n    fflush(NULL);",
        "    first_cli_finish();\n    reap_late_prepare();\n    fflush(NULL);")
replace(anchor, r'''static pid_t late_prepare_pid;

static void reap_late_prepare(void) {
    if (!late_prepare_pid) return;
    int status;
    pid_t reported;
    do { reported = waitpid(late_prepare_pid, &status, 0); } while (reported < 0 && errno == EINTR);
    SPARSE_REQUIRE(reported == late_prepare_pid);
    fprintf(stderr, "LIVE_TERMINAL_PREPARE_REAP %d %d\n",
            WIFEXITED(status) ? WEXITSTATUS(status) : -1,
            WIFSIGNALED(status) ? WTERMSIG(status) : 0);
    late_prepare_pid = 0;
}

static bool terminal_prepare_ready(void) {
    struct pollfd waits[] = {{owned_fd[0], POLLIN, 0}, {native_signals[0], POLLIN, 0}};
    int ready;
    do { ready = poll(waits, 2, 0); } while (ready < 0 && errno == EINTR);
    return ready == 2 && (waits[0].revents & POLLIN) && (waits[1].revents & POLLIN);
}

''' + anchor)
replace("""    pair_packet_discard();
    int status;
    pid_t worker;
    do { worker = waitpid(look_state.pid, &status, 0); } while (worker < 0 && errno == EINTR);
    assert(worker == look_state.pid);
    collect_async_second();
    fprintf(stderr, "NATIVE_WORKER_REJECTED %d %d\\n",
            WIFEXITED(status) ? WEXITSTATUS(status) : -1,
            WIFSIGNALED(status) ? WTERMSIG(status) : 0);""", r'''    pair_packet_discard();
    if (look_state.pid != late_prepare_pid) {
        int status;
        pid_t worker;
        do { worker = waitpid(look_state.pid, &status, 0); } while (worker < 0 && errno == EINTR);
        assert(worker == look_state.pid);
        fprintf(stderr, "NATIVE_WORKER_REJECTED %d %d\n",
                WIFEXITED(status) ? WEXITSTATUS(status) : -1,
                WIFSIGNALED(status) ? WTERMSIG(status) : 0);
    }
    collect_async_second();''')
replace("""        if (!native_owner_demand(p, c))
            return reject_checker_worker(false);""", r'''        if (three_checkpoints && target == 1028544 && install_mode == 2 && native_shared && owned &&
            getenv("GOOSE_NATIVE_PREPARE_READY_ONLY") && !terminal_prepare_ready()) {
            // No ordered rows have been installed at this boundary. Cancel
            // the unconsumed packet and let the normal caller check prepare.
            uint64_t start = delta_ns();
            if (kill(look_state.pid, SIGKILL) < 0 && errno != ESRCH) abort();
            if (atexit(reap_late_prepare) == 0) late_prepare_pid = look_state.pid;
            close(owned_fd[0]);
            int64_t result = reject_checker_worker(false);
            checkpoint_span_enabled = false;
            fprintf(stderr, "LIVE_TERMINAL_PREPARE_FALLBACK %" PRIu64 "\n", delta_ns() - start);
            return result;
        }
        if (!native_owner_demand(p, c))
            return reject_checker_worker(false);''')
args.output.write_text(source)
