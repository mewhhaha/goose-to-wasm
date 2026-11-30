#!/usr/bin/env python3
"""Keep coordinator writes in private memory until the ordered node handoff."""
import argparse
from pathlib import Path
import re

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()
here = Path(__file__).resolve().parent


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


point = 'static GS_INLINE g_t4 g_load_4(GRef p) {'
replace(point, (here / 'private-nodes.c').read_text() + '\n' + point)
for kind in (4, 5, 17):
    for suffix, accessor in (('', 'g_address'), ('_nn', 'g_ptr')):
        old = f'static GS_INLINE g_t{kind} g_load{suffix}_{kind}(GRef p) ' + (
            '{g_t' + str(kind) + ' v; memcpy(&v,' + accessor + '(p),sizeof v); return v;}')
        check = '' if suffix else 'if (!p) g_panic("null reference"); '
        replace(old, old.replace(accessor + '(p)', 'node_overlay_read(p)').replace('{g_t', '{' + check + 'g_t'))
replace('    return g_ptr(ref);\n}\n\nstatic GS_INLINE void g_store_4',
        '    return node_overlay_write(ref);\n}\n\nstatic GS_INLINE void g_store_4')
source, count = re.subn(r'(\(\(const g_t17\*\))g_ptr\(', r'\1node_overlay_read(', source)
assert count > 600, count

point = 'static void join_suffix_end(void) {'
replace(point, (here / 'overlay-runtime.c').read_text() + '\n' + point + '\n    node_overlay_flush();')
replace('    memcpy(&result, array.data + (size_t)target * sizeof result, sizeof result);',
        '    GRef row = g_ref(array.data + (size_t)target * sizeof result);\n'
        '    memcpy(&result, node_overlay_read(row), sizeof result);')
replace('        native_detach();\n        look_check',
        '        native_detach();\n        if (native_shared) node_overlay_start(&sparse_before[T_P_nodes]);\n        look_check')
replace('        bool matched = native_owner_demand(p, c);',
        '''        bool waited = node_overlay_bytes != 0;
        int status = 0;
        if (waited) {
            status = node_overlay_wait(look_state.pid);
            node_overlay_flush();
        }
        bool matched = native_owner_demand(p, c);''')
replace('''        if (!matched) {
            int status;
            pid_t worker;
            do { worker = waitpid(look_state.pid, &status, 0); } while (worker < 0 && errno == EINTR);
            assert(worker == look_state.pid);''',
        '''        if (!matched) {
            if (!waited) status = node_overlay_wait(look_state.pid);''')
replace('''        owner_stop();
        int status;
        pid_t got;
        do { got = waitpid(look_state.pid, &status, 0); } while(got < 0 && errno == EINTR);
        if (got < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();''',
        '''        owner_stop();
        if (!waited) status = node_overlay_wait(look_state.pid);
        if (!WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();''')
args.output.write_text(source)
