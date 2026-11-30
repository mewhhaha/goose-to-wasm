#!/usr/bin/env python3
"""Measure parsed pages whose bytes change on the independent serial path."""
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


replace('static void mark_demand_span(int64_t node) {',
        'static void profile_parsed_cut(const char *cut);\nstatic void mark_demand_span(int64_t node) {')
replace('    if (node == demand_span.launch) {',
        '    if (node == demand_span.launch) {\n        profile_parsed_cut("launch");')
replace('    } else if (node == demand_span.demand && demand_span.begin) {',
        '    } else if (node == demand_span.demand && demand_span.begin) {\n        profile_parsed_cut("demand");')
mark = 'static void split_launch(int phase, GRef program) {\n    if (phase == 2) prefix_start();'
replace(mark, Path(__file__).with_name('profile.c').read_text() + '\n' +
        '''static void split_launch(int phase, GRef program) {
    profile_parsed_start(phase, program);
    if (phase == 2) prefix_start();''')
args.output.write_text(source)
