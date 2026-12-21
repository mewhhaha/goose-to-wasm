"""Keep a smaller input only if it preserves the original semantic difference."""
import hashlib
import json
import re
import time

from .matrix import FAILURES


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def signature(rows, issues):
    shape = []
    for row in rows:
        shape.append([row['config'], row['phase'], row['exit'], row['trap'], sorted(row['warnings'])])
    return fingerprint([issues, shape])


def exception_key(case, rows):
    # A decision applies only to these exact inputs and observations.
    observations = [[row[k] for k in ('config', 'phase', 'stdout', 'exit', 'warnings', 'trap')] for row in rows]
    return fingerprint([case, observations])


def candidates(case):
    source = case['source']
    lines = source.splitlines(keepends=True)
    # Try large chunks first, then statements, fields, expressions and constants.
    size = len(lines) // 2
    while size:
        for i in range(0, len(lines), size):
            yield dict(case, source=''.join(lines[:i] + lines[i+size:]))
        size //= 2
    patterns = [(r'\b(?:fn|struct|enum)\s+[^{}]*\{[^{}]*\}', ''),
                (r'[^;{}\n]+;', ''), (r'\b\w+\s*:\s*\w+\s*,\s*', ''),
                (r':\s*\w+(?:\[[^\]\n]*\])?\s*(?==)', ''),
                (r'\([^(){};]+\)', '0'), (r'\b\w+\s*[+*/-]\s*(\w+)\b', r'\1'),
                (r'\b(?:0x[0-9a-fA-F]+|[1-9][0-9]*)\b', '0')]
    for pattern, replacement in patterns:
        for match in re.finditer(pattern, source):
            yield dict(case, source=source[:match.start()] + match.expand(replacement) + source[match.end():])
    data = case.get('stdin', '')
    if data:
        for shorter in ('', data[:len(data)//2], data[len(data)//2:]):
            yield dict(case, stdin=shorter)


def reduce_case(case, observe, compare, limit):
    started = time.monotonic()
    original = observe(case)
    issues = compare(case, original)
    if not issues or any(row['phase'] in FAILURES - {'crash', 'emit-error'} for row in original):
        raise ValueError('Need a reproducible semantic disagreement, compiler error or crash')
    key = signature(original, issues)
    attempts = 0
    best, rows = case, original
    seen = {fingerprint(case)}
    while attempts < limit:
        for trial in candidates(best):
            if attempts >= limit:
                break
            digest = fingerprint(trial)
            if digest in seen or not trial['source'].strip():
                continue
            seen.add(digest)
            result = observe(trial)
            attempts += 1
            if signature(result, compare(trial, result)) == key:
                best, rows = trial, result
                break
        else:
            break
    repeated = observe(best)
    stable = exception_key(best, repeated) == exception_key(best, rows)
    return dict(original=case, reduced=best, original_results=original, reduced_results=rows,
                replay_results=repeated, stable=stable, signature=key, issues=issues,
                attempts=attempts, seconds=round(time.monotonic()-started, 3))
