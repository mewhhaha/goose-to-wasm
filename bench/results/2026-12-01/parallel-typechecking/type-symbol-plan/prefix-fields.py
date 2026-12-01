#!/usr/bin/env python3
"""Relocate only the fields changed by the worker's inherited node patch."""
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


point = "static void stage_node_patches(GRef p, GRef c) {"
replace(point, Path(__file__).with_name("prefix-fields.c").read_text() + "\n" + point)
mark = "    size_t conflicts[LF_COUNT] = {0};"
replace(mark, mark + """
    size_t unmapped[LF_COUNT] = {0};
    const bool field_merge = getenv("GOOSE_NATIVE_ALLOC_PROJECT_PREFIX_FIELDS") != NULL;""")
replace(
    """            if (!translate_projected_node((uint8_t *)&worker, build_node_tags[tag]) ||
                !translate_projected_node((uint8_t *)&base, live_node_tags(&base))) {
                missing++;
                continue;
            }
            mapped++;
            BuildNodePatch patch = {.id = id};
            const int conflict = merge_build_node(&patch.merged, &worker, &base,
                                                  owner_row(coordinator, id, width));""",
    """            BuildNodePatch patch = {.id = id};
            const uint8_t *current = owner_row(coordinator, id, width);
            const uint8_t tags = build_node_tags[tag];
            int conflict;
            if (field_merge) {
                conflict = merge_build_node_fields(&patch.merged, &worker, &base, tags, current, unmapped);
            } else if (translate_projected_node((uint8_t *)&worker, tags) &&
                       translate_projected_node((uint8_t *)&base, live_node_tags(&base))) {
                conflict = merge_build_node(&patch.merged, &worker, &base, current);
            } else {
                conflict = -2;
            }
            if (conflict == -2) {
                missing++;
                continue;
            }
            mapped++;""",
)
mark = '    fprintf(stderr, "LIVE_BUILD_NODE_MERGE_STAGE %zu %zu %zu %zu\\n",'
replace(mark, """    if (field_merge) {
        for (size_t f = 0; f < LF_COUNT; ++f)
            if (unmapped[f]) fprintf(stderr, "LIVE_BUILD_NODE_MERGE_UNMAPPED %zu %zu\\n", f, unmapped[f]);
    }
""" + mark)
args.output.write_text(source)
