#!/usr/bin/env python3
"""Attach the live ownership probe to the generated lookahead compiler."""
import argparse
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
DOMAINS = tuple(zip(
    'NODES TYPES SYMBOLS SCOPES TOKENS TEXT EFFECTS FRAMES SPECS BINDINGS OPERATIONS ROOTS RETURNS VARIABLES INTEGER BINDING_WORK INTERVAL SYNTAX ENVS EXTRAS EDGES FLOW'.split(),
    '''Program.nodes Program.types Program.symbols Checker.scopes Program.tokens Program.text
    Checker.effects Checker.need_frames Checker.specializations Checker.bindings Checker.operation_functions
    Checker.roots Checker.return_roots Checker.variables Checker.integer_work Checker.binding_work
    Checker.interval_work Checker.syntax_nodes Checker.environments Program.node_extras Checker.need_edges
    Checker.flow_clock'''.split(), strict=True))


def replace_once(source, anchor, replacement):
    if source.count(anchor) != 1:
        raise ValueError(f'expected one anchor {anchor!r}, found {source.count(anchor)}')
    return source.replace(anchor, replacement, 1)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source', type=Path)
    cli.add_argument('layout', type=Path)
    cli.add_argument('output', type=Path)
    args = cli.parse_args()

    source = args.source.read_text()
    layout = args.layout.read_text()
    tables = [f'{owner}.{field}' for owner, field in re.findall(
        r'offsetof\(Delta(Program|Checker),f\d+\), /\* (\w+) \*/', layout)]
    header = '#include <stdbool.h>\n#include <assert.h>\n'
    header += 'enum { ' + ', '.join(f'O_{key}' for key, _ in DOMAINS) + ', O_COUNT };\n'
    table_entries = ', '.join(str(tables.index(field)) if field in tables else '-1'
                              for key, field in DOMAINS)
    missing = set(field for _, field in DOMAINS) - set(tables)
    if missing != {'Checker.flow_clock'}:
        raise ValueError(f'unexpected missing fields: {missing}')
    header += f'static const int own_table[O_COUNT] = {{ {table_entries} }};\n'
    # Scalar field in the frozen checker layout, from the relocation inventory.
    header += '#define OWN_FLOW_CLOCK(c) ((c)->f91)\n'
    anchor = '/* Trace append cursors at actual checker frames. */'
    native = header + (HERE / 'identity.c').read_text() + (HERE / 'tape.c').read_text()
    source = replace_once(source, anchor, native + '\n' + anchor)

    event_args = ('nodes, types, symbols, scopes, tokens, text, effects, frames, specs, bindings, '
                  'operations, roots, return_roots, variables, integer_work, binding_work, interval_work, '
                  'syntax_nodes, environments, node_extras, need_edges, flow')
    source = replace_once(source, 'return owner_tracking != 0;', 'return owned_side >= 0 || owner_tracking != 0;')
    source = replace_once(source, '    if (!owner_tracking) abort();',
        '    if (owned_side >= 0) {\n'
        f'        const int64_t lens[O_COUNT] = {{ {event_args} }};\n'
        '        native_owner_event(event, function, lens);\n        return;\n    }\n'
        '    if (!owner_tracking) abort();')
    source = replace_once(source, '    char row[240];\n    int n = snprintf(row, sizeof row, "SITE',
        '    if (owned_side >= 0) {\n'
        '        native_owner_site(node, original, target, token, frame, edges_before, edges_after, checked);\n'
        '        return;\n    }\n'
        '    char row[240];\n    int n = snprintf(row, sizeof row, "SITE')
    for line, addition in (
        ('        look_state.result = memory;', '        native_owner_open(p, c);'),
        ("            owner_enter('W');", '            native_owner_stage(WORKER);'),
        ('            look_check(base, p, c, look_state.callee, check, look_state.result);',
         '            if (owned) native_owner_finish(p, c, WORKER);'),
        ("        owner_enter('P');", '        native_owner_stage(PREDECESSOR);'),
        ('        munmap(look_state.result, sizeof(LookWork));', '        native_owner_close();'),
    ):
        source = replace_once(source, line, line + '\n' + addition)
    anchor = "        owner_enter('S');"
    source = replace_once(source, anchor, '        native_owner_demand(p, c);\n' + anchor)
    args.output.write_text(source)


if __name__ == '__main__':
    main()
