#!/usr/bin/env python3
"""Generate deterministic SVG charts for the 2026-11-28 compile-time-perf report.

Reads pinned measurements from ./results.json and writes standalone mobile-readable SVGs:
  1. blot2_compile_perf.svg        — Blot2 (79.0k LOC) before vs after phase breakdown & speedup
  2. selfhost_and_cache_perf.svg   — selfhost/ (57.5k LOC) cold, .life edited, and warm --cache-dir
  3. blot2_e2e_turnaround.svg      — Blot2 end-to-end edit -> O2 native x64 run (diagonal-striped run bars)
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib.patches import Patch
import matplotlib.pyplot as plt

DIR = Path(__file__).resolve().parent
ROOT = DIR.parents[3]
PREVIEW = ROOT / "build" / "chart-preview-compile-perf"
PREVIEW.mkdir(parents=True, exist_ok=True)

data = json.loads((DIR / "results.json").read_text())

plt.rcParams.update({
    "font.size": 10.0,
    "font.family": "DejaVu Sans",
    "svg.fonttype": "none",
    "svg.hashsalt": "goose-to-wasm-2026-11-28-compile-time-perf-v1",
    "axes.edgecolor": "#cbd5e1",
    "figure.facecolor": "#ffffff",
    "axes.facecolor": "#ffffff",
})

MUTED = "#94a3b8"
MUTED_LT = "#cbd5e1"
TEAL = "#0f766e"
EMERALD = "#059669"
NAVY = "#1e3a5f"
BLUE = "#2563eb"
SKY = "#0284c7"
PURPLE = "#6d28d9"
AMBER = "#d97706"
SLATE = "#475569"
INK = "#0f172a"
RED = "#dc2626"
HALO = {"facecolor": "#ffffff", "edgecolor": "none", "pad": 0.45, "alpha": 0.92}


def clean_ax(ax, grid_axis: str = "x") -> None:
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=6)
    ax.set_axisbelow(True)
    ax.grid(axis=grid_axis, color="#e2e8f0", linewidth=0.9)


def save(fig, stem: str) -> None:
    fig.savefig(PREVIEW / f"{stem}.png", dpi=150, bbox_inches="tight", pad_inches=0.22)
    svg = DIR / f"{stem}.svg"
    fig.savefig(svg, metadata={"Date": None}, bbox_inches="tight", pad_inches=0.22)
    svg.write_text("\n".join(line.rstrip() for line in svg.read_text().splitlines()) + "\n")
    plt.close(fig)
    print("Generated", svg)


# =============================================================================
# 1. blot2_compile_perf.svg — Paired Before vs After phase breakdown on Blot2
# =============================================================================
s1 = data["suite1_blot2"]
ec = s1["edits"]["compile_goose"]["emit"]
ek = s1["edits"]["check_goose"]["emit"]

groups = [
    ("Edit compile.goose\n--check (8 cores)", ec["base_check_8c"], ec["cand_check_8c"]),
    ("Edit check.goose\n--check (8 cores)", ek["base_check_8c"], ek["cand_check_8c"]),
    ("Edit compile.goose\n-O0 Wasm64 (8 cores)", ec["base_o0_8c"], ec["cand_o0_8c"]),
    ("Edit check.goose\n-O0 Wasm64 (8 cores)", ek["base_o0_8c"], ek["cand_o0_8c"]),
    ("Edit compile.goose\n--check (1 core, CPU 7)", ec["base_check_1c"], ec["cand_check_1c"]),
]

fig, ax = plt.subplots(figsize=(9.2, 5.4), layout="constrained")
fig.suptitle(
    "Blot2 (79.0k LOC, 7,961 fns): frontend & .life hit compile-time speedup",
    x=0.01, ha="left", fontsize=12.0, weight="bold", color=INK,
)

y_centers = [i * 1.35 for i in range(len(groups))]
bh = 0.44
max_x = 0.0

for idx, (lbl, brow, crow) in enumerate(groups):
    yc = y_centers[idx]
    for is_cand, row, yoff in [(False, brow, -bh / 2 - 0.03), (True, crow, bh / 2 + 0.03)]:
        yi = yc + yoff
        tot = row["median_wall_s"] * 1000.0
        max_x = max(max_x, tot)
        ph = row["median_phases_ms"]
        pa = ph["parse_ms"]
        pu = ph["pure_check_ms"]
        li = ph["lifetime_ms"]
        be = ph["optimize_ms"] + ph["backend_ms"]
        other = max(0.0, tot - (pa + pu + li + be))
        if not is_cand:
            # Muted stacked breakdown for v2026.4-8 baseline
            ax.barh(yi, tot, height=bh, color=MUTED_LT, edgecolor=MUTED, linewidth=0.7)
            ax.annotate(
                f"v2026.4-8: {tot:.0f} ms  (chk {pu:.0f} · life {li:.0f})",
                (tot, yi), xytext=(6, 0), textcoords="offset points",
                va="center", fontsize=8.4, color=SLATE, bbox=HALO,
            )
        else:
            left = 0.0
            for val, col in [
                (pa, SKY),
                (pu, TEAL),
                (li, PURPLE),
                (be, NAVY),
                (other, "#94a3b8"),
            ]:
                if val > 0.2:
                    ax.barh(yi, val, left=left, height=bh, color=col)
                    left += val
            btot = brow["median_wall_s"] * 1000.0
            delta = (tot - btot) / btot * 100.0
            ax.annotate(
                f"New: {tot:.0f} ms ({delta:+.1f}%)  (chk {pu:.0f} · life {li:.0f})",
                (tot, yi), xytext=(6, 0), textcoords="offset points",
                va="center", fontsize=8.6, weight="bold", color=EMERALD if delta <= -5 else INK, bbox=HALO,
            )

ax.set_title("Matched single-unit unprofiled Clang 23 -O2 (ms, median of 5 alternating rounds, bit-exact SHA-256)", fontsize=9.3, loc="left", color=SLATE, pad=36)
ax.set_xlabel("Wall time in milliseconds (lower is faster)", fontsize=9.0, color=SLATE)
ax.set_yticks(y_centers, labels=[g[0] for g in groups], fontsize=9.1, color=INK)
ax.set_ylim(y_centers[-1] + 0.72, -0.72)
ax.set_xlim(0, max_x * 1.56)
legend_handles = [
    Patch(facecolor=MUTED_LT, edgecolor=MUTED, label="v2026.4-8 baseline"),
    Patch(facecolor=SKY, label="New: parse"),
    Patch(facecolor=TEAL, label="New: typecheck"),
    Patch(facecolor=PURPLE, label="New: .life hit"),
    Patch(facecolor=NAVY, label="New: opt + Wasm emit"),
]
ax.legend(handles=legend_handles, frameon=False, fontsize=8.4, loc="lower left", bbox_to_anchor=(0.0, 1.01), ncol=5, columnspacing=1.1, handlelength=1.2)
clean_ax(ax, "x")
save(fig, "blot2_compile_perf")


# =============================================================================
# 2. selfhost_and_cache_perf.svg — selfhost/ (57.5k LOC) & --cache-dir startup
# =============================================================================
s2 = data["suite2_selfhost"]
sh_rows = [
    ("Warm --cache-dir hit\n(8 cores, whole-build)", s2["warm_cache_hit"]["base_warm_hit_8c"], s2["warm_cache_hit"]["cand_warm_hit_8c"]),
    ("Warm --cache-dir hit\n(1 core, CPU 7)", s2["warm_cache_hit"]["base_warm_hit_1c"], s2["warm_cache_hit"]["cand_warm_hit_1c"]),
    ("Edited driver.goose\n--check (.life hit, 8c)", s2["edited_life_hit"]["base_edit_check_8c"], s2["edited_life_hit"]["cand_edit_check_8c"]),
    ("Edited driver.goose\n-O0 Wasm64 (.life, 8c)", s2["edited_life_hit"]["base_edit_o0_8c"], s2["edited_life_hit"]["cand_edit_o0_8c"]),
    ("Cold -O0 Wasm64\n(8 cores)", s2["cold"]["base_o0_8c"], s2["cold"]["cand_o0_8c"]),
    ("Cold -O2 Wasm64\n(8 cores)", s2["cold"]["base_o2_8c"], s2["cold"]["cand_o2_8c"]),
    ("Cold -O0 Wasm64\n(1 core, CPU 7)", s2["cold"]["base_o0_1c"], s2["cold"]["cand_o0_1c"]),
]

fig, ax = plt.subplots(figsize=(9.0, 5.6), layout="constrained")
fig.suptitle(
    "selfhost/ (57.5k LOC, 39 files): cache identity, .life hit & cold compilation",
    x=0.01, ha="left", fontsize=12.0, weight="bold", color=INK,
)

yc2 = [i * 1.25 for i in range(len(sh_rows))]
bh2 = 0.42
mx2 = 0.0
for idx, (lbl, br, cr) in enumerate(sh_rows):
    y0 = yc2[idx]
    bv = br["median_wall_s"] * 1000.0
    cv = cr["median_wall_s"] * 1000.0
    mx2 = max(mx2, bv, cv)
    delta = (cv - bv) / bv * 100.0
    ax.barh(y0 - bh2 / 2 - 0.02, bv, height=bh2, color=MUTED_LT, edgecolor=MUTED, linewidth=0.7)
    ax.barh(y0 + bh2 / 2 + 0.02, cv, height=bh2, color=TEAL)
    ax.annotate(f"{bv:.1f} ms", (bv, y0 - bh2 / 2 - 0.02), xytext=(6, 0), textcoords="offset points", va="center", fontsize=8.4, color=SLATE, bbox=HALO)
    ax.annotate(
        f"{cv:.1f} ms ({delta:+.1f}%)",
        (cv, y0 + bh2 / 2 + 0.02), xytext=(6, 0), textcoords="offset points",
        va="center", fontsize=8.6, weight="bold", color=EMERALD if delta <= -5 else INK, bbox=HALO,
    )

ax.set_title("Matched single-unit unprofiled Clang 23 -O2 (ms, median of 5 alternating rounds, bit-exact SHA-256)", fontsize=9.3, loc="left", color=SLATE, pad=10)
ax.set_xlabel("Wall time in milliseconds (lower is faster)", fontsize=9.0, color=SLATE)
ax.set_yticks(yc2, labels=[r[0] for r in sh_rows], fontsize=9.0, color=INK)
ax.set_ylim(yc2[-1] + 0.80, -0.70)
ax.set_xlim(0, mx2 * 1.38)
ax.legend(
    handles=[
        Patch(facecolor=MUTED_LT, edgecolor=MUTED, label="v2026.4-8 baseline (unprofiled)"),
        Patch(facecolor=TEAL, label="New compile-time-perf (unprofiled)"),
    ],
    frameon=True, facecolor="#ffffff", edgecolor="#e2e8f0", fontsize=8.6, loc="upper right",
)
clean_ax(ax, "x")
save(fig, "selfhost_and_cache_perf")


# =============================================================================
# 3. blot2_e2e_turnaround.svg — End-to-end Blot2 edit -> O2 native x64 run
# =============================================================================
c_fib_inc = s1["edits"]["compile_goose"]["hosted_8c"]["fibonacci"]["wtime_aot_o2_inc_cache_8c"]["median_wall_s"]
c_fib_win = s1["edits"]["compile_goose"]["hosted_8c"]["fibonacci"]["winch_o0_cold_8c"]["median_wall_s"]
k_fib_inc = s1["edits"]["check_goose"]["hosted_8c"]["fibonacci"]["wtime_aot_o2_inc_cache_8c"]["median_wall_s"]

e2e_rows = [
    ("v2026.4-8: edit compile.goose\n+ Winch --fast-jit", ec["base_o0_8c"]["median_wall_s"], c_fib_win, MUTED, BLUE),
    ("New: edit compile.goose\n+ Winch --fast-jit", ec["cand_o0_8c"]["median_wall_s"], c_fib_win, TEAL, BLUE),
    ("v2026.4-8: edit check.goose\n+ wtime-aot O2 --inc-cache", ek["base_o0_8c"]["median_wall_s"], k_fib_inc, MUTED, PURPLE),
    ("New: edit check.goose\n+ wtime-aot O2 --inc-cache", ek["cand_o0_8c"]["median_wall_s"], k_fib_inc, TEAL, PURPLE),
    ("v2026.4-8: edit compile.goose\n+ wtime-aot O2 --inc-cache", ec["base_o0_8c"]["median_wall_s"], c_fib_inc, MUTED, PURPLE),
    ("New: edit compile.goose\n+ wtime-aot O2 --inc-cache", ec["cand_o0_8c"]["median_wall_s"], c_fib_inc, EMERALD, PURPLE),
]

with matplotlib.rc_context({"hatch.linewidth": 1.4}):
    fig, ax = plt.subplots(figsize=(8.8, 4.9), layout="constrained")
    fig.suptitle(
        "Blot2 (79.0k LOC): end-to-end edit -> compile -> O2 native x64 run",
        x=0.01, ha="left", fontsize=12.0, weight="bold", color=INK,
    )
    ye = [i * 1.15 for i in range(len(e2e_rows))]
    bhe = 0.56
    stripe_kw = {"edgecolor": "#ffffff", "hatch": "////", "linewidth": 0.6}
    for idx, (lbl, em, run, c_em, c_run) in enumerate(e2e_rows):
        yi = ye[idx]
        ax.barh(yi, em, height=bhe, color=c_em)
        ax.barh(yi, run, left=em, height=bhe, facecolor=c_run, **stripe_kw)
        tot = em + run
        is_new = lbl.startswith("New:")
        ax.annotate(
            f"{tot:.3f} s  ({em*1000:.0f} + {run*1000:.0f} ms)",
            (tot, yi), xytext=(6, 0), textcoords="offset points",
            va="center", fontsize=8.9, weight="bold" if is_new else "normal",
            color=EMERALD if is_new and tot < 0.72 else INK, bbox=HALO,
        )
    ax.axvline(1.0, color=RED, linestyle="--", linewidth=1.2, alpha=0.8)
    ax.text(1.02, -0.44, "1.0 s", color=RED, fontsize=8.9, weight="bold", va="bottom", bbox=HALO)
    ax.set_title("Matched unprofiled Clang 23 -O2, fibonacci.blot (seconds, 8 cores, median of 5 alt. rounds)", fontsize=9.3, loc="left", color=SLATE, pad=44)
    ax.set_xlabel("Seconds (upstream C++ Goose: 30.6 s Clang -O0 · 98.8 s Clang -O2 · bit-exact sha e60d8276…)", fontsize=8.7, color=SLATE)
    ax.set_yticks(ye, labels=[r[0] for r in e2e_rows], fontsize=8.9, color=INK)
    ax.set_ylim(ye[-1] + 0.65, -0.78)
    ax.set_xlim(0, max(1.08, max(r[1] + r[2] for r in e2e_rows) * 1.38))
    ax.legend(
        handles=[
            Patch(facecolor=MUTED, label="v2026.4-8 goosew -O0 (.life)"),
            Patch(facecolor=TEAL, label="New goosew -O0 (.life)"),
            Patch(facecolor=EMERALD, label="New goosew -O0 (fastest)"),
            Patch(facecolor=BLUE, label="goose-wasmtime Winch", **stripe_kw),
            Patch(facecolor=PURPLE, label="goose-wtime-aot O2 --inc-cache", **stripe_kw),
        ],
        frameon=False, fontsize=8.2, loc="lower left", bbox_to_anchor=(0.0, 1.01), ncol=3, columnspacing=1.0,
    )
    clean_ax(ax, "x")
    save(fig, "blot2_e2e_turnaround")
