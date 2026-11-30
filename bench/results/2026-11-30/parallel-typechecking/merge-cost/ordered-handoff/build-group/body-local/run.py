#!/usr/bin/env python3
"""Check that the frozen Blot2 build body is reached, staged, or installed."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace(
    "args = p.parse_args()",
    """p.add_argument('--build-capture', choices=('span', 'descendant', 'ordered-range', 'ordered-prefix'))
args = p.parse_args()
assert args.build_capture != 'descendant' or (args.dual and args.copied and not
       (args.dual_snapshot_plan or args.dual_hybrid_plan or args.inherit_plan or args.sparse_plan))""",
)
replace(
    """        out.unlink(missing_ok=True)
        phases.unlink(missing_ok=True)""",
    """        if args.build_capture and regular != 'ordinary':
            if args.build_capture in ('span', 'descendant'):
                e['GOOSE_NATIVE_BUILD_SPAN'] = '1'
                if args.build_capture == 'descendant':
                    e['GOOSE_NATIVE_BUILD_DESCENDANT'] = '1'
            else:
                e.update(GOOSE_DELTA_CALLS='1038519', GOOSE_DELTA_COMPARE_PAGES='1')
                if args.build_capture == 'ordered-prefix':
                    e['GOOSE_DELTA_REUSE_PREFIX'] = '1'
            e['GOOSE_DELTA_PROFILE_TABLES'] = '1'
        out.unlink(missing_ok=True)
        phases.unlink(missing_ok=True)""",
)
replace(
    """        _, warnings = util['parse'](b''.join(line for line in lines if not line.startswith(b'LIVE_')))""",
    """        build_delta = [tuple(map(int, line.split()[1:])) for line in lines
                       if line.startswith(b'DELTA_APPLIED 1038519 1034809 ')]
        _, warnings = util['parse'](b''.join(line for line in lines
                       if not line.startswith(b'LIVE_') and not
                       (args.build_capture and line.startswith(
                           (b'DELTA_APPLIED 1038519 1034809 ', b'DELTA_FALLBACK 1038519 1034809 ')))))""",
)
replace(
    """        success = (replica_ok and shadow_ok and proc.returncode""",
    """        build_ok = True
        if args.build_capture and regular != 'ordinary':
            if args.build_capture in ('span', 'descendant'):
                build_ok = any(line.startswith(b'LIVE_BUILD_ORDERED ') for line in lines)
                if args.build_capture == 'descendant':
                    build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_DESCENDANT ') for line in lines)
            else:
                build_ok = len(build_delta) == 1
        success = (build_ok and replica_ok and shadow_ok and proc.returncode""",
)
replace(
    """                   checkpoints=events, audits=audits, packets=packets, frozen=frozen, shared=shared)""",
    """                   checkpoints=events, audits=audits, packets=packets, frozen=frozen, shared=shared)
        if args.build_capture:
            row['build_delta'] = build_delta
            row['build_trace'] = [line.decode().strip() for line in lines if line.startswith(b'LIVE_BUILD_')]""",
)
args.output.write_text(source)
