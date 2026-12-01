#!/usr/bin/env python3
"""Seal complete in an encoder process while its checker resumes prepare."""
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


replace("    uint64_t complete_pack_end;", "    uint64_t complete_return;")
replace("    continued_check->complete_pack_end = native_shared->pack_end;\n", "")
replace("continued_packet->work_start - continued_check->complete_pack_end,",
        "continued_packet->work_start - continued_check->complete_return,")
needle = """    look_check(base, p, c, stream_target, check, look_state.result);
    native_finish(p, c);
    finish_worker_owners(p, c);
    report_worker_access();
    continue_worker(base, p, c, check);
    _exit(0);
}"""
replace(needle, """    look_check(base, p, c, stream_target, check, look_state.result);
    if (continued_check) continued_check->complete_return = delta_ns();
    pid_t encoder = -1;
    if (continued_check && getenv("GOOSE_NATIVE_CONTINUE_OVERLAP")) {
        SPARSE_REQUIRE(continue_incremental && !append_table_count && !worker_access_probe);
        g_cpool_shutdown();
        encoder = fork();
        if (encoder == 0) {
            continue_close(&continued_signal[1]);
            continue_close(&continued_owner_signal[1]);
            native_finish(p, c);
            finish_worker_owners(p, c);
            _exit(0);
        }
    }
    if (encoder > 0) {
        continue_close(&native_signals[1]);
        continue_close(&owned_fd[1]);
        fputs("LIVE_CONTINUE_ENCODER\\n", stderr);
    } else {
        native_finish(p, c);
        finish_worker_owners(p, c);
        report_worker_access();
    }
    continue_worker(base, p, c, check);
    if (encoder > 0) {
        int status;
        pid_t got;
        do { got = waitpid(encoder, &status, 0); } while (got < 0 && errno == EINTR);
        SPARSE_REQUIRE(got == encoder && WIFEXITED(status) && !WEXITSTATUS(status));
    }
    _exit(0);
}""")
args.output.write_text(source)
