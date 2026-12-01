"""Summarize node relocation against both ordinary and installer controls."""
from pathlib import Path
import sys

experiment = Path(__file__).resolve().parents[1]
summary = experiment / "stream-adoption/phase-summary.py"
source = summary.read_text()


def replace(original, replacement):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, replacement, 1)


replace("    if 'span.prefix.wall_ms' in data:",
        """    if 'nodes.0.appends' in data and 'nodes.1.appends' in data:
        data['node_appends_ms'] = data['nodes.0.appends'] + data['nodes.1.appends']
        data['node_prefix_ms'] = data['nodes.0.prefix'] + data['nodes.1.prefix']
    if 'span.prefix.wall_ms' in data:""")
replace("for baseline in ('ordinary', 'install'):",
        "for baseline in ('ordinary', 'reference-ordinary', 'previous-combined', 'inline-combined'):")
sys.argv += ["--estimator", str(experiment / "batched-replay/batch-evaluate.py")]
exec(compile(source, str(summary), "exec"), {"__name__": "__main__"})
