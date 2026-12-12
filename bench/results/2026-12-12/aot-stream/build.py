"""Reconstruct the archived streaming prototype in a scratch directory."""

import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "selfhost/aot-jobs"))
from build import LIB, compile_c, emit, stage

work = Path(sys.argv[1]).resolve()
compiler = Path(sys.argv[2]).resolve(strict=True)
lab = work / "lab"
stage(lab)
for wd, patch in [(lab / "src", "goose"), (lab / "ffi", "ffi"), (work / "w", "wtime")]:
    subprocess.run(
        ["patch", "--batch", "--fuzz=0", "-p1", "-i", HERE / (patch + ".patch")],
        cwd=wd,
        check=True,
    )
header = "native/compiler_wtime_aot.h"
shutil.copyfile(lab / "src" / header, lab / "helper" / header)
emit(compiler, lab / "helper", lab / "helper.c")
compile_c(lab / "helper.c", lab / "generate2", "-O0")
emit(lab / "generate2", lab / "src", lab / "new.c")
compile_c(lab / "new.c", lab / "goosew-aot-jobs", "-O2")
shutil.copyfile(HERE / "Cargo.lock.in", lab / "ffi/Cargo.lock")
subprocess.run(["cargo", "build", "--release", "--locked"], cwd=lab / "ffi", check=True)
shutil.copyfile(lab / "ffi/target/release" / LIB, lab / LIB)
