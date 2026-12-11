"""Render the published charts from checked-in measurements using only Python."""
import argparse
from html import escape
import json
from pathlib import Path
from statistics import median

BENCH = Path(__file__).resolve().parent
DEC8 = BENCH / "results/2026-12-08"
DEC11 = BENCH / "results/2026-12-11"
TEAL, BLUE, GOLD, VIOLET = "#00766d", "#285795", "#98520c", "#7056a1"
INK, MUTED = "#142e43", "#475e72"


def read(path):
    return json.loads(path.read_text())


def text(x, y, label, size=15, color=INK, bold=False, align="start"):
    return (f'<text x="{x:g}" y="{y}" text-anchor="{align}" font-size="{size}" '
            f'font-weight="{700 if bold else 400}" fill="{color}">{escape(label)}</text>')


def chart(title, subtitle, panels, footer):
    """Table of bars. Panels share a scale or normalize by row or column."""
    body = [text(26, 39, title, 24, bold=True), text(26, 66, subtitle, 16, MUTED)]
    y = 81
    for heading, columns, rows, scale in panels:
        x0 = 240
        width = (900 - x0) / len(columns)
        values = [vals for _, vals in rows]
        peaks = [max(col) for col in zip(*values, strict=True)]
        if scale == "threads":
            # Use one time axis across thread counts, plus one speedup axis.
            peaks[:-1] = [max(peaks[:-1])] * (len(peaks) - 1)
            scale = "column"
        if len(peaks) != len(columns):
            raise ValueError(heading)
        body.append(f'<rect x="16" y="{y}" width="888" height="35" rx="6" fill="#ecf2f6"/>')
        body.append(text(26, y + 23, heading, 15, bold=True))
        for i, (name, color, _) in enumerate(columns):
            body.append(text(x0 + (i + 0.5) * width, y + 23, name, 15, color, True, "middle"))
        y += 35
        for label, vals in rows:
            body.append(text(26, y + 26, label, 16))
            for i, (v, (_, color, fmt)) in enumerate(zip(vals, columns, strict=True)):
                limit = {"column": peaks[i], "row": max(vals), "shared": max(peaks)}[scale]
                x = x0 + i * width + 8
                w = width - 16
                body.append(f'<rect x="{x:g}" y="{y+30}" width="{w:g}" height="5" rx="2" fill="#e4ebf0"/>')
                body.append(f'<rect x="{x:g}" y="{y+30}" width="{w*v/limit:.2f}" height="5" rx="2" fill="{color}"/>')
                body.append(text(x + w / 2, y + 23, fmt.format(v), 16, color, True, "middle"))
            y += 43
        y += 10
    body.append(text(26, y + 15, footer, 14, MUTED))
    h = y + 36
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="920" height="{h}" viewBox="0 0 920 {h}" role="img" aria-labelledby="title desc">',
        f'<title id="title">{escape(title)}</title>',
        f'<desc id="desc">{escape(subtitle)} {escape(footer)}</desc>',
        f'<rect width="920" height="{h}" rx="14" fill="white"/>',
        '<g font-family="DejaVu Sans, sans-serif">', *body, '</g>', '</svg>', ''
    ])


def self_builds():
    data = read(DEC11 / "readme/comparison.json")
    rounds = data["rounds"]

    def times(key):
        return [r[key]["wall"] for r in rounds]

    standard = [
        ("Native · 1 job", "native1"), ("Native · 8 jobs", "native8"),
        ("wtime-aot · cold", "stock"), ("wtime-aot · cached", "precompiled"),
    ]
    yield "self_compile", chart(
        "One full rebuild of the Goose compiler",
        f"Wasm64 output at -O2   /   {len(rounds)} rounds   /   {data['bytes']:,} identical bytes per build",
        [("Compiler host", [("Median wall time", TEAL, "{:.3f} s")],
          [(label, [median(times(k))]) for label, k in standard], "shared")],
        "Dec 11   ·   Lower is faster. Only the cached run reuses engine code. All four read and compile the full tree.")

    variants = [
        ("Standard · serial", "stock"), ("Copy · 4 workers", "copy4"),
        ("Map · 4 workers", "map4"), ("Map · 8 workers", "map8"),
        ("Parallel checks · 4", "waves4"), ("Parallel checks · 8", "waves8"),
        ("Map + lighter AOT · 8", "lean8"),
    ]
    yield "compiler_workers", chart(
        "Splitting one build across private Wasm instances",
        "Experimental Linux runners   /   cold wtime-aot   /   medians in seconds",
        [("Compiler", [("Full build", TEAL, "{:.3f}"), ("Lifetime checks", BLUE, "{:.3f}"),
                       ("Backend", VIOLET, "{:.3f}")],
          [(label, [median(r[k][field] for r in rounds) for field in ("wall", "lifetime", "backend")])
           for label, k in variants], "column"),
         ("Memory sample", [("Peak proportional set size", BLUE, "{:,.0f} MiB")],
          [(label, [data["memory"][k]["peak_pss_kib"] / 1024]) for label, k in variants if k in data["memory"]],
          "shared")],
        "Dec 11   ·   Each column has its own scale. Phase times cover part of the build. Memory was sampled separately.")


def examples():
    data = read(DEC11 / "readme/examples.json")
    for build in (True, False):
        if build:
            cases = data["suite1_examples_build"]
            keys = ["goosew_unprof_wasm_o2", "goosew_unprof_aot_x64_o2",
                    "goosew_unprof_clang_o2_cached", "upstream_v2026_6_build_o2"]
            names = ["Direct Wasm", "wtime-aot x64", "goosew + Clang", "Upstream"]
            colors = [TEAL, BLUE, GOLD, VIOLET]
            title = "Building eight Goose programs"
            sub = "Native compiler   /   -O2   /   median wall time in milliseconds   /   Clang runtime objects warmed"
            note = "Dec 11   ·   Compare bars within a row. Lower is faster. Upstream is Goose v2026.6 with Clang."
        else:
            cases = data["suite2_runtime"]
            keys = ["goosew_wtime_aot_x64", "goosew_native_o2", "upstream_v2026_6_native_o2", "goosew_wasmtime_cwasm"]
            names = ["wtime-aot x64", "goosew + Clang", "Upstream", "Wasmtime"]
            colors = [BLUE, GOLD, VIOLET, TEAL]
            title = "Running the compiled programs"
            sub = "One CPU   /   -O2   /   five rounds   /   median milliseconds   /   upstream Goose v2026.6"
            note = "Dec 11   ·   Compare bars within a row. Wasmtime uses a prepared module. Mandelbrot times only the kernel."
        cols = [(name, c, "{:,.2f}") for name, c in zip(names, colors, strict=True)]
        rows = [(name, [case[k]["median_wall_s"] * 1000 for k in keys]) for name, case in cases.items()]
        yield "everyday_dev_loop" if build else "program_runtime", chart(
            title, sub, [("Program", cols, rows, "row")], note)


def hosted():
    folder = DEC11 / "readme"
    runs = read(folder / "hosted.json")["rounds"]
    batches = {n: v for name in ("batch-release", "batch-debug")
               for n, v in read(folder / f"{name}.json")["wall_ns"].items()}
    yield "hosted_builds", chart(
        "Running the portable compiler",
        "Wasm64 compiler at -O2   /   separate experiments for guest execution and Node process time",
        [("One -O0 build", [("V8", TEAL, "{:.1f} ms"), ("wtime", BLUE, "{:,.1f} ms"),
                           ("wtime-aot", VIOLET, "{:.1f} ms")],
          [(ex, [median(row[h][ex] for row in runs) / 1e6 for h in ("v8", "wtime", "aot")])
           for ex in ("maze", "sorting")], "shared"),
         ("Node / V8", [("Separate launches", GOLD, "{:.2f} s"), ("One batch", TEAL, "{:.2f} s")],
          [(n + " builds", [median(v[k]) / 1e9 for k in ("single", "batch")]) for n, v in batches.items()], "row")],
        "Dec 11   ·   Top panel excludes startup. Bottom panel includes startup. Compare batch times within each row.")


def large():
    d = read(DEC8 / "compile-speed-campaign/results.json")
    edits, cold = d["suite1_watch_daemon"], d["suite2_cold_lifetimes"]
    split, aot = d["suite3_native_split_c"], d["suite3_aot"]["selfhost"]
    names = [("selfhost", "selfhost_head"), ("squid-lang", "squid_hotsplice")]
    yield "large_builds", chart(
        "Building large projects with native goosew",
        "Frozen sources   /   selfhost and squid-lang   /   warm edits and full builds timed separately",
        [("Wasm64 edit · -O0", [("Watch", TEAL, "{:.2f} ms"), ("Daemon", BLUE, "{:.2f} ms")],
          [(label + " · " + edit, [edits[f"{key}_{tool}_after"][edit]["median_wall_ms"] for tool in ("watch", "daemon")])
           for label, key in names for edit in ("scalar", "structural")], "shared"),
         ("Full build", [("Wasm64 · -O0", TEAL, "{:.2f} s"), ("C source · -O0", BLUE, "{:.2f} s"),
                         ("C source · -O2", VIOLET, "{:.2f} s")],
          [(label, [cold[f"{key}_{target}_j8"]["after_unprof"]["median_wall_ms"] / 1000
                    for target in ("w64_O0", "c_O0", "c_O2")])
           for label, key in (names[0], ("squid-lang", "squid"))], "shared"),
         ("Split C + Clang · -O2", [("Cold", GOLD, "{:.2f} s"), ("One edit", TEAL, "{:.2f} s"),
                                   ("Unchanged", BLUE, "{:.2f} s")],
          [(label, [split[f"split_{key}_O2"][phase]["e2e_ms"] / 1000
                    for phase in ("cold", "warm_1fn_edit", "warm_zero_edit")])
           for label, key in (("selfhost", "selfhost"), ("squid-lang", "squid"))], "shared"),
         ("wtime-aot x64", [("Cold", GOLD, "{:,.1f} ms"), ("Cached", TEAL, "{:,.1f} ms")],
          [("selfhost · -" + level, [aot["selfhost_aot_x64_" + level][field]
                                    for field in ("cold_median_ms", "warm_cache_median_ms")])
           for level in ("O0", "O2")], "shared")],
        "Dec 8   ·   Each panel has its own scale. C source excludes linking. The last two panels produce executables.")


def threading():
    suites = read(DEC8 / "wasm-threads/results.json")["suites"]
    compilers = read(DEC8 / "selfhost-threads/results.json")["multithreaded_8x_self_compile"]
    hosts = [
        ("wtime-aot · 32", "wtime_aot_wasm32"), ("wtime-aot · 64", "wtime_aot_wasm64"),
        ("Wasmtime · 32", "wasmtime_wasm32"), ("Wasmtime · 64", "wasmtime_wasm64"),
        ("Node · 32", "node_noliftoff_wasm32"), ("Web worker · 32", "web_worker_noliftoff_wasm32"),
        ("goosew + Clang", "goosew_native_clang_O2"), ("Upstream v2026.5", "upstream_goose_v2026_5"),
    ]

    def scaling(counts, runs, unit):
        cols = [(f"{t} thread" + ("s" if t > 1 else ""), BLUE, unit) for t in counts]
        cols.append(("Speedup", TEAL, "{:.2f}×"))
        rows = [(label, times + [times[0] / times[-1]]) for label, times in runs]
        return ("Host · address bits", cols, rows, "threads")

    def runtime(suite, key, t):
        return suites[suite]["runners"][key]["by_threads"][str(t)]["median_ms"]

    threads = (1, 2, 4, 8, 16)
    panels = []
    for suite, spec in [("mandelbrot_tiles", hosts),
                        ("mandelbrot_wtime", [("wtime · 32", "wtime_wasm32"), ("wtime · 64", "wtime_wasm64")])]:
        rows = [(label, [runtime(suite, key, n) for n in threads]) for label, key in spec]
        panel = scaling(threads, rows, "{:.1f}")
        panels.append(("1536 × 1536" if suite == "mandelbrot_tiles" else "256 × 256", *panel[1:]))
    yield "thread_scaling", chart(
        "Parallel Mandelbrot rendering",
        "Median milliseconds   /   speedup from 1 to 16 threads   /   32 and 64 denote Wasm address width",
        panels, "Dec 8   ·   One time scale per panel. Node and the Web Worker harness use --no-liftoff.")

    names = [("wtime-aot · 32", "wtime_aot_w32"), ("wtime-aot · 64", "wtime_aot_w64"),
             ("Wasmtime · 32", "wasmtime_w32"), ("goosew + Clang", "goosew_native_c"),
             ("Upstream v2026.5", "upstream_v2026.5")]
    rows = [(label, [compilers[key]["threads"][str(n)]["wall_ms_median"] / 1000 for n in threads[:-1]])
            for label, key in names]
    yield "compiler_throughput", chart(
        "Eight independent compiler builds",
        "One process   /   median seconds for all eight outputs   /   speedup from 1 to 8 threads",
        [scaling(threads[:-1], rows, "{:.2f}")],
        "Dec 8   ·   One time scale across thread counts. Each task builds an entire compiler. All eight outputs were checked.")

    queues = read(DEC8 / "wasm-threads/js_sab_followup.json")["queue_pipeline_10k"]["runners"]
    queue_rows = [(label, [runtime("queue_pipeline", key, n) for n in threads[:-1]])
                  for label, key in hosts if "noliftoff" not in key]
    for label, key in (("Node · 32", "node_sab_default"), ("Web worker · 32", "web_sab_default")):
        queue_rows.append((label, [queues[key]["by_threads"][str(n)]["median_ms"] for n in threads[:-1]]))
    yield "worker_costs", chart(
        "Worker queues and private memory",
        "Median milliseconds   /   10,000 transfers of 1 KiB each   /   separate memory workload at 8 threads",
        [("Queue", [(f"{n} thread" + ("s" if n > 1 else ""), TEAL, "{:.1f}") for n in threads[:-1]],
          queue_rows, "column"),
         ("Memory", [("32 MiB live", BLUE, "{:.1f}"), ("512 MiB live", VIOLET, "{:.1f}")],
          [(label, [runtime(f"memory_isolation_{size}m", key, 8) for size in (16, 256)])
           for label, key in hosts if not key.endswith("64")], "column")],
        "Dec 8   ·   Compare within columns. JS queues use the shared buffer follow-up. JS memory runs use --no-liftoff.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if a chart is missing or stale")
    args = parser.parse_args()
    for suite in (self_builds, examples, hosted, large, threading):
        for name, svg in suite():
            path = BENCH / "charts" / (name + ".svg")
            if args.check:
                if not path.exists() or path.read_bytes() != svg.encode():
                    raise SystemExit(f"Regenerate {path} with python3 bench/readme_charts.py")
            else:
                path.write_bytes(svg.encode())


if __name__ == "__main__":
    main()
