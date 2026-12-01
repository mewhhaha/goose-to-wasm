#!/usr/bin/env python3
"""Separate disposable checker work at the worker's publication boundary."""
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


point = "static int64_t delta_begin_native(void *p, void *c, int64_t node, int64_t target) {"
replace(point, """static void trim_delta_worker(void *checker);

""" + point)
point = "    delta_shared->check_ns = now - delta_trace_start[0];"
replace(point, point + "\n    trim_delta_worker(c);")
point = "static bool plan_build_ids(GRef p, GRef c) {"
replace(point, Path(__file__).with_name("trim.c").read_text() + "\n" + point)
point = """    begin_build_journal(p, c, true);
    look_check(base, p, c, BUILD_ORDERED_BODY, check, &work);
    finish_build_journal(p, c);"""
replace(point, """    const int trim = trim_build_work_level();
    const WorkFloor floor = trim ? live_work_floor((const DeltaChecker *)g_address(c)) : (WorkFloor){0};
    begin_build_journal(p, c, true);
    look_check(base, p, c, BUILD_ORDERED_BODY, check, &work);
    if (trim) trim_build_work((DeltaChecker *)g_address(c), floor, trim, 'W');
    finish_build_journal(p, c);""")
point = """        LookWork work = {0};
        look_check(base, p, c, target, check, &work);
        fprintf(stderr, "LIVE_BUILD_ORDERED"""
replace(point, """        LookWork work = {0};
        const int trim = trim_build_work_level();
        const WorkFloor floor = trim ? live_work_floor((const DeltaChecker *)g_address(c)) : (WorkFloor){0};
        look_check(base, p, c, target, check, &work);
        if (trim) trim_build_work((DeltaChecker *)g_address(c), floor, trim, 'P');
        fprintf(stderr, "LIVE_BUILD_ORDERED""")
args.output.write_text(source)
