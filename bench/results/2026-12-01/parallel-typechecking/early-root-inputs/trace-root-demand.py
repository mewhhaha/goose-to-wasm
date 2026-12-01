#!/usr/bin/env python3
"""Locate consumers of the initOpen root list across checker workers."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    if source.count(needle) != 1:
        raise ValueError(f'expected one match for {needle}')
    source = source.replace(needle, replacement)


replace('static void pull_prepare_prefix(GRef c, int64_t value);',
        'static void pull_prepare_prefix(GRef c, int64_t value);\n'
        'static void trace_init_root_read(GRef c, int64_t value);')
replace('if (g_s8110 == -3322) pull_prepare_prefix(g_s8109, g_s8110);',
        '''if (g_s8110 == -3322) pull_prepare_prefix(g_s8109, g_s8110);
if (g_s8110 == -9286) trace_init_root_read(g_s8109, g_s8110);''')
replace('static bool root_transferred;',
        '''static bool root_transferred;
static bool trace_init_root_demand;
static void trace_init_root_access(GRef c, const char *event, int64_t value) {
    if (!trace_init_root_demand || !root_input || value != -root_input->symbol - 10) return;
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    fprintf(stderr, "LIVE_INIT_ROOT_ACCESS %s %d %d %d %" PRId64 " %" PRIu64 "\\n",
            event, owned_side, stream_stage, stream_target == 1028544, checker->C_function_node, delta_ns());
}
static void trace_init_root_read(GRef c, int64_t value) {
    trace_init_root_access(c, "read", value);
}''')
replace('    if (!option) return;\n    independent_complete =',
        '''    if (!option) return;
    trace_init_root_demand = getenv("GOOSE_NATIVE_INIT_ROOT_TRACE") != NULL;
    independent_complete =''')
replace('    publish_live_prepare_input(c, value, head);',
        '''    if (value == -9286) trace_init_root_access(c, "write", value);
    publish_live_prepare_input(c, value, head);''')
replace('        receive_root_input();\n        root_transferred = true;',
        '''        trace_init_root_access(checkpoint_checker, "boundary", -root_input->symbol - 10);
        receive_root_input();
        root_transferred = true;''')
args.output.write_text(source)
