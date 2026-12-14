"""Join per-instance first-use marks to separate uninstrumented guest compile traces."""

import json
from statistics import median
from pathlib import Path
import sys


def report(root):
    sizes = json.loads((root / "sizes.json").read_text())
    output = (root / "calls").read_text()
    assert len(output) % 5 == 0
    used = {int(output[i : i + 5]) - 20000 for i in range(0, len(output), 5)}
    assert used <= set(range(len(sizes)))
    costs = []
    for f in ("time1", "time2", "time3"):
        times = {}
        for line in (root / f).read_text().splitlines():
            if line.startswith("probe "):
                idx, values, both, alloc = map(int, line.split()[1:])
                times[idx] = both, alloc
        assert set(times) == set(range(len(sizes)))
        costs.append(times)

    def cost(i, column):
        return median(run[i][column] for run in costs)

    def total(ids):
        return dict(
            functions=len(ids),
            body_bytes=sum(sizes[i] for i in ids),
            optimization_and_allocation_ns=sum(cost(i, 0) for i in ids),
            allocation_ns=sum(cost(i, 1) for i in ids),
        )

    return dict(
        all=total(range(len(sizes))),
        entered=total(used),
        uncalled=total(set(range(len(sizes))) - used),
    )


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1])), indent=2))
