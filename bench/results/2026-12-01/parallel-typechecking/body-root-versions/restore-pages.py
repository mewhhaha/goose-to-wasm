#!/usr/bin/env python3
"""Exercise the existing large-page restoration at the prepare join."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

needle = """            if (prelude_only && stream_stage == 1 && !early_frontend && !worker_pages_enabled) restore_dense_pages(p, c);"""
assert source.count(needle) == 1
source = source.replace(needle, """            if ((prelude_only || stream_target == 1028544) && stream_stage == 1 &&
                !early_frontend && !worker_pages_enabled)
                restore_dense_pages(p, c);""")
args.output.write_text(source)
