"""Compare fresh and resident AOT hosts on the same Blot2 revisions and Fibonacci build."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[4]
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--compiler", type=Path, required=True)
ap.add_argument("--host", type=Path, required=True)
ap.add_argument("--stdlib", type=Path, required=True)
ap.add_argument("--rounds", type=int, default=5)
ap.add_argument("--output", type=Path, required=True)
args = ap.parse_args()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


report = dict(compiler=digest(args.compiler), host=digest(args.host), load_start=os.getloadavg(), rows=[])
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    blot = work / "blot"
    shutil.copytree(ROOT / "build/blot2-head-probe", blot)
    entry = blot / "compiler-goose/src/main.goose"
    src = entry.with_name("compile.goose")
    original = src.read_text()
    brace = original.index("{", original.index("fn compile(")) + 1
    fib = work / "fib.wasm"
    guest = ["--entry", "blot_goose_main", "--", "build-project", blot / "benchmarks/idiomatic/fibonacci.blot",
             fib, "--std-root", blot / "std", "--prelude", blot / "std/prelude.blot"]
    outputs = []
    for edit, body in [("prime", ""), ("scalar", " var probe: i64 = 13; probe += 1; "),
                       ("structural", " var v: u8[>..] = [1, 2, 3]; var a: u8[>..]& = v; if a.len > 900 { a.push(8); } ")]:
        src.write_text(original[:brace] + body + original[brace:])
        wasm = work / (edit + ".wasm")
        subprocess.run([args.compiler, entry, "--stdlib", args.stdlib, "--target", "wasm-direct", "--library",
                        "--reachable-program", "--expansion-node-limit", "1000000", "--wasm-memory64", "--jobs", "8",
                        "--wasm-max-pages", "65536", "-O0", "-o", wasm], capture_output=True, check=True)
        outputs.append(wasm)
    report["modules"] = [digest(p) for p in outputs]
    reference = None
    for r in range(args.rounds):
        for mode in (["fresh", "resident"] if r % 2 == 0 else ["resident", "fresh"]):
            timing = work / "timing"
            timing.unlink(missing_ok=True)
            flags = ["--inc-cache", work / f"inc-{mode}-{r}", "--timing-json", timing]
            pipe = work / f"pipe-{r}"
            if mode == "resident":
                os.mkfifo(pipe)
                child = subprocess.Popen([args.host, "--module-list", pipe, *flags, *guest], stdin=subprocess.DEVNULL)
                writer = pipe.open("wb", buffering=0)
            try:
                for i, wasm in enumerate(outputs):
                    fib.unlink(missing_ok=True)
                    start = time.monotonic()
                    if mode == "fresh":
                        subprocess.run([args.host, wasm, *flags, *guest], check=True, stdin=subprocess.DEVNULL)
                    else:
                        writer.write(os.fsencode(wasm) + b"\n")
                        while not timing.exists() or len(timing.read_bytes().splitlines()) <= i:
                            if child.poll() is not None or time.monotonic() - start > 60:
                                raise RuntimeError(f"no completion for {wasm.name}")
                            time.sleep(.0005)
                    wall = (time.monotonic() - start) * 1000
                    meta = json.loads(timing.read_bytes().splitlines()[-1])
                    product = digest(fib)
                    if reference is None:
                        reference = product
                    assert reference == product, wasm
                    report["rows"].append(dict(round=r, mode=mode, edit=wasm.stem, ms=wall, fib=product, **meta))
            finally:
                if mode == "resident":
                    writer.close()
                    assert child.wait(timeout=15) == 0
report["load_end"] = os.getloadavg()
args.output.write_text(json.dumps(report, indent=2) + "\n")
