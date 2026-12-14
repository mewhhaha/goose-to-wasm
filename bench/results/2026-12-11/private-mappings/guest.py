"""Build the pinned compiler guests, using the existing emission experiment's ABI adapter."""
from pathlib import Path
import hashlib
import os
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "parallel-wasm-emission"))
import prepare as earlier
sys.path.pop(0)

WORK = Path("build/private-mappings").resolve()
REV = "0eed9a5485db7a77426656537a6be75a01aea4b2"
EXPECTED = {
    "base": "1f45aab3362310512cc628721e4c14bee0eb7e39e53bbdac0902d2302abe3115",
    "bodies": "398d8906d91a786bbca55c4132a11aec0df45b32172e8255c3b4bf809bf5e296",
    "waves": "713b59b1bbe65dbbe9c0dc59481fd16ca89c1306f848f53a2b6886ea7734839e",
}
ARGS = ["selfhost/main.goose", *earlier.ARGS]


def validation_export(data):
    """Apply the same context and v128 slice adapter to the lifetime worker."""
    read, u, block = earlier.read, earlier.u, earlier.block
    sections = {}
    i = 8
    while i < len(data):
        tag = data[i]
        n, i = read(data, i + 1)
        assert tag not in sections
        sections[tag] = data[i:i+n]
        i += n
    code = sections[10]
    count, i = read(code, 0)
    bodies = []
    for _ in range(count):
        n, i = read(code, i)
        bodies.append(code[i:i+n])
        i += n
    needle = b"".join(b"\x42" + u(n) for n in range(21001132, 21001135))
    dispatch, = [j for j, body in enumerate(bodies) if needle in body]
    bodies[dispatch] = bodies[dispatch].replace(needle, bytes.fromhex("20 01 20 02 fd 1d 00 20 02 fd 1d 01"))
    sections[10] = u(count) + b"".join(map(block, bodies))
    worker = read(sections[2], 0)[0] + dispatch + 1
    ne, i = read(sections[7], 0)
    sections[7] = u(ne + 1) + block(b"val_batch") + b"\0" + u(worker) + sections[7][i:]
    return data[:8] + b"".join(bytes([t]) + block(b) for t, b in sections.items())


def make(cc, name):
    root = WORK / "frozen"
    src = WORK / "src"
    shutil.copytree(root / "selfhost", src / "selfhost", dirs_exist_ok=True)
    for sub in ("stdlib", "native"):
        if not (src / sub).exists():
            (src / sub).symlink_to(root / sub)

    def replace(file, first, last, text):
        path = src / "selfhost" / file
        s = path.read_text()
        i = s.index(first)
        j = s.index(last, i) if last else i + len(first)
        path.write_text(s[:i] + text + s[j:])

    if name != "base":
        replace("codegen.goose", "fn gp_wasm_dispatch(", "fn gp_wasm_range(",
                (earlier.HERE / "dispatch.goose.in").read_text())
        replace("parallel.goose", "while arr.len < new_len { arr.push(0); }", None,
                "if arr.len < new_len { arr.resize(new_len, 0); }")
        p = src / "selfhost/codegen.goose"
        p.write_text(re.sub(r"while arr.len < new_len \{ arr.push\((.*)\); \}",
                            r"if arr.len < new_len { arr.resize(new_len, \1); }", p.read_text()))
        call = "generate_wasm(p, output, cg_store);"
        driver = src / "selfhost/driver.goose"
        driver.write_text(driver.read_text().replace(call, "if o.jobs > 1 { p.jobs = min(o.jobs, 8); } " + call))
    if name == "waves":
        replace("checker_lifetimes.goose", "fn gp_life_val_dispatch(", "inline fn life_par_dec_root(",
                (HERE / "validate.goose.in").read_text() + "\n")
        replace("model.goose", "jobs: i64 = 1,", None, "jobs: i64 = 1, validation_jobs: i64 = 1,")
        replace("driver.goose", "p.jobs = gp_effective_jobs(o.jobs);", None,
                "p.validation_jobs = min(max(o.jobs, 1), 8);")
        # Enable dependency recording during discovery as well as dispatch.
        entry = "check_lifetimes(p, scope_parents, scope_depths, scope_functions, pool_references);"
        replace("checker.goose", entry, None,
                "let serial_jobs = p.jobs; p.jobs = p.validation_jobs; " + entry + " p.jobs = serial_jobs;")
    module = WORK / f"{name}.wasm"
    subprocess.run([cc, *ARGS, "-o", module], cwd=src, stdin=subprocess.DEVNULL, check=True)
    if name != "base":
        module.write_bytes(earlier.link(module.read_bytes()))
    if name == "waves":
        module.write_bytes(validation_export(module.read_bytes()))
    digest = hashlib.sha256(module.read_bytes()).hexdigest()
    if digest != EXPECTED[name]:
        raise RuntimeError(f"Unexpected {name} compiler digest {digest}")
    print(name, digest, flush=True)


if __name__ == "__main__":
    os.environ["GOOSEW_DAEMON"] = "0"
    for name in ("base", "bodies", "waves"):
        make(Path(sys.argv[1]).resolve(), name)
