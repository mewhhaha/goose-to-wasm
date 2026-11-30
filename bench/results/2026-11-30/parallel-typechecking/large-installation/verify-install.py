"""Verify the larger prechecked result and time the snapshot installer."""
import argparse
import gzip
import json
import os
from pathlib import Path
import runpy
import statistics
import subprocess
import tempfile
import time


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("compiler","entry","stdlib","probe","layout","sources","prior","out"):
        cli.add_argument("--"+name,type=Path,required=True)
    cli.add_argument("--pairs",type=int,default=5)
    args=cli.parse_args()
    ref = runpy.run_path(str(args.probe))
    scripts = Path(__file__).resolve().parent
    old = {k:v for k,v in os.environ.items() if not k.startswith((
        "GOOSE_NATIVE_", "GOOSE_OWNER_", "GOOSE_LEASE_", "GOOSE_RELOCATION_", "GOOSE_DELTA_", "GOOSE_CHECK_"))}
    common = [args.compiler.resolve(),args.entry.resolve(),"--stdlib",args.stdlib.resolve(),
              "--target","wasm-direct","--wasm-memory64","--wasm-max-pages","65536",
              "--library","--reachable-program","--expansion-node-limit","1000000","-O0"]
    data = dict(compiler=ref["digest"](args.compiler), cpus=sorted(os.sched_getaffinity(0)),
                wall_paired_median_ns=None, rows=[])
    with gzip.open(args.out.with_suffix(".log.gz"),"wb") as log:
        def run(mode,jobs,dump,index):
            with tempfile.TemporaryDirectory(prefix="goose-publish-large-") as name:
                root=Path(name)
                wasm=root/"blot.wasm"
                stdout=root/"stdout"
                stats=root/"stats.json"
                tape=root/"trace.log"
                cmd=common+["--jobs",str(jobs)]
                cmd+=["--dump-ir"] if dump else ["-o",wasm,"--wasm-stats",stats]
                env=old.copy()
                if mode=="install":
                    env.update(GOOSE_OWNER_TRACE="1", GOOSE_OWNER_LOG=str(tape), GOOSE_DELTA_CALLS="0",
                               GOOSE_LEASE_LOOKAHEAD="9721:9854:660668", GOOSE_RELOCATION_CAPTURE=str(root),
                               GOOSE_RELOCATION_ADOPT=str(scripts/"project-state.py"),
                               GOOSE_RELOCATION_LAYOUT=str(args.layout.resolve()),
                               GOOSE_RELOCATION_SOURCES=str(args.sources.resolve()),
                               GOOSE_RELOCATION_PRIOR=str(args.prior.resolve()))
                beg=time.perf_counter_ns()
                with stdout.open("wb") as out:
                    done=subprocess.run(cmd,env=env,stdout=out,stderr=subprocess.PIPE,timeout=100)
                end=time.perf_counter_ns()
                log.write(f"{mode} {jobs} {int(dump)} {index}\n".encode()+done.stderr)
                assert done.returncode==0,done.stderr[-6000:].decode(errors="replace")
                info=ref["parse_log"](b"".join(r for r in done.stderr.splitlines(keepends=True)
                                                if not r.startswith(b"PROJECTED_INSTALL ")))
                row=dict(mode=mode, jobs=jobs, ir=dump, round=index, wall_ns=end-beg,
                         digest=ref["digest"](stdout if dump else wasm), warnings=info["warnings"])
                assert row["digest"] == (ref["IR"] if dump else ref["WASM"])
                assert row["warnings"] == ref["WARNINGS"]
                install=[x for x in done.stderr.splitlines() if x.startswith(b"PROJECTED_INSTALL ")]
                assert len(install)==(1 if mode=="install" else 0)
                if install:
                    row["patch_bytes"],row["plan_ns"],row["install_ns"] = map(int,install[0].split()[1:])
                    tape_data=tape.read_bytes()
                    assert b"\nOWN W " in tape_data and b"\nOWN P " in tape_data
                    assert b"\nOWN S " not in tape_data and not (root/"ordered-out.bin").exists()
                    assert b"LOOK_SERIAL" not in done.stderr
                    adopted=json.loads((root/"adopt.json").read_text())
                    assert adopted["reused_edges"] == 44 and not adopted["conflicts"]
                    row["added_reused_edges"]=adopted["reused_edges"]
                if not dump:
                    raw=json.loads(stats.read_text())
                    row["checker_ns"]=raw["typecheck_ns"]-raw["lifetime_ns"]
                data["rows"].append(row)
                args.out.write_text(json.dumps(data,indent=2)+"\n")
                print(mode,jobs,dump,index,round(row["wall_ns"]/1e6,1),
                      round(row.get("plan_ns",0)/1e6,1),flush=True)

        for jobs in (1,4,8):
            for dump in (False,True):
                for mode in ("ordinary","install"):
                    run(mode,jobs,dump,0)
        for index in range(1,args.pairs+1):
            order=("ordinary","install") if index%2 else ("install","ordinary")
            for mode in order:
                run(mode,8,False,index)
    timed = {i:{r["mode"]:r for r in data["rows"] if r["round"]==i}
             for i in range(1,args.pairs+1)}
    if timed:
        data["wall_paired_median_ns"]=statistics.median(
            r["install"]["wall_ns"]-r["ordinary"]["wall_ns"] for r in timed.values())
    args.out.write_text(json.dumps(data,indent=2)+"\n")


if __name__ == "__main__":
    main()
