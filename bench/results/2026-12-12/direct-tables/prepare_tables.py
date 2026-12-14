"""Build the frozen compiler and a generator used only for the test guests."""
from pathlib import Path
import os
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "cow-jobs"))
import build_host as prev

ROOT = prev.guests.ROOT
WORK = ROOT / "build/direct-tables"
HOST = "bd2696b8a232b701878d0744009ab373ad4f932e"


def stage(native, w):
    frozen = w / "frozen"
    frozen.mkdir(parents=True)
    prev.extract(frozen, prev.guests.REV, "selfhost/*.goose", "stdlib", "native")
    prev.guests.compile_guest(native, frozen, w / "base.wasm", False)
    shutil.copytree(frozen, w / "generator")
    for mode in ["jobs", "lean"]:
        dst = w / mode
        dst.mkdir()
        (prev.guests.stage_validation if mode == "lean" else prev.guests.stage_sources)(dst, frozen)
        prev.guests.compile_guest(native, dst, w / f"{mode}.wasm", False)
    prev.extract(w, HOST, "host/threads.rs", "host/file_range.rs", "host/wtime/src/float.rs",
                 "host/wtime-aot/src", "host/wtime-aot/Cargo.toml", "host/wtime-aot/Cargo.lock")
    manifest = w / "host/wtime-aot/Cargo.toml"
    with manifest.open("a") as out:
        out.write('libc = "0.2.191"\n')
    prev.engine.prepare(w)


def compile_variants(native, runner, w):
    prev.guests.compile_guest(native, w / "generator", w / "generator.wasm", False)
    for mode in ["jobs", "lean"]:
        subprocess.run([runner, "--memory-limit-mib", "262144", w / "generator.wasm", "--",
                        "selfhost/main.goose", "--stdlib", "stdlib", "--wasm-memory64",
                        "--wasm-max-pages", "4194304", "-O2", "-o", w / f"{mode}-tables.wasm"],
                       cwd=w / mode, check=True)


def modules(w):
    src = w / "host/wtime-aot/src"
    packet = (prev.HERE / "packet.rs").read_text()
    # The generator has already aligned every receiving array to its source.
    a = packet.index("    pub fn space(")
    b = packet.index("    // SAFETY: dst covers", a)
    packet = packet[:a] + packet[b:]
    packet = packet.replace("self.space()", "self.len()").replace("let delta = dst[head.len()..].as_ptr().align_offset(PAGE);", "let delta = 0;")
    packet = packet.replace("bounded by the extra page requested above", "bounded by the exact table length")
    (src / "packet.rs").write_text(packet)
    shutil.copyfile(HERE / "tables.rs", src / "tables.rs")


def hugepage_option(w):
    mem = w / "engine/tools/wtime-aot/host/src/memory.rs"
    anchor = '                return Err(Error::msg("scratch mmap failed"));\n            }'
    code = """
            if std::env::var_os("TABLE_HUGE").is_some() {
                // SAFETY: this mapping is exactly the newly reserved prefix.
                let rc = unsafe { libc::madvise(base, bytes, libc::MADV_HUGEPAGE) };
                if rc != 0 {
                    unsafe { libc::munmap(base, reserve_bytes); }
                    return Err(Error::msg("huge page advice failed"));
                }
            }"""
    text = mem.read_text()
    if text.count(anchor) != 1 or "TABLE_HUGE" in text:
        raise ValueError("Unexpected engine source")
    mem.write_text(text.replace(anchor, anchor + code))


def build(native, runner, work):
    from generate import modify
    os.environ["GOOSEW_DAEMON"] = "0"
    stage(native, work)
    modify(work)
    compile_variants(native, runner, work)
    subprocess.run(["patch", "--batch", "--fuzz=0", "-p1", "-i", HERE / "runner.patch"],
                   cwd=work, check=True)
    modules(work)
    hugepage_option(work)
    root = work / "host/wtime-aot"
    shutil.copyfile(HERE / "isolation.rs", root / "src/lib.rs")
    target = Path(os.getenv("CARGO_TARGET_DIR", work / "target")).resolve()
    for action, kind in [("test", "--lib"), ("build", "--bins")]:
        subprocess.run(["cargo", "+1.99.1", action, kind, "--release", "--manifest-path",
                        root / "Cargo.toml", "--target-dir", target], check=True)
    shutil.copy2(target / "release/goose-wtime-aot", work / "runner")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("host", type=Path)
    parser.add_argument("--work", type=Path, default=WORK)
    args = parser.parse_args()
    build(args.compiler.resolve(strict=True), args.host.resolve(strict=True), args.work.resolve())
