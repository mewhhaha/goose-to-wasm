#!/usr/bin/env python3
"""Measure later Blot2 checks in one retained private checker."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def substitute(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


substitute("static int64_t first_member_cut = -1;", """static int64_t first_member_cut = -1;
enum MemberBatch {
    MEMBER_UNCHANGED, MEMBER_SIBLINGS, MEMBER_EXPRESSION, MEMBER_SUFFIX, MEMBER_CASE, MEMBER_BLOCK
};
static enum MemberBatch member_batch;
static bool member_entry_attempted;""")
substitute("        if (first_member_cut >= 0) first_member_mode = first_member_cut == 229338 ? 4 : 5;", r'''        if (cut && !strcmp(cut, "value-entry")) first_member_cut = 299363;
        if (cut && !strcmp(cut, "value-recursive")) first_member_cut = 299287;
        if (cut && !strcmp(cut, "post-lambda")) first_member_cut = 294074;
        const char *batch = combined_first_getenv("GOOSE_MEMBER_BATCH");
        if (batch && !strcmp(batch, "siblings")) member_batch = MEMBER_SIBLINGS;
        if (batch && !strcmp(batch, "expression")) member_batch = MEMBER_EXPRESSION;
        if (batch && !strcmp(batch, "suffix")) member_batch = MEMBER_SUFFIX;
        if (batch && !strcmp(batch, "case")) member_batch = MEMBER_CASE;
        if (batch && !strcmp(batch, "block")) member_batch = MEMBER_BLOCK;
        if (first_member_cut >= 0) first_member_mode = first_member_cut == 229338 ? 4 : 5;''')
substitute("    case 294074: /* inferScheduledGlobal */\n        break;", r'''    case 294074: /* lambdaExpression */
        break;
    case 295515: /* applicationExpression */
    case 261589: /* caseExpression */
    case 297691: /* blockExpression */
    case 299363: /* expressionValue */
        (void)first_member_option();
        if (member_batch != MEMBER_UNCHANGED) break;
        return (FirstMemberStamp){0};''')
substitute("    case 244625: /* lambdaExpression */", "    case 244625: /* providerBlock */")
substitute("    case 286275: /* providerBlock */", "    case 286275: /* inferScheduledGlobal */")
substitute("    if (!first_member_child && stamp->fn == first_member_cut) first_member_after(stamp);",
           "    if (!first_member_child && stamp->fn == first_member_cut && first_member_cut == 229338)\n"
           "        first_member_after(stamp);\n"
           "    if (!first_member_child && stamp->fn == first_member_cut && first_member_cut == 294074)\n"
           "        first_member_after(stamp);")
substitute("    if (mode == 4 || mode == 5) {\n        if (mode == 4) check(base, p, c, 294074);", r'''    if (member_batch == MEMBER_CASE) {
        check(base, p, c, 261589);
    } else if (member_batch == MEMBER_BLOCK) {
        check(base, p, c, 297691);
    } else if (member_batch == MEMBER_EXPRESSION) {
        check(base, p, c, 299363);
    } else if (member_batch == MEMBER_SIBLINGS || member_batch == MEMBER_SUFFIX) {
        if (member_batch == MEMBER_SIBLINGS) check(base, p, c, 294074);
        check(base, p, c, 295515);
        check(base, p, c, 261589);
        check(base, p, c, 297691);
    } else if (mode == 4 || mode == 5) {
        if (mode == 4) check(base, p, c, 294074);''')

substitute("    bool capture_only, partial, early;",
           "    bool capture_only, partial, early, wait_for_lambda_only;")
substitute("    map->capture_only = capture;", """    map->capture_only = capture;
    map->wait_for_lambda_only = combined_first_getenv("GOOSE_MEMBER_BATCH_WAIT_LAMBDA") != NULL;""")
substitute("    if (member_gate_wait(slot, member_broker->wait_ms)) {", """    const unsigned wait = member_broker->wait_for_lambda_only && !member_in_frame(p, c, 294074)
        ? 0 : member_broker->wait_ms;
    if (member_gate_wait(slot, wait)) {""")
substitute('''    if (at_return && first_dual_snapshot) {
        fputs("LIVE_MEMBER_UNAVAILABLE sparse-return-cut\\n", stderr);
        return 0;
    }
    if (first_dual_snapshot && !first_replica_early_guard) {''', r'''    if (at_return && first_dual_snapshot) {
        bool restored = combined_first_getenv("GOOSE_MEMBER_BATCH_MIRROR") &&
            !first_inherit_sparse && first_inherited_hole_count == 0 && first_launch_mirror_fd < 0;
        for (size_t t = 0; restored && t < first_DELTA_TABLES; ++t)
            restored = !first_worker_replica[t].hidden && !first_worker_replica[t].image;
        if (!restored) {
            fputs("LIVE_MEMBER_UNAVAILABLE sparse-return-cut\n", stderr);
            return 0;
        }
    }
    if (!at_return && first_dual_snapshot && !first_replica_early_guard) {''')

anchor = "static bool member_install_enter(MemberInstallFrame *, GRef, GRef, int64_t);"
substitute(anchor, anchor + "\nstatic void member_batch_launch(int64_t, GRef, GRef, int64_t);")
anchor = "member_stamp.base = g_base;"
substitute(anchor, anchor + "\nmember_batch_launch(g_base, g_s9538, g_s9539, g_s9540);")
anchor = "static pid_t first_member_start(int64_t base, GRef p, GRef c, LeaseCheck check) {"
substitute(anchor, r'''static void member_batch_launch(int64_t base, GRef p, GRef c, int64_t fn) {
    if ((fn != 299363 && fn != 299287) || first_member_child || first_delta_child || delta_child ||
        member_entry_attempted) return;
    (void)first_member_option();
    if (first_member_cut != fn || member_batch == MEMBER_UNCHANGED) return;
    const int64_t caller = ((const DeltaChecker *)g_address(c))->C_function_node;
    if (fn == 299363 && caller != 299287) return;
    if (fn == 299287 && (caller != 299363 || member_batch == MEMBER_EXPRESSION)) return;
    const OwnerRows nodes = owner_table(p, c, T_P_nodes);
    if (fn >= nodes.len || (cell64(owner_row(nodes, fn, 64), 8) & 256)) return;
    member_entry_attempted = true;
    uint64_t now = delta_ns();
    member_gate_line("value-launch", fn, now, caller, member_batch,
                     owner_table(p, c, T_C_specializations).len);
    first_member_pid = first_member_fork(base, p, c, g_fn145270, true);
}

''' + anchor)
args.output.write_text(source)
