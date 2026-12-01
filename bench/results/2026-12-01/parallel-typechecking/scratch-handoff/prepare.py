#!/usr/bin/env python3
"""Overlap coordinator preparation with the incoming checker packet."""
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


point = "static bool plan_build_ids(GRef p, GRef c) {"
start = source.index("    const OwnedTape *prior_tapes[]", source.index(point))
end = source.index("    size_t worker_count =", start)
block = source[start:end]
allocation = """    BuildChoice *prior = calloc(prior_slots + 1, sizeof *prior);
    BuildChoice *worker = calloc((size_t)build_journal->branch.count + 1, sizeof *worker);
    SPARSE_REQUIRE(prior && worker);"""
assert block.count(allocation) == 1
stage_prior = block.replace(allocation, """    BuildChoice *prior = calloc(prior_slots + 1, sizeof *prior);
    SPARSE_REQUIRE(prior);""")
replace(block, """    size_t prior_count;
    BuildChoice *prior = take_build_priors(&prior_count);
    BuildChoice *worker = calloc((size_t)build_journal->branch.count + 1, sizeof *worker);
    SPARSE_REQUIRE(worker);
""")
replace("    qsort(prior, prior_count, sizeof *prior, build_choice_compare);\n", "")
replace(point, Path(__file__).with_name("prepare.c").read_text() + """

static BuildChoice *create_build_priors(size_t *count) {
""" + stage_prior + """    qsort(prior, prior_count, sizeof *prior, build_choice_compare);
    *count = prior_count;
    return prior;
}

static BuildChoice *prepared_build_priors;
static size_t prepared_build_prior_count;

static BuildChoice *take_build_priors(size_t *count) {
    if (!prepared_build_priors) return create_build_priors(count);
    BuildChoice *prior = prepared_build_priors;
    *count = prepared_build_prior_count;
    prepared_build_priors = NULL;
    return prior;
}

static void prepare_build_priors(void) {
    if (!getenv("GOOSE_NATIVE_ALLOC_PREPARE_PRIORS") ||
        !build_initial_owners || !build_complete_owners || !build_journal->intervening.finished_at) return;
    const uint64_t start = delta_ns();
    prepared_build_priors = create_build_priors(&prepared_build_prior_count);
    fprintf(stderr, "LIVE_BUILD_PRIOR_TIME %zu %" PRIu64 "\\n",
            prepared_build_prior_count, delta_ns() - start);
}

""" + point)
replace(
    """    if (getenv("GOOSE_NATIVE_ALLOC_PROJECT_ROWS")) stage_allocation_projection();
    if (build_node_base) stage_node_patches(p, c);
    if (getenv("GOOSE_NATIVE_ALLOC_PROJECT_TEXT")) stage_text_projection(p, c);
    if (plan_domain_count == DELTA_COUNT(plan_domains)) stage_plain_projections();""",
    "    stage_build_payload(p, c);",
)
replace(
    "            const bool ready = wait_build_journal();",
    """            prepare_build_priors();
            const uint64_t before_wait = delta_ns();
            const bool ready = wait_build_journal();""",
)
replace(
    "            allocation_plan_ready = ready && build_peer_plan_ready() && plan_build_ids(p, c);",
    """            allocation_plan_ready = ready && build_peer_plan_ready() && plan_build_ids(p, c);
            free(prepared_build_priors);
            prepared_build_priors = NULL;
            fprintf(stderr, "LIVE_BUILD_PURE_WAIT %" PRIu64 "\\n", joined - before_wait);""",
)
mark = """        fprintf(stderr, "LIVE_BUILD_STATE %zu %"""
assert source.count(mark) == 1
replace(mark, """        if (table == T_C_bindings && rows.width == 25) {
            uint64_t durable = UINT64_C(14695981039346656037);
            for (int64_t row = 0; row < rows.len; ++row) {
                const uint8_t *binding = owner_row(rows, row, 25);
                for (int at = 0; at < 16; ++at)
                    durable = (durable ^ binding[at]) * UINT64_C(1099511628211);
                durable = (durable ^ binding[24]) * UINT64_C(1099511628211);
            }
            fprintf(stderr, "LIVE_BUILD_DURABLE_BINDINGS %" PRId64 " %016" PRIx64 "\\n",
                    rows.len, durable);
        }
""" + mark)
mark = """                                  LeaseCheck check) {
    if (build_in_complete && delta_child)"""
replace(mark, """                                  LeaseCheck check) {
    if ((node == 629077 || node == 325635 || node == BUILD_ORDERED_CALL) &&
        getenv("GOOSE_NATIVE_BUILD_CLOCK"))
        fprintf(stderr, "LIVE_BUILD_CLOCK %" PRId64 " %" PRId64 " %d %" PRIu64 " %" PRId64 "\\n",
                node, target, delta_child, delta_ns(), owner_table(p, c, T_C_need_frames).len);
    if (build_in_complete && delta_child)""")
args.output.write_text(source)
