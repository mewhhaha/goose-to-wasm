"""Instrument a disposable candidate source tree to count walk classifications."""
from pathlib import Path
import sys

stage = Path(sys.argv[1]) / 'selfhost'
life = stage / 'checker_lifetimes.goose'
src = life.read_text()
anchor = 'var slot: i64 = -1;\n    if listed && l.nodes_prepared'
hit = 'if old.first == first && old.element == element { return old; }'
assert src.count(anchor) == src.count(hit) == 1
src = src.replace(anchor, 'walks++; types_seen += count; ' + anchor)
src = src.replace(hit, hit.replace('return old;', 'hits++; reused += count; return old;'))
src += '\nvar walks: i64 = 0; var types_seen: i64 = 0; var hits: i64 = 0; var reused: i64 = 0;\n'
life.write_text(src)
driver = stage / 'driver.goose'
marker = 'let generated = clock_ns();'
driver.write_text(driver.read_text().replace(marker, marker +
                  ' print(walks, " ", types_seen, " ", hits, " ", reused);'))
