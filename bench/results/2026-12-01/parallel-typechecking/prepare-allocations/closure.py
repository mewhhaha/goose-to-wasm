#!/usr/bin/env python3
"""Identify a worker-local closure and the coordinator's matching source nodes."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
needle = "static void prepare_trace_prefix(GRef p, GRef c) {"
assert source.count(needle) == 1
source = source.replace(needle, Path(__file__).with_name("closure.c").read_text() + "\n" +
                        needle + "\n    prepare_report_closure(p, c);")
args.output.write_text(source)
