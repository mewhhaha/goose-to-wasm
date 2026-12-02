"""Extend the existing frozen ordered tape oracle to discovery passes 1 through 5."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--entry", required=True, type=Path)
    parser.add_argument("--stdlib", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location("previous_measure", args.previous / "measure.py")
    measure = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(measure)
    rows = []
    with tempfile.TemporaryDirectory(prefix="goose-tape-coverage-") as tmp:
        work = Path(tmp)
        for iteration in range(1, 6):
            tape = work / f"p{iteration}.txt"
            shared = dict(GOOSE_SCHEDULE_TAPE_PASS=str(iteration), GOOSE_SCHEDULE_TAPE=str(tape))
            pair = {}
            for mode in ["record", "tape", "time"]:
                row, _, _ = measure.observe(args.compiler.resolve(), args.entry.resolve(), args.stdlib.resolve(),
                    work, 8, "control", library=True, fingerprints=True, region=dict(shared, GOOSE_SCHEDULE=mode))
                pair[mode] = row
            assert pair["record"]["exit"] == 0 and tape.is_file(), pair["record"]
            expected = {key: pair["time"][key] for key in ("exit", "diagnostics", "wasm", "state")}
            valid = {k: pair["tape"].get(k) == v for k, v in expected.items()}
            rows.append(dict(iteration=iteration, tape_hash=hashlib.sha256(tape.read_bytes()).hexdigest(),
                             tape_bytes=tape.stat().st_size, valid=valid, **pair))
            print(iteration, valid,
                  [line for line in pair["tape"].get("schedule",[]) if line.startswith("SCHEDULETAPE")], flush=True)
    args.output.write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
