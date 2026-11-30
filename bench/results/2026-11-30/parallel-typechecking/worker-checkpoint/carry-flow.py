#!/usr/bin/env python3
"""Carry the already-audited flow and binding cursors across group boundaries."""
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


replace('static FILE *checkpoint_map_input;', 'static FILE *checkpoint_map_input;\nstatic size_t checkpoint_seeded[O_COUNT];')
replace('    case O_SYNTAX: case O_ENVS: case O_EXTRAS:\n        return true;',
        '''    case O_SYNTAX: case O_ENVS: case O_EXTRAS:
    case O_BINDING_WORK: case O_FLOW: case O_VARIABLES:
        return true;''')
replace('    if (!count) return;\n    assert(fread(map->alias,',
        '    checkpoint_seeded[domain] = count;\n    if (!count) return;\n    assert(fread(map->alias,')
replace('    memset(vars->alias, 0xff, (size_t)(vars->wlen - vars->first) * sizeof *vars->alias);',
        '''    size_t already = checkpoint_seeded[O_VARIABLES];
    SPARSE_REQUIRE(already <= (size_t)(vars->wlen - vars->first));
    memset(vars->alias + already, 0xff,
           ((size_t)(vars->wlen - vars->first) - already) * sizeof *vars->alias);''')
args.output.write_text(s)
