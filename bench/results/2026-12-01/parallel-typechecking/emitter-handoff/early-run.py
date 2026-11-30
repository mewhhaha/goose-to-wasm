#!/usr/bin/env python3
"""Train and compare descendant launch points on the frozen workload."""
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
    """p.add_argument('--compare-emitter-codec', action='store_true')
p.add_argument('--trace-build-calls', action='store_true')
p.add_argument('--trace-build-cycles', action='store_true')
p.add_argument('--late-receipts', action='store_true')
p.add_argument('--inherited-receipt', action='store_true')
p.add_argument('--return-root-receipt', action='store_true')
p.add_argument('--build-launch-call', type=int)
p.add_argument('--compare-build-launch', type=int)
p.add_argument('--compare-inherited-launch', type=int)
args = p.parse_args()
assert not (args.compare_emitter_codec or args.trace_build_calls or args.trace_build_cycles or
            args.late_receipts or args.inherited_receipt or args.return_root_receipt or
            args.build_launch_call is not None or args.compare_build_launch is not None or
            args.compare_inherited_launch is not None) or (
                args.build_capture == 'descendant' and args.exchange)""",
)
replace(
    """        build_capture = 'ordered-tails' if name.endswith('-tails') else args.build_capture""",
    """        emitter_codec = args.emitter_codec or name.endswith('-emitter')
        name = name.removesuffix('-emitter')
        resumed = name.endswith('-resume-build')
        launch_call = args.compare_inherited_launch if resumed else args.build_launch_call
        if name.endswith('-early-build'):
            launch_call = args.compare_build_launch
        name = name.removesuffix('-early-build').removesuffix('-resume-build')
        build_capture = 'ordered-tails' if name.endswith('-tails') else args.build_capture""",
)
replace(
    """                    if args.emitter_codec:
                        e['GOOSE_NATIVE_EMITTER_PEER'] = '1'""",
    """                    if emitter_codec:
                        e['GOOSE_NATIVE_EMITTER_PEER'] = '1'
                    if args.trace_build_calls:
                        e['GOOSE_NATIVE_TRACE_BUILD_CALLS'] = '1'
                    if args.trace_build_cycles:
                        e['GOOSE_BUILD_TRACE_CYCLES'] = '1'
                    if args.late_receipts:
                        e['GOOSE_NATIVE_LATE_RECEIPTS'] = '1'
                    if args.inherited_receipt or resumed:
                        e['GOOSE_NATIVE_INHERITED_RECEIPT'] = '1'
                    if args.return_root_receipt or resumed:
                        e['GOOSE_NATIVE_RETURN_ROOT_RECEIPT'] = '1'
                    if launch_call is not None:
                        e['GOOSE_NATIVE_BUILD_LAUNCH'] = str(launch_call)""",
)
replace(
    """                    build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_DESCENDANT ') for line in lines)""",
    """                    build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_DESCENDANT ') for line in lines)
                    if launch_call is not None:
                        marker = f'LIVE_BUILD_EARLY_LAUNCH {launch_call} '.encode()
                        build_ok = build_ok and any(line.startswith(marker) for line in lines)
                    if resumed:
                        build_ok = build_ok and any(line.startswith(b'LIVE_INHERITED_RECEIPT 1 ')
                                                     for line in lines)""",
)
replace(
    """    modes = ['ordinary', 'install']""",
    """    modes = ['ordinary', 'install']
    if args.compare_emitter_codec:
        modes.append('install-emitter')
    if args.compare_build_launch is not None:
        modes.append('install-early-build')
    if args.compare_inherited_launch is not None:
        modes.append('install-resume-build')""",
)
replace(
    """        trace.write(f'RUN {mode} {jobs} {kind} {index}\\n'.encode())
        trace.write(b''.join(lines))""",
    "",
)
replace(
    """        lines = proc.stderr.splitlines(keepends=True)""",
    """        lines = proc.stderr.splitlines(keepends=True)
        trace.write(f'RUN {mode} {jobs} {kind} {index}\\n'.encode())
        trace.write(proc.stderr)""",
)
args.output.write_text(source)
