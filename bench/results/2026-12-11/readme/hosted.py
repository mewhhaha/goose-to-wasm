"""Time the guest entry point of the same portable compiler on three hosts."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def measure(work, native, module, wtime, aot):
    node = Path(shutil.which("node"))
    runner = Path("scripts/run_wasm.mjs").resolve()
    hosts = {"v8": [node, runner, module], "wtime": [wtime, module],
             "aot": [aot, module, "--cache", work / "prepared.cache"]}
    tools = dict(node=node, runner=runner, module=module, wtime=wtime, aot=aot, native=native)
    report = dict(sha256={k: digest(v) for k, v in tools.items()}, outputs={}, rounds=[])
    output = work / "out.wasm"
    timing = work / "timing.json"
    cases = ("maze", "sorting")

    def build(engine, case):
        args = [f"examples/{case}.goose", "--stdlib", "stdlib", "-O0", "-o", output]
        cmd = [native] if engine == "native" else [*hosts[engine], "--timing-json", timing, "--"]
        output.unlink(missing_ok=True)
        timing.unlink(missing_ok=True)
        subprocess.run([*cmd, *args], check=True, stdin=subprocess.DEVNULL)
        if engine == "native":
            report["outputs"][case] = digest(output)
            return
        if digest(output) != report["outputs"][case]:
            raise ValueError((engine, case))
        t = json.loads(timing.read_text())
        return t["start_function_ns"] if "start_function_ns" in t else t["run_ns"]

    for case in cases:
        build("native", case)
    build("aot", "maze")
    for i in range(6):
        order = list(hosts)
        j = i // 2
        order = order[j:] + order[:j]
        row = dict(load=os.getloadavg()[0])
        for engine in reversed(order) if i % 2 else order:
            row[engine] = {case: build(engine, case) for case in cases}
        report["rounds"].append(row)
    Path("build/hosted.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    os.environ["GOOSEW_DAEMON"] = "0"
    with tempfile.TemporaryDirectory() as temp:
        measure(Path(temp), *(Path(arg).resolve() for arg in sys.argv[1:]))
