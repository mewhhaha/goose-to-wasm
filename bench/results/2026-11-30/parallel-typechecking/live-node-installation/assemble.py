#!/usr/bin/env python3
"""Install compact worker node edits into a trial image at the ordered call."""
import argparse
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('packet_compiler', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
source = args.packet_compiler.read_text()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f'expected one anchor, found {source.count(old)} for {old!r}')
    source = source.replace(old, new, 1)


def before(point, addition):
    replace(point, addition + point)


def after(point, addition):
    replace(point, point + addition)


def read(name):
    return (HERE / name).read_text()


def replace_pattern(pattern, replacement):
    global source
    source, count = re.subn(pattern, replacement, source)
    if count != 1:
        raise ValueError(f'expected one match for {pattern!r}, found {count}')


replace_pattern(r'(static void report_alias\()', r'static OwnedMap native_maps[O_COUNT];\n\1')
replace('    free(m->alias);\n}', '}')
replace_pattern(r'    OwnedMap maps\[O_COUNT\];\n    for[^\n]*?\s+maps\[i\]\s*=\s*alias_domain\(i,\s*pairs,\s*count\);',
                '    for (int i = 0; i < O_COUNT; i++)\n        native_maps[i] = alias_domain(i, pairs, count);')
replace_pattern(r'report_alias\(i,\s*&maps\[i\]\);', 'report_alias(i, &native_maps[i]);')
after('static void native_owner_close(void) {\n', '''
    for (int i = 0; i < O_COUNT; i++) {
        free(native_maps[i].alias);
        native_maps[i].alias = NULL;
    }
''')

after('    size_t bytes, dirty_pages, changed_rows, faults;\n', '    size_t node_tags;\n')
before('static void native_start(GRef p_ref, GRef c_ref) {', read('node-schema.c') + '\n')
after('    if (!getenv("GOOSE_NATIVE_PUBLICATION")) return;\n',
      '    pack_live_nodes = getenv("GOOSE_NATIVE_NODE_MERGE") != NULL;\n')
replace('static void sparse_node_record(const uint8_t *old, const uint8_t *worker) {',
        'static void sparse_node_record(const uint8_t *old, const uint8_t *worker, bool typed) {')
replace('    if ((mask & (1U << NODE_AUX)) && !(mask & (1U << NODE_KIND))) {', '''
    if (typed) {
        LiveNode row;
        memcpy(&row, worker, sizeof row);
        uint8_t tag = live_node_tags(&row);
        if (tag & TAG_NODE_SYMBOL) mask |= LF_NODE_SYMBOL;
        if (tag & TAG_QUALIFIER) mask |= LF_QUALIFIER;
        if (mask & (1U << LF_AUX)) record[next++] = (tag & TAG_TYPE_AUX) != 0;
    } else if ((mask & (1U << NODE_AUX)) && !(mask & (1U << NODE_KIND))) {''')
replace('                    sparse_node_record(original, current);',
        '                    sparse_node_record(original, current, pack_live_nodes && i == T_P_nodes);')
after('    memcpy(&native_shared->c, c, sizeof *c);\n', '''
    if (pack_live_nodes) {
        publish_nodes = owner_table(p_ref, c_ref, T_P_nodes);
        publish_types = owner_table(p_ref, c_ref, T_P_types);
    }
''')
before('    native_shared->dirty_pages = (size_t)sparse_dirty;', '''
    if (pack_live_nodes) {
        native_shared->node_tags = native_shared->bytes;
        for (int64_t i = sparse_before[T_P_nodes].array.len; i < publish_nodes.len; i++) {
            LiveNode row;
            memcpy(&row, owner_row(publish_nodes, i, sizeof row), sizeof row);
            uint8_t tags = live_node_tags(&row);
            sparse_copy(&tags, sizeof tags);
        }
    }
''')
before('static void report_packet(void) {', read('refine.c') + '\n' + read('merge.c') + '\n')
after('            report_packet();\n', '            live_project_nodes(p, c);\n')
after('        look_check(base, p, c, target, check, &look_state.serial);\n',
      '        live_verify_nodes(p, c);\n')
args.output.write_text(source)
