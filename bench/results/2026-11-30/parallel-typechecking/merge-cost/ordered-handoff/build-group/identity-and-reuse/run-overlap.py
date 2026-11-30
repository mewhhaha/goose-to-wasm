#!/usr/bin/env python3
"""Rotate control and replay probes using separately trained token plans."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

parser = argparse.ArgumentParser(description=__doc__)
for name in ("runner", "compiler", "entry", "stdlib", "utilities", "directory"):
    parser.add_argument(name, type=Path)
parser.add_argument("--rounds", default=3, type=int)
args = parser.parse_args()
arms = ("control", "ready", "waiting")
modes = {"ready": "ready", "waiting": "replay"}
base = [
    sys.executable, args.runner, args.compiler, args.entry, args.stdlib, args.utilities,
]
flags = [
    "--launch", "1038202", "--protocol-root", "1034809", "--ordered-prelude", "none",
    "--stream-call", "1038519", "--stream-callee", "1034809", "--function-alias",
    "--structural-keys", "--aux-alias", "--freeze", "--wide-isolation", "--split-apply",
    "--packet-prepare", "--shadow-group", "--only", "audit-second",
]
plans = {}
for arm, mode in modes.items():
    plan = json.loads((args.directory / f"{arm}-plan.json").read_text())
    tokens = sorted(row["token"] for row in plan["selected"])
    assert len(set(tokens)) == len(tokens)
    plans[arm] = ["--exchange", f"{mode}:" + ",".join(map(str, tokens))]
for index in range(args.rounds):
    shift = index % len(arms)
    for arm in arms[shift:] + arms[:shift]:
        output = args.directory / f"replay-{arm}-{index}.json"
        subprocess.run([*base, output, *flags, *plans.get(arm, [])], check=True)
