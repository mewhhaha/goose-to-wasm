#!/usr/bin/env python3
"""Record the raw symbols on each side of a larger ordered join."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("source", type=Path)
cli.add_argument("output", type=Path)
args = cli.parse_args()
source = args.source.read_text()
here = Path(__file__).resolve().parent


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


mark = 'static void live_install_node_prefix(LiveNode *out,'
replace(mark, '''static void report_binding(const uint8_t *node, uint32_t pos, uint16_t mask,
                           int32_t prior, int32_t raw, int32_t mapped);

''' + mark)
replace('''                data += 8;
                if (f == LF_SYMBOL)''',
        '''                int32_t raw = value;
                data += 8;
                if (f == LF_SYMBOL)''')
mark = '''                if (prior != old && prior != value)
                    live_conflict(pos, f, prior, old, value);
                memcpy(target, &value, 4);'''
replace(mark, '''                if (prior != old && prior != value) {
                    if (f == LF_SYMBOL) report_binding(row, pos, mask, prior, raw, value);
                    live_conflict(pos, f, prior, old, value);
                }
                memcpy(target, &value, 4);''')
mark = 'static StateRows state_view(int table) {'
replace(mark, (here / 'large-binding.c').read_text() + '\n' + mark)
args.output.write_text(source)
