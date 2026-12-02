#!/usr/bin/env python3
"""Let a worker continue on private pages after its accepted first packet."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


replace(
    "static GS_NORETURN void gs_end(int code) {\n    if (!gs_end_first()) gs_park();",
    "static void first_cli_finish(void);\n"
    "static GS_NORETURN void gs_end(int code) {\n"
    "    if (!gs_end_first()) gs_park();\n    first_cli_finish();",
)
replace(
    "static void first_cli_after_publish(int64_t base, GRef p, GRef c) {",
    """static pid_t first_cli_pending;

static bool first_cli_defer(pid_t worker) {
    if (!first_compile_predecessor || first_install_mode != 2 || first_cli_option() != CLI_AFTER ||
        !combined_first_getenv("GOOSE_CLI_DEFER_REAP")) return false;
    SPARSE_REQUIRE(worker > 0 && !first_cli_pending);
    first_cli_pending = worker;
    fprintf(stderr, "LIVE_CLI_DEFERRED %" PRIu64 "\\n", first_delta_ns());
    return true;
}

static void first_cli_finish(void) {
    if (!first_cli_pending) return;
    const uint64_t start = first_delta_ns();
    int status;
    pid_t got;
    do { got = waitpid(first_cli_pending, &status, WNOHANG); } while (got < 0 && errno == EINTR);
    if (got == 0) {
        int sent = kill(first_cli_pending, SIGTERM);
        SPARSE_REQUIRE(sent == 0 || errno == ESRCH);
        do { got = waitpid(first_cli_pending, &status, 0); } while (got < 0 && errno == EINTR);
    }
    SPARSE_REQUIRE(got == first_cli_pending);
    first_cli_pending = 0;
    fprintf(stderr, "LIVE_CLI_REAP %d %d %" PRIu64 "\\n",
            WIFEXITED(status) ? WEXITSTATUS(status) : -1,
            WIFSIGNALED(status) ? WTERMSIG(status) : 0, first_delta_ns() - start);
}

static void first_cli_after_publish(int64_t base, GRef p, GRef c) {""",
)
replace(
    """            first_continued_pid = first_look_state.pid;
        } else {
            do { got = waitpid(first_look_state.pid, &status, 0); } while(got < 0 && errno == EINTR);""",
    """            first_continued_pid = first_look_state.pid;
        } else if (!first_cli_defer(first_look_state.pid)) {
            do { got = waitpid(first_look_state.pid, &status, 0); } while(got < 0 && errno == EINTR);""",
)
args.output.write_text(source)
