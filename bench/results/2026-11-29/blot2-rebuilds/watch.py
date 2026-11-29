"""Time isolated watch sessions on the same sequence of frozen Blot2 edits (Linux)."""
import argparse
import json
import os
from pathlib import Path
import queue
import shutil
import signal
import subprocess
import tempfile
import threading
import time

from measure import ROOT, digest, tree_digest


def output_reader(stream, messages):
    for line in stream:
        messages.put(line)
    messages.put(None)


def ready(messages):
    stderr = bytearray()
    while True:
        line = messages.get(timeout=90)
        if line is None:
            raise RuntimeError(stderr.decode())
        if line == b"goosew: watching for changes\n":
            return bytes(stderr)
        stderr.extend(line)


def cpu_ms(pid):
    ticks = Path(f"/proc/{pid}/stat").read_text().rpartition(") ")[2].split()
    return 1000 * (int(ticks[11]) + int(ticks[12])) / os.sysconf("SC_CLK_TCK")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compilers", type=Path, nargs="+")
    parser.add_argument("--stdlib", type=Path, required=True)
    parser.add_argument("--blot", type=Path, default=ROOT / "build/blot2-head-probe")
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    bins = [p.resolve() for p in args.compilers]
    report = dict(compilers=[dict(path=str(p), sha256=digest(p)) for p in bins],
                  source=tree_digest(args.blot), stdlib=tree_digest(args.stdlib),
                  jobs=8, load_start=os.getloadavg(), rows=[])
    with tempfile.TemporaryDirectory() as tmp:
        w = Path(tmp)
        shutil.copytree(args.blot, w / "blot")
        entry = w / "blot/compiler-goose/src/main.goose"
        src = entry.with_name("compile.goose")
        original = src.read_text()
        split = original.index("{", original.index("fn compile(")) + 1
        flags = [entry, "--stdlib", args.stdlib.resolve(), "--jobs", "8", "--library",
                 "--reachable-program", "--expansion-node-limit", "1000000",
                 "--wasm-memory64", "--wasm-max-pages", "65536", "-O0"]
        sessions = []
        try:
            for i, exe in enumerate(bins):
                p = subprocess.Popen([exe, *flags, "--watch", "--cache-dir", w / f"cache{i}",
                                      "-o", w / f"out{i}", "--wasm-stats", w / f"s{i}"],
                                     cwd=w, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
                messages = queue.Queue()
                sessions.append((p, messages))
                threading.Thread(target=output_reader, args=(p.stderr, messages), daemon=True).start()
                ready(messages)
                p.send_signal(signal.SIGSTOP)
            for rev in range(1, args.rounds * 2 + 1):
                kind = "scalar" if rev % 2 else "structural"
                body = f" var probe: i64 = {rev}; probe += 1; "
                if kind == "structural":
                    items = ", ".join(str(k) for k in range(rev + 2))
                    body = f" var p: u8[>..] = [{items}]; var v: u8[>..]& = p; if v.len > 1000 {{ v.push(1); }} "
                pending = src.with_suffix(".tmp")
                pending.write_text(original[:split] + body + original[split:])
                pending.replace(src)
                ref = subprocess.run([bins[0], *flags, "-o", w / "plain"], cwd=w, check=True, capture_output=True)
                expected = digest(w / "plain")
                for step in range(len(bins)):
                    i = ((rev - 1) // 2 + step) % len(bins)
                    p, messages = sessions[i]
                    cpu, wall = cpu_ms(p.pid), time.perf_counter()
                    p.send_signal(signal.SIGCONT)
                    stderr = ready(messages)
                    elapsed = (time.perf_counter() - wall) * 1000
                    used = cpu_ms(p.pid) - cpu
                    p.send_signal(signal.SIGSTOP)
                    stats = json.loads((w / f"s{i}").read_bytes())
                    assert expected == digest(w / f"out{i}") and stderr == ref.stderr
                    report["rows"].append(dict(revision=rev, variant=i, edit=kind, ms=elapsed,
                                               cpu_ms=used, wasm=expected, **{k: v for k, v in stats.items()
                                               if k.endswith("_ns") or k.startswith(("reused_", "life_"))}))
        finally:
            for p, _ in sessions:
                p.terminate()
                p.send_signal(signal.SIGCONT)
                p.wait()
                p.stderr.close()
    report["load_end"] = os.getloadavg()
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
