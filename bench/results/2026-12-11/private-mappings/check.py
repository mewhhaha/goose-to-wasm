"""Verify the optimized runner against the same large build and a late lifetime error."""
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile

from guest import WORK, ARGS
from measure import RUNNERS, trial

# The same failure as tests/test_diagnostics.py, in a large enough program
# to exercise parallel lifetime validation and the serial diagnostic replay.
BAD_MAIN = """import driver;

fn clear_it(buf: u8[>..<]&) { buf.clear(); }
fn main() {
    var data: u8[>..<] = [65, 66, 67];
    let view = data[..];
    clear_it(data);
    print(view[0]);
    exit(driver_main());
}
"""


def diagnostics(case, module, jobs, root):
    cmd = [RUNNERS[case], "--memory-limit-mib", "262144", WORK / (module + ".wasm"),
           "--", *ARGS, "--jobs", str(jobs), "--check"]
    proc = subprocess.run(cmd, cwd=root, stdin=subprocess.DEVNULL, capture_output=True,
                          env=dict(os.environ, GOOSEW_DAEMON="0"))
    if proc.returncode != 1 or b"array shrink invalidates" not in proc.stderr:
        raise RuntimeError(proc.stderr.decode(errors="replace"))
    calls = re.findall(rb"^val_batch jobs .*\n", proc.stderr, re.MULTILINE)
    if case == "mapped" and not calls:
        raise RuntimeError("expected validation workers")
    return proc.stdout, re.sub(rb"^val_batch jobs .*\n", b"", proc.stderr, flags=re.MULTILINE), len(calls)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        root = Path(tmp)
        for sub in ("stdlib", "native", "selfhost"):
            shutil.copytree(WORK / "frozen" / sub, root / sub)
        (root / "selfhost/main.goose").write_text(BAD_MAIN)
        base = diagnostics("stock", "base", 1, root)
        waves = diagnostics("mapped", "waves", 4, root)
        if base[:2] != waves[:2]:
            raise RuntimeError(f"Different diagnostics\n{base}\n{waves}")
        print(f"Matched diagnostic after {waves[2]} validation waves", flush=True)
    reference = (WORK / "base.wasm").read_bytes()
    for case in ("stock", "copy4", "map4", "waves4", "map8", "waves8", "lean8"):
        trial(case, reference)
