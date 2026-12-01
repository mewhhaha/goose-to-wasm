#!/usr/bin/env python3
"""Dump body ownership and resolved checker dependencies from live Blot2 workers."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    source = args.source.read_text()
    position = 'static void native_owner_finish(GRef p, GRef c, int side) {'
    assert source.count(position) == 1
    trace = Path(__file__).with_suffix('.c').read_text()
    source = source.replace(position, trace + '\n' + position)
    position = '    if (profile_worker_overlap) capture_overlap_tokens(t, p, c);'
    assert source.count(position) == 1
    source = source.replace(position, position + '''
    if (side == WORKER && stream_stage > 0) trace_body_groups(p, c, t);
''')
    args.output.write_text(source)


if __name__ == '__main__':
    main()
