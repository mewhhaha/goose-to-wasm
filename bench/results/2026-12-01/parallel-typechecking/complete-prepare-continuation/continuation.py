#!/usr/bin/env python3
"""Publish complete and a cumulative prepare receipt from the same worker."""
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


needle = """static void stream_prepare(GRef p) {"""
replace(needle, """static void continue_setup(GRef p);

""" + needle)
needle = """        second_append_fd = memfd_create("goose-complete-appends", MFD_CLOEXEC);
        SPARSE_REQUIRE(second_append_fd >= 0 &&
                       ftruncate(second_append_fd, (off_t)append_file_size()) == 0);
    }
}"""
replace(needle, needle[:-1] + "    continue_setup(p);\n}")
needle = """static void start_complete_worker(int64_t base, GRef p, GRef c, LeaseCheck check) {"""
replace(needle, Path(__file__).with_name("continuation.c").read_text() + "\n" + needle)
needle = """    stream_next(WORKER);
    sibling_peer_consumer = sibling_peer;"""
replace(needle, """    stream_next(WORKER);
    if (continued_check) {
        continue_close(&continued_signal[0]);
        continue_close(&continued_owner_signal[0]);
        continue_close(&append_fd);
        append_table_count = 0;
    }
    sibling_peer_consumer = sibling_peer;""")
needle = """    finish_worker_owners(p, c);
    report_worker_access();
    _exit(0);
}"""
replace(needle, """    finish_worker_owners(p, c);
    report_worker_access();
    continue_worker(base, p, c, check);
    _exit(0);
}""")
start = source.index("static int64_t lookahead(")
head, source = source[:start], source[start:]
needle = """                         LeaseCheck check) {
    if (!look_state.ready) {"""
replace(needle, """                         LeaseCheck check) {
    if (continued_pid > 0 && node == CONTINUE_DEMAND && target == CONTINUE_TARGET)
        return continue_audit(base, p, c, check);
    if (!look_state.ready) {""")
needle = """        if (!ordered_prelude_mode && look_state.pid == 0) {
            delta_child = 1;"""
replace(needle, """        if (!ordered_prelude_mode && look_state.pid == 0) {
            if (continued_check) {
                for (size_t end = 0; end < 2; ++end) {
                    continue_close(&continued_signal[end]);
                    continue_close(&continued_owner_signal[end]);
                }
            }
            delta_child = 1;""")
needle = """        if (dual_snapshot) drop_worker_replicas();"""
replace(needle, needle + """
        if (continued_check) {
            continue_close(&continued_signal[1]);
            continue_close(&continued_owner_signal[1]);
        }""")
needle = """        int status;
        pid_t got;
        do { got = waitpid(look_state.pid, &status, 0); } while(got < 0 && errno == EINTR);
        if (got < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();
        look_state.pid = 0;"""
replace(needle, """        int status;
        pid_t got;
        if (continued_check && stream_stage == 1 && install_mode == 2) {
            continued_pid = look_state.pid;
        } else {
            do { got = waitpid(look_state.pid, &status, 0); } while(got < 0 && errno == EINTR);
            if (got < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();
        }
        look_state.pid = 0;""")
args.output.write_text(head + source)
