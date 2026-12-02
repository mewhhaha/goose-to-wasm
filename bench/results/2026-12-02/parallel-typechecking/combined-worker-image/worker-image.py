#!/usr/bin/env python3
"""Stage the first checker's guarded image after forking that checker."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
value = source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


replace('static bool first_stage_hybrid_windows(int64_t jobs, uint64_t start) {',
        '''static bool first_compile_snapshot_in_worker;

static bool first_stage_hybrid_windows(int64_t jobs, uint64_t start) {''')
replace('''        if (madvise(h->address, h->bytes, MADV_DONTFORK) != 0) return false;
        h->hidden = true;
    }
    if (!first_hybrid_worker) first_copy_hybrid_windows(jobs);''',
        '''        if (!first_compile_snapshot_in_worker) {
            if (madvise(h->address, h->bytes, MADV_DONTFORK) != 0) return false;
            h->hidden = true;
        }
    }
    if (!first_hybrid_worker) first_copy_hybrid_windows(jobs);''')
replace('''            else if (first_launch_mirror_fd >= 0 && h->image)
                mapped = mmap(h->address, h->bytes, PROT_READ | PROT_WRITE,
                              MAP_FIXED_NOREPLACE | MAP_PRIVATE,
                              first_launch_mirror_fd, (off_t)h->mirror_offset);''',
        '''            else if (first_launch_mirror_fd >= 0 && h->image) {
                int fixed = first_compile_snapshot_in_worker ? MAP_FIXED : MAP_FIXED_NOREPLACE;
                mapped = mmap(h->address, h->bytes, PROT_READ | PROT_WRITE,
                              fixed | MAP_PRIVATE, first_launch_mirror_fd, (off_t)h->mirror_offset);
            }''')
replace('''                mmap(h->address, h->bytes, PROT_NONE,
                     MAP_FIXED_NOREPLACE | MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);''',
        '''                mmap(h->address, h->bytes, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS |
                     (first_compile_snapshot_in_worker ? MAP_FIXED : MAP_FIXED_NOREPLACE), -1, 0);''')
replace('''        if (dual_plan && (first_compile_predecessor || first_independent_complete) &&
            !first_prelude_only && !first_early_frontend) {''',
        '''        first_compile_snapshot_in_worker = dual_plan && first_compile_predecessor &&
            !first_prelude_only && !first_early_frontend && !first_ordered_prelude_mode &&
            !isolated_root && !first_dual_access_probe &&
            combined_first_getenv("GOOSE_NATIVE_WORKER_HYBRID") &&
            combined_first_getenv("GOOSE_NATIVE_LAUNCH_MIRROR") &&
            combined_first_getenv("GOOSE_COMPILE_SNAPSHOT_IN_WORKER");
        if (dual_plan && !first_compile_snapshot_in_worker &&
            (first_compile_predecessor || first_independent_complete) &&
            !first_prelude_only && !first_early_frontend) {''')
replace('''                if (first_dual_snapshot) first_install_worker_replicas();
                if (first_dual_access_probe) first_worker_access_stage = 0;
                first_native_track();''',
        '''                if (first_compile_snapshot_in_worker) {
                    const uint64_t started = first_delta_ns();
                    const char *lanes = combined_first_getenv("GOOSE_COMPILE_SNAPSHOT_IN_WORKER");
                    int64_t jobs = program->P_jobs;
                    if (!strcmp(lanes, "4") && jobs > 4) jobs = 4;
                    first_dual_snapshot = true;
                    if (!first_stage_inherited_holes(dual_plan, jobs)) _exit(96);
                    first_install_worker_replicas();
                    fprintf(stderr, "LIVE_FIRST_WORKER_IMAGE %" PRId64 " %" PRIu64 "\\n",
                            jobs, first_delta_ns() - started);
                } else if (first_dual_snapshot) first_install_worker_replicas();
                if (first_dual_access_probe) first_worker_access_stage = 0;
                first_native_track();''')
output.write_text(value)
