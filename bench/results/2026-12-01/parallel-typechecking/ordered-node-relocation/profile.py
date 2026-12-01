"""Train an experimental native compiler on the repository's release workloads."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import shlex
import shutil
import subprocess
import sys
from types import SimpleNamespace

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("repo", type=Path)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--reuse-trainer", action="store_true")
args = parser.parse_args()
repo, work = args.repo.resolve(), args.output.resolve()
work.mkdir(parents=True, exist_ok=args.reuse_trainer)
clang = shutil.which("clang")
profdata = shutil.which("llvm-profdata")
assert clang and profdata

# The existing trainer checks the exact C digest and uses its normal fixtures.
# Let it work against a scratch seed and the unchanged workload directories.
training_root = work / "inputs"
training_root.mkdir(exist_ok=args.reuse_trainer)
for name in ("selfhost", "tests", "stdlib", "native"):
    path = training_root / name
    if path.exists():
        assert args.reuse_trainer and path.resolve() == (repo / name).resolve()
    else:
        path.symlink_to(repo / name, target_is_directory=True)
seed = training_root / "bootstrap"
seed.mkdir(exist_ok=args.reuse_trainer)
source = args.source.read_bytes()
if args.reuse_trainer:
    assert (work / "trainer").is_file() and (work / "seed.c").read_bytes() == source
(seed / "seed.c.gz").write_bytes(gzip.compress(source, mtime=0))
(seed / "profile.json").write_text(json.dumps({
    "target": subprocess.check_output([clang, "-dumpmachine"], text=True).strip(),
    "c_sha256": hashlib.sha256(source).hexdigest(),
}))
wrapper = work / "clang-with-gnu-source"
wrapper.write_text(f'#!/bin/sh\nexec {shlex.quote(clang)} -D_GNU_SOURCE "$@"\n')
wrapper.chmod(0o755)
for name in list(os.environ):
    if name.startswith(("GOOSE_", "LLVM_PROFILE_")):
        del os.environ[name]
train = runpy.run_path(str(repo / "scripts/train_bootstrap_profile.py"))["main"]
train.__globals__["ROOT"] = training_root
if args.reuse_trainer:
    def run_training(command, **options):
        if "-fprofile-instr-generate" in command:
            assert options["cwd"] == work and command[-2:] == ["-o", "trainer"]
            return subprocess.CompletedProcess(command, 0)
        return subprocess.run(command, **options)

    train.__globals__["subprocess"] = SimpleNamespace(
        run=run_training, check_output=subprocess.check_output)
sys.argv = ["train_bootstrap_profile.py", "--cc", str(wrapper), "--profdata",
            profdata, "--output", str(work)]
train()

profile = work / "bootstrap/profile.profdata"
subprocess.run([str(wrapper), "-std=gnu11", "-O2", f"-fprofile-instr-use={profile}",
                "seed.c", "-lm", "-ldl", "-pthread", "-o", "goosew"], cwd=work, check=True)
(work / "benchmark-profile.json").write_text(json.dumps({
    "source": str(args.source.resolve()),
    "source_sha256": hashlib.sha256(source).hexdigest(),
    "profile_sha256": hashlib.sha256(profile.read_bytes()).hexdigest(),
    "compiler_sha256": hashlib.sha256((work / "goosew").read_bytes()).hexdigest(),
    "trainer_sha256": hashlib.sha256((repo / "scripts/train_bootstrap_profile.py").read_bytes()).hexdigest(),
    "clang": subprocess.check_output([clang, "--version"], text=True).splitlines()[0],
}, indent=2) + "\n")
