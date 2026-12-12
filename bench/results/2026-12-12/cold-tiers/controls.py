"""Measure reference modes independently from the head-to-head cold engine runs."""

import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "stage-speed"))
from measure import build, digest, ROOT, trial


def main(folder, builder, native, rounds):
    os.environ["GOOSEW_DAEMON"] = "0"
    guest = folder / "base.wasm"
    expected = folder / "check.wasm"
    assert (
        digest(expected)
        == "27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c"
    )
    ref = expected.read_bytes()
    source = folder / "frozen"
    v8 = folder / "v8.wasm"
    build(builder, v8, True)
    cache = folder / "regular.aot"
    cache.unlink(missing_ok=True)
    opts = ["--threads", "8", "--memory-limit-mib", "262144"]
    specs = {
        "native-1": ([native], 1, False),
        "native-8": ([native], 8, False),
        "v8-2": (
            ["node", ROOT / "scripts/run_wasm.mjs", "--threads", "8", v8, "--"],
            2,
            True,
        ),
        "quick-1": ([folder / "verified", *opts, guest, "--"], 1, False),
        "quick-2": ([folder / "verified", *opts, guest, "--"], 2, True),
        "regular-2": ([folder / "stock", *opts, guest, "--"], 2, True),
        "prepared-2": (
            [folder / "stock", *opts, "--cache", cache, guest, "--"],
            2,
            True,
        ),
    }
    trial(*specs["prepared-2"], folder, source, ref)
    assert cache.is_file()
    report = dict(
        sha256={
            p.name: digest(p)
            for p in (
                expected,
                native,
                guest,
                v8,
                folder / "verified",
                folder / "stock",
            )
        },
        node=subprocess.check_output(["node", "--version"], text=True).strip(),
        runs=[],
    )
    for i in range(rounds):
        names = list(specs)
        order = names[i % len(names) :] + names[: i % len(names)]
        for mode in order[::-1] if i % 2 else order:
            row = trial(*specs[mode], folder, source, ref)
            report["runs"].append(dict(mode=mode, round=i + 1, **row))
            (folder / "controls.json").write_text(json.dumps(report, indent=2) + "\n")
            print(
                i + 1,
                mode,
                round(row["wall"], 3),
                round(row["other_cpus"], 2),
                flush=True,
            )


if __name__ == "__main__":
    main(*(Path(x).resolve() for x in sys.argv[1:4]), int(sys.argv[4]))
