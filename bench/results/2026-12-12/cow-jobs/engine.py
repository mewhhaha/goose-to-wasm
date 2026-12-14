"""Install the scratch hook in an isolated copy of the exact Cargo engine revision."""
import json
from pathlib import Path
import subprocess
import tarfile

HERE = Path(__file__).resolve().parent
REV = "58fac262e258579772f3b4535919c4a6e9f5e458"


def prepare(work):
    manifest = work / "host/wtime-aot/Cargo.toml"
    meta = subprocess.check_output(["cargo", "+1.99.1", "metadata", "--format-version", "1",
                                    "--manifest-path", manifest])
    package, = [p for p in json.loads(meta)["packages"] if p["name"] == "wtime-aot"]
    if not package["source"].endswith("#" + REV):
        raise ValueError("Unexpected engine revision")
    src = Path(package["manifest_path"]).parents[2]
    base = work / "engine"
    base.mkdir()
    with subprocess.Popen(["git", "archive", REV, "Cargo.toml", "Cargo.lock", "crates", "tools/wtime-aot"],
                          cwd=src, stdout=subprocess.PIPE) as p:
        with tarfile.open(fileobj=p.stdout, mode="r|") as archive:
            archive.extractall(base, filter="data")
        if p.wait():
            raise RuntimeError("Engine archive failed")
    mem = base / "tools/wtime-aot/host/src/memory.rs"
    text = mem.read_text()
    at = text.index("        if init_bytes > 0 {", text.index("impl PrivateMemoryData"))
    mem.write_text(text[:at] + (HERE / "scratch.rs").read_text() + text[at:] +
                   "\npub static SCRATCH: std::sync::Mutex<Option<std::fs::File>> = std::sync::Mutex::new(None);\n")
    lines = manifest.read_text().splitlines()
    manifest.write_text("\n".join('wtime-aot-host = { path = "../../engine/tools/wtime-aot/host" }'
                                  if s.startswith("wtime-aot-host = ") else s for s in lines) + "\n")
