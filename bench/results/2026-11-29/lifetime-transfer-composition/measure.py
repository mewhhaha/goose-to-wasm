"""Pair an unprofiled reference and a composed-transfer prototype on frozen inputs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import statistics
import subprocess
import tempfile
import time

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--reference", type=Path, required=True)
parser.add_argument("--probe", type=Path, required=True)
parser.add_argument("--blot", type=Path, required=True)
parser.add_argument("--stdlib", type=Path, required=True)
parser.add_argument("--output", type=Path, required=True)
parser.add_argument("--rounds", type=int, default=5)
parser.add_argument("--jobs", type=int, default=8)
parser.add_argument("--modes", nargs="+", default=["control", "shadow", "fast"])
parser.add_argument("--selfhost", type=Path)
parser.add_argument("--warm", choices=["scalar", "structural"])
args = parser.parse_args()

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def tree_digest(path):
    out = hashlib.sha256()
    for item in sorted(path.rglob("*")):
        if item.is_file():
            out.update(f"{item.relative_to(path)}:{digest(item)}\n".encode())
    return out.hexdigest()

counters = ("map_calls nontrivial_maps result_store_maps matching_activation eligible_two_hop rounds_result "
            "rounds_store eligible_first_hop sampled_maps sampled_map_ns shadow_mismatch preceding_result "
            "preceding_store discovery validation sampled_result_store sampled_result_store_ns "
            "sampled_two_hop sampled_two_hop_ns changed_result_store_maps multi_alt_two_hop "            "member_maps members sampled_member_maps sampled_member_ns changing_member_maps multi_alt_changes").split()
report = {
    "reference": digest(args.reference),
    "probe": digest(args.probe),
    "toolchain": subprocess.check_output(["clang-23", "--version"], text=True).splitlines()[0],
    "jobs": args.jobs,
    "load_start": os.getloadavg(),
    "blot": tree_digest(args.blot),
    "stdlib": tree_digest(args.stdlib),
    "source": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
    "mode": args.warm or ("selfhost" if args.selfhost else "cold"),
    "rows": [],
}
if args.selfhost:
    report["selfhost"] = tree_digest(args.selfhost.parent)
with tempfile.TemporaryDirectory(prefix="goose-transfer-") as tmp:
    work = Path(tmp)
    src = work / "blot"
    shutil.copytree(args.blot, src)
    entry = src / "compiler-goose/src/main.goose"
    edit = entry.with_name("compile.goose")
    original = edit.read_text()
    brace = original.index("{", original.index("fn compile(")) + 1
    flags = ["--library", "--reachable-program", "--expansion-node-limit", "1000000"]
    if args.selfhost:
        entry = args.selfhost.resolve()
        flags = []
    for revision in range(args.rounds + 1):
        if args.warm and revision:
            injection = f" var probe: i64 = {revision}; probe += 1; "
            if args.warm == "structural":
                elements = ", ".join(str(i) for i in range(revision + 2))
                injection = f" var probe: u8[>..] = [{elements}]; var v: u8[>..]& = probe; if v.len > 1000 {{ v.push(1); }} "
            edit.write_text(original[:brace] + injection + original[brace:])
        observed = set()
        modes = args.modes[revision % len(args.modes):] + args.modes[:revision % len(args.modes)]
        for mode in modes:
            flags_with_cache = flags + (['--cache-dir', work / f'cache-{mode}'] if args.warm else [])
            exe = args.reference if mode == "reference" else args.probe
            cmd = [exe.resolve(), entry, "--stdlib", args.stdlib.resolve(), "--target", "wasm-direct",
                   "--wasm-memory64", "--wasm-max-pages", "65536", "--jobs", str(args.jobs),
                   "-O0", *flags_with_cache, "--wasm-stats", work / "stats", "-o", work / "out"]
            env = dict(os.environ)
            if mode not in ("reference", "control"):
                env["GOOSE_TRANSFER_PROBE"] = mode
            cpu0 = resource.getrusage(resource.RUSAGE_CHILDREN)
            start = time.monotonic()
            proc = subprocess.run(cmd, env=env, cwd=work, capture_output=True, check=True)
            elapsed = (time.monotonic() - start) * 1000
            cpu1 = resource.getrusage(resource.RUSAGE_CHILDREN)
            bytecode = digest(work / "out")
            stats = json.loads((work / "stats").read_bytes())
            lines = proc.stderr.splitlines(keepends=True)
            stderr = b"".join(x for x in lines if not x.startswith(b"TRANSFER "))
            observed.add((bytecode, stderr))
            evidence = [x for x in lines if x.startswith(b"TRANSFER ")]
            row = dict(revision=revision, mode=mode, wall_ms=elapsed,
                       cpu_ms=(cpu1.ru_utime + cpu1.ru_stime - cpu0.ru_utime - cpu0.ru_stime) * 1000,
                       lifetime_ms=stats["lifetime_ns"] / 1e6, wasm=bytecode,
                       cached=stats["life_cache_hit"], islands=stats["life_isl_hits"],
                       diagnostics=hashlib.sha256(stderr).hexdigest())
            if evidence:
                if len(evidence) > 1:
                    raise RuntimeError("multiple lifetime probes in one invocation")
                row["counts"] = dict(zip(counters, map(int, evidence[0].split()[1:]), strict=True))
                assert row["counts"]["shadow_mismatch"] == 0, row
            report["rows"].append(row)
        assert len(observed) == 1, revision
        args.output.write_text(json.dumps(report, indent=2) + "\n")
        print(f"Round {revision + 1}/{args.rounds + 1}", flush=True)
report["load_end"] = os.getloadavg()
for mode in args.modes:
    rows = [r for r in report["rows"] if r["revision"] and r["mode"] == mode]
    print(mode, {k: round(statistics.median(r[k] for r in rows), 2) for k in ("wall_ms", "cpu_ms", "lifetime_ms")}, flush=True)
    if "counts" in rows[0]:
        print(rows[0]["counts"], flush=True)
args.output.write_text(json.dumps(report, indent=2) + "\n")
