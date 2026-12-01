#!/usr/bin/env python3
"""Build a batch replay plan containing shape, row positions and ID pairs."""
import argparse
import json
from pathlib import Path
import runpy

from references import references

DOMAIN_TABLE = {4: 0, 5: 1, 10: 2, 30: 3, 36: 6, 64: 7, 58: 8, 61: 9,
                78: 10, 33: 11, 56: 12, 31: 13, 70: 14, 71: 15, 46: 17,
                43: 18, 8: 19, 65: 20}
CORE = {4, 5, 10, 33, 36, 46, 56, 58, 61}
TABLES = {
    # table: index domain, whether an appended index tail is dense
    5: (-1, False),    # inherited type rows, with a receiver-side reindex
    8: (-1, False),    # node extras
    30: (-1, False),   # scopes
    31: (-1, False),   # variables
    32: (2, True),     # variable lookup by symbol
    34: (0, True),     # root list heads by node
    35: (2, True),     # root list heads by symbol (index bias 9)
    37: (0, True),     # effect list heads
    43: (-1, False),   # environments
    44: (0, True),     # environment heads
    47: (0, True),     # saved syntax lookup
    49: (0, True),     # reparse token by node
    55: (0, True),     # nonnegative facts by node
    57: (0, True),     # return root list heads
    64: (-1, False),   # active call frames
    65: (-1, False),   # need edges
    70: (-1, False),   # integer scratch
    71: (-1, False),   # binding scratch
    78: (-1, False),   # operation functions
}
REBUILT_OR_SCRATCH = {6, 7, 13, 15, 16, 17, 19, 21, 38, 59, 60, 68, 69, 75}
# Inherited specialization rows only adjust lookup links on this input.
# The receiver copies neither those links nor the sender's bucket indices.


def vector(values):
    return '{' + ', '.join(map(str, values)) + '}'


def array(values):
    return '(const int32_t[])' + vector(values) if values else 'NULL'


def build(source, receiver, before, after):
    rejected = []
    unsupported = sorted((before.tables.keys() | after.tables.keys()) -
                         (CORE | TABLES.keys() | REBUILT_OR_SCRATCH))
    if unsupported:
        rejected.append(f'unsupported tables {unsupported}')
    if [end - start for _, start, end in before.spans.values()] != [
            end - start for _, start, end in after.spans.values()]:
        rejected.append('allocation widths differ')

    tables, bindings, node_keys = [], set(), ([], [])
    for table in sorted(CORE | TABLES.keys()):
        a, b = before.tables.get(table), after.tables.get(table)
        if a is None and b is None:
            continue
        if a is None or b is None:
            rejected.append(f'table {table} has asymmetric writes')
            continue
        assert a.width == b.width
        keys = sorted(a.writes), sorted(b.writes)
        if table != 58 and len(keys[0]) != len(keys[1]):
            rejected.append(f'table {table} has asymmetric row counts')
            continue
        if table == 4:
            node_keys = keys
        if table in DOMAIN_TABLE and table != 58:
            domain = DOMAIN_TABLE[table]
            for i, j in zip(*keys, strict=True):
                if i != j:
                    bindings.add((domain, i, j))
        if table in CORE - {5}:
            if table not in (4, 58) and keys[0]:
                rejected.append(f'table {table} has uncaptured inherited rows')
            continue
        sa, ea = a.resize or (-1, -1)
        sb, eb = b.resize or (-1, -1)
        if table == 5:
            sa = ea = sb = eb = -1
        if (sa >= 0) != (sb >= 0):
            rejected.append(f'table {table} has asymmetric growth')
            continue
        if sa < 0 and not keys[0]:
            continue
        domain, dense = TABLES[table]
        tables.append(f'  {{{table}, {a.width}, {domain}, {str(dense).lower()}, '
                      f'{sa}, {ea}, {sb}, {eb}, {len(keys[0])}, {array(keys[0])}, {array(keys[1])}}},')
    if rejected:
        return None, dict(rejected=rejected)
    mapping = sorted(bindings)
    if source != receiver:
        # The function and its pristine syntax were cloned together before
        # this checker call, preserving offsets inside the clone in both roles.
        left = before.spans['nodes'][1] - source
        right = after.spans['nodes'][1] - receiver
        assert left == right and left > 0
        mapping = [entry for entry in mapping if entry[0] != 0]
        mapping.append((0, source, receiver))
    mapping, scratch = references(mapping, source, receiver, before, after)
    narrowed = after.tables.get(75)
    narrowed_prefix = min(narrowed.writes) if narrowed and narrowed.writes else 2147483647
    result = dict(source=source, receiver=receiver, tables=tables, mappings=mapping,
                  scratch=scratch, narrowed_prefix=narrowed_prefix,
                  node_keys=node_keys, source_lengths=vector([s for _, s, _ in before.spans.values()]),
                  receiver_lengths=vector([s for _, s, _ in after.spans.values()]))
    return result, dict(guarded_rows=len(node_keys[0]), tables=len(tables),
                        explicit_references=len(mapping), scratch_domains=len(scratch), source=source)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reader', type=Path)
    parser.add_argument('pairs', type=Path)
    parser.add_argument('capture_prefix', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('summary', type=Path)
    args = parser.parse_args()
    read = runpy.run_path(str(args.reader))['read']
    lines, plans, summary = [], [], {}
    for pair in args.pairs.read_text().splitlines():
        sender, receiver = map(int, pair.split())
        before = read(Path(f'{args.capture_prefix}.{receiver}.prepare'))
        after = read(Path(f'{args.capture_prefix}.{receiver}.complete'))
        plan, info = build(sender, receiver, before, after)
        summary[receiver] = info
        if plan is not None:
            plans.append(plan)
    plans.sort(key=lambda plan: plan['receiver'])
    for plan in plans:
        receiver = plan['receiver']
        lines.append(f'static const ReplayTablePlan batch_tables_{receiver}[] = {{')
        lines.extend(plan['tables'])
        lines.append('};')
        if plan['mappings']:
            lines.append(f'static const BatchIdPair batch_ids_{receiver}[] = {{' +
                         ', '.join(vector(triple) for triple in plan['mappings']) + '};')
        if plan['scratch']:
            lines.append(f'static const uint8_t batch_scratch_{receiver}[] = {{' +
                         ', '.join(f'[{i}] = {d+1}' for i, d in plan['scratch'].items()) + '};')
    lines.append('static const BatchBodyPlan batch_plans[] = {')
    for plan in plans:
        receiver = plan['receiver']
        ids = f'batch_ids_{receiver}' if plan['mappings'] else 'NULL'
        scratch = f'batch_scratch_{receiver}' if plan['scratch'] else 'NULL'
        scratch_size = max(plan['scratch'], default=-1) + 1
        lines.append(f'  {{{plan["source"]}, {receiver}, {plan["source_lengths"]}, '
                     f'{plan["receiver_lengths"]}, batch_tables_{receiver}, {len(plan["tables"])}, '
                     f'{ids}, {len(plan["mappings"])}, {array(plan["node_keys"][0])}, '
                     f'{array(plan["node_keys"][1])}, {len(plan["node_keys"][0])}, '
                     f'{scratch}, {scratch_size}, {plan["narrowed_prefix"]}}},')
    lines.append('};')
    args.output.write_text('\n'.join(lines) + '\n')
    args.summary.write_text(json.dumps(summary, indent=2) + '\n')


if __name__ == '__main__':
    main()
