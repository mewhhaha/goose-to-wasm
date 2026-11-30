"""Identify shared specialization keys and mismatches in the larger Blot2 pair."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import os
import runpy
import subprocess
import tempfile

probe = runpy.run_path(str(Path(__file__).with_name("measure-many.py")))
CLOSURE = probe["CLOSURE"]
LATE = "9721:9854:660668"


def specialization_delta(sequences):
    def key(row):
        return row["original"], tuple(row["bindings"])

    early, ordered, predecessor = map(lambda role: sequences.get(role, []), [3, 4, 5])
    a, s, p = (Counter(map(key, rows)) for rows in (early, ordered, predecessor))
    preceding = {key(row): row for row in predecessor}
    by_node = {row["node"]: row for row in predecessor}
    shared_extra, unexplained = [], []
    for row in early:
        slot = key(row)
        if (a - s)[slot] <= 0:
            continue
        if slot in preceding:
            shared_extra.append(dict(worker=row, predecessor=preceding[slot]))
        else:
            unexplained.append(row)
    prefix = next((i for i, (a, b) in enumerate(zip(early, ordered)) if key(a) != key(b)),
                  min(len(early), len(ordered)))
    ordered_keys = list(map(key, ordered))
    shared_sequence = [key(row) for row in early if key(row) in s]
    shared_prefix = next((i for i, (x, y) in enumerate(zip(shared_sequence, ordered_keys)) if x != y),
                         min(len(shared_sequence), len(ordered_keys)))
    return dict(lengths=list(map(len, (early, ordered, predecessor))), common_prefix=prefix,
                shared_order_equal=shared_sequence == ordered_keys, shared_order_prefix=shared_prefix,
                extra=sum((a - s).values()), missing=sum((s - a).values()),
                shared_extra=shared_extra, unexplained=unexplained,
                predecessor_nodes=by_node,
                ordered_only=[row for row in ordered if (s - a)[key(row)] > 0])


def run_audit(args, output, exchange, pair, tokens):
    compiler = args.compiler.resolve()
    cmd = [compiler, args.entry.resolve(), "--stdlib", args.stdlib.resolve(),
           "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536",
           "--library", "--reachable-program", "--expansion-node-limit", "1000000", "-O0",
           "--jobs", "8", "-o", output]
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("GOOSE_DELTA_", "GOOSE_LEASE_", "GOOSE_CHECK_"))}
    env.update(GOOSE_DELTA_CALLS="0", GOOSE_LEASE_LOOKAHEAD=pair, GOOSE_LEASE_AUDIT="1",
               GOOSE_LEASE_EXCHANGE=f"{exchange}:" + ",".join(map(str, tokens)))
    result = subprocess.run(cmd, env=env, check=True, capture_output=True, timeout=45)
    audit = {3: [], 4: [], 5: []}
    ordinary = []
    for line in result.stderr.splitlines(keepends=True):
        if line.startswith(b"PEER_TYPE "):
            continue
        if line.startswith(b"PEER_SPEC "):
            head, *bindings = line.rstrip(b"\n").decode().split("|")
            role, identifier, token, original, node = map(int, head.split()[1:])
            audit[role].append(dict(id=identifier, token=token, original=original,
                                    node=node, bindings=bindings))
        else:
            ordinary.append(line)
    result_info = probe["parse_log"](b"".join(ordinary))
    for role, label in ((3, "EARLY"), (4, "SERIAL"), (5, "PREDECESSOR")):
        assert len(audit[role]) == result_info["phases"][label]["added"]["specializations"]
    assert probe["digest"](output) == probe["WASM"]
    assert result_info["warnings"] == probe["WARNINGS"]
    delta = specialization_delta(audit)
    by_node = delta.pop("predecessor_nodes")
    worker = {row["node"]: row for row in audit[3]}
    for slot in result_info["slots"]:
        p, w = by_node.get(slot["producer"]), worker.get(slot["worker"])
        if p and w:
            slot["producer_instance"] = p
            slot["worker_instance"] = w
            slot["rendered_binding_match"] = p["original"] == w["original"] and p["bindings"] == w["bindings"]
    info = dict(exchange=exchange, pair=pair, tokens=tokens, result=result_info, audit=delta)
    return info, result.stderr


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for item in ("compiler", "entry", "stdlib", "out", "old_trace", "windows"):
        p.add_argument("--" + item.replace("_", "-"), type=Path, required=True)
    args = p.parse_args()
    late = next(row for row in json.loads(args.windows.read_text())["rows"] if row["mode"] == LATE)
    early_slots = probe["collect_slots"](args.old_trace)
    late_slots = sorted(map(int, late["extra_in_predecessor"]))
    experiment = [(pair, mode, tokens)
                  for pair, tokens in ((CLOSURE, early_slots), (LATE, late_slots))
                  for mode in ("trace", "ready", "replay")]
    data = dict(compiler=probe["digest"](args.compiler), cpus=sorted(os.sched_getaffinity(0)), rows=[])
    with tempfile.TemporaryDirectory(prefix="goose-peer-specs-") as name, \
         gzip.open(args.out.with_suffix(".log.gz"), "wb") as log:
        for pair, mode, tokens in experiment:
            info, raw = run_audit(args, Path(name) / "output.wasm", mode, pair, tokens)
            log.write(f"{pair} {mode}\n".encode() + raw)
            data["rows"].append(info)
            args.out.write_text(json.dumps(data, indent=2) + "\n")
            x = info["audit"]
            print(pair, mode, x["lengths"], x["common_prefix"], len(x["shared_extra"]),
                  len(x["unexplained"]), len(x["ordered_only"]), flush=True)


if __name__ == "__main__":
    main()
