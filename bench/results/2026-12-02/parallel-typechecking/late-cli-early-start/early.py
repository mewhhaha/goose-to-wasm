#!/usr/bin/env python3
"""Start the CLI worker from the completed prepare state before encoding it."""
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


replace("static void cli_pair_continue(int64_t base, GRef p, GRef c, bool is_prepare);",
        "static void cli_pair_continue(int64_t base, GRef p, GRef c, bool is_prepare);\n"
        "static pid_t cli_pair_early(int64_t base, GRef p, GRef c, bool is_prepare);\n"
        "static void cli_pair_join(pid_t worker);")
replace(
    "        native_finish(p, c);\n"
    "        finish_worker_owners(p, c);\n"
    "        report_worker_access();\n"
    "        if (three_checkpoints && !continued_check)\n"
    "            cli_pair_continue(base, p, c, checking_prepare);",
    "        pid_t early_cli = three_checkpoints && !continued_check ?\n"
    "            cli_pair_early(base, p, c, checking_prepare) : 0;\n"
    "        native_finish(p, c);\n"
    "        finish_worker_owners(p, c);\n"
    "        report_worker_access();\n"
    "        if (early_cli > 0) cli_pair_join(early_cli);\n"
    "        else if (three_checkpoints && !continued_check)\n"
    "            cli_pair_continue(base, p, c, checking_prepare);",
)
anchor = "/* The observer starts from the same first-worker snapshot. Its private"
replace(anchor, r'''#include <sys/prctl.h>

static pid_t cli_pair_early(int64_t base, GRef p, GRef c, bool is_prepare) {
    if (!is_prepare || !cli_pair_selected(is_prepare) || install_mode != 2 || worker_access_probe ||
        !combined_first_getenv("GOOSE_CLI_EARLY_FORK")) return 0;
    uint64_t start = first_delta_ns();
    g_cpool_shutdown();
    pid_t packer = getpid();
    pid_t worker = fork();
    if (worker < 0) {
        fputs("LIVE_CLI_EARLY_FORK_FAILED\n", stderr);
        return 0;
    }
    if (worker) {
        fprintf(stderr, "LIVE_CLI_EARLY_FORK %" PRIu64 " %" PRIu64 "\n", start, first_delta_ns());
        return worker;
    }
    if (prctl(PR_SET_PDEATHSIG, SIGTERM, 0, 0, 0) != 0 || getppid() != packer) _exit(1);
    // This child can publish only the separate CLI result. The original
    // prepare worker retains its dirty-page history and all pack signals.
    if (native_signals[1] >= 0) close(native_signals[1]);
    if (owned_fd[1] >= 0) close(owned_fd[1]);
    cli_pair_continue(base, p, c, true);
    _exit(0);
}

static void cli_pair_join(pid_t worker) {
    int status;
    pid_t result;
    do { result = waitpid(worker, &status, 0); } while (result < 0 && errno == EINTR);
    if (result != worker || !WIFEXITED(status) || WEXITSTATUS(status))
        fputs("LIVE_CLI_EARLY_CHILD_FAILED\n", stderr);
}

''' + anchor)
args.output.write_text(source)
