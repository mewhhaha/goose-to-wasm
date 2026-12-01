#!/usr/bin/env python3
"""Enter selected prelude bodies in the worker's private checker."""
from pathlib import Path
import sys


base, out = map(Path, sys.argv[1:])
text = base.read_text()
anchor = '''    tape->start = delta_ns();
    g_fn145270(base, p, c, engine_target);'''
assert text.count(anchor) == 1
text = text.replace(anchor, r'''    tape->start = delta_ns();
    const char *selected = getenv("GOOSE_ENGINE_EFFECT_PRELUDE");
    if (selected) {
        char *end;
        int64_t fn = strtoll(selected, &end, 10);
        SPARSE_REQUIRE(end != selected && !*end &&
                       fn >= 0 && fn < engine_join->lengths[O_NODES]);
        g_fn145270(base, p, c, fn);
        fprintf(stderr, "LIVE_ENGINE_LANE_PRELUDE %" PRId64 " %" PRIu64 " %" PRId64 "\n",
                fn, delta_ns() - tape->start, resume_spec_count(p, c) - tape->initial_specs);
    }
    g_fn145270(base, p, c, engine_target);''')
out.write_text(text)
