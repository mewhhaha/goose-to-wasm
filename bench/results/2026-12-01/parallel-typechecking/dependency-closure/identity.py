#!/usr/bin/env python3
"""Compare specialization keys for the next repeated body and allow a full audit wait."""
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


point = "static void report_build_frames(GRef p, GRef c, int64_t first, char role) {"
replace(point, """static void report_build_frame_key(GRef p, GRef c, char role, int64_t function,
                                   const char *path, int64_t length, int64_t position);

""" + point)
point = """        if (position < 0 || position >= cell64(file, 24)) position = -1;
        char line[PIPE_BUF];"""
replace(point, point.replace('        char line', '''        report_build_frame_key(p, c, role, function, (const char *)text.data + path,
                               length, position);
        char line'''))
point = "static bool emitter_decl_site(OwnerRows tokens, OwnerRows sources, int64_t index,"
replace(point, Path(__file__).with_name("identity.c").read_text() + "\n" + point)
point = """    deadline.tv_nsec += 50000000;
    if (deadline.tv_nsec >= 1000000000) {"""
replace(point, """    deadline.tv_nsec += direct_build_mode && getenv("GOOSE_NATIVE_DIRECT_AUDIT_WAIT")
                      ? 200000000 : 50000000;
    if (deadline.tv_nsec >= 1000000000) {""")
args.output.write_text(source)
