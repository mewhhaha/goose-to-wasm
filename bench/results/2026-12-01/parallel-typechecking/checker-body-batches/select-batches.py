#!/usr/bin/env python3
"""Order repeatedly observed, disjoint checker subtrees by serial demand."""
import argparse
import json
from pathlib import Path
from statistics import median


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('report', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('--rule', choices=('no_new_specs', 'no_new_types_or_specs', 'no_new_types_specs_or_effects'),
                    default='no_new_types_specs_or_effects')
parser.add_argument('--count', type=int, default=20)
args = parser.parse_args()
profiles = json.loads(args.report.read_text())
runs = [{b['fn']: b for b in profile[args.rule]['largest']} for profile in profiles]
common = set.intersection(*(set(run) for run in runs))
priority = sorted(common, key=lambda fn: (-median(run[fn]['duration_ns'] for run in runs), fn))
chosen = set(priority[:args.count])
order = sorted(chosen, key=lambda fn: (median(run[fn]['lead_ns'] for run in runs), fn))
args.output.write_text(''.join(f'{fn}\n' for fn in order))
items = [dict(fn=fn, median_ns=median(run[fn]['duration_ns'] for run in runs),
              median_lead_ns=median(run[fn]['lead_ns'] for run in runs)) for fn in order]
print(json.dumps(items, indent=2))
