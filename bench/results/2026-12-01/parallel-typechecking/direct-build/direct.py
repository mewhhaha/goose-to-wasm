#!/usr/bin/env python3
"""Stage a single body directly from the ordinary checker."""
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


point = "static int build_peer_mode, build_peer_consumer;"
replace(point, point + "\nstatic int direct_build_mode;")
replace(
    """        if (delta_child && !build_peer_consumer) {
            int64_t index = inherited_index(target);""",
    """        if ((delta_child && !build_peer_consumer) || (direct_build_mode && !delta_child)) {
            int64_t index = inherited_index(target);""",
)
replace(
    """                return INHERITED_ROUTE + index + 5;
            }
            return 0;""",
    """                return INHERITED_ROUTE + index + 5;
            }
            if (delta_child) return 0;""",
)
point = "static int64_t build_prefix_id(int domain, int64_t id) {"
replace(point, point + """
    if (direct_build_mode) return id >= 0 && id < build_prefix_length[domain] ? id : -1;""")
point = "static void begin_build_journal(GRef p, GRef c, bool worker) {"
replace(point, """static void prepare_direct_build_journal(GRef p, GRef c) {
    if (!getenv("GOOSE_NATIVE_BUILD_OWNERSHIP")) return;
    build_journal = mmap(NULL, sizeof *build_journal, PROT_READ | PROT_WRITE,
                         MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(build_journal != MAP_FAILED && sem_init(&build_journal->ready, 1, 0) == 0);
    owner_lengths(p, c, build_journal->common);
}

""" + point)
start = source.index("    if (build_in_complete && getenv(\"GOOSE_NATIVE_INHERITED_RECEIPT\")) {")
end = source.index("    build_complete_start = delta_ns();", start)
old = source[start:end]
inner = old.split("\n", 1)[1].removesuffix("    }\n")
body = "\n".join(line[4:] for line in inner.splitlines())
replace(old, """    if (build_in_complete && getenv("GOOSE_NATIVE_INHERITED_RECEIPT")) make_inherited_slots();
""")
point = "static void start_complete_worker(int64_t base, GRef p, GRef c, LeaseCheck check) {"
replace(point, "static void make_inherited_slots(void) {\n" + body + "\n}\n\n" + point)
replace(
    """    if (!getenv("GOOSE_NATIVE_BUILD_DESCENDANT")) return 0;
    SPARSE_REQUIRE(independent_complete && !prelude_only && !early_frontend &&
                   !dual_snapshot && append_fd < 0 && !worker_access_probe);""",
    """    if (!getenv("GOOSE_NATIVE_BUILD_DESCENDANT")) return 0;
    if (!direct_build_mode)
        SPARSE_REQUIRE(independent_complete && !prelude_only && !early_frontend &&
                       !dual_snapshot && append_fd < 0 && !worker_access_probe);""",
)
start = source.index("    close(owned_fd[1]);\n    close(native_signals[1]);", source.index("static pid_t stage_build_body("))
end = source.index("    delta_child = 1;", start)
old = source[start:end]
replace(old, "    if (!direct_build_mode) {\n" + "".join("    " + line for line in old.splitlines(keepends=True)) + "    }\n")
point = """    root_input = NULL;
    delta_page = native_page;
    delta_parent_mem = original;"""
replace(point, """    root_input = NULL;
    delta_page = direct_build_mode ? (size_t)sysconf(_SC_PAGESIZE) : native_page;
    delta_parent_mem = original;""")
point = """    map_worker_delta_tails();
    delta_clear = open("/proc/self/clear_refs", O_WRONLY | O_CLOEXEC);"""
replace(point, """    map_worker_delta_tails();
    if (direct_build_mode) split_delta_worker_pages();
    delta_clear = open("/proc/self/clear_refs", O_WRONLY | O_CLOEXEC);""")
point = "static BuildChoice *create_build_priors(size_t *count) {"
replace(point, point + """
    if (direct_build_mode) {
        const OwnedTape *prior = &build_journal->intervening;
        BuildChoice *choices = calloc((size_t)prior->count * 2 + 1, sizeof *choices);
        SPARSE_REQUIRE(choices);
        *count = build_add_choices(choices, prior, BUILD_COORDINATOR, false);
        qsort(choices, *count, sizeof *choices, build_choice_compare);
        return choices;
    }""")
replace(
    """        !build_initial_owners || !build_complete_owners || !build_journal->intervening.finished_at) return;""",
    """        (!direct_build_mode && (!build_initial_owners || !build_complete_owners)) ||
        !build_journal->intervening.finished_at) return;""",
)
replace(
    """    if (!build_journal || !build_complete_owners || !build_initial_owners ||
        !build_journal->branch.finished_at || !build_journal->intervening.finished_at)""",
    """    if (!build_journal || (!direct_build_mode && (!build_complete_owners || !build_initial_owners)) ||
        !build_journal->branch.finished_at || !build_journal->intervening.finished_at)""",
)
point = """static int64_t lease_begin_native(int64_t base, GRef p, GRef c, int64_t node, int64_t target,
                                  LeaseCheck check) {"""
replace(point, Path(__file__).with_name("direct.c").read_text() + "\n" + point + """
    if (!delta_child && !lease_active) {
        setup_direct_build(p, c);
        if (direct_trace_cuts) trace_direct_cut(p, c, node, target);
        if (node == direct_cut && direct_keeper == 0) launch_direct_worker(base, p, c, check);
    }""")
replace(
    """    if (node == BUILD_ORDERED_CALL && target == BUILD_ORDERED_BODY &&
        getenv("GOOSE_NATIVE_BUILD_SPAN")) {""",
    """    if (node == BUILD_ORDERED_CALL && target == BUILD_ORDERED_BODY &&
        (direct_keeper > 0 || getenv("GOOSE_NATIVE_BUILD_SPAN"))) {""",
)
replace(
    """        if (build_journal) {
            prepare_build_priors();""",
    """        if (build_journal && (!direct_build_mode || getenv("GOOSE_NATIVE_DIRECT_PLAN"))) {
            prepare_build_priors();""",
)
replace(
    """        reap_build_complete_owner();
        if (build_share) {""",
    """        reap_build_complete_owner();
        if (direct_keeper > 0) {
            direct_reap();
            const uint64_t ready = build_share && __atomic_load_n(&build_packet->valid, __ATOMIC_ACQUIRE)
                                    ? build_meta->ready_ns : 0;
            fprintf(stderr, "LIVE_BUILD_DIRECT_WINDOW %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 "\\n",
                    direct_launched, ordered_demand, work.ended, ready);
            if (peer_exchange) peer_complete();
        }
        if (build_share) {""",
)
args.output.write_text(source)
