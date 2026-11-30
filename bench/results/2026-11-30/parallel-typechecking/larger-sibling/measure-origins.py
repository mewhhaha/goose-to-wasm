"""Compare generated operations by source site in early and ordered checks."""
import argparse
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

probe = runpy.run_path(str(Path(__file__).with_name("measure-many.py")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("compiler", "entry", "stdlib", "trace", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    audit = json.loads(args.trace.read_text())
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("GOOSE_DELTA_", "GOOSE_LEASE_", "GOOSE_CHECK_"))}
    common = [args.compiler.resolve(), args.entry.resolve(), "--stdlib", args.stdlib.resolve(),
              "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536",
              "--library", "--reachable-program", "--expansion-node-limit", "1000000", "-O0"]
    rows = []
    with tempfile.TemporaryDirectory(prefix="goose-peer-origin-") as directory, \
         gzip.open(args.out.with_suffix(".log.gz"), "wb") as raw:
        wasm = Path(directory) / "blot.wasm"
        for jobs in (1, 8):
            for case in audit["rows"]:
                exchange, pair, tokens = (case[k] for k in ("exchange", "pair", "tokens"))
                cmd = common + ["--jobs", str(jobs), "-o", wasm]
                switches = dict(env, GOOSE_DELTA_CALLS="0", GOOSE_LEASE_LOOKAHEAD=pair,
                                GOOSE_LEASE_EXCHANGE=f"{exchange}:" + ",".join(map(str, tokens)))
                result = subprocess.run(cmd, env=switches, capture_output=True, check=True, timeout=45)
                raw.write(f"{jobs} {pair} {exchange}\n".encode() + result.stderr)
                assert probe["digest"](wasm) == probe["WASM"]
                keys, log = {}, []
                for line in result.stderr.splitlines(keepends=True):
                    if line.startswith(b"LOOK_ORIGINS "):
                        _, part, *sites = line.split()
                        keys[part.decode()] = list(map(bytes.decode, sites))
                    else:
                        log.append(line)
                stats = probe["parse_log"](b"".join(log))
                assert stats["warnings"] == probe["WARNINGS"]
                for part, sequence in keys.items():
                    assert len(sequence) == stats["phases"][part]["added"]["bodies"]
                early, serial, preceding = (Counter(keys[p]) for p in ("EARLY", "SERIAL", "PREDECESSOR"))
                row = dict(jobs=jobs, exchange=exchange, pair=pair,
                           digest=probe["WASM"], warning_digest=stats["warnings"],
                           extra_sites=dict(early - serial), missing_sites=dict(serial - early),
                           extra_sites_in_predecessor=dict((early - serial) & preceding),
                           raw_extra=sum(stats["extra_bodies"].values()),
                           raw_missing=sum(stats["missing_bodies"].values()),
                           accepted=[s["token"] for s in stats["slots"] if s["effects"] >= 0])
                rows.append(row)
                print(jobs, pair, exchange, row["raw_extra"], row["raw_missing"], "->",
                      sum(row["extra_sites"].values()), sum(row["missing_sites"].values()), flush=True)
    args.out.write_text(json.dumps(dict(compiler=probe["digest"](args.compiler), rows=rows), indent=2)+"\n")


if __name__ == "__main__":
    main()
