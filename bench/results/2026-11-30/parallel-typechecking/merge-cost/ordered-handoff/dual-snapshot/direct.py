#!/usr/bin/env python3
"""Check the first dual checkpoint directly instead of replaying its caller."""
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
    """        *stream_ordered_group = (OwnedEvent){.category = -1, .function = checkpoint_stop,""",
    """        *stream_ordered_group = (OwnedEvent){.category = -1, .function = look_state.callee,""",
)
replace(
    """        stream_prepare(p);
        worker_pages_enabled = !early_frontend && ordered_prelude_mode &&""",
    """        stream_prepare(p);
        if (independent_complete && !prelude_only && getenv("GOOSE_NATIVE_DIRECT_FIRST")) {
            checkpoint_root = checkpoint_stop = -1;
            fputs("LIVE_DIRECT_FIRST\\n", stderr);
        }
        worker_pages_enabled = !early_frontend && ordered_prelude_mode &&""",
)
replace(
    """            look_check(base, p, c, look_state.callee, check, look_state.result);
            native_finish(p, c);
            if (owned) native_owner_finish(p, c, WORKER);""",
    """            look_check(base, p, c, look_state.callee, check, look_state.result);
            native_finish(p, c);
            if (dual_access_probe) report_worker_access();
            if (owned) native_owner_finish(p, c, WORKER);""",
)
replace(
    """            if (native_shared) native_shared->work_start = delta_ns();
            if (checkpoint_root >= 0) {
                checkpoint_program = p;
                checkpoint_checker = c;""",
    """            if (native_shared) native_shared->work_start = delta_ns();
            checkpoint_program = p;
            checkpoint_checker = c;
            if (checkpoint_root >= 0) {""",
)
args.output.write_text(source)
