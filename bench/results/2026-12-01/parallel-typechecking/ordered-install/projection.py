#!/usr/bin/env python3
"""Stage durable direct-worker rows for comparison at the ordered boundary."""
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


# Clock stamps are a scalar namespace and have no owner table.
replace("O_INTERVAL, O_SYNTAX, O_ENVS, O_EXTRAS, O_EDGES,\n};\nstatic size_t plan_domain_count",
        "O_INTERVAL, O_SYNTAX, O_ENVS, O_EXTRAS, O_EDGES, O_FLOW,\n};\nstatic size_t plan_domain_count")
replace("const int64_t cut = build_meta->cut[own_table[domain]];\n    if (id < cut)",
        "const int64_t cut = domain == O_FLOW ? build_prefix_length[O_FLOW] : build_meta->cut[own_table[domain]];\n    if (id < cut)")
replace("map->cut = build_meta->cut[own_table[d]];",
        "map->cut = d == O_FLOW ? build_prefix_length[O_FLOW] : build_meta->cut[own_table[d]];")
replace("if (plan_domain_count == DELTA_COUNT(plan_domains)) stage_plain_projections(p, c);",
        "if (plan_domain_count == DELTA_COUNT(plan_domains) || plan_domain_count + 1 == DELTA_COUNT(plan_domains)) stage_plain_projections(p, c);")
replace('if (getenv("GOOSE_NATIVE_ALLOC_ALL_DOMAINS"))\n        plan_domain_count = DELTA_COUNT(plan_domains);',
        'if (getenv("GOOSE_NATIVE_ALLOC_ALL_DOMAINS"))\n        plan_domain_count = DELTA_COUNT(plan_domains) - !getenv("GOOSE_NATIVE_DIRECT_PREFIX");')
replace("    case T_C_syntax_lookup:\n", "    case T_C_reparse_body_tok:\n    case T_C_syntax_lookup:\n")
replace("static int64_t lease_begin_native(int64_t base, GRef p, GRef c, int64_t node, int64_t target,\n",
        Path(__file__).with_name("projection.c").read_text() + "\n" +
        "static int64_t lease_begin_native(int64_t base, GRef p, GRef c, int64_t node, int64_t target,\n")
replace("        if (direct_inventory_active) direct_inventory_report(p, c);",
        "        if (direct_inventory_active) direct_inventory_report(p, c);\n"
        "        if (direct_rows_staged) compare_direct_rows(p, c);")
replace("            direct_inventory_begin(p, c);",
        "            direct_inventory_begin(p, c);\n"
        '        if (getenv("GOOSE_NATIVE_DIRECT_PREFIX") && allocation_plan_ready)\n'
        "            prepare_direct_rows(p, c);")
args.output.write_text(source)
