#!/usr/bin/env python3
"""Keep text and binding work in the canonical prefix across live joins."""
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


replace('    case O_TOKENS: case O_EFFECTS: case O_FRAMES: case O_SPECS:',
        '''    case O_TOKENS: case O_EFFECTS: case O_FRAMES: case O_SPECS:
    case O_TEXT:''')
replace('        int policy = sparse_policy[i];\n        diff->worker_len',
        '''        int policy = stream_target >= 0 && i == T_C_binding_work ?
                     SPARSE_ROWS : sparse_policy[i];
        diff->worker_len''')
replace('    case T_C_bindings: R(0, NODES); R(8, TYPES); R(16, BINDING_WORK); break;',
        '''    case T_C_bindings: case T_C_binding_work:
        R(0, NODES); R(8, TYPES); R(16, BINDING_WORK); break;''')
replace('    case T_C_bindings: return at < 24 ? 8 : 1;',
        '    case T_C_bindings: case T_C_binding_work: return at < 24 ? 8 : 1;')
replace('    state_syntax();\n    state_scope_count();',
        '''    if (stream_target >= 0) state_merge_plain(T_C_binding_work, O_BINDING_WORK);
    state_syntax();
    state_scope_count();''')
args.output.write_text(s)
