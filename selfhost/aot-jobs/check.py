"""Compare the threaded driver to a native compiler using the same inputs."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "selfhost/wasm-jobs"))
CASES = runpy.run_path(str(ROOT / "selfhost/wasm-jobs/check.py"))["CASES"]
CASES["collision"] = ("fn main() { print(7); }\n", "output would overwrite")


def chain(count):
    helpers = "".join(f"fn add_{i}(x: i64) -> i64 {{ return x + {i}; }}\n" for i in range(count))
    calls = "".join(f"x = add_{i}(x); " for i in range(count))
    return helpers + "fn main() { var x: i64 = 0; " + calls + "print(x); }\n"


CASES["chain"] = (chain(100), "")
CASES["large_values"] = (chain(4000), "")
WIDE = ["--wasm-memory64", "--wasm-max-pages", "4194304"]


def run(cmd, cwd, lib=None, trace=False, force=False):
    env = dict(os.environ, GOOSEW_DAEMON="0")
    for key in ("WTIME_AOT_BIN", "WTIME_AOT_TIMINGS", "GOOSEW_JOB_TRACE", "GOOSEW_WTIME_AOT_LIB"):
        env.pop(key, None)
    env.pop("GOOSEW_AOT_WORKER", None)
    if force:
        env["GOOSEW_AOT_WORKER"] = "force"
    if lib:
        env["GOOSEW_WTIME_AOT_LIB"] = str(lib)
    if trace:
        env["GOOSEW_JOB_TRACE"] = "1"
    return subprocess.run(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=120)


def compare(args, cwd):
    results = {}
    (cwd / "message.txt").write_text("worker input\n")
    for name, (source, error) in CASES.items():
        src = name + ".goose"
        (cwd / src).write_text(source)
        out = cwd / (src if name == "collision" else "out")
        initial = source.encode() if name == "collision" else b"previous build"
        variants = [("stock", args.stock, args.library, "8"), ("default", args.compiler, None, "8"),
                    ("thread", args.compiler, None, "8")]
        if name == "chain":
            variants += [("one", args.compiler, None, "1"), ("auto", args.compiler, None, "auto"),
                         ("oldLibrary", args.compiler, args.library, "8")]
        for mode, compiler, lib, jobs in variants:
            out.write_bytes(initial)
            flags = [src, "--stdlib", ROOT/"stdlib", "--jobs", jobs, "--target", "aot-x64", "-O2", "-o", out.name]
            proc = run([compiler, *flags], cwd, lib, trace=mode != "stock",
                       force=mode in {"thread", "oldLibrary", "one"})
            stderr = proc.stderr.splitlines(keepends=True)
            steps = [line.split()[1].decode() for line in stderr if line.startswith(b"job ")]
            err = b"".join(line for line in stderr if not line.startswith(b"job "))
            if name == "workers":
                # Standalone ELF does not implement the queue host.
                error = "hardware_threads"
            expected = 2 if name == "workers" else int(bool(error))
            if proc.returncode != expected or error.encode() not in err or (out.read_bytes() == initial) != bool(error):
                raise RuntimeError(name, mode, proc.returncode, proc.stderr)
            if mode == "thread":
                expect = {"chain":"used", "large_values":"used", "embed":"used", "lifetime":"discarded", "proof":"discarded",
                          "workers":"discarded"}.get(name)
                if expect and expect not in steps:
                    raise RuntimeError(name, expect, steps)
            elif steps:
                raise RuntimeError("Unexpected launch", name, mode, steps)
            result = dict(exit=proc.returncode, stderr=sha256(err).hexdigest(),
                          stdout=sha256(proc.stdout).hexdigest(), output=sha256(out.read_bytes()).hexdigest())
            if results.setdefault(name, dict(result=result, paths={}))["result"] != result:
                raise RuntimeError(name, mode, result)
            path = steps[-1] if steps else "ordinary"
            if mode == "thread" and name == "collision":
                if "aot" not in steps or "used" in steps:
                    raise RuntimeError("Expected output rejection after preparation", steps)
                path = "rejected"
            results[name]["paths"][mode] = path
            expected_sum = {"chain": b"4950", "large_values": b"7998000"}.get(name)
            if expected_sum and subprocess.check_output([out], cwd=cwd, timeout=10).strip() != expected_sum:
                raise RuntimeError("Wrong result from generated executable")
    return results


def rebuild(args, cwd):
    (cwd/"selfhost").mkdir()
    for path in (args.source/"selfhost").glob("*.goose"):
        shutil.copyfile(path, cwd/"selfhost"/path.name)
    for folder in ("native", "stdlib"):
        shutil.copytree(args.source/folder, cwd/folder)
    flags = ["selfhost/main.goose", "--stdlib", "stdlib", *WIDE, "-O2"]
    images = []
    for compiler, lib in [(args.stock, args.library), (args.compiler, None)]:
        elf = cwd/"compiler"
        elf.unlink(missing_ok=True)
        proc = run([compiler, *flags, "--jobs", "8", "--target", "aot-x64", "-o", elf.name],
                   cwd, lib, trace=True)
        if proc.returncode or (compiler == args.compiler and b"job used " not in proc.stderr):
            raise RuntimeError(proc.stderr)
        images.append(sha256(elf.read_bytes()).hexdigest())
    if images[0] != images[1]:
        raise RuntimeError("ELF mismatch", images)
    for cmd, output in [([args.stock], "reference.wasm"), ([elf, "--allow-files", cwd, "--"], "guest.wasm")]:
        proc = run([*cmd, *flags, "--jobs", "1", "-o", output], cwd)
        if proc.returncode:
            raise RuntimeError(proc.stderr)
    guest = (cwd/"guest.wasm").read_bytes()
    if guest != (cwd/"reference.wasm").read_bytes():
        raise RuntimeError("Compiler output mismatch")
    return dict(elf=images[0], wasm=sha256(guest).hexdigest(), bytes=len(guest))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stock", type=Path)
    cli.add_argument("library", type=Path, help="stock wtime library without prepare/finish exports")
    cli.add_argument("compiler", type=Path, help="goosew-aot-jobs next to its library")
    cli.add_argument("output", type=Path)
    cli.add_argument("--source", type=Path, help="optionally include the full self-build")
    args = cli.parse_args()
    args.stock, args.library, args.compiler = (p.resolve(strict=True) for p in (args.stock, args.library, args.compiler))
    with tempfile.TemporaryDirectory(dir=args.output.resolve().parent) as tmp:
        result = dict(cases=compare(args, Path(tmp)))
        if args.source:
            result["selfbuild"] = rebuild(args, Path(tmp))
        args.output.write_text(json.dumps(result, indent=2)+"\n")
        print("Matched", len(result["cases"]), "cases", result.get("selfbuild", ""))
