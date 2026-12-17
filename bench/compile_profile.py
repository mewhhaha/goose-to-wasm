"""Decode the native compiler's clock calls and sample its executing functions."""

import hashlib
import json
import os
import re
import struct
import subprocess as sp
import tarfile
from bisect import bisect_right
from collections import Counter, defaultdict, namedtuple
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
Event = namedtuple("Event", "kind tid time arg cpu faults")


def symbols(binary, work):
    # The workload and the compiler are different programs with different IDs.
    # Only use a Goose name map if we can reconstruct the pinned bootstrap C.
    text = sp.check_output(["nm", "-Sn", "--defined-only", binary], text=True)
    table = {}
    for line in text.splitlines():
        fields = line.split()
        if len(fields) == 4 and fields[2] in ("t", "T"):
            address, size, _, name = fields
            table[int(address, 16)] = (int(size, 16), name)
    ids = {
        int(match[1])
        for _, n in table.values()
        if (match := re.fullmatch(r"g_fn(\d+)", n))
    }
    names = {}
    seed = HERE.parent / "bootstrap"
    if ids:
        build = work / "map"
        build.mkdir()
        with tarfile.open(seed / "sources.tar.gz") as archive:
            archive.extractall(build, filter="data")
        (build / "selfhost").rename(build / "sources")
        sp.run(
            [
                binary,
                "sources/main.goose",
                "--stdlib",
                "stdlib",
                "--target",
                "native",
                "-O2",
                "--wasm-stats",
                "map.json",
                "-o",
                "generated.c",
            ],
            cwd=build,
            env=dict(os.environ, GOOSEW_DAEMON="0"),
            check=True,
        )
        generated = hashlib.sha256((build / "generated.c").read_bytes()).hexdigest()
        functions = json.loads((build / "map.json").read_text())["function_names"]
        if generated == json.loads((seed / "seed.json").read_text())[
            "c_sha256"
        ] and ids.issubset({f["id"] for f in functions}):
            for f in functions:
                src = f["source"].replace("sources/", "selfhost/")
                names[f"g_fn{f['id']}"] = f"{f['name']}  {src}:{f['line']}"
    starts = sorted(table)

    def lookup(pc):
        idx = bisect_right(starts, pc) - 1
        if idx >= 0:
            size, name = table[starts[idx]]
            if pc < starts[idx] + size:
                return names.get(name, name)
        return "[external or unresolved]"

    return lookup, len(names)


def timeline(raw, stats):
    rows = [Event(chr(k), *rest) for k, *rest in struct.iter_unpack("6Q", raw)]
    clocks = defaultdict(list)
    for e in rows:
        if e.kind == "C":
            clocks[e.tid].append(e)
    if not clocks:
        raise ValueError(
            "No compiler clocks observed. Use a dynamically linked Linux compiler."
        )
    (main,) = [e.tid for e in rows if e.kind == "M"]
    first, parsed, life, done, checked, opt, last = clocks.pop(main)
    if clocks:
        ((worker, (begin, emit, end)),) = clocks.items()
    else:
        begin, emit, end = checked, opt, last
    for name, a, b in [
        ("parse", first, parsed),
        ("typecheck", parsed, checked),
        ("lifetime", life, done),
        ("optimize", begin, emit),
        ("backend", emit, end),
    ]:
        if b.time - a.time != stats[name + "_ns"]:
            raise ValueError(f"{name} clock calls disagree with --wasm-stats")

    spans = []

    def add(name, lane, start, stop):
        a, b = start.time, stop.time
        if b < a:
            raise ValueError(f"Unexpected order at {name}")
        spans.append(
            {
                "name": name,
                "lane": lane,
                "start": (a - first.time) / 1e6,
                "ms": (b - a) / 1e6,
                "thread_cpu_ms": (stop.cpu - start.cpu) / 1e6
                if start.tid == stop.tid
                else None,
                "minor_faults": stop.faults - start.faults
                if start.tid == stop.tid
                else None,
            }
        )

    add("Parse", "serial", first, parsed)
    if clocks:
        (request,) = [e.arg for e in rows if e.tid == worker and e.kind == "T"]
        (fork,) = [
            e for e in rows if e.kind == "F" and e.time == request and e.tid == main
        ]
        # The worker broadcasts gs_threads_done after releasing its region.
        finish = max(
            (
                e
                for e in rows
                if e.tid == worker
                and e.kind == "B"
                and end.time <= e.time <= checked.time
            ),
            key=lambda e: e.time,
        )
        add("Type check", "serial", parsed, fork)
        add("Handoff", "main", fork, life)
        add("Lifetimes", "main", life, done)
        add("Setup and validate", "worker", fork, begin)
        add("Optimize", "worker", begin, emit)
        add("Emit", "worker", emit, end)
        add("Release", "worker", end, finish)
        add("Finish", "serial", max(done, finish, key=lambda e: e.time), last)
    else:
        add("Type check", "serial", parsed, life)
        add("Lifetimes", "serial", life, done)
        add("Validate", "serial", done, checked)
        add("Optimize", "serial", checked, opt)
        add("Emit", "serial", opt, last)
    for span in spans:
        span["limit_ms"] = saving(spans, span["name"], 1)
        span["half_ms"] = saving(spans, span["name"], 0.5)
    counts = Counter()
    for e in rows:
        if e.kind != "S" or not first.time <= e.time < last.time:
            continue
        lane = (
            "main"
            if e.tid == main
            else "worker"
            if clocks and e.tid == worker
            else "pool"
        )
        offset = (e.time - first.time) / 1e6
        phase = next(
            (
                s["name"]
                for s in spans
                if s["lane"] in ("serial", lane)
                and s["start"] <= offset < s["start"] + s["ms"]
            ),
            "Parallel pool" if lane == "pool" else "Waiting",
        )
        counts[phase, e.arg] += 1
    return {
        "spans": spans,
        "compile_ms": (last.time - first.time) / 1e6,
    }, counts


def saving(spans, name, fraction):
    """Wall time saved if one phase takes a fraction less, all else fixed."""
    phase = next(s for s in spans if s["name"] == name)
    if phase["lane"] == "serial":
        return phase["ms"] * fraction
    lead = sum(
        s["ms"] * (1 if s["lane"] == phase["lane"] else -1)
        for s in spans
        if s["lane"] != "serial"
    )
    return min(max(lead, 0), phase["ms"] * fraction)


def profile(args, data, binary, work, measure):
    sp.run(
        [
            os.environ.get("CC", "cc"),
            "-O2",
            "-shared",
            "-fPIC",
            HERE / "compile_probe.c",
            "-ldl",
            "-pthread",
            "-o",
            work / "probe.so",
        ],
        check=True,
    )
    lookup, names = symbols(binary, work)
    data.update(mapped_functions=names, goal_ms=args.goal_ms, runs=[])
    samples = defaultdict(Counter)
    for i in range(args.rounds):
        with (work / "probe.bin").open("w+b") as probe:
            result = measure(binary, data["flags"], work, args.expected, probe)
            probe.seek(0)
            trace, counts = timeline(
                probe.read(), json.loads((work / "stats.json").read_text())
            )
        for (phase, pc), n in counts.items():
            samples[phase][lookup(pc)] += n
        data["runs"].append(dict(**result, **trace))
        print(
            f"Trace {i + 1}   {trace['compile_ms']:.2f} ms in compiler   {result['other_cpus']:.2f} other CPUs",
            flush=True,
        )
    runs = data["runs"]
    middle = median(r["compile_ms"] for r in runs)
    best = min(range(len(runs)), key=lambda i: abs(runs[i]["compile_ms"] - middle))
    data["representative"] = best
    data["samples"] = {
        k: {"total": v.total(), "top": v.most_common(12)} for k, v in samples.items()
    }
    if not samples:
        raise ValueError(
            "No samples collected. Increase --rounds or check SIGPROF availability."
        )
    for phase in sorted(runs[best]["spans"], key=lambda s: -s["half_ms"]):
        print(
            f"{phase['name']:20} {phase['ms']:7.2f} ms   2× saves {phase['half_ms']:6.2f} ms   limit {phase['limit_ms']:6.2f} ms"
        )
        hot = samples.get(phase["name"])
        if hot:
            name, n = hot.most_common(1)[0]
            print(f"  {n}/{hot.total()} samples  {name}")
    report = json.dumps(data, indent=2)
    (args.out / "profile.json").write_text(report + "\n")
    template = (HERE / "compile_profile.html").read_text()
    (args.out / "profile.html").write_text(
        template.replace("/*DATA*/ null", report.replace("<", "\\u003c"))
    )
