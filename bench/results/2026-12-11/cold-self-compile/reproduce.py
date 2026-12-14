"""Reproduce the full builds on Linux, using the Dec 11 timing helpers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
REV = "755c04b45ef71cf2fd48ef229a01437f57a818ab"
ARGS = ["selfhost/main.goose", "--stdlib", "stdlib", "--wasm-memory64",
        "--wasm-max-pages", "4194304", "-O2"]


def stock(work, compilers, host):
    sys.path.insert(0, str(HERE.parent / "selfhost-wtime-aot"))
    from measure import measure

    frozen = work / "frozen"
    frozen.mkdir()
    with subprocess.Popen(["git", "archive", REV, "selfhost/*.goose", "stdlib", "native"],
                          stdout=subprocess.PIPE) as archive:
        with tarfile.open(fileobj=archive.stdout, mode="r|") as files:
            files.extractall(frozen, filter="data")
        if archive.wait():
            raise RuntimeError("Could not freeze compiler sources")
    guest = {k: work / f"{k}.wasm" for k in compilers}
    for name, module in guest.items():
        subprocess.run([compilers["base"], *ARGS, "-o", module], check=True,
                       cwd=frozen if name == "base" else Path.cwd(), stdin=subprocess.DEVNULL)
    reference = guest["base"].read_bytes()
    hashes = {k: hashlib.sha256(path.read_bytes()).hexdigest() for k, path in guest.items()}
    if hashes != json.loads((HERE / "results.json").read_text())["sha256"]:
        raise ValueError(f"Check compiler and source revisions. Got {hashes}")
    output, stats, timing = (work / f"perf.{ext}" for ext in ("out", "stats", "time"))

    def trial(mode, name):
        if mode.startswith("native"):
            cmd = [compilers[name], "--jobs", mode[-1]]
        else:
            cmd = [host, "--memory-limit-mib", "262144", guest[name], "--timing-json", timing]
            if mode == "warm":
                cmd.extend(["--cache", work / (name + ".cache")])
            cmd.append("--")
        cmd.extend([*ARGS, "--wasm-stats", stats, "-o", output])
        return measure(cmd, frozen, output, reference, stats, timing)

    # Prime only the separate precompiled control. Cold commands never pass --cache.
    for name in guest:
        trial("warm", name)
    modes = ["cold", "native1", "warm", "native8"]
    pairs = {mode: [] for mode in modes}
    for i in range(8):
        j = i % len(modes)
        for mode in modes[j:] + modes[:j]:
            order = reversed(guest) if i % 2 else guest
            pairs[mode].append({name: trial(mode, name) for name in order})
    (work / "results.json").write_text(json.dumps(dict(sha256=hashes, pairs=pairs), indent=2) + "\n")


def parallel(work, base):
    sys.path.insert(0, str(HERE.parent / "parallel-wasm-emission"))
    import prepare
    import measure

    # Change just the lifetime checker in the earlier worker experiment.
    prepare.WORK = work
    prepare.EXPECTED.update(
        parallel="398d8906d91a786bbca55c4132a11aec0df45b32172e8255c3b4bf809bf5e296",
        slow="380323b90cd5dfb2f8ab742a41f8aaf45462556b49b3086b28278e91db97a8cb")
    source = Path("selfhost/checker_lifetimes.goose").read_bytes()
    make_guest = prepare.make_guest

    def build(cc, name):
        if name != "base":
            (prepare.D / "src/checker_lifetimes.goose").write_bytes(source)
        make_guest(cc, name)

    prepare.make_guest = build
    sys.argv[1:] = [str(base)]
    prepare.main()
    rows = []
    for i in range(6):
        order = ["parallel", "base"] if i % 2 else ["base", "parallel"]
        rows.append({n: measure.trial(n, 4 if n == "parallel" else 1, cold=True) for n in order})
    (work / "parallel.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("base", "candidate", "host", "work"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--parallel", action="store_true", help="run only the private worker experiment")
    opts = parser.parse_args()
    os.environ["GOOSEW_DAEMON"] = "0"
    target = opts.work.resolve()
    target.mkdir(parents=True)
    if opts.parallel:
        parallel(target, opts.base.resolve())
    else:
        stock(target, {"base": opts.base.resolve(), "candidate": opts.candidate.resolve()}, opts.host.resolve())
