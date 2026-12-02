#!/usr/bin/env python3
"""Retain traces when a prepare prediction is missing."""
from pathlib import Path
import sys


source = Path(sys.argv[1]).read_text()
old = """        if predicted and triple and regular != 'ordinary' and not args.prediction_miss:
            if b'LIVE_PREP_PREDICTION_VALIDATED\\n' not in lines:
                raise RuntimeError('missing validation of the predicted prepare roots')
"""
new = """        prediction_ok = (not (predicted and triple and regular != 'ordinary' and not args.prediction_miss)
                         or b'LIVE_PREP_PREDICTION_VALIDATED\\n' in lines)
"""
assert source.count(old) == 1
source = source.replace(old, new)
old = "        success = (replica_ok and shadow_ok and proc.returncode == 0"
assert source.count(old) == 1
source = source.replace(old, "        success = (prediction_ok and replica_ok and shadow_ok and proc.returncode == 0")

def replace_once(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new)


replace_once(
    "p.add_argument('--compare-sibling-peers', action='store_true')",
    """p.add_argument('--compare-sibling-peers', action='store_true')
p.add_argument('--compare-prepare-reuse', action='store_true')""",
)
replace_once(
    "        arm = mode\n        reference =",
    """        arm = mode
        if mode == 'install-cohort':
            mode = 'install'
        reference =""",
)
replace_once(
    "        tokens = args.sibling_peers",
    "        tokens = args.sibling_peers if not args.compare_prepare_reuse or arm == 'install-cohort' else None",
)
replace_once(
    "                if args.sibling_body_tokens and (not args.compare_sibling_bodies or keyed):",
    """                if (args.sibling_body_tokens and (not args.compare_sibling_bodies or keyed)
                        and (not args.compare_prepare_reuse or arm == 'install-cohort')):""",
)
replace_once(
    "    for index in range(args.rounds if args.only is None else 0):",
    """    if args.compare_prepare_reuse:
        assert args.no_proof and args.only is None and args.sibling_peers
        modes = ['ordinary', 'install', 'install-receipt-both', 'install-cohort']
    for index in range(args.rounds if args.only is None else 0):""",
)

Path(sys.argv[2]).write_text(source)
