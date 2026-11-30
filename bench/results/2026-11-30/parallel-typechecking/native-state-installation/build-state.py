#!/usr/bin/env python3
"""Add durable checker-table installation to the live node projection."""
import argparse
from pathlib import Path

HERE = Path(__file__).resolve().parent
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('node_compiler', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.node_compiler.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


def before(point, text):
    replace(point, text + point)


def after(point, text):
    replace(point, point + text)


def load(name):
    return (HERE / name).read_text()


replace('    size_t node_tags;', '    size_t node_tags, syntax_tags;')
after('    [T_P_text]=1,[T_P_tokens]=1,', '[T_P_token_columns]=1,')
replace('static bool pack_live_nodes;', 'static bool pack_live_nodes;\nstatic int install_mode;')
after('    pack_live_nodes = getenv("GOOSE_NATIVE_NODE_MERGE") != NULL;\n', '''
    const char *mode = getenv("GOOSE_NATIVE_STATE");
    if (mode) {
        install_mode = !strcmp(mode, "trial") ? 1 : !strcmp(mode, "install") ? 2 : 0;
        SPARSE_REQUIRE(install_mode && pack_live_nodes && getenv("GOOSE_NATIVE_OWNERSHIP"));
    }
''')
replace('pack_live_nodes && i == T_P_nodes);',
        'pack_live_nodes && (i == T_P_nodes || (install_mode && i == T_C_syntax_nodes)));')
before('    native_shared->dirty_pages = (size_t)sparse_dirty;', '''
    native_shared->syntax_tags = native_shared->bytes;
    if (install_mode) {
        OwnerRows syntax = owner_table(p_ref, c_ref, T_C_syntax_nodes);
        for (int64_t i = sparse_before[T_C_syntax_nodes].array.len; i < syntax.len; i++) {
            LiveNode row;
            memcpy(&row, owner_row(syntax, i, sizeof row), sizeof row);
            uint8_t tags = live_node_tags(&row);
            sparse_copy(&tags, sizeof tags);
        }
    }
''')
before('static void live_finish_node_maps(', 'static bool map_complete[O_COUNT];\n')
after('        if (needed[i] == O_NODES)\n            *node_len = next;\n',
      '        map_complete[needed[i]] = true;\n')
before('static LiveNode *live_projected;', '\n'.join(
       load(name) for name in ('state-core.c', 'state-indexes.c', 'state-edges.c')) + '\n')
before('static void live_project_nodes(', 'static void state_before_nodes(void);\n')
before('static void report_packet(void)', load('state-join.c') + '\n')
after('    live_finish_node_maps(p, c, &live_projected_len);\n', '    state_before_nodes();\n')
start = source.index('    live_projected = malloc')
end = source.index('    uint64_t t2', start)
replace(source[start:end], '''
    if (install_mode == 2) {
        live_projected = (LiveNode *)state_size(T_P_nodes, 64, live_projected_len).data;
    } else {
        live_projected = malloc((size_t)live_projected_len * sizeof *live_projected);
        SPARSE_REQUIRE(live_projected != NULL);
        memcpy(live_projected, prior.data, (size_t)prior.len * sizeof *live_projected);
    }
''')
replace('native_shared->bytes - native_shared->node_tags',
        'native_shared->syntax_tags - native_shared->node_tags')
replace('            live_project_nodes(p, c);',
        '            state_begin(p, c);\n            live_project_nodes(p, c);\n            state_project();')
replace('        look_check(base, p, c, target, check, &look_state.serial);\n        live_verify_nodes(p, c);',
        '''        if (install_mode != 2) {
            look_check(base, p, c, target, check, &look_state.serial);
            live_verify_nodes(p, c);
            state_verify(p, c);
        } else {
            fprintf(stderr, "LIVE_STATE_INSTALLED\\n");
        }''')
replace('        look_print("SERIAL", &look_state.serial);',
        '        if (install_mode != 2) look_print("SERIAL", &look_state.serial);')
args.output.write_text(source)
