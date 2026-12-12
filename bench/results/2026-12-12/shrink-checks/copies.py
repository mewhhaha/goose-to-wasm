"""Measure Store copies in fresh instances. Every module checks its result."""

import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

import wasmtime

from engine import digest


def measure(before, after, dest, rounds):
    hosts = [("before", before), ("after", after)]
    report = {"sha256": {k: digest(v) for k, v in hosts}, "runs": []}
    with tempfile.TemporaryDirectory() as work:
        for dst, src, count in [(65536, 0, 4096), (0, 65536, 4096), (8, 0, 1024)]:
            wat = f"""(module (memory (export "memory") i64 2 2)
  (func (export "_start") (local $i i32)
    (i32.store8 (i64.const {src}) (i32.const 77))
    (loop $again
       (memory.copy (i64.const {dst}) (i64.const {src}) (i64.const 65536))
       (local.tee $i (i32.add (local.get $i) (i32.const 1)))
       (br_if $again (i32.lt_u (i32.const {count}))))
    (if (i32.ne (i32.load8_u (i64.const {dst})) (i32.const 77)) (then unreachable))))"""
            wasm = Path(work) / "copy.wasm"
            wasm.write_bytes(wasmtime.wat2wasm(wat))
            timing = Path(work) / "timing.json"
            for i in range(rounds):
                for key, host in hosts[::-1] if i % 2 else hosts:
                    timing.unlink(missing_ok=True)
                    subprocess.run([host, "--memory-limit-mib", "32", "--timing-json", timing, wasm],
                                   cwd=work, check=True)
                    t = json.loads(timing.read_text())
                    report["runs"].append(dict(name=f"{src} to {dst}", host=key, round=i+1,
                                               count=count, wasm=digest(wasm), run_ns=t["run_ns"],
                                               cpu_ns=t["cpu_ns"], retired=t["retired"]))
            dest.write_text(json.dumps(report, indent=2) + "\n")
            for key, _ in hosts:
                times = [r["cpu_ns"] for r in report["runs"] if r["host"] == key and
                         r["name"] == f"{src} to {dst}"]
                print(src, dst, key, statistics.median(times) / 1e6, flush=True)


if __name__ == "__main__":
    measure(*(Path(x).resolve() for x in sys.argv[1:4]), int(sys.argv[4]))
