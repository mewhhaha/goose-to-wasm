"""Check whether the x64 Store change moved application instructions."""

from itertools import groupby
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from engine import CASES, ROOT, digest


def compare(compiler, before, after, dest):
    cases = json.loads(Path(__file__).with_name("runtime.json").read_text())["cases"]
    report = {"tools": [digest(t) for t in (compiler, before, after)], "cases": {}}
    with tempfile.TemporaryDirectory() as work:
        for name in CASES:
            mandelbrot = name == "mandelbrot"
            src = Path("bench/langbench" if mandelbrot else "examples") / f"{name}.goose"
            wasm = Path(work) / f"{name}.wasm"
            subprocess.run([compiler, src, "--stdlib", "stdlib", "-O2", "-o", wasm], cwd=ROOT, check=True)
            assert digest(wasm) == cases[name]["wasm32"]
            texts = []
            for key, host in [("before", before), ("after", after)]:
                binary = Path(work) / f"{name}-{key}.so"
                result = subprocess.check_output([host, "--cache", binary, wasm], cwd=work,
                                                 input=b"2048 1000 1\n" if mandelbrot else b"")
                if mandelbrot:
                    result = result.splitlines()[0]

                assert hashlib.sha256(result).hexdigest() == cases[name]["result"]
                text = binary.with_suffix(".bin")
                subprocess.run(["objcopy", "-O", "binary", "--only-section=.text", binary, text], check=True)
                texts.append(text.read_bytes())
            a, b = texts
            diff = [i for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y]
            spans = []
            for _, group in groupby(enumerate(diff), lambda pair: pair[1] - pair[0]):
                ids = [idx for _, idx in group]
                spans.append([ids[0], ids[-1] + 1])
            report["cases"][name] = dict(size=len(a), changed=len(diff), spans=spans,
                                          before=hashlib.sha256(a).hexdigest(),
                                          after=hashlib.sha256(b).hexdigest())
            print(name, len(a), len(diff), min(diff), max(diff), flush=True)
            dest.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    compare(*(Path(x).resolve() for x in sys.argv[1:]))
