#!/usr/bin/env python3
"""Seal the independent worker's ownership tape before encoding its packet."""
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


needle = "static void native_finish(GRef p_ref, GRef c_ref) {"
replace(needle, """/* Only independent, terminal checkpoints can announce their sealed tape
 * before encoding. The coordinator consumes packet rows on a second
 * readiness signal, after the encoders finish writing them. */
static bool worker_owners_sent;

static void finish_worker_owners(GRef p, GRef c) {
    if (owned && !worker_owners_sent) native_owner_finish(p, c, WORKER);
}

""" + needle)
replace(
    "    native_shared->work_end = delta_ns();\n    DeltaProgram *p",
    """    native_shared->work_end = delta_ns();
    if (owned && independent_complete && !stream_packet && !prelude_only &&
        !worker_access_probe && getenv("GOOSE_NATIVE_EARLY_OWNERSHIP")) {
        finish_worker_owners(p_ref, c_ref);
        worker_owners_sent = true;
        fprintf(stderr, "LIVE_EARLY_OWNERSHIP %d\\n", stream_stage);
    }
    DeltaProgram *p""",
)
for old in (
    "    native_owner_finish(checkpoint_program, checkpoint_checker, WORKER);",
    "    native_owner_finish(p, c, WORKER);\n    report_worker_access();",
    "            if (owned) native_owner_finish(p, c, WORKER);",
):
    new = old.replace("native_owner_finish(", "finish_worker_owners(").replace(", WORKER)", ")")
    replace(old, new.replace("if (owned) ", ""))

replace(
    "static void native_ready(void) {",
    "static bool native_ready(void) {",
)
replace(
    "    SPARSE_REQUIRE(n==1 && ready==1);\n    if (packet_prepared_appends)",
    """    if (n != 1 || ready != 1) return false;
    if (packet_prepared_appends)""",
)
replace(
    "    } else shared_appends_accept();\n}\ntypedef struct",
    "    } else shared_appends_accept();\n    return true;\n}\ntypedef struct",
)
replace(
    "            native_ready();\n            report_packet();",
    """            if (!native_ready()) return reject_checker_worker(true);
            report_packet();""",
)
args.output.write_text(source)
