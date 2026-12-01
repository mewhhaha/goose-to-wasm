#!/usr/bin/env python3
"""Compare parsed namespace tokens and lexical scope IDs in Blot2."""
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


point = "static int merge_build_node_fields(LiveNode *out,"
replace(point, Path(__file__).with_name("namespace.c").read_text() + "\n" + point)
replace(
    """        const int from_domain = build_reference_domain(field, base_tags);
        const int into_domain = build_reference_domain(field, worker_tags);""",
    """        const int from_domain = field == LF_SCOPE ? node_scope_domain(base, base_tags, true) :
                                build_reference_domain(field, base_tags);
        const int into_domain = field == LF_SCOPE ? node_scope_domain(worker, worker_tags, false) :
                                build_reference_domain(field, worker_tags);""",
)
point = '    const bool field_merge = getenv("GOOSE_NATIVE_ALLOC_PROJECT_PREFIX_FIELDS") != NULL;'
replace(point, point + """
    rebase_parse_namespace = getenv("GOOSE_NATIVE_ALLOC_SCOPE_NAMESPACE") != NULL;
    build_namespace_tokens = owner_table(p, c, T_P_tokens);
""")
point = "    if (field_merge) {\n        for (size_t f = 0; f < LF_COUNT; ++f)"
replace(point, """    if (field_merge) {
        fprintf(stderr, "LIVE_BUILD_SCOPE_SUMMARY %zu %zu %zu\\n",
                namespace_samples, namespace_rebased[1], namespace_rebased[0]);
        for (size_t f = 0; f < LF_COUNT; ++f)""")
args.output.write_text(source)
