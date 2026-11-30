#!/usr/bin/env python3
"""Start a direct worker with only the prerequisites still unchecked at launch."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new, 1)


replace('static size_t ordered_prelude_count;', 'static size_t ordered_prelude_count;\nstatic bool ordered_prelude_mode;')
replace('''    if (checks) {
        SPARSE_REQUIRE(prelude_only);
        while (*checks) {''', '''    if (checks) {
        SPARSE_REQUIRE(prelude_only);
        ordered_prelude_mode = true;
        if (!strcmp(checks, "none")) checks += strlen(checks);
        while (*checks) {''')
replace('''            SPARSE_REQUIRE(body.f2 == 3 && (body.f1 & 384) == 0 && body.f8 >= 0);
            ordered_prelude[ordered_prelude_count++] = fn;''', '''            SPARSE_REQUIRE(body.f2 == 3 && (body.f1 & 128) == 0 && body.f8 >= 0);
            if (!(body.f1 & 256)) ordered_prelude[ordered_prelude_count++] = fn;''')
for old in (
    '!ordered_prelude_count || root_input',
    '!ordered_prelude_count || stream_packet',
    'root_scope_count || ordered_prelude_count',
    'ordered_prelude_count != 0',
    'ordered_prelude_count && !early_frontend',
    'ordered_prelude_count && !root_input',
    'look_state.pid > 0 || ordered_prelude_count',
    '!early_frontend && ordered_prelude_count &&',
    'if (!ordered_prelude_count) {',
    'if (!ordered_prelude_count && look_state.pid == 0)',
):
    replace(old, old.replace('ordered_prelude_count != 0', 'ordered_prelude_mode').replace('ordered_prelude_count', 'ordered_prelude_mode'))
args.output.write_text(source)
