#!/usr/bin/env python3
"""Identify which checker operation first needs the live prefix."""
import argparse
from pathlib import Path
import re

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()

first = 'static void trace_init_root_read(GRef c, int64_t value);'
assert source.count(first) == 1
source = source.replace(first, first + '\nstatic void trace_prefix_op(GRef c, int64_t value, int64_t caller);')
first = 'static void prepare_root_watch(GRef c, int64_t value, int64_t head) {'
assert source.count(first) == 1
source = source.replace(first, r'''static void trace_prefix_op(GRef c, int64_t value, int64_t caller) {
    if (!trace_init_root_demand || !prepare_symbol_enabled || prepare_donor ||
        owned_side != WORKER || stream_stage != 1 || prepare_symbol_prefix < 0 ||
        installed_prepare_prefix) return;
    const int64_t head = prepare_root_head(c, value);
    if (value != -3322 && (head < prepare_symbol_prefix ||
                           head >= prepare_symbol_prefix + PREFIX_LENGTH)) return;
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    fprintf(stderr, "LIVE_PREFIX_OP %" PRId64 " %" PRId64 " %" PRId64
            " %" PRId64 " %" PRIu64 "\n", caller, checker->C_function_node, value, head, delta_ns());
}
''' + first)
func = re.compile(r'^G_L(\d+)\s.*\{$')
call = re.compile(r'^g_v\d+=g_fn52141\(g_base\+\d+,(g_v\d+),(g_v\d+)\);$')
owner = None
out = []
calls = 0
for line in source.splitlines(keepends=True):
    match = func.match(line)
    if match:
        owner = int(match[1])
    match = call.match(line)
    if match:
        calls += 1
        context, value = match.groups()
        out.append(f'trace_prefix_op({context}, {value}, {owner});\n')
    out.append(line)
assert calls == 9, calls
args.output.write_text(''.join(out))
