"""Measure the completed dependency exchange on selected frozen Blot2 calls."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

WASM = "07cec808766d873b747e9e01d15ced1e1575a1115494400f53d1b14b92cf92fa"
IR = "31529c73966db8db36a1c957900357d39bcf517ca6472c85f29b9b4586376d5e"
WARNINGS = "5bc327d52343e1b1eb7772a3888bf7a156da8b4eadc9f4aa687cee0b924140fd"
CLOSURE = "9603:9854:660668"
SMALL = "450535:450606:450156"
WINDOWS = (
    "9246:9854:660668", "9417:9854:660668", CLOSURE, "9674:9854:660668", "9721:9854:660668",
    "9246:9603:323611", "9417:9721:546908", "1038202:1038519:1034809",
    "188418:189256:226773", "188432:189256:226773",
    "698462:698743:787324", "698483:698743:787324",
)
SLOT_FIELDS = ("token", "producer", "worker", "producer_reason", "start", "published",
               "requested", "received", "effects", "rejection", "actual", "expected")
TABLE_FIELDS = ("nodes", "types", "symbols", "diagnostics", "specializations", "scopes", "bodies", "effects")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def collect_slots(old_trace):
    with gzip.open(old_trace, "rt") as stream:
        reference = next(row for row in json.load(stream)["rows"] if row.get("pair") == CLOSURE)
    early, ordered, predecessor = (Counter(reference[phase]["body_tokens"])
                                   for phase in ("early", "serial", "predecessor"))
    tokens = sorted(((early - ordered) & predecessor).keys())
    assert len(tokens) == 40 and 6101 in tokens
    return tokens


def parse_log(log):
    slots, phases, bodies, packets, diagnostics = [], {}, {}, {}, []
    limits = []
    for line in log.splitlines(keepends=True):
        tag, _, rest = line.partition(b" ")
        if tag == b"PEER_SLOT":
            slots.append(dict(zip(SLOT_FIELDS, map(int, rest.split()), strict=True)))
        elif tag == b"PEER_DEPENDENCY":
            slots[-1]["packet"] = list(map(int, rest.split()))
        elif tag == b"PEER_LIMITS":
            limits = list(map(int, rest.split()))
        elif tag in (b"PEER_EARLY", b"PEER_ORDERED"):
            packets[tag.decode()] = list(map(int, rest.split()))
        elif tag == b"LOOK_BODIES":
            role, *tokens = rest.split()
            bodies[role.decode()] = list(map(int, tokens))
        elif tag == b"LOOK_UNAVAILABLE\n":
            pass
        elif tag.startswith(b"LOOK_"):
            start, end, caller, flags, *fields = map(int, rest.split())
            phases[tag[5:].decode()] = dict(start=start, end=end, caller=caller, flags=flags,
                                          before=dict(zip(TABLE_FIELDS, fields[:8], strict=True)),
                                          added=dict(zip(TABLE_FIELDS, fields[8:], strict=True)))
        else:
            diagnostics.append(line)
    result = dict(slots=slots, phases=phases, packets=packets, limits=limits,
                  warnings=hashlib.sha256(b"".join(diagnostics)).hexdigest())
    if bodies:
        for role, sequence in bodies.items():
            assert len(sequence) == phases[role]["added"]["bodies"], role
        a, s, p = (Counter(bodies[role]) for role in ("EARLY", "SERIAL", "PREDECESSOR"))
        a_start, a_end = (phases["EARLY"][k] for k in ("start", "end"))
        s_start, s_end = (phases["SERIAL"][k] for k in ("start", "end"))
        result["exact_body_order"] = bodies["EARLY"] == bodies["SERIAL"]
        result["extra_bodies"] = dict(a - s)
        result["missing_bodies"] = dict(s - a)
        result["extra_in_predecessor"] = dict((a - s) & p)
        result["body_prefixes"] = {k: v[:16] for k, v in bodies.items()}
        result["max_saving_before_publication_ns"] = s_end - max(a_end, s_start)
        for slot in slots:
            for key in ("start", "published", "requested", "received"):
                if slot[key]:
                    slot[key] -= phases["PREDECESSOR"]["start"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for item in ("compiler", "entry", "stdlib", "out", "old_trace"):
        parser.add_argument("--" + item.replace("_", "-"), type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--windows", action="store_true")
    args = parser.parse_args()
    tokens = collect_slots(args.old_trace)
    modes = {
        "all-trace": (CLOSURE, "trace", tokens),
        "all-ready": (CLOSURE, "ready", tokens),
        "all-replay": (CLOSURE, "replay", tokens),
        "hash-replay": (CLOSURE, "replay", [6101]),
        "collect-replay": (SMALL, "replay", [771860]),
    }
    if args.windows:
        modes = {window: (window, "", []) for window in WINDOWS}
    common = [args.compiler.resolve(), args.entry.resolve(), "--stdlib", args.stdlib.resolve(),
              "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536",
              "--library", "--reachable-program", "--expansion-node-limit", "1000000", "-O0"]
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("GOOSE_DELTA_", "GOOSE_LEASE_", "GOOSE_CHECK_"))}
    data = dict(compiler=digest(args.compiler), cpus=sorted(os.sched_getaffinity(0)),
                flags=[str(arg) for arg in common[1:]], modes=modes, rows=[])
    with tempfile.TemporaryDirectory(prefix="goose-peer-many-") as name, \
         gzip.open(args.out.with_suffix(".log.gz"), "wb") as raw:
        out = Path(name)
        wasm, ir = out / "output.wasm", out / "checked.json"

        def run(mode, jobs, dump, rep):
            cmd = common + ["--jobs", str(jobs)]
            cmd += ["--dump-ir"] if dump else ["-o", wasm]
            switches = env.copy()
            if mode in modes:
                pair, exchange, planned = modes[mode]
                switches.update(GOOSE_DELTA_CALLS="0", GOOSE_LEASE_LOOKAHEAD=pair)
                if exchange:
                    switches["GOOSE_LEASE_EXCHANGE"] = f"{exchange}:" + ",".join(map(str, planned))
            start = time.perf_counter_ns()
            with ir.open("wb") as stdout:
                proc = subprocess.run(cmd, env=switches, stdout=stdout, stderr=subprocess.PIPE, timeout=45)
            elapsed = time.perf_counter_ns() - start
            raw.write(f"{mode} {jobs} {int(dump)} {rep}\n".encode() + proc.stderr)
            assert proc.returncode == 0, proc.stderr[-3000:].decode(errors="replace")
            result = parse_log(proc.stderr)
            result.update(mode=mode, jobs=jobs, ir=dump, round=rep,
                          wall_ns=elapsed, output=digest(ir if dump else wasm))
            assert result["output"] == (IR if dump else WASM)
            assert result["warnings"] == WARNINGS
            if mode in modes:
                assert len(result["slots"]) == len(modes[mode][2])
            data["rows"].append(result)
            args.out.write_text(json.dumps(data, indent=2) + "\n")
            print(mode, jobs, dump, rep, round(elapsed / 1e6, 2),
                  [s["token"] for s in result["slots"] if s["effects"] >= 0],
                  sum(result.get("extra_bodies", {}).values()), flush=True)

        if not args.windows:
            for jobs in (1, 8):
                for mode in ("control", "hash-replay", "collect-replay", "all-replay"):
                    run(mode, jobs, True, 0)
        order = ["control", *modes]
        for rep in range(1, args.rounds + 1):
            first = (rep - 1) % len(order)
            for mode in order[first:] + order[:first]:
                run(mode, 8, False, rep)


if __name__ == "__main__":
    main()
