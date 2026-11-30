#!/usr/bin/env python3
"""Track writes to existing Program.nodes rows and publish that journal."""
import argparse
from pathlib import Path
import re

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
p.add_argument('--direct-only', action='store_true')
args = p.parse_args()
source = args.source.read_text()
here = Path(__file__).resolve().parent


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


first_kind = 17 if args.direct_only else 4
point = f'static GS_INLINE void g_store_{first_kind}(GRef p,g_t{first_kind} v)' + (
    '{memcpy(g_address(p),&v,sizeof v);}')
replace(point, (here / 'node-stores.c').read_text() + '\n' + point)
for kind in ((17,) if args.direct_only else (4, 5, 17)):
    for suffix, accessor in (('', 'g_address'), ('_nn', 'g_ptr')):
        old = f'static GS_INLINE void g_store{suffix}_{kind}(GRef p,g_t{kind} v)' + (
            '{memcpy(' + accessor + '(p),&v,sizeof v);}')
        new = ('{memcpy(node_write_ptr(p),&v,sizeof v);}' if suffix or args.direct_only else
               '{if (!p) g_panic("null reference");memcpy(node_write_ptr(p),&v,sizeof v);}')
        replace(old, old[:old.index('{')] + new)

source, count = re.subn(r'(\(\(g_t17\*\))g_ptr\(', r'\1node_write_ptr(', source)
assert count > 600, count

replace('    size_t node_tags, syntax_tags;',
        '    size_t node_tags, syntax_tags, node_journal_entries, node_journal_changes;')
replace('static void native_track(void) {', '''static int node_journal_mode;
static void node_journal_start(const SparseBefore *table);

static void native_track(void) {''')
replace('    if (!native_shared) return;\n    if (!split_prefix) close(native_signals[0]);',
        '''    if (!native_shared) return;
    const char *journal = getenv("GOOSE_NATIVE_NODE_JOURNAL");
    if (journal) {
        node_journal_mode = !strcmp(journal, "on") ? 1 : !strcmp(journal, "audit") ? 2 : 0;
        SPARSE_REQUIRE(node_journal_mode && !kernel_dirty_pages);
    }
    if (!split_prefix) close(native_signals[0]);''')
replace('        if (!t->watch) continue;\n        uintptr_t begin = (uintptr_t)t->array.data;',
        '''        if (!t->watch) continue;
        if (node_journal_mode && i == T_P_nodes) {
            node_journal_start(t);
            if (node_journal_mode == 1) continue;
        }
        uintptr_t begin = (uintptr_t)t->array.data;''')
point = 'static void native_finish(GRef p_ref, GRef c_ref) {'
replace(point, (here / 'journal-packet.c').read_text().replace('static int node_journal_mode;\n\n', '', 1) +
        '\n' + point)
replace('''        for (uintptr_t page = before->first; page < before->limit; page += native_page) {''',
        '''        if (node_journal_mode == 1 && i == T_P_nodes)
            node_journal_pack(array, before, diff);
        for (uintptr_t page = before->first; page < before->limit; page += native_page) {''')
replace('''                if (memcmp(original, current, width) == 0) continue;''',
        '''                if (memcmp(original, current, width) == 0) continue;
                if (node_journal_mode == 2 && i == T_P_nodes)
                    node_journal_audit(row, original);''')
replace('''        if (policy == SPARSE_ROWS) {
            diff->appended = native_shared->bytes;''',
        '''        if (node_journal_mode == 2 && i == T_P_nodes) {
            native_shared->node_journal_entries = node_journal_count;
            native_shared->node_journal_changes = diff->count;
        }
        if (policy == SPARSE_ROWS) {
            diff->appended = native_shared->bytes;''')
replace('static void report_packet(void) {',
        '''static void report_packet(void) {
    if (native_shared->node_journal_entries)
        fprintf(stderr, "NATIVE_NODE_JOURNAL %zu %zu\\n",
                native_shared->node_journal_entries, native_shared->node_journal_changes);''')
# The worker hides diagnostics in the split modes. Retain the first failed
# audit row in the shared header until the coordinator reports its fallback.
replace('    size_t node_tags, syntax_tags, node_journal_entries, node_journal_changes;',
        '    size_t node_tags, syntax_tags, node_journal_entries, node_journal_changes;\n'
        '    size_t node_journal_miss; bool node_journal_wrong_old;')
replace('        _exit(88);',
        '''        native_shared->node_journal_miss = row + 1;
        native_shared->node_journal_wrong_old = (word & bit) != 0;
        _exit(88);''')
replace('''            fprintf(stderr, "NATIVE_WORKER_REJECTED %d %d\\n",''',
        '''            if (native_shared && native_shared->node_journal_miss)
                fprintf(stderr, "NATIVE_JOURNAL_AUDIT_FAILURE %zu %u\\n",
                        native_shared->node_journal_miss - 1, native_shared->node_journal_wrong_old);
            fprintf(stderr, "NATIVE_WORKER_REJECTED %d %d\\n",''')
args.output.write_text(source)
