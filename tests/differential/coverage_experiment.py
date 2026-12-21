"""Measure edge-driven selection and uniform sampling of one frozen manifest."""
import argparse
from array import array
from collections import Counter
from itertools import combinations
import json
import os
from pathlib import Path
import random
import subprocess
import tempfile
import time

from tests.conformance import ROOT, digest


def measure(strategy, cases, probe, out, seed, budget):
    folder = out / strategy
    folder.mkdir()
    rng = random.Random(seed)
    deck = cases.copy()
    rng.shuffle(deck)
    edges = set()
    retained = {}
    tags, gains = Counter(), Counter()
    pairs = set()
    records = []
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        src = work / 'main.goose'
        hits = work / 'edges'
        env = dict(os.environ, GOOSE_EDGE_FILE=str(hits), LLVM_PROFILE_FILE=str(folder / '%m.profraw'))
        cmd = [probe, src, '--target', 'native', '--stdlib', ROOT / 'stdlib',
               '--jobs', '1', '-O2', '--standalone', '-o', work / 'out.c']
        start = time.monotonic()
        while deck and time.monotonic() - start < budget:
            index = -1
            if strategy == 'guided':
                # Choose among the next 16 draws. Prefer unseen features,
                # then features with high recent edge yield per visit.
                def priority(i):
                    labels = deck[i]['tags']
                    return (sum(t not in tags for t in labels),
                            sum(gains[t] / (1 + tags[t]) for t in labels))
                index = max(range(-min(16, len(deck)), 0), key=priority)
            case = deck.pop(index)
            src.write_text(case['source'])
            hits.unlink(missing_ok=True)
            result = subprocess.run(cmd, cwd=work, env=env, capture_output=True, timeout=30)
            expected = int(case['intent'] == 'type-error')
            if result.returncode != expected or not hits.is_file():
                raise RuntimeError((case['id'], result.returncode, result.stderr[:300]))
            visited = set(array('I', hits.read_bytes()))
            new = len(visited - edges)
            if new:
                retained[case['id']] = (case, visited)
            edges.update(visited)
            tags.update(case['tags'])
            for tag in case['tags']:
                gains[tag] = gains[tag] * 0.5 + new
            pairs.update(combinations(sorted(case['tags']), 2))
            records.append(dict(id=case['id'], new_edges=new, total_edges=len(edges), tags=case['tags']))
        elapsed = time.monotonic() - start
    # Prefer the smallest witnesses among those that added edges.
    needed = edges.copy()
    with (folder / 'witnesses.jsonl').open('w') as stream:
        for case, visited in sorted(retained.values(), key=lambda pair: len(pair[0]['source'])):
            if needed.intersection(visited):
                stream.write(json.dumps(case)+'\n')
                needed.difference_update(visited)
    assert not needed
    profiles = list(folder.glob('*.profraw'))
    data = folder / 'total.profdata'
    subprocess.run(['llvm-profdata', 'merge', '-sparse', *profiles, '-o', data], check=True)
    stats = json.loads(subprocess.check_output(['llvm-cov', 'export', '-summary-only', probe,
                                                '-instr-profile=' + str(data)]))
    branches = stats['data'][0]['totals']['branches']
    (folder / 'selection.json').write_text(json.dumps(records, indent=1)+'\n')
    return dict(seconds=round(elapsed, 2), sampled=len(records), edges=len(edges), branches=branches,
                pairs=len(pairs), witnesses=len((folder/'witnesses.jsonl').read_text().splitlines()))



def observations(run, folder):
    """Join the selection to the live matrix. Never infer defects from branch hits."""
    selected = {c['id'] for c in json.loads((folder/'selection.json').read_text())}
    counts = Counter()
    with (run/'results.jsonl').open() as stream:
        for line in stream:
            row = json.loads(line)
            if row['id'] in selected:
                outcome = row['phase']
                if row['trap']:
                    outcome = 'trap'
                counts[outcome] += 1
    if sum(counts.values()) != 8 * len(selected):
        raise ValueError('Coverage comparison needs a complete matrix')
    mismatches = selected.intersection(json.loads((run/'differences.json').read_text()))
    causes = set()
    reduction = 0
    if mismatches:
        # Keep triage separate from pass criteria. Only reviewed compiler
        # defects count, and duplicated reproducers share their cause.
        decisions = json.loads((run/'triage.json').read_text())
        for name in mismatches:
            record = decisions[name]
            if record['category'] == 'compiler':
                causes.add(record['cause'])
            reduction += record['reduction_seconds']
    return dict(observations=counts, confirmed_defects=len(causes), reduction_seconds=reduction)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--probe', type=Path, required=True)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--seconds', type=float, default=30)
    parser.add_argument('--seed', type=int, default=1)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    manifest = args.run / 'manifest.jsonl'
    meta = json.loads((args.run / 'run.json').read_text())
    if digest(manifest) != meta['manifest_sha256']:
        raise ValueError('Input manifest changed')
    cases = [json.loads(line) for line in manifest.read_text().splitlines()]
    probe = args.probe.resolve()
    report = dict(seed=args.seed, budget_per_strategy=args.seconds, probe=digest(probe),
                  corpus=digest(manifest), llvm=subprocess.check_output(['llvm-cov', '--version'], text=True))
    for strategy in ('random', 'guided'):
        report[strategy] = measure(strategy, cases, probe, out, args.seed, args.seconds)
        report[strategy].update(observations(args.run, out / strategy))
    (out / 'summary.json').write_text(json.dumps(report, indent=2)+'\n')
    print(report)


if __name__ == '__main__':
    main()
