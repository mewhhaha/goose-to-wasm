#!/usr/bin/env python3
"""Derive ordered scratch subsequences for matched codec body receipts."""
import argparse
from dataclasses import replace
from functools import cache
import json
from pathlib import Path
import runpy
import struct
import sys


def project_scratch(before, after, plan):
    spans = list(zip(before.spans.values(), after.spans.values(), strict=True))
    available = {(d, src): dest for d, src, dest in plan['mappings']}
    count = lambda span: span[2] - span[1]
    assert all(count(a) == count(b) for d, (a, b) in enumerate(spans) if d != 14)
    scratch_left = before.tables[70]
    scratch_right = after.tables[70]
    assert not scratch_left.writes and not scratch_right.writes
    left = list(struct.iter_unpack('<qq', scratch_left.appended))
    right = list(struct.iter_unpack('<qq', scratch_right.appended))
    left_start, left_end = scratch_left.resize
    right_start, right_end = scratch_right.resize
    assert left_start == spans[14][0][1] and right_start == spans[14][1][1]
    assert left_end == spans[14][0][2] and right_end == spans[14][1][2]
    assert 0 < len(right) < len(left) < 1024

    @cache
    def compatible(value, wanted):
        if value == wanted:
            return 0, -1
        for domain in (0, 1, 2, 4, 9, 15):
            src, dst = spans[domain]
            if src[1] <= value < src[2]:
                mapped = dst[1] + value - src[1]
            else:
                mapped = available.get((domain, value), value)
            if mapped == wanted:
                return 1, domain
        src, dst = spans[2]
        if (src[0] <= value < src[1] and dst[0] <= wanted < dst[1] and
                (2, value) not in available):
            return 6, 2
        return float('inf'), -1

    # Minimize indirect matches. An exact receiver row can follow any
    # number of deleted sender rows, while matched row order stays fixed.
    cost = [[float('inf')] * (len(right) + 1) for _ in range(len(left) + 1)]
    for row in cost:
        row[-1] = 0
    for i in reversed(range(len(left))):
        for j in reversed(range(len(right))):
            amount, _ = compatible(left[i][0], right[j][0])
            penalty = 2 if left[i][1] >= 0 and right[j][1] < 0 else 0
            cost[i][j] = min(cost[i + 1][j], amount + penalty + cost[i + 1][j + 1])
    assert cost[0][0] != float('inf')
    kept = []
    j = 0
    for i, (value, _) in enumerate(left):
        if j == len(right):
            break
        wanted, _ = right[j]
        amount, domain = compatible(value, wanted)
        penalty = 2 if left[i][1] >= 0 and right[j][1] < 0 else 0
        if amount + penalty + cost[i + 1][j + 1] != cost[i][j]:
            continue
        kept.append(i)
        if domain >= 0:
            plan['scratch'][j] = domain
        if amount == 6:
            assert available.setdefault((domain, value), wanted) == wanted
        j += 1
    assert len(kept) == len(right)
    plan['mappings'] = sorted((d, src, dst) for (d, src), dst in available.items())
    # No inherited scratch pointer or reordered linked list may escape.
    mapped = {i: j for j, i in enumerate(kept)}
    for j, i in enumerate(kept):
        link = left[i][1]
        while link >= left_start and link - left_start not in mapped:
            assert i < link - left_start < len(left)
            link = left[link - left_start][1]
        actual = right_start + mapped[link - left_start] if link >= left_start else link
        assert actual == right[j][1] and (link >= left_start or link < 0), (i, j, link, right[j])
    return kept


def render(base, plan, kept):
    receiver = plan['receiver']
    lines = [f'static const ReplayTablePlan batch_tables_{receiver}[] = {{']
    lines.extend(plan['tables'])
    lines.append('};')
    ids = 'NULL'
    if plan['mappings']:
        ids = f'batch_ids_{receiver}'
        lines.append(f'static const BatchIdPair {ids}[] = {{' +
                     ', '.join(base['vector'](x) for x in plan['mappings']) + '};')
    scratch = plan['scratch']
    lines.append(f'static const uint8_t batch_scratch_{receiver}[] = {{' +
                 ', '.join(f'[{i}] = {d+1}' for i, d in scratch.items()) + '};')
    lines.append(f'static const uint16_t batch_scratch_keep_{receiver}[] = ' +
                 base['vector'](kept) + ';')
    src, dst = plan['node_keys']
    init = (f'  {{{receiver}, {receiver}, {plan["source_lengths"]}, {plan["receiver_lengths"]}, '
            f'batch_tables_{receiver}, {len(plan["tables"])}, {ids}, '
            f'{len(plan["mappings"])}, {base["array"](src)}, {base["array"](dst)}, {len(src)}, '
            f'batch_scratch_{receiver}, {max(scratch, default=-1)+1}, {plan["narrowed_prefix"]}}},\n')
    return '\n'.join(lines) + '\n', init


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base_planner', type=Path)
    parser.add_argument('reader', type=Path)
    parser.add_argument('capture_prefix', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('summary', type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.base_planner.resolve().parent))
    base = runpy.run_path(str(args.base_planner))
    read = runpy.run_path(str(args.reader))['read']
    definitions, initializers, shapes, info = [], [], [], {}
    base['build'].__globals__['TABLES'].update({14: (-1, False), 81: (-1, False)})
    for receiver in (595523, 596370):
        before, after = [read(Path(f'{args.capture_prefix}.{receiver}.{role}'))
                         for role in ('prepare', 'complete')]

        # The existing generator handles all the semantic tables and dense
        # indices. Only the integer tail is allowed to differ in length.
        both_variables = before.tables[31].writes.keys() & after.tables[31].writes.keys()
        seen = []
        for dump in (before, after):
            for row, (old, new) in dump.tables[31].writes.items():
                if row in both_variables:
                    continue
                assert old[:68] == new[:68] and old[76:] == new[76:]
                if dump is after:
                    start = dump.spans['flow'][1]
                    seen.append((row, struct.unpack_from('<q', old, 68)[0] - start,
                                 struct.unpack_from('<q', new, 68)[0] - start))
        def semantic_rows(dump):
            tables = {k: v for k, v in dump.tables.items() if k != 70}
            tables[31] = replace(tables[31], writes={row: tables[31].writes[row]
                                                     for row in both_variables})
            start = dump.spans['integers'][1]
            return replace(dump, tables=tables, spans=dump.spans | {'integers': (0, start, start)})

        plan, failures = base['build'](receiver, receiver, semantic_rows(before), semantic_rows(after))
        assert plan, (receiver, failures)
        kept = project_scratch(before, after, plan)
        s, e = before.tables[70].resize
        a, b = after.tables[70].resize
        assert e-s > b-a == len(kept)
        plan['tables'].append(f'  {{70, 16, -1, false, {s}, {e}, {a}, {b}, 0, NULL, NULL}},')
        assert len(plan['mappings']) <= 128
        definitions_row, initializer = render(base, plan, kept)
        definitions.append(definitions_row)
        initializers.append(initializer)
        seen_data = ('(const SeenDelta[])' + base['vector']([base['vector'](x) for x in seen])
                     if seen else 'NULL')
        shapes.append(f'  {{{receiver}, batch_scratch_keep_{receiver}, {len(kept)}, '
                      f'{seen_data}, {len(seen)}}},')
        info[receiver] = dict(sender_rows=e-s, receiver_rows=b-a, ids=len(plan['mappings']),
                              skipped=sorted(set(range(e-s)) - set(kept)), receiver_seen=seen)
    definitions.extend(['static const ScratchShape scratch_shapes[] = {', *shapes, '};\n'])
    args.output.write_text('\n'.join(definitions) + '\n/* NEW PLANS */\n' + ''.join(initializers))
    args.summary.write_text(json.dumps(info, indent=2) + '\n')


if __name__ == '__main__':
    main()
