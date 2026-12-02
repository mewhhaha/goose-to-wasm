#!/usr/bin/env python3
"""Add a bounded effect receipt to the instrumented early Blot2 worker schedule."""
from pathlib import Path
import sys


template, extension, output = map(Path, sys.argv[1:])
source = template.read_text()


def replace_once(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


shape = "G_L143868 g_t1 g_fn143868(int64_t g_base,g_t354 g_s9510,g_t1515 g_s9511,g_t5 g_s9512) {"
start = source.index(shape)
stop = source.index("#endif", start)
original_shape = source[start:stop]
assert original_shape.count("if(g_v6) {\ng_t5 g_v82=g_s9512;") == 1
patched_shape = original_shape.replace(
    "if(g_v6) {\ng_t5 g_v82=g_s9512;",
    "if(g_v6 && !effect_receipt_return_shape) {\ng_t5 g_v82=g_s9512;",
)
source = (source[:start] + "static bool effect_receipt_return_shape;\n" +
          patched_shape + source[stop:])

replace_once(
    'static bool sibling_project_packet(int64_t, int64_t *, int64_t);\n',
    '''static bool sibling_project_packet(int64_t, int64_t *, int64_t);
static const int64_t effect_receipt_magic;
''',
)
replace_once(
    '    if (route > PEER_SLOTS) {\n        bool valid = sibling_project_packet(route, output.data, len);',
    '''    if (route > PEER_SLOTS) {
        if (len && slot->result.words[0] == effect_receipt_magic)
            return sibling_body_install ? len : 0;
        bool valid = sibling_project_packet(route, output.data, len);''',
)
insertion = 'static g_t1 sibling_install_result(int64_t base, GRef p, GRef c, int64_t fn, int64_t route) {'
replace_once(insertion, '''static bool effect_receipt_selected(int64_t);
static void effect_receipt_publish(int64_t, GRef, GRef, int64_t, int64_t, int64_t, int64_t);
static g_t1 effect_receipt_install(int64_t, GRef, GRef, int64_t, int64_t);

''' + insertion)
replace_once(
    '''    if (route <= PEER_SLOTS) return g_fn144292(base, p, c, fn, route);
    const uint8_t *node = owner_row(owner_table(p, c, T_P_nodes), fn, 64);''',
    '''    const uint8_t *node = owner_row(owner_table(p, c, T_P_nodes), fn, 64);
    const bool extended = effect_receipt_selected(cell32(node, 20));
    if (route <= PEER_SLOTS)
        return extended ? effect_receipt_install(base, p, c, fn, route) :
                          g_fn144292(base, p, c, fn, route);''',
)
replace_once(
    '    g_t1 ready = g_fn144292(base, p, c, fn, route);\n    sibling_shape_node',
    '''    g_t1 ready = extended ? effect_receipt_install(base, p, c, fn, route) :
                            g_fn144292(base, p, c, fn, route);
    sibling_shape_node''',
)
replace_once(
    '''    g_fn144222(base, p, c, fn, diagnostics, warnings, route);
    if (route > 0) trace_sibling_roots(p, c, fn, route, peer_slot(route)->result.reason);''',
    '''    if (route > 0 &&
        effect_receipt_selected(cell32(owner_row(owner_table(p, c, T_P_nodes), fn, 64), 20))) {
        effect_receipt_publish(base, p, c, fn, diagnostics, warnings, route);
    } else {
        g_fn144222(base, p, c, fn, diagnostics, warnings, route);
        if (route > 0)
            trace_sibling_roots(p, c, fn, route, peer_slot(route)->result.reason);
    }''',
)
insertion = 'static bool frontier_alias_declaration(const FrontierSymbol *key) {'
replace_once(insertion, extension.read_text() + '\n' + insertion)
output.write_text(source)
