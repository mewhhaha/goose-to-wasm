"""Time an editor's atomic save through the watcher's next successful Wasm build."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import queue
import shutil
import struct
import select
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blot2-rebuilds"))
from measure import ROOT, digest, tree_digest
from watch import output_reader, ready


class SourceOpens:
    """Observe the first compiler read of the edited file after its atomic replacement."""

    def __init__(self, source):
        libc = ctypes.CDLL(None, use_errno=True)
        self.fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "inotify_init1")
        if libc.inotify_add_watch(self.fd, os.fsencode(source.parent), 0x20) < 0:  # IN_OPEN
            os.close(self.fd)
            raise OSError(ctypes.get_errno(), "inotify_add_watch")
        self.name = os.fsencode(source.name)

    def first_read(self):
        while select.select([self.fd], [], [], 30)[0]:
            data = os.read(self.fd, 16384)
            offset = 0
            while offset < len(data):
                _, mask, _, length = struct.unpack_from("iIII", data, offset)
                offset += 16
                name = data[offset:offset + length].rstrip(b"\0")
                if mask & 0x20 and name == self.name:
                    return time.perf_counter()
                offset += length
        raise TimeoutError("watcher did not open the edited file")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compilers", type=Path, nargs=2)
    parser.add_argument("--blot", type=Path, default=ROOT / "build/blot2-head-probe")
    parser.add_argument("--stdlib", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    binaries = [p.resolve() for p in args.compilers]
    report = dict(compilers=[dict(path=str(p), sha256=digest(p)) for p in binaries],
                  source=tree_digest(args.blot), stdlib=tree_digest(args.stdlib), jobs=8,
                  load_start=os.getloadavg(), rows=[])
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        shutil.copytree(args.blot, work / "blot")
        main = work / "blot/compiler-goose/src/main.goose"
        source = main.with_name("compile.goose")
        original = source.read_text()
        brace = original.index("{", original.index("fn compile(")) + 1
        flags = [main, "--stdlib", args.stdlib.resolve(), "--jobs", "8", "--library",
                 "--reachable-program", "--expansion-node-limit", "1000000",
                 "--wasm-memory64", "--wasm-max-pages", "65536", "-O0"]
        for n in range(args.rounds):
            # Sample several offsets into the 100 ms polling period.
            pause = (120 + 19 * n % 100) / 1000
            for step in range(2):
                i = (n + step) % 2
                source.write_text(original)
                out = work / "out.wasm"
                cmd = [binaries[i], *flags, "--watch", "--cache-dir", work / f"cache-{n}-{i}", "-o", out]
                with subprocess.Popen(cmd, cwd=work, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL) as proc:
                    messages = queue.Queue()
                    reader = threading.Thread(target=output_reader, args=(proc.stderr, messages), daemon=True)
                    reader.start()
                    try:
                        ready(messages)
                        time.sleep(pause)
                        subscriptions = sum(
                            entry.read_text().count("inotify wd:")
                            for entry in Path(f"/proc/{proc.pid}/fdinfo").iterdir()
                            if entry.exists()
                        )
                        if i == 1 and not subscriptions:
                            raise RuntimeError("native watch session has no file subscriptions")
                        edit = f" var probe: i64 = {n}; probe += 1; "
                        pending = source.with_suffix(".tmp")
                        pending.write_text(original[:brace] + edit + original[brace:])
                        opens = SourceOpens(source)
                        try:
                            start = time.perf_counter()
                            pending.replace(source)
                            observed = opens.first_read()
                        finally:
                            os.close(opens.fd)
                        warnings = ready(messages)
                        elapsed = time.perf_counter() - start
                    finally:
                        proc.terminate()
                        proc.wait(timeout=15)
                        reader.join()
                one = subprocess.run([binaries[0], *flags, "-o", work / "plain.wasm"],
                                     cwd=work, capture_output=True, check=True)
                expected = digest(work / "plain.wasm")
                assert digest(out) == expected and one.stderr == warnings
                report["rows"].append(dict(round=n, variant=i, subscriptions=subscriptions, pause_ms=pause * 1000,
                                           ms=elapsed * 1000, first_read_ms=(observed - start) * 1000, wasm=expected))
    report["load_end"] = os.getloadavg()
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
