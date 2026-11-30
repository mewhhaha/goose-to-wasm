"""Probe sibling call closures before their actual ordered demand."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

TABLES = ("nodes", "types", "symbols", "diagnostics", "specializations",
          "scopes", "body_entries", "effects")
PAIRS = [
    "10092:10311:1038700", "9603:9854:660668", "1038347:1038519:1034809",
    "1038202:1038347:1037136", "9603:9721:546908", "450535:450606:450156",
    "189105:189256:226773", "635475:635492:189882", "548235:548343:549756",
]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--compiler", type=Path, required=True)
    p.add_argument("--entry", type=Path, required=True)
    p.add_argument("--stdlib", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("GOOSE_DELTA_", "GOOSE_LEASE_", "GOOSE_CHECK_"))}
    proof = {"cpus": sorted(os.sched_getaffinity(0)), "rows": []}
    proof["compiler"] = hashlib.sha256(args.compiler.read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory(prefix="goose-check-lookahead-") as work:
        wasm = Path(work) / "blot.wasm"
        command = [str(args.compiler.resolve()), str(args.entry.resolve()), "--stdlib",
                   str(args.stdlib.resolve()), "--target", "wasm-direct", "--wasm-memory64",
                   "--wasm-max-pages", "65536", "--library", "--reachable-program",
                   "--expansion-node-limit", "1000000", "-O0", "--jobs", "8", "-o", str(wasm)]
        proof["args"] = command[1:-2]
        for pair in [None, *PAIRS]:
            use_env = env.copy()
            if pair is not None:
                use_env.update(GOOSE_DELTA_CALLS="0", GOOSE_LEASE_LOOKAHEAD=pair)
            result = subprocess.run(command, env=use_env, stdin=subprocess.DEVNULL,
                                    capture_output=True, timeout=60)
            assert result.returncode == 0, (pair, result.stderr[-1500:].decode(errors="replace"))
            row = dict(pair=pair)
            diagnostics = []
            for line in result.stderr.splitlines(keepends=True):
                label = line.split(None, 1)[0]
                if label == b"LOOK_UNAVAILABLE":
                    row["unavailable"] = True
                elif label == b"LOOK_BODIES":
                    _, name, *tokens = line.split()
                    row[name.decode().lower()]["body_tokens"] = list(map(int, tokens))
                elif label in (b"LOOK_EARLY", b"LOOK_SERIAL", b"LOOK_PREDECESSOR"):
                    began, ended, caller, flags, *values = map(int, line.split()[1:])
                    row[label[5:].decode().lower()] = dict(
                        began=began, ended=ended, caller=caller, flags=flags,
                        before=dict(zip(TABLES, values[:len(TABLES)], strict=True)),
                        growth=dict(zip(TABLES, values[len(TABLES):], strict=True)))
                else:
                    diagnostics.append(line)
            row["wasm"] = hashlib.sha256(wasm.read_bytes()).hexdigest()
            row["warnings"] = hashlib.sha256(b"".join(diagnostics)).hexdigest()
            assert row["wasm"] == "07cec808766d873b747e9e01d15ced1e1575a1115494400f53d1b14b92cf92fa"
            assert row["warnings"] == "5bc327d52343e1b1eb7772a3888bf7a156da8b4eadc9f4aa687cee0b924140fd"
            if pair is not None and not row.get("unavailable"):
                early, serial = row["early"], row["serial"]
                predecessor = row["predecessor"]
                start, end = predecessor["began"], predecessor["ended"]
                row["overlap_ns"] = max(0, min(early["ended"], end) - max(early["began"], start))
                assert early["began"] < serial["began"], pair
                counts = {}
                for role in ("early", "serial", "predecessor"):
                    footprint = row[role]
                    assert len(footprint["body_tokens"]) == footprint["growth"]["body_entries"], pair
                    counts[role] = Counter(token for token in footprint["body_tokens"] if token >= 0)
                extra = counts["early"] - counts["serial"]
                row["early_extra_token_entries"] = extra.total()
                row["early_extra_in_predecessor"] = (extra & counts["predecessor"]).total()
            proof["rows"].append(row)
    args.out.write_text(json.dumps(proof, indent=2) + "\n")


if __name__ == "__main__":
    main()
