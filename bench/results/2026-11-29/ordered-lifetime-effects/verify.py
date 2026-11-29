"""Check the experimental compiler against plain Goose and the control compiler."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from measure import digest, observe


ROOT = Path(__file__).resolve().parents[4]
ARCHIVE = Path(__file__).resolve().parent.parent
CONTRACTS = ROOT / "tests/fixtures/contracts"
FIXTURES = [
    (ARCHIVE / "lifetime-transfer-composition/fixtures/return.goose", b"42 17"),
    (ARCHIVE / "lifetime-discovery-graph/fixtures/branch-store.goose", b"42 41"),
    (ARCHIVE / "lifetime-transfer-composition/fixtures/store.goose", b"42"),
    (CONTRACTS / "views/mixed-depth-holder.goose", None),
    (CONTRACTS / "pool-rebind/same-kind.goose", None),
    (CONTRACTS / "identity/slice_slot.goose", None),
    (CONTRACTS / "upstream-differential/lifetimes/returned-reference-into-local.goose", None),
]
MODES = ("control", "shadow", "fast")


def equal_rows(rows):
    signature = lambda row: tuple(row.get(k) for k in ("exit", "wasm", "diagnostics", "state", "fibonacci"))
    assert len({signature(row) for row in rows}) == 1, rows


def verify_observation(args, source, stdlib, work, jobs, mode, **kwargs):
    options = {"GOOSE_REGION_UNITS": args.read_regions} if args.read_regions else None
    if options is not None and args.plan_entries:
        options["GOOSE_REGION_PLAN_ENTRIES"] = str(args.plan_entries)
    row, _, diagnostics = observe(args.probe, source, stdlib, work, jobs, mode,
                                  fingerprints=True, region=options, **kwargs)
    assert not any(pass_row["mismatches"] for pass_row in row.get("region_counts", [])), row
    return row, diagnostics


def fixtures(args, work):
    all_rows = []
    stdlib = ROOT / "stdlib"
    for source, output in FIXTURES:
        upstream = subprocess.run([args.upstream, "check", source, "--stdlib", stdlib, "--offline"],
                                  cwd=work, capture_output=True, timeout=30)
        reject = source.name == "returned-reference-into-local.goose"
        assert (upstream.returncode != 0) == reject, upstream.stderr
        for forced in (False, True):
            rows = []
            for mode in MODES:
                row, diag = verify_observation(args, source, stdlib, work, 1, mode, forced=forced)
                assert (row["exit"] != 0) == reject and row.get("state"), diag
                if output is not None:
                    value = subprocess.check_output([args.wasm_host, work / "out.wasm"], cwd=work, timeout=30)
                    assert value.strip() == output, value
                    row["stdout"] = value.decode().strip()
                rows.append(dict(source=str(source.relative_to(ROOT)), mode=mode, forced=forced, **row))
            equal_rows(rows)
            all_rows.extend(rows)
    return all_rows


def applications(args, work):
    all_rows = []
    for name, reject in (("blot2-head-probe", False), ("blot2-cb1e9e15", True)):
        src = ROOT / "build" / name
        entry = src / "compiler-goose/src/main.goose"
        stdlib = src / "compiler-goose/stdlib"
        if not reject or not stdlib.is_dir():
            stdlib = ROOT / "build/snapshot79/stdlib-190ba2e"
        rows = []
        for mode in MODES:
            row, diag = verify_observation(args, entry, stdlib, work, 8, mode, library=True)
            assert (row["exit"] != 0) == reject and row.get("state"), diag
            if reject:
                errors = [line for line in diag.decode().splitlines() if "error:" in line]
                assert len(errors) == 1 and "grow-shrink" in errors[0], errors
                row["error"] = errors[0].replace(str(ROOT), "<root>")
            else:
                fib = work / "fib.wasm"
                fib.unlink(missing_ok=True)
                subprocess.run(
                    [args.aot_host, "--inc-cache", work / "aot", work / "out.wasm", "--entry", "blot_goose_main",
                     "--", "build-project", src / "benchmarks/idiomatic/fibonacci.blot", fib, "--std-root",
                     src / "std", "--prelude", src / "std/prelude.blot"],
                    cwd=work, check=True, capture_output=True, timeout=60,
                )
                row["fibonacci"] = digest(fib.read_bytes())
            rows.append(dict(source=name, mode=mode, **row))
        equal_rows(rows)
        all_rows.extend(rows)
    return all_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("probe", "upstream", "wasm-host", "aot-host", "output"):
        parser.add_argument(f"--{arg}", required=True, type=lambda value: Path(value).resolve())
    parser.add_argument("--read-regions", choices=("paths", "loads", "calls", "prepared"))
    parser.add_argument("--plan-entries", type=int)
    args = parser.parse_args()
    ids = {k: digest(getattr(args, k).read_bytes()) for k in ("probe", "upstream", "wasm_host", "aot_host")}
    with tempfile.TemporaryDirectory(prefix="goose-ordered-verify-") as tmp:
        work = Path(tmp)
        report = {"binaries": ids, "fixtures": fixtures(args, work), "applications": applications(args, work)}
    if args.read_regions:
        report["read_regions"] = args.read_regions
    if args.plan_entries:
        report["plan_entries"] = args.plan_entries
    print(f'{len(report["fixtures"])} fixture cases and {len(report["applications"])} application cases passed')
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
