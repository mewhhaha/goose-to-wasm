#!/usr/bin/env python3
"""Extend the handoff to the derived format index and branch-local builtin wrappers."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('input', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.input.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


replace('    [T_P_text]=1,[T_P_tokens]=1,[T_P_token_columns]=1,',
        '    [T_C_format_symbols]=SPARSE_CACHE,\n    [T_P_text]=1,[T_P_tokens]=1,[T_P_token_columns]=1,')
replace('cell64(frames.data, (size_t)i * 8)', 'cell64(frames.data, (size_t)i * (size_t)frames.width)')
point = 'static void state_spec_index(void) {'
index = Path(__file__).with_name('format-index.c').read_text()
replace(point, index + '\n' + point)
replace('    state_name_index();', '    state_name_index();\n    state_format_index(c);')
replace('''        if (memcmp(raw_w, raw_p, 173)) {
            fprintf(stderr, "LIVE_BUILTIN_TYPE''',
        '''        /* A builtin's first call creates a private TY_FN wrapper. The result
           element can vary across branches. The call node carries its own type. */
        bool matching_wrapper = cell64(raw_w, 0) == 10 && cell64(raw_p, 0) == 10 &&
            cell64(raw_w, 24) == -1 && cell64(raw_p, 24) == -1 &&
            cell64(raw_w, 32) == -1 && cell64(raw_p, 32) == -1 &&
            !memcmp(raw_w + 16, raw_p + 16, 157);
        if (memcmp(raw_w, raw_p, 173) && !matching_wrapper) {
            fprintf(stderr, "LIVE_BUILTIN_TYPE''')
args.output.write_text(source)
