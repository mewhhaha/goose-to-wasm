#!/usr/bin/env python3
"""Start the early checker from the guarded worker image when it is available."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    source = args.source.read_text()

    def update(before, after):
        nonlocal source
        assert source.count(before) == 1, before
        source = source.replace(before, after)

    point = 'static void probe_early_root(int64_t base, GRef p, GRef c, LeaseCheck check) {'
    update(point, '''/* The helper has no worker delta to encode. It only needs guards for
 * pages omitted from the original worker image. */
static void root_image_fault(int signal, siginfo_t *info, void *unused) {
    (void)unused;
    uintptr_t address = (uintptr_t)info->si_addr;
    for (size_t table = 0; table < DELTA_TABLES; ++table) {
        const SparseReplica *r = &worker_replica[table];
        if (!r->hidden || address < r->original) continue;
        size_t page = (address - r->original) / native_page;
        if (page < r->pages)
            report_sparse_hole(table, page);
    }
    _exit(128 + signal);
}

static void probe_early_root(int64_t base, GRef p, GRef c, LeaseCheck check, bool isolated) {''')
    update('''    if (root_probe_worker > 0) return;

    look_state.enabled = 0;''', '''    if (root_probe_worker > 0) return;
    if (isolated) {
        const struct sigaction fault = {.sa_flags = SA_SIGINFO, .sa_sigaction = root_image_fault};
        SPARSE_REQUIRE(sigaction(SIGSEGV, &fault, NULL) == 0);
        install_worker_replicas();
        protect_worker_holes();
        fprintf(stderr, "LIVE_EARLY_ROOT_IMAGE %" PRIu64 "\\n", delta_ns() - launch);
    }

    look_state.enabled = 0;''')
    update('''        probe_early_root(base, p, c, check);
        const char *dual_plan''', '''        bool isolated_root = getenv("GOOSE_GROUP_MIRROR") != NULL;
        if (!isolated_root) probe_early_root(base, p, c, check, false);
        const char *dual_plan''')
    update('''        prefix_part("launch_setup");
        start_complete_worker''', '''        if (isolated_root)
            probe_early_root(base, p, c, check, dual_snapshot && inherit_sparse && launch_mirror_fd >= 0);
        prefix_part("launch_setup");
        start_complete_worker''')
    args.output.write_text(source)


if __name__ == '__main__':
    main()
