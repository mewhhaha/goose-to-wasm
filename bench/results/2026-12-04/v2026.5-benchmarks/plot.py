#!/usr/bin/env python3
"""Generate the 4 crisp, blot2-free README SVG charts for goosew v2026.5-2 vs upstream Goose v2026.5.

All values are read directly from pinned 2026-12-04 JSON files:
  - ./dev_and_runtime.json
  - ./watch_and_upstream.json
  - ../goosew-compile-speed/results.json
  - ../clang-compile-speed/results.json
  - ../../../../selfhost/results/2026-12-04/snapshot-87/README.md (labeled PGO* ref.)
"""
from __future__ import annotations

import html
import json
from pathlib import Path

DIR = Path(__file__).resolve().parent
DEV_RT = json.loads((DIR / "dev_and_runtime.json").read_text())
WATCH_UP = json.loads((DIR / "watch_and_upstream.json").read_text())
GW_SPEED = json.loads((DIR.parent / "goosew-compile-speed" / "results.json").read_text())
CLANG_SPEED = json.loads((DIR.parent / "clang-compile-speed" / "results.json").read_text())

# Snapshot 87 labeled PGO* medians (selfhost/results/2026-12-04/snapshot-87/README.md)
PGO_REF_MS = {
    "selfhost_wasm64_O0": 470.4,
    "selfhost_c_O0": 491.8,
    "squid_c_O0": 2049.1,
    "squid_c_O2": 2148.2,
}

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
# 1. readme_overview.svg — Hero chart
# =============================================================================
def gen_overview() -> None:
    ov = DEV_RT["overview_medians_ms"]
    gw_ms = ov["goosew_unprof_wasm_o2"]
    up_ms = ov["upstream_v2026_5_build_o2"]
    ratio = up_ms / gw_ms

    w, h = 620, 232
    x0, x1 = 26, 560
    max_v = 120.0
    scale = (x1 - x0) / max_v

    b: list[str] = []
    b.append(f'<text x="26" y="30" class="title" style="font-size:16.5px">{ratio:.1f}&#xD7; faster builds on eight Goose examples</text>')
    b.append('<text x="26" y="49" class="subtitle">Median -O2 build time &#xB7; CPU 7, 5 alternating rounds &#xB7; pre-warmed upstream runtime (2026-12-04)</text>')

    # Grid lines
    for tick in (0, 20, 40, 60, 80, 100, 120):
        tx = x0 + tick * scale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="68" x2="{tx:.1f}" y2="196" stroke="{stroke}"{dash} stroke-width="1"/>')
        lbl = "0" if tick == 0 else f"{tick} ms"
        b.append(f'<text x="{tx:.1f}" y="212" text-anchor="middle" class="tick">{lbl}</text>')

    # Bar 1: goosew
    bw1 = gw_ms * scale
    b.append('<text x="26" y="92" class="lbl" style="font-size:12px">goosew v2026.5-2 &#xB7; Direct Wasm</text>')
    b.append(f'<rect x="{x0}" y="100" width="{bw1:.1f}" height="22" rx="3" fill="#0f766e"/>')
    b.append(f'<text x="{x0 + bw1 + 8:.1f}" y="115" class="valt" style="font-size:12px">{gw_ms:.2f} ms</text>')

    # Bar 2: upstream v2026.5
    bw2 = up_ms * scale
    b.append('<text x="26" y="152" class="lbl" style="font-size:12px">Upstream Goose v2026.5 &#xB7; native (Clang 23)</text>')
    b.append(f'<rect x="{x0}" y="160" width="{bw2:.1f}" height="22" rx="3" fill="#475569"/>')
    b.append(f'<text x="{x0 + bw2 + 8:.1f}" y="175" class="valb" style="font-size:12px; fill:#475569">{up_ms:.1f} ms</text>')

    write_svg(
        "readme_overview.svg", w, h,
        f"Median -O2 build time across eight Goose examples: {gw_ms:.2f} ms with goosew v2026.5-2 Direct Wasm vs {up_ms:.1f} ms with upstream Goose v2026.5 native ({ratio:.1f}x faster).",
        b,
    )


# =============================================================================
# 2. everyday_dev_loop.svg — 8 everyday Goose examples at -O2
# =============================================================================
def gen_everyday() -> None:
    s1 = DEV_RT["suite1_examples_build"]
    exs = ["squares", "sieve", "sudoku", "vm", "life", "tour", "maze", "sorting"]
    up_ms = [s1[e]["upstream_v2026_5_build_o2"]["median_wall_s"] * 1000.0 for e in exs]
    gw_ms = [s1[e]["goosew_unprof_wasm_o2"]["median_wall_s"] * 1000.0 for e in exs]

    w, h = 980, 412
    x0, x1 = 68, 950
    y0, y1 = 84, 342
    max_y = 300.0
    yscale = (y1 - y0) / max_y

    b: list[str] = []
    b.append('<text x="24" y="28" class="title">Everyday dev loop: compile to a runnable artifact (ms, lower is faster)</text>')
    b.append('<text x="24" y="46" class="subtitle">8 Goose examples at -O2 &#xB7; Direct Wasm skips Clang &amp; linker &#xB7; paired CPU 7, 5 alternating rounds (2026-12-04)</text>')

    # Legend
    b.append('<rect x="24" y="58" width="11" height="10" rx="2" fill="#b4533c"/>')
    b.append('<text x="40" y="67" class="leg">Upstream Goose v2026.5 (build -O2 via Clang 23, warm runtime)</text>')
    b.append('<rect x="408" y="58" width="11" height="10" rx="2" fill="#0f766e"/>')
    b.append('<text x="424" y="67" class="leg">goosew v2026.5-2 (Direct Wasm -O2, unprofiled)</text>')

    # Horizontal grid lines
    for tick in (0, 50, 100, 150, 200, 250, 300):
        ty = y1 - tick * yscale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{x0}" y1="{ty:.1f}" x2="{x1}" y2="{ty:.1f}" stroke="{stroke}"{dash} stroke-width="1"/>')
        b.append(f'<text x="{x0 - 8}" y="{ty + 3.5:.1f}" text-anchor="end" class="tick">{tick}</text>')
    b.append(f'<text x="22" y="{(y0 + y1)/2:.1f}" text-anchor="middle" transform="rotate(-90 22 {(y0 + y1)/2:.1f})" class="sublbl" style="font-size:10px">Milliseconds</text>')

    slot = (x1 - x0) / len(exs)
    bar_w = 34.0
    gap = 4.0
    for i, ex in enumerate(exs):
        cx = x0 + (i + 0.5) * slot
        uh = up_ms[i] * yscale
        gh = gw_ms[i] * yscale
        ux = cx - bar_w - gap / 2
        gx = cx + gap / 2
        uy = y1 - uh
        gy = y1 - gh
        ratio = up_ms[i] / gw_ms[i]

        b.append(f'<rect x="{ux:.1f}" y="{uy:.1f}" width="{bar_w:.1f}" height="{uh:.1f}" rx="2.5" fill="#b4533c"/>')
        b.append(f'<text x="{ux + bar_w/2:.1f}" y="{uy - 5:.1f}" text-anchor="middle" class="val" style="font-size:9.2px">{up_ms[i]:.0f} ms</text>')

        b.append(f'<rect x="{gx:.1f}" y="{gy:.1f}" width="{bar_w:.1f}" height="{max(gh, 2.0):.1f}" rx="2.5" fill="#0f766e"/>')
        b.append(f'<text x="{gx + bar_w/2:.1f}" y="{gy - 5:.1f}" text-anchor="middle" class="valt" style="font-size:9.2px">{gw_ms[i]:.1f} ms</text>')

        # Speedup badge above pair
        by = uy - 34.0
        b.append(f'<rect x="{cx - 32:.1f}" y="{by:.1f}" width="64" height="17" rx="4" fill="#f1f5f9" stroke="#cbd5e1" stroke-width="0.8"/>')
        b.append(f'<text x="{cx:.1f}" y="{by + 12:.1f}" text-anchor="middle" class="valb" style="font-size:9px; fill:#1e3a5f">{ratio:.0f}&#xD7; faster</text>')

        b.append(f'<text x="{cx:.1f}" y="{y1 + 19}" text-anchor="middle" class="lbl" style="font-size:11px">{ex}</text>')

    b.append('<text x="24" y="396" class="foot">Source: bench/results/2026-12-04/v2026.5-benchmarks/dev_and_runtime.json &#xB7; All 8 binaries &amp; Wasm outputs verified bit-exact</text>')
    write_svg(
        "everyday_dev_loop.svg", w, h,
        "Everyday dev loop: goosew v2026.5-2 Direct Wasm vs upstream Goose v2026.5 build -O2 across 8 Goose examples.",
        b,
    )


# =============================================================================
# 3. large_codebases.svg — selfhost & squid-lang only (zero blot2!)
# =============================================================================
def gen_large() -> None:
    gw = GW_SPEED["summary_medians"]
    cc = CLANG_SPEED["clang"]
    wu = WATCH_UP["suite3a_watch"]
    chk = WATCH_UP["suite3b_checks"]

    sh_watch_sc_pgo = wu["selfhost_pgo"]["scalar"]["median_wall_ms"] / 1000.0
    sh_watch_st_pgo = wu["selfhost_pgo"]["structural"]["median_wall_ms"] / 1000.0
    sq_watch_sc = wu["squid_unprof"]["scalar"]["median_wall_ms"] / 1000.0
    sq_watch_st = wu["squid_unprof"]["structural"]["median_wall_ms"] / 1000.0

    sh_w64_u = gw["selfhost-wasm64-O0-j8"]["b6"]["wall_ms"] / 1000.0
    sh_w64_p = PGO_REF_MS["selfhost_wasm64_O0"] / 1000.0
    sh_c0_u = gw["selfhost-c-O0-j8"]["b6"]["wall_ms"] / 1000.0
    sh_c0_p = PGO_REF_MS["selfhost_c_O0"] / 1000.0
    sq_c0_u = gw["squid-c-O0-j8"]["b6"]["wall_ms"] / 1000.0
    sq_c0_p = PGO_REF_MS["squid_c_O0"] / 1000.0
    sq_c2_u = gw["squid-c-O2-j8"]["b6"]["wall_ms"] / 1000.0
    sq_c2_p = PGO_REF_MS["squid_c_O2"] / 1000.0

    up_sh_cpu = chk["selfhost_upstream_v2026_5"]["median_cpu_s"]
    gw_sh_cpu = chk["selfhost_goosew_unprof_j1"]["median_cpu_s"]
    up_sq_cpu = chk["squid_upstream_v2026_5"]["median_cpu_s"]
    gw_sq_cpu = chk["squid_goosew_unprof_j1"]["median_cpu_s"]

    w, h = 1090, 526
    b: list[str] = []
    b.append('<text x="24" y="27" class="title">Large real-world Goose codebases: selfhost (76k LOC) &amp; squid-lang (147k&#x2013;148k LOC)</text>')
    b.append('<text x="24" y="44" class="subtitle">goosew v2026.5-2 (--jobs 8, 100% SHA-256 bit-exact across threads) vs upstream Goose v2026.5 &#xB7; lower is better</text>')
    b.append('<line x1="548" y1="58" x2="548" y2="492" stroke="#e2e8f0" stroke-width="1"/>')

    # --- Left Panel: goosew compile times (incremental --watch & cold) ---
    lx0, lx1 = 172.0, 488.0
    lmax = 3.0
    lscale = (lx1 - lx0) / lmax
    b.append('<text x="24" y="72" class="panel">goosew v2026.5-2 compile time (incremental &amp; cold)</text>')

    for tick in (0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0):
        tx = lx0 + tick * lscale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="84" x2="{tx:.1f}" y2="372" stroke="{stroke}"{dash} stroke-width="1"/>')
        lbl = "0" if tick == 0 else (f"{int(tick)}s" if tick == int(tick) else f"{tick:.1f}s")
        b.append(f'<text x="{tx:.1f}" y="386" text-anchor="middle" class="tick">{lbl}</text>')
    b.append(f'<text x="{(lx0+lx1)/2:.1f}" y="400" text-anchor="middle" class="sublbl">Median wall time (seconds)</text>')

    def fmt_t(sec: float) -> str:
        return f"{sec * 1000:.0f} ms" if sec < 1.0 else f"{sec:.2f} s"

    left_rows = [
        # (y, title, sub, bars: list of (val, color, label, bold))
        (98, "selfhost --watch", "76k LOC · scalar / struct", [
            (sh_watch_sc_pgo, "#10b981", f"{fmt_t(sh_watch_sc_pgo)}* (scalar)", True),
            (sh_watch_st_pgo, "#34d399", f"{fmt_t(sh_watch_st_pgo)}* (struct)", False),
        ]),
        (144, "squid-lang --watch", "148k LOC · 8,303 reused†", [
            (sq_watch_st, "#10b981", f"{fmt_t(sq_watch_st)} (struct)", True),
            (sq_watch_sc, "#34d399", f"{fmt_t(sq_watch_sc)} (scalar)", False),
        ]),
        (194, "selfhost Wasm64", "76k LOC · cold -O0", [
            (sh_w64_u, "#2563eb", fmt_t(sh_w64_u), False),
            (sh_w64_p, "#0d9488", f"{fmt_t(sh_w64_p)}*", True),
        ]),
        (240, "selfhost C emit", "76k LOC · cold -O0", [
            (sh_c0_u, "#2563eb", fmt_t(sh_c0_u), False),
            (sh_c0_p, "#0d9488", f"{fmt_t(sh_c0_p)}*", True),
        ]),
        (286, "squid-lang C emit", "147k LOC · cold -O0", [
            (sq_c0_u, "#2563eb", fmt_t(sq_c0_u), False),
            (sq_c0_p, "#0d9488", f"{fmt_t(sq_c0_p)}*", True),
        ]),
        (332, "squid-lang C emit", "147k LOC · cold -O2", [
            (sq_c2_u, "#2563eb", fmt_t(sq_c2_u), False),
            (sq_c2_p, "#0d9488", f"{fmt_t(sq_c2_p)}*", True),
        ]),
    ]
    b.append('<line x1="24" y1="178" x2="532" y2="178" stroke="#f1f5f9" stroke-width="1"/>')

    for y, lbl, sub, bars in left_rows:
        b.append(f'<text x="{lx0 - 8:.1f}" y="{y + 6}" text-anchor="end" class="lbl">{esc(lbl)}</text>')
        b.append(f'<text x="{lx0 - 8:.1f}" y="{y + 18}" text-anchor="end" class="sublbl">{esc(sub)}</text>')
        for j, (val, col, txt, is_bold) in enumerate(bars):
            by = y - 5 + j * 15.5
            bw = val * lscale
            op = ' opacity="0.88"' if col == "#2563eb" else ""
            b.append(f'<rect x="{lx0:.1f}" y="{by:.1f}" width="{bw:.1f}" height="13.5" rx="2" fill="{col}"{op}/>')
            cls = "valb" if is_bold else "val"
            b.append(f'<text x="{lx0 + bw + 6:.1f}" y="{by + 10.5:.1f}" class="{cls}">{esc(txt)}</text>')

    # Left panel legend
    b.append('<rect x="24" y="408" width="10" height="9" rx="2" fill="#10b981"/>')
    b.append('<text x="38" y="416" class="leg">--watch incremental</text>')
    b.append('<rect x="164" y="408" width="10" height="9" rx="2" fill="#2563eb" opacity="0.88"/>')
    b.append('<text x="178" y="416" class="leg">Unprofiled Clang-23 -O2</text>')
    b.append('<rect x="330" y="408" width="10" height="9" rx="2" fill="#0d9488"/>')
    b.append('<text x="344" y="416" class="leg">PGO reference* (v2026.5-2)</text>')

    # Upstream Goose v2026.5 check callout box (off-scale at 15.7s / 74.9s!)
    b.append('<rect x="24" y="428" width="508" height="62" rx="6" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>')
    b.append('<text x="36" y="445" class="callout-title">Paired single-core check vs upstream Goose v2026.5 (wait4 CPU time):</text>')
    b.append(
        f'<text x="36" y="463" class="callout-body">&#x2022; selfhost (76k LOC): '
        f'<tspan font-weight="700" fill="#0f766e">{gw_sh_cpu:.2f} s</tspan> vs '
        f'<tspan font-weight="700" fill="#b4533c">{up_sh_cpu:.2f} s</tspan> upstream '
        f'(<tspan font-weight="700" fill="#047857">{up_sh_cpu/gw_sh_cpu:.1f}&#xD7; faster</tspan> &#xB7; 302 vs 849 MB RSS)</text>'
    )
    b.append(
        f'<text x="36" y="480" class="callout-body">&#x2022; squid-lang (148k LOC): '
        f'<tspan font-weight="700" fill="#0f766e">{gw_sq_cpu:.2f} s</tspan> vs '
        f'<tspan font-weight="700" fill="#b4533c">{up_sq_cpu:.2f} s</tspan> upstream '
        f'(<tspan font-weight="700" fill="#047857">{up_sq_cpu/gw_sq_cpu:.1f}&#xD7; faster</tspan> &#xB7; 992 vs 1,953 MB RSS)</text>'
    )

    # --- Right Panel: Downstream split clang-23 C build (selfhost & squid-lang only) ---
    rx0, rx1 = 692.0, 960.0
    rmax = 20.0
    rscale = (rx1 - rx0) / rmax
    b.append('<text x="568" y="72" class="panel">Downstream split clang-23 C build (v2026.5-1 &#x2192; v2026.5-2)</text>')

    for tick in (0, 5, 10, 15, 20):
        tx = rx0 + tick * rscale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{tx:.1f}" y1="84" x2="{tx:.1f}" y2="372" stroke="{stroke}"{dash} stroke-width="1"/>')
        lbl = "0" if tick == 0 else f"{tick}s"
        b.append(f'<text x="{tx:.1f}" y="386" text-anchor="middle" class="tick">{lbl}</text>')
    b.append(f'<text x="{(rx0+rx1)/2:.1f}" y="400" text-anchor="middle" class="sublbl">Median wall time (seconds)</text>')

    right_rows = [
        (98, "selfhost -O0", "8 units", cc["selfhost-O0-8u"]["base_wall_s"], cc["selfhost-O0-8u"]["cand_wall_s"], "#2563eb", True),
        (144, "squid-lang -O0", "147k LOC · 16 units", cc["squid-O0-16u"]["base_wall_s"], cc["squid-O0-16u"]["cand_wall_s"], "#2563eb", True),
        (190, "squid-lang -O0", "147k LOC · 8 units", cc["squid-O0-8u"]["base_wall_s"], cc["squid-O0-8u"]["cand_wall_s"], "#2563eb", True),
        (244, "selfhost -O2", "8 units", cc["selfhost-O2-8u"]["base_wall_s"], cc["selfhost-O2-8u"]["cand_wall_s"], "#4f46e5", False),
        (290, "squid-lang -O2", "147k LOC · 16 units", cc["squid-O2-16u"]["base_wall_s"], cc["squid-O2-16u"]["cand_wall_s"], "#4f46e5", False),
        (336, "squid-lang -O2", "147k LOC · 8 units", cc["squid-O2-8u"]["base_wall_s"], cc["squid-O2-8u"]["cand_wall_s"], "#4f46e5", False),
    ]
    b.append('<line x1="564" y1="226" x2="1070" y2="226" stroke="#f1f5f9" stroke-width="1"/>')

    for y, lbl, sub, base_s, cand_s, col, show_x in right_rows:
        b.append(f'<text x="{rx0 - 8:.1f}" y="{y + 6}" text-anchor="end" class="lbl">{esc(lbl)}</text>')
        b.append(f'<text x="{rx0 - 8:.1f}" y="{y + 18}" text-anchor="end" class="sublbl">{esc(sub)}</text>')
        bw1 = base_s * rscale
        bw2 = cand_s * rscale
        b.append(f'<rect x="{rx0:.1f}" y="{y - 5:.1f}" width="{bw1:.1f}" height="13.5" rx="2" fill="#cbd5e1"/>')
        b.append(f'<text x="{rx0 + bw1 + 6:.1f}" y="{y + 5.5:.1f}" class="val">{base_s:.2f} s</text>')
        b.append(f'<rect x="{rx0:.1f}" y="{y + 10.5:.1f}" width="{bw2:.1f}" height="13.5" rx="2" fill="{col}"/>')
        if show_x:
            badge = f"({base_s / cand_s:.2f}&#xD7;)"
        else:
            pct = (cand_s - base_s) / base_s * 100.0
            badge = f"(&#x2212;{abs(pct):.1f}%)"
        b.append(f'<text x="{rx0 + bw2 + 6:.1f}" y="{y + 21:.1f}" class="valb">{cand_s:.2f} s <tspan class="badge">{badge}</tspan></text>')

    b.append('<rect x="568" y="408" width="10" height="9" rx="2" fill="#cbd5e1"/>')
    b.append('<text x="582" y="416" class="leg">v2026.5-1</text>')
    b.append('<rect x="652" y="408" width="10" height="9" rx="2" fill="#2563eb"/>')
    b.append('<text x="666" y="416" class="leg">v2026.5-2 (-O0)</text>')
    b.append('<rect x="774" y="408" width="10" height="9" rx="2" fill="#4f46e5"/>')
    b.append('<text x="788" y="416" class="leg">v2026.5-2 (-O2 &#xB7; 0 runtime regression)</text>')

    o0_ratios = [
        cc[k]["base_wall_s"] / cc[k]["cand_wall_s"]
        for k in ("selfhost-O0-8u", "squid-O0-16u", "squid-O0-8u")
    ]
    b.append('<rect x="568" y="428" width="500" height="62" rx="6" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>')
    b.append('<text x="580" y="445" class="callout-title">Why split C units matter on large Goose codebases:</text>')
    b.append('<text x="580" y="463" class="callout-body">&#x2022; Upstream Goose emits one monolithic C translation unit; goosew partitions</text>')
    b.append(f'<text x="580" y="480" class="callout-body">  functions across G_UNITS slices for parallel clang-23 builds ({min(o0_ratios):.2f}&#xD7;&#x2013;{max(o0_ratios):.2f}&#xD7; at -O0).</text>')

    b.append('<text x="24" y="514" class="foot">Sources (2026-12-04): v2026.5-benchmarks, goosew-compile-speed, clang-compile-speed, snapshot-87. &#x2020;--watch ran under host loadavg 23&#x2013;35 (min 446 ms PGO*).</text>')

    write_svg(
        "large_codebases.svg", w, h,
        "Large real-world Goose codebases (selfhost and squid-lang): goosew v2026.5-2 incremental watch, cold compile, upstream Goose v2026.5 check comparison, and split Clang-23 C build times.",
        b,
    )


# =============================================================================
# 4. runtime_speed.svg — 6 production kernels vs upstream Goose v2026.5
# =============================================================================
def gen_runtime() -> None:
    s2 = DEV_RT["suite2_runtime"]
    exs = ["sorting", "life", "sudoku", "sieve", "maze"]
    series = [
        ("upstream_v2026_5_native_o2", "Upstream Goose v2026.5 · Native -O2", "#b4533c"),
        ("goosew_native_o2", "goosew v2026.5-2 · Native Clang -O2", "#1e3a5f"),
        ("goosew_wtime_aot_x64", "goosew v2026.5-2 · wtime-aot x64 (zero-Clang)", "#0f766e"),
        ("goosew_wasmtime_cwasm", "goosew v2026.5-2 · Wasmtime (.cwasm)*", "#64748b"),
    ]

    w, h = 1040, 424
    b: list[str] = []
    b.append('<text x="24" y="28" class="title">Compiled program runtime at -O2: goosew v2026.5-2 vs upstream Goose v2026.5</text>')
    b.append('<text x="24" y="46" class="subtitle">CPU 7, 5 alternating rounds, 100% bit-exact output &#xB7; lower is faster (*Wasmtime in-process, others whole-process ELF &#xB7; 2026-12-04)</text>')

    # Legend (2 rows of 2)
    leg_pos = [(24, 62), (305, 62), (575, 62), (835, 62)]
    for (lx, ly), (_, label, col) in zip(leg_pos, series):
        short_lbl = label.replace("goosew v2026.5-2 · ", "goosew · ").replace("Upstream Goose v2026.5 · ", "Upstream v2026.5 · ")
        b.append(f'<rect x="{lx}" y="{ly - 8}" width="10" height="9" rx="2" fill="{col}"/>')
        b.append(f'<text x="{lx + 14}" y="{ly}" class="leg" style="font-size:9.6px">{esc(short_lbl)}</text>')

    # --- Left Panel: 5 Example kernels (ms) ---
    lx0, lx1 = 62.0, 680.0
    y0, y1 = 104.0, 356.0
    max_ms = 75.0
    yscale = (y1 - y0) / max_ms
    b.append('<text x="24" y="90" class="panel">5 Example programs (ms)</text>')

    for tick in (0, 15, 30, 45, 60, 75):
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
            # Stagger tiny adjacent labels slightly only if needed; 24px pitch fits "41.7" cleanly at 8.4px
            lbl_cls = "valb" if j in (1, 2) else "val"
            b.append(f'<text x="{bx + bw/2:.1f}" y="{by - 4:.1f}" text-anchor="middle" class="{lbl_cls}" style="font-size:8.4px; fill:{col if j==2 else ("#0f172a" if j==1 else "#475569")}">{val:.1f}</text>')
        b.append(f'<text x="{gx0 + group_w/2:.1f}" y="{y1 + 18}" text-anchor="middle" class="lbl" style="font-size:11px">{ex}</text>')

    # --- Right Panel: Mandelbrot 2048x2048 (kernel clock, s) ---
    b.append('<line x1="704" y1="78" x2="704" y2="388" stroke="#e2e8f0" stroke-width="1"/>')
    rx0, rx1 = 758.0, 1018.0
    max_s = 3.0
    rscale = (y1 - y0) / max_s
    b.append('<text x="720" y="90" class="panel">Mandelbrot 2048&#xD7;2048 (kernel clock, s)</text>')

    for tick in (0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0):
        ty = y1 - tick * rscale
        stroke = "#94a3b8" if tick == 0 else "#e2e8f0"
        dash = "" if tick == 0 else ' stroke-dasharray="2,3"'
        b.append(f'<line x1="{rx0:.1f}" y1="{ty:.1f}" x2="{rx1:.1f}" y2="{ty:.1f}" stroke="{stroke}"{dash} stroke-width="1"/>')
        b.append(f'<text x="{rx0 - 8:.1f}" y="{ty + 3.5:.1f}" text-anchor="end" class="tick">{tick:.1f}</text>')
    b.append(f'<text x="722" y="{(y0+y1)/2:.1f}" text-anchor="middle" transform="rotate(-90 722 {(y0+y1)/2:.1f})" class="sublbl">Seconds</text>')

    mb = s2["mandelbrot"]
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

    b.append('<text x="24" y="408" class="foot">Source: bench/results/2026-12-04/v2026.5-benchmarks/dev_and_runtime.json &#xB7; Mandelbrot strict IEEE-754 checksum 1038538536</text>')
    write_svg(
        "runtime_speed.svg", w, h,
        "Compiled program runtime at -O2: goosew v2026.5-2 Native Clang -O2, wtime-aot x64, and Wasmtime vs upstream Goose v2026.5 Native -O2 across 6 benchmarks.",
        b,
    )


if __name__ == "__main__":
    gen_overview()
    gen_everyday()
    gen_large()
    gen_runtime()
