"""Build the three isolated Linux x64 runners and compiler images from frozen sources."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tarfile

from guest import earlier, make, EXPECTED, HERE, REV, WORK
import runner

WTIME = "58fac262e258579772f3b4535919c4a6e9f5e458"


def archive(repo, rev, files, dest):
    dest.mkdir(parents=True)
    with subprocess.Popen(["git", "archive", rev, *files], cwd=repo, stdout=subprocess.PIPE) as p:
        with tarfile.open(fileobj=p.stdout, mode="r|") as f:
            f.extractall(dest, filter="data")
        if p.wait():
            raise RuntimeError(f"Archive failed for {rev}")


def cargo(manifest, *args):
    return subprocess.check_output(["cargo", "+1.99.1", *args, "--locked",
                                    "--manifest-path", manifest])


def prepare_engine():
    # Resolve the pinned source through Cargo, then work only on an isolated archive.
    manifest = WORK / "frozen/host/wtime-aot/Cargo.toml"
    cargo(manifest, "build", "--release")
    metadata = json.loads(cargo(manifest, "metadata", "--format-version", "1"))
    package, = [p for p in metadata["packages"] if p["name"] == "wtime-aot"]
    if not package["source"].endswith("#" + WTIME):
        raise RuntimeError("Unexpected engine source")
    root = Path(package["manifest_path"]).parents[2]
    base = WORK / "trial"
    archive(root, WTIME, ["Cargo.toml", "Cargo.lock", "crates", "tools/wtime-aot"], base)
    path = base / "tools/wtime-aot/host/src/memory.rs"
    s = path.read_text()
    a = s.index("        // SAFETY: Reserve")
    b = s.index("        if base == libc::MAP_FAILED", a)
    path.write_text(s[:a] + (HERE / "backing.rs").read_text() + s[b:])

    # The lean control omits an optional group of late optimizing passes.
    # Decoding, validation, lowering and memory checks are unchanged.
    path = base / "tools/wtime-aot/src/x64/opt.rs"
    s = path.read_text()
    a = s.index("pub fn optimize_func_stage2_with_options(")
    b = s.index("        if scratch.reduced_div_rem {", a)
    c = s.index("        let scaled_folded =", b)
    decls = ["        let mut post_rot_changed = false;",
             "        let mut non_wrap_scaled: HashSet<Val> = fx_set();"]
    group = s[b:c]
    for decl in decls:
        assert group.count(decl) == 1
        group = group.replace(decl, "")
    path.write_text(s[:b] + '        let lightweight = std::env::var_os("BENCH_LEAN_LOOPS").is_some();\n'
                    + "\n".join(decls) + "\n        if !lightweight {\n" + group + "        }\n" + s[c:])


def copying_control():
    earlier.D = WORK / "copy"
    shutil.copytree(WORK / "frozen/host", earlier.D / "host",
                    ignore=shutil.ignore_patterns("target"))
    shutil.copy2(WORK / "base.wasm", earlier.D / "base.wasm")
    for name in ("parallel", "slow"):
        shutil.copy2(WORK / "bodies.wasm", earlier.D / (name + ".wasm"))
    earlier.make_host()
    target = WORK / "frozen/host/wtime-aot/target"
    stock = target / "release/goose-wtime-aot"
    # Keep both hosts, but compile the pinned engine dependencies only once.
    saved = WORK / "stock"
    shutil.copy2(stock, saved)
    cargo(earlier.D / "host/wtime-aot/Cargo.toml", "build", "--release", "--target-dir", target)
    binary = earlier.D / "host/wtime-aot/target/release/goose-wtime-aot"
    binary.parent.mkdir(parents=True)
    shutil.copy2(stock, binary)
    saved.replace(stock)


if __name__ == "__main__":
    cc = Path(sys.argv[1]).resolve(strict=True)
    os.environ["GOOSEW_DAEMON"] = "0"
    os.environ.pop("CARGO_TARGET_DIR", None)
    archive(Path.cwd(), REV, ["selfhost/*.goose", "stdlib", "native", "host/threads.rs",
                              "host/file_range.rs", "host/wtime/src/float.rs", "host/wtime-aot"],
            WORK / "frozen")
    for name in EXPECTED:
        make(cc, name)
    prepare_engine()
    copying_control()
    runner.build()
