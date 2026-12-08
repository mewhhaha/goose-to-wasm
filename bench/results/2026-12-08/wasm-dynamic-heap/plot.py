#!/usr/bin/env python3
"""Generate clean, single-focus SVG charts for the 2026-12-08 --wasm-dynamic-heap experiment.

All values are read verbatim from ./results.json.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

DIR = Path(__file__).resolve().parent
DATA = json.loads((DIR / "results.json").read_text(encoding="utf-8"))

STYLE = """<style>
  text { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "DejaVu Sans", Arial, sans-serif; }
  .title { font-size: 15px; font-weight: 700; fill: #0f172a; }
  .sub { font-size: 11px; fill: #64748b; }
  .lbl { font-size: 11px; font-weight: 600; fill: #1e293b; }
  .val { font-size: 10.5px; fill: #475569; }
  .valb { font-size: 10.5px; font-weight: 700; fill: #0f172a; }
  .valt { font-size: 10.5px; font-weight: 700; fill: #0f766e; }
  .trap { font-size: 10px; font-weight: 700; fill: #b91c1c; }
  .tick { font-size: 10px; fill: #64748b; }
  .leg { font-size: 10.5px; fill: #334155; }
</style>"""


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def write_svg(name: str, width: int, height: int, aria: str, body: list[str]) -> None:
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(aria)}">',
        STYLE,
        f'<rect x="0" y="0" width="{width}" height="{height}" rx="8" fill="#ffffff" stroke="#e2e8f0" stroke-width="1"/>',
        *body,
        "</svg>",
    ]
    out = DIR / name
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {out} ({width}x{height})")


def gen_memory() -> None:
    paired = {b["name"]: b for b in DATA["paired_benchmarks"]}
    cap = {c["name"]: c for c in DATA["capacity_matrix"]}

    rows = [
        ("examples/life", paired["life"]["modes"], False),
        ("examples/sorting", paired["sorting"]["modes"], False),
        ("mandelbrot_tiles (4t)", paired["mandelbrot_tiles"]["modes"], False),
        ("loop_churn_80m (80 MiB)", paired["loop_churn_80m"]["modes"], False),
        ("queue_pipeline (hybrid)", paired["queue_pipeline"]["modes"], False),
        ("push_growth_micro", paired["push_growth_micro"]["modes"], False),
        ("many_small_one_big (16M)", cap["many_small_one_big_16m"]["modes"], True),
        ("sorting_750k (16M)", cap["sorting_750k_16m"]["modes"], True),
        ("interleaved_4x2m (16M)", cap["interleaved_4x2m_16m"]["modes"], True),
    ]

    W, H = 780, 466
    x0, x1 = 186.0, 614.0
    max_mib = 17.0
    scale = (x1 - x0) / max_mib

    b: list[str] = []
    b.append('<text x="24" y="28" class="title">Wasm32 linear memory grown: Fixed partitions vs --wasm-dynamic-heap</text>')
    b.append('<text x="24" y="46" class="sub">Default 16 MiB Wasm32 max (-O2); lower is better. Red badge indicates out-of-region trap.</text>')

    # Clean dedicated legend row below subtitle
    b.append('<rect x="24" y="58" width="12" height="10" rx="2" fill="#94a3b8"/>')
    b.append('<text x="41" y="67" class="leg">Fixed partitions (default)</text>')
    b.append('<rect x="200" y="58" width="12" height="10" rx="2" fill="#0f766e"/>')
    b.append('<text x="217" y="67" class="leg">--wasm-dynamic-heap</text>')

    grid_top, grid_bot = 82, 428
    for tick in (0, 4, 8, 12, 16):
        tx = x0 + tick * scale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="{grid_top}" x2="{tx:.1f}" y2="{grid_bot}" stroke="{stroke}"{dash} stroke-width="1"/>')
        b.append(f'<text x="{tx:.1f}" y="{grid_bot + 16}" text-anchor="middle" class="tick">{tick} MiB</text>')

    # Divider between normal paired workloads and capacity stress tests
    div_y = 88 + 6 * 37 - 4
    b.append(f'<line x1="24" y1="{div_y}" x2="{W - 24}" y2="{div_y}" stroke="#cbd5e1" stroke-width="1" stroke-dasharray="4,3"/>')

    for i, (label, modes, is_cap) in enumerate(rows):
        ry = 88 + i * 37 + (6 if is_cap else 0)
        b.append(f'<text x="{x0 - 12:.1f}" y="{ry + 17}" text-anchor="end" class="lbl">{esc(label)}</text>')

        f_m = modes["fixed"]
        d_m = modes["dynamic"]
        f_ok = f_m["wasmtime"]["ok"] if is_cap else True
        d_ok = d_m["wasmtime"]["ok"] if is_cap else True
        f_mib = (f_m["region_stats"]["memory_bytes"] or 0) / (1024 * 1024)
        d_mib = (d_m["region_stats"]["memory_bytes"] or 0) / (1024 * 1024)

        # Fixed bar (top)
        if f_ok:
            fw = max(2.0, f_mib * scale)
            b.append(f'<rect x="{x0:.1f}" y="{ry}" width="{fw:.1f}" height="12" rx="2.5" fill="#94a3b8"/>')
            b.append(f'<text x="{x0 + fw + 7:.1f}" y="{ry + 10}" class="val">{f_mib:.2f} MiB</text>')
        else:
            fw = max(2.0, min(f_mib, 16.0) * scale)
            b.append(f'<rect x="{x0:.1f}" y="{ry}" width="{fw:.1f}" height="12" rx="2.5" fill="#fecaca" stroke="#ef4444" stroke-width="1"/>')
            b.append(f'<text x="{x0 + fw + 7:.1f}" y="{ry + 10}" class="trap">TRAP (region exhausted)</text>')

        # Dynamic bar (bottom)
        if d_ok:
            dw = max(2.0, d_mib * scale)
            b.append(f'<rect x="{x0:.1f}" y="{ry + 15}" width="{dw:.1f}" height="12" rx="2.5" fill="#0f766e"/>')
            suffix = ""
            if f_ok and d_mib > 0:
                ratio = f_mib / d_mib
                if ratio >= 1.2:
                    suffix = f" ({ratio:.1f}× smaller)"
            elif not f_ok:
                suffix = " (PASS)"
            b.append(f'<text x="{x0 + dw + 7:.1f}" y="{ry + 25}" class="valt">{d_mib:.2f} MiB{esc(suffix)}</text>')
        else:
            dw = max(2.0, min(d_mib, 16.0) * scale)
            b.append(f'<rect x="{x0:.1f}" y="{ry + 15}" width="{dw:.1f}" height="12" rx="2.5" fill="#fecaca" stroke="#ef4444" stroke-width="1"/>')
            b.append(f'<text x="{x0 + dw + 7:.1f}" y="{ry + 25}" class="trap">TRAP (2× non-coalescing frag)</text>')

    write_svg(
        "wasm_dynamic_heap_memory.svg",
        W,
        H,
        "Wasm32 linear memory grown comparison between default fixed partitions and --wasm-dynamic-heap across real examples and capacity stress tests.",
        b,
    )


def gen_speed() -> None:
    paired = {b["name"]: b for b in DATA["paired_benchmarks"]}
    rows = [
        ("examples/life (Wasmtime)", "life", "wasmtime"),
        ("examples/sorting (Wasmtime)", "sorting", "wasmtime"),
        ("mandelbrot_tiles 4t (Wasmtime)", "mandelbrot_tiles", "wasmtime_4t"),
        ("mandelbrot_tiles 4t (Node)", "mandelbrot_tiles", "node_no_liftoff_4t"),
        ("queue_pipeline 4t (Wasmtime)", "queue_pipeline", "wasmtime_4t"),
        ("queue_pipeline 4t (Node SAB)", "queue_pipeline", "node_sab_4t"),
        ("loop_churn_80m (Wasmtime)", "loop_churn_80m", "wasmtime"),
        ("push_growth_micro (Wasmtime)", "push_growth_micro", "wasmtime"),
        ("selfhost W64 -> squares", "selfhost_squares_4g", "wasmtime"),
        ("selfhost W64 -> selfhost", "selfhost_self_64g", "wasmtime"),
    ]

    W, H = 820, 388
    x0, x1 = 236.0, 560.0
    rmin, rmax = 0.80, 1.20

    def x_of(r: float) -> float:
        clamped = max(rmin, min(rmax, r))
        return x0 + (clamped - rmin) / (rmax - rmin) * (x1 - x0)

    def fmt_pair(f_ms: float, d_ms: float) -> str:
        if max(f_ms, d_ms) >= 5000.0:
            return f"{f_ms / 1000.0:.2f} → {d_ms / 1000.0:.2f} s"
        if max(f_ms, d_ms) >= 500.0:
            return f"{f_ms:.0f} → {d_ms:.0f} ms"
        return f"{f_ms:.1f} → {d_ms:.1f} ms"

    x_one = x_of(1.0)
    b: list[str] = []
    b.append('<text x="24" y="28" class="title">Runtime wall-time ratio: --wasm-dynamic-heap vs Fixed partitions</text>')
    b.append('<text x="24" y="45" class="sub">ABBA counterbalanced median ratio (dynamic / fixed; 1.00× = parity; left = faster, right = slower).</text>')

    grid_top, grid_bot = 62, 344
    for tick in (0.80, 0.90, 1.00, 1.10, 1.20):
        tx = x_of(tick)
        if abs(tick - 1.0) < 1e-6:
            b.append(f'<line x1="{tx:.1f}" y1="{grid_top}" x2="{tx:.1f}" y2="{grid_bot}" stroke="#334155" stroke-width="1.4"/>')
        else:
            b.append(f'<line x1="{tx:.1f}" y1="{grid_top}" x2="{tx:.1f}" y2="{grid_bot}" stroke="#e2e8f0" stroke-dasharray="2,3" stroke-width="1"/>')
        b.append(f'<text x="{tx:.1f}" y="{grid_bot + 16}" text-anchor="middle" class="tick">{tick:.2f}×</text>')

    for i, (label, bname, rid) in enumerate(rows):
        ry = 68 + i * 27
        f_ms = paired[bname]["modes"]["fixed"]["runs"][rid]["median_ms"]
        d_ms = paired[bname]["modes"]["dynamic"]["runs"][rid]["median_ms"]
        ratio = d_ms / f_ms
        pct = (ratio - 1.0) * 100.0
        tx = x_of(ratio)
        left = min(x_one, tx)
        width = max(2.5, abs(tx - x_one))
        color = "#0f766e" if ratio <= 1.005 else ("#d97706" if ratio <= 1.10 else "#dc2626")
        b.append(f'<text x="{x0 - 12:.1f}" y="{ry + 14}" text-anchor="end" class="lbl">{esc(label)}</text>')
        b.append(f'<rect x="{left:.1f}" y="{ry + 2}" width="{width:.1f}" height="15" rx="3" fill="{color}"/>')
        cls = "valt" if ratio <= 1.005 else "valb"
        b.append(
            f'<text x="{x1 + 14:.1f}" y="{ry + 13.5}" class="{cls}">{ratio:.3f}× ({pct:+.1f}%)'
            f' <tspan class="val">{esc(fmt_pair(f_ms, d_ms))}</tspan></text>'
        )

    write_svg(
        "wasm_dynamic_heap_speed.svg",
        W,
        H,
        "Paired runtime wall-time ratio of --wasm-dynamic-heap divided by default fixed partitions across Wasm32 examples, multithreaded workloads, and Wasm64 selfhost.",
        b,
    )


if __name__ == "__main__":
    gen_memory()
    gen_speed()
