#!/usr/bin/env python3
"""Locate the first page-placement divergence during worker launch."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()
boundary = source.index("static int64_t first_lookahead(")
prefix, body = source[:boundary], source[boundary:]


def insert_before(anchor, label):
    global body
    assert body.count(anchor) == 1, anchor
    indent = anchor[:len(anchor) - len(anchor.lstrip())]
    statement = f'{indent}first_report_data_pages("{label}", p, c);\n'
    body = body.replace(anchor, statement + anchor)


insert_before('        const char *profile = combined_first_getenv("GOOSE_NATIVE_CHECKPOINT_SPAN");', "launch-entry")
insert_before('        first_stream_prepare(p);', "launch-tracked")
insert_before('        const char *dual_plan = combined_first_getenv("GOOSE_NATIVE_DUAL_SNAPSHOT_PLAN");', "launch-private")
insert_before('        if (isolated_root)\n', "launch-staged")
insert_before('        first_start_complete_worker(base, p, c, check);', "launch-root")
insert_before('        first_prefix_part("fork_prepare");', "launch-fork-later")
insert_before('        if (first_dual_snapshot) first_drop_worker_replicas();', "launch-fork-open")
insert_before('        first_prefix_part("activate_parent");', "launch-parent")
insert_before('        first_prefix_part("launch_predecessor");', "launch-predecessor")

args.output.write_text(prefix + body)
