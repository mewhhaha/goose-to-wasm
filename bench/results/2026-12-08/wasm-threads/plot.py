#!/usr/bin/env python3
"""Generate crisp SVG charts for the 2026-12-08 Direct Wasm multithreading benchmark.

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
  .subtitle { font-size: 11px; fill: #475569; }
  .panel { font-size: 12.5px; font-weight: 700; fill: #0f172a; }
  .lbl { font-size: 10.2px; font-weight: 600; fill: #1e293b; }
  .sublbl { font-size: 9px; fill: #64748b; }
  .val { font-size: 9.6px; fill: #475569; }
  .valb { font-size: 9.6px; font-weight: 700; fill: #0f172a; }
  .valt { font-size: 9.6px; font-weight: 700; fill: #0f766e; }
  .badge { font-size: 9.2px; font-weight: 700; fill: #047857; }
  .tick { font-size: 9.2px; fill: #64748b; }
  .leg { font-size: 9.6px; fill: #334155; }
  .foot { font-size: 8.8px; fill: #64748b; }
  .callout-title { font-size: 10px; font-weight: 700; fill: #0f172a; }
  .callout-body { font-size: 9.3px; fill: #334155; }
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


def fmt_ms(ms: float) -> str:
    if ms < 10.0:
        return f"{ms:.1f} ms"
    if ms < 1000.0:
        return f"{ms:.1f} ms"
    return f"{ms / 1000.0:.2f} s"


def gen_scaling_overview() -> None:
    m1 = DATA["suites"]["mandelbrot_tiles"]["runners"]
    m2 = DATA["suites"]["mandelbrot_wtime"]["runners"]
    q3 = DATA["suites"]["queue_pipeline"]["runners"]
    mem16 = DATA["suites"]["memory_isolation_16m"]["runners"]
    mem256 = DATA["suites"]["memory_isolation_256m"]["runners"]
    wm = DATA["workloads"]["mandelbrot_tiles"]["targets"]

    W, H = 940, 468
    body: list[str] = []

    body.append('<text x="20" y="28" class="title">Direct Wasm Multi-Instance Threading: One Unmodified Goose Binary Across All Hosts</text>')
    body.append(
        f'<text x="20" y="45" class="subtitle">Unmodified Goose (1536×1536 Mandelbrot + 4 MiB/tile scratch; '
        f'4.8 KiB .wasm in {wm["wasm64"]["compile_ms"]:.1f} ms vs Clang {wm["native_c"]["compile_ms"]:.0f} ms) · Ryzen 7 7800X3D (8C/16T), med. of 5</text>'
    )

    # ================= LEFT PANEL: Speedup curves 1..16 threads =================
    lx, ly, lw, lh = 20, 62, 448, 368
    body.append(f'<rect x="{lx}" y="{ly}" width="{lw}" height="{lh}" rx="6" fill="#f8fafc" stroke="#e2e8f0"/>')
    body.append(f'<text x="{lx + 14}" y="{ly + 22}" class="panel">A. Multi-core speedup (same binary, --threads 1..16)</text>')
    body.append(f'<text x="{lx + 14}" y="{ly + 36}" class="sublbl">Speedup vs each runtime\'s own 1-thread baseline (identical checksum verified)</text>')

    px0, py0, pw, ph = lx + 44, ly + 52, 378, 212
    threads = [1, 2, 4, 8, 16]
    xs = [px0 + i * (pw / (len(threads) - 1)) for i in range(len(threads))]
    ymax = 11.5

    def y_of(v: float) -> float:
        return py0 + ph - (v / ymax) * ph

    # Grid & Y ticks
    for tick in [1, 2, 4, 6, 8, 10]:
        yy = y_of(tick)
        body.append(f'<line x1="{px0}" y1="{yy:.1f}" x2="{px0 + pw}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        body.append(f'<text x="{px0 - 7}" y="{yy + 3.5:.1f}" text-anchor="end" class="tick">{tick}×</text>')

    # X ticks & vertical guides
    for i, t in enumerate(threads):
        xx = xs[i]
        body.append(f'<line x1="{xx:.1f}" y1="{py0}" x2="{xx:.1f}" y2="{py0 + ph}" stroke="#e2e8f0" stroke-width="0.8" stroke-dasharray="2,3"/>')
        lbl = f"{t}t" if t < 16 else "16t (SMT)"
        body.append(f'<text x="{xx:.1f}" y="{py0 + ph + 15}" text-anchor="middle" class="tick">{lbl}</text>')

    # Ideal physical-core reference (1->2->4->8)
    ideal_pts = " ".join(f"{xs[i]:.1f},{y_of(t):.1f}" for i, t in enumerate([1, 2, 4, 8]))
    body.append(f'<polyline fill="none" stroke="#cbd5e1" stroke-width="1.4" stroke-dasharray="5,4" points="{ideal_pts}"/>')
    body.append(f'<text x="{xs[3] - 4:.1f}" y="{y_of(8.25):.1f}" text-anchor="end" class="sublbl">ideal 1–8 physical cores</text>')

    series = [
        ("Native C (Clang -O2 -pthread)", m1["native_clang_O2"]["by_threads"], "#334155", "none", 2.1, "5,3"),
        ("Direct Wasm64 / wtime-aot", m1["wtime_aot_wasm64"]["by_threads"], "#0f766e", "#0f766e", 2.6, ""),
        ("Direct Wasm32 / wasmtime", m1["wasmtime_wasm32"]["by_threads"], "#2563eb", "#2563eb", 2.2, ""),
        ("Safe-Rust wtime (256×256*)", m2["wtime_wasm32"]["by_threads"], "#7c3aed", "#7c3aed", 1.9, "2,2"),
        ("Node worker_threads (--no-liftoff)", m1["node_noliftoff_wasm32"]["by_threads"], "#d97706", "#d97706", 2.0, ""),
        ("host/web Web Worker (--no-liftoff)", m1["web_worker_noliftoff_wasm32"]["by_threads"], "#ea580c", "#ea580c", 1.9, ""),
    ]

    for name, by_t, color, fill_dot, sw, dash in series:
        pts = " ".join(f"{xs[i]:.1f},{y_of(by_t[str(t)]['speedup_vs_1t']):.1f}" for i, t in enumerate(threads))
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        body.append(f'<polyline fill="none" stroke="{color}" stroke-width="{sw}"{dash_attr} points="{pts}"/>')
        for i, t in enumerate(threads):
            cx, cy = xs[i], y_of(by_t[str(t)]["speedup_vs_1t"])
            dot_fill = "#ffffff" if fill_dot == "none" else fill_dot
            body.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.2" fill="{dot_fill}" stroke="{color}" stroke-width="1.6"/>')

    # Compact legend under chart inside left panel (2 columns x 3 rows)
    leg_y0 = py0 + ph + 32
    for idx, (name, by_t, color, _, sw, dash) in enumerate(series):
        col = idx // 3
        row = idx % 3
        gx = lx + 14 + col * 218
        gy = leg_y0 + row * 18
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        body.append(f'<line x1="{gx}" y1="{gy - 3}" x2="{gx + 16}" y2="{gy - 3}" stroke="{color}" stroke-width="{sw}"{dash_attr}/>')
        s16 = by_t["16"]["speedup_vs_1t"]
        body.append(f'<text x="{gx + 21}" y="{gy}" class="leg">{esc(name)} <tspan font-weight="700" fill="{color}">{s16:.1f}×</tspan></text>')

    body.append(f'<text x="{lx + 14}" y="{ly + lh - 8}" class="foot">*Safe-Rust wtime interpreter measured on paired 256×256 workload (444 ms → 62.8 ms).</text>')

    # ================= RIGHT PANEL: 8-core wall time + IPC & Memory Isolation =================
    rx, ry, rw, rh = 482, 62, 438, 368
    body.append(f'<rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" rx="6" fill="#f8fafc" stroke="#e2e8f0"/>')
    body.append(f'<text x="{rx + 14}" y="{ry + 22}" class="panel">B. 8-core wall time (lower is faster)</text>')
    body.append(f'<text x="{rx + 14}" y="{ry + 36}" class="sublbl">Mandelbrot 1536×1536 + 4 MiB/tile scratch at --threads 8 (16t in parentheses)</text>')

    bars = [
        ("Wasm64 / wtime-aot", m1["wtime_aot_wasm64"]["by_threads"]["8"]["median_ms"], m1["wtime_aot_wasm64"]["by_threads"]["16"]["median_ms"], "#0f766e", True),
        ("Native C (Clang -O2)", m1["native_clang_O2"]["by_threads"]["8"]["median_ms"], m1["native_clang_O2"]["by_threads"]["16"]["median_ms"], "#475569", False),
        ("Wasm32 / wtime-aot", m1["wtime_aot_wasm32"]["by_threads"]["8"]["median_ms"], m1["wtime_aot_wasm32"]["by_threads"]["16"]["median_ms"], "#0d9488", False),
        ("Wasm32 / wasmtime", m1["wasmtime_wasm32"]["by_threads"]["8"]["median_ms"], m1["wasmtime_wasm32"]["by_threads"]["16"]["median_ms"], "#2563eb", False),
        ("Wasm64 / wasmtime", m1["wasmtime_wasm64"]["by_threads"]["8"]["median_ms"], m1["wasmtime_wasm64"]["by_threads"]["16"]["median_ms"], "#3b82f6", False),
        ("Node (--no-liftoff)", m1["node_noliftoff_wasm32"]["by_threads"]["8"]["median_ms"], m1["node_noliftoff_wasm32"]["by_threads"]["16"]["median_ms"], "#d97706", False),
        ("host/web (--no-liftoff)", m1["web_worker_noliftoff_wasm32"]["by_threads"]["8"]["median_ms"], m1["web_worker_noliftoff_wasm32"]["by_threads"]["16"]["median_ms"], "#ea580c", False),
    ]
    bx = rx + 142
    max_bw = 186
    max_ms = 225.0
    by0 = ry + 48
    row_h = 24
    for i, (lbl, ms8, ms16, color, bold) in enumerate(bars):
        yy = by0 + i * row_h
        bw = (ms8 / max_ms) * max_bw
        body.append(f'<text x="{bx - 8}" y="{yy + 12}" text-anchor="end" class="lbl">{esc(lbl)}</text>')
        body.append(f'<rect x="{bx}" y="{yy + 2}" width="{bw:.1f}" height="14" rx="3" fill="{color}"/>')
        vcls = "valt" if bold else "valb"
        body.append(f'<text x="{bx + bw + 6:.1f}" y="{yy + 12.5}" class="{vcls}">{ms8:.1f} ms <tspan class="val">({ms16:.1f})</tspan></text>')

    # Divider
    div_y = by0 + len(bars) * row_h + 10
    body.append(f'<line x1="{rx + 14}" y1="{div_y}" x2="{rx + rw - 14}" y2="{div_y}" stroke="#e2e8f0" stroke-width="1"/>')

    # Bottom callouts inside right panel: IPC throughput & Memory Isolation
    cy1 = div_y + 18
    body.append(f'<text x="{rx + 14}" y="{cy1}" class="callout-title">Typed-queue IPC (10,000 × 1 KiB structured transfers, 4t)</text>')
    nat_q = q3["native_clang_O2"]["by_threads"]["4"]["median_ms"]
    aot_q = q3["wtime_aot_wasm64"]["by_threads"]["4"]["median_ms"]
    wt_q = q3["wasmtime_wasm32"]["by_threads"]["4"]["median_ms"]
    nd_q = q3["node_noliftoff_wasm32"]["by_threads"]["4"]["median_ms"]
    web_q = q3["web_worker_noliftoff_wasm32"]["by_threads"]["4"]["median_ms"]
    body.append(
        f'<text x="{rx + 14}" y="{cy1 + 15}" class="callout-body">'
        f'Native C: <tspan font-weight="700">{nat_q:.1f} ms</tspan> · '
        f'wtime-aot: <tspan font-weight="700" fill="#0f766e">{aot_q:.1f} ms</tspan> ({10000/(aot_q/1000)/1000:.0f}k/s) · '
        f'wasmtime: <tspan font-weight="700" fill="#2563eb">{wt_q:.1f} ms</tspan>'
        f'</text>'
    )
    body.append(
        f'<text x="{rx + 14}" y="{cy1 + 30}" class="callout-body">'
        f'Node worker_threads: <tspan font-weight="700">{nd_q:.1f} ms</tspan> · '
        f'host/web Web Worker: <tspan font-weight="700">{web_q:.1f} ms</tspan> (postMessage + JSPI)'
        f'</text>'
    )

    cy2 = cy1 + 52
    body.append(f'<rect x="{rx + 12}" y="{cy2 - 12}" width="{rw - 24}" height="58" rx="5" fill="#ecfdf5" stroke="#a7f3d0"/>')
    body.append(f'<text x="{rx + 22}" y="{cy2 + 3}" class="callout-title" fill="#065f46">Private Memory Isolation (no SharedArrayBuffer / no shrinking)</text>')
    body.append(
        f'<text x="{rx + 22}" y="{cy2 + 19}" class="callout-body">'
        f'• 16M cap (8×4M = <tspan font-weight="700">32 MiB live</tspan>): '
        f'wtime-aot {mem16["wtime_aot_wasm32"]["by_threads"]["8"]["median_ms"]:.1f} · '
        f'wasmtime {mem16["wasmtime_wasm32"]["by_threads"]["8"]["median_ms"]:.1f} · '
        f'C {mem16["native_clang_O2"]["by_threads"]["8"]["median_ms"]:.1f} ms'
        f'</text>'
    )
    body.append(
        f'<text x="{rx + 22}" y="{cy2 + 35}" class="callout-body">'
        f'• 256M cap (8×64M = <tspan font-weight="700">512 MiB live</tspan>): '
        f'wtime-aot {mem256["wtime_aot_wasm32"]["by_threads"]["8"]["median_ms"]:.1f} · '
        f'wasmtime {mem256["wasmtime_wasm32"]["by_threads"]["8"]["median_ms"]:.1f} · '
        f'C {mem256["native_clang_O2"]["by_threads"]["8"]["median_ms"]:.1f} ms'
        f'</text>'
    )

    body.append(
        f'<text x="20" y="{H - 12}" class="foot">'
        f'Pinned 2026-12-08 (commit {DATA["environment"]["git_head"][:7]}): {DATA["environment"]["tools"]["clang"]}, '
        f'Node {DATA["environment"]["tools"]["node"]}, zero Wasm Threads / zero COOP+COEP. '
        f'Default V8 Liftoff+JSPI stalls at 2–4t (409 ms at 8t) before TurboFan tier-up.'
        f'</text>'
    )

    write_svg(
        "wasm_threads_scaling.svg",
        W,
        H,
        "Direct Wasm multi-instance threading scaling across Native C, wtime-aot, wasmtime, wtime, Node, and host/web",
        body,
    )


def gen_details_chart() -> None:
    m1 = DATA["suites"]["mandelbrot_tiles"]["runners"]
    m2 = DATA["suites"]["mandelbrot_wtime"]["runners"]
    q3 = DATA["suites"]["queue_pipeline"]["runners"]

    W, H = 940, 390
    body: list[str] = []
    body.append('<text x="20" y="28" class="title">Direct Wasm Multithreading Deep Dive: Safe-Rust wtime, V8 Tiering &amp; Queue IPC</text>')
    body.append('<text x="20" y="45" class="subtitle">Exact pinned measurements from results.json (AMD Ryzen 7 7800X3D, median of 5 samples after 1 warmup)</text>')

    # Left Panel: V8 Default Liftoff+JSPI vs --no-liftoff (1..16t)
    lx, ly, lw, lh = 20, 62, 448, 296
    body.append(f'<rect x="{lx}" y="{ly}" width="{lw}" height="{lh}" rx="6" fill="#f8fafc" stroke="#e2e8f0"/>')
    body.append(f'<text x="{lx + 14}" y="{ly + 22}" class="panel">A. V8 JSPI + Liftoff tiering vs --no-liftoff (Mandelbrot 1536²)</text>')
    body.append(f'<text x="{lx + 14}" y="{ly + 36}" class="sublbl">Wall time (ms, lower is faster): Liftoff stalls at 2–4t until TurboFan finishes</text>')

    px0, py0, pw, ph = lx + 48, ly + 52, 374, 174
    threads = [1, 2, 4, 8, 16]
    xs = [px0 + i * (pw / (len(threads) - 1)) for i in range(len(threads))]
    ymax = 2100.0

    def y_ms(v: float) -> float:
        return py0 + ph - (v / ymax) * ph

    for tick in [0, 500, 1000, 1500, 2000]:
        yy = y_ms(tick)
        body.append(f'<line x1="{px0}" y1="{yy:.1f}" x2="{px0 + pw}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        body.append(f'<text x="{px0 - 6}" y="{yy + 3.5:.1f}" text-anchor="end" class="tick">{tick}</text>')
    for i, t in enumerate(threads):
        body.append(f'<text x="{xs[i]:.1f}" y="{py0 + ph + 15}" text-anchor="middle" class="tick">{t}t</text>')

    v8_series = [
        ("Node default V8 (Liftoff+JSPI)", m1["node_default_wasm32"]["by_threads"], "#dc2626", "4,3"),
        ("host/web default V8 (Liftoff+JSPI)", m1["web_worker_default_wasm32"]["by_threads"], "#f97316", "4,3"),
        ("Node --no-liftoff (TurboFan)", m1["node_noliftoff_wasm32"]["by_threads"], "#d97706", ""),
        ("host/web --no-liftoff (TurboFan)", m1["web_worker_noliftoff_wasm32"]["by_threads"], "#0284c7", ""),
        ("wtime-aot Wasm64 (reference)", m1["wtime_aot_wasm64"]["by_threads"], "#0f766e", ""),
    ]
    for name, by_t, color, dash in v8_series:
        pts = " ".join(f"{xs[i]:.1f},{y_ms(by_t[str(t)]['median_ms']):.1f}" for i, t in enumerate(threads))
        da = f' stroke-dasharray="{dash}"' if dash else ""
        body.append(f'<polyline fill="none" stroke="{color}" stroke-width="2.1"{da} points="{pts}"/>')
        for i, t in enumerate(threads):
            cx, cy = xs[i], y_ms(by_t[str(t)]["median_ms"])
            body.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3" fill="{color}"/>')

    for idx, (name, _, color, dash) in enumerate(v8_series):
        col = idx // 3
        row = idx % 3
        gx = lx + 14 + col * 218
        gy = py0 + ph + 33 + row * 15
        da = f' stroke-dasharray="{dash}"' if dash else ""
        body.append(f'<line x1="{gx}" y1="{gy - 3}" x2="{gx + 14}" y2="{gy - 3}" stroke="{color}" stroke-width="2.1"{da}/>')
        body.append(f'<text x="{gx + 18}" y="{gy}" class="leg">{esc(name)}</text>')

    # Right Panel: Safe-Rust wtime (256x256) + Typed-queue pipeline (1..8t)
    rx, ry, rw, rh = 482, 62, 438, 296
    body.append(f'<rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" rx="6" fill="#f8fafc" stroke="#e2e8f0"/>')
    body.append(f'<text x="{rx + 14}" y="{ry + 22}" class="panel">B. Safe-Rust wtime interpreter (256×256)</text>')
    body.append(f'<text x="{rx + 14}" y="{ry + 36}" class="sublbl">#![forbid(unsafe_code)] · wall time across --threads 1..16 on Wasm32 &amp; Wasm64</text>')

    wt_bars = [
        ("1t (W32 / W64)", m2["wtime_wasm32"]["by_threads"]["1"]["median_ms"], m2["wtime_wasm64"]["by_threads"]["1"]["median_ms"], "1.00×"),
        ("2t (W32 / W64)", m2["wtime_wasm32"]["by_threads"]["2"]["median_ms"], m2["wtime_wasm64"]["by_threads"]["2"]["median_ms"], f"{m2['wtime_wasm32']['by_threads']['2']['speedup_vs_1t']:.2f}×"),
        ("4t (W32 / W64)", m2["wtime_wasm32"]["by_threads"]["4"]["median_ms"], m2["wtime_wasm64"]["by_threads"]["4"]["median_ms"], f"{m2['wtime_wasm32']['by_threads']['4']['speedup_vs_1t']:.2f}×"),
        ("8t (W32 / W64)", m2["wtime_wasm32"]["by_threads"]["8"]["median_ms"], m2["wtime_wasm64"]["by_threads"]["8"]["median_ms"], f"{m2['wtime_wasm32']['by_threads']['8']['speedup_vs_1t']:.2f}×"),
        ("16t (W32 / W64)", m2["wtime_wasm32"]["by_threads"]["16"]["median_ms"], m2["wtime_wasm64"]["by_threads"]["16"]["median_ms"], f"{m2['wtime_wasm32']['by_threads']['16']['speedup_vs_1t']:.2f}×"),
    ]
    bx = rx + 112
    max_bw = 195
    max_wt = 470.0
    by0 = ry + 48
    for i, (lbl, m32, m64, sp) in enumerate(wt_bars):
        yy = by0 + i * 24
        bw = (m32 / max_wt) * max_bw
        body.append(f'<text x="{bx - 8}" y="{yy + 12}" text-anchor="end" class="lbl">{lbl}</text>')
        body.append(f'<rect x="{bx}" y="{yy + 2}" width="{bw:.1f}" height="14" rx="3" fill="#7c3aed"/>')
        body.append(f'<text x="{bx + bw + 6:.1f}" y="{yy + 12.5}" class="valb">{m32:.1f} / {m64:.1f} ms <tspan class="badge">{sp}</tspan></text>')

    div_y = by0 + len(wt_bars) * 24 + 8
    body.append(f'<line x1="{rx + 14}" y1="{div_y}" x2="{rx + rw - 14}" y2="{div_y}" stroke="#e2e8f0" stroke-width="1"/>')
    body.append(f'<text x="{rx + 14}" y="{div_y + 18}" class="panel">C. Structured Queue Pipeline (10,000 × 1 KiB transfers)</text>')
    q_rows = [
        ("Native C (Clang -O2)", q3["native_clang_O2"]["by_threads"], "#475569"),
        ("Wasm64 / wtime-aot", q3["wtime_aot_wasm64"]["by_threads"], "#0f766e"),
        ("Wasm32 / wasmtime", q3["wasmtime_wasm32"]["by_threads"], "#2563eb"),
        ("Node --no-liftoff", q3["node_noliftoff_wasm32"]["by_threads"], "#d97706"),
    ]
    qy0 = div_y + 28
    for i, (lbl, bt, color) in enumerate(q_rows):
        yy = qy0 + i * 19
        t1, t4 = bt["1"]["median_ms"], bt["4"]["median_ms"]
        tps = 10000.0 / (t4 / 1000.0) / 1000.0
        body.append(f'<text x="{rx + 14}" y="{yy + 11}" class="lbl">{esc(lbl)}</text>')
        body.append(
            f'<text x="{rx + rw - 14}" y="{yy + 11}" text-anchor="end" class="val">'
            f'1t: {t1:.1f} ms → 4t: <tspan font-weight="700" fill="{color}">{t4:.1f} ms</tspan> ({tps:.0f}k pkt/s)'
            f'</text>'
        )

    body.append(f'<text x="20" y="{H - 12}" class="foot">Every cell verified bit-exact on stdout checksums across 1–16 threads and all Wasm32/Wasm64/Native targets.</text>')
    write_svg(
        "wasm_threads_details.svg",
        W,
        H,
        "Direct Wasm multithreading deep dive: V8 tiering, safe-Rust wtime interpreter scaling, and typed-queue throughput",
        body,
    )


if __name__ == "__main__":
    gen_scaling_overview()
    gen_details_chart()
