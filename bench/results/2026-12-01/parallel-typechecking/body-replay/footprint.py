#!/usr/bin/env python3
"""Generate the frozen replay footprint, containing positions and counts only."""
import argparse
from pathlib import Path
import runpy

TABLES = {
    # table: (index domain, whether the appended tail is dense)
    8: (-1, False),    # node extras
    30: (-1, False),   # scopes
    31: (-1, False),   # variables
    32: (2, True),     # variable lookup by symbol
    34: (0, True),     # root list heads by node
    35: (2, True),     # root list heads by symbol (index bias 9)
    37: (0, False),    # effect list heads
    49: (0, False),    # reparse token by node
    55: (0, True),     # nonnegative facts by node
    57: (0, False),    # return root list heads
    64: (-1, False),   # active call frames
    65: (-1, False),   # need edges
    70: (-1, False),   # integer scratch
    71: (-1, False),   # binding scratch
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reader', type=Path)
    parser.add_argument('prepare', type=Path)
    parser.add_argument('complete', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    read = runpy.run_path(str(args.reader))['read']
    prepare = read(args.prepare)
    complete = read(args.complete)
    lines = []
    for name, trace in [('sender', prepare), ('receiver', complete)]:
        lengths = [begin for _, begin, _ in trace.spans.values()]
        lines.append('static const int64_t replay_' + name + '_length[O_COUNT] = {'
                     + ', '.join(map(str, lengths)) + '};')
    lines.append('static const ReplayTablePlan replay_plan[] = {')
    for table, (domain, dense) in TABLES.items():
        rows = prepare.tables[table]
        other = complete.tables[table]
        keys = sorted(rows.writes)
        assert len(keys) == len(other.writes)
        assert len(keys) == 0 or keys == sorted(other.writes)
        sa, ea = rows.resize or (-1, -1)
        sb, eb = other.resize or (-1, -1)
        payload = ', '.join(map(str, keys))
        array = f'(const int32_t[]){{{payload}}}' if keys else 'NULL'
        lines.append(f'  {{{table}, {rows.width}, {domain}, {str(dense).lower()}, '
                     f'{sa}, {ea}, {sb}, {eb}, {len(keys)}, {array}}},')
    lines.append('};')
    args.output.write_text('\n'.join(lines) + '\n')


if __name__ == '__main__':
    main()
