#!/usr/bin/env python3
"""Use the same empty-head mapping with and without a checker worker."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
text = source.read_text()
old = '''    engine_join->launched = delta_ns();
    engine_lifetime_mark("launched");'''
assert text.count(old) == 1
text = text.replace(old, '''    if (getenv("GOOSE_ENGINE_TEMPLATE_COORDINATOR")) template_head_open();
    engine_join->launched = delta_ns();
    engine_lifetime_mark("launched");''')
old = '''        engine_lane_reap();
        engine_lifetime_mark("reaped");
        effect_receipts_finish();'''
assert text.count(old) == 1
text = text.replace(old, '''        engine_lane_reap();
        engine_lifetime_mark("reaped");
        if (template_head_fd >= 0)
            transfer_log("head-template", (int64_t)template_head_mapped, template_head_hits);
        effect_receipts_finish();''')
output.write_text(text)
