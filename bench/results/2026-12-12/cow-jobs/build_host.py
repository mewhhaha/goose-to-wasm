"""Rebuild both guests, the native reference output and the Linux test runner."""
import argparse
from hashlib import sha256
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

import engine

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lifetime-workers"))
import prepare as guests

HOST = "97c446032dea629dea1ec2c7b85f11251bd14f04"


def extract(work, revision, *paths):
    raw = subprocess.check_output(["git", "archive", revision, *paths], cwd=guests.ROOT)
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        archive.extractall(work, filter="data")


def build(native, work):
    os.environ["GOOSEW_DAEMON"] = "0"
    frozen = work / "frozen"
    frozen.mkdir(parents=True)
    extract(frozen, guests.REV, "selfhost/*.goose", "stdlib", "native")
    guests.compile_guest(native, frozen, work / "base.wasm", False)
    guests.build(native, work / "jobs.wasm", False, frozen)
    lean = work / "lean"
    lean.mkdir()
    guests.stage_validation(lean, frozen)
    guests.compile_guest(native, lean, work / "lean.wasm", False)
    for artifact in [native, *sorted(work.glob("*.wasm"))]:
        print(artifact.name, sha256(artifact.read_bytes()).hexdigest(), flush=True)

    extract(work, HOST, "host/threads.rs", "host/file_range.rs", "host/wtime/src/float.rs",
            "host/wtime-aot/src", "host/wtime-aot/Cargo.toml", "host/wtime-aot/Cargo.lock")
    root = work / "host/wtime-aot"
    manifest = root / "Cargo.toml"
    with manifest.open("a") as out:
        out.write('libc = "0.2.191"\n')
    subprocess.run(["patch", "--batch", "--fuzz=0", "-p1", "-i", HERE / "runner.patch"],
                   cwd=work, check=True)
    shutil.copyfile(HERE / "packet.rs", root / "src/packet.rs")
    shutil.copyfile(HERE / "isolation.rs", root / "src/lib.rs")
    engine.prepare(work)
    target = Path(os.getenv("CARGO_TARGET_DIR", work / "target")).resolve()
    for action, kind in [("test", "--lib"), ("build", "--bins")]:
        subprocess.run(["cargo", "+1.99.1", action, kind, "--release", "--manifest-path", manifest,
                        "--target-dir", target], check=True)
    shutil.copy2(target / "release/goose-wtime-aot", work / "direct")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("compiler", type=Path)
    cli.add_argument("--work", type=Path, default=guests.ROOT / "build/cow-jobs")
    args = cli.parse_args()
    build(args.compiler.resolve(strict=True), args.work.resolve())
