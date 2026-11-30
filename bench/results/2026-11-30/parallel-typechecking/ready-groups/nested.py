#!/usr/bin/env python3
"""Try checked child relocation with a reversible nested match."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('source', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('''    for (size_t at = 24; at <= 44; at += 4)
        if (!known_id_equal(O_NODES, cell32(worker, at), cell32(prior, at)))
            return false;
''', '')
mark = 'static void live_rewrite_aliases(GRef p, GRef c) {'
replace(mark, Path(__file__).with_name('nested.c').read_text() + '\n' + mark)
replace('''    size_t paired = 0, lexical = 0;
    for (int pass''', '''    RewriteMatcher match = {
        .nodes = {node_map, nodes_used, nodes, worker},
        .scopes = {scope_map, scopes_used, scopes, worker_scopes},
        .tags = tags,
    };
    size_t paired = 0, lexical = 0;
    for (int pass''')
start = s.index('                const uint8_t *w = live_append(worker, local);', s.index(mark))
end_marker = '                paired += live_alias(node_map, nodes_used, local, canonical);'
end = s.index(end_marker, start) + len(end_marker)
s = s[:start] + '''                match.size = 0;
                if (!match_rewrite(&match, local, canonical, 0)) {
                    undo_rewrites(&match);
                    continue;
                }
                for (size_t i = 0; i < match.size; i++) {
                    if (match.steps[i].table == &match.nodes) paired++;
                    else lexical++;
                }''' + s[end:]
replace('(kind != 10 && kind != 4)', '(kind != 10 && kind != 4 && kind != NK_BINDING)')
args.output.write_text(s)
