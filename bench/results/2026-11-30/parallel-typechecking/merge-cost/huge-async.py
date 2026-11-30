#!/usr/bin/env python3
"""Restore the coordinator's inherited mappings after the checker worker exits."""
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


start = s.index('static void restore_dense_pages(')
end = s.index('static int64_t lookahead(', start)
s = s[:start] + Path(__file__).with_name('huge-async-impl.c').read_text() + '\n' + s[end:]
replace('''        if (prelude_only) coordinator_prepare_pages();
        look_check(base, p, c, target, check, &look_state.predecessor);''', '''        if (prelude_only) {
            coordinator_prepare_pages();
            begin_huge_restore(p, c);
        }
        look_check(base, p, c, target, check, &look_state.predecessor);''')
args.output.write_text(s)
