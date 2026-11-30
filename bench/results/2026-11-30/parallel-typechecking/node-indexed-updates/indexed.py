#!/usr/bin/env python3
"""Use the element index for one-use typed reads from generated node arrays."""
import argparse
from collections import Counter
from pathlib import Path
import re

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("source", type=Path)
cli.add_argument("output", type=Path)
args = cli.parse_args()
source = args.source.read_text()
here = Path(__file__).resolve().parent

declaration = re.compile(r'^G_L\d+\s+[^\n]+\s+g_fn\d+\([^\n]*\) \{$', re.M)
array_type = re.compile(r'\bg_t329 (g_[sv]\d+)\b')
local = re.compile(r'\bg_v\d+\b')
element = re.compile(
    r'^GRef (?P<ref>g_v\d+)=g_element_(?P<variant>at|unchecked)_nn'
    r'\((?P<array>g_[sv]\d+),3,-1,0,64,(?P<index>g_[sv]\d+)'
    r'(?:,0,(?P<location>"[^"\n]*",\d+))?\);'
    r'\n(?P<earlyinit>g_t17 g_v\d+=\{0?\};\n)?'
    r'(?P<read>[^\n]*?(?:node_overlay_read|g_load_nn_17|g_load_17)\((?P=ref)\)[^\n]*;)$',
    re.M,
)
parts = []
pos = 0
total = 0
for block in declaration.finditer(source):
    end = source.index('\n#endif', block.end())
    body = source[block.end():end]
    if not element.search(body):
        continue
    parts.append(source[pos:block.end()])
    arrays = set(array_type.findall(block[0] + body))
    uses = Counter(local.findall(body))

    def specialize(m):
        global total
        if m['array'] not in arrays or uses[m['ref']] != 2:
            return m[0]
        if (m['variant'] == 'at') != (m['location'] is not None):
            return m[0]
        call = f'node_indexed_{m["variant"]}({m["array"]},{m["index"]}'
        if m['location']:
            call += ',' + m['location']
        ref = m['ref']
        read = m['read'].replace(f'node_overlay_read({ref})', f'g_ptr({ref})')
        for name in ('g_load_nn_17', 'g_load_17'):
            read = read.replace(f'{name}({ref})', f'node_load_17_direct({ref})')
        total += 1
        return f'GRef {m["ref"]}={call});\n' + (m['earlyinit'] or '') + read

    parts.append(element.sub(specialize, body))
    pos = end
parts.append(source[pos:])
source = ''.join(parts)
assert total > 300, total


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


point = 'static GS_INLINE g_t4 g_load_4(GRef p) {'
replace(point, (here / 'indexed.c').read_text() + '\n' + point)
point = 'static uintptr_t node_journal_first, node_journal_limit;'
replace(point, '''static GS_INLINE g_t17 node_load_17_direct(GRef ref) {
    g_t17 row;
    memcpy(&row, g_ptr(ref), sizeof row);
    return row;
}

''' + point)
point = '    bool private_rows = node_rows_open(bytes);'
replace(point, '    node_indexed_reads = getenv("GOOSE_NATIVE_NODE_INDEXED_READS") != NULL;\n' + point)
args.output.write_text(source)
print(f'{total} indexed node reads')
