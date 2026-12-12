"""Exercise both join paths and the one-thread fallback with the benchmark guests."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from run import AOT, FLAGS, GUESTS, JS, NODE, W

CASES = {
    "lifetime": ("fn bad() -> i64& { var n: i64 = 23; return n; }\nfn main() { print(bad()); }\n",
                 "returned reference points into"),
    "type": ("fn main() { print(unknown_name); }\n", "unknown name"),
    "parse": ("fn main( {\n", "error:"),
    "embed": ('let data = embed_file("message.txt");\nfn main() { print(data); }\n', ""),
    "workers": (Path("docs/WASM_EXAMPLES.md").read_text().split("```goose\n")[1].split("```")[0], ""),
}


def compile_case(cmd, name, threads, expected):
    out = Path("trial.wasm")
    stats = Path("trial.json")
    out.unlink(missing_ok=True)
    stats.unlink(missing_ok=True)
    args = [*cmd, name + ".goose", *FLAGS, "--jobs", "2", "--wasm-stats", stats, "-o", out]
    p = subprocess.run(args, capture_output=True, timeout=60, stdin=subprocess.DEVNULL)
    if expected:
        if p.returncode != 1 or out.exists() or expected.encode() not in p.stderr:
            raise RuntimeError(name, p.returncode, p.stderr)
    elif p.returncode or not out.exists():
        raise RuntimeError(name, p.returncode, p.stderr)
    elif ("worker_lifetime_ns" in json.loads(stats.read_text())) != (threads == 2):
        raise RuntimeError(name, "Wrong execution path")
    return dict(exit=p.returncode, stderr=sha256(p.stderr).hexdigest(),
                wasm=sha256(out.read_bytes()).hexdigest() if out.exists() else None)


def main(native):
    os.environ["GOOSEW_DAEMON"] = "0"
    report = {}
    with TemporaryDirectory(dir=W) as tmp:
        os.chdir(tmp)
        Path("stdlib").symlink_to(W/"frozen"/"stdlib")
        Path("message.txt").write_text("worker input\n")
        for name, (source, error) in CASES.items():
            Path(name + ".goose").write_text(source)
            result = compile_case([native], name, 1, error)
            report[name] = result
            for engine, host in [("aot", [AOT, "--memory-limit-mib", "262144"]), ("v8", [NODE, JS])]:
                guest = W / (GUESTS[engine][1] + ".wasm")
                for n in ([1, 2] if name == "workers" else [2]):
                    observed = compile_case([*host, "--threads", str(n), guest, "--"], name, n, error)
                    if observed != result:
                        raise ValueError(engine, name, result, observed)
            print(name, "ok", flush=True)
        os.chdir(W)
    (W/"checks.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
