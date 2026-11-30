#!/usr/bin/env python3
"""Clone selected parsed checker arenas at the earlier fork."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


replace('static void split_launch(int phase);', 'static void split_launch(int phase, GRef program);')
replace('split_launch(1);', 'split_launch(1, g_v1193);')
replace('split_launch(2);', 'split_launch(2, g_v1276);')
mark = 'static void split_launch(int phase) {'
replace(mark, Path(__file__).with_name('private-prefix.c').read_text() + '\n' +
        'static void split_launch(int phase, GRef program) {')
replace('    split_prefix = true;\n    look_state.pid = fork();',
        '    if (phase == 2) private_parsed_prepare(program);\n'
        '    split_prefix = true;\n    look_state.pid = fork();')
replace('    SPARSE_REQUIRE(look_state.pid >= 0);',
        '    SPARSE_REQUIRE(look_state.pid >= 0);\n    private_parsed_after_fork(look_state.pid == 0);')
replace('static void split_report(void) {', 'static void split_report(void) {\n    private_parsed_report();')
args.output.write_text(source)
