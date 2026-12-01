#!/usr/bin/env python3
"""Attribute checker scratch rows to their append sites during body checks."""
from pathlib import Path
import re
import sys


source, output = map(Path, sys.argv[1:])
lines = source.read_text().splitlines(keepends=True)
entry = re.compile(r'^G_L(\d+) .* g_fn\1\(int64_t g_base,.*\) \{')
call = re.compile(r'^(g_fn(46663|61002)\(g_base\+\d+,)(g_v\d+),')
owner = None
profile_rows = 0
for index, text in enumerate(lines):
    start = entry.match(text)
    if start:
        owner = int(start[1])
    site = call.match(text)
    if site:
        assert owner is not None
        profile_rows += 1
        lines[index] = (f'scratch_record({site[3]}, {owner}, {index+1}, {site[2]});\n' + text)
assert profile_rows > 20
text = ''.join(lines)
declaration = 'G_L46663 g_t0 g_fn46663(int64_t g_base,g_t1515 g_s7976,g_t1518 g_s7977,g_t5 g_s7978);'
assert text.count(declaration) == 1
text = text.replace(declaration, 'static void scratch_record(GRef c, int owner, int site, int kind);\n' + declaration)
location = 'static void effect_receipts_start(void) {'
assert text.count(location) == 1
text = text.replace(location, r'''static void scratch_record(GRef c, int owner, int site, int kind) {
    if (effect_focus < 0 || !engine_join || engine_done) return;
    int64_t fn = ((const DeltaChecker *)g_address(c))->C_function_node;
    char line[160];
    int len = snprintf(line, sizeof line, "LIVE_ENGINE_LANE_SCRATCH %d %" PRId64
                       " %" PRId64 " %d %d %d\n", engine_side, effect_focus, fn, owner, site, kind);
    SPARSE_REQUIRE(len > 0 && (size_t)len < sizeof line &&
                   write(STDERR_FILENO, line, (size_t)len) == len);
}
''' + location)
output.write_text(text)
