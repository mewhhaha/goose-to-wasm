#!/usr/bin/env python3
"""Bound the private frontend's scheduling pressure while measuring overlap."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('static uint8_t g_cpool_run(int64_t jobs,', '''static int64_t private_worker_job_cap;

static uint8_t g_cpool_run(int64_t jobs,''')
for work in ('total','max_threads'):
    original = f'    if (!g_cpool.initialized || jobs <= 1 || {work} <= 1 || g_cpool.in_flight) return 0;'
    replace(original, '    if (private_worker_job_cap > 0 && jobs > private_worker_job_cap)\n'
                      '        jobs = private_worker_job_cap;\n' + original)
replace('static void spawn_private_frontend(void) {', '''static int private_worker_option(const char *name, int min, int max) {
    const char *s = getenv(name);
    if (!s) return 0;
    char *end;
    long value = strtol(s, &end, 10);
    SPARSE_REQUIRE(end != s && !*end && value >= min && value <= max);
    return (int)value;
}

static void spawn_private_frontend(void) {''')
replace('    early_child = early_pid == 0;', '''    early_child = early_pid == 0;
    if (early_child) {
        private_worker_job_cap = private_worker_option("GOOSE_NATIVE_PRIVATE_JOBS", 2, 16);
        int increment = private_worker_option("GOOSE_NATIVE_PRIVATE_NICE", 0, 19);
        if (increment) {
            errno = 0;
            SPARSE_REQUIRE(nice(increment) != -1 || !errno);
        }
    }''')
args.output.write_text(s)
