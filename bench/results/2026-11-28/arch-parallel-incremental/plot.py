#!/usr/bin/env python3
"""Generate deterministic SVG charts for the 2026-11-28 arch-parallel-incremental report.

Reads pinned measurements from ./results.json and writes standalone mobile-readable SVGs:
  1. blot2_structural_isl_perf.svg  — Blot2 (79.0k LOC) structural ref-bearing edits (.life miss -> .isl hit)
  2. blot2_structural_e2e.svg       — Blot2 structural edit -> O2 native x64 turnaround (diagonal-striped run bars)
  3. selfhost_isl_and_regression.svg — selfhost/ (57.5k LOC) structural .isl hit, scalar .life hit, warm & cold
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
PREVIEW = ROOT / "build" / "chart-preview-arch-isl"
PREVIEW.mkdir(parents=True, exist_ok=True)

data = json.loads((DIR / "results.json").read_text())

plt.rcParams.update({
    "font.size": 10.0,
    "font.family": "DejaVu Sans",
    "svg.fonttype": "none",
    "svg.hashsalt": "goose-to-wasm-2026-11-28-arch-parallel-incremental-v1",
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
# 1. blot2_structural_isl_perf.svg — Structural ref-bearing edits on Blot2
# =============================================================================
s1 = data["suite1_blot2"]
sc = s1["structural_isl_edits"]["compile_goose_structural"]["emit"]
sk = s1["structural_isl_edits"]["check_goose_structural"]["emit"]
sb = s1["structural_isl_edits"]["backend_colops_structural"]["emit"]

groups = [
    ("compile.goose::compile()\n--check (8 cores)", sc["base_check_8c"], sc["cand_check_8c"]),
    ("compile.goose::compile()\n-O0 Wasm64 (8 cores)", sc["base_o0_8c"], sc["cand_o0_8c"]),
    ("check.goose::check()\n--check (8 cores)", sk["base_check_8c"], sk["cand_check_8c"]),
    ("check.goose::check()\n-O0 Wasm64 (8 cores)", sk["base_o0_8c"], sk["cand_o0_8c"]),
    ("backend/collection_ops::opCode()\n-O0 Wasm64 (deep edit, 8c)", sb["base_o0_8c"], sb["cand_o0_8c"]),
]

fig, ax = plt.subplots(figsize=(9.5, 5.7), layout="constrained")
fig.suptitle(
    "Blot2 (79.0k LOC, 7,961 fns): per-island .isl cache on structural ref-bearing edits",
    x=0.01, ha="left", fontsize=11.8, weight="bold", color=INK,
)

y_centers = [i * 1.38 for i in range(len(groups))]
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
            ax.barh(yi, tot, height=bh, color=MUTED_LT, edgecolor=MUTED, linewidth=0.7)
            ax.annotate(
                f"Baseline (9827f0f): {tot:.0f} ms  (life {li:.0f} ms)",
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
            bli = brow["median_phases_ms"]["lifetime_ms"]
            delta = (tot - btot) / btot * 100.0
            lmult = bli / li if li > 0 else 1.0
            ax.annotate(
                f"New (.isl): {tot:.0f} ms ({delta:+.1f}%)  ·  life {li:.0f} ms ({lmult:.1f}x)",
                (tot, yi), xytext=(6, 0), textcoords="offset points",
                va="center", fontsize=8.5, weight="bold", color=EMERALD if delta <= -10 else INK, bbox=HALO,
            )

ax.set_title("Real ref-bearing edits that miss .life (matched unprofiled Clang 23 -O2, median of 5 alt. rounds, bit-exact SHA-256)", fontsize=9.1, loc="left", color=SLATE, pad=36)
ax.set_xlabel("Wall time in milliseconds (lower is faster)", fontsize=9.0, color=SLATE)
ax.set_yticks(y_centers, labels=[g[0] for g in groups], fontsize=8.9, color=INK)
ax.set_ylim(y_centers[-1] + 0.72, -0.72)
ax.set_xlim(0, max_x * 1.56)
legend_handles = [
    Patch(facecolor=MUTED_LT, edgecolor=MUTED, label="9827f0f baseline (.life miss)"),
    Patch(facecolor=SKY, label="New: parse"),
    Patch(facecolor=TEAL, label="New: typecheck"),
    Patch(facecolor=PURPLE, label="New: lifetime (.isl partial hit)"),
    Patch(facecolor=NAVY, label="New: opt + Wasm emit"),
]
ax.legend(handles=legend_handles, frameon=False, fontsize=8.3, loc="lower left", bbox_to_anchor=(0.0, 1.01), ncol=5, columnspacing=1.0, handlelength=1.2)
clean_ax(ax, "x")
save(fig, "blot2_structural_isl_perf")


# =============================================================================
# 2. blot2_structural_e2e.svg — Structural edit -> O2 native x64 turnaround
# =============================================================================
c_fib_inc = s1["structural_isl_edits"]["compile_goose_structural"]["hosted_8c"]["fibonacci"]["wtime_aot_o2_inc_cache_8c"]["median_wall_s"]
c_fib_win = s1["structural_isl_edits"]["compile_goose_structural"]["hosted_8c"]["fibonacci"]["winch_o0_cold_8c"]["median_wall_s"]
k_fib_inc = s1["structural_isl_edits"]["check_goose_structural"]["hosted_8c"]["fibonacci"]["wtime_aot_o2_inc_cache_8c"]["median_wall_s"]
c_mat_inc = s1["structural_isl_edits"]["compile_goose_structural"]["hosted_8c"]["matrix_multiply"]["wtime_aot_o2_inc_cache_8c"]["median_wall_s"]

e2e_rows = [
    ("Baseline: structural compile.goose\n+ wtime-aot O2 --inc-cache (fib)", sc["base_o0_8c"]["median_wall_s"], c_fib_inc, MUTED, PURPLE, False),
    ("New .isl: structural compile.goose\n+ wtime-aot O2 --inc-cache (fib)", sc["cand_o0_8c"]["median_wall_s"], c_fib_inc, EMERALD, PURPLE, True),
    ("Baseline: structural check.goose\n+ wtime-aot O2 --inc-cache (fib)", sk["base_o0_8c"]["median_wall_s"], k_fib_inc, MUTED, PURPLE, False),
    ("New .isl: structural check.goose\n+ wtime-aot O2 --inc-cache (fib)", sk["cand_o0_8c"]["median_wall_s"], k_fib_inc, TEAL, PURPLE, True),
    ("New .isl: structural compile.goose\n+ Winch --fast-jit (fib)", sc["cand_o0_8c"]["median_wall_s"], c_fib_win, TEAL, BLUE, True),
    ("New .isl: structural compile.goose\n+ wtime-aot O2 --inc-cache (mat)", sc["cand_o0_8c"]["median_wall_s"], c_mat_inc, TEAL, PURPLE, True),
]

with matplotlib.rc_context({"hatch.linewidth": 1.4}):
    fig, ax = plt.subplots(figsize=(9.2, 5.1), layout="constrained")
    fig.suptitle(
        "Blot2 (79.0k LOC): end-to-end structural edit -> compile -> O2 native x64 run",
        x=0.01, ha="left", fontsize=11.8, weight="bold", color=INK,
    )
    ye = [i * 1.18 for i in range(len(e2e_rows))]
    bhe = 0.56
    stripe_kw = {"edgecolor": "#ffffff", "hatch": "////", "linewidth": 0.6}
    mx_e = 0.0
    for idx, (lbl, em, run, c_em, c_run, is_new) in enumerate(e2e_rows):
        yi = ye[idx]
        ax.barh(yi, em, height=bhe, color=c_em)
        ax.barh(yi, run, left=em, height=bhe, facecolor=c_run, **stripe_kw)
        tot = em + run
        mx_e = max(mx_e, tot)
        ax.annotate(
            f"{tot:.3f} s  ({em*1000:.0f} + {run*1000:.0f} ms)",
            (tot, yi), xytext=(6, 0), textcoords="offset points",
            va="center", fontsize=8.8, weight="bold" if is_new else "normal",
            color=EMERALD if is_new and idx in (1, 3) else INK, bbox=HALO,
        )
    ax.axvline(1.0, color=RED, linestyle="--", linewidth=1.2, alpha=0.8)
    ax.text(1.02, -0.45, "1.0 s", color=RED, fontsize=8.9, weight="bold", va="bottom", bbox=HALO)
    ax.set_title("Ref-bearing edits missing .life (matched unprofiled Clang 23 -O2, 8 cores, median of 5 alt. rounds)", fontsize=9.2, loc="left", color=SLATE, pad=44)
    ax.set_xlabel("Seconds (upstream C++ Goose: 30.6 s Clang -O0 · 98.8 s Clang -O2 · bit-exact SHA-256)", fontsize=8.7, color=SLATE)
    ax.set_yticks(ye, labels=[r[0] for r in e2e_rows], fontsize=8.8, color=INK)
    ax.set_ylim(ye[-1] + 0.68, -0.80)
    ax.set_xlim(0, mx_e * 1.42)
    ax.legend(
        handles=[
            Patch(facecolor=MUTED, label="9827f0f goosew -O0 (.life miss)"),
            Patch(facecolor=EMERALD, label="New goosew -O0 (.isl hit)"),
            Patch(facecolor=PURPLE, edgecolor="#ffffff", hatch="////", label="goose-wtime-aot O2 --inc-cache"),
            Patch(facecolor=BLUE, edgecolor="#ffffff", hatch="////", label="Winch --fast-jit"),
        ],
        frameon=False, fontsize=8.2, loc="lower left", bbox_to_anchor=(0.0, 1.01), ncol=2, columnspacing=1.2, handlelength=1.4,
    )
    clean_ax(ax, "x")
    save(fig, "blot2_structural_e2e")


# =============================================================================
# 3. selfhost_isl_and_regression.svg — selfhost/ structural .isl + scalar/warm/cold
# =============================================================================
s2 = data["suite2_selfhost"]
sh_rows = [
    ("Structural edit driver_main\n--check (.life miss -> .isl, 8c)", s2["edited_isl_structural"]["base_struct_check_8c"], s2["edited_isl_structural"]["cand_struct_check_8c"]),
    ("Structural edit driver_main\n-O0 Wasm64 (.life miss -> .isl, 8c)", s2["edited_isl_structural"]["base_struct_o0_8c"], s2["edited_isl_structural"]["cand_struct_o0_8c"]),
    ("Scalar edit driver_size\n-O0 Wasm64 (.life hit, 8c)", s2["edited_life_hit"]["base_edit_o0_8c"], s2["edited_life_hit"]["cand_edit_o0_8c"]),
    ("Warm --cache-dir hit\n(8 cores, whole-build)", s2["warm_cache_hit"]["base_warm_hit_8c"], s2["warm_cache_hit"]["cand_warm_hit_8c"]),
    ("Cold -O0 Wasm64\n(8 cores, uncached)", s2["cold"]["base_o0_8c"], s2["cold"]["cand_o0_8c"]),
    ("Cold -O2 Wasm64\n(8 cores, uncached)", s2["cold"]["base_o2_8c"], s2["cold"]["cand_o2_8c"]),
    ("Cold -O0 Wasm64\n(1 core, CPU 7, uncached)", s2["cold"]["base_o0_1c"], s2["cold"]["cand_o0_1c"]),
]

fig, ax = plt.subplots(figsize=(9.2, 5.8), layout="constrained")
fig.suptitle(
    "selfhost/ (57.5k LOC, 39 files): structural .isl hit & cold/warm stability",
    x=0.01, ha="left", fontsize=11.8, weight="bold", color=INK,
)

yc2 = [i * 1.28 for i in range(len(sh_rows))]
bh2 = 0.42
mx2 = 0.0
for idx, (lbl, br, cr) in enumerate(sh_rows):
    y0 = yc2[idx]
    bv = br["median_wall_s"] * 1000.0
    cv = cr["median_wall_s"] * 1000.0
    mx2 = max(mx2, bv, cv)
    delta = (cv - bv) / bv * 100.0
    is_isl = idx < 2
    ax.barh(y0 - bh2 / 2 - 0.02, bv, height=bh2, color=MUTED_LT, edgecolor=MUTED, linewidth=0.7)
    ax.barh(y0 + bh2 / 2 + 0.02, cv, height=bh2, color=EMERALD if is_isl else TEAL)
    extra_b = f"  (life {br['median_phases_ms']['lifetime_ms']:.0f} ms)" if is_isl else ""
    extra_c = f"  (life {cr['median_phases_ms']['lifetime_ms']:.0f} ms)" if is_isl else ""
    ax.annotate(f"{bv:.1f} ms{extra_b}", (bv, y0 - bh2 / 2 - 0.02), xytext=(6, 0), textcoords="offset points", va="center", fontsize=8.3, color=SLATE, bbox=HALO)
    ax.annotate(
        f"{cv:.1f} ms ({delta:+.1f}%){extra_c}",
        (cv, y0 + bh2 / 2 + 0.02), xytext=(6, 0), textcoords="offset points",
        va="center", fontsize=8.5, weight="bold", color=EMERALD if delta <= -10 else INK, bbox=HALO,
    )

ax.set_title("Matched single-unit unprofiled Clang 23 -O2 (ms, median of 5 alternating rounds, bit-exact SHA-256)", fontsize=9.2, loc="left", color=SLATE, pad=34)
ax.set_xlabel("Wall time in milliseconds (lower is faster)", fontsize=9.0, color=SLATE)
ax.set_yticks(yc2, labels=[r[0] for r in sh_rows], fontsize=8.9, color=INK)
ax.set_ylim(yc2[-1] + 0.80, -0.70)
ax.set_xlim(0, mx2 * 1.48)
ax.legend(
    handles=[
        Patch(facecolor=MUTED_LT, edgecolor=MUTED, label="9827f0f baseline (unprofiled)"),
        Patch(facecolor=EMERALD, label="New per-island .isl hit (structural edit)"),
        Patch(facecolor=TEAL, label="New (scalar .life / warm / cold)"),
    ],
    frameon=False, fontsize=8.3, loc="lower left", bbox_to_anchor=(0.0, 1.01), ncol=3, columnspacing=1.1, handlelength=1.2,
)
clean_ax(ax, "x")
save(fig, "selfhost_isl_and_regression")
