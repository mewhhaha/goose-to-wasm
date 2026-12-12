"""Measure nonoverlapping parts of life_check_attempt with the counter host."""
import sys
from pathlib import Path

life = Path(sys.argv[1]) / 'selfhost/checker_lifetimes.goose'
src = 'import os;\n' + life.read_text()
a = src.index('fn life_check_attempt(')
body = src[a:]
markers = [
    ('    var scope_ranges:', None),
    ('    let omit_reads = life_prepare_nodes(', 'setup'),
    ('    let want_disk_life =', 'nodes'),
    ('    life_prepare_modular(', 'bodies'),
    ('    l.effect_heads.resize(', 'modular'),
    ('    var reclaim_at:', 'tables'),
    ('    l.settled_global_epoch =', 'discovery'),
    ('    if l.isl.hits > 0 { life_isl_collect_global_shrinks', 'validation'),
    ('    if par_val_merged > 0 && l.val_errors.len > 0', 'global_checks'),
]
for marker, label in markers:
    assert body.count(marker) == 1, marker
    probe = 'var mark = clock_ns();' if not label else f'print("{label} ", clock_ns() - mark); mark = clock_ns();'
    body = body.replace(marker, '    ' + probe + '\n' + marker)
life.write_text(src[:a] + body)
