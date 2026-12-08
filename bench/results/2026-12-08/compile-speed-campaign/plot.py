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
# 2. readme_overview.svg — Updated hero chart for top-level README
# =============================================================================
def gen_readme_overview() -> None:
    s1 = DATA["suite1_watch_daemon"]
    s2 = DATA["suite2_cold_lifetimes"]
    s3 = DATA["suite3_native_split_c"]
    aot = DATA["suite3_aot"]["selfhost"]
    sh_loc = DATA["workloads"]["selfhost_head_loc"]
    sh_k = round(sh_loc / 1000)

    gw_wasm_s = s2["selfhost_head_w64_O2_j8"]["after_unprof"]["median_wall_ms"] / 1000.0
    gw_aot_s = aot["selfhost_aot_x64_O2"]["cold_median_ms"] / 1000.0
    gw_aot_warm_ms = aot["selfhost_aot_x64_O2"]["warm_cache_median_ms"]
    gw_c_emit_s = s2["selfhost_head_c_O2_j8"]["after_unprof"]["median_wall_ms"] / 1000.0
    gw_cc_s = s3["legacy_selfhost_O2_8u"]["total_cc_ms"] / 1000.0
    gw_clang_e2e_s = gw_c_emit_s + gw_cc_s
    gw_split_w0_s = s3["split_selfhost_O2"]["warm_zero_edit"]["e2e_ms"] / 1000.0

    up_nat = UP_REF["suite3c_native"]
    up_c_emit_s = up_nat["selfhost_upstream_v2026_5_c_emit_O2"]["median_wall_s"]
    up_e2e_s = up_nat["selfhost_upstream_v2026_5_build_O2"]["median_wall_s"]
    up_cc_s = max(0.0, up_e2e_s - up_c_emit_s)

    sh_watch_ms = s1["selfhost_head_watch_after"]["scalar"]["median_wall_ms"]
    sh_daemon_ms = s1["selfhost_head_daemon_after"]["scalar"]["median_wall_ms"]
    sh_zero_ms = s1["selfhost_head_daemon_after"]["zero_change"]["median_wall_ms"]

    r_wasm = up_e2e_s / gw_wasm_s
    r_aot = up_e2e_s / gw_aot_s
    r_clang = up_e2e_s / gw_clang_e2e_s

    w, h = 790, 372
    x0, x1 = 26.0, 686.0
    max_v = 80.0
    scale = (x1 - x0) / max_v

    b: list[str] = []
    b.append(
        f'<text x="26" y="30" class="title" style="font-size:14.5px">'
        f'Self-compiling the {sh_k}k-LOC compiler (-O2): '
        f'{r_aot:.0f}&#xD7; faster native ELF &#xB7; {r_wasm:.0f}&#xD7; faster Wasm &#xB7; {sh_daemon_ms:.1f} ms warm</text>'
    )
    b.append(
        f'<text x="26" y="49" class="subtitle">'
        f'End-to-end build of selfhost/main.goose ({sh_loc:,} LOC) &#xB7; --jobs 8, unprofiled Clang-23 -O2 &#xB7; bit-exact verified (2026-12-08)</text>'
    )

    for tick in (0, 20, 40, 60, 80):
        tx = x0 + tick * scale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="68" x2="{tx:.1f}" y2="310" stroke="{stroke}"{dash} stroke-width="1"/>')
        lbl = "0" if tick == 0 else f"{tick} s"
        b.append(f'<text x="{tx:.1f}" y="326" text-anchor="middle" class="tick">{lbl}</text>')

    # Bar 1: Direct Wasm64
    bw1 = max(gw_wasm_s * scale, 4.5)
    b.append('<text x="26" y="90" class="lbl" style="font-size:11.5px">goosew &#xB7; Direct Wasm64 (--jobs 8, unprofiled)</text>')
    b.append(f'<rect x="{x0:.1f}" y="98" width="{bw1:.1f}" height="22" rx="3" fill="#0f766e"/>')
    b.append(
        f'<text x="{x0 + bw1 + 8:.1f}" y="113" class="valt" style="font-size:11.5px">'
        f'{gw_wasm_s:.2f} s <tspan class="badge" style="font-size:10.5px">({r_wasm:.0f}&#xD7; faster)</tspan>'
        f'<tspan dx="6" class="sublbl" style="font-size:9.6px">&#xB7; warm --watch {sh_watch_ms:.1f} ms &#xB7; --daemon {sh_daemon_ms:.1f} ms ({sh_zero_ms:.1f} ms 0-edit)</tspan></text>'
    )

    # Bar 2: wtime-aot x64
    bw2 = max(gw_aot_s * scale, 5.5)
    b.append('<text x="26" y="148" class="lbl" style="font-size:11.5px">goosew &#xB7; wtime-aot x64 (standalone native ELF, zero Clang)</text>')
    b.append(f'<rect x="{x0:.1f}" y="156" width="{bw2:.1f}" height="22" rx="3" fill="#1e3a5f"/>')
    b.append(
        f'<text x="{x0 + bw2 + 8:.1f}" y="171" class="valn" style="font-size:11.5px">'
        f'{gw_aot_s:.2f} s <tspan class="badge" style="font-size:10.5px">({r_aot:.0f}&#xD7; faster native-to-native)</tspan>'
        f'<tspan dx="6" class="sublbl" style="font-size:9.6px">&#xB7; {gw_aot_warm_ms:.0f} ms warm --cache-dir</tspan></text>'
    )

    # Bar 3: Split Clang 23
    bw3_c = gw_c_emit_s * scale
    bw3 = gw_clang_e2e_s * scale
    b.append('<text x="26" y="206" class="lbl" style="font-size:11.5px">goosew &#xB7; Split Clang 23 (8 units cold / --c-split-dir warm)</text>')
    b.append(f'<rect x="{x0:.1f}" y="214" width="{bw3:.1f}" height="22" rx="3" fill="#4f46e5"/>')
    b.append(f'<rect x="{x0:.1f}" y="214" width="{max(bw3_c, 3.0):.1f}" height="22" rx="2" fill="#312e81"/>')
    b.append(
        f'<text x="{x0 + bw3 + 8:.1f}" y="229" class="valb" style="font-size:11.5px; fill:#3730a3">'
        f'{gw_clang_e2e_s:.2f} s <tspan class="badge" style="font-size:10.5px">({r_clang:.1f}&#xD7; faster Clang-to-Clang)</tspan>'
        f'<tspan dx="5" class="sublbl" style="font-size:9.6px">&#xB7; {gw_split_w0_s:.2f} s warm --c-split-dir</tspan></text>'
    )

    # Bar 4: Upstream Goose v2026.5 reference
    bw4_c = up_c_emit_s * scale
    bw4_cc = up_cc_s * scale
    bw4 = up_e2e_s * scale
    b.append('<text x="26" y="264" class="lbl" style="font-size:11.5px">Upstream Goose v2026.5 &#xB7; native (Clang 23, warm runtime, 2026-12-07 ref)</text>')
    b.append(f'<rect x="{x0:.1f}" y="272" width="{bw4:.1f}" height="22" rx="3" fill="#d97757"/>')
    b.append(f'<rect x="{x0:.1f}" y="272" width="{bw4_c:.1f}" height="22" rx="3" fill="#b4533c"/>')
    b.append(f'<line x1="{x0 + bw4_c:.1f}" y1="272" x2="{x0 + bw4_c:.1f}" y2="294" stroke="#ffffff" stroke-width="1.2"/>')
    b.append(f'<text x="{x0 + bw4_c / 2:.1f}" y="286.5" text-anchor="middle" style="font-size:9.6px; font-weight:600; fill:#ffffff">{up_c_emit_s:.1f} s C emit</text>')
    b.append(f'<text x="{x0 + bw4_c + bw4_cc / 2:.1f}" y="286.5" text-anchor="middle" style="font-size:9.6px; font-weight:600; fill:#ffffff">{up_cc_s:.1f} s Clang -O2</text>')
    b.append(f'<text x="{x0 + bw4 + 8:.1f}" y="287" class="valb" style="font-size:11.5px; fill:#7c2d12">{up_e2e_s:.2f} s</text>')

    b.append(
        '<text x="26" y="354" class="foot">'
        'Source: bench/results/2026-12-08/compile-speed-campaign/results.json &#xB7; '
        'Upstream v2026.5 ref: 2026-12-07/v2026.5-benchmarks</text>'
    )
    write_svg(
        "readme_overview.svg", w, h,
        f"Self-compiling the {sh_k}k-LOC Goose compiler (-O2): {gw_wasm_s:.2f} s Direct Wasm64 ({r_wasm:.0f}x faster), "
        f"{gw_aot_s:.2f} s zero-Clang wtime-aot x64 ({r_aot:.0f}x faster), {gw_clang_e2e_s:.2f} s split Clang vs {up_e2e_s:.2f} s upstream, "
        f"with {sh_watch_ms:.1f} ms --watch and {sh_daemon_ms:.1f} ms --daemon warm rebuilds.",
        b,
    )


# =============================================================================
# 3. large_codebases.svg — Updated 2-panel selfhost & squid-lang chart
# =============================================================================
def gen_large_codebases() -> None:
    s1 = DATA["suite1_watch_daemon"]
    s2 = DATA["suite2_cold_lifetimes"]
    chk = DATA["suite2_checks"]
    s3 = DATA["suite3_native_split_c"]
    aot = DATA["suite3_aot"]["selfhost"]
    up_chk = UP_REF["suite3d_checks"]

    sh_loc = DATA["workloads"]["selfhost_head_loc"]
    sq_loc = DATA["workloads"]["squid_loc"]
    sh_k = round(sh_loc / 1000)
    sq_k = round(sq_loc / 1000)

    sh_watch = s1["selfhost_head_watch_after"]["scalar"]["median_wall_ms"] / 1000.0
    sh_daemon = s1["selfhost_head_daemon_after"]["scalar"]["median_wall_ms"] / 1000.0
    sq_hot = s1["squid_hotsplice_daemon_after"]["scalar"]["median_wall_ms"] / 1000.0
    sq_comp = s1["squid_compile_watch_after"]["scalar"]["median_wall_ms"] / 1000.0

    sh_w64_0 = s2["selfhost_head_w64_O0_j8"]["after_unprof"]["median_wall_ms"] / 1000.0
    sh_w64_2 = s2["selfhost_head_w64_O2_j8"]["after_unprof"]["median_wall_ms"] / 1000.0
    sh_c0 = s2["selfhost_head_c_O0_j8"]["after_unprof"]["median_wall_ms"] / 1000.0
    sh_c2 = s2["selfhost_head_c_O2_j8"]["after_unprof"]["median_wall_ms"] / 1000.0
    sq_w64_0 = s2["squid_w64_O0_j8"]["after_unprof"]["median_wall_ms"] / 1000.0
    sq_c0 = s2["squid_c_O0_j8"]["after_unprof"]["median_wall_ms"] / 1000.0
    sq_c2 = s2["squid_c_O2_j8"]["after_unprof"]["median_wall_ms"] / 1000.0

    up_sh_cpu = up_chk["selfhost_upstream_v2026_5"]["median_cpu_s"]
    gw_sh_cpu = chk["selfhost_head_after_j1"]["median_cpu_s"]
    up_sq_cpu = up_chk["squid_upstream_v2026_5"]["median_cpu_s"]
    gw_sq_cpu = chk["squid_after_j1"]["median_cpu_s"]
    up_sh_rss = up_chk["selfhost_upstream_v2026_5"]["maxrss_mb"]
    gw_sh_rss = chk["selfhost_head_after_j1"]["maxrss_mb"]
    up_sq_rss = up_chk["squid_upstream_v2026_5"]["maxrss_mb"]
    gw_sq_rss = chk["squid_after_j1"]["maxrss_mb"]

    aot_o0 = aot["selfhost_aot_x64_O0"]["cold_median_ms"] / 1000.0
    aot_o2 = aot["selfhost_aot_x64_O2"]["cold_median_ms"] / 1000.0
    aot_w0 = aot["selfhost_aot_x64_O0"]["warm_cache_median_ms"] / 1000.0
    sh_cc_o0_cold = s3["legacy_selfhost_O0_8u"]["e2e_ms"] / 1000.0
    sh_cc_o0_1fn = s3["split_selfhost_O0"]["warm_1fn_edit"]["e2e_ms"] / 1000.0
    sh_cc_o2_cold = s3["legacy_selfhost_O2_8u"]["e2e_ms"] / 1000.0
    sh_cc_o2_w0 = s3["split_selfhost_O2"]["warm_zero_edit"]["e2e_ms"] / 1000.0
    sq_cc_o2_cold = s3["legacy_squid_O2_16u"]["e2e_ms"] / 1000.0
    sq_cc_o2_1fn = s3["split_squid_O2"]["warm_1fn_edit"]["e2e_ms"] / 1000.0
    sq_cc_o2_w0 = s3["split_squid_O2"]["warm_zero_edit"]["e2e_ms"] / 1000.0

    w, h = 1130, 532
    b: list[str] = []
    b.append(f'<text x="24" y="27" class="title">Large real-world Goose codebases: selfhost ({sh_k}k LOC) &amp; squid-lang ({sq_k}k LOC)</text>')
    b.append('<text x="24" y="44" class="subtitle">goosew HEAD b7da7ec (unprofiled Clang-23 -O2, --jobs 8, 100% SHA-256 bit-exact) vs upstream Goose v2026.5 &#xB7; lower is faster (2026-12-08)</text>')
    b.append('<line x1="564" y1="58" x2="564" y2="496" stroke="#e2e8f0" stroke-width="1"/>')

    # Left panel
    lx0, lx1 = 176.0, 466.0
    lmax = 3.0
    lscale = (lx1 - lx0) / lmax
    b.append('<text x="24" y="72" class="panel">goosew compile time (warm --watch/--daemon &amp; cold, --jobs 8)</text>')
    for tick in (0, 1, 2, 3):
        tx = lx0 + tick * lscale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="84" x2="{tx:.1f}" y2="372" stroke="{stroke}"{dash} stroke-width="1"/>')
        lbl = "0" if tick == 0 else f"{tick}s"
        b.append(f'<text x="{tx:.1f}" y="386" text-anchor="middle" class="tick">{lbl}</text>')
    b.append(f'<text x="{(lx0+lx1)/2:.1f}" y="400" text-anchor="middle" class="sublbl">Median wall time (seconds)</text>')

    def fmt_s(sec: float) -> str:
        return f"{sec * 1000:.1f} ms" if sec < 1.0 else f"{sec:.2f} s"

    left_rows = [
        (98, "selfhost warm", f"{sh_k}k LOC · hot-splice", [
            (sh_watch, "#10b981", f"{fmt_s(sh_watch)} (--watch · 21&#xD7; vs v2026.5-4)", True),
            (sh_daemon, "#34d399", f"{fmt_s(sh_daemon)} (--daemon · 1.7 ms 0-edit)", False),
        ]),
        (144, "squid-lang warm", f"{sq_k}k LOC · splice / cache", [
            (sq_hot, "#10b981", f"{fmt_s(sq_hot)} (hot-splice --daemon · 3.3 ms 0-edit)", True),
            (sq_comp, "#34d399", f"{fmt_s(sq_comp)} (compile.goose body cache)", False),
        ]),
        (194, "selfhost Wasm64", f"{sh_k}k LOC · cold -O0 / -O2", [
            (sh_w64_0, "#0f766e", f"{fmt_s(sh_w64_0)} (-O0)", False),
            (sh_w64_2, "#0d9488", f"{fmt_s(sh_w64_2)} (-O2)", True),
        ]),
        (240, "selfhost C emit", f"{sh_k}k LOC · cold -O0 / -O2", [
            (sh_c0, "#2563eb", f"{fmt_s(sh_c0)} (-O0)", False),
            (sh_c2, "#4f46e5", f"{fmt_s(sh_c2)} (-O2)", True),
        ]),
        (286, "squid-lang Wasm64", f"{sq_k}k LOC · cold -O0", [
            (sq_w64_0, "#0f766e", f"{fmt_s(sq_w64_0)} (13.6 MB)", True),
        ]),
        (332, "squid-lang C emit", f"{sq_k}k LOC · cold -O0 / -O2", [
            (sq_c0, "#2563eb", f"{fmt_s(sq_c0)} (-O0)", False),
            (sq_c2, "#4f46e5", f"{fmt_s(sq_c2)} (-O2)", True),
        ]),
    ]
    b.append('<line x1="24" y1="178" x2="548" y2="178" stroke="#f1f5f9" stroke-width="1"/>')
    for y, lbl, sub, bars in left_rows:
        if len(bars) == 1:
            b.append(f'<text x="{lx0 - 8:.1f}" y="{y + 2}" text-anchor="end" class="lbl">{esc(lbl)}</text>')
            b.append(f'<text x="{lx0 - 8:.1f}" y="{y + 14}" text-anchor="end" class="sublbl">{esc(sub)}</text>')
            val, col, txt, is_bold = bars[0]
            bw = max(val * lscale, 3.0)
            by = y - 3.5
            b.append(f'<rect x="{lx0:.1f}" y="{by:.1f}" width="{bw:.1f}" height="15.5" rx="2" fill="{col}"/>')
            cls = "valb" if is_bold else "val"
            b.append(f'<text x="{lx0 + bw + 6:.1f}" y="{by + 11.5:.1f}" class="{cls}">{txt}</text>')
        else:
            b.append(f'<text x="{lx0 - 8:.1f}" y="{y + 6}" text-anchor="end" class="lbl">{esc(lbl)}</text>')
            b.append(f'<text x="{lx0 - 8:.1f}" y="{y + 18}" text-anchor="end" class="sublbl">{esc(sub)}</text>')
            for j, (val, col, txt, is_bold) in enumerate(bars):
                by = y - 5 + j * 15.5
                bw = max(val * lscale, 3.0)
                b.append(f'<rect x="{lx0:.1f}" y="{by:.1f}" width="{bw:.1f}" height="13.5" rx="2" fill="{col}"/>')
                cls = "valb" if is_bold else "val"
                b.append(f'<text x="{lx0 + bw + 6:.1f}" y="{by + 10.5:.1f}" class="{cls}">{txt}</text>')

    b.append('<rect x="24" y="428" width="524" height="64" rx="6" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>')
    b.append('<text x="36" y="445" class="callout-title">Single-core --check CPU (wait4) vs upstream Goose v2026.5 (2026-12-07 ref):</text>')
    b.append(
        f'<text x="36" y="463" class="callout-body">&#x2022; selfhost ({sh_k}k LOC): '
        f'<tspan font-weight="700" fill="#0f766e">{gw_sh_cpu:.2f} s</tspan> vs '
        f'<tspan font-weight="700" fill="#b4533c">{up_sh_cpu:.2f} s</tspan> upstream '
        f'(<tspan font-weight="700" fill="#047857">{up_sh_cpu/gw_sh_cpu:.1f}&#xD7; faster</tspan> &#xB7; {gw_sh_rss:.0f} vs {up_sh_rss:.0f} MB RSS)</text>'
    )
    b.append(
        f'<text x="36" y="481" class="callout-body">&#x2022; squid-lang ({sq_k}k LOC): '
        f'<tspan font-weight="700" fill="#0f766e">{gw_sq_cpu:.2f} s</tspan> vs '
        f'<tspan font-weight="700" fill="#b4533c">{up_sq_cpu:.2f} s</tspan> upstream '
        f'(<tspan font-weight="700" fill="#047857">{up_sq_cpu/gw_sq_cpu:.1f}&#xD7; faster</tspan> &#xB7; {gw_sq_rss:,.0f} vs {up_sq_rss:,.0f} MB RSS)</text>'
    )

    # Right panel
    rx0, rx1 = 724.0, 960.0
    rmax = 20.0
    rscale = (rx1 - rx0) / rmax
    b.append('<text x="584" y="72" class="panel">Native binary builds: wtime-aot &amp; incremental --c-split-dir Clang</text>')
    for tick in (0, 5, 10, 15, 20):
        tx = rx0 + tick * rscale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="84" x2="{tx:.1f}" y2="372" stroke="{stroke}"{dash} stroke-width="1"/>')
        lbl = "0" if tick == 0 else f"{tick}s"
        b.append(f'<text x="{tx:.1f}" y="386" text-anchor="middle" class="tick">{lbl}</text>')
    b.append(f'<text x="{(rx0+rx1)/2:.1f}" y="400" text-anchor="middle" class="sublbl">End-to-end median wall time (seconds)</text>')

    right_rows = [
        (98, "selfhost wtime-aot", f"{sh_k}k LOC · zero Clang, e2e", [
            (aot_o0, "#0f766e", f"{aot_o0:.2f} s (-O0 cold) / {aot_w0*1000:.0f} ms cache", True, ""),
            (aot_o2, "#14b8a6", f"{aot_o2:.2f} s (-O2 cold ELF)", True, ""),
        ]),
        (158, "selfhost Clang -O0", "8u cold vs --c-split-dir 1-fn", [
            (sh_cc_o0_cold, "#94a3b8", f"{sh_cc_o0_cold:.2f} s (8u cold)", False, ""),
            (sh_cc_o0_1fn, "#2563eb", f"{sh_cc_o0_1fn:.2f} s (1-fn, 57/58 hits)", True, f"({sh_cc_o0_cold/sh_cc_o0_1fn:.1f}&#xD7;)"),
        ]),
        (218, "selfhost Clang -O2", "8u cold vs --c-split-dir warm", [
            (sh_cc_o2_cold, "#94a3b8", f"{sh_cc_o2_cold:.2f} s (8u cold)", False, ""),
            (sh_cc_o2_w0, "#4f46e5", f"{sh_cc_o2_w0:.2f} s (warm 0-edit, 58/58)", True, f"({sh_cc_o2_cold/sh_cc_o2_w0:.1f}&#xD7;)"),
        ]),
        (282, "squid-lang Clang -O2", "16u cold vs --c-split-dir (66u)", [
            (sq_cc_o2_cold, "#94a3b8", f"{sq_cc_o2_cold:.2f} s (16u cold)", False, ""),
            (sq_cc_o2_1fn, "#4f46e5", f"{sq_cc_o2_1fn:.2f} s (1-fn, 64/66 hits)", True, f"({sq_cc_o2_cold/sq_cc_o2_1fn:.1f}&#xD7;)"),
            (sq_cc_o2_w0, "#2563eb", f"{sq_cc_o2_w0:.2f} s (warm 0-edit)", True, f"({sq_cc_o2_cold/sq_cc_o2_w0:.1f}&#xD7;)"),
        ]),
    ]
    b.append('<line x1="584" y1="142" x2="1106" y2="142" stroke="#f1f5f9" stroke-width="1"/>')
    b.append('<line x1="584" y1="264" x2="1106" y2="264" stroke="#f1f5f9" stroke-width="1"/>')

    for y, lbl, sub, bars in right_rows:
        b.append(f'<text x="{rx0 - 8:.1f}" y="{y + 6}" text-anchor="end" class="lbl">{esc(lbl)}</text>')
        b.append(f'<text x="{rx0 - 8:.1f}" y="{y + 18}" text-anchor="end" class="sublbl">{esc(sub)}</text>')
        for j, (val, col, txt, is_bold, badge) in enumerate(bars):
            by = y - 5 + j * 16.5
            bw = max(val * rscale, 3.0)
            b.append(f'<rect x="{rx0:.1f}" y="{by:.1f}" width="{bw:.1f}" height="13.5" rx="2" fill="{col}"/>')
            cls = "valb" if is_bold else "val"
            b_str = f' <tspan class="badge">{badge}</tspan>' if badge else ""
            b.append(f'<text x="{rx0 + bw + 6:.1f}" y="{by + 10.5:.1f}" class="{cls}">{esc(txt)}{b_str}</text>')

    b.append('<rect x="584" y="428" width="522" height="64" rx="6" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>')
    b.append('<text x="596" y="445" class="callout-title">2026-12-08 campaign highlights (unprofiled monolithic Clang-23 -O2):</text>')
    b.append('<text x="596" y="463" class="callout-body">&#x2022; <tspan font-weight="700" fill="#0f766e">--daemon</tspan>: <tspan font-weight="700">1.7&#x2013;6.3 ms</tspan> (selfhost) &#xB7; <tspan font-weight="700">3.3&#x2013;11.2 ms</tspan> (squid) bit-exact</text>')
    b.append('<text x="596" y="481" class="callout-body">&#x2022; Cold lifetimes: <tspan font-weight="700" fill="#047857">&#x2212;18% to &#x2212;25%</tspan> (selfhost) &#xB7; <tspan font-weight="700" fill="#047857">&#x2212;75 MB RSS</tspan> (squid)</text>')

    b.append('<text x="24" y="518" class="foot">Sources: bench/results/2026-12-08/compile-speed-campaign/results.json &#xB7; Upstream v2026.5 check reference: 2026-12-07/v2026.5-benchmarks/large_codebases.json</text>')
    write_svg(
        "large_codebases.svg", w, h,
        f"Large real-world Goose codebases: selfhost ({sh_k}k LOC) and squid-lang ({sq_k}k LOC) incremental --watch/--daemon, cold Wasm64/C emit, zero-Clang wtime-aot, and --c-split-dir Clang builds.",
        b,
    )


if __name__ == "__main__":
    gen_campaign_incremental()
    gen_readme_overview()
    gen_large_codebases()
