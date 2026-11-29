"""Verify discovery modes against original logical state and plain Goose witnesses."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--probe", required=True, type=Path)
parser.add_argument("--upstream", required=True, type=Path)
parser.add_argument("--root", required=True, type=Path)
parser.add_argument("--output", required=True, type=Path)
args = parser.parse_args()
root = args.root.resolve()
fixture_root = Path(__file__).resolve().with_name("fixtures")
transfer_fixtures = fixture_root.parent.parent / "lifetime-transfer-composition/fixtures"
fixtures = [
    (transfer_fixtures / "return.goose", "42 17", False),
    (fixture_root / "branch-store.goose", "42 41", False),
    (transfer_fixtures / "store.goose", "42", False),
    (root / "tests/fixtures/contracts/views/mixed-depth-holder.goose", None, False),
    (root / "tests/fixtures/contracts/pool-rebind/same-kind.goose", None, False),
    (root / "tests/fixtures/contracts/identity/slice_slot.goose", None, False),
    (root / "tests/fixtures/contracts/upstream-differential/lifetimes/returned-reference-into-local.goose", None, True),
]
def run(cmd, cwd, env=None):
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, timeout=100)
def digest(data):
    return hashlib.sha256(data).hexdigest()

report = {"rows": [], "upstream": subprocess.check_output([args.upstream, "--version"], text=True).strip(),
          "upstream_sha": digest(args.upstream.read_bytes()), "probe_sha": digest(args.probe.read_bytes())}
with tempfile.TemporaryDirectory(prefix="goose-transfer-oracle-") as tmp:
    work = Path(tmp)
    output = work / "out.wasm"
    for source, expected_output, rejected in fixtures:
        source = source.resolve()
        reference = run([args.upstream.resolve(), "check", source, "--stdlib", root / "stdlib", "--offline"], work)
        assert (reference.returncode != 0) == rejected, (source.name, reference.stderr)
        for forced in (False, True):
            first = None
            for mode in ("control", "shadow", "fast"):
                env = {**os.environ, "GOOSE_GRAPH_FP": "1"}
                if mode != "control":
                    env["GOOSE_DISCOVERY_GRAPH"] = mode
                if forced:
                    env["GOOSE_GRAPH_FORCE_CLASSES"] = "1"
                output.unlink(missing_ok=True)
                p = run([args.probe.resolve(), source, "--stdlib", root / "stdlib", "--target", "wasm-direct",
                         "--wasm-memory64", "--wasm-max-pages", "65536", "--jobs", "1", "-O0", "-o", output], work, env)
                lines = p.stderr.splitlines(keepends=True)
                fingerprint = b"".join(line for line in lines if line.startswith(b"LIFEFP "))
                diagnostics = b"".join(line for line in lines if not line.startswith((b"DISCOVERYGRAPH ", b"LIFEFP ")))
                assert (p.returncode != 0) == rejected and fingerprint, (source.name, mode, p.stderr)
                result = dict(mode=mode, forced=forced, source=source.name, fixture_sha=digest(source.read_bytes()), exit=p.returncode,
                              wasm=digest(output.read_bytes()) if output.is_file() else None,
                              lifetime_state=digest(fingerprint), state_lines=len(fingerprint.splitlines()),
                              diagnostics=digest(diagnostics))
                if first is None:
                    first = fingerprint, diagnostics, result["wasm"]
                assert first == (fingerprint, diagnostics, result["wasm"]), (source.name, mode, forced, first, p.stderr)
                counts = [line.split()[1:] for line in lines if line.startswith(b"DISCOVERYGRAPH ")]
                if counts:
                    assert all(int(row[12]) == 0 for row in counts)
                    result["graph_loads"] = sum(int(row[4]) for row in counts)
                    result["dirty_loads"] = sum(int(row[7]) for row in counts)
                    result["notifications"] = sum(int(row[9]) for row in counts)
                if expected_output and forced and mode in ("shadow", "fast"):
                    host = run([root / "host/rust/target/release/goose-wasmtime", output], work)
                    assert host.returncode == 0 and host.stdout.decode().strip() == expected_output, host
                    result["output"] = host.stdout.decode().strip()
                report["rows"].append(result)
    # Check the real Blot2 state with both modes on one frozen input path.
    flags = [root / "build/blot2-head-probe/compiler-goose/src/main.goose",
             "--stdlib", root / "build/snapshot79/stdlib-190ba2e", "--library", "--reachable-program",
             "--expansion-node-limit", "1000000", "--target", "wasm-direct", "--wasm-memory64",
             "--wasm-max-pages", "65536", "--jobs", "8", "-O0", "-o", output]
    first = None
    for mode in ("control", "shadow", "fast"):
        env = {**os.environ, "GOOSE_GRAPH_FP": "1"}
        if mode != "control":
            env["GOOSE_DISCOVERY_GRAPH"] = mode
        p = run([args.probe.resolve(), *flags], work, env)
        assert p.returncode == 0, p.stderr
        lines = p.stderr.splitlines(keepends=True)
        facts = b"".join(line for line in lines if line.startswith(b"LIFEFP "))
        assert b"LIFEFP discovered " in facts and b"LIFEFP validated " in facts and b"LIFEFP proofs " in facts
        diagnostics = b"".join(line for line in lines if not line.startswith((b"DISCOVERYGRAPH ", b"LIFEFP ")))
        row = dict(mode=mode, wasm=digest(output.read_bytes()), state=digest(facts), diagnostics=digest(diagnostics),
                   state_lines=len(facts.splitlines()))
        if first is None:
            first = (row["wasm"], facts, diagnostics)
        assert first == (row["wasm"], facts, diagnostics), p.stderr
        report.setdefault("blot2", []).append(row)
args.output.write_text(json.dumps(report, indent=2) + "\n")
print(f'{len(report["rows"])} fixture cases and {len(report["blot2"])} frozen Blot2 cases matched.')
