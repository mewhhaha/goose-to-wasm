"""Generate the graphs of README.md and the benchmark guide, and the README's benchmark text, from the recorded trials."""
import argparse
from html import escape
from math import ceil, log10
import json
import re
from pathlib import Path
from statistics import median

BENCH = Path(__file__).resolve().parent
DEC8 = BENCH / "results/2026-12-08"
PORTABLE = BENCH / "results/2026-12-11/readme"
REBUILD = BENCH / "results/2026-12-12/self-compile"
COLD = REBUILD.parent / "cold-tiers"
CHECKS = BENCH / "results/2026-12-14/v2026.6-4"
CONC = BENCH / "results/2026-12-14/higher-concurrency"
RELEASE = BENCH / "results/2026-12-17/v2026.6-8"
# The release that README.md shows: the newest run that bench/release/collect.py saved.
CURRENT = max((p.parent for p in BENCH.glob("results/*/*-wtime-*/run.json")),
              key=lambda p: (p.parent.name, [int(n) for n in re.findall(r"\d+", p.name)]))
GOOSEW, WTIME = CURRENT.name.split("-wtime-")
NATIVE = BENCH / "results/2026-12-16/native-c"
INK, MUTED, GRID = "#11273f", "#50647a", "#d9e2ec"
# Green identifies goosew across toolchain comparisons, even where it takes longer.
GREEN, JADE, LIME = "#16c46b", "#009c7a", "#97d638"
BLUE, MANGO, VIOLET, PINK = "#4397f5", "#ffae32", "#9972f5", "#ff758d"
# Keep the bright bar colors out of small text on the white background.
LABEL = {
    GREEN: "#00723f", JADE: "#006451", LIME: "#426900", BLUE: "#155cae",
    MANGO: "#994800", VIOLET: "#6239bb", PINK: "#ae2d52",
}


def read(path):
    return json.loads(path.read_text())


def text(x, y, label, size=17, color=INK, bold=False, align="start"):
    return (f'<text x="{x:.2f}" y="{y:.2f}" text-anchor="{align}" font-size="{size}" '
            f'font-weight="{700 if bold else 400}" fill="{color}">{escape(str(label))}</text>')


def line(x, y, x2, y2, color=GRID, width=1, dash=""):
    pattern = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<path d="M{x:.2f} {y:.2f} L{x2:.2f} {y2:.2f}" '
            f'stroke="{color}" stroke-width="{width}"{pattern}/>')


def bar(x, y, w, h, style):
    color, striped = style
    rect = f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" rx="2"'
    return rect + f' fill="{color}"/>' + (rect + ' fill="url(#stripe)"/>' if striped else "")


def legend(series):
    body = []
    x = 30
    for name, style in series:
        body.extend([bar(x, 62, 26, 17, style), text(x + 35, 77, name, 17, bold=True)])
        x += 65 + len(name) * 11.5
    return body


def svg(title, height, body):
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{height}" viewBox="0 0 960 {height}" role="img" aria-labelledby="title">',
        f'<title id="title">{escape(title)}</title>',
        '<defs><pattern id="stripe" width="10" height="10" patternUnits="userSpaceOnUse">',
        '<path d="M-1 1L1 -1M0 10L10 0M9 11L11 9" stroke="white" stroke-opacity=".33" stroke-width="3"/>',
        '</pattern></defs>',
        f'<rect x="1" y="1" width="958" height="{height - 2}" rx="12" fill="white" stroke="{GRID}"/>',
        '<g font-family="DejaVu Sans, sans-serif">', text(28, 40, title, 26, bold=True),
        *body, '</g>', '</svg>', ''
    ])


def ticks_for(value):
    """Round axis steps that leave room for a label past the longest bar."""
    step = next(m * 10 ** e for e in range(-3, 6) for m in (1, 2, 5) if m * 10 ** e * 6 >= value * 1.12)
    return [round(step * i, 6) for i in range(ceil(value * 1.12 / step) + 1)]


def horizontal(title, rows, ticks, fmt, parts=(), *, ranges=()):
    """One linear axis for all bars. Stacked rows contain measured components."""
    body = legend(parts)
    left, top, width, step = 239, 97 if parts else 60, 574, 58
    bottom = top + step * len(rows)
    for t in ticks:
        x = left + width * t / ticks[-1]
        body.extend([line(x, top, x, bottom, dash="4 4"),
                     text(x, bottom + 26, t, 16, MUTED, align="middle")])
    for i, (name, value, style) in enumerate(rows):
        y = top + i * step + step / 2
        body.append(text(left - 15, y + 6, name, 17, bold=True, align="end"))
        total = sum(value) if parts else value
        if not 0 < total <= ticks[-1]:
            raise ValueError((name, total))
        x = left
        chunks = zip(value, parts, strict=True) if parts else [(total, ("", style))]
        for v, (_, fill) in chunks:
            w = v / ticks[-1] * width
            if v < 0:
                raise ValueError((name, v))
            body.append(bar(x, y - 19, w, 38, fill))
            if parts and w >= 46 and w < width * total / ticks[-1] - 1:
                body.append(text(x + w / 2, y + 6, f"{v:.2f}", 15, "#061d30", True, "middle"))
            x += w
        if ranges:
            low, high = ranges[i]
            lo, hi = (left + width * v / ticks[-1] for v in (low, high))
            body.extend([line(lo, y, hi, y, INK, 2),
                         line(lo, y - 6, lo, y + 6, INK, 2),
                         line(hi, y - 6, hi, y + 6, INK, 2)])
            x = hi
        body.append(text(x + 10, y + 6, fmt.format(total), 18, bold=True))
    return svg(title, bottom + 48, body)


def grouped(title, rows, series, ticks, fmt, gap=None):
    """Side-by-side columns. A marked axis break skips only an empty interval."""
    body = legend(series)
    left, width, top, bottom = 68, 870, 112, 409
    step = width / len(rows)
    bar_width = min(74, step * (0.94 if len(series) >= 4 else 0.83) / len(series))
    label_size = 15 if bar_width < 42 else 16
    skip = gap[1] - gap[0] if gap else 0
    scale = (bottom - top - (26 if gap else 0)) / (ticks[-1] - skip)

    def pos(t):
        if not 0 <= t <= ticks[-1] or gap and gap[0] < t < gap[1]:
            raise ValueError((title, t))
        if gap and t >= gap[1]:
            return bottom - (t - skip) * scale - 26
        return bottom - t * scale

    for t in ticks:
        y = pos(t)
        body.extend([line(left, y, left + width, y, dash="4 4" if t else ""),
                     text(left - 10, y + 6, t, 16, MUTED, align="end")])
    if gap:
        cut = pos(gap[0]) - 13
        for offset in (-4, 4):
            body.append(line(left - 6, cut + offset + 3, left + 6, cut + offset - 3, MUTED, 3))
    for i, (name, values) in enumerate(rows):
        mid = left + step * (i + 0.5)
        body.append(text(mid, bottom + 29, name, 17, bold=True, align="middle"))
        for j, (v, (_, style)) in enumerate(zip(values, series, strict=True)):
            x = mid + bar_width * (j - len(series) / 2)
            y = pos(v)
            body.append(bar(x + 2, y, bar_width - 4, bottom - y, style))
            if gap and v >= gap[1]:
                for offset in (-4, 4):
                    body.append(line(x + 1, cut + offset + 3, x + bar_width - 1, cut + offset - 3, "white", 4))
            # Move the taller label clear of its neighbour in tight groups.
            label_y = y - 9
            if bar_width < 38:
                neighbours = [pos(values[k]) for k in (j - 1, j + 1) if 0 <= k < len(values)]
                for other in neighbours:
                    if y < other:
                        label_y = min(label_y, other - 30)
            body.append(text(x + bar_width / 2, label_y, fmt.format(v), label_size, LABEL[style[0]], True, "middle"))
    return svg(title, bottom + 51, body)


def scaling(title, counts, runs, maximum, unit="T"):
    """Direct labels keep close curves identifiable at their final points."""
    top, bottom, left, right = 75, 397, 79, 651
    body = []

    def pos(v):
        return bottom - v * (bottom - top) / maximum

    for t in range(0, maximum + 1, 2 if maximum > 4 else 1):
        body.extend([line(left, pos(t), right, pos(t), dash="4 4"),
                     text(left - 12, pos(t) + 6, f"{t}×", 16, MUTED, align="end")])
    xs = [left + i * (right - left) / (len(counts) - 1) for i in range(len(counts))]
    for x, t in zip(xs, counts):
        body.extend([line(x, top, x, bottom, dash="4 4"),
                     text(x, bottom + 31, f"{t}{unit}", 17, bold=True, align="middle")])
    order = sorted(runs, key=lambda row: row[1][0] / row[1][-1])
    last = bottom + 29
    for i, (label, times, (color, dashed)) in enumerate(order):
        speeds = [times[0] / t for t in times]
        ys = list(map(pos, speeds))
        for j in range(1, len(xs)):
            body.append(line(xs[j-1], ys[j-1], xs[j], ys[j], color, 3.5, "8 5" if dashed else ""))
        for x, y in zip(xs, ys):
            body.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="5" fill="{color}" stroke="white" stroke-width="1.5"/>')
        last = max(top + (len(order) - i - 1) * 31, min(last - 31, ys[-1]))
        body.extend([line(right + 7, ys[-1], right + 32, last, color, 1.6),
                     text(right + 41, last + 6, label, 16, LABEL[color], True),
                     text(935, last + 6, f"{speeds[-1]:.2f}×", 17, LABEL[color], True, "end")])
    return svg(title, bottom + 53, body)


def direct_baseline():
    data = read(RELEASE.parent / "direct-wasm64/baseline.json")
    versions = list(data["compiler_sha256"])
    samples = []
    for trial in data["trials"]:
        rows = trial["builds"]
        valid = all(row["other_cpus"] <= 2 for row in rows.values())
        if set(rows) != set(versions) or trial["accepted"] != valid:
            raise ValueError("Invalid Direct Wasm64 round")
        if valid:
            samples.append(rows)
    if len(versions) != 3 or len(samples) < 8:
        raise ValueError("Incomplete Direct Wasm64 baseline")
    body = [text(x, 81, label, 16, MUTED, True, align) for x, label, align in [
        (28, "Release", "start"), (206, "Build time in ms · median and range", "start"),
        (722, "Instructions", "end"), (921, "vs. upstream", "end")]]
    body.append(line(28, 94, 932, 94))
    longest = max(row[v]["ms"] for row in samples for v in versions)
    scale = 294 / longest
    for i, v in enumerate(versions):
        rows = [r[v] for r in samples]
        ms = [r["ms"] for r in rows]
        wall = median(ms)
        count = median(r["instructions"] for r in rows) / 1e9
        ratio = data["separate_upstream_seconds"] * 1000 / wall
        y = 130 + i * 58
        lo, hi = 206 + min(ms) * scale, 206 + max(ms) * scale
        body.extend([text(28, y + 6, v, 19, bold=True),
                     bar(206, y - 16, wall * scale, 32, (GREEN if i == 2 else BLUE, False)),
                     line(lo, y, hi, y, INK, 2), line(lo, y - 6, lo, y + 6, INK, 2),
                     line(hi, y - 6, hi, y + 6, INK, 2),
                     text(585, y + 6, f"{wall:.1f}", 19, bold=True, align="end"),
                     text(722, y + 6, f"{count:.3f} B", 18, align="end"),
                     text(921, y + 6, f"{ratio:.0f}×", 20, bold=True, align="end")])
    body.extend([line(28, 282, 932, 282),
                 text(28, 311, f"{len(samples)} matched rounds · at most two other logical CPUs busy per build", 17, MUTED),
                 text(28, 337, "Ratios use a separate upstream Goose and Clang build on the same sources (260.51 s).", 17, MUTED)])
    yield "direct_baseline", svg("Direct Wasm64 self-build at -O2 under low contention", 359, body)


def release_runners():
    """The runners of the current release run, checked, fastest first."""
    runners = []
    for path in sorted(CURRENT.glob("goosew-*.json")):
        data = read(path)
        ref = read(path.with_name(path.name.replace("goosew", "upstream")))
        if not ref["accepted"] or any(data[k] != ref[k] for k in ("cpu", "source", "host", "affinity", "other_cpus_limit")):
            raise ValueError(f"Mismatched upstream reference for {path.name}")
        if data["clang"] != ref["clang_sha256"] or not (
                data["direct_rebuilt"] == data["aot_rebuilt"] == ref["rebuilt_sha256"]):
            raise ValueError(f"Different Clang or rebuilt compiler output in {path.name}")
        builds = {}
        for trial in data["trials"]:
            for b in trial["builds"] if trial["accepted"] else []:
                builds.setdefault(str(b["kind"]), []).append(b["wall"])
        clang = [r["trials"][0] for r in data["clang_builds"] if r["accepted"]]
        if any(c["mode"] != "runtime" or c["wasm"] != ref["rebuilt_sha256"] for c in clang):
            raise ValueError(f"Invalid native rebuild in {path.name}")
        if {len(v) for v in builds.values()} != {12} or len(clang) != 3:
            raise ValueError(f"Incomplete self-build comparison in {path.name}")
        times = {kind: median(v) for kind, v in builds.items()}
        times.update(clang=median(c["wall"] for c in clang), upstream=ref["wall"])
        name = re.sub(r"\((R|TM)\)|PLATINUM|Platinum|INTEL|Intel|AMD|CPU|Processor|\d+-Core|@.*", "", data["cpu"])
        name = " ".join(name.split()).replace("XEON", "Xeon")
        runners.append((name, times, data))
    return sorted(runners, key=lambda r: r[1]["auto"])


def release_history():
    """Each measured release's build time as a share of the oldest one's, with one job and with four. Every
    runner builds with all of them, so the medians over the runners don't depend on which machines they were."""
    runners = release_runners()
    first = runners[0][2]["releases"]
    tags = [r["tag"] for r in first["earlier"]] + [first["goosew"]["tag"]]
    shares = {}
    for _, _, data in runners:
        walls = {}
        for row in data["earlier"]:
            walls.setdefault((row["tag"], row["jobs"]), []).append(row["wall"])
        if set(walls) != {(tag, jobs) for tag in tags for jobs in (1, 4)} or {len(v) for v in walls.values()} != {12}:
            raise ValueError("Incomplete comparison of releases")
        for (tag, jobs), values in walls.items():
            shares.setdefault((tag, jobs), []).append(median(values) / median(walls[tags[0], jobs]))
    return tags, {key: median(values) for key, values in shares.items()}


def thread_ceiling():
    """How much more work the runners finish when four separate one-job builds run at the same time."""
    gains = []
    for _, _, data in release_runners():
        fields = {row["field"].rstrip(":"): row["data"] for row in data["topology"]["lscpu"]}
        if (fields["Core(s) per socket"], fields["Thread(s) per core"], fields["Socket(s)"]) != ("2", "2", "1"):
            raise ValueError(f"The text says two cores with two threads each: {fields}")
        gains.append(4 * median(data["at_once"]["1"]) / median(data["at_once"]["4"]))
    return median(gains)


def release_hosts():
    """The fastest runner from each CPU maker."""
    runners = release_runners()
    makers = [next(r for r in runners if key in r[2]["cpu"].lower()) for key in ("xeon", "epyc")]
    return [(name, times) for name, times, _ in makers]


def self_build_release():
    """Compare four build paths on each guest using its own upstream reference."""
    hosts = [(name, [times[k] for k in ("auto", "aot", "clang", "upstream")]) for name, times in release_hosts()]

    rows = [("Direct Wasm", "goosew → Wasm64"), ("goosew + wtime-aot", "Linux x64"),
            ("goosew + Clang", "Linux x64"), ("Upstream Goose", "Clang · Linux x64")]
    left, step = 264, 73
    top, height = 115, 74
    bottom = top + height * len(rows)
    body = [text(932, 39, "82,100 lines of Goose  ·  27 files  ·  -O2", 18, MUTED, align="end"),
            text(28, 93, "Build path", 17, MUTED, True),
            line(28, 60, 932, 60)]
    for i, label in enumerate(["0.1 s", "1 s", "10 s", "100 s", "1,000 s"]):
        x = left + step * i
        body.extend([text(x, 93, label, 15, MUTED, align="middle"), line(x, top, x, bottom, dash="3 4")])
    for i, (name, output) in enumerate(rows):
        y = top + i * height
        body.extend([line(28, y, 932, y), text(28, y + 32, name, 19, bold=True),
                     text(28, y + 55, output, 16, MUTED)])
    for j, (host, times) in enumerate(hosts):
        column = 674 + 174 * j
        style = (JADE, j == 1)
        key = column - 82 + 15 * j
        body.extend([bar(key, 78, 22, 17, style), text(key + 30, 93, host, 17, INK, True)])
        for i, seconds in enumerate(times):
            if not 0.1 <= seconds <= 1000:
                raise ValueError("Build time outside the log axis")
            y = top + i * height
            elapsed = f"{seconds * 1000:.1f} ms" if seconds < 1 else f"{seconds:.2f} s"
            ratio = times[-1] / seconds
            speed = ("baseline" if i == 3 else f"{ratio:,.0f}×" if ratio >= 100 else f"{ratio:.1f}×")
            body.extend([bar(left, y + 15 + j * 22, step * (1 + log10(seconds)), 22, style),
                         text(column, y + 32, elapsed, 20, INK, True, "middle"),
                         text(column, y + 56, speed, 17, LABEL[JADE], True, "middle")])
    body.extend([line(28, bottom, 932, bottom),
                 text(28, bottom + 32, f"{GOOSEW} · wtime {WTIME} · GitHub Actions, 4 vCPUs · Log scale, shorter is faster", 17, MUTED)])
    yield "self_build_release", svg("Time to compile goosew", bottom + 52, body)


def direct_release():
    root = RELEASE.parent / "snapshot-97"
    series = [("Source build", (GREEN, False)), ("Linux download", (BLUE, True))]
    runs = [
        ("EPYC 7763", "archive-2", "s97"),
        ("Xeon 6973P-C", "archive-1", "s97"),
        ("Ryzen 7800X3D", "first", "base"),
        ("EPYC 9V74", "source-1", "base"),
        ("EPYC 9V45", "source-2", "base"),
    ]
    title = "v2026.6-8 · Direct Wasm64 builds vs. upstream Goose"
    top, step = 110, 53
    left, width, scale = 230, 565, 1250
    body = legend(series)
    bottom = top + step * len(runs)
    for i, (label, name, key) in enumerate(runs):
        data = read(root / f"{name}.json")
        ref = read(root.parent / "compiler-pages/ryzen-upstream.json" if name == "first"
                   else root / f"{name}-upstream.json")
        if not ref["accepted"] or any(data[k] != ref[k] for k in ("cpu", "source", "host", "affinity")):
            raise ValueError(f"Mismatched reference for {name}")
        samples = [r["builds"][key]["ms"] for r in data["trials"] if r["accepted"]]
        if len(samples) != data["rounds"]:
            raise ValueError(f"Incomplete comparison for {name}")
        ratio = ref["wall"] * 1000 / median(samples)
        y = top + step * i + step / 2
        w = width * ratio / scale
        style = series[key == "s97"][1]
        body.extend([text(left - 16, y + 6, label, 17, bold=True, align="end"),
                     bar(left, y - 16, w, 32, style),
                     text(922, y + 6, f"{ratio:,.0f}×", 19, LABEL[style[0]], True, "end")])
    x = left + width * 1000 / scale
    body.extend([line(x, top - 8, x, bottom + 2, INK, 2, "4 3"),
                 text(x, top - 16, "1,000×", 16, INK, True, "middle"),
                 text(28, bottom + 31, "Each row uses one upstream native build on the same host and the median of 12 or 30 direct builds.", 16, MUTED)])
    yield "direct_release", svg(title, bottom + 54, body)


def compiler_pages():
    root = RELEASE.parent / "compiler-pages"
    series = [("Snapshot 96", (BLUE, True)), ("512 KiB prefix", (GREEN, False))]
    rows = []
    for label, runner in [
        ("Ryzen · 12", "ryzen"), ("Ryzen · 30", "ryzen-confirm"),
        ("EPYC 9V74 · 1", "epyc-1"), ("EPYC 9V74 · 2", "epyc-2"),
        ("EPYC 9V45", "matched"), ("Xeon 6973P-C", "matched-2"),
    ]:
        data = read(root / f"{runner}.json")
        if data["compiler_sha256"]["production"] != read(root / "bootstrap.json")["executable_sha256"]:
            raise ValueError("Unexpected compiler for page policy comparison")
        samples = []
        for trial in data["trials"]:
            builds = trial["builds"]
            valid = all(row["other_cpus"] <= data["other_cpus_limit"] for row in builds.values())
            if valid != trial["accepted"]:
                raise ValueError("Invalid load check")
            if valid:
                samples.append(builds)
        if len(samples) != data["rounds"]:
            raise ValueError("Incomplete page policy comparison")
        rows.append((label, [median(r[k]["ms"] for r in samples) for k in ("stable", "production")]))
    yield "compiler_pages", grouped("Direct Wasm64 self-build on Linux (ms)", rows, series,
                                    range(0, 701, 100), "{:.1f}")


def atomic_training():
    root = RELEASE.parent / "atomic-training"
    reference = read(root / "local-instructions.json")
    variants = ["before", "atomic"]
    rows = []
    for name, runner, jobs, count in [
        ("Ryzen", "ryzen", "auto", 12),
        ("EPYC", "runner-1", "auto", 30), ("Xeon", "runner-2", "auto", 30),
        ("EPYC", "runner-1", "1", 30), ("Xeon", "runner-2", "1", 30),
    ]:
        label = "auto" if jobs == "auto" else "1 job"
        data = read(root / f"{runner}-{jobs}.json")
        limit = min(2, len(data["affinity"]) / 8)
        if (data["other_cpus_limit"] != limit or data["flags"] != [*reference["flags"][:-1], jobs]
                or any(data[k] != reference[k] for k in ("source", "compiler_sha256", "wasm_sha256"))):
            raise ValueError("Mismatched profile comparison")
        samples = []
        for trial in data["trials"]:
            builds = trial["builds"]
            valid = all(row["other_cpus"] <= limit for row in builds.values())
            order = variants if len(samples) % 2 == 0 else variants[::-1]
            if list(builds) != order or trial["accepted"] != valid:
                raise ValueError("Invalid training profile pair")
            if valid:
                samples.append(builds)
        if len(samples) != count or data["pairs"] != count:
            raise ValueError("Incomplete training profile comparison")
        rows.append((f"{name} · {label}", [median(p[v]["ms"] for p in samples) for v in variants]))
    series = [("Release profile", (BLUE, False)), ("Atomic training", (GREEN, False))]
    step = 50 * ceil(max(max(values) for _, values in rows) / 250)
    yield "atomic_training", grouped("Direct Wasm64 self-build by training profile (ms)", rows, series,
                                     range(0, 6 * step, step), "{:.1f}")


def release_scaling():
    """How one large compile speeds up with its number of jobs."""
    styles = [(JADE, False), (BLUE, True)]
    runs = [(name, [times[str(n)] for n in (1, 2, 3, 4)], style)
            for (name, times), style in zip(release_hosts(), styles, strict=True)]
    yield "self_build_scaling", scaling(
        f"Compiling goosew · speedup by --jobs · {GOOSEW}", (1, 2, 3, 4), runs, 4, "")


def release_comparison():
    """The same build by earlier releases on the same runners."""
    tags, shares = release_history()
    series = [("--jobs 1", (BLUE, True)), ("--jobs 4", (JADE, False))]
    rows = [(tag, [shares[tag, jobs] * 100 for jobs in (1, 4)]) for tag in tags]
    yield "self_build_releases", grouped(
        f"Time to compile goosew by release ({tags[0]} = 100)", rows, series,
        ticks_for(max(max(values) for _, values in rows)), "{:.0f}")


def release_examples():
    """Fresh builds of small programs, the median over the runners of each program's median."""
    runners = release_runners()
    names = list(runners[0][2]["examples"])

    def ms(name, path):
        return median(median(data["examples"][name][path]) for _, _, data in runners)

    rows = [(label, median(ms(name, path) for name in names), style) for label, path, style in [
            ("Direct Wasm", "wasm", (GREEN, False)),
            ("wtime-aot x64", "aot", (JADE, True)),
            ("goosew + Clang", "clang", (LIME, False)),
            ("Upstream + Clang", "upstream", (MANGO, True)),
        ]]
    yield "build_comparison", horizontal(f"Median build time across eight programs · {GOOSEW}",
                                         rows, ticks_for(max(r[1] for r in rows)), "{:.1f} ms")
    columns = [(name, [ms(name, path) for path in ("wasm", "aot")]) for name in names]
    yield "everyday_dev_loop", grouped(
        f"Build time at -O2 (ms) · {GOOSEW}", columns,
        [("Direct Wasm", (GREEN, False)), ("wtime-aot x64", (JADE, True))], ticks_for(max(max(v) for _, v in columns)), "{:.1f}")


def build_speed():
    builds = read(RELEASE / "front.json")
    clang = read(RELEASE / "selfbuild.json")
    if clang["source"] != builds["source"]:
        raise ValueError("Different self-build inputs")
    first = read(RELEASE / "front-first.json")
    for key in ("tools", "source", "library", "rebuild"):
        if first[key] != builds[key]:
            raise ValueError(f"Different release builds for {key}")
    trials = first["trials"] + builds["trials"]
    rows = []
    for label, key, style in [("Direct Wasm64", "direct", (GREEN, False)),
                              ("Native via wtime-aot", "aot", (GREEN, True)),
                              ("goosew + Clang", "clang", (JADE, False))]:
        if key == "clang":
            samples = [t["wall"] for t in clang["trials"]
                       if t["mode"] == "runtime" and t["optimization"] == "-O2"]
        else:
            samples = [r["ms"] / 1000 for r in trials if r["mode"] == key and r["variant"] == "after"]
        if len(samples) != (3 if key == "clang" else 16):
            raise ValueError(f"Incomplete self-build for {key}")
        rows.append((label, median(samples), style))
    # The upstream reference ran with much less background work.
    yield "selfhost_speed", horizontal(
        "Snapshot 97 · Building goosew under heavy load (s)",
        rows, range(0, 17, 2), "{:.3f} s")

    checks = read(RELEASE / "checks.json")
    rows = []
    for key, label in [("warnings", "2,000 warnings"), ("match", "1,024 match arms"),
                       ("fields", "256 fields"), ("imports", "769 files")]:
        case = checks[key]
        rows.append((label, [median(t["instructions"] for t in case[k]) / 1e6
                             for k in ("before", "after")]))
    yield "release_checks", grouped(
        "Checking large inputs · millions of user-mode instructions",
        rows, [("Snapshot 96", (JADE, True)), ("Snapshot 97", (GREEN, False))],
        range(0, 121, 20), "{:.2f}")

    portable = read(RELEASE / "portable.json")
    if portable["source"] != builds["source"] or portable["tools"]["native"] != builds["tools"]["after"]:
        raise ValueError("Mismatched portable benchmark")
    hashes = {r["sha256"] for r in trials if r["mode"] == "direct" and r["variant"] == "after"}
    rows = []
    for key, label, style in [
        ("native 1", "Native · 1 job", (GREEN, False)),
        ("native 4", "Native · 4 jobs", (GREEN, False)),
        ("native auto", "Native · auto", (GREEN, False)),
        ("FastCompile", "FastCompile", (BLUE, True)),
        ("wtime-aot", "wtime-aot", (BLUE, True)),
        ("cached", "wtime-aot · cached", (BLUE, True)),
        ("Node", "Node / V8", (VIOLET, False)),
    ]:
        samples = [t for t in portable["trials"] if t["mode"] == key and t["round"] > 0]
        if len(samples) != 6 or len(hashes) != 1 or any(t["sha256"] not in hashes for t in samples):
            raise ValueError(f"Incomplete or inconsistent {key} builds")
        rows.append((label, median(t["ms"] for t in samples) / 1000, style))
    limit = ceil(max(value for _, value, _ in rows) * 2)
    yield "portable_release", horizontal(
        "Snapshot 97 · Native and portable builds under load (s)",
        rows, [i / 2 for i in range(limit + 1)], "{:.3f} s")

    folder = REBUILD.parent / "aot-jobs"
    stock, fork, worker = (("Standard", "stock", (BLUE, False)), ("Linux fork", "fork", (JADE, False)),
                           ("Goose worker", "new", (GREEN, True)))
    for name, title, groups, modes, ticks in [
        ("aot_overlap", "Linux x64 self-build at matched load (seconds)",
         read(COLD / "native.json")["pairs"], [stock, worker], [0, 0.5, 1, 1.5]),
        ("aot_contention", "Linux x64 self-build under heavy CPU load (seconds)",
         read(folder / "rounds.json")["rounds"], [stock, fork, worker], range(10)),
    ]:
        times = [[trial["wall"] for group in groups for trial in group if trial["mode"] == key]
                 for _, key, _ in modes]
        yield name, horizontal(
            title, [(label, median(t), style) for (label, _, style), t in zip(modes, times, strict=True)],
            ticks, "{:.3f} s", ranges=[(min(t), max(t)) for t in times])


def self_builds():
    controls = read(CHECKS / "controls.json")["runs"]
    modes = [
        ("Native · 1 job", "native-1", (GREEN, False)),
        ("Native · auto", "native-auto", (GREEN, True)),
        ("V8 · cold", "v8-3", (MANGO, False)),
        ("wtime-aot · cold", "regular-3", (BLUE, False)),
        ("FastCompile · auto", "quick-auto", (JADE, True)),
        ("wtime-aot · cached", "prepared-auto", (BLUE, True)),
    ]
    samples = [[r["wall"] for r in controls if r["mode"] == key] for _, key, _ in modes]
    half_seconds = ceil(2 * max(max(sample) for sample in samples))
    yield "self_compile", horizontal(
        "Full Wasm64 rebuild · seconds",
        [(label, median(times), style) for (label, _, style), times in zip(modes, samples, strict=True)],
        [tick / 2 for tick in range(half_seconds + 1)], "{:.3f} s",
        ranges=[(min(times), max(times)) for times in samples])

    # Higher-concurrency PR #21 matched PGO scaling (origin/main e6ace93 vs v2026.6-4)
    nat = read(CONC / "native.json")
    aot = read(CONC / "aot.json")
    port = read(CONC / "portable.json")
    conc_rows = [
        ("Wasm64 · auto", [nat["wasm_direct"]["auto"]["before"]["median_wall_ms"],
                           nat["wasm_direct"]["auto"]["after"]["median_wall_ms"]]),
        ("C codegen · j=4", [nat["target_c"]["4"]["before"]["median_wall_ms"],
                             nat["target_c"]["4"]["after"]["median_wall_ms"]]),
        ("C codegen · auto", [nat["target_c"]["auto"]["before"]["median_wall_ms"],
                              nat["target_c"]["auto"]["after"]["median_wall_ms"]]),
        ("aot-x64 · auto", [aot["aot_x64"]["auto"]["before"]["median_wall_ms"],
                            aot["aot_x64"]["auto"]["after"]["median_wall_ms"]]),
        ("Portable · auto", [port["wtime_aot_cached_slim"]["auto"]["before"]["median_wall_ms"],
                             port["wtime_aot_cached_slim"]["auto"]["after"]["median_wall_ms"]]),
    ]
    yield "concurrency_scaling", grouped(
        "Higher-concurrency self-build scaling (ms, matched PGO)",
        conc_rows,
        [("Before (e6ace93)", (BLUE, False)), ("v2026.6-4", (GREEN, True))],
        range(0, 901, 150), "{:.0f}")

    # Keep worker results with their own same-run serial control.
    data = read(REBUILD / "workers.json")
    rounds = data["rounds"]
    variants = [
        ("Standard · serial", "stock"), ("Copy · 4 workers", "copy4"),
        ("Map · 4 workers", "map4"), ("Map · 8 workers", "map8"),
        ("Parallel checks · 4", "waves4"), ("Parallel checks · 8", "waves8"),
        ("Lighter AOT · 8", "lean8"),
    ]
    rows = []
    for label, key in variants:
        # Keep phases from the same trials so the stack adds up to the median wall time.
        ordered = sorted((r[key] for r in rounds), key=lambda r: r["wall"])
        middle = ordered[(len(ordered) - 1) // 2:len(ordered) // 2 + 1]
        phases = [median(r[f] for r in middle) for f in ("engine", "lifetime", "backend")]
        phases.append(median(r["wall"] for r in middle) - sum(phases))
        rows.append((label, phases, None))
    yield "compiler_workers", horizontal(
        "Cold rebuilds with private Wasm workers", rows, [0, .5, 1, 1.5, 2], "{:.3f} s",
        [("Engine", (BLUE, False)), ("Lifetime checks", (GREEN, False)),
         ("Wasm emission", (LIME, True)), ("Other", (MANGO, False))])
    yield "worker_memory", horizontal(
        "Peak memory during one compiler rebuild",
        [(label, data["memory"][k]["peak_pss_kib"] / 1024,
          (MANGO, True) if k == "copy4" else (BLUE if k == "stock" else GREEN, False))
         for label, k in variants if k in data["memory"]], range(0, 2001, 400), "{:,.0f} MiB")


def cold_builds():
    startup = read(CHECKS / "startup.json")
    builds = read(CHECKS / "controls.json")
    hosts = {"regular-3": "stock", "quick-3": "quick"}
    if any(r["sha256"] != builds["sha256"][r["host"]] for r in startup):
        raise ValueError("Startup and rebuild host binaries differ")

    def counts(rows, field, keys):
        return [median(r["instructions"] for r in rows if r[field] == key) / 1e9 for key in keys]

    yield "aot_instructions", grouped(
        "Cold wtime-aot · billions of instructions",
        [("Startup with --help", counts(startup, "host", hosts.values())),
         ("Full compiler rebuild", counts(builds["runs"], "mode", hosts))],
        [("Regular", (BLUE, False)), ("FastCompile", (GREEN, True))],
        range(0, 26, 5), "{:.2f}")

    # Keep translation and total time from the same two middle trials.
    rows = []
    for mode, name in [("regular-3", "Regular · 3 jobs"), ("quick-2", "FastCompile · 2 jobs"),
                       ("quick-3", "FastCompile · 3 jobs"), ("quick-auto", "FastCompile · auto")]:
        runs = sorted((r for r in builds["runs"] if r["mode"] == mode), key=lambda r: r["wall"])
        if sorted(r["round"] for r in runs) != list(range(1, 9)):
            raise ValueError(f"Incomplete or duplicate {mode} trials")
        expected_jobs = 0 if mode.endswith("-auto") else (3 if mode.endswith("-3") else 2)
        if any(r["jobs"] != expected_jobs or
               (r["finalized"] == 0 if mode.endswith(("-3", "-auto")) else r["finalized"] != 0) for r in runs):
            raise ValueError(f"Unexpected worker selection for {mode}")
        engine = median(r["compile_ns"] for r in runs[3:5]) / 1e9
        rows.append((name, (engine, median(r["wall"] for r in runs) - engine), None))
    quarter_seconds = ceil(4 * max(sum(values) for _, values, _ in rows))
    yield "aot_time", horizontal(
        "Cold Wasm64 rebuild · seconds", rows,
        [tick / 4 for tick in range(quarter_seconds + 1)], "{:.3f} s",
        [("Engine translation", (BLUE, False)), ("Guest and other costs", (GREEN, True))])


def examples():
    builds = read(RELEASE / "interleaved.json")["examples"]
    caches = read(RELEASE / "cache.json")["examples"]

    def ms(case, key, phase="runtime"):
        samples = case[key] if key in ("wasm", "aot") else case[key][phase]
        return median(samples) / 1000

    def overall(key, phase="runtime", cases=builds):
        return median(ms(case, key, phase) for case in cases.values())

    def rows(*keys):
        return [(name, [ms(case, key) for key in keys]) for name, case in builds.items()]

    keys = ["before", "after", "upstream"]
    series = [("Snapshot 96", (JADE, True)), ("Snapshot 97", (LIME, False)),
              ("Upstream Goose", (MANGO, True))]
    yield "clang_cache", grouped(
        "Clang build time by cache state at -O2 (ms)",
        [(label, [overall(k, phase, caches) for k in keys]) for label, phase in [
            ("Empty cache", "cold"), ("Runtime only", "runtime"), ("Unchanged rebuild", "repeat")]],
        series, range(0, 1001, 200), "{:.1f}")
    yield "clang_default", grouped(
        "Clang build time at -O2 · runtime cached (ms)", rows(*keys),
        series, range(0, 401, 80), "{:.0f}")

    # Keep the one-CPU control in the dated report.
    series = [("goosew before", (JADE, True)), ("goosew after", (LIME, False)),
              ("Upstream Goose", (MANGO, True))]
    control = read(NATIVE / "results.json")["examples"]

    def cpu_ms(case, key):
        return median(sum(stage["cpu_us"] for stage in sample) for sample in case["builds"][key]) / 1000

    yield "clang_builds", grouped(
        "CPU time for native builds through Clang at -O2 (ms)",
        [(name, [cpu_ms(case, key) for key in keys]) for name, case in control.items()],
        series, range(0, 501, 100), "{:.0f}")

    runtime = read(REBUILD / "examples.json")["suite2_runtime"]

    def runtime_ms(cases, keys):
        return [(name, [case[k]["median_wall_s"] * 1000 for k in keys]) for name, case in cases.items()]

    clang = [("goosew + Clang", (LIME, False)), ("Upstream + Clang", (MANGO, True))]
    series = [("wtime-aot x64", (JADE, True)), *clang, ("Wasmtime", (BLUE, False))]
    keys = ["goosew_wtime_aot_x64", "goosew_native_o2", "upstream_v2026_6_native_o2", "goosew_wasmtime_cwasm"]
    small = {k: v for k, v in runtime.items() if k != "mandelbrot"}
    yield "program_runtime", grouped(
        "Program runtime at -O2 (ms)", runtime_ms(small, keys), series,
        [0, 2, 4, 6, 8, 34, 36, 38, 40, 42, 44, 46, 48], "{:.1f}", gap=(8, 34))
    yield "mandelbrot", horizontal(
        "Mandelbrot · 2048 × 2048 on one CPU",
        [(label, runtime["mandelbrot"][key]["median_wall_s"], style)
         for key, (label, style) in zip(keys, series, strict=True)], [0, .5, 1, 1.5, 2, 2.5], "{:.3f} s")


def hosted():
    runs = read(PORTABLE / "hosted.json")["rounds"]
    batches = {n: v for name in ("batch-release", "batch-debug")
               for n, v in read(PORTABLE / f"{name}.json")["wall_ns"].items()}
    yield "hosted_builds", grouped(
        "Time inside the portable compiler (ms)",
        [(ex, [median(row[h][ex] for row in runs) / 1e6 for h in ("v8", "wtime", "aot")])
         for ex in ("maze", "sorting")],
        [("V8", (BLUE, False)), ("wtime", (MANGO, True)), ("wtime-aot", (GREEN, False))],
        range(0, 1001, 200), "{:.1f}")
    yield "node_batches", grouped(
        "Total build time on Node (s)",
        [(n + " builds", [median(v[k]) / 1e9 for k in ("single", "batch")]) for n, v in batches.items()],
        [("Separate launches", (MANGO, True)), ("One batch", (GREEN, False))],
        range(0, 21, 5), "{:.2f}")


def large():
    d = read(DEC8 / "compile-speed-campaign/results.json")
    edits, cold = d["suite1_watch_daemon"], d["suite2_cold_lifetimes"]
    split, aot = d["suite3_native_split_c"], d["suite3_aot"]["selfhost"]
    names = [("selfhost", "selfhost_head"), ("squid-lang", "squid_hotsplice")]
    yield "warm_edits", grouped(
        "Rebuilding Wasm64 after one edit (ms)",
        [(label + " · " + edit, [edits[f"{key}_{tool}_after"][edit]["median_wall_ms"] for tool in ("watch", "daemon")])
         for label, key in names for edit in ("scalar", "structural")],
        [("Watch", (GREEN, False)), ("Daemon", (BLUE, True))], range(0, 13, 2), "{:.2f}")
    yield "large_builds", grouped(
        "Full builds with native goosew (s)",
        [(label, [cold[f"{key}_{target}_j8"]["after_unprof"]["median_wall_ms"] / 1000
                  for target in ("w64_O0", "c_O0", "c_O2")])
         for label, key in (names[0], ("squid-lang", "squid"))],
        [("Wasm64 · -O0", (GREEN, False)), ("C source · -O0", (VIOLET, False)),
         ("C source · -O2", (VIOLET, True))], [0, .5, 1, 1.5, 2, 2.5], "{:.2f}")
    rows = []
    for project, key in (("selfhost", "selfhost"), ("squid-lang", "squid")):
        for label, phase in (("cold", "cold"), ("edit", "warm_1fn_edit"), ("no edit", "warm_zero_edit")):
            case = split[f"split_{key}_O2"][phase]
            emit = case["emit_ms"] / 1000
            rows.append((f"{project} · {label}", [emit, case["e2e_ms"] / 1000 - emit], None))
    yield "split_builds", horizontal(
        "Building executables with split C at -O2", rows, range(0, 25, 4), "{:.2f} s",
        [("C emission", (GREEN, False)), ("Compilation, linking and other work", (MANGO, True))])
    yield "aot_builds", grouped(
        "Building the compiler as a standalone x64 executable (ms)",
        [("selfhost · -" + level, [aot["selfhost_aot_x64_" + level][field]
                                  for field in ("cold_median_ms", "warm_cache_median_ms")])
         for level in ("O0", "O2")],
        [("Cold", (MANGO, True)), ("Cached", (GREEN, False))],
        [0, 100, 600, 700, 800, 900, 1000, 1100, 1200], "{:,.1f}", gap=(100, 600))


def threading():
    suites = read(DEC8 / "wasm-threads/results.json")["suites"]
    compilers = read(DEC8 / "selfhost-threads/results.json")["multithreaded_8x_self_compile"]
    hosts = [
        ("wtime-aot · 32", "wtime_aot_wasm32", (JADE, False)),
        ("wtime-aot · 64", "wtime_aot_wasm64", (JADE, True)),
        ("Wasmtime · 32", "wasmtime_wasm32", (BLUE, False)),
        ("Wasmtime · 64", "wasmtime_wasm64", (BLUE, True)),
        ("Node · 32", "node_noliftoff_wasm32", (PINK, False)),
        ("Web worker · 32", "web_worker_noliftoff_wasm32", (VIOLET, False)),
        ("goosew + Clang", "goosew_native_clang_O2", (LIME, False)),
        ("Upstream v2026.5", "upstream_goose_v2026_5", (MANGO, True)),
    ]

    def runtime(suite, key, t):
        return suites[suite]["runners"][key]["by_threads"][str(t)]["median_ms"]

    threads = (1, 2, 4, 8, 16)
    tiles = [(name, [runtime("mandelbrot_tiles", key, n) for n in threads], style)
             for name, key, style in hosts]
    yield "thread_wall", horizontal(
        "Mandelbrot · 1536 × 1536 on eight threads",
        sorted(((name, times[3], style) for name, times, style in tiles), key=lambda r: r[1]),
        range(0, 241, 40), "{:.1f} ms")
    yield "thread_scaling", scaling("Mandelbrot speedup by thread count", threads, tiles, 12)
    yield "interpreter_threads", grouped(
        "wtime interpreter · 256 × 256 Mandelbrot (ms)",
        [(f"{n}T", [runtime("mandelbrot_wtime", "wtime_wasm" + bits, n) for bits in ("32", "64")])
         for n in threads], [("Wasm32", (GREEN, False)), ("Wasm64", (BLUE, True))],
        range(0, 501, 100), "{:.1f}")

    names = [hosts[i] for i in (0, 1, 2, 6, 7)]
    keys = ("wtime_aot_w32", "wtime_aot_w64", "wasmtime_w32", "goosew_native_c", "upstream_v2026.5")
    builds = [(name, [compilers[key]["threads"][str(n)]["wall_ms_median"] / 1000 for n in threads[:-1]], style)
              for (name, _, style), key in zip(names, keys, strict=True)]
    yield "compiler_throughput", horizontal(
        "Eight compiler builds on eight threads",
        [(name, times[-1], style) for name, times, style in builds], [0, .5, 1, 1.5, 2, 2.5, 3], "{:.2f} s")
    yield "compiler_scaling", scaling("Speedup for eight independent builds", threads[:-1], builds, 6)

    queues = read(DEC8 / "wasm-threads/js_sab_followup.json")["queue_pipeline_10k"]["runners"]
    short_names = {
        "wtime_aot_wasm32": "AOT 32", "wtime_aot_wasm64": "AOT 64",
        "wasmtime_wasm32": "Wasmtime 32", "wasmtime_wasm64": "Wasmtime 64",
        "goosew_native_clang_O2": "goosew C", "upstream_goose_v2026_5": "Upstream",
    }
    yield "worker_costs", grouped(
        "Typed queues on native and Wasm hosts (ms)",
        [(name, [runtime("queue_pipeline", key, n) for n in threads[:-1]]) for key, name in short_names.items()],
        [("1 thread", (MANGO, False)), ("2 threads", (BLUE, True)),
         ("4 threads", (GREEN, False)), ("8 threads", (VIOLET, True))], range(0, 36, 5), "{:.1f}")
    yield "js_queues", grouped(
        "Shared queues on JavaScript hosts (ms)",
        [(f"{n}T", [queues[key]["by_threads"][str(n)]["median_ms"]
                    for key in ("node_sab_default", "web_sab_default")]) for n in threads[:-1]],
        [("Node · 32", (PINK, False)), ("Web worker · 32", (VIOLET, True))], range(0, 121, 20), "{:.1f}")
    yield "memory_isolation", grouped(
        "Private memory on eight workers (ms)",
        [(short_names.get(key, label).replace(" · 32", "").replace(" 32", ""),
          [runtime(f"memory_isolation_{size}m", key, 8) for size in (16, 256)])
         for label, key, _ in hosts if not key.endswith("64")],
        [("32 MiB live", (GREEN, False)), ("512 MiB live", (BLUE, True))],
        [0, 10, 20, 30, 40, 70, 80, 90, 100, 110, 120, 130], "{:.1f}", gap=(40, 70))


def ms_range(values):
    return f"{min(values) * 1e3:,.0f} to {max(values) * 1e3:,.0f} ms"


def ratio_range(runners, kind):
    values = [times["upstream"] / times[kind] for _, times, _ in runners]
    low, high = f"{min(values):,.0f}", f"{max(values):,.0f}"
    return f"{low} to {high} times" if low != high else f"{low} times"


def release_text():
    """The Benchmarks section of README.md, from the same samples as its graphs."""
    runners = release_runners()
    hosts = release_hosts()
    results = CURRENT.relative_to(BENCH.parent).as_posix()

    def every(kind):
        return [times[kind] for _, times, _ in runners]

    def pair(kind, digits=0, scale=1e3, unit="ms"):
        return " and ".join(f"{times[kind] * scale:,.{digits}f}" for _, times in hosts) + f" {unit}"

    sizes = {str(b["kind"]): b["size"] for b in runners[0][2]["trials"][0]["builds"]}
    speedups = [times["1"] / times["4"] for _, times, _ in runners]
    speedup = " to ".join(dict.fromkeys(f"{x:.1f}" for x in (min(speedups), max(speedups))))
    names = " and ".join(name for name, _ in hosts)
    small = runners[0][2]["examples"]
    tags, shares = release_history()

    def change(jobs):
        percent = round((shares[tags[-1], jobs] - 1) * 100)
        return f"{abs(percent)}% {'more' if percent > 0 else 'less'} time" if percent else "the same time"

    def shown(jobs):
        return ", ".join(f"{shares[tag, jobs] * 100:.0f}" for tag in tags)

    def small_ms(path):
        return median(median(median(data["examples"][n][path]) for _, _, data in runners) for n in small)

    return f"""**Our benchmark is the compiler itself.** `goosew` is written in Goose, and this version of it spans [82,100 lines across 27 files]({results}/README.md). We built the same source four ways at `-O2` on six GitHub Actions Linux runners with four vCPUs each, with the published builds of [`goosew {GOOSEW}`](https://github.com/mewhhaha/goose-to-wasm/releases/tag/{GOOSEW}) and [`wtime-aot {WTIME}`](https://github.com/mewhhaha/wtime/releases/tag/{WTIME}).

![Time to compile goosew on {names}. Direct Wasm took {pair("auto")}, wtime-aot {pair("aot")}, goosew with Clang {pair("clang", 1, 1, "s")} and upstream Goose {pair("upstream", 0, 1, "s")}.](bench/charts/self_build_release.svg)

- **Direct Wasm** made a portable Wasm64 module ({sizes["auto"] / 1e6:.2f} MB) in {ms_range(every("auto"))}. That is **{ratio_range(runners, "auto")} faster** than upstream Goose built a native executable on the same machine. How many times depends mostly on the runner's processor.
- **Native x64 through `wtime-aot`** ({sizes["aot"] / 1e6:.2f} MB) took {ms_range(every("aot"))}, **{ratio_range(runners, "aot")} faster** than upstream.
- **Native x64 through Clang** took {min(every("clang")):.0f} to {max(every("clang")):.0f} s, {ratio_range(runners, "clang")} faster than upstream.

Each compiler that we built this way made the same Wasm module from the same source. [Measurements of all six runners]({results}/README.md)

### Compared with earlier releases

GitHub gives each run other machines, so times from different runs can't be compared. Each runner therefore builds the same source with earlier releases too. Compared with `{tags[0]}`, `{tags[-1]}` takes {change(4)} with four jobs and {change(1)} with one, the median of the six runners.

![Time to compile goosew by release, {tags[0]} as 100. {", ".join(tags[:-1])} and {tags[-1]} took {shown(1)} with one job and {shown(4)} with four.](bench/charts/self_build_releases.svg)

### More threads

This large program compiles {speedup} times as fast with `--jobs 4` as with `--jobs 1`. The runners' four vCPUs are two processor cores with two threads each. Four separate builds at the same time get only {thread_ceiling():.1f} times as much done there as one build alone, so that is about the most that `--jobs 4` can reach. The default, `--jobs auto`, uses all vCPUs.

![Speedup of compiling goosew with one to four jobs on {names}. With four jobs {" and ".join(f"{times['1'] / times['4']:.2f}" for _, times in hosts)} times as fast as with one.](bench/charts/self_build_scaling.svg)

### Small programs

Across eight examples at `-O2`, the median Wasm module took **{small_ms("wasm"):.1f} ms** and the median Linux x64 executable through `wtime-aot` **{small_ms("aot"):.1f} ms**, each in a new process. Clang took {small_ms("clang"):.0f} ms for the C of `goosew`, and {small_ms("upstream"):.0f} ms for that of upstream Goose, which keeps its compiled runtime for the next build.

![Median build time of eight programs. Direct Wasm {small_ms("wasm"):.1f} ms, wtime-aot {small_ms("aot"):.1f} ms, goosew with Clang {small_ms("clang"):.0f} ms and upstream Goose with Clang {small_ms("upstream"):.0f} ms.](bench/charts/build_comparison.svg)

![Build times of the eight examples as Wasm modules and as Linux x64 executables](bench/charts/everyday_dev_loop.svg)"""


def release_results():
    """The README.md beside the samples."""
    runners = release_runners()
    first = runners[0][2]
    run = read(CURRENT / "run.json")
    paths = [("Direct Wasm64, `--jobs auto`", "auto")]
    paths += [(f"Direct Wasm64, `--jobs {n}`", str(n)) for n in (1, 2, 3, 4)]
    paths += [("`goosew` + `wtime-aot`", "aot"), ("`goosew` + Clang", "clang"), ("Upstream Goose + Clang", "upstream")]

    def cell(times, kind):
        wall = times[kind]
        shown = f"{wall:,.1f} s" if kind in ("clang", "upstream") else f"{wall * 1e3:,.0f} ms"
        return shown if kind == "upstream" else f"{shown} ({times['upstream'] / wall:,.0f}×)"

    rows = "\n".join(f"| {label} | " + " | ".join(cell(times, kind) for _, times, _ in runners) + " |" for label, kind in paths)
    small = "\n".join(
        f"| {name} | " + " | ".join(f"{median(median(data['examples'][name][p]) for _, _, data in runners):.1f}"
                                    for p in ("wasm", "aot", "clang", "upstream"))
        + f" | {first['examples'][name]['bytes']:,} |" for name in first["examples"])
    releases = first["releases"]
    measured = [releases["goosew"], releases["wtime_aot"], *releases["earlier"]]
    released = "\n".join(f"- `{r['archive']}`, SHA-256 `{r['sha256']}`" for r in measured)
    history = "\n".join(
        f"| `{tag}`, `--jobs {jobs}` | " + " | ".join(
            f"{median(row['wall'] for row in data['earlier'] if (row['tag'], row['jobs']) == (tag, jobs)) * 1e3:,.0f}"
            for _, _, data in runners) + " |"
        for tag in release_history()[0] for jobs in (1, 4))
    at_once = "\n".join(f"| {n} | " + " | ".join(f"{median(data['at_once'][str(n)]) * 1e3:,.0f}" for _, _, data in runners) + " |"
                        for n in (1, 2, 3, 4))
    return f"""# Building goosew with `goosew {GOOSEW}` and `wtime-aot {WTIME}`

`python3 bench/readme_charts.py` writes this page and the graphs from the samples beside it. They come from [this run]({run["url"]}) of the workflow [Benchmark a release](../../../../.github/workflows/benchmarks.yml) on six GitHub Actions runners with four vCPUs each. [How to measure a release](../../../README.md#the-graphs-in-the-readme)

## Building the compiler

The source is [goosew at `{first["source"][:7]}`](https://github.com/mewhhaha/goose-to-wasm/tree/{first["source"]}/selfhost), 82,100 lines in 27 files. It stays the same from release to release. Times are medians: 12 builds for Direct Wasm and `wtime-aot`, three for Clang and one for upstream Goose v2026.6. The number in brackets is how many times faster than upstream that is on the same runner.

| | {" | ".join(name for name, _, _ in runners)} |
| --- |{" ---: |" * len(runners)}
{rows}

Every build started a new process without the daemon. The other processes on the machine could use at most {first["other_cpus_limit"]} CPUs meanwhile, or the build was repeated. Direct Wasm and `wtime-aot` gave the same bytes in every round, and each compiler built here made the same Wasm module from the source again.

## Earlier releases on the same runners

Milliseconds for the Direct Wasm64 build, medians of 12 builds in turns.

| | {" | ".join(name for name, _, _ in runners)} |
| --- |{" ---: |" * len(runners)}
{history}

## Separate builds at the same time

Milliseconds until the last of several one-job builds is done, medians of six. With a full processor core for each, all rows would be the same.

| Builds | {" | ".join(name for name, _, _ in runners)} |
| --- |{" ---: |" * len(runners)}
{at_once}

## Small programs

Milliseconds at `-O2`, the median over the six runners. Only upstream Goose keeps its compiled runtime between builds.

| | Direct Wasm | `wtime-aot` | `goosew` + Clang | Upstream + Clang | Bytes of Wasm |
| --- | ---: | ---: | ---: | ---: | ---: |
{small}

## What was measured

{released}
"""


def pages():
    readme = BENCH.parent / "README.md"
    page = readme.read_text()
    start, end = "<!-- Written by bench/readme_charts.py -->\n", "\n<!-- End of the written part -->"
    before, rest = page.split(start)
    yield readme, before + start + release_text() + end + rest.split(end)[1]
    yield CURRENT / "README.md", release_results()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if a chart or text is missing or stale")
    args = parser.parse_args()
    files = [(BENCH / "charts" / (name + ".svg"), svg)
             for suite in (self_build_release, release_comparison, release_scaling, release_examples, direct_baseline, atomic_training, direct_release, compiler_pages, build_speed, self_builds, cold_builds, examples, hosted, large, threading)
             for name, svg in suite()]
    for path, content in [*files, *pages()]:
        if args.check:
            if not path.exists() or path.read_bytes() != content.encode():
                raise SystemExit(f"Regenerate {path} with python3 bench/readme_charts.py")
        else:
            path.write_bytes(content.encode())


if __name__ == "__main__":
    main()
