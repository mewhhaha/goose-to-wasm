#!/usr/bin/env python3
"""Allow multiple validated direct receipt targets in the same worker."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--runner", action="store_true")
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


if args.runner:
    replace('cli.add_argument("--peer-return-roots", type=int)',
            'cli.add_argument("--peer-return-roots", type=int, action="append", default=[])')
    replace('assert args.peer_return_roots is None or args.peer_return_roots in (args.peer_function or [])',
            'assert set(args.peer_return_roots).issubset(args.peer_function or [])')
    replace('assert not (args.replay_owner or args.compare_replay) or args.peer_return_roots is not None',
            'assert not (args.replay_owner or args.compare_replay) or args.peer_return_roots')
    replace('''                if args.peer_return_roots is not None:
                    env["GOOSE_NATIVE_DIRECT_RETURN_ROOTS"] = str(args.peer_return_roots)''',
            '''                if args.peer_return_roots:
                    env["GOOSE_NATIVE_DIRECT_RETURN_ROOTS"] = ",".join(map(str, args.peer_return_roots))''')
else:
    replace('''    if (!selected || !*selected) return 0;
    char *end;
    const int64_t value = strtoll(selected, &end, 10);
    return !*end && value == function;''',
            '''    while (selected && *selected) {
        char *end;
        const int64_t value = strtoll(selected, &end, 10);
        if (end == selected || (*end && *end != ',')) return 0;
        if (value == function) return 1;
        selected = *end ? end + 1 : NULL;
    }
    return 0;''')
args.output.write_text(source)
