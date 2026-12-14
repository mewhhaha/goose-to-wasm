"""Build the frozen reference and the two compiler variants for both engines."""
import argparse
from hashlib import sha256
import io
import os
from pathlib import Path
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
W = ROOT / "build/life-jobs"
REV = "0eed9a5485db7a77426656537a6be75a01aea4b2"
sys.path.insert(0, str(ROOT / "selfhost/wasm-jobs"))
from build import build, stage_sources, v8_layout


def stage_validation(root, frozen):
    stage_sources(root, frozen)
    subprocess.run(["patch", "--batch", "--fuzz=0", "-p1", "-i", HERE / "validation.patch"],
                   cwd=root, check=True)
    with (root / "selfhost/checker_lifetimes.goose").open("a") as out:
        out.write("\n" + (HERE / "validation.goose").read_text())


def compile_guest(native, root, output, v8):
    subprocess.run([native, "selfhost/main.goose", "--stdlib", "stdlib", "--wasm-memory64",
                    "--wasm-max-pages", "262144" if v8 else "4194304", "-O2", "-o", output],
                   cwd=root, check=True)
    if v8:
        v8_layout(output)


def main(native, uncapped=False):
    os.environ["GOOSEW_DAEMON"] = "0"
    frozen = W / "frozen"
    frozen.mkdir(parents=True)
    archive = subprocess.check_output(["git", "archive", REV, "selfhost/*.goose", "stdlib", "native"], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as files:
        files.extractall(frozen, filter="data")
    candidate = W / "lean"
    candidate.mkdir()
    stage_validation(candidate, frozen)
    if uncapped:
        # Reconstruct the earlier capacity rule for the separate scheduling trial.
        path = candidate / "selfhost/checker_lifetimes.goose"
        proportional = "(l.effects.len * 3) / (max_buckets * 2) + 4096"
        bounded = f"min(8192, {proportional})"
        text = path.read_text()
        if text.count(bounded) != 1:
            raise ValueError("Unexpected validator capacity")
        path.write_text(text.replace(bounded, proportional))
    compile_guest(native, frozen, W / "base.wasm", False)
    for prefix in ("", "v"):
        build(native, W / (prefix + "jobs.wasm"), bool(prefix), frozen)
        compile_guest(native, candidate, W / (prefix + "lean.wasm"), bool(prefix))
    for file in [native, *sorted(W.glob("*.wasm"))]:
        print(file.name, sha256(file.read_bytes()).hexdigest())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("compiler", type=Path)
    cli.add_argument("--uncapped", action="store_true", help="recreate the earlier scheduling comparison")
    args = cli.parse_args()
    main(args.compiler.resolve(strict=True), args.uncapped)
