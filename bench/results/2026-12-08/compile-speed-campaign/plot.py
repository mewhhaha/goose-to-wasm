#!/usr/bin/env python3
"""Generate crisp SVG charts for the 2026-12-08 compilation-speed campaign & README.

All values are read directly from:
  - ./results.json (2026-12-08 pinned v2026.5-4 vs HEAD b7da7ec)
  - ../../2026-12-07/v2026.5-benchmarks/large_codebases.json (labeled upstream Goose v2026.5 reference)
"""
from __future__ import annotations

import html
import json
import math
from pathlib import Path

DIR = Path(__file__).resolve().parent
DATA = json.loads((DIR / "results.json").read_text())
UP_REF = json.loads((DIR.parents[1] / "2026-12-07" / "v2026.5-benchmarks" / "large_codebases.json").read_text())

STYLE = """<style>
  text { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "DejaVu Sans", Arial, sans-serif; }
  .title { font-size: 15px; font-weight: 700; fill: #0f172a; }
  .subtitle { font-size: 11px; fill: #475569; }
  .panel { font-size: 12.5px; font-weight: 700; fill: #0f172a; }
  .lbl { font-size: 10.5px; font-weight: 600; fill: #1e293b; }
  .sublbl { font-size: 9px; fill: #64748b; }
  .val { font-size: 9.8px; fill: #475569; }
  .valb { font-size: 9.8px; font-weight: 700; fill: #0f172a; }
  .valt { font-size: 9.8px; font-weight: 700; fill: #0f766e; }
  .valn { font-size: 9.8px; font-weight: 700; fill: #1e3a5f; }
  .badge { font-size: 9.5px; font-weight: 700; fill: #047857; }
  .tick { font-size: 9.5px; fill: #64748b; }
  .leg { font-size: 10px; fill: #334155; }
  .foot { font-size: 9px; fill: #64748b; }
  .callout-title { font-size: 10px; font-weight: 700; fill: #0f172a; }
  .callout-body { font-size: 9.6px; fill: #334155; }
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
    out.write_text("\n".join(lines) + "\n")
    print(f"Wrote {out} ({width}x{height})")


def fmt_ms(ms: float) -> str:
    if ms < 10.0:
        return f"{ms:.2f} ms"
    if ms < 1000.0:
        return f"{ms:.1f} ms"
    return f"{ms / 1000.0:.2f} s"


# =============================================================================
# 1. campaign_incremental.svg — Pillar 1 & 4 warm/incremental speedup (v2026.5-4 -> HEAD)
# =============================================================================
def gen_campaign_incremental() -> None:
    s1 = DATA["suite1_watch_daemon"]
    s2 = DATA["suite2_cold_lifetimes"]
    s3 = DATA["suite3_native_split_c"]
    aot = DATA["suite3_aot"]["selfhost"]

    sh_cold = s2["selfhost_head_w64_O0_j8"]["after_unprof"]["median_wall_ms"]
    sh_wb = s1["selfhost_base_watch_before"]["scalar"]["median_wall_ms"]
    sh_wa = s1["selfhost_base_watch_after"]["scalar"]["median_wall_ms"]
    sh_da = s1["selfhost_head_daemon_after"]["scalar"]["median_wall_ms"]
    sh_dz = s1["selfhost_head_daemon_after"]["zero_change"]["median_wall_ms"]

    sq_cold = s2["squid_w64_O0_j8"]["after_unprof"]["median_wall_ms"]
    sq_wb = s1["squid_compile_watch_before"]["scalar"]["median_wall_ms"]
    sq_w_comp = s1["squid_compile_watch_after"]["scalar"]["median_wall_ms"]
    sq_w_hot = s1["squid_hotsplice_watch_after"]["scalar"]["median_wall_ms"]
    sq_d_hot = s1["squid_hotsplice_daemon_after"]["scalar"]["median_wall_ms"]
    sq_dz = s1["squid_hotsplice_daemon_after"]["zero_change"]["median_wall_ms"]

    sh_cc_bef = s3["legacy_selfhost_O2_8u"]["e2e_ms"]
    sh_cc_w0 = s3["split_selfhost_O2"]["warm_zero_edit"]["e2e_ms"]
    sh_cc_1fn = s3["split_selfhost_O2"]["warm_1fn_edit"]["e2e_ms"]
    sq_cc_bef = s3["legacy_squid_O2_16u"]["e2e_ms"]
    sq_cc_w0 = s3["split_squid_O2"]["warm_zero_edit"]["e2e_ms"]
    sq_cc_1fn = s3["split_squid_O2"]["warm_1fn_edit"]["e2e_ms"]
    aot_cold = aot["selfhost_aot_x64_O0"]["cold_median_ms"]
    aot_warm = aot["selfhost_aot_x64_O0"]["warm_cache_median_ms"]

    w, h = 1100, 468
    b: list[str] = []
    b.append('<text x="24" y="28" class="title">Edit-rebuild turnaround: v2026.5-4 vs HEAD (b7da7ec) across Wasm64, wtime-aot &amp; Clang -O2</text>')
    b.append('<text x="24" y="46" class="subtitle">Bit-exact hot-splice --watch &amp; --daemon (Pillar 1) + content-addressed --c-split-dir &amp; AOT cache (Pillar 4) &#xB7; --jobs 8 &#xB7; lower is faster (2026-12-08)</text>')
    b.append('<line x1="556" y1="60" x2="556" y2="438" stroke="#e2e8f0" stroke-width="1"/>')

    # Left panel: Direct Wasm64 warm edits (ms, max 450 ms)
    lx0, lx1 = 186.0, 444.0
    lmax = 450.0
    lscale = (lx1 - lx0) / lmax
    b.append('<text x="24" y="76" class="panel">Direct Wasm64 warm edits (-O0, SHA-256 bit-exact)</text>')
    for tick in (0, 150, 300, 450):
        tx = lx0 + tick * lscale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="88" x2="{tx:.1f}" y2="394" stroke="{stroke}"{dash} stroke-width="1"/>')
        b.append(f'<text x="{tx:.1f}" y="408" text-anchor="middle" class="tick">{tick} ms</text>')

    left_groups = [
        (104, "selfhost (67–75k LOC)", "cold 472 ms", [
            (sh_wb, "#94a3b8", f"{fmt_ms(sh_wb)} (v2026.5-4 --watch)", False, ""),
            (sh_wa, "#0f766e", f"{fmt_ms(sh_wa)} (HEAD --watch)", True, f"({sh_wb/sh_wa:.1f}&#xD7;)"),
            (sh_da, "#10b981", f"{fmt_ms(sh_da)} (HEAD --daemon)", True, f"({sh_cold/sh_da:.0f}&#xD7; vs cold)"),
            (sh_dz, "#059669", f"{fmt_ms(sh_dz)} (--daemon 0-edit)", True, f"({sh_cold/sh_dz:.0f}&#xD7;)"),
        ]),
        (240, "squid-lang (170k LOC)", "cold 1.98 s", [
            (sq_wb, "#94a3b8", f"{fmt_ms(sq_wb)} (v2026.5-4 --watch)", False, ""),
            (sq_w_comp, "#0d9488", f"{fmt_ms(sq_w_comp)} (compile.goose cache)", True, f"({sq_wb/sq_w_comp:.1f}&#xD7;)"),
            (sq_w_hot, "#0f766e", f"{fmt_ms(sq_w_hot)} (hot-splice --watch)", True, f"({sq_wb/sq_w_hot:.0f}&#xD7;)"),
            (sq_d_hot, "#10b981", f"{fmt_ms(sq_d_hot)} (hot-splice --daemon)", True, f"({sq_cold/sq_d_hot:.0f}&#xD7; vs cold)"),
            (sq_dz, "#059669", f"{fmt_ms(sq_dz)} (--daemon 0-edit)", True, f"({sq_cold/sq_dz:.0f}&#xD7;)"),
        ]),
    ]
    b.append('<line x1="24" y1="220" x2="540" y2="220" stroke="#f1f5f9" stroke-width="1"/>')
    for y, lbl, sub, bars in left_groups:
        b.append(f'<text x="{lx0 - 8:.1f}" y="{y + 12}" text-anchor="end" class="lbl">{esc(lbl)}</text>')
        b.append(f'<text x="{lx0 - 8:.1f}" y="{y + 24}" text-anchor="end" class="sublbl">{esc(sub)}</text>')
        for j, (val, col, txt, is_bold, badge) in enumerate(bars):
            by = y + j * 21.0
            bw = max(val * lscale, 3.0)
            b.append(f'<rect x="{lx0:.1f}" y="{by:.1f}" width="{bw:.1f}" height="15" rx="2.5" fill="{col}"/>')
            cls = "valb" if is_bold else "val"
            bs = f' <tspan class="badge">{badge}</tspan>' if badge else ""
            b.append(f'<text x="{lx0 + bw + 6:.1f}" y="{by + 11.2:.1f}" class="{cls}">{esc(txt)}{bs}</text>')

    # Right panel: Native incremental builds (seconds, max 20 s)
    rx0, rx1 = 720.0, 962.0
    rmax = 20.0
    rscale = (rx1 - rx0) / rmax
    b.append('<text x="576" y="76" class="panel">Native incremental builds (--c-split-dir &amp; wtime-aot)</text>')
    for tick in (0, 5, 10, 15, 20):
        tx = rx0 + tick * rscale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="88" x2="{tx:.1f}" y2="394" stroke="{stroke}"{dash} stroke-width="1"/>')
        lbl = "0" if tick == 0 else f"{tick}s"
        b.append(f'<text x="{tx:.1f}" y="408" text-anchor="middle" class="tick">{lbl}</text>')

    right_groups = [
        (104, "selfhost Clang -O2", "8u vs --c-split-dir (58u)", [
            (sh_cc_bef / 1000.0, "#94a3b8", f"{sh_cc_bef/1000:.2f} s (v2026.5-4 8u)", False, ""),
            (sh_cc_1fn / 1000.0, "#4f46e5", f"{sh_cc_1fn/1000:.2f} s (1-fn, 57/58 hits)", True, f"({sh_cc_bef/sh_cc_1fn:.1f}&#xD7;)"),
            (sh_cc_w0 / 1000.0, "#2563eb", f"{sh_cc_w0/1000:.2f} s (warm 0-edit)", True, f"({sh_cc_bef/sh_cc_w0:.1f}&#xD7;)"),
        ]),
        (216, "squid-lang Clang -O2", "16u vs --c-split-dir (66u)", [
            (sq_cc_bef / 1000.0, "#94a3b8", f"{sq_cc_bef/1000:.2f} s (v2026.5-4 16u)", False, ""),
            (sq_cc_1fn / 1000.0, "#4f46e5", f"{sq_cc_1fn/1000:.2f} s (1-fn, 64/66 hits)", True, f"({sq_cc_bef/sq_cc_1fn:.1f}&#xD7;)"),
            (sq_cc_w0 / 1000.0, "#2563eb", f"{sq_cc_w0/1000:.2f} s (warm 0-edit)", True, f"({sq_cc_bef/sq_cc_w0:.1f}&#xD7;)"),
        ]),
        (328, "selfhost wtime-aot", "zero-Clang x64 -O0 ELF", [
            (aot_cold / 1000.0, "#1e3a5f", f"{aot_cold/1000:.2f} s (cold ELF)", True, ""),
            (aot_warm / 1000.0, "#0f766e", f"{aot_warm:.1f} ms (--cache-dir)", True, f"({aot_cold/aot_warm:.0f}&#xD7;)"),
        ]),
    ]
    b.append('<line x1="576" y1="196" x2="1076" y2="196" stroke="#f1f5f9" stroke-width="1"/>')
    b.append('<line x1="576" y1="308" x2="1076" y2="308" stroke="#f1f5f9" stroke-width="1"/>')
    for y, lbl, sub, bars in right_groups:
        b.append(f'<text x="{rx0 - 8:.1f}" y="{y + 12}" text-anchor="end" class="lbl">{esc(lbl)}</text>')
        b.append(f'<text x="{rx0 - 8:.1f}" y="{y + 24}" text-anchor="end" class="sublbl">{esc(sub)}</text>')
        for j, (val, col, txt, is_bold, badge) in enumerate(bars):
            by = y + j * 21.0
            bw = max(val * rscale, 3.0)
            b.append(f'<rect x="{rx0:.1f}" y="{by:.1f}" width="{bw:.1f}" height="15" rx="2.5" fill="{col}"/>')
            cls = "valb" if is_bold else "val"
            bs = f' <tspan class="badge">{badge}</tspan>' if badge else ""
            b.append(f'<text x="{rx0 + bw + 6:.1f}" y="{by + 11.2:.1f}" class="{cls}">{esc(txt)}{bs}</text>')

    b.append('<text x="24" y="452" class="foot">Source: bench/results/2026-12-08/compile-speed-campaign/results.json &#xB7; Unprofiled monolithic Clang-23 -O2 goosew &#xB7; All watch/daemon outputs SHA-256 bit-exact with cold builds</text>')
    write_svg(
        "campaign_incremental.svg", w, h,
        "Edit-rebuild turnaround before (v2026.5-4) vs after (HEAD b7da7ec) across Wasm64 --watch/--daemon, native --c-split-dir Clang -O2, and zero-Clang wtime-aot.",
        b,
    )


# =============================================================================
# 2. readme_overview.svg — Clean single-focus hero bar chart
# =============================================================================
def gen_readme_overview() -> None:
    s2 = DATA["suite2_cold_lifetimes"]
    s3 = DATA["suite3_native_split_c"]
    aot = DATA["suite3_aot"]["selfhost"]
    sh_loc = DATA["workloads"]["selfhost_head_loc"]
    sh_k = round(sh_loc / 1000)

    gw_wasm_s = s2["selfhost_head_w64_O2_j8"]["after_unprof"]["median_wall_ms"] / 1000.0
    gw_aot_s = aot["selfhost_aot_x64_O2"]["cold_median_ms"] / 1000.0
    gw_c_emit_s = s2["selfhost_head_c_O2_j8"]["after_unprof"]["median_wall_ms"] / 1000.0
    gw_cc_s = s3["legacy_selfhost_O2_8u"]["total_cc_ms"] / 1000.0
    gw_clang_e2e_s = gw_c_emit_s + gw_cc_s

    up_nat = UP_REF["suite3c_native"]
    up_c_emit_s = up_nat["selfhost_upstream_v2026_5_c_emit_O2"]["median_wall_s"]
    up_e2e_s = up_nat["selfhost_upstream_v2026_5_build_O2"]["median_wall_s"]
    up_cc_s = max(0.0, up_e2e_s - up_c_emit_s)

    r_wasm = up_e2e_s / gw_wasm_s
    r_aot = up_e2e_s / gw_aot_s
    r_clang = up_e2e_s / gw_clang_e2e_s

    w, h = 760, 268
    x0, x1 = 152.0, 672.0
    max_v = 80.0
    scale = (x1 - x0) / max_v

    b: list[str] = []
    b.append(f'<text x="24" y="30" class="title">Self-compiling the {sh_k}k-LOC compiler (-O2, lower is faster)</text>')

    for tick in (0, 20, 40, 60, 80):
        tx = x0 + tick * scale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="50" x2="{tx:.1f}" y2="232" stroke="{stroke}"{dash} stroke-width="1"/>')
        lbl = "0" if tick == 0 else f"{tick} s"
        b.append(f'<text x="{tx:.1f}" y="250" text-anchor="middle" class="tick">{lbl}</text>')

    rows = [
        ("Direct Wasm64", gw_wasm_s, "#0f766e", f"{gw_wasm_s:.2f} s", f"{r_wasm:.0f}×"),
        ("wtime-aot x64", gw_aot_s, "#1e3a5f", f"{gw_aot_s:.2f} s", f"{r_aot:.0f}×"),
        ("Split Clang 23", gw_clang_e2e_s, "#4f46e5", f"{gw_clang_e2e_s:.2f} s", f"{r_clang:.1f}×"),
    ]
    for i, (label, val, col, vtxt, mult) in enumerate(rows):
        by = 58 + i * 44
        bw = max(val * scale, 6.0)
        b.append(f'<text x="{x0 - 12:.1f}" y="{by + 19}" text-anchor="end" class="lbl" style="font-size:11.5px">{esc(label)}</text>')
        b.append(f'<rect x="{x0:.1f}" y="{by}" width="{bw:.1f}" height="28" rx="4" fill="{col}"/>')
        b.append(
            f'<text x="{x0 + bw + 10:.1f}" y="{by + 19}" class="valb" style="font-size:11.5px; fill:{col}">'
            f'{vtxt} <tspan class="badge" style="font-size:10.5px">({mult})</tspan></text>'
        )

    # Row 4: Upstream Goose v2026.5 split C emit + Clang -O2
    by = 58 + 3 * 44
    bw_c = up_c_emit_s * scale
    bw_cc = up_cc_s * scale
    bw4 = up_e2e_s * scale
    b.append(f'<text x="{x0 - 12:.1f}" y="{by + 19}" text-anchor="end" class="lbl" style="font-size:11.5px">Upstream v2026.5</text>')
    b.append(f'<rect x="{x0:.1f}" y="{by}" width="{bw4:.1f}" height="28" rx="4" fill="#d97757"/>')
    b.append(f'<rect x="{x0:.1f}" y="{by}" width="{bw_c:.1f}" height="28" rx="4" fill="#b4533c"/>')
    b.append(f'<line x1="{x0 + bw_c:.1f}" y1="{by}" x2="{x0 + bw_c:.1f}" y2="{by + 28}" stroke="#ffffff" stroke-width="1.4"/>')
    b.append(f'<text x="{x0 + bw_c / 2:.1f}" y="{by + 18}" text-anchor="middle" style="font-size:10px; font-weight:600; fill:#ffffff">{up_c_emit_s:.1f} s C</text>')
    b.append(f'<text x="{x0 + bw_c + bw_cc / 2:.1f}" y="{by + 18}" text-anchor="middle" style="font-size:10px; font-weight:600; fill:#ffffff">{up_cc_s:.1f} s Clang</text>')
    b.append(f'<text x="{x0 + bw4 + 10:.1f}" y="{by + 19}" class="valb" style="font-size:11.5px; fill:#7c2d12">{up_e2e_s:.2f} s</text>')

    write_svg(
        "readme_overview.svg", w, h,
        f"Self-compiling the {sh_k}k-LOC compiler (-O2): {gw_wasm_s:.2f} s Direct Wasm64, {gw_aot_s:.2f} s wtime-aot x64, {gw_clang_e2e_s:.2f} s Split Clang vs {up_e2e_s:.2f} s Upstream v2026.5.",
        b,
    )


# =============================================================================
# 3A. large_codebases_compile.svg — Single-focus Wasm/C emit & warm watch/daemon
# =============================================================================
def gen_large_codebases_compile() -> None:
    s1 = DATA["suite1_watch_daemon"]
    s2 = DATA["suite2_cold_lifetimes"]

    sh_watch = s1["selfhost_head_watch_after"]["scalar"]["median_wall_ms"] / 1000.0
    sq_hot = s1["squid_hotsplice_daemon_after"]["scalar"]["median_wall_ms"] / 1000.0
    sh_w64_2 = s2["selfhost_head_w64_O2_j8"]["after_unprof"]["median_wall_ms"] / 1000.0
    sh_c2 = s2["selfhost_head_c_O2_j8"]["after_unprof"]["median_wall_ms"] / 1000.0
    sq_w64_0 = s2["squid_w64_O0_j8"]["after_unprof"]["median_wall_ms"] / 1000.0
    sq_c2 = s2["squid_c_O2_j8"]["after_unprof"]["median_wall_ms"] / 1000.0

    w, h = 760, 294
    x0, x1 = 186.0, 650.0
    max_v = 2.5
    scale = (x1 - x0) / max_v

    b: list[str] = []
    b.append('<text x="24" y="30" class="title">Large codebase compile time (seconds, lower is faster)</text>')

    for tick in (0.0, 0.5, 1.0, 1.5, 2.0, 2.5):
        tx = x0 + tick * scale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="48" x2="{tx:.1f}" y2="262" stroke="{stroke}"{dash} stroke-width="1"/>')
        lbl = "0" if tick == 0 else f"{tick:g} s"
        b.append(f'<text x="{tx:.1f}" y="279" text-anchor="middle" class="tick">{lbl}</text>')

    rows = [
        ("selfhost --watch", sh_watch, "#10b981", f"{sh_watch * 1000:.1f} ms"),
        ("squid-lang --daemon", sq_hot, "#10b981", f"{sq_hot * 1000:.1f} ms"),
        ("selfhost Wasm64 -O2", sh_w64_2, "#0f766e", f"{sh_w64_2:.2f} s"),
        ("selfhost C emit -O2", sh_c2, "#4f46e5", f"{sh_c2:.2f} s"),
        ("squid-lang Wasm64 -O0", sq_w64_0, "#0f766e", f"{sq_w64_0:.2f} s"),
        ("squid-lang C emit -O2", sq_c2, "#4f46e5", f"{sq_c2:.2f} s"),
    ]
    for i, (lbl, val, col, vtxt) in enumerate(rows):
        by = 54 + i * 34
        bw = max(val * scale, 5.0)
        b.append(f'<text x="{x0 - 12:.1f}" y="{by + 16}" text-anchor="end" class="lbl" style="font-size:11px">{esc(lbl)}</text>')
        b.append(f'<rect x="{x0:.1f}" y="{by}" width="{bw:.1f}" height="22" rx="3.5" fill="{col}"/>')
        b.append(f'<text x="{x0 + bw + 9:.1f}" y="{by + 15.5}" class="valb" style="font-size:11px; fill:{col}">{vtxt}</text>')

    write_svg(
        "large_codebases_compile.svg", w, h,
        "Large codebase compile time for selfhost (75k LOC) and squid-lang (170k LOC): warm --watch/--daemon vs cold Wasm64 and C emit.",
        b,
    )


# =============================================================================
# 3B. large_codebases_native.svg — Single-focus native binary build times
# =============================================================================
def gen_large_codebases_native() -> None:
    s3 = DATA["suite3_native_split_c"]
    aot = DATA["suite3_aot"]["selfhost"]

    aot_o2 = aot["selfhost_aot_x64_O2"]["cold_median_ms"] / 1000.0
    sh_cc_o0_cold = s3["legacy_selfhost_O0_8u"]["e2e_ms"] / 1000.0
    sh_cc_o0_1fn = s3["split_selfhost_O0"]["warm_1fn_edit"]["e2e_ms"] / 1000.0
    sh_cc_o2_cold = s3["legacy_selfhost_O2_8u"]["e2e_ms"] / 1000.0
    sh_cc_o2_w0 = s3["split_selfhost_O2"]["warm_zero_edit"]["e2e_ms"] / 1000.0
    sq_cc_o2_cold = s3["legacy_squid_O2_16u"]["e2e_ms"] / 1000.0
    sq_cc_o2_1fn = s3["split_squid_O2"]["warm_1fn_edit"]["e2e_ms"] / 1000.0
    sq_cc_o2_w0 = s3["split_squid_O2"]["warm_zero_edit"]["e2e_ms"] / 1000.0

    w, h = 760, 314
    x0, x1 = 186.0, 650.0
    max_v = 20.0
    scale = (x1 - x0) / max_v

    b: list[str] = []
    b.append('<text x="24" y="30" class="title">Large codebase native binary builds (seconds, lower is faster)</text>')

    b.append('<rect x="24" y="42" width="11" height="10" rx="2" fill="#94a3b8"/>')
    b.append('<text x="40" y="51" class="leg">Cold Clang</text>')
    b.append('<rect x="122" y="42" width="11" height="10" rx="2" fill="#4f46e5"/>')
    b.append('<text x="138" y="51" class="leg">Warm --c-split-dir</text>')
    b.append('<rect x="266" y="42" width="11" height="10" rx="2" fill="#0f766e"/>')
    b.append('<text x="282" y="51" class="leg">Zero-Clang wtime-aot</text>')

    for tick in (0, 5, 10, 15, 20):
        tx = x0 + tick * scale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="66" x2="{tx:.1f}" y2="282" stroke="{stroke}"{dash} stroke-width="1"/>')
        lbl = "0" if tick == 0 else f"{tick} s"
        b.append(f'<text x="{tx:.1f}" y="299" text-anchor="middle" class="tick">{lbl}</text>')

    groups = [
        (76, "selfhost wtime-aot -O2", [
            (aot_o2, "#0f766e", f"{aot_o2:.2f} s", ""),
        ]),
        (114, "selfhost Clang -O0", [
            (sh_cc_o0_cold, "#94a3b8", f"{sh_cc_o0_cold:.2f} s", ""),
            (sh_cc_o0_1fn, "#4f46e5", f"{sh_cc_o0_1fn:.2f} s", f"{sh_cc_o0_cold/sh_cc_o0_1fn:.1f}×"),
        ]),
        (168, "selfhost Clang -O2", [
            (sh_cc_o2_cold, "#94a3b8", f"{sh_cc_o2_cold:.2f} s", ""),
            (sh_cc_o2_w0, "#4f46e5", f"{sh_cc_o2_w0:.2f} s", f"{sh_cc_o2_cold/sh_cc_o2_w0:.1f}×"),
        ]),
        (222, "squid-lang Clang -O2", [
            (sq_cc_o2_cold, "#94a3b8", f"{sq_cc_o2_cold:.2f} s", ""),
            (sq_cc_o2_1fn, "#4f46e5", f"{sq_cc_o2_1fn:.2f} s", f"{sq_cc_o2_cold/sq_cc_o2_1fn:.1f}×"),
            (sq_cc_o2_w0, "#2563eb", f"{sq_cc_o2_w0:.2f} s", f"{sq_cc_o2_cold/sq_cc_o2_w0:.1f}×"),
        ]),
    ]
    for y, lbl, bars in groups:
        mid = y + (len(bars) * 18) / 2
        b.append(f'<text x="{x0 - 12:.1f}" y="{mid + 4:.1f}" text-anchor="end" class="lbl" style="font-size:11px">{esc(lbl)}</text>')
        for j, (val, col, txt, badge) in enumerate(bars):
            by = y + j * 18
            bw = max(val * scale, 5.0)
            b.append(f'<rect x="{x0:.1f}" y="{by}" width="{bw:.1f}" height="15" rx="3" fill="{col}"/>')
            b_str = f' <tspan class="badge">({badge})</tspan>' if badge else ""
            cls = "val" if col == "#94a3b8" else "valb"
            b.append(f'<text x="{x0 + bw + 8:.1f}" y="{by + 11.5}" class="{cls}" style="font-size:10.5px">{txt}{b_str}</text>')

    write_svg(
        "large_codebases_native.svg", w, h,
        "Large codebase native binary build times for selfhost and squid-lang: cold Clang vs warm --c-split-dir and zero-Clang wtime-aot.",
        b,
    )


if __name__ == "__main__":
    gen_campaign_incremental()
    gen_readme_overview()
    gen_large_codebases_compile()
    gen_large_codebases_native()
