#!/usr/bin/env python3
"""Generate the 4 crisp README SVG charts for goosew (HEAD 1926dd6) vs upstream Goose v2026.5 (2026-12-07).

All values are read directly from pinned 2026-12-07 JSON files in this directory:
  - ./dev_and_runtime.json
  - ./large_codebases.json
"""
from __future__ import annotations

import html
import json
import math
from pathlib import Path

DIR = Path(__file__).resolve().parent
DEV_RT = json.loads((DIR / "dev_and_runtime.json").read_text())
LARGE = json.loads((DIR / "large_codebases.json").read_text())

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


# =============================================================================
# 1. readme_overview.svg — Hero chart: Compiling the 77k-LOC compiler itself (-O2)
# =============================================================================
def gen_overview() -> None:
    cold = LARGE["suite3b_cold"]
    nat = LARGE["suite3c_native"]
    wu = LARGE["suite3a_watch"]
    sh_loc = LARGE["workloads"]["selfhost_loc"]
    sh_k = round(sh_loc / 1000)

    gw_wasm_s = cold["selfhost_wasm64_O2"]["unprof_median_wall_s"]
    gw_aot_s = nat["selfhost_aot_x64_O2"]["end_to_end_unprof_s"]
    gw_c_emit_s = cold["selfhost_c_O2"]["unprof_median_wall_s"]
    gw_cc_s = nat["selfhost_clang_O2_8u"]["median_total_wall_s"]
    gw_clang_e2e_s = nat["selfhost_clang_O2_8u"]["end_to_end_unprof_s"]
    up_c_emit_s = nat["selfhost_upstream_v2026_5_c_emit_O2"]["median_wall_s"]
    up_e2e_s = nat["selfhost_upstream_v2026_5_build_O2"]["median_wall_s"]
    up_cc_s = max(0.0, up_e2e_s - up_c_emit_s)
    sh_watch_ms = wu["selfhost_unprof"]["scalar"]["median_wall_ms"]

    r_wasm = up_e2e_s / gw_wasm_s
    r_aot = up_e2e_s / gw_aot_s
    r_clang = up_e2e_s / gw_clang_e2e_s

    w, h = 780, 362
    x0, x1 = 26.0, 676.0
    max_v = max(80.0, math.ceil(up_e2e_s / 20.0) * 20.0)
    scale = (x1 - x0) / max_v

    b: list[str] = []
    b.append(
        f'<text x="26" y="30" class="title" style="font-size:14.6px">'
        f'Self-compiling the {sh_k}k-LOC compiler (-O2): '
        f'{r_aot:.0f}&#xD7; faster native ELF &#xB7; {r_wasm:.0f}&#xD7; faster Wasm</text>'
    )
    b.append(
        f'<text x="26" y="49" class="subtitle">'
        f'End-to-end build of selfhost/main.goose ({sh_loc:,} LOC) &#xB7; --jobs 8, warm Clang runtime &#xB7; bit-exact verified (2026-12-07)</text>'
    )

    step = int(max_v // 4)
    for tick in range(0, int(max_v) + 1, step):
        tx = x0 + tick * scale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="68" x2="{tx:.1f}" y2="310" stroke="{stroke}"{dash} stroke-width="1"/>')
        lbl = "0" if tick == 0 else f"{tick} s"
        b.append(f'<text x="{tx:.1f}" y="326" text-anchor="middle" class="tick">{lbl}</text>')

    # Bar 1: goosew Direct Wasm64
    bw1 = max(gw_wasm_s * scale, 4.5)
    b.append('<text x="26" y="90" class="lbl" style="font-size:11.6px">goosew &#xB7; Direct Wasm64 (--jobs 8, unprofiled)</text>')
    b.append(f'<rect x="{x0:.1f}" y="98" width="{bw1:.1f}" height="22" rx="3" fill="#0f766e"/>')
    b.append(
        f'<text x="{x0 + bw1 + 8:.1f}" y="113" class="valt" style="font-size:11.6px">'
        f'{gw_wasm_s:.2f} s <tspan class="badge" style="font-size:10.6px">({r_wasm:.0f}&#xD7; faster)</tspan></text>'
    )

    # Bar 2: goosew + wtime-aot x64 (standalone native ELF, zero Clang)
    bw2 = max(gw_aot_s * scale, 5.5)
    b.append('<text x="26" y="148" class="lbl" style="font-size:11.6px">goosew &#xB7; wtime-aot x64 (standalone native ELF, zero Clang)</text>')
    b.append(f'<rect x="{x0:.1f}" y="156" width="{bw2:.1f}" height="22" rx="3" fill="#1e3a5f"/>')
    b.append(
        f'<text x="{x0 + bw2 + 8:.1f}" y="171" class="valn" style="font-size:11.6px">'
        f'{gw_aot_s:.2f} s <tspan class="badge" style="font-size:10.6px">({r_aot:.1f}&#xD7; faster native-to-native)</tspan></text>'
    )

    # Bar 3: goosew + split Clang 23 (8 units, native ELF)
    bw3_c = gw_c_emit_s * scale
    bw3 = gw_clang_e2e_s * scale
    b.append('<text x="26" y="206" class="lbl" style="font-size:11.6px">goosew &#xB7; Split Clang 23 (8 units, native ELF, cached runtime)</text>')
    b.append(f'<rect x="{x0:.1f}" y="214" width="{bw3:.1f}" height="22" rx="3" fill="#4f46e5"/>')
    b.append(f'<rect x="{x0:.1f}" y="214" width="{max(bw3_c, 3.0):.1f}" height="22" rx="2" fill="#312e81"/>')
    b.append(
        f'<text x="{x0 + bw3 + 8:.1f}" y="229" class="valb" style="font-size:11.6px; fill:#3730a3">'
        f'{gw_clang_e2e_s:.2f} s <tspan class="badge" style="font-size:10.6px">({r_clang:.1f}&#xD7; faster Clang-to-Clang)</tspan>'
        f'<tspan dx="5" class="sublbl" style="font-size:9.6px">&#xB7; {gw_c_emit_s:.2f} s C + {gw_cc_s:.2f} s Clang</tspan></text>'
    )

    # Bar 4: Upstream Goose v2026.5 native Clang 23 (warm runtime)
    bw4_c = up_c_emit_s * scale
    bw4_cc = up_cc_s * scale
    bw4 = up_e2e_s * scale
    b.append('<text x="26" y="264" class="lbl" style="font-size:11.6px">Upstream Goose v2026.5 &#xB7; native (Clang 23, warm runtime)</text>')
    b.append(f'<rect x="{x0:.1f}" y="272" width="{bw4:.1f}" height="22" rx="3" fill="#d97757"/>')
    b.append(f'<rect x="{x0:.1f}" y="272" width="{bw4_c:.1f}" height="22" rx="3" fill="#b4533c"/>')
    b.append(f'<line x1="{x0 + bw4_c:.1f}" y1="272" x2="{x0 + bw4_c:.1f}" y2="294" stroke="#ffffff" stroke-width="1.2"/>')
    b.append(f'<text x="{x0 + bw4_c / 2:.1f}" y="286.5" text-anchor="middle" style="font-size:9.6px; font-weight:600; fill:#ffffff">{up_c_emit_s:.1f} s C emit</text>')
    b.append(f'<text x="{x0 + bw4_c + bw4_cc / 2:.1f}" y="286.5" text-anchor="middle" style="font-size:9.6px; font-weight:600; fill:#ffffff">{up_cc_s:.1f} s Clang -O2</text>')
    b.append(f'<text x="{x0 + bw4 + 8:.1f}" y="287" class="valb" style="font-size:11.6px; fill:#7c2d12">{up_e2e_s:.2f} s</text>')

    b.append(
        f'<text x="26" y="348" class="foot">'
        f'Source: bench/results/2026-12-07/v2026.5-benchmarks/large_codebases.json &#xB7; '
        f'Resident --watch incremental rebuild (-O0 Wasm64): {sh_watch_ms:.0f} ms</text>'
    )

    write_svg(
        "readme_overview.svg", w, h,
        f"End-to-end -O2 self-compilation of the {sh_loc:,}-LOC Goose compiler (selfhost/main.goose): "
        f"{gw_wasm_s:.2f} s Direct Wasm64 ({r_wasm:.0f}x faster), {gw_aot_s:.2f} s zero-Clang wtime-aot x64 native ELF ({r_aot:.1f}x faster), "
        f"and {gw_clang_e2e_s:.2f} s split 8-unit Clang 23 ({r_clang:.1f}x faster) vs {up_e2e_s:.2f} s with upstream Goose v2026.5 native Clang.",
        b,
    )


# =============================================================================
# 2. everyday_dev_loop.svg — 8 everyday Goose examples at -O2 (3 bars per group)
# =============================================================================
def gen_everyday() -> None:
    s1 = DEV_RT["suite1_examples_build"]
    exs = ["squares", "sieve", "sudoku", "vm", "life", "tour", "maze", "sorting"]
    up_ms = [s1[e]["upstream_v2026_5_build_o2"]["median_wall_s"] * 1000.0 for e in exs]
    aot_ms = [s1[e]["goosew_unprof_aot_x64_o2"]["median_wall_s"] * 1000.0 for e in exs]
    gw_ms = [s1[e]["goosew_unprof_wasm_o2"]["median_wall_s"] * 1000.0 for e in exs]

    w, h = 1040, 426
    x0, x1 = 62, 1012
    y0, y1 = 88, 354
    max_y = max(225.0, math.ceil((max(up_ms) + 45.0) / 50.0) * 50.0)
    yscale = (y1 - y0) / max_y

    b: list[str] = []
    b.append('<text x="24" y="28" class="title">Everyday dev loop: compile to a runnable artifact (ms, lower is faster)</text>')
    b.append('<text x="24" y="46" class="subtitle">8 Goose examples at -O2 &#xB7; zero-Clang native ELF (wtime-aot x64) &amp; Direct Wasm vs upstream Clang 23 &#xB7; CPU 7, 5 alt rounds (2026-12-07)</text>')

    b.append('<rect x="24" y="59" width="11" height="10" rx="2" fill="#b4533c"/>')
    b.append('<text x="40" y="68" class="leg">Upstream Goose v2026.5 (native Clang 23, warm runtime)</text>')
    b.append('<rect x="372" y="59" width="11" height="10" rx="2" fill="#1e3a5f"/>')
    b.append('<text x="388" y="68" class="leg">goosew (wtime-aot x64, standalone ELF)</text>')
    b.append('<rect x="650" y="59" width="11" height="10" rx="2" fill="#0f766e"/>')
    b.append('<text x="666" y="68" class="leg">goosew (Direct Wasm, unprofiled)</text>')

    tick_step = 50
    for tick in range(0, int(max_y) + 1, tick_step):
        if tick > max_y - 10:
            continue
        ty = y1 - tick * yscale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{x0}" y1="{ty:.1f}" x2="{x1}" y2="{ty:.1f}" stroke="{stroke}"{dash} stroke-width="1"/>')
        b.append(f'<text x="{x0 - 8}" y="{ty + 3.5:.1f}" text-anchor="end" class="tick">{tick}</text>')
    b.append(f'<text x="20" y="{(y0 + y1)/2:.1f}" text-anchor="middle" transform="rotate(-90 20 {(y0 + y1)/2:.1f})" class="sublbl" style="font-size:10px">Milliseconds</text>')

    slot = (x1 - x0) / len(exs)
    bar_w = 24.0
    gap = 3.5
    group_w = 3 * bar_w + 2 * gap
    for i, ex in enumerate(exs):
        cx = x0 + (i + 0.5) * slot
        gx0 = cx - group_w / 2
        ux = gx0
        ax = gx0 + bar_w + gap
        wx = gx0 + 2 * (bar_w + gap)

        uh = up_ms[i] * yscale
        ah = aot_ms[i] * yscale
        wh = gw_ms[i] * yscale
        uy = y1 - uh
        ay = y1 - ah
        wy = y1 - wh

        r_aot = up_ms[i] / aot_ms[i]
        r_wasm = up_ms[i] / gw_ms[i]

        b.append(f'<rect x="{ux:.1f}" y="{uy:.1f}" width="{bar_w:.1f}" height="{uh:.1f}" rx="2.5" fill="#b4533c"/>')
        b.append(f'<text x="{ux + bar_w/2:.1f}" y="{uy - 4:.1f}" text-anchor="middle" class="val" style="font-size:8.6px">{up_ms[i]:.0f}</text>')

        b.append(f'<rect x="{ax:.1f}" y="{ay:.1f}" width="{bar_w:.1f}" height="{max(ah, 2.5):.1f}" rx="2.5" fill="#1e3a5f"/>')
        b.append(f'<text x="{ax + bar_w/2:.1f}" y="{ay - 4:.1f}" text-anchor="middle" class="valn" style="font-size:8.6px">{aot_ms[i]:.1f}</text>')

        b.append(f'<rect x="{wx:.1f}" y="{wy:.1f}" width="{bar_w:.1f}" height="{max(wh, 2.5):.1f}" rx="2.5" fill="#0f766e"/>')
        b.append(f'<text x="{wx + bar_w/2:.1f}" y="{wy - 4:.1f}" text-anchor="middle" class="valt" style="font-size:8.6px">{gw_ms[i]:.1f}</text>')

        by = max(y0 - 2.0, uy - 34.0)
        pill_w = 108.0
        b.append(f'<rect x="{cx - pill_w/2:.1f}" y="{by:.1f}" width="{pill_w:.1f}" height="17" rx="4" fill="#f1f5f9" stroke="#cbd5e1" stroke-width="0.8"/>')
        b.append(
            f'<text x="{cx:.1f}" y="{by + 11.8:.1f}" text-anchor="middle" class="valb" style="font-size:8.4px; fill:#1e3a5f">'
            f'{r_aot:.1f}&#xD7; ELF &#xB7; <tspan fill="#0f766e">{r_wasm:.0f}&#xD7; Wasm</tspan></text>'
        )

        b.append(f'<text x="{cx:.1f}" y="{y1 + 19}" text-anchor="middle" class="lbl" style="font-size:11px">{ex}</text>')

    b.append('<text x="24" y="410" class="foot">Source: bench/results/2026-12-07/v2026.5-benchmarks/dev_and_runtime.json &#xB7; All 8 native ELFs &amp; Wasm outputs verified bit-exact (values in ms)</text>')
    write_svg(
        "everyday_dev_loop.svg", w, h,
        "Everyday dev loop: goosew wtime-aot x64 native ELF and Direct Wasm vs upstream Goose v2026.5 build -O2 across 8 Goose examples.",
        b,
    )


# =============================================================================
# 3. large_codebases.svg — selfhost (77k LOC) & squid-lang (170k LOC)
# =============================================================================
def gen_large() -> None:
    wu = LARGE["suite3a_watch"]
    cold = LARGE["suite3b_cold"]
    nat = LARGE["suite3c_native"]
    chk = LARGE["suite3d_checks"]
    sh_loc = LARGE["workloads"]["selfhost_loc"]
    sq_loc = LARGE["workloads"]["squid_loc"]
    sh_k = round(sh_loc / 1000)
    sq_k = round(sq_loc / 1000)

    sh_watch_sc = wu["selfhost_unprof"]["scalar"]["median_wall_ms"] / 1000.0
    sh_watch_st = wu["selfhost_unprof"]["structural"]["median_wall_ms"] / 1000.0
    sq_watch_sc = wu["squid_unprof"]["scalar"]["median_wall_ms"] / 1000.0
    sq_watch_st = wu["squid_unprof"]["structural"]["median_wall_ms"] / 1000.0
    sq_reused = wu["squid_unprof"]["scalar"]["last_stats"]["reused_typed"]

    sh_w64_0 = cold["selfhost_wasm64_O0"]["unprof_median_wall_s"]
    sh_w64_2 = cold["selfhost_wasm64_O2"]["unprof_median_wall_s"]
    sh_c0 = cold["selfhost_c_O0"]["unprof_median_wall_s"]
    sh_c2 = cold["selfhost_c_O2"]["unprof_median_wall_s"]
    sq_w64_0 = cold["squid_wasm64_O0"]["unprof_median_wall_s"]
    sq_c0 = cold["squid_c_O0"]["unprof_median_wall_s"]
    sq_c2 = cold["squid_c_O2"]["unprof_median_wall_s"]

    up_sh_cpu = chk["selfhost_upstream_v2026_5"]["median_cpu_s"]
    gw_sh_cpu = chk["selfhost_goosew_unprof_j1"]["median_cpu_s"]
    up_sq_cpu = chk["squid_upstream_v2026_5"]["median_cpu_s"]
    gw_sq_cpu = chk["squid_goosew_unprof_j1"]["median_cpu_s"]
    up_sh_rss = chk["selfhost_upstream_v2026_5"]["maxrss_mb"]
    gw_sh_rss = chk["selfhost_goosew_unprof_j1"]["maxrss_mb"]
    up_sq_rss = chk["squid_upstream_v2026_5"]["maxrss_mb"]
    gw_sq_rss = chk["squid_goosew_unprof_j1"]["maxrss_mb"]

    sh_aot_o0 = nat["selfhost_aot_x64_O0"]["end_to_end_unprof_s"]
    sh_aot_o2 = nat["selfhost_aot_x64_O2"]["end_to_end_unprof_s"]
    sh_aot_arm = nat["selfhost_aot_aarch64_O0"]["end_to_end_unprof_s"]
    sh_cc_o0_1u = nat["selfhost_clang_O0_1u"]["median_total_wall_s"]
    sh_cc_o0_8u = nat["selfhost_clang_O0_8u"]["median_total_wall_s"]
    sh_cc_o2_8u = nat["selfhost_clang_O2_8u"]["median_total_wall_s"]
    sh_cc_o2_e2e = nat["selfhost_clang_O2_8u"]["end_to_end_unprof_s"]
    up_sh_e2e = nat["selfhost_upstream_v2026_5_build_O2"]["median_wall_s"]
    sq_cc_o0_16u = nat["squid_clang_O0_16u"]["median_total_wall_s"]
    sq_cc_o0_8u = nat["squid_clang_O0_8u"]["median_total_wall_s"]
    sq_cc_o2_16u = nat["squid_clang_O2_16u"]["median_total_wall_s"]

    w, h = 1120, 526
    b: list[str] = []
    b.append(f'<text x="24" y="27" class="title">Large real-world Goose codebases: selfhost ({sh_k}k LOC) &amp; squid-lang ({sq_k}k LOC)</text>')
    b.append('<text x="24" y="44" class="subtitle">goosew (unprofiled Clang-23 -O2, --jobs 8, 100% SHA-256 bit-exact across threads) vs upstream Goose v2026.5 &#xB7; lower is faster (2026-12-07)</text>')
    b.append('<line x1="560" y1="58" x2="560" y2="492" stroke="#e2e8f0" stroke-width="1"/>')

    # --- Left Panel: goosew compile times (incremental --watch & cold) ---
    lx0, lx1 = 172.0, 466.0
    lmax = max(4.0, math.ceil(max(sq_c0, sq_c2, sq_w64_0) * 1.15))
    lscale = (lx1 - lx0) / lmax
    b.append('<text x="24" y="72" class="panel">goosew compile time (incremental &amp; cold, --jobs 8)</text>')

    lticks = [i for i in range(0, int(lmax) + 1)]
    for tick in lticks:
        tx = lx0 + tick * lscale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="84" x2="{tx:.1f}" y2="372" stroke="{stroke}"{dash} stroke-width="1"/>')
        lbl = "0" if tick == 0 else f"{tick}s"
        b.append(f'<text x="{tx:.1f}" y="386" text-anchor="middle" class="tick">{lbl}</text>')
    b.append(f'<text x="{(lx0+lx1)/2:.1f}" y="400" text-anchor="middle" class="sublbl">Median wall time (seconds)</text>')

    def fmt_t(sec: float) -> str:
        return f"{sec * 1000:.0f} ms" if sec < 1.0 else f"{sec:.2f} s"

    left_rows = [
        (98, "selfhost --watch", f"{sh_k}k LOC · scalar / struct", [
            (sh_watch_sc, "#10b981", f"{fmt_t(sh_watch_sc)} (scalar)", True),
            (sh_watch_st, "#34d399", f"{fmt_t(sh_watch_st)} (struct)", False),
        ]),
        (144, "squid-lang --watch", f"{sq_k}k LOC · {sq_reused:,} reused", [
            (sq_watch_sc, "#10b981", f"{fmt_t(sq_watch_sc)} (scalar)", True),
            (sq_watch_st, "#34d399", f"{fmt_t(sq_watch_st)} (struct)", False),
        ]),
        (194, "selfhost Wasm64", f"{sh_k}k LOC · -O0 / -O2", [
            (sh_w64_0, "#0f766e", f"{fmt_t(sh_w64_0)} (-O0)", False),
            (sh_w64_2, "#0d9488", f"{fmt_t(sh_w64_2)} (-O2)", True),
        ]),
        (240, "selfhost C emit", f"{sh_k}k LOC · -O0 / -O2", [
            (sh_c0, "#2563eb", f"{fmt_t(sh_c0)} (-O0)", False),
            (sh_c2, "#4f46e5", f"{fmt_t(sh_c2)} (-O2)", True),
        ]),
        (286, "squid-lang Wasm64", f"{sq_k}k LOC · cold -O0", [
            (sq_w64_0, "#0f766e", f"{fmt_t(sq_w64_0)} (13.6 MB)", True),
        ]),
        (332, "squid-lang C emit", f"{sq_k}k LOC · -O0 / -O2", [
            (sq_c0, "#2563eb", f"{fmt_t(sq_c0)} (-O0)", False),
            (sq_c2, "#4f46e5", f"{fmt_t(sq_c2)} (-O2)", True),
        ]),
    ]
    b.append('<line x1="24" y1="178" x2="544" y2="178" stroke="#f1f5f9" stroke-width="1"/>')

    for y, lbl, sub, bars in left_rows:
        if len(bars) == 1:
            b.append(f'<text x="{lx0 - 8:.1f}" y="{y + 2}" text-anchor="end" class="lbl">{esc(lbl)}</text>')
            b.append(f'<text x="{lx0 - 8:.1f}" y="{y + 14}" text-anchor="end" class="sublbl">{esc(sub)}</text>')
            val, col, txt, is_bold = bars[0]
            bw = val * lscale
            by = y - 3.5
            b.append(f'<rect x="{lx0:.1f}" y="{by:.1f}" width="{bw:.1f}" height="15.5" rx="2" fill="{col}"/>')
            cls = "valb" if is_bold else "val"
            b.append(f'<text x="{lx0 + bw + 6:.1f}" y="{by + 11.5:.1f}" class="{cls}">{esc(txt)}</text>')
        else:
            b.append(f'<text x="{lx0 - 8:.1f}" y="{y + 6}" text-anchor="end" class="lbl">{esc(lbl)}</text>')
            b.append(f'<text x="{lx0 - 8:.1f}" y="{y + 18}" text-anchor="end" class="sublbl">{esc(sub)}</text>')
            for j, (val, col, txt, is_bold) in enumerate(bars):
                by = y - 5 + j * 15.5
                bw = val * lscale
                b.append(f'<rect x="{lx0:.1f}" y="{by:.1f}" width="{bw:.1f}" height="13.5" rx="2" fill="{col}"/>')
                cls = "valb" if is_bold else "val"
                b.append(f'<text x="{lx0 + bw + 6:.1f}" y="{by + 10.5:.1f}" class="{cls}">{esc(txt)}</text>')

    b.append('<rect x="24" y="408" width="10" height="9" rx="2" fill="#10b981"/>')
    b.append('<text x="38" y="416" class="leg">--watch incremental</text>')
    b.append('<rect x="164" y="408" width="10" height="9" rx="2" fill="#0f766e"/>')
    b.append('<text x="178" y="416" class="leg">Direct Wasm64</text>')
    b.append('<rect x="280" y="408" width="10" height="9" rx="2" fill="#2563eb"/>')
    b.append('<text x="294" y="416" class="leg">C emit -O0</text>')
    b.append('<rect x="376" y="408" width="10" height="9" rx="2" fill="#4f46e5"/>')
    b.append('<text x="390" y="416" class="leg">C emit -O2</text>')

    b.append('<rect x="24" y="428" width="520" height="62" rx="6" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>')
    b.append('<text x="36" y="445" class="callout-title">Paired single-core check vs upstream Goose v2026.5 (wait4 CPU time):</text>')
    b.append(
        f'<text x="36" y="463" class="callout-body">&#x2022; selfhost ({sh_k}k LOC): '
        f'<tspan font-weight="700" fill="#0f766e">{gw_sh_cpu:.2f} s</tspan> vs '
        f'<tspan font-weight="700" fill="#b4533c">{up_sh_cpu:.2f} s</tspan> upstream '
        f'(<tspan font-weight="700" fill="#047857">{up_sh_cpu/gw_sh_cpu:.1f}&#xD7; faster</tspan> &#xB7; {gw_sh_rss:.0f} vs {up_sh_rss:.0f} MB RSS)</text>'
    )
    b.append(
        f'<text x="36" y="480" class="callout-body">&#x2022; squid-lang ({sq_k}k LOC): '
        f'<tspan font-weight="700" fill="#0f766e">{gw_sq_cpu:.2f} s</tspan> vs '
        f'<tspan font-weight="700" fill="#b4533c">{up_sq_cpu:.2f} s</tspan> upstream '
        f'(<tspan font-weight="700" fill="#047857">{up_sq_cpu/gw_sq_cpu:.1f}&#xD7; faster</tspan> &#xB7; {gw_sq_rss:,.0f} vs {up_sq_rss:,.0f} MB RSS)</text>'
    )

    # --- Right Panel: Native binary builds ---
    rx0, rx1 = 716.0, 996.0
    rmax = max(20.0, math.ceil(sq_cc_o2_16u / 5.0) * 5.0)
    rscale = (rx1 - rx0) / rmax
    b.append('<text x="580" y="72" class="panel">Native binary builds: zero-Clang wtime-aot &amp; split Clang 23</text>')

    rstep = int(rmax // 4)
    for tick in range(0, int(rmax) + 1, rstep):
        tx = rx0 + tick * rscale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="84" x2="{tx:.1f}" y2="372" stroke="{stroke}"{dash} stroke-width="1"/>')
        lbl = "0" if tick == 0 else f"{tick}s"
        b.append(f'<text x="{tx:.1f}" y="386" text-anchor="middle" class="tick">{lbl}</text>')
    b.append(f'<text x="{(rx0+rx1)/2:.1f}" y="400" text-anchor="middle" class="sublbl">Median wall time (seconds)</text>')

    split_ratio = sh_cc_o0_1u / sh_cc_o0_8u
    right_rows = [
        (98, "selfhost wtime-aot", f"{sh_k}k LOC · zero Clang, e2e", [
            (sh_aot_o0, "#0f766e", f"{sh_aot_o0:.2f} s (-O0 x64 · {sh_aot_arm:.2f} s arm64)", True, ""),
            (sh_aot_o2, "#14b8a6", f"{sh_aot_o2:.2f} s (-O2 x64 ELF)", True, ""),
        ]),
        (154, "selfhost Clang -O0", f"{sh_k}k LOC · 8u split vs 1u", [
            (sh_cc_o0_1u, "#94a3b8", f"{sh_cc_o0_1u:.2f} s (monolithic 1 unit)", False, ""),
            (sh_cc_o0_8u, "#2563eb", f"{sh_cc_o0_8u:.2f} s (8 split units)", True, f"({split_ratio:.1f}&#xD7;)"),
        ]),
        (210, "selfhost Clang -O2", f"{sh_k}k LOC · 8 split units", [
            (sh_cc_o2_8u, "#4f46e5", f"{sh_cc_o2_8u:.2f} s (compile + link)", True, ""),
        ]),
        (264, "squid-lang Clang -O0", f"{sq_k}k LOC · split C units", [
            (sq_cc_o0_16u, "#2563eb", f"{sq_cc_o0_16u:.2f} s (16 units)", True, ""),
            (sq_cc_o0_8u, "#60a5fa", f"{sq_cc_o0_8u:.2f} s (8 units)", False, ""),
        ]),
        (320, "squid-lang Clang -O2", f"{sq_k}k LOC · 16 split units", [
            (sq_cc_o2_16u, "#4f46e5", f"{sq_cc_o2_16u:.2f} s", True, ""),
        ]),
    ]
    b.append('<line x1="580" y1="138" x2="1096" y2="138" stroke="#f1f5f9" stroke-width="1"/>')
    b.append('<line x1="580" y1="248" x2="1096" y2="248" stroke="#f1f5f9" stroke-width="1"/>')

    for y, lbl, sub, bars in right_rows:
        if len(bars) == 1:
            b.append(f'<text x="{rx0 - 8:.1f}" y="{y + 2}" text-anchor="end" class="lbl">{esc(lbl)}</text>')
            b.append(f'<text x="{rx0 - 8:.1f}" y="{y + 14}" text-anchor="end" class="sublbl">{esc(sub)}</text>')
            val, col, txt, is_bold, badge = bars[0]
            bw = val * rscale
            by = y - 3.5
            b.append(f'<rect x="{rx0:.1f}" y="{by:.1f}" width="{bw:.1f}" height="15.5" rx="2" fill="{col}"/>')
            cls = "valb" if is_bold else "val"
            b_str = f' <tspan class="badge">{badge}</tspan>' if badge else ""
            b.append(f'<text x="{rx0 + bw + 6:.1f}" y="{by + 11.5:.1f}" class="{cls}">{esc(txt)}{b_str}</text>')
        else:
            b.append(f'<text x="{rx0 - 8:.1f}" y="{y + 6}" text-anchor="end" class="lbl">{esc(lbl)}</text>')
            b.append(f'<text x="{rx0 - 8:.1f}" y="{y + 18}" text-anchor="end" class="sublbl">{esc(sub)}</text>')
            for j, (val, col, txt, is_bold, badge) in enumerate(bars):
                by = y - 5 + j * 15.5
                bw = val * rscale
                b.append(f'<rect x="{rx0:.1f}" y="{by:.1f}" width="{bw:.1f}" height="13.5" rx="2" fill="{col}"/>')
                cls = "valb" if is_bold else "val"
                b_str = f' <tspan class="badge">{badge}</tspan>' if badge else ""
                b.append(f'<text x="{rx0 + bw + 6:.1f}" y="{by + 10.5:.1f}" class="{cls}">{esc(txt)}{b_str}</text>')

    b.append('<rect x="580" y="408" width="10" height="9" rx="2" fill="#0f766e"/>')
    b.append('<text x="594" y="416" class="leg">wtime-aot ELF (e2e)</text>')
    b.append('<rect x="722" y="408" width="10" height="9" rx="2" fill="#2563eb"/>')
    b.append('<text x="736" y="416" class="leg">Split Clang -O0</text>')
    b.append('<rect x="838" y="408" width="10" height="9" rx="2" fill="#4f46e5"/>')
    b.append('<text x="852" y="416" class="leg">Split Clang -O2</text>')
    b.append('<rect x="952" y="408" width="10" height="9" rx="2" fill="#94a3b8"/>')
    b.append('<text x="966" y="416" class="leg">Monolithic 1u</text>')

    b.append('<rect x="580" y="428" width="516" height="62" rx="6" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>')
    b.append('<text x="592" y="445" class="callout-title">End-to-end native self-compile vs upstream Goose v2026.5 (-O2):</text>')
    b.append(
        f'<text x="592" y="463" class="callout-body">&#x2022; wtime-aot x64 ELF: '
        f'<tspan font-weight="700" fill="#0f766e">{sh_aot_o2:.2f} s</tspan> vs '
        f'<tspan font-weight="700" fill="#b4533c">{up_sh_e2e:.2f} s</tspan> upstream '
        f'(<tspan font-weight="700" fill="#047857">{up_sh_e2e/sh_aot_o2:.1f}&#xD7; faster</tspan> &#xB7; {sh_aot_o0:.2f} s at -O0).</text>'
    )
    b.append(
        f'<text x="592" y="480" class="callout-body">&#x2022; Split Clang 8u: '
        f'<tspan font-weight="700" fill="#4f46e5">{sh_cc_o2_e2e:.2f} s</tspan> e2e '
        f'(<tspan font-weight="700" fill="#047857">{up_sh_e2e/sh_cc_o2_e2e:.1f}&#xD7;</tspan> vs upstream; '
        f'<tspan font-weight="700" fill="#047857">{split_ratio:.1f}&#xD7;</tspan> vs 1u at -O0).</text>'
    )

    b.append('<text x="24" y="514" class="foot">Source: bench/results/2026-12-07/v2026.5-benchmarks/large_codebases.json &#xB7; Frozen selfhost@1926dd6 &amp; squid-lang@c5f37457</text>')

    write_svg(
        "large_codebases.svg", w, h,
        f"Large real-world Goose codebases (selfhost {sh_k}k LOC and squid-lang {sq_k}k LOC): goosew incremental watch, cold compile, upstream Goose v2026.5 check comparison, zero-Clang wtime-aot native ELF, and split Clang-23 C build times.",
        b,
    )


# =============================================================================
# 4. runtime_speed.svg — 6 production kernels vs upstream Goose v2026.5
# =============================================================================
def gen_runtime() -> None:
    s2 = DEV_RT["suite2_runtime"]
    exs = ["sorting", "life", "sudoku", "sieve", "maze"]
    series = [
        ("upstream_v2026_5_native_o2", "Upstream v2026.5 · Native -O2", "#b4533c"),
        ("goosew_native_o2", "goosew · Native Clang -O2", "#1e3a5f"),
        ("goosew_wtime_aot_x64", "goosew · wtime-aot x64 (zero-Clang)", "#0f766e"),
        ("goosew_wasmtime_cwasm", "goosew · Wasmtime (.cwasm)*", "#64748b"),
    ]

    all_ms = [s2[ex][k]["median_wall_s"] * 1000.0 for ex in exs for k, _, _ in series]
    max_ms = max(60.0, math.ceil((max(all_ms) + 8.0) / 15.0) * 15.0)

    w, h = 1040, 424
    b: list[str] = []
    b.append('<text x="24" y="28" class="title">Compiled program runtime at -O2: goosew vs upstream Goose v2026.5</text>')
    b.append('<text x="24" y="46" class="subtitle">CPU 7, 5 alternating rounds, 100% bit-exact output &#xB7; lower is faster (*Wasmtime in-process, others whole-process ELF &#xB7; 2026-12-07)</text>')

    leg_pos = [(24, 62), (280, 62), (510, 62), (790, 62)]
    for (lx, ly), (_, label, col) in zip(leg_pos, series):
        b.append(f'<rect x="{lx}" y="{ly - 8}" width="10" height="9" rx="2" fill="{col}"/>')
        b.append(f'<text x="{lx + 14}" y="{ly}" class="leg" style="font-size:9.6px">{esc(label)}</text>')

    lx0, lx1 = 62.0, 680.0
    y0, y1 = 104.0, 356.0
    yscale = (y1 - y0) / max_ms
    b.append('<text x="24" y="90" class="panel">5 Example programs (ms)</text>')

    tstep = int(max_ms // 4)
    for tick in range(0, int(max_ms) + 1, tstep):
        ty = y1 - tick * yscale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{lx0:.1f}" y1="{ty:.1f}" x2="{lx1:.1f}" y2="{ty:.1f}" stroke="{stroke}"{dash} stroke-width="1"/>')
        b.append(f'<text x="{lx0 - 8:.1f}" y="{ty + 3.5:.1f}" text-anchor="end" class="tick">{tick}</text>')
    b.append(f'<text x="20" y="{(y0+y1)/2:.1f}" text-anchor="middle" transform="rotate(-90 20 {(y0+y1)/2:.1f})" class="sublbl">Milliseconds</text>')

    slot = (lx1 - lx0) / len(exs)
    bw = 21.0
    bgap = 3.0
    group_w = 4 * bw + 3 * bgap
    for i, ex in enumerate(exs):
        gx0 = lx0 + i * slot + (slot - group_w) / 2
        for j, (key, _, col) in enumerate(series):
            val = s2[ex][key]["median_wall_s"] * 1000.0
            bh = val * yscale
            bx = gx0 + j * (bw + bgap)
            by = y1 - bh
            b.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{max(bh, 2.0):.1f}" rx="2" fill="{col}"/>')
            lbl_cls = "valb" if j in (1, 2) else "val"
            b.append(f'<text x="{bx + bw/2:.1f}" y="{by - 4:.1f}" text-anchor="middle" class="{lbl_cls}" style="font-size:8.4px; fill:{col if j==2 else ("#0f172a" if j==1 else "#475569")}">{val:.1f}</text>')
        b.append(f'<text x="{gx0 + group_w/2:.1f}" y="{y1 + 18}" text-anchor="middle" class="lbl" style="font-size:11px">{ex}</text>')

    b.append('<line x1="704" y1="78" x2="704" y2="388" stroke="#e2e8f0" stroke-width="1"/>')
    rx0, rx1 = 758.0, 1018.0
    mb = s2["mandelbrot"]
    max_s = max(3.0, math.ceil(max(mb[k]["median_wall_s"] for k, _, _ in series) * 2.0) / 2.0)
    rscale = (y1 - y0) / max_s
    b.append('<text x="720" y="90" class="panel">Mandelbrot 2048&#xD7;2048 (kernel clock, s)</text>')

    for idx in range(0, int(max_s * 2) + 1):
        tick = idx * 0.5
        ty = y1 - tick * rscale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{rx0:.1f}" y1="{ty:.1f}" x2="{rx1:.1f}" y2="{ty:.1f}" stroke="{stroke}"{dash} stroke-width="1"/>')
        b.append(f'<text x="{rx0 - 8:.1f}" y="{ty + 3.5:.1f}" text-anchor="end" class="tick">{tick:.1f}</text>')
    b.append(f'<text x="722" y="{(y0+y1)/2:.1f}" text-anchor="middle" transform="rotate(-90 722 {(y0+y1)/2:.1f})" class="sublbl">Seconds</text>')

    mb_labels = ["Upstream\nv2026.5", "goosew\nClang -O2", "goosew\nwtime x64", "goosew\nWasmtime"]
    mslot = (rx1 - rx0) / 4
    mbw = 40.0
    for j, ((key, _, col), mlbl) in enumerate(zip(series, mb_labels)):
        val = mb[key]["median_wall_s"]
        bh = val * rscale
        cx = rx0 + (j + 0.5) * mslot
        bx = cx - mbw / 2
        by = y1 - bh
        b.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{mbw:.1f}" height="{bh:.1f}" rx="2.5" fill="{col}"/>')
        b.append(f'<text x="{cx:.1f}" y="{by - 6:.1f}" text-anchor="middle" class="valb" style="font-size:9.5px; fill:{col if j==2 else "#0f172a"}">{val:.2f} s</text>')
        l1, l2 = mlbl.split("\n")
        b.append(f'<text x="{cx:.1f}" y="{y1 + 15}" text-anchor="middle" class="lbl" style="font-size:9.3px">{esc(l1)}</text>')
        b.append(f'<text x="{cx:.1f}" y="{y1 + 27}" text-anchor="middle" class="sublbl" style="font-size:8.8px">{esc(l2)}</text>')

    b.append('<text x="24" y="408" class="foot">Source: bench/results/2026-12-07/v2026.5-benchmarks/dev_and_runtime.json &#xB7; Mandelbrot strict IEEE-754 checksum 1038538536</text>')
    write_svg(
        "runtime_speed.svg", w, h,
        "Compiled program runtime at -O2: goosew Native Clang -O2, wtime-aot x64, and Wasmtime vs upstream Goose v2026.5 Native -O2 across 6 benchmarks.",
        b,
    )


if __name__ == "__main__":
    gen_overview()
    gen_everyday()
    gen_large()
    gen_runtime()
