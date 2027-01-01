#!/usr/bin/env python3
"""Compiles the examples and the conformance programs with gosling and compares
what they print with what the test cases expect.

    python3 gosling/check.py build/bin/goosew [part of a file name]

goosew holds gosling. `wtime-aot` has to be on PATH. Programs from the upstream archive are read from UPSTREAM (default:
unpacked into a temporary directory)."""
import collections, concurrent.futures, json, os, pathlib, subprocess, sys, tarfile, tempfile

root = pathlib.Path(__file__).resolve().parents[1]
goosew, only = os.path.abspath(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else ""


def outcome(case, work, upstream):
    name = case["source"]
    source = upstream / name[9:] if name.startswith("upstream:") else root / name
    out = pathlib.Path(tempfile.mkdtemp(dir=work)) / "program"
    module = out.with_suffix(".wasm")
    try:
        made = subprocess.run([goosew, "--gosling", source, "--stdlib", root / "stdlib", "-o", module, *(["--debug"] if case.get("debug") else [])],
                              capture_output=True, text=True, timeout=20)
        if made.returncode or made.stderr and "warning:" not in made.stderr:
            return "refused" if ": error" in made.stderr or "import" in made.stderr else "compiler stopped", made.stderr
        built = subprocess.run(["wtime-aot", "--backend", "x64", module, "-o", out], capture_output=True, text=True, timeout=30)
        if built.returncode:
            return "refused by wtime-aot", built.stderr
        ran = subprocess.run([out], input=case.get("stdin", "").encode(), capture_output=True, timeout=20)
    except subprocess.TimeoutExpired:
        return "timeout", ""
    want = case["expect"]
    right = ran.stdout.decode(errors="replace") == want["stdout"] and (ran.returncode == 0) == (want.get("exit", 0) == 0)
    return ("right" if right else "wrong"), f"exit {ran.returncode}: {ran.stdout[:200]!r} {ran.stderr[:200]!r}"


cases = {}
for case in json.loads((root / "tests/conformance/cases.json").read_text())["cases"]:
    # C parts are outside of what this tries.
    if case["phase"] == "run" and "stdout" in case.get("expect", {}) and not case.get("native_sources") and only in case["source"]:
        cases.setdefault((case["source"], case.get("stdin", "")), case)
with tempfile.TemporaryDirectory() as work:
    upstream = pathlib.Path(os.environ.get("UPSTREAM", work + "/upstream"))
    if not upstream.exists():
        with tarfile.open(root / "tests/conformance/upstream.tar.gz") as archive:
            archive.extractall(upstream, filter="data")
    with concurrent.futures.ThreadPoolExecutor() as pool:
        results = list(pool.map(lambda c: (c["source"], *outcome(c, work, upstream)), cases.values()))
print(len(results), "programs:", ", ".join(f"{n} {k}" for k, n in collections.Counter(r[1] for r in results).most_common()))
if only:
    for name, kind, detail in results:
        print(kind, name, detail.strip().split("\n")[0][:200])
