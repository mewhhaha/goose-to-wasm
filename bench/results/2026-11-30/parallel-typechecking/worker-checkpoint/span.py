#!/usr/bin/env python3
"""Compare coordinator work on either side of the two real call boundaries."""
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


mark = 'static int64_t lookahead(int64_t base, GRef p, GRef c, int64_t node, int64_t target,'
replace(mark, Path(__file__).with_name('span.c').read_text() + '\n' + mark)
mark = '        look_state.start = -1;\n        brief_look'
replace(mark, '''        look_state.start = -1;
        const char *profile = getenv("GOOSE_NATIVE_CHECKPOINT_SPAN");
        if (profile) {
            checkpoint_span_enabled = true;
            checkpoint_span_serial = !strcmp(profile, "serial");
            checkpoint_span_read(&checkpoint_launch);
            if (checkpoint_span_serial) return 0;
        }
        brief_look''')
mark = '    if (node == look_state.demand && look_state.pid > 0) {'
replace(mark, '''    if (node == look_state.demand && checkpoint_span_serial) {
        if (target != look_state.callee) abort();
        checkpoint_span_read(&checkpoint_demand);
        check(base, p, c, target);
        checkpoint_span_report();
        look_state.enabled = 0;
        checkpoint_span_enabled = checkpoint_span_serial = false;
        return -1;
    }
''' + mark + '''
        if (checkpoint_span_enabled) checkpoint_span_read(&checkpoint_demand);''')
mark = '        look_state.enabled = 0;\n        return -1;\n    }\n    return 0;\n}'
replace(mark, '''        if (checkpoint_span_enabled) {
            checkpoint_span_report();
            checkpoint_span_enabled = false;
        }
''' + mark)
args.output.write_text(s)
