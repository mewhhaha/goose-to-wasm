# Start two Blot2 checker workers from one coordinator fork

One fork at `effectHeaders` entry supplies both the `lower` and
`compile` workers. The child splits before checking starts, so each
worker checks against its own copy of the same initial state. The
coordinator installs results in their ordinary order. Together the
two results replace **1,498 ordered body checks**.
[Launch generator](build.py) · [Eight-job state proof](proof.json).

## Share the launch state

The [staggered launch](../whole-node-pages/README.md) forks the
`compile` worker before `effectHeaders` and forks `lower` at its
return. The measured gap between those cuts is 10–11 ms. The shared
launch moves the second fork off the ordered path. Its median parent
fork is 2.06 ms and its nested fork takes 1.47 ms in the child.

The earlier `lower` worker enters 650 bodies and appends 220
specializations. The ordered call enters 589 bodies and appends 189.
The earlier `compile` worker still enters 979 bodies and appends 60
specializations. The ordered call enters 909 bodies and appends 47.
The existing installer checks the ordered preimages and installs
the relocated rows at their original calls.
[Dense launch proof](proof-dense.json).

Both workers inherit the same omission plan. The plan combines
their guarded access traces, including both reads and writes.
Of 60,701 complete pages in their inherited tables, the workers
touch 17,850 in total. They touch 5,657 distinct node pages,
including 1,822 accessed only by `lower`. For the selected aligned
windows, the coordinator copies 307 node pages into a sealed file
and the workers map the required pages privately. The eight-job
state proof records 0.31 ms for that copy.
[Access trace](access-trace.log.gz) · [Access counts](access.json) ·
[Whole-node plan](nodes-64.json).

An initial trace emitted read-only ranges for the `compile` worker
and emitted only writes for `lower`. The resulting plan trapped
a missing read on table 37, page 917. Ordinary `lower` completed
and the `compile` result installed with the pinned output and
diagnostics. The current trace emits both access kinds for each
worker before constructing the union.
[Initial guard result](first-guard.json).

Removing node page 3461 from the final image trips only the
`lower` worker guard. Ordinary `lower` runs and the `compile`
packet still installs. Wasm, diagnostics, and ordered specialization
tables match.
[Guard test](guard.json) · [Modified plan](lower-missing.txt).

## Verify the installed results

At one, four, and eight jobs, both packets install for checked IR
and direct Wasm64. All six worker builds match ordinary output
and diagnostic bytes and the raw specialization, binding, and
lookup tables. With the experiment disabled, all 10,061 corpus
output and diagnostic comparisons match the preceding executable.
[Output matrix](matrix.json) · [Ordinary-mode equivalence](ordinary-equivalence.json).

## Compare type checking

Nine rotating rounds use a single Clang 23.1.5 `-O2` executable
on CPUs 0–7 of an AMD Ryzen 7 7800X3D. Each round compiles the frozen
Blot2 and stdlib inputs to direct Wasm64 `-O0` at eight jobs, with no
compiler cache or Wasm runtime. Both worker arms allow a 20 ms wait.
All 27 builds match Wasm and diagnostics. Both results install in
every worker run.

| Measurement | Staggered | Shared |
| --- | ---: | ---: |
| Median time from `effectHeaders` entry to `compile` demand | 75.41 ms | 72.93 ms |
| Median `lower` worker return before ordered demand | 27.03 ms | 37.17 ms |
| Median `compile` worker return before ordered demand | 14.73 ms | 11.06 ms |
| Paired pure-check change vs ordinary | −23.24 ms | −28.10 ms |

The shared launch saves 28.10 ms against ordinary checking with a
resampled interval of 26.16 to 29.68 ms saved. It saves 5.02 ms
against staggered checking at the paired median, with an interval
from 7.69 ms faster to 2.24 ms slower. The `lower` install takes
3.62 ms at the shared median versus 2.58 ms with staggered launches.
Both results are published before ordered demand in every round.
[Phase readings](phase.json) · [Phase summary](phase-summary.json) ·
[Matched launch comparison](phase-comparison.json).

## Cold direct Wasm64

Two plain cold series use the same executable and frozen inputs.
The two arms alternate which runs first in balanced blocks. All
152 builds match the pinned Wasm and diagnostics and all 76 worker
builds install both results.

| Series | Ordinary median | Shared median | Paired change | Resampled interval |
| --- | ---: | ---: | ---: | ---: |
| 36 pairs | 1,558.92 ms | 1,548.70 ms | −4.18 ms | −15.96 to +3.33 ms |
| 40 pairs | 1,616.05 ms | 1,571.22 ms | −15.32 ms | −23.83 to −3.27 ms |
| Combined | | | **−7.05 ms** | **−17.04 to −3.08 ms** |

The combined interval resamples within each series. The shared
launch wins 47 of 76 pairs. The aligned node plan applies in
75 builds. One trial keeps the nodes inherited, installs both
results and stays in the comparison. The estimated cold gain is
about 0.45% at the ordinary medians.

An interrupted repeat required every result to install and stopped
when both workers missed their deadline during host contention.
The compiler emitted the exact Wasm and diagnostics through its
ordinary fallback. The full 40-pair rerun permits fallbacks and
records every elapsed time. All results installed in that rerun.
[First cold series](cold.json) · [Second cold series](repeat.json) ·
[Combined comparison](combined.json) · [Interrupted run](repeat-interrupted.log.gz).

## Scope and next opportunities

The prototype runs with page and relocation plans trained on this
frozen Blot2 input. Its remaining ordered `lower` install costs
3.62 ms at the phase median. Reducing the guarded handoff has a
small potential payoff, on the order of a few milliseconds, and
would reuse the existing relocation checks.

Larger gains would require more independently checkable bodies.
The [schedule replay](../body-schedule/README.md) estimates 97 ms
of checking time saved after a modeled per-body publication charge.
It assumes workers can share syntax and declarations, retain their
private typed and effect rows, and publish canonical allocations
without repeating those checks. This would require changes to the
semantic representation and a dependency validation protocol.

## Reproduce

Generate `whole.c` using the [whole-window
experiment](../whole-node-pages/README.md#reproduce). Build the
shared-launch compiler and capture fresh plans for each job count
and output mode.

```sh
python3 "$study/build.py" "$tmp/whole.c" "$tmp/shared.c"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
  "$tmp/shared.c" -lm -ldl -o "$tmp/goosew-shared"
"$study/matrix.sh" "$tmp/goosew-shared" "$entry" "$stdlib" "$tmp/matrix"
```

Set `GOOSE_LOWER_CONTINUE_COMPILE=1`, `GOOSE_LOWER_STAGGER_PLAN`
to `matrix/8-wasm/other-tables.txt`, and `GOOSE_LOWER_EARLY_NODE_PLAN`
to `matrix/8-wasm/nodes-64.txt`. Run the [probe
driver](../lower-body-batch/probe.py) on CPUs 0–7 with the frozen
inputs and the pinned [output hashes](../body-schedule/verification.json).
Use `ordinary install:fast-wait`, `--install-at effects`,
`--install-worker compile-stagger-shared-omit-pmd`, and
`--wait-us 20000`. Pass `matrix/8-wasm/raw` and
`matrix/8-wasm/compact` as `--plan` and `--compact-plan`.

For the phase series add `GOOSE_LOWER_COW_WINDOW=1` and
`GOOSE_POSTCHECK_PROFILE=1`. Run `ordinary install:alternate
install:fast-wait --rounds 9 --stats` with
`--alternate-worker compile-stagger-omit-pmd --alternate-wait`.
Set `--alternate effects` and the alternate early omit and node plan
arguments to the previously captured staggered packet and page
plans. Set `GOOSE_LOWER_COW_PLAN` and
`GOOSE_LOWER_LATE_NODE_PLAN` to the corresponding late page plans.
[Tool and plan hashes](versions.json).
