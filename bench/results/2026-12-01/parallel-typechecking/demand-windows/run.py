#!/usr/bin/env python3
"""Select a demand target and collect its direct-worker benchmarks."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def before(point, fragment):
    global source
    assert source.count(point) == 1, point
    source = source.replace(point, fragment + point)


before('cli.add_argument("--rounds"', """\
cli.add_argument("--demand", help="ordered call ID and body ID, separated by a colon")
cli.add_argument("--prerequisite", type=int, action="append", default=[])
cli.add_argument("--survey", action="store_true", help="record rejected workers alongside valid fallbacks")
cli.add_argument("--compact", action="store_true")
cli.add_argument("--parallel-stage", action="store_true")
cli.add_argument("--compare-publication", action="store_true")
cli.add_argument("--compare-isolation", action="store_true")
cli.add_argument("--isolate", action="store_true")
cli.add_argument("--phase-stats", action="store_true")
""")
before('if args.cuts:\n', """\
if args.compare_publication:
    assert args.prefix and args.project and args.launch
    modes = [(mode, call) for mode, call in modes if mode == "ordinary"]
    modes.extend((mode, call) for call in args.launch
                 for mode in ("direct-segments", "direct-compact", "direct-parallel"))
if args.compare_isolation:
    assert args.prefix and args.project and args.launch
    modes = [(mode, call) for mode, call in modes if mode == "ordinary"]
    modes.extend((mode, call) for call in args.launch
                 for mode in ("direct-parallel", "direct-isolated"))
""")
before('            if mode != "ordinary":', """\
            if mode != "ordinary" and args.demand:
                env["GOOSE_NATIVE_DIRECT_DEMAND"] = args.demand
            if mode.startswith("direct") and args.prerequisite:
                env["GOOSE_NATIVE_DIRECT_PREREQUISITES"] = ",".join(map(str, args.prerequisite))
""")
before('                extra_roots = ', """\
                if args.isolate or mode == "direct-isolated":
                    env["GOOSE_NATIVE_DIRECT_ISOLATE"] = "1"
                if args.compact or mode in ("direct-compact", "direct-parallel", "direct-isolated"):
                    env["GOOSE_NATIVE_DIRECT_COMPACT"] = "1"
                if args.parallel_stage or mode in ("direct-parallel", "direct-isolated"):
                    env["GOOSE_NATIVE_DIRECT_PARALLEL_STAGE"] = "1"
                if mode in ("direct-compact", "direct-parallel", "direct-isolated"):
                    env.update(GOOSE_NATIVE_DIRECT_INSTALL="1", GOOSE_NATIVE_DIRECT_SEGMENTS="1",
                               GOOSE_NATIVE_DIRECT_SPARSE="1")
""")
before('            pressure = cpu_pressure_total_us()\n', """\
            stats = Path(directory) / "stats.json"
            if args.phase_stats:
                stats.unlink(missing_ok=True)
                run_args.extend(("--wasm-stats", str(stats)))
""")
point = '                ok = ok and has("LIVE_BUILD_DIRECT_LAUNCH") and has("LIVE_BUILD_DIRECT_WINDOW")'
before(point, '                if not args.survey:\n    ')
before('            result["success"] = ok', """\
            if args.phase_stats and stats.is_file():
                phases = json.loads(stats.read_bytes())
                for key in ("parse_ns", "typecheck_ns", "lifetime_ns", "optimize_ns", "backend_ns"):
                    result[key] = phases[key]
                result["pure_check_ns"] = phases["typecheck_ns"] - phases["lifetime_ns"]
            if mode in ("direct-compact", "direct-parallel", "direct-isolated"):
                ok = ok and has("LIVE_DIRECT_INSTALLED") and has("LIVE_DIRECT_OMITTED_INDEXES")
            result["demand"] = args.demand
            result["prerequisites"] = args.prerequisite
""")
args.output.write_text(source)
