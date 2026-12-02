#!/usr/bin/env python3
"""Check that the larger receipt leaves the guarded fallback exact."""
import gzip
import json
from pathlib import Path
import sys


root = Path(sys.argv[1])
expected = None
results = []
for jobs in (1, 4, 8):
    for kind in ('ir', 'wasm'):
        name = f'effect-proof-{jobs}-{kind}'
        report = json.loads((root / (name + '.json')).read_text())
        if expected is None:
            expected = report['expected']
        assert expected == report['expected']
        row, = report['rows']
        assert row['returncode'] == 0 and not row['success'], row
        assert row['jobs'] == jobs and row['kind'] == kind, row
        assert row['output'] == expected[kind] and row['warnings'] == expected['warnings'], row
        assert row['compile_installed'] and row['checkpoints'] == [[0, 1028193, 1], [1, 1037136, 1]], row
        assert len(row['packets']) == 4, row
        with gzip.open(root / (name + '.log.gz'), 'rb') as stream:
            trace = stream.read().splitlines()
        seeded, = (i for i, line in enumerate(trace) if line.startswith(b'LIVE_PREP_EARLY_ROOT '))
        received = [list(map(int, line.split()[1:])) for i, line in enumerate(trace) if i > seeded
                    and line.startswith(b'LIVE_EFFECT_RECEIPT_APPLY ')]
        assert received == [[774401, 1329993, 769, 118, 2, 2]], received
        assert b'LIVE_PREP_PREDICTION_VALIDATED' in trace
        assert b'LIVE_PREP_SPEC_COUNT 3013 3355' in trace and b'LIVE_PREP_SPEC_REJECT' in trace
        results.append(dict(result=row, received=received))
print(json.dumps(dict(expected=expected, proof=results), indent=2))
