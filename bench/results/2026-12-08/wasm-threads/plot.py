#!/usr/bin/env python3
"""Generate clean, single-focus SVG charts for the 2026-12-08 Direct Wasm threading benchmark.

Each chart shows one focused view with minimal text and prominent bars/lines.
All values are read verbatim from ./results.json (baseline: upstream Goose v2026.5).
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
  .lbl { font-size: 11px; font-weight: 600; fill: #1e293b; }
  .val { font-size: 10.5px; fill: #475569; }
  .valb { font-size: 10.5px; font-weight: 700; fill: #0f172a; }
  .valt { font-size: 10.5px; font-weight: 700; fill: #0f766e; }
  .badge { font-size: 10px; font-weight: 700; fill: #047857; }
  .tick { font-size: 10px; fill: #64748b; }
  .leg { font-size: 10px; fill: #334155; }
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


def gen_speedup() -> None:
    m1 = DATA["suites"]["mandelbrot_tiles"]["runners"]
    m2 = DATA["suites"]["mandelbrot_wtime"]["runners"]

    W, H = 760, 324
    px0, py0, pw, ph = 56, 54, 668, 198
    threads = [1, 2, 4, 8, 16]
    xs = [px0 + i * (pw / (len(threads) - 1)) for i in range(len(threads))]
    ymax = 12.2

    def y_of(v: float) -> float:
        return py0 + ph - (v / ymax) * ph

    b: list[str] = []
    b.append('<text x="24" y="30" class="title">Multithreaded Wasm speedup (1 → 16 threads, higher is faster)</text>')

    for tick in (1, 2, 4, 6, 8, 10, 12):
        yy = y_of(tick)
        b.append(f'<line x1="{px0}" y1="{yy:.1f}" x2="{px0 + pw}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        b.append(f'<text x="{px0 - 8}" y="{yy + 3.5:.1f}" text-anchor="end" class="tick">{tick}×</text>')

    for i, t in enumerate(threads):
        xx = xs[i]
        b.append(f'<line x1="{xx:.1f}" y1="{py0}" x2="{xx:.1f}" y2="{py0 + ph}" stroke="#e2e8f0" stroke-width="0.8" stroke-dasharray="2,3"/>')
        lbl = f"{t}t" if t < 16 else "16t (SMT)"
        b.append(f'<text x="{xx:.1f}" y="{py0 + ph + 18}" text-anchor="middle" class="tick">{lbl}</text>')

    # Ideal 1-8 physical core line
    ideal_pts = " ".join(f"{xs[i]:.1f},{y_of(t):.1f}" for i, t in enumerate([1, 2, 4, 8]))
    b.append(f'<polyline fill="none" stroke="#cbd5e1" stroke-width="1.5" stroke-dasharray="5,4" points="{ideal_pts}"/>')

    series = [
        ("Upstream v2026.5", m1["upstream_goose_v2026_5"]["by_threads"], "#334155", "none", 2.3, "5,3"),
        ("wtime-aot W32", m1["wtime_aot_wasm32"]["by_threads"], "#0f766e", "#0f766e", 2.8, ""),
        ("wasmtime W32", m1["wasmtime_wasm32"]["by_threads"], "#2563eb", "#2563eb", 2.4, ""),
        ("Safe-Rust wtime (256²)", m2["wtime_wasm32"]["by_threads"], "#7c3aed", "#7c3aed", 2.1, "2,2"),
        ("Node (--no-liftoff)", m1["node_noliftoff_wasm32"]["by_threads"], "#d97706", "#d97706", 2.2, ""),
        ("host/web (--no-liftoff)", m1["web_worker_noliftoff_wasm32"]["by_threads"], "#ea580c", "#ea580c", 2.1, ""),
    ]

    for name, by_t, color, fill_dot, sw, dash in series:
        pts = " ".join(f"{xs[i]:.1f},{y_of(by_t[str(t)]['speedup_vs_1t']):.1f}" for i, t in enumerate(threads))
        da = f' stroke-dasharray="{dash}"' if dash else ""
        b.append(f'<polyline fill="none" stroke="{color}" stroke-width="{sw}"{da} points="{pts}"/>')
        for i, t in enumerate(threads):
            cx, cy = xs[i], y_of(by_t[str(t)]["speedup_vs_1t"])
            df = "#ffffff" if fill_dot == "none" else fill_dot
            b.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.6" fill="{df}" stroke="{color}" stroke-width="1.8"/>')

    # Clean 3x2 legend at bottom
    for idx, (name, by_t, color, _, sw, dash) in enumerate(series):
        col = idx % 3
        row = idx // 3
        gx = 24 + col * 246
        gy = py0 + ph + 44 + row * 19
        da = f' stroke-dasharray="{dash}"' if dash else ""
        b.append(f'<line x1="{gx}" y1="{gy - 3}" x2="{gx + 16}" y2="{gy - 3}" stroke="{color}" stroke-width="{sw}"{da}/>')
        s16 = by_t["16"]["speedup_vs_1t"]
        b.append(f'<text x="{gx + 22}" y="{gy}" class="leg">{esc(name)} <tspan font-weight="700" fill="{color}">{s16:.1f}×</tspan></text>')

    write_svg(
        "wasm_threads_speedup.svg", W, H,
        "Multithreaded Direct Wasm speedup from 1 to 16 threads across Upstream Goose v2026.5, wtime-aot, wasmtime, safe-Rust wtime, Node, and host/web.",
        b,
    )


def gen_walltime() -> None:
    m1 = DATA["suites"]["mandelbrot_tiles"]["runners"]
    W, H = 760, 326
    x0, x1 = 166.0, 652.0
    max_ms = 225.0
    scale = (x1 - x0) / max_ms

    b: list[str] = []
    b.append('<text x="24" y="30" class="title">8-core wall time: Mandelbrot 1536² (ms, lower is faster)</text>')

    for tick in (0, 50, 100, 150, 200):
        tx = x0 + tick * scale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="48" x2="{tx:.1f}" y2="294" stroke="{stroke}"{dash} stroke-width="1"/>')
        b.append(f'<text x="{tx:.1f}" y="311" text-anchor="middle" class="tick">{tick}</text>')

    bars = [
        ("Wasm32 / wtime-aot", m1["wtime_aot_wasm32"]["by_threads"]["8"]["median_ms"], "#0f766e", True),
        ("goosew Native C", m1["goosew_native_clang_O2"]["by_threads"]["8"]["median_ms"], "#64748b", False),
        ("Wasm64 / wtime-aot", m1["wtime_aot_wasm64"]["by_threads"]["8"]["median_ms"], "#0d9488", False),
        ("Upstream v2026.5", m1["upstream_goose_v2026_5"]["by_threads"]["8"]["median_ms"], "#334155", False),
        ("Wasm32 / wasmtime", m1["wasmtime_wasm32"]["by_threads"]["8"]["median_ms"], "#2563eb", False),
        ("Wasm64 / wasmtime", m1["wasmtime_wasm64"]["by_threads"]["8"]["median_ms"], "#3b82f6", False),
        ("Node (--no-liftoff)", m1["node_noliftoff_wasm32"]["by_threads"]["8"]["median_ms"], "#d97706", False),
        ("host/web (--no-liftoff)", m1["web_worker_noliftoff_wasm32"]["by_threads"]["8"]["median_ms"], "#ea580c", False),
    ]
    for i, (lbl, ms, color, bold) in enumerate(bars):
        by = 54 + i * 30
        bw = ms * scale
        b.append(f'<text x="{x0 - 12:.1f}" y="{by + 15}" text-anchor="end" class="lbl">{esc(lbl)}</text>')
        b.append(f'<rect x="{x0:.1f}" y="{by}" width="{bw:.1f}" height="20" rx="3.5" fill="{color}"/>')
        cls = "valt" if bold else "valb"
        b.append(f'<text x="{x0 + bw + 9:.1f}" y="{by + 14.5}" class="{cls}">{ms:.1f} ms</text>')

    write_svg(
        "wasm_threads_walltime.svg", W, H,
        "8-core wall time on Mandelbrot 1536x1536 across wtime-aot, goosew Native C, Upstream Goose v2026.5, wasmtime, Node, and host/web.",
        b,
    )


def gen_wtime_interpreter() -> None:
    m2 = DATA["suites"]["mandelbrot_wtime"]["runners"]["wtime_wasm32"]["by_threads"]
    W, H = 720, 248
    x0, x1 = 92.0, 580.0
    max_ms = 480.0
    scale = (x1 - x0) / max_ms

    b: list[str] = []
    b.append('<text x="24" y="30" class="title">Safe-Rust wtime interpreter: Mandelbrot 256² (ms, lower is faster)</text>')

    for tick in (0, 100, 200, 300, 400):
        tx = x0 + tick * scale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="48" x2="{tx:.1f}" y2="216" stroke="{stroke}"{dash} stroke-width="1"/>')
        b.append(f'<text x="{tx:.1f}" y="233" text-anchor="middle" class="tick">{tick}</text>')

    for i, t in enumerate((1, 2, 4, 8, 16)):
        by = 54 + i * 32
        ms = m2[str(t)]["median_ms"]
        sp = m2[str(t)]["speedup_vs_1t"]
        bw = ms * scale
        b.append(f'<text x="{x0 - 12:.1f}" y="{by + 16}" text-anchor="end" class="lbl">{t}t</text>')
        b.append(f'<rect x="{x0:.1f}" y="{by}" width="{bw:.1f}" height="22" rx="3.5" fill="#7c3aed"/>')
        sp_txt = f' <tspan class="badge">({sp:.2f}×)</tspan>' if t > 1 else ""
        b.append(f'<text x="{x0 + bw + 9:.1f}" y="{by + 15.5}" class="valb">{ms:.1f} ms{sp_txt}</text>')

    write_svg(
        "wasm_threads_wtime.svg", W, H,
        "Safe-Rust wtime interpreter multi-core scaling on Mandelbrot 256x256 from 1 to 16 threads.",
        b,
    )


def gen_ipc() -> None:
    q3 = DATA["suites"]["queue_pipeline"]["runners"]
    W, H = 720, 250
    x0, x1 = 156.0, 586.0
    max_ms = 180.0
    scale = (x1 - x0) / max_ms

    b: list[str] = []
    b.append('<text x="24" y="30" class="title">Typed-queue IPC: 10,000 × 1 KiB transfers at 4t (ms, lower is faster)</text>')

    for tick in (0, 50, 100, 150):
        tx = x0 + tick * scale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="48" x2="{tx:.1f}" y2="218" stroke="{stroke}"{dash} stroke-width="1"/>')
        b.append(f'<text x="{tx:.1f}" y="235" text-anchor="middle" class="tick">{tick}</text>')

    rows = [
        ("Upstream v2026.5", q3["upstream_goose_v2026_5"]["by_threads"]["4"]["median_ms"], "#334155"),
        ("goosew Native C", q3["goosew_native_clang_O2"]["by_threads"]["4"]["median_ms"], "#64748b"),
        ("Wasm64 / wtime-aot", q3["wtime_aot_wasm64"]["by_threads"]["4"]["median_ms"], "#0f766e"),
        ("Wasm32 / wasmtime", q3["wasmtime_wasm32"]["by_threads"]["4"]["median_ms"], "#2563eb"),
        ("Node (--no-liftoff)", q3["node_noliftoff_wasm32"]["by_threads"]["4"]["median_ms"], "#d97706"),
    ]
    for i, (lbl, ms, col) in enumerate(rows):
        by = 54 + i * 32
        bw = max(ms * scale, 5.0)
        b.append(f'<text x="{x0 - 12:.1f}" y="{by + 16}" text-anchor="end" class="lbl">{esc(lbl)}</text>')
        b.append(f'<rect x="{x0:.1f}" y="{by}" width="{bw:.1f}" height="22" rx="3.5" fill="{col}"/>')
        b.append(f'<text x="{x0 + bw + 9:.1f}" y="{by + 15.5}" class="valb">{ms:.1f} ms</text>')

    write_svg(
        "wasm_threads_ipc.svg", W, H,
        "Typed-queue structured IPC latency for 10,000 1 KiB transfers at 4 threads across Upstream v2026.5, goosew Native C, wtime-aot, wasmtime, and Node.",
        b,
    )


if __name__ == "__main__":
    gen_speedup()
    gen_walltime()
    gen_wtime_interpreter()
    gen_ipc()
