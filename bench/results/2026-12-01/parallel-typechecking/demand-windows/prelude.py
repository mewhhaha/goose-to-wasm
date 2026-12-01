#!/usr/bin/env python3
"""Carry ordered prerequisites and derived format lookup into complete."""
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


point = "    look_check(base, p, c, demand_body(), check, &work);"
replace(point, """    if (direct_build_mode && build_meta) {
        build_meta->worker_frame = owner_table(p, c, T_C_need_frames).len;
        build_meta->worker_path = ((const DeltaChecker *)g_address(c))->C_need_path;
    }
""" + point)

# check_record_writable_use keeps the earliest token once set.
point = "                } else if (memcmp(into + off, later + off, bytes)) {"
replace(point, """                } else if (table == T_C_variables && off == 36 &&
                           cell64(into, off) >= 0 && cell64(later, off) >= 0) {
                    /* The ordered prefix already recorded the first borrow. */
""" + point)

point = "        return translate_projected_node(row, live_node_tags(&node));"
replace(point, """        uint8_t tags = live_node_tags(&node);
        if (node_scope_domain(&node, tags, false) == O_TOKENS)
            tags |= TAG_MEMBER_NAMESPACE;
        if (translate_projected_node(row, tags)) return true;
        fprintf(stderr, "LIVE_DIRECT_SYNTAX_REJECT %d %d %d %d %d %d %u\\n",
                node.kind, node.token, node.scope, node.symbol, node.type, node.aux, tags);
        return false;""")
point = "static bool direct_indexes_staged;"
replace(point, Path(__file__).with_name("prelude.c").read_text() + "\n" + point)
replace("    direct_program.P_ident_count = build_text.count;",
        """    direct_program.P_ident_count = build_text.count;
    ok &= direct_stage_formats(p, c, &direct_checker);""")
replace("C(effect_table_used); C(flow_clock); C(expansion_nodes);\n    C(list_first);",
        "C(effect_table_used); C(flow_clock); C(expansion_nodes); C(format_symbol_scan);\n    C(list_first);")
replace("    checker->C_expansion_nodes = expansion;",
        "    checker->C_expansion_nodes = expansion;\n    checker->C_format_symbol_scan = direct_checker.C_format_symbol_scan;")
point = "    const bool scratch_same = direct_active_scratch(p, c, signatures) &&"
replace(point, """    if (!checker_same) {
        for (size_t i = 0; i < sizeof previous; i++)
            if (((uint8_t *)&previous)[i] != ((const uint8_t *)next)[i])
                fprintf(stderr, "LIVE_DIRECT_WORKER_SCALAR %zu %u %u\\n", i,
                        ((uint8_t *)&previous)[i], ((const uint8_t *)next)[i]);
    }
""" + point)
point = "        if (direct_inventory_active && projected_expansion >= 0) {"
replace(point, """        if (direct_inventory_active && direct_indexes_staged)
            fprintf(stderr, "LIVE_DIRECT_FORMAT_COMPARE %" PRId64 " %" PRId64 "\\n",
                    direct_checker.C_format_symbol_scan,
                    ((const DeltaChecker *)g_address(c))->C_format_symbol_scan);
""" + point)
args.output.write_text(source)
