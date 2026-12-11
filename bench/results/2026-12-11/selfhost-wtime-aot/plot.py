"""Show the latest full-build measurements alongside the existing large-build cases."""
from pathlib import Path
import json
import math
from statistics import median

here = Path(__file__).parent
pairs = json.loads((here / "results.json").read_text())["pairs"]
old = json.loads((here.parents[1] / "2026-12-08/compile-speed-campaign/results.json").read_text())


def current(mode):
    return median(row["candidate"]["wall_s"] for row in pairs[mode])


def earlier(key, edit=False):
    if edit:
        case = old["suite1_watch_daemon"][key]["scalar"]
    else:
        case = old["suite2_cold_lifetimes"][key]["after_unprof"]
    return case["median_wall_ms"] / 1000


native, guest, startup = "#0f766e", "#4338ca", "#b45309"
rows = [
    ("Native · 8 jobs", current("native8"), native),
    ("Native · 1 job", current("native1"), native),
    ("wtime-aot · precompiled", current("warm"), guest),
    ("wtime-aot · cold", current("cold"), startup),
    ("selfhost · watch", earlier("selfhost_head_watch_after", True), native),
    ("squid-lang · daemon", earlier("squid_hotsplice_daemon_after", True), native),
    ("selfhost · C -O2", earlier("selfhost_head_c_O2_j8"), native),
    ("squid-lang · Wasm64 -O0", earlier("squid_w64_O0_j8"), native),
    ("squid-lang · C -O2", earlier("squid_c_O2_j8"), native),
]
limit = math.ceil(max(seconds for _, seconds, _ in rows))
svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="760" height="428" viewBox="0 0 760 428" role="img">',
       '<title>Large codebase compilation time, lower is faster</title>',
       '<rect width="760" height="428" rx="8" fill="white" stroke="#e2e8f0"/>',
       '<style>text { font-family: DejaVu Sans, sans-serif; font-size: 12px }</style>']


def label(x, y, text, color="#334155", *, anchor="start", size=12, weight=400):
    svg.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" fill="{color}" '
               f'style="font-size:{size}px;font-weight:{weight}">{text}</text>')


label(20, 28, "Large codebase compile time", size=16, weight=700)
label(737, 28, "Median wall time · lower is faster", anchor="end", size=11)
label(20, 57, "Full self-compile to Wasm64 · -O2 · Dec 11", weight=700)
label(20, 209, "Other native compiler workloads · Dec 8 reference", weight=700)
label(20, 410, "Precompiled reuses the AOT machine code for goosew. Every full build reads and compiles all sources.", size=11)
for i in range(limit + 1):
    x = 196 + i * 480 / limit
    for start, end in [(68, 188), (220, 372)]:
        svg.append(f'<path d="M{x} {start} V{end}" stroke="#e2e8f0"/>')
    label(x, 388, f"{i} s", anchor="middle", size=10)
for i, (name, value, color) in enumerate(rows):
    y = 81 + i * 31 + (28 if i >= 4 else 0)
    width = value * 480 / limit
    label(184, y + 4, name, anchor="end")
    svg.append(f'<rect x="196" y="{y-9}" width="{width:.2f}" height="18" rx="2" fill="{color}"/>')
    text = f"{value:.2f} s" if value >= .1 else f"{1000*value:.1f} ms"
    label(round(205 + width), y + 4, text, color, weight=700)
(here / "large_codebases_compile.svg").write_text("\n".join(svg + ["</svg>", ""]))
