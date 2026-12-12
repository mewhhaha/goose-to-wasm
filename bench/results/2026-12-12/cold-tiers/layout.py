"""Measure which final function bodies use layout globals observed to change in aot-stream."""

from io import BytesIO
from pathlib import Path
import json
import re
import subprocess
import sys
import hashlib

from coverage import sections, read


def inspect(path):
    data = path.read_bytes()
    code = BytesIO(dict(sections(BytesIO(data[8:])))[b"\x0a"])
    sizes = []
    for i in range(read(code)):
        sizes.append(read(code))
        code.seek(sizes[-1], 1)
    assert not code.read()
    facts = []
    with subprocess.Popen(["wasm-objdump", "-d", path], stdout=subprocess.PIPE) as proc:
        for line in proc.stdout:
            if b" func[" in line and b"|" not in line:
                facts.append(set())
            elif b"global." in line:
                m = re.search(rb"\|\s*global\.(?:get|set) (\d+)", line)
                if m:
                    facts[-1].add(int(m[1]))
            elif b"call" in line and re.search(
                rb"\|\s*(?:return_call|call_indirect|call_ref)", line
            ):
                facts[-1].add(-1)
        if proc.wait():
            raise ValueError(path)
    assert len(facts) == len(sizes)

    def total(pred):
        ids = [i for i, f in enumerate(facts) if pred(f)]
        return dict(functions=len(ids), body_bytes=sum(sizes[i] for i in ids))

    dirty = {6, 8, 9, 10}
    return dict(
        sha256=hashlib.sha256(data).hexdigest(),
        wabt=subprocess.check_output(["wasm-objdump", "--version"], text=True).strip(),
        all=total(lambda f: True),
        by_global={g: total(lambda f: g in f) for g in sorted(dirty)},
        no_globals_or_indirect=total(lambda f: not f),
        independent=total(lambda f: f.isdisjoint(dirty | {-1})),
        deferred_stack_limit=total(lambda f: f.isdisjoint({-1, 6, 8, 9})),
        deferred_layout=total(lambda f: -1 not in f),
    )


if __name__ == "__main__":
    print(json.dumps(inspect(Path(sys.argv[1])), indent=2))
