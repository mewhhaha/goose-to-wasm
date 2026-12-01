#!/usr/bin/env python3
"""Route the existing callee summary from complete into prepare."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    count = source.count(needle)
    if count != 1:
        raise ValueError(f'expected one match, found {count}: {needle}')
    source = source.replace(needle, replacement)


replace('static bool sibling_peer, sibling_peer_consumer;',
        'static bool sibling_peer, sibling_peer_consumer, sibling_peer_excluded;')
replace('if (sibling_peer && (!delta_child || target < 0 || target >= peer->node_limit)) return 0;',
        'if (sibling_peer && (!delta_child || sibling_peer_excluded || target < 0 || target >= peer->node_limit)) return 0;')
replace('    sibling_peer_consumer = sibling_peer;',
        '    sibling_peer_consumer = sibling_peer && (!three_checkpoints || checking_prepare);')
replace('''            delta_child = 1;
            owner_enter('W');
            if (three_checkpoints) {''',
        '''            delta_child = 1;
            sibling_peer_excluded = three_checkpoints;
            owner_enter('W');
            if (three_checkpoints) {''')
args.output.write_text(source)
