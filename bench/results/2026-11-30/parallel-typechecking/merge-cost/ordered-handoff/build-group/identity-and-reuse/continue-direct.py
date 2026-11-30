#!/usr/bin/env python3
"""Measure a second direct body from the verified first worker's private state."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
old = """    native_finish(p, c);
    native_owner_finish(p, c, WORKER);
    report_worker_access();
    _exit(0);
}"""
new = """    native_finish(p, c);
    native_owner_finish(p, c, WORKER);
    report_worker_access();
    const char *next_body = getenv("GOOSE_NATIVE_DIRECT_NEXT_BODY");
    if (next_body) {
        char *end;
        int64_t next = strtoll(next_body, &end, 10);
        SPARSE_REQUIRE(ordered_prelude_mode && append_fd < 0 && !sparse &&
                       next >= 0 && end != next_body && !*end &&
                       next < look_len(((DeltaProgram *)g_address(p))->f4));
        owner_stop();
        LookWork probe = {0};
        int64_t errors = owner_table(p, c, T_P_diagnostics).len;
        const g_t17 body = look_node((DeltaProgram *)g_address(p), next);
        SPARSE_REQUIRE((body.f1 & 384) == 0);
        look_check(base, p, c, next, check, &probe);
        look_print("DIRECT_NEXT", &probe);
        fprintf(stderr, "LIVE_DIRECT_NEXT %" PRId64 " %" PRIu64 " %" PRId64 "\\n",
                next, probe.ended - probe.began, owner_table(p, c, T_P_diagnostics).len - errors);
    }
    _exit(0);
}"""
assert source.count(old) == 1
args.output.write_text(source.replace(old, new))
