#!/usr/bin/env python3
"""Generate clean, minimalist, single-focus SVG charts for the 2026-12-08
self-hosting multithreaded compiler benchmark.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"

PALETTE = {
    "goosew_native_c": ("#0f766e", "goosew Native C"),
    "upstream_v2026.5": ("#334155", "Upstream Goose v2026.5"),
    "wtime_aot_w32": ("#2563eb", "wtime-aot x64 (Wasm32)"),
    "wtime_aot_w64": ("#7c3aed", "wtime-aot x64 (Wasm64)"),
    "wasmtime_w32": ("#d97706", "Wasmtime (Wasm32)"),
}


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def svg_wrap(w: int, h: int, body: list[str]) -> str:
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
        f'  <rect width="{w}" height="{h}" rx="12" fill="#ffffff" stroke="#e2e8f0" stroke-width="1"/>',
        *body,
        "</svg>",
        "",
    ])


def chart_mt_walltime(data: dict) -> str:
    """Horizontal bar chart: 8x full 78k-LOC self-compiles at 8 threads (seconds, lower is better)."""
    mt = data["multithreaded_8x_self_compile"]
    order = ["goosew_native_c", "upstream_v2026.5", "wtime_aot_w32", "wasmtime_w32", "wtime_aot_w64"]
    rows = []
    for k in order:
        color, label = PALETTE[k]
        t8 = mt[k]["threads"]["8"]["wall_ms_median"] / 1000.0
        t1 = mt[k]["threads"]["1"]["wall_ms_median"] / 1000.0
        rows.append((k, label, color, t8, t1))
    rows.sort(key=lambda r: r[3])

    w, h = 760, 336
    left, right, top = 215, 625, 62
    bar_h, gap = 34, 14
    max_v = max(r[3] for r in rows) * 1.15
    body = [
        f'  <text x="24" y="34" font-family="{FONT}" font-size="16" font-weight="700" fill="#0f172a">8× Self-Compile at 8 Threads — Wall Time (lower is better)</text>',
    ]
    # Grid ticks
    step = 0.5 if max_v <= 3.5 else 1.0
    tick = 0.0
    while tick <= max_v + 1e-6:
        x = left + (tick / max_v) * (right - left)
        body.append(f'  <line x1="{x:.1f}" y1="{top - 6}" x2="{x:.1f}" y2="{top + len(rows)*(bar_h+gap) - gap + 6}" stroke="#f1f5f9" stroke-width="1"/>')
        body.append(f'  <text x="{x:.1f}" y="{top + len(rows)*(bar_h+gap) + 12}" text-anchor="middle" font-family="{FONT}" font-size="11" fill="#64748b">{tick:.1f}s</text>')
        tick += step

    up_t8 = mt["upstream_v2026.5"]["threads"]["8"]["wall_ms_median"] / 1000.0
    for i, (k, label, color, t8, t1) in enumerate(rows):
        y = top + i * (bar_h + gap)
        bw = (t8 / max_v) * (right - left)
        ratio = t8 / up_t8
        val_txt = f"{t8:.2f}s"
        if k == "upstream_v2026.5":
            tag = "baseline"
        else:
            tag = f"{ratio:.2f}×"
        body.append(f'  <text x="{left - 12}" y="{y + bar_h/2 + 5:.1f}" text-anchor="end" font-family="{FONT}" font-size="13" font-weight="600" fill="#1e293b">{esc(label)}</text>')
        body.append(f'  <rect x="{left}" y="{y}" width="{bw:.1f}" height="{bar_h}" rx="6" fill="{color}"/>')
        body.append(f'  <text x="{left + bw + 10:.1f}" y="{y + bar_h/2 + 5:.1f}" font-family="{FONT}" font-size="13" font-weight="700" fill="#0f172a">{val_txt} <tspan font-weight="500" fill="#64748b">({tag})</tspan></text>')
    return svg_wrap(w, h, body)


def chart_mt_scaling(data: dict) -> str:
    """Line chart: speedup (1T -> 2T -> 4T -> 8T) on 8x 78k-LOC self-compiles."""
    mt = data["multithreaded_8x_self_compile"]
    order = ["goosew_native_c", "upstream_v2026.5", "wtime_aot_w32", "wtime_aot_w64", "wasmtime_w32"]
    threads = [1, 2, 4, 8]

    w, h = 760, 360
    left, right, top, bottom = 68, 535, 58, 305
    max_y = 8.0

    def x_pos(t: int) -> float:
        idx = threads.index(t)
        return left + idx * (right - left) / (len(threads) - 1)

    def y_pos(v: float) -> float:
        return bottom - (v / max_y) * (bottom - top)

    body = [
        f'  <text x="24" y="34" font-family="{FONT}" font-size="16" font-weight="700" fill="#0f172a">8× Self-Compile Speedup (1 → 8 Threads)</text>',
    ]
    for yv in [1, 2, 4, 6, 8]:
        yy = y_pos(float(yv))
        body.append(f'  <line x1="{left}" y1="{yy:.1f}" x2="{right}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        body.append(f'  <text x="{left - 10}" y="{yy + 4:.1f}" text-anchor="end" font-family="{FONT}" font-size="12" fill="#64748b">{yv}×</text>')
    for t in threads:
        xx = x_pos(t)
        body.append(f'  <line x1="{xx:.1f}" y1="{top}" x2="{xx:.1f}" y2="{bottom}" stroke="#f1f5f9" stroke-width="1"/>')
        body.append(f'  <text x="{xx:.1f}" y="{bottom + 22}" text-anchor="middle" font-family="{FONT}" font-size="12" font-weight="600" fill="#334155">{t}T</text>')

    # Ideal linear line
    pts_ideal = " ".join(f"{x_pos(t):.1f},{y_pos(float(t)):.1f}" for t in threads)
    body.append(f'  <polyline points="{pts_ideal}" fill="none" stroke="#cbd5e1" stroke-width="2" stroke-dasharray="6,5"/>')
    body.append(f'  <text x="{right + 12}" y="{y_pos(8.0) + 4:.1f}" font-family="{FONT}" font-size="12" fill="#94a3b8">Ideal 8.0×</text>')

    # Plot series and collect end-label y positions to avoid collisions
    end_labels = []
    for k in order:
        color, label = PALETTE[k]
        vals = [mt[k]["threads"][str(t)]["speedup_wall"] for t in threads]
        pts = " ".join(f"{x_pos(t):.1f},{y_pos(v):.1f}" for t, v in zip(threads, vals))
        body.append(f'  <polyline points="{pts}" fill="none" stroke="{color}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>')
        for t, v in zip(threads, vals):
            body.append(f'  <circle cx="{x_pos(t):.1f}" cy="{y_pos(v):.1f}" r="4.5" fill="{color}" stroke="#ffffff" stroke-width="1.5"/>')
        end_labels.append([y_pos(vals[-1]), vals[-1], color, label])

    # De-overlap right-side labels
    end_labels.sort(key=lambda item: item[0])
    min_gap = 20.0
    for i in range(1, len(end_labels)):
        if end_labels[i][0] - end_labels[i - 1][0] < min_gap:
            end_labels[i][0] = end_labels[i - 1][0] + min_gap
    for ly, val, color, label in end_labels:
        body.append(f'  <text x="{right + 12}" y="{ly + 4:.1f}" font-family="{FONT}" font-size="12" font-weight="700" fill="{color}">{esc(label)} ({val:.2f}×)</text>')

    return svg_wrap(w, h, body)


def chart_single_compile(data: dict) -> str:
    """Horizontal bar chart: single 78k-LOC self-compile wall time (ms, lower is better)."""
    sg = data["single_self_compile"]
    spec = [
        ("goosew_native_c_8t", "goosew Native C (--jobs 8)", "#0d9488"),
        ("goosew_native_c_1t", "goosew Native C (1T)", "#0f766e"),
        ("upstream_v2026.5_1t", "Upstream Goose v2026.5 (1T)", "#334155"),
        ("wasmtime_w32_1t", "Wasmtime Wasm32 (1T)", "#d97706"),
        ("wtime_aot_w32_1t", "wtime-aot x64 Wasm32 (1T)", "#2563eb"),
        ("wtime_aot_w64_1t", "wtime-aot x64 Wasm64 (1T)", "#7c3aed"),
    ]
    rows = [(k, lbl, col, sg[k]["wall_ms_median"]) for k, lbl, col in spec]
    rows.sort(key=lambda r: r[3])

    w, h = 760, 372
    left, right, top = 235, 625, 62
    bar_h, gap = 32, 13
    max_v = max(r[3] for r in rows) * 1.15
    body = [
        f'  <text x="24" y="34" font-family="{FONT}" font-size="16" font-weight="700" fill="#0f172a">Single Self-Compile (selfhost/main.goose, 78k LOC) — Wall Time</text>',
    ]
    step = 500
    tick = 0
    while tick <= max_v + 1:
        x = left + (tick / max_v) * (right - left)
        body.append(f'  <line x1="{x:.1f}" y1="{top - 6}" x2="{x:.1f}" y2="{top + len(rows)*(bar_h+gap) - gap + 6}" stroke="#f1f5f9" stroke-width="1"/>')
        body.append(f'  <text x="{x:.1f}" y="{top + len(rows)*(bar_h+gap) + 12}" text-anchor="middle" font-family="{FONT}" font-size="11" fill="#64748b">{tick} ms</text>')
        tick += step

    up_ms = sg["upstream_v2026.5_1t"]["wall_ms_median"]
    for i, (k, label, color, ms) in enumerate(rows):
        y = top + i * (bar_h + gap)
        bw = (ms / max_v) * (right - left)
        tag = "baseline" if k == "upstream_v2026.5_1t" else f"{ms / up_ms:.2f}×"
        body.append(f'  <text x="{left - 12}" y="{y + bar_h/2 + 5:.1f}" text-anchor="end" font-family="{FONT}" font-size="13" font-weight="600" fill="#1e293b">{esc(label)}</text>')
        body.append(f'  <rect x="{left}" y="{y}" width="{bw:.1f}" height="{bar_h}" rx="6" fill="{color}"/>')
        body.append(f'  <text x="{left + bw + 10:.1f}" y="{y + bar_h/2 + 5:.1f}" font-family="{FONT}" font-size="13" font-weight="700" fill="#0f172a">{ms:.0f} ms <tspan font-weight="500" fill="#64748b">({tag})</tspan></text>')
    return svg_wrap(w, h, body)


def main() -> int:
    data = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
    (HERE / "selfhost_mt_walltime.svg").write_text(chart_mt_walltime(data), encoding="utf-8")
    (HERE / "selfhost_mt_scaling.svg").write_text(chart_mt_scaling(data), encoding="utf-8")
    (HERE / "selfhost_single_compile.svg").write_text(chart_single_compile(data), encoding="utf-8")
    print("Generated 3 SVGs.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
