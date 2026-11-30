"""Trace and verify a completed callee record exchanged during Blot2 checking."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

FIELDS = ("nodes", "types", "symbols", "diagnostics", "specializations",
          "scopes", "body_entries", "effects")
WASM = "07cec808766d873b747e9e01d15ced1e1575a1115494400f53d1b14b92cf92fa"
IR = "31529c73966db8db36a1c957900357d39bcf517ca6472c85f29b9b4586376d5e"
WARNINGS = "5bc327d52343e1b1eb7772a3888bf7a156da8b4eadc9f4aa687cee0b924140fd"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def parse_stderr(log):
    phases, packets, diagnostics = {}, {}, []
    clock = {}
    types, specs = defaultdict(list), defaultdict(list)
    for line in log.splitlines(keepends=True):
        label, _, text = line.partition(b" ")
        if label == b"LOOK_BODIES":
            name, *tokens = text.split()
            phases[name.decode().lower()]["bodies"] = list(map(int, tokens))
        elif label in (b"LOOK_EARLY", b"LOOK_SERIAL", b"LOOK_PREDECESSOR"):
            start, finish, caller, flags, *counts = map(int, text.split())
            phases[label[5:].decode().lower()] = dict(
                start=start, finish=finish, caller=caller, flags=flags,
                before=dict(zip(FIELDS, counts[:len(FIELDS)], strict=True)),
                growth=dict(zip(FIELDS, counts[len(FIELDS):], strict=True)))
        elif label == b"PEER_TYPE":
            meta, _, rendered = text.decode().rstrip("\n").partition("|")
            role, row_id, kind, flags, size, align = map(int, meta.split())
            types[role].append([row_id, kind, flags, size, align, rendered])
        elif label == b"PEER_SPEC":
            header, *bindings = text.decode().rstrip("\n").split("|")
            role, row_id, token = map(int, header.split())
            specs[role].append([row_id, token, bindings])
        elif label == b"PEER_TIMES":
            keys = ("producer_start", "published", "request", "received", "applied")
            clock = dict(zip(keys, map(int, text.split()), strict=True))
        elif label == b"PEER_REJECT":
            clock["reject"] = list(map(int, text.split()))
        elif label in (b"PEER_DEPENDENCY", b"PEER_EARLY", b"PEER_ORDERED"):
            reason, *record = map(int, text.split())
            packets[label[5:].decode().lower()] = dict(reason=reason, record=record)
        else:
            diagnostics.append(line)
    result = dict(phases=phases, packets=packets, clocks=clock,
                  warnings=hashlib.sha256(b"".join(diagnostics)).hexdigest())
    if types:
        assert set(types) == set(specs) == {3, 4, 5}
        for role, name in ((3, "early"), (4, "serial"), (5, "predecessor")):
            assert len(specs[role]) == phases[name]["growth"]["specializations"]
            assert len(types[role]) == phases[name]["growth"]["types"]
        result["rendered_specialization_order_equal"] = [r[1:] for r in specs[3]] == [r[1:] for r in specs[4]]
        early = Counter(tuple(r[1:]) for r in types[3])
        serial = Counter(tuple(r[1:]) for r in types[4])
        result["only_early_types"] = list((early - serial).elements())
        result["only_ordered_types"] = list((serial - early).elements())
        result["types"] = dict(types)
        result["specs"] = dict(specs)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--entry", type=Path, required=True)
    parser.add_argument("--stdlib", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--pair", default="450535:450606:450156")
    parser.add_argument("--dependency", type=int, default=771860)
    parser.add_argument("--require-exchange", action="store_true")
    parser.add_argument("--audit-only", action="store_true")
    args = parser.parse_args()
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("GOOSE_DELTA_", "GOOSE_LEASE_", "GOOSE_CHECK_"))}
    common = [str(args.compiler.resolve()), str(args.entry.resolve()), "--stdlib", str(args.stdlib.resolve()),
              "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536",
              "--library", "--reachable-program", "--expansion-node-limit", "1000000", "-O0"]
    data = dict(binary=digest(args.compiler), cpus=sorted(os.sched_getaffinity(0)), flags=common[1:],
                pair=args.pair, dependency=args.dependency, rows=[])
    with tempfile.TemporaryDirectory(prefix="goose-checker-exchange-") as name, \
         gzip.open(args.out.with_suffix(".raw.log.gz"), "wb") as raw:
        work = Path(name)
        output = work / "out.wasm"
        stdout = work / "stdout"

        def run(mode, jobs, ir=False, rep=0):
            flags = common + ["--jobs", str(jobs)]
            flags += ["--dump-ir"] if ir else ["-o", str(output)]
            switches = env.copy()
            if mode != "control":
                switches.update(GOOSE_DELTA_CALLS="0", GOOSE_LEASE_LOOKAHEAD=args.pair,
                                GOOSE_LEASE_EXCHANGE=f"{mode}:{args.dependency}")
            if args.audit_only:
                switches["GOOSE_LEASE_AUDIT"] = "1"
            start = time.perf_counter_ns()
            with stdout.open("wb") as stream:
                result = subprocess.run(flags, env=switches, stdin=subprocess.DEVNULL, stdout=stream,
                                        stderr=subprocess.PIPE, timeout=60)
            wall = time.perf_counter_ns() - start
            raw.write(f"{mode} {jobs} {int(ir)} {rep}\n".encode() + result.stderr)
            assert result.returncode == 0, (mode, result.returncode, result.stderr[-3000:].decode())
            info = parse_stderr(result.stderr)
            info.update(mode=mode, jobs=jobs, ir=ir, round=rep, wall_ns=wall,
                        output=digest(stdout if ir else output))
            assert info["output"] == (IR if ir else WASM), (mode, jobs, ir, info["output"])
            assert info["warnings"] == WARNINGS, result.stderr[-1400:].decode()
            if mode != "control":
                assert info["clocks"] and info["phases"] and info["packets"]
                packet = info["packets"]
                info["summary_equal"] = packet["early"] == packet["ordered"] and packet["early"]["reason"] == 0
                info["body_order_equal"] = info["phases"]["early"]["bodies"] == info["phases"]["serial"]["bodies"]
                if args.require_exchange and mode == "replay":
                    assert info["clocks"]["applied"] >= 0, info["clocks"]
                    assert info["summary_equal"] and info["body_order_equal"], (info["packets"], mode)
            data["rows"].append(info)
            print(mode, jobs, ir, rep, info.get("summary_equal"), info.get("body_order_equal"),
                  info["clocks"], {k: v["reason"] for k, v in info["packets"].items()}, flush=True)
            args.out.write_text(json.dumps(data, indent=2) + "\n")

        if args.audit_only:
            run("replay", 8)
            assert "types" in data["rows"][0]
            return
        for jobs in (1, 8):
            run("control", jobs)
            run("trace", jobs)
            run("replay", jobs)
            run("replay", jobs, ir=True)
        for rep in range(1, args.runs + 1):
            modes = ("control", "trace", "replay")
            start_at = (rep - 1) % len(modes)
            for mode in modes[start_at:] + modes[:start_at]:
                run(mode, 8, rep=rep)


if __name__ == "__main__":
    main()
