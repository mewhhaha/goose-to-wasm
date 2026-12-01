#!/usr/bin/env python3
"""Compare preparation schedules with the same checked payload."""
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


replace("args = p.parse_args()", """p.add_argument('--parallel-stage', action='store_true')
p.add_argument('--prepare-priors', action='store_true')
p.add_argument('--compare-preparation', action='store_true')
args = p.parse_args()
if args.parallel_stage or args.prepare_priors or args.compare_preparation:
    assert args.plan_allocation and args.project_rows
if args.compare_preparation:
    assert not args.parallel_stage and not args.prepare_priors and args.compare_extra_launch is not None""")
replace(
    "        trim_body_work = args.compare_trim_body_work if name.endswith('-trim-work') else args.trim_body_work",
    """        parallel_stage = (args.parallel_stage or name.endswith(('-parallel-stage', '-both-prepare'))) and jobs > 1
        prepare_priors = args.prepare_priors or name.endswith(('-prepare-priors', '-both-prepare'))
        name = name.removesuffix('-parallel-stage').removesuffix('-prepare-priors').removesuffix('-both-prepare')
        trim_body_work = args.compare_trim_body_work if name.endswith('-trim-work') else args.trim_body_work""",
)
replace(
    """                        if args.require_build_peers:
                            e['GOOSE_NATIVE_ALLOC_REQUIRE_PEERS'] = '1'""",
    """                        if args.require_build_peers:
                            e['GOOSE_NATIVE_ALLOC_REQUIRE_PEERS'] = '1'
                        if parallel_stage:
                            e['GOOSE_NATIVE_ALLOC_PARALLEL_STAGE'] = '1'
                        if prepare_priors:
                            e['GOOSE_NATIVE_ALLOC_PREPARE_PRIORS'] = '1'""",
)
replace(
    """                        build_ok = build_ok and audited == post_audit and 0 <= planned < checked""",
    """                        build_ok = build_ok and audited == post_audit and 0 <= planned < checked
                        if parallel_stage:
                            build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_PAYLOAD_TIME 1 ') for line in lines)
                        if prepare_priors:
                            build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_PRIOR_TIME ') for line in lines)""",
)
replace(
    "        modes.append('install-extra-build')",
    """        modes.append('install-extra-build')
        if args.compare_preparation:
            modes.extend(('install-extra-build-parallel-stage', 'install-extra-build-prepare-priors',
                          'install-extra-build-both-prepare'))""",
)
args.output.write_text(source)
