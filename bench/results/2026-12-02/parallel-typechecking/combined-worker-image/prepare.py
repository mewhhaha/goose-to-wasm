#!/usr/bin/env python3
"""Publish the compile worker's choice order before the coordinator asks for it."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
value = source.read_text()
anchor = '''        if (first_compile_predecessor && combined_first_getenv("GOOSE_COMPILE_PARALLEL_MAPS")) {'''
assert value.count(anchor) == 1
value = value.replace(anchor, '''        if (first_compile_predecessor && combined_first_getenv("GOOSE_NATIVE_WORKER_CHOICES")) {
            first_worker_choices = true;
            first_reuse_join_choices = true;
        }
''' + anchor)
# The single compile checkpoint has no following join in this namespace.
anchor = '''        if (first_stream_stage == 0)
            first_accepted_open_choices = choices;'''
assert value.count(anchor) == 1
value = value.replace(anchor, '''        if (first_stream_stage == 0 && !first_compile_predecessor)
            first_accepted_open_choices = choices;''')
output.write_text(value)
