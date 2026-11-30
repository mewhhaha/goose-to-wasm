#!/usr/bin/env python3
"""Reject an incomplete or over-budget expansion ledger before changing checker rows."""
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


replace(
    """static void state_before_nodes(void);
static void live_project_nodes(GRef p, GRef c) {
    if (!pack_live_nodes)
        return;""",
    """static void state_before_nodes(void);
static bool prepare_expansion_count(GRef p, GRef c);
static bool live_project_nodes(GRef p, GRef c) {
    if (!pack_live_nodes)
        return true;""",
)
replace(
    "    live_finish_node_maps(p, c, &live_projected_len);\n    state_before_nodes();",
    """    live_finish_node_maps(p, c, &live_projected_len);
    if (track_expansion_clones && !prepare_expansion_count(p, c))
        return false;
    state_before_nodes();""",
)
replace(
    "    if (!parallel_apply) apply_node_plan(&pending_nodes);\n}",
    "    if (!parallel_apply) apply_node_plan(&pending_nodes);\n    return true;\n}",
)
replace(
    """static int64_t projected_expansion_count(const DeltaProgram *p, const DeltaChecker *c,
                                         const DeltaChecker *before) {
    int64_t work = native_shared->c.C_expansion_nodes - before->C_expansion_nodes;
    int64_t count = c->C_expansion_nodes + work;
    if (!track_expansion_clones) return count;
    SPARSE_REQUIRE(ordered_prelude_mode && checkpoint_stop < 0 && !early_frontend && !stream_packet);
    const OwnedTape *worker = &owned->side[WORKER], *prior = &owned->side[PREDECESSOR];
    int64_t predecessor = c->C_expansion_nodes - before->C_expansion_nodes;""",
    """static int64_t accepted_expansion_count;
static bool prepare_expansion_count(GRef p_ref, GRef c_ref) {
    if (!ordered_prelude_mode || checkpoint_stop >= 0 || early_frontend || stream_packet)
        return false;
    const DeltaProgram *p = (const DeltaProgram *)g_address(p_ref);
    const DeltaChecker *c = (const DeltaChecker *)g_address(c_ref);
    int64_t base = sparse_c.C_expansion_nodes;
    int64_t work = native_shared->c.C_expansion_nodes - base;
    int64_t predecessor = c->C_expansion_nodes - base;
    const OwnedTape *worker = &owned->side[WORKER], *prior = &owned->side[PREDECESSOR];""",
)
replace(
    """    SPARSE_REQUIRE(work >= 0 && predecessor >= 0 &&
                   worker->expansion_count == (size_t)work &&
                   prior->expansion_count == (size_t)predecessor);
    size_t duplicates = 0;""",
    """    if (work < 0 || predecessor < 0 || worker->expansion_count != (size_t)work ||
        prior->expansion_count != (size_t)predecessor)
        return false;
    size_t duplicates = 0;""",
)
replace(
    """        SPARSE_REQUIRE(node >= 0);
        if (expansion_charged(prior, node)) ++duplicates;
    }
    count -= (int64_t)duplicates;
    SPARSE_REQUIRE(count <= p->P_expansion_limit);""",
    """        if (node < 0) return false;
        if (expansion_charged(prior, node)) ++duplicates;
    }
    int64_t added = work - (int64_t)duplicates;
    if (c->C_expansion_nodes > p->P_expansion_limit ||
        added > p->P_expansion_limit - c->C_expansion_nodes) {
        fprintf(stderr, "LIVE_EXPANSION_LIMIT %" PRId64 " %" PRId64 " %" PRId64 "\\n",
                c->C_expansion_nodes, added, p->P_expansion_limit);
        return false;
    }
    int64_t count = c->C_expansion_nodes + added;""",
)
replace(
    """            predecessor, work, duplicates, count);
    return count;""",
    """            predecessor, work, duplicates, count);
    accepted_expansion_count = count;
    return true;""",
)
replace(
    "    c->C_expansion_nodes = projected_expansion_count(p, c, check_c);",
    """    if (track_expansion_clones)
        c->C_expansion_nodes = accepted_expansion_count;
    else
        c->C_expansion_nodes += native_shared->c.C_expansion_nodes - check_c->C_expansion_nodes;""",
)
start = source.index("        if (!native_owner_demand(p, c)) {\n")
end = source.index("        bool shadow = ", start)
old = source[start:end]
body = "\n".join(line[8:] for line in old.splitlines()[1:-1])
body = body.replace("        close(native_signals[0]);",
                    "        if (!packet_read) close(native_signals[0]);")
assert "if (!packet_read)" in body
reject = """static int64_t reject_checker_worker(bool packet_read) {
""" + body + """
}

"""
replace(old, """        if (!native_owner_demand(p, c))
            return reject_checker_worker(false);
""")
anchor = "static int64_t lookahead(int64_t base, GRef p, GRef c, int64_t node, int64_t target,"
replace(anchor, reject + anchor)
replace(
    "                live_project_nodes(p, c);",
    """                if (!live_project_nodes(p, c)) {
                    fputs("LIVE_EXPANSION_LEDGER_REJECT\\n", stderr);
                    return reject_checker_worker(true);
                }""",
)
args.output.write_text(source)
