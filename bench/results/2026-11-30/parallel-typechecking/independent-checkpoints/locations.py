#!/usr/bin/env python3
"""Locate differing root, effect, and return-root owners in checked IR."""
import argparse
import json
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('ir', type=Path)
p.add_argument('audit', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
ir = json.loads(args.ir.read_bytes())
audit = json.loads(args.audit.read_bytes())
nodes = ir['nodes']
tokens = ir['tokens']
symbols = ir['symbols']
sources = ir['sources']


def located(node):
    value = nodes[node]
    t = value['token']
    token = tokens[t] if t >= 0 else None
    d = {k: value[k] for k in ('id', 'kind', 'token', 'type_id', 'symbol', 'origin')}
    if token:
        path = sources[token['source']]
        if '/compiler-goose/' in path:
            path = path.split('/compiler-goose/', 1)[1]
        d.update(text=token['text'], line=token['line'], path=path)
    return d


functions = {row['key'] for k in ('return_roots', 'effects')
             for rows in audit[k]['samples'].values() for row in rows}
root_examples = {row['key'] for rows in audit['node_roots']['samples'].values() for row in rows[:3]}
root_ids = {row[0] for k in ('node_roots', 'symbol_roots') for row in audit[k]['differing_leading_values'] if row[0] >= 0}
output = {
    'affected_functions': [located(node) for node in sorted(functions)],
    'example_affected_nodes': [located(node) for node in sorted(root_examples)],
    'roots': [
        dict(symbol=symbol, definition=located(symbols[symbol]['node']),
             owner=located(symbols[symbol]['owner']) if symbols[symbol]['owner'] >= 0 else None)
        for symbol in sorted(root_ids)
    ],
}
args.output.write_text(json.dumps(output, indent=2) + '\n')
