#!/usr/bin/env python3
"""Separate wall time, charged CPU time and faults for a body lease."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def measure_body(point, following, role):
    global source
    assert source.count(point + following) == 1, point
    indent = point[:len(point) - len(point.lstrip())]
    probe = f"""CheckpointSpan charge_start, charge_end;
const bool charge = direct_build_mode && getenv("GOOSE_NATIVE_BUILD_CHARGE");
if (charge) checkpoint_span_read(&charge_start);
{point.strip()}
if (charge) {{
    checkpoint_span_read(&charge_end);
    checkpoint_span_line("{role}", charge_start, charge_end);
}}"""
    wrapped = "\n".join(indent + line for line in probe.splitlines())
    source = source.replace(point + following, wrapped + following)


measure_body("    look_check(base, p, c, BUILD_ORDERED_BODY, check, &work);", "", "worker-body")
measure_body("        look_check(base, p, c, target, check, &work);",
             "\n        if (trim) trim_build_work((DeltaChecker *)g_address(c), floor, trim, 'P');",
             "ordered-body")
args.output.write_text(source)
