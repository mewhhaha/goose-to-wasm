#!/usr/bin/env python3
"""Give the direct keeper separate writable pages at launch."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

start = source.index("static void launch_direct_worker(")
end = source.index("\n}", start)
old = """    const pid_t keeper = fork();
    if (keeper < 0) return;"""
new = """    const bool isolated = getenv("GOOSE_NATIVE_DIRECT_ISOLATE") && isolate_worker_pages(p, c);
    const pid_t keeper = fork();
    if (isolated) finish_worker_isolation(keeper != 0);
    if (keeper < 0) return;"""
section = source[start:end]
assert section.count(old) == 1
args.output.write_text(source[:start] + section.replace(old, new) + source[end:])
