"""Run a freshly built native release from outside its installation and checkout."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def check(archive):
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        install = work / "install"
        shutil.unpack_archive(archive, install)
        compiler, = install.glob("*/bin/goosew.exe" if sys.platform == "win32" else "*/bin/goosew")
        (work / "hello.goose").write_text('fn main() { print("Hello"); }\n')
        for flags in ([], ["--wasm-memory64"]):
            result = subprocess.run(
                [compiler, "hello.goose", "--no-daemon", "--run", "--runner", "node", *flags],
                cwd=work, stdout=subprocess.PIPE, text=True, check=True, timeout=60,
            )
            if result.stdout != "Hello\n":
                raise SystemExit(f"Unexpected output for {flags}: {result.stdout!r}")
        host = compiler.parent.parent / "host" / "linux" / "x64.goose"
        subprocess.run(
            [compiler, host, "--no-daemon", "--library", "--target", "wasm-direct", "--wasm-memory64",
             "--wasm-fixed-regions", "--wasm-max-pages", "32", "--wasm-outline", "-O2", "-o", "host.wasm"],
            cwd=work, check=True, timeout=60,
        )


if __name__ == "__main__":
    check(sys.argv[1])
