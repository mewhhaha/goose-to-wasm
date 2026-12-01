#!/usr/bin/env python3
"""Stop recording after the direct handoff without retiring foreign events."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

point = """    if (retire_owner_event(event, function)) return;
    if (!owner_tracking) abort();"""
assert source.count(point) == 1
source = source.replace(point, """    if (retire_owner_event(event, function)) return;
    if (direct_build_mode && !owner_tracking) return;
    if (!owner_tracking) abort();""")
point = """    if (build_record_tape) return;
    if (owned_side >= 0) {
        native_owner_site"""
assert source.count(point) == 1
source = source.replace(point, """    if (build_record_tape || (direct_build_mode && !owner_tracking)) return;
    if (owned_side >= 0) {
        native_owner_site""")
args.output.write_text(source)
