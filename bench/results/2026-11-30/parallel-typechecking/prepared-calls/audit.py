"""Measure worker recipe preparation and displaced serial call choice."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time


def digest(data):
    return sha256(data).hexdigest()


def observe(command, work, mode):
    env=dict(os.environ, GOOSE_CHECK_WIDE_BODIES="1", GOOSE_CHECK_BATCH_STATS="1")
    env.pop("GOOSE_CHECK_PARALLEL_FIELDS", None)
    env.pop("GOOSE_CHECK_CALL_CONTINUATIONS", None)
    if mode == "control":
        env.pop("GOOSE_CHECK_PREPARED_CALLS", None)
    else:
        env["GOOSE_CHECK_PREPARED_CALLS"] = "audit" if mode == "audit" else "1"
    module=work/"blot.wasm"
    stats=work/"stats.json"
    started=time.perf_counter_ns()
    run=subprocess.run([*command,"-o",module,"--wasm-stats",stats],
                       cwd=work,env=env,capture_output=True,check=True,timeout=150)
    elapsed=time.perf_counter_ns()-started
    counters={}
    diagnostics=[]
    for line in run.stderr.splitlines(keepends=True):
        key=tuple(line.split()[:2])
        if key in ((b"body",b"prefixes"),(b"body",b"precheck"),(b"widened",b"body"),(b"prepared",b"calls")):
            counters.update((name, int(value)) for name,value in
                            (part.split("=",1) for part in line.decode().split()[2:]))
        else:
            diagnostics.append(line)
    data=json.loads(stats.read_bytes())
    return dict(mode=mode, counters=counters, check_ms=(data["typecheck_ns"]-data["lifetime_ns"])/1e6,
                wall_ms=elapsed/1e6, wasm=digest(module.read_bytes()), stderr=digest(b"".join(diagnostics)))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--compiler", required=True, type=Path)
    p.add_argument("--entry", required=True, type=Path)
    p.add_argument("--stdlib", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    args=p.parse_args()
    command=[args.compiler.resolve(),args.entry.resolve(),"--stdlib",args.stdlib.resolve(),
             "--target","wasm-direct","--wasm-memory64","--wasm-max-pages","65536",
             "--library","--reachable-program","--expansion-node-limit","1000000","-O0","--jobs","8"]
    modes=("control","audit","publish")
    rows=[]
    with tempfile.TemporaryDirectory(prefix="goose-prefix-cost-") as tmp:
        for i in range(7):
            order=modes[i%3:] + modes[:i%3]
            if i%2:
                order=order[::-1]
            for mode in order:
                row=observe(command,Path(tmp),mode)
                if rows:
                    assert (row["wasm"],row["stderr"]) == (rows[0]["wasm"],rows[0]["stderr"]), row
                rows.append(dict(round=i,**row))
            print(f"round {i}",flush=True)
    summary={}
    for mode in modes:
        groups=[r for r in rows if r["round"]>0 and r["mode"]==mode]
        summary[mode]={k:statistics.median(r["counters"][k] for r in groups)
                       for k in groups[0]["counters"]}
        summary[mode]["check_ms"]=statistics.median(r["check_ms"] for r in groups)
    args.out.write_text(json.dumps(dict(compiler=digest(args.compiler.read_bytes()),command=list(map(str,command)),
                                         summary=summary,rows=rows),indent=2)+"\n")
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    main()
