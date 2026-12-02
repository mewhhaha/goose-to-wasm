#!/usr/bin/env python3
"""Keep inherited checked fields private through packet encoding."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
value = source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


# The owner seal computes structural keys before encoding. The three type
# reads use the same direct attributes as the alternate checker graph.
for row, operation in (('node', 'false'), ('slot', 'false'), ('param', 'true')):
    old = f'first_cell32({row}, 48), depth + 1, {operation}'
    new = (f'first_cell32(dense_field((uint8_t *){row}, 48, offsetof(DenseAttributes, type)), 0), '
           f'depth + 1, {operation}')
    if row == 'param':
        old = 'first_cell32(param, 48), 0, true'
        new = ('first_cell32(dense_field((uint8_t *)param, 48, offsetof(DenseAttributes, type)), 0), '
               '0, true')
    replace(old, new)

anchor = 'static void first_pack_worker_table_inner(GRef p_ref, GRef c_ref, size_t i) {'
replace(anchor, 'static bool first_dense_matches(const g_t17 *row, const g_t17 *other);\n' +
        Path(__file__).with_name('pack.c').read_text() + '\n' + anchor)
replace('''    if (!first_pack_complete_node_ranges(i, before, array, policy, diff, page_flags,
                                   validate_flags, &file_pages)) {''',
        '''    if (i == T_P_nodes && dense_node_bytes) first_pack_dense_nodes(before, diff);
    else if (!first_pack_complete_node_ranges(i, before, array, policy, diff, page_flags,
                                        validate_flags, &file_pages)) {''')
replace('''    bool dense = first_owned_side == first_WORKER && first_compile_predecessor &&
                 check == g_fn145270 && combined_first_getenv("GOOSE_NATIVE_DENSE_FIELDS");''',
        '''    const char *layout = first_owned_side == first_WORKER && first_compile_predecessor &&
                         check == g_fn145270 ? combined_first_getenv("GOOSE_NATIVE_DENSE_FIELDS") : NULL;
    bool dense = layout && (!strcmp(layout, "materialize") || !strcmp(layout, "fused"));''')
replace('    if (dense) first_dense_materialize();',
        '    if (dense && !strcmp(layout, "materialize")) first_dense_materialize();')
old = '''    memcpy(&result, array.data + (size_t)target * sizeof result, sizeof result);
    return result;
}'''
# There are two look readers, one for each namespace. Replace the first
# worker's reader, whose scratch can contain the dense columns.
index = value.index('static g_t17 first_look_node(')
end = value.index('\n}', index) + 2
body = value[index:end]
assert old in body
value = value[:index] + body.replace(old, '''    return dense_node_read(array.data + (size_t)target * sizeof result);
}''') + value[end:]
target.write_text(value)
