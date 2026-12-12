"""Build the two compiler variants without modifying the checkout or runtime."""
from hashlib import sha256
import io
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
REV = "0eed9a5485db7a77426656537a6be75a01aea4b2"
W = Path("build/goose-workers").resolve()


def flatten(path):
    # A worker cannot access a root struct global. Keep the same checker
    # scratch fields as separate globals private to each Wasm instance.
    s = path.read_text()
    first = s.index("root struct WatchChkRecScratch {")
    end = s.index("var wchk_rec = WatchChkRecScratch {};") + len("var wchk_rec = WatchChkRecScratch {};")
    fields = s[first:end].split("{")[1].split("}")[0].split(",")
    decls = "".join("var wchk_rec_" + f.strip() + ";\n" for f in fields if f.strip())
    path.write_text((s[:first] + decls + s[end:]).replace("wchk_rec.", "wchk_rec_"))


def v8_layout(path):
    # V8 rejects the 256 GiB memory64 ceiling. Within 16 GiB, give outer
    # locals more room. Only rewrite the fixed table from cg_layout_regions.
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
    weights = []
    for i in range(count):
        depth = i - globals_count
        weights.append(40 if 0 <= depth < 16 else 8 if 16 <= depth < 384 else 1)
    unit = ((limit - start) // sum(weights)) & -8
    offsets = []
    for weight in weights:
        offsets.append(start)
        start += unit * weight
    new = struct.pack(fmt, *offsets, limit)
    path.with_suffix(".tier.wasm").write_bytes(data.replace(old, new))


def main(native):
    os.environ["GOOSEW_DAEMON"] = "0"
    W.mkdir(parents=True, exist_ok=True)
    frozen = W / "frozen"
    candidate = W / "candidate"
    frozen.mkdir()
    archive = subprocess.check_output(["git", "archive", REV, "selfhost/*.goose", "stdlib", "native"])
    with tarfile.open(fileobj=io.BytesIO(archive)) as files:
        files.extractall(frozen, filter="data")
    shutil.copytree(frozen, candidate)
    flatten(candidate / "selfhost/checker.goose")
    subprocess.run(["patch", "--batch", "-p1", "-i", HERE/"pipeline.patch"], cwd=candidate, check=True)
    for name, root in [("base", frozen), ("split", candidate)]:
        for prefix, pages in [("", "4194304"), ("v", "262144")]:
            output = W / f"{prefix}{name}.wasm"
            subprocess.run([native, "selfhost/main.goose", "--stdlib", "stdlib", "--wasm-memory64",
                            "--wasm-max-pages", pages, "-O2", "-o", output], check=True, cwd=root)
            if prefix:
                v8_layout(output)
                output = output.with_suffix(".tier.wasm")
            print(output.name, sha256(output.read_bytes()).hexdigest())


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
