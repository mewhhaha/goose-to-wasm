#!/usr/bin/env python3
"""Measure table and index costs at the two ordered joins."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('static void state_project(void) {', '''static bool profile_state_parts;
static void merge_part(const char *name, int detail, uint64_t *since) {
    if (!profile_state_parts) return;
    uint64_t now = delta_ns();
    fprintf(stderr, "LIVE_MERGE_PART %d %s %d %" PRIu64 "\\n",
            stream_stage, name, detail, now - *since);
    *since = delta_ns();
}

static void state_project(void) {''')
replace('''    if (!install_mode) return;
    uint64_t start = delta_ns();
    DeltaProgram worker_p''', '''    if (!install_mode) return;
    uint64_t start = delta_ns();
    uint64_t segment = start;
    profile_state_parts = getenv("GOOSE_NATIVE_MERGE_PROFILE") != NULL;
    DeltaProgram worker_p''')
for call in ('state_text()', 'state_merge_plain(T_P_tokens, O_TOKENS)',
             'state_token_intern(p)', 'state_token_columns()', 'state_syntax()',
             'state_scope_count()', 'state_name_index()', 'state_type_index(p)',
             'state_spec_index()', 'state_extra_index(p)', 'state_effect_index(c)'):
    name = call.split('(')[0].removeprefix('state_')
    replace(f'    {call};\n', f'    {call};\n    merge_part("{name}", -1, &segment);\n')
replace('''    for (size_t i = 0; i < sizeof domains / sizeof *domains; i++)
        state_merge_plain(domains[i].table, domains[i].domain);''', '''    for (size_t i = 0; i < sizeof domains / sizeof *domains; i++) {
        state_merge_plain(domains[i].table, domains[i].domain);
        merge_part("rows", domains[i].table, &segment);
    }''')
replace('''    if (node == look_state.demand && look_state.pid > 0) {
        if (checkpoint_span_enabled)''', '''    if (node == look_state.demand && look_state.pid > 0) {
        profile_state_parts = getenv("GOOSE_NATIVE_MERGE_PROFILE") != NULL;
        uint64_t segment = profile_state_parts ? delta_ns() : 0;
        if (checkpoint_span_enabled)''')
replace('''            native_ready();
            report_packet();''', '''            merge_part("ownership", -1, &segment);
            native_ready();
            report_packet();
            merge_part("handoff", -1, &segment);''')
replace('''            live_project_nodes(p, c);
            state_project();
            native_close();''', '''            live_project_nodes(p, c);
            merge_part("node_apply", -1, &segment);
            state_project();
            if (profile_state_parts) segment = delta_ns();
            native_close();
            merge_part("close", -1, &segment);''')
args.output.write_text(s)
