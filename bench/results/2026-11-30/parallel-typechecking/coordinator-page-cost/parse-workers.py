#!/usr/bin/env python3
"""Limit the earlier worker's independent parser without changing checker jobs."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("source", type=Path)
cli.add_argument("output", type=Path)
args = cli.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


point = 'static void split_end(void);'
replace(point, point + '''
static int64_t split_parse_jobs(GRef program);
static void split_restore_jobs(GRef program, int64_t jobs);''')
point = 'g_fn31678(g_base+30,g_v1195,g_v1202,g_v1209,g_v1211);'
replace(point, '''int64_t split_saved_jobs = split_parse_jobs(g_v1195);
''' + point + '''
split_restore_jobs(g_v1195, split_saved_jobs);''')
point = 'static void split_end(void) {'
replace(point, '''static int64_t split_parse_jobs(GRef program) {
    if (!split_worker) return 0;
    const char *value = getenv("GOOSE_NATIVE_WORKER_PARSE_JOBS");
    if (!value) return 0;
    char *end;
    int64_t jobs = strtol(value, &end, 10);
    SPARSE_REQUIRE(jobs > 0 && !*end);
    DeltaProgram *p = (DeltaProgram *)g_address(program);
    int64_t original = p->P_jobs;
    if (jobs < original) p->P_jobs = jobs;
    return original;
}

static void split_restore_jobs(GRef program, int64_t jobs) {
    if (jobs) ((DeltaProgram *)g_address(program))->P_jobs = jobs;
}

''' + point)

replace('static void split_launch(int phase) {', '#include <sched.h>\nstatic void split_launch(int phase) {')
replace('        split_worker = true;\n        close(owned_fd[0]);',
        '''        split_worker = true;
        const char *nice = getenv("GOOSE_NATIVE_WORKER_NICE");
        if (nice) {
            SPARSE_REQUIRE(!strcmp(nice, "5") || !strcmp(nice, "10"));
            SPARSE_REQUIRE(setpriority(PRIO_PROCESS, 0, atoi(nice)) == 0);
        }
        const char *cpus = getenv("GOOSE_NATIVE_WORKER_CPUS");
        if (cpus) {
            SPARSE_REQUIRE(!strcmp(cpus, "4"));
            cpu_set_t available, limited;
            CPU_ZERO(&limited);
            SPARSE_REQUIRE(sched_getaffinity(0, sizeof available, &available) == 0);
            for (size_t i = 0; i < CPU_SETSIZE && CPU_COUNT(&limited) < 4; i++)
                if (CPU_ISSET(i, &available)) CPU_SET(i, &limited);
            SPARSE_REQUIRE(CPU_COUNT(&limited) > 0);
            SPARSE_REQUIRE(sched_setaffinity(0, sizeof limited, &limited) == 0);
        }
        close(owned_fd[0]);''')
replace('            fputs("NATIVE_SPLIT_SHAPE_MISMATCH\\n", stderr);',
        '''            for (size_t t = 0; t < DELTA_TABLES; t++) {
                const int64_t *worker = native_shared->split_shape[WORKER][t];
                const int64_t *parent = native_shared->split_shape[PREDECESSOR][t];
                for (size_t f = 0; f < 3; f++) {
                    if (worker[f] != parent[f])
                        fprintf(stderr, "NATIVE_SPLIT_FIELD_MISMATCH %zu %zu %" PRId64 " %" PRId64 "\\n",
                                t, f, worker[f], parent[f]);
                }
            }
            fputs("NATIVE_SPLIT_SHAPE_MISMATCH\\n", stderr);''')
args.output.write_text(source)
