"""Build the optional parallel Direct Wasm compiler in an isolated source tree."""
import argparse
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def v8_layout(path):
    """Redistribute fixed regions within V8's 16 GiB ceiling without profiling."""
    dump = subprocess.check_output(["wasm-objdump", "-x", path])
    values = {int(i): int(v) for i, v in re.findall(rb"global\[(\d+)\].*init i\d+=(\d+)", dump)}
    start, globals_count, count = values[1], values[3], values[8]
    limit = 1 << 34
    step = ((limit - start) // count) & -8
    fmt = f"<{count + 1}Q"
    old = struct.pack(fmt, *(start + i * step for i in range(count)), limit)
    data = path.read_bytes()
    if data.count(old) != 1:
        raise ValueError("Expected one equal-share region table")
    # Same static rule for all V8 compilers in the comparison.
    weights = []
    for i in range(count):
        depth = i - globals_count
        weights.append(40 if 0 <= depth < 16 else 8 if 16 <= depth < 384 else 1)
    unit = ((limit - start) // sum(weights)) & -8
    offsets = []
    for weight in weights:
        offsets.append(start)
        start += unit * weight
    path.write_bytes(data.replace(old, struct.pack(fmt, *offsets, limit)))


def stage_sources(root, source=ROOT, pipeline=False):
    stage = root / "selfhost"
    stage.mkdir()
    for path in (source / "selfhost").glob("*.goose"):
        shutil.copyfile(path, stage / path.name)
    for directory in ("native", "stdlib"):
        shutil.copytree(source / directory, root / directory)
    subprocess.run(["patch", "--batch", "--fuzz=0", "-p1", "-i", HERE / "driver.patch"],
                   cwd=root, check=True)
    with (stage / "driver.goose").open("a") as driver:
        driver.write("\n" + (HERE / "emission.goose").read_text())
    if pipeline:
        subprocess.run(["patch", "--batch", "--fuzz=0", "-p1", "-i", HERE / "pipeline.patch"],
                       cwd=root, check=True)
        with (stage / "codegen.goose").open("a") as codegen:
            codegen.write((HERE / "finalize.goose").read_text())


def build(native, output, v8, source=ROOT, pipeline=False, outline=False, bundled_host=False, worker_arrays=False):
    output = output.resolve()
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(tmp)
        stage_sources(root, source, pipeline)
        guest = root / "compiler.wasm"
        subprocess.run([native.resolve(strict=True), "selfhost/main.goose", "--stdlib", "stdlib",
                        "--wasm-memory64", "--wasm-max-pages", "262144" if v8 else "4194304",
                        "-O2", *(["--wasm-outline"] if outline else []),
                        *(["--wasm-bundled-host"] if bundled_host else []),
                        *(["--wasm-worker-arrays"] if worker_arrays else []), "-o", guest],
                       cwd=root, env=dict(os.environ, GOOSEW_DAEMON="0"), check=True)
        if v8:
            v8_layout(guest)
        guest.replace(output)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--compiler", type=Path, default=ROOT / "build/bin/goosew")
    cli.add_argument("--v8", action="store_true", help="use the experimental 16 GiB V8 layout")
    cli.add_argument("--pipeline", action="store_true", help="enable a body finalizer for explicit --jobs >= 3")
    cli.add_argument("--bundled-host", action="store_true", help="use the bundled host contract for the compiler")
    cli.add_argument("--worker-arrays", action="store_true", help="copy flat arrays directly into each worker's regions")
    cli.add_argument("--outline", action="store_true", help="share region setup, byte append and memory growth code in the compiler")
    cli.add_argument("-o", type=Path, required=True)
    args = cli.parse_args()
    build(args.compiler, args.o, args.v8, pipeline=args.pipeline, outline=args.outline,
          bundled_host=args.bundled_host, worker_arrays=args.worker_arrays)
