# Preserve Blot2 node huge pages through staggered checking

Omitting whole 2 MiB node ranges from each fork preserves up to
**92 MiB** of huge-page coverage at lifetime entry. The previous
staggered pair preserves 58 MiB and ordinary checking has 98 MiB.
Each worker privately maps only the subranges that it touches in
its omitted windows. The eight-job proof installs both worker
results with identical Wasm, diagnostics and ordered specialization,
binding and lookup tables.
[Wide plan proof](proof-512.json) · [Earlier staggered pair](../staggered-pair/README.md).

## Locate the sharing cost

Fully inheriting the node table still leaves 58 MiB of huge pages in
one matched layout check. That makes small-range advice alone an
insufficient explanation for the loss. Some coordinator writes
still share their original pages with the forks.
[Full inheritance control](inherit-proof.json).

The early `compile` and later `lower` traces record the parent writes
and worker reads in their own node table states. Node addresses at
both launches have a 1 MiB offset from a 2 MiB boundary in the two
initial alignment samples. In each complete `2 MiB` window with at
least eight observed parent writes, the plan counts pages read by
the worker. It selects windows under the read limit and preserves
just those read pages for the child. The first and last partial
windows stay inherited.
[Alignment observations](alignments.json) · [Plan generation](plan.py).

| Worker pages read per selected window | Early writes covered | Later writes covered | Bytes copied across both launches |
| --- | ---: | ---: | ---: |
| Up to 16 | 3,516 | 1,579 | 292 KiB |
| Up to 64 | 3,900 | 2,121 | 2.04 MiB |
| Up to 512 | 3,944 | 3,472 | 9.79 MiB |

Early and later counts describe different time windows. A single
coordinator page can appear in both. The chosen whole-window ranges
replace node-only omissions. Non-node tables keep their original plans.
At launch the coordinator verifies element count, row width, page size,
and alignment. It copies touched rows into a sealed file before fork.
The worker overlays them privately. Unexpected reads hit the same
guard as any other omitted region. A plan with incompatible geometry
leaves the node table inherited at that launch.
[Whole-window setup](node-windows.c) · [Private file transport](../projected-lower-pages/projection.c).

## Verify output and layout

The 16-, 64-, and 512-page proof points install the full `lower` and
`compile` results. They retain 70 MiB, 82 MiB, and 92 MiB of node huge
pages at lifetime entry, respectively. All proof pairs match the
ordinary Wasm and diagnostics and the raw ordered checker tables.
[16-page proof](pmd-proof.json) · [64-page proof](proof-64.json) ·
[512-page proof](proof-512.json).

Dropping one required page from the early worker's private image
causes a guard miss at node page 806. `lower` still installs and the
coordinator checks `compile` normally. An incorrect alignment in the
same plan instead leaves nodes inherited for the early launch. The
later plan applies and both packets install. Both cases match the
ordinary outputs, diagnostics and ordered tables.
[Missing-page proof](missing-proof.json) · [Alignment proof](alignment-proof.json).

An eight-job digest also matches all 12 tables at the lifetime
handoff, including checked nodes, types, symbols, and the scope and
pool inputs. The page experiments change backing and scheduling
while this input has the same lifetime data.
[Lifetime input digests](lifetime-inputs.json).

The 64-page plan installs both packets for checked IR and direct
Wasm64 at one, four and eight jobs. All six configurations match
ordinary output, diagnostics and the ordered tables. With the new
path disabled, 10,061 corpus comparisons match the staggered
reference executable.
[Twelve installs](matrix.json) · [Ordinary equivalence](ordinary-equivalence.json).

## Measure the phases

Each screen uses nine rotating rounds of one Clang 23.1.5 `-O2`
executable with frozen Blot2 and stdlib inputs, CPUs 0–7 of an AMD
Ryzen 7 7800X3D, and direct `-O0` Wasm64 at eight jobs. It uses no
compiler cache or Wasm host. Both worker arms wait at most 20 ms
at the ordered demand. All 54 outputs and warnings match and both
worker arms install both results in every run.

| Paired change | 64-page plan | 512-page plan |
| --- | ---: | ---: |
| Pure checking vs ordinary | −25.11 ms | −24.54 ms |
| Lifetime user CPU vs fine-grained mask | −47.53 ms | −7.26 ms |
| Full phase screen wall vs fine-grained mask | −55.60 ms | −1.61 ms |

Against the fine-grained arm, the 64-page plan reduces lifetime
user CPU in seven pairs. Its resampled interval spans −162.72 to
+8.79 ms. The same comparison leaves lifetime faults within 15
at the paired median. Against ordinary checking it adds 3,404
lifetime faults, concentrated in discovery, validation and export.
The two limits have separate reference runs and their lifetime
intervals overlap substantially. The 64-page plan keeps the
stronger phase result with a smaller staging copy and is the
candidate for plain cold timing.
[64-page phases](phase-64.json) · [64-page lifetime data](life-64.json) ·
[512-page phases](phase-512.json) · [512-page lifetime data](life-512.json).

## Cold compilation

Two plain series use the same executable and the 64-page plan.
Both orders occur equally often in each series. All 136 outputs
and warnings match, and all 68 worker trials install both results.
Both whole-window plans apply in 67 trials. Round 13 of the first
series uses inherited node pages at both launches. The setup was
not profiled in that run, so the precise cause is unknown. Its
fallback result stays in the timing series.

| Series | Ordinary wall median | Whole-window wall median | Paired change | Resampled interval |
| --- | ---: | ---: | ---: | ---: |
| 32 pairs | 1,625.01 ms | 1,628.08 ms | +1.65 ms | −8.61 to +51.51 ms |
| 36 pairs | 1,737.91 ms | 1,706.42 ms | −33.66 ms | −57.17 to +10.43 ms |
| Combined | | | −3.59 ms | −22.29 to +13.17 ms |

The combined interval resamples within each series. The candidate
wins 38 of 68 comparisons. The physical node layout improvement
holds in the proofs and the pure-check gain holds in the phase
screens. End-to-end cold speedup remains unproven.
[First cold series](cold.json) · [Repeat](repeat.json) · [Combined estimate](combined.json).

The [shared-launch follow-up](../shared-launch/README.md) removes one
coordinator fork. Its two matched cold series measure a combined
7.05 ms paired gain against ordinary checking.

## Test fresh lifetime scratch

The whole-window plan still adds about 3,400 lifetime faults relative
to ordinary checking. A nine-round screen gives the lifetime pass
its existing dedicated cells, frames, memo, and effects regions.
It adds **792 faults** at the paired median versus the same checker
with the original regions. The paired lifetime wall change is
+1.77 ms with an interval of −118.50 to +20.59 ms. All worker results
install and all 27 outputs and warnings match. In this layout,
fresh scratch increases the fault count it was intended to reduce.
[Scratch phases](scratch-phase.json) · [Scratch analysis](scratch-life.json).

## Remaining opportunities

A small follow-up could apply whole-window backing to the symbol
table. Lifetime export accounts for 969 of the 64-page candidate's
additional faults at the paired phase median versus ordinary
checking. The existing handoff trace attributes export writes to
symbols. This limits the likely benefit to a fraction of the remaining
whole-build spread. It requires a symbol read-set inventory and
the same guarded relocation checks as the node plan.
[Earlier export attribution](../post-check-handoff/README.md#where-the-extra-faults-occur).

The larger change is to put checked rows in private worker arenas
and share immutable syntax, declarations and dependency summaries.
This would let broader batches overlap without two forks through
live native tables. It needs ordered type, effect and specialization
publication and validation at the call boundaries. The prior schedule
replay estimates 97 ms after its modeled per-result charge. That
estimate assumes the required dependency checks can be performed
without rechecking the bodies.
[Schedule replay](../body-schedule/README.md).

## Reproduce

Generate `stagger.c` and the associated staggered checker packet
and page plans from [the previous experiment](../staggered-pair/README.md#reproduce).
Set `study` to this directory and `tmp` to scratch storage.

```sh
python3 "$study/build.py" "$tmp/stagger.c" "$tmp/whole.c"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
  "$tmp/whole.c" -lm -ldl -o "$tmp/goosew-whole"
```

Remove table 4 from both page plans for `early-inherit-nodes.txt`
and `late-inherit-nodes.txt`. Run a diagnostic build with
`GOOSE_LOWER_NODE_LAYOUT=1` to obtain the alignment for each cut.
Generate each node plan using `plan.py` with the early or late trace,
`--alignment 1048576`, and the appropriate limit in `--max-reads`.
Set `GOOSE_LOWER_STAGGER_PLAN` and `GOOSE_LOWER_COW_PLAN` to the
other-table plans. Set `GOOSE_LOWER_EARLY_NODE_PLAN` and
`GOOSE_LOWER_LATE_NODE_PLAN` to the node plans.

Use the [probe driver](../lower-body-batch/probe.py), frozen inputs,
expected hashes, and the previous staggered plans. Set
`GOOSE_LOWER_CONTINUE_COMPILE=1` and use `--install-at effects
 --install-worker compile-stagger-omit-pmd --wait-us 20000`. For the
phase screens use `ordinary install:alternate install:fast-wait`
with nine rounds, `--stats`, `GOOSE_LOWER_COW_WINDOW=1`, and
`GOOSE_POSTCHECK_PROFILE=1`. Set `--alternate-worker compile-stagger-omit`
and `--alternate-stagger-plan` and `--alternate-snapshot-plan` to the
fine-grained plans. Both arms use the same staggered packets and
`--alternate-wait`.

Use `ordinary install:fast-wait` with the 64-page plans for 32 and 36
plain rounds. Clear the phase variables and omit `--stats`. For the
scratch screen use `--alternate-worker compile-stagger-omit-pmd`, the
same page plans for both worker arms, and `--alternate-fresh-scratch`.
Use `GOOSE_POSTCHECK_LAYOUT=1` or `GOOSE_POSTCHECK_DIGEST=1` only in
the separate layout and input proofs. The [matrix runner](matrix.sh)
uses the captured plans from the staggered proof matrix.
[Tool and plan hashes](versions.json).
