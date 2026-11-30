#!/usr/bin/env python3
"""Use concrete checked nodes to refine the event-based relocation maps."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('input', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.input.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


point = 'typedef struct {\n    OwnedTape side[SIDES];'
replace(point, '''enum { OWN_ANCHORS = 262144 };
typedef struct {
    uint32_t node;
    int32_t kind, token, old[3], value[3];
    unsigned changed;
} NodeAnchor;
static bool capture_node_anchors;

''' + point + '''
    NodeAnchor anchor[OWN_ANCHORS];
    size_t anchors;''')
point = '    owner_direct = getenv("GOOSE_NATIVE_TRACE_DIRECT") != NULL;'
replace(point, point + '\n    capture_node_anchors = getenv("GOOSE_NATIVE_NODE_ANCHORS") != NULL;')
point = 'static void sparse_node_record(const uint8_t *old, const uint8_t *worker, bool typed) {'
replace(point, '''static void capture_node_anchor(uint32_t index, const LiveNode *prior, const LiveNode *row,
                                uint8_t tags);
static void sparse_node_record(const uint8_t *old, const uint8_t *worker, bool typed,
                               size_t table, uint32_t index) {''')
point = '        uint8_t tag = live_node_tags(&row);'
replace(point, point + '''
        if (table == T_P_nodes && capture_node_anchors) {
            LiveNode prior;
            memcpy(&prior, old, sizeof prior);
            capture_node_anchor(index, &prior, &row, tag);
        }''')
point = '                    sparse_node_record(original, current, pack_live_nodes && (i == T_P_nodes || (install_mode && i == T_C_syntax_nodes)));'
replace(point, point[:-2] + ', i, index);')
point = 'static bool map_complete[O_COUNT];'
replace(point, Path(__file__).with_name('anchors.c').read_text() + '\n' + point)
point = '    bool *types_used = live_prior_usage(&native_maps[O_TYPES]);'
replace(point, '    refine_node_anchors(p, c);\n' + point)
# The format index is lazy. Retain the predecessor's current frontier.
start = source.index('static bool state_is_format_symbol(')
end = source.index('static void state_spec_index(void)', start)
source = source[:start] + source[end:]
replace('    state_format_index(c);\n', '')
args.output.write_text(source)
