#!/usr/bin/env python3
"""Resume the future checker with sealed summaries at inherited backedges."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
value = source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


anchor = 'static void frontier_begin(GRef p, GRef c, int64_t call) {'
replace(anchor, Path(__file__).with_name('receipt.c').read_text() + '\n' + anchor)
replace('    if (call != 635492 || !getenv("GOOSE_EARLY_FRONTIER_TRACE")) return;',
        '''    if (call != 635492) return;
    if (getenv("GOOSE_EARLY_FRONTIER_IMPORT")) frontier_receipts_begin();
    if (!frontier_receipts && !getenv("GOOSE_EARLY_FRONTIER_TRACE")) return;''')
replace('''        if (fn == frontier_functions[i])
            frontier_report("RETURN", p, c, fn);''',
        '''        if (fn == frontier_functions[i]) {
            frontier_report("RETURN", p, c, fn);
            frontier_publish(p, c, fn);
        }''')
replace('static bool live_project_nodes(GRef p, GRef c) {', '''static bool frontier_alias(void);
static bool live_project_nodes(GRef p, GRef c) {''')
replace('    if (!alias_payload_root()) {', '''    if (!frontier_alias()) {
        fputs("LIVE_FRONTIER_ALIAS_REJECT\\n", stderr);
        return false;
    }
    if (!alias_payload_root()) {''')
replace('static void cycle_check(GRef p, GRef c, int64_t fn, int backedge);',
        'static int frontier_import(GRef p, GRef c, int64_t fn);\n'
        'static void cycle_check(GRef p, GRef c, int64_t fn, int backedge);')
replace('cycle_check(g_s9538, g_s9539, g_s9540, 1);',
        '''if (frontier_import(g_s9538, g_s9539, g_s9540)) {
    if (g_s17175) g_fn96219(g_base, g_s9538, g_s9539, 2, g_s9540);
    goto g_return;
}
cycle_check(g_s9538, g_s9539, g_s9540, 1);''')
output.write_text(value)
