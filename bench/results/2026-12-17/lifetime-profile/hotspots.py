"""Resolve main-thread hardware samples with the bootstrap function map."""

import itertools
import json
import os
import struct
import subprocess as sp
import sys
from bisect import bisect_right
from collections import Counter, defaultdict
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[2]))

from compile_lab import EXPECTED, FLAGS, digest

root = Path(sys.argv[1]).resolve()
binary = root / "phases"
event = sys.argv[2]
code, scale = {
    "instructions": (1, 4),
    "cycles": (0, 4),
    "branch_misses": (5, 1 / 80),
    "cache_misses": (3, 1 / 40),
}[event]
os.environ["LP_EVENT"] = str(code)
work = root / "fixture"
names = {
    f"g_fn{r['id']}": r["name"]
    for r in json.loads((root / "map.json").read_text())["function_names"]
}
symbols = {}
for line in sp.check_output(["nm", "-Sn", binary], text=True).splitlines():
    fields = line.split()
    if len(fields) != 4 or fields[2] not in ("T", "t"):
        continue
    addr, size, _, name = fields
    symbols[int(addr, 16)] = (int(size, 16), names.get(name, name))
starts = sorted(symbols)
counts = defaultdict(Counter)
pcs = defaultdict(Counter)
totals = []


def collect(period):
    out = work / "diagnostic.wasm"
    out.unlink(missing_ok=True)
    file = work / "samples.bin"
    file.unlink(missing_ok=True)
    result = sp.run(
        [binary, *FLAGS, "auto", "--wasm-stats", "sample-stats.json", "-o", out],
        cwd=work,
        env=dict(
            os.environ,
            GOOSEW_DAEMON="0",
            LD_PRELOAD=str(root / "sample.so"),
            LP_PERIOD=str(period),
        ),
        text=True,
        stderr=sp.PIPE,
        check=True,
    )
    if digest(out) != EXPECTED:
        raise ValueError("Output mismatch")
    stats = json.loads((work / "sample-stats.json").read_text())
    raw = file.read_bytes()
    base, n = struct.unpack_from("QI", raw)
    stamps = struct.unpack_from(f"{n}Q", raw, 12)
    stages = [list(map(int, r.split())) for r in result.stderr.splitlines()]
    assert len(stamps) == 17 and stamps[-1] - stamps[2] == stats["lifetime_ns"]
    bounds = stamps[3:-1]
    assert [b - a for a, b in itertools.pairwise(bounds)] == [r[2] for r in stages]
    offset = 12 + n * 8
    nsamples = 0
    while offset < len(raw):
        kind, _misc, size = struct.unpack_from("IHH", raw, offset)
        if kind != 9 or size != 24:
            raise ValueError(f"Unexpected perf record {kind}, size {size}")
        pc, t = struct.unpack_from("QQ", raw, offset + 8)
        offset += size
        ix = bisect_right(bounds, t) - 1
        if not 0 <= ix < len(stages):
            continue
        pc -= base
        j = bisect_right(starts, pc) - 1
        start = starts[j]
        size, name = symbols[start]
        if j < 0 or pc >= start + size:
            name = "external"
        counts[stages[ix][0]][name] += 1
        if name in (
            "life_eval",
            "life_eval_void",
            "life_class_call",
            "life_shrink_array",
            "life_replay",
        ):
            pcs[name][pc - start] += 1
        nsamples += 1
    totals.append(
        {
            "period": period,
            "samples": nsamples,
            "instructions": sum(s[3] for s in stages),
        }
    )


for period in [83291, 85009, 81401, 80713, 87943, 82729, 84401, 88211]:
    collect(int(period * scale) + 1)
    print(totals[-1], flush=True)
d = {
    "driver": digest(binary),
    "event": event,
    "pcs": {k: v.most_common(12) for k, v in pcs.items()},
    "samples": totals,
    "groups": {
        k: {"total": v.total(), "top": v.most_common(30)} for k, v in counts.items()
    },
}
(root / (event + ".json")).write_text(json.dumps(d, indent=1) + "\n")
