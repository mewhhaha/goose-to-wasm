#!/usr/bin/env python3
"""Skip the verbose source-token lists in timed installation runs."""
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


mark = 'static void look_check(int64_t base, GRef p, GRef c, int64_t target, LeaseCheck check,'
replace(mark, 'static bool brief_look;\n\n' + mark)
mark = '    for (int i = 0; i < LOOK_COLS; ++i) work->growth[i] -= work->before[i];'
replace(mark, mark + '\n    if (brief_look) return;')
mark = '    fprintf(stderr, "LOOK_BODIES %s", name);'
replace(mark, '    if (brief_look) return;\n' + mark)
mark = '        look_state.start = -1;'
replace(mark, mark + '\n        brief_look = getenv("GOOSE_NATIVE_LOOK_BRIEF") != NULL;')
args.output.write_text(s)
