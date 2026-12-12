"""Instrument a disposable selfhost tree to count total and distinct node visits."""
import sys
from pathlib import Path

stage = Path(sys.argv[1]) / 'selfhost'
life = stage / 'checker_lifetimes.goose'
src = life.read_text()
for i, (name, node) in enumerate([('life_eval_void', 'node'), ('life_eval', 'node'),
                                  ('life_eval_block', 'node'), ('life_eval_loop', 'node')]):
    k = src.index('\n', src.index('recursive fn ' + name + '('))
    src = src[:k] + f'\n    trace_visit(p, l, {node}, {i});' + src[k:]
src += """
var trace_seen: u16[>..] = [];
var trace_total: i64[1024] = [0; 1024];
var trace_unique: i64[1024] = [0; 1024];
fn trace_visit(p: const Program&, l: Lifetimes&, node: i64, kind: i64) {
    if node < 0 { return; }
    if trace_seen.len <= node { trace_seen.resize(p.nodes.len, 0); }
    let mode = kind * 2 + (if l.discovery { 0 } else { 1 });
    let idx = mode * 128 + (p.nodes[node].kind as i64);
    let bit = (1 as u16) << mode;
    trace_total[idx]++;
    if (trace_seen[node] & bit) == 0 { trace_unique[idx]++; trace_seen[node] |= bit; }
}
"""
life.write_text(src)
driver = stage / 'driver.goose'
mark = 'let generated = clock_ns();'
driver.write_text(driver.read_text().replace(mark, mark +
    ' for n, i in trace_total { if n > 0 { print(i, " ", n, " ", trace_unique[i]); } }'))
