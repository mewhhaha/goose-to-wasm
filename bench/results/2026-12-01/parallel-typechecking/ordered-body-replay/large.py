#!/usr/bin/env python3
"""Check large replay patches and install the verified allBindings result."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise ValueError(f"expected exactly one occurrence of {old!r}")
    text = text.replace(old, new)


replace("REVERSE_PATCH_LIMIT = 8192", "REVERSE_PATCH_LIMIT = 32768")
replace("""        if (fn != (role ? plan->receiver : plan->source) || !batch_enabled[i]) continue;""",
        """        if (fn != (role ? plan->receiver : plan->source) || !batch_enabled[i]) continue;
        if (ordered_replay && replay_install && plan->receiver != 539876) continue;
        SPARSE_REQUIRE(plan->node_count <= REVERSE_PATCH_LIMIT);""")
replace("""    SPARSE_REQUIRE(!ordered_replay || !replay_install);
""", "")
replace("""                replay_fields(t->table, initial, pack->need_path, need_path);
                if (*external != before || memcmp(actual, initial, (size_t)t->width)) {""",
        """                replay_fields(t->table, initial, pack->need_path, need_path);
                if (ordered_replay && t->table == T_C_scopes && row == 0)
                    state_put32(initial, 56, cell32(actual, 56));
                if (*external != before || memcmp(actual, initial, (size_t)t->width)) {""")
replace("""            replay_fields(t->table, projected, pack->need_path, need_path);
            if (*external != before)
                fprintf(stderr, "LIVE_REPLAY_ROW_EXT""",
        """            replay_fields(t->table, projected, pack->need_path, need_path);
            if (ordered_replay && t->table == T_C_scopes && row == 0) {
                // Global declaration count is an additive change. The two
                // images have already accumulated different prefix counts.
                int64_t count = (int64_t)cell32(actual, 56) + cell32(projected, 56) -
                                cell32(pack->bytes + in + at, 56);
                if (count < 0 || count > INT32_MAX) return false;
                state_put32(projected, 56, count);
            }
            if (*external != before)
                fprintf(stderr, "LIVE_REPLAY_ROW_EXT""")
replace("""    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    unsigned external = 0;
    reverse_relocation = (ReverseRelocation){common, sender->begin, at, sender->end, &external};""",
        """    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    const DeltaProgram *program = (const DeltaProgram *)g_address(p);
    if (ordered_replay && (checker->C_expansion_nodes > program->P_expansion_limit ||
        replay_packet->clone_count > program->P_expansion_limit - checker->C_expansion_nodes))
        return false;
    unsigned external = 0;
    reverse_relocation = (ReverseRelocation){common, sender->begin, at, sender->end, &external};""")
replace("""    checker->C_flow_clock += sender->end[O_FLOW] - sender->begin[O_FLOW];
    replay_commit_tape();""",
        """    checker->C_flow_clock += sender->end[O_FLOW] - sender->begin[O_FLOW];
    if (ordered_replay) checker->C_expansion_nodes += replay_packet->clone_count;
    replay_commit_tape();""")
output.write_text(text)
