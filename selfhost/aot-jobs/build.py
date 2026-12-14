"""Build the opt-in threaded AOT compiler and its matching in-process library."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FLAGS = ["-std=gnu11", "-fno-strict-aliasing", "-ffp-contract=off", "-pthread"]
LIB = "libgoose_wtime_aot." + ("dylib" if sys.platform == "darwin" else "so")


def patch(directory, name):
    subprocess.run(["patch", "--batch", "--fuzz=0", "-p1", "-i", HERE/name],
                   cwd=directory, check=True)


def stage(work):
    src, helper, ffi = (work / name for name in ("src", "helper", "ffi"))
    (src / "selfhost").mkdir(parents=True)
    for file in (ROOT / "selfhost").glob("*.goose"):
        shutil.copyfile(file, src / "selfhost" / file.name)
    for folder in ("stdlib", "native"):
        shutil.copytree(ROOT / folder, src / folder)
    patch(src, "bridge.patch")
    shutil.copytree(src, helper)
    patch(helper, "generator.patch")
    shutil.copyfile(HERE / "snapshot.h", helper / "native/snapshot.h")
    patch(src, "driver.patch")
    with (src / "selfhost/driver.goose").open("a") as out:
        out.write("\n" + (HERE / "emission.goose").read_text())
    shutil.copytree(ROOT / "host/wtime-aot-ffi", ffi, ignore=shutil.ignore_patterns("target"))
    patch(ffi, "ffi.patch")


def emit(compiler, cwd, out):
    subprocess.run([compiler, "selfhost/main.goose", "--stdlib", "stdlib", "--target", "c",
                    "-O2", "--jobs", "8", "-o", out], cwd=cwd,
                   env=dict(os.environ, GOOSEW_DAEMON="0"), check=True)


def compile_c(source, out, level):
    libs = ["-lm"] if sys.platform == "darwin" else ["-ldl", "-lm"]
    subprocess.run([os.environ.get("CC", "clang"), level, *FLAGS, source.name, *libs,
                    "-o", out.name], cwd=source.parent, check=True)


def build(compiler, work, dest):
    stage(work)
    # This private generator can lower just the emitter launch in this driver.
    # It never compiles a user's program and is discarded after the build.
    emit(compiler, work/"helper", work/"helper.c")
    compile_c(work/"helper.c", work/"generate", "-O0")
    emit(work/"generate", work/"src", work/"new.c")
    source = (work/"new.c").read_bytes()
    if source.count(b"=snapshot_start(") != 1 or source.count(b",g_transfer_next(&g_cursor,NULL),sizeof(g_t") != 19:
        raise RuntimeError("Unexpected emitter signature or number of worker launches")
    compile_c(work/"new.c", work/"goosew-aot-jobs", "-O2")
    subprocess.run(["cargo", "build", "--release", "--locked", "--target-dir", work/"target"],
                   cwd=work/"ffi", check=True)
    (work/"target/release"/LIB).replace(dest/LIB)
    (work/"goosew-aot-jobs").replace(dest/"goosew-aot-jobs")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--compiler", type=Path, default=ROOT/"build/bin/goosew")
    cli.add_argument("-o", type=Path, default=ROOT/"build/aot-jobs")
    args = cli.parse_args()
    dest = args.o.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as work:
        build(args.compiler.resolve(strict=True), Path(work), dest)
    print(dest/"goosew-aot-jobs")
