#!/usr/bin/env python3
"""Extend the receipt-to-exit separation to the later Blot2 checkers."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("helper", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


replace(
    "enum { CLI_OFF, CLI_TRACE, CLI_EARLY, CLI_AFTER, CLI_TARGET = 898613 };",
    "enum { CLI_OFF, CLI_TRACE, CLI_EARLY, CLI_AFTER, CLI_COMPLETE, CLI_PREPARE, CLI_TARGET = 898613 };",
)
replace(
    '    if (request && !strcmp(request, "after")) mode = CLI_AFTER;',
    '''    if (request && !strcmp(request, "after")) mode = CLI_AFTER;
    if (request && !strcmp(request, "complete")) mode = CLI_COMPLETE;
    if (request && !strcmp(request, "prepare")) mode = CLI_PREPARE;''',
)
replace("static void accept_complete(GRef p, GRef c) {",
        "static bool cli_pair_defer(pid_t worker, bool is_prepare);\n"
        "static void accept_complete(GRef p, GRef c) {")
replace(
    """    do { got = waitpid(look_state.pid, &status, 0); } while (got < 0 && errno == EINTR);
    SPARSE_REQUIRE(got == look_state.pid && WIFEXITED(status) && WEXITSTATUS(status) == 0);
    look_state.pid = prepare_worker;""",
    """    if (!cli_pair_defer(look_state.pid, false)) {
        do { got = waitpid(look_state.pid, &status, 0); } while (got < 0 && errno == EINTR);
        SPARSE_REQUIRE(got == look_state.pid && WIFEXITED(status) && WEXITSTATUS(status) == 0);
    }
    look_state.pid = prepare_worker;""",
)
replace(
    """static void start_complete_worker(int64_t base, GRef p, GRef c, LeaseCheck check) {""",
    """static void cli_pair_continue(int64_t base, GRef p, GRef c, bool is_prepare);
static void start_complete_worker(int64_t base, GRef p, GRef c, LeaseCheck check) {""",
)
replace(
    """        native_finish(p, c);
        finish_worker_owners(p, c);
        report_worker_access();
    }
    continue_worker(base, p, c, check);""",
    """        native_finish(p, c);
        finish_worker_owners(p, c);
        report_worker_access();
        if (three_checkpoints && !continued_check)
            cli_pair_continue(base, p, c, checking_prepare);
    }
    continue_worker(base, p, c, check);""",
)
replace(
    """            continued_pid = look_state.pid;
        } else {
            do { got = waitpid(look_state.pid, &status, 0); } while(got < 0 && errno == EINTR);""",
    """            continued_pid = look_state.pid;
        } else if (!(three_checkpoints && target == 1028544 && cli_pair_defer(look_state.pid, true))) {
            do { got = waitpid(look_state.pid, &status, 0); } while(got < 0 && errno == EINTR);""",
)
replace("/* The observer starts from the same first-worker snapshot.",
        args.helper.read_text() + "\n/* The observer starts from the same first-worker snapshot.")
args.output.write_text(source)
