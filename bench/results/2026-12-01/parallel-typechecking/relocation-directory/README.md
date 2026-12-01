# Move Blot2 relocation discovery to the worker

The worker can identify inherited node changes that might
need symbol, scope, or rewritten-node aliases before the
coordinator builds their canonical IDs. The first implementation
saves 0.55 ms of node planning at the paired median across
three joins, and adds 1.06 ms of packet encoding. A second
implementation moves directory construction into the node
encoder's lane. Its complete cold compile is 6.3 ms slower
than ordinary checking at the paired median across 25 rounds,
with an interval spanning both gains and losses.

## Filter the alias inputs in the packet

The three adoption points contain about 44,000–53,000
inherited node mutations each. Declaration, scope, and
rewrite aliasing each scanned the compact packet. Some
passes walked every changed field to find a candidate.

The worker scans the sealed mutation records once and
publishes mutation offsets in record order. It selects records
whose new symbol, scope, or link refers to a post-launch
allocation. Scope discovery also checks that the original
scope was unset. The coordinator still checks identity,
mapping availability, conflicts, and canonical order using
its live prefix. The full ordered node write consumes the
original packet independently of the directory.

In one eight-job trace the symbol directories contain
8,703–10,570 candidates, the scope directories
15,936–19,630, and the rewrite directories 5,695–7,446.
These counts apply separately to each input pass. The
directories occupy about 123–151 kB per checkpoint.

## Compare producer and consumer cost

Each series uses a single Clang 23.1.5 executable and rotates
the order of its arms. The frozen Blot2 source and standard
library match the [preceding experiment](../checker-join-arenas/README.md).
The runner pins CPUs 0–7 of a Ryzen 7 7800X3D. Cold timing
runs at eight jobs and emits direct Wasm64 `-O0` without a
compiler cache or a Wasm host. The instrumented timing
series collect the join and compiler phases separately.

| Directory placement, compared with stable-scope replay | Node planning | Packet encoding | Sum of timed join phases |
|---|---:|---:|---:|
| Coordinator | +0.55 ms | +0.27 ms | +1.37 ms |
| Worker after writing the tables | −0.55 ms | +1.06 ms | +0.57 ms |
| Worker in the node encoding lane | −0.67 ms | +1.88 ms | +2.20 ms |

The entries are paired medians over nine rounds per series.
The after-tables worker wins all nine node-planning pairs.
Its resampling interval for the planning difference is
−2.35 to −0.19 ms. The lane implementation ran in a
separate series. Its planning interval is −3.38 to +1.52 ms
and the encoding interval is −1.73 to +9.42 ms. The phase
data cannot isolate a gain from moving the producer pass
into the node encoding lane.
[First phase summary](phases-summary.json) ·
[Lane phase summary](lane-phases-summary.json).

| Cold Blot2 path | Wall median | Paired difference vs ordinary | Pairs won |
|---|---:|---:|---:|
| Ordinary checking | 1,513.41 ms | | |
| Stable-scope replay | 1,497.52 ms | −5.34 ms | 14/25 |
| Replay with the worker directory | 1,505.51 ms | +6.33 ms | 11/25 |

The paired interval for the directory arm against ordinary
checking is −24.06 to +36.68 ms. Against stable-scope replay
the difference is −0.73 ms, with an interval of −32.11 to
+28.50 ms. The comparison retains every round.
[Cold summary](lane-cold-summary.json) · [Raw timings](lane-cold.json).

## Verify ordered state

All 18 output checks match the pinned Wasm64, checked IR,
and warnings at one, four, and eight jobs. The directory
arm uses the worker-built payload and installs all three
checkpoints in all six of its proof runs.
[Output proof](lane-proof.json) · [Path checks](lane-proof-summary.json).

The ordered terminal audit uses the directory and matches
1,607,143 typed node rows and 113,751 symbol rows, with
the same specialization rows as the serial check. The
previous scratch and index differences remain in the
additional checker tables.
[Ordered audit](lane-audit.log.gz).

With experimental flags disabled, the lane binary matches
all 10,061 usual output and diagnostic comparisons against
the preceding compiler. [Ordinary equivalence](ordinary-equivalence.json).

## Locate serial work worth moving

Three diagnostic traces of ordinary checking reproduce the
pinned Wasm and warnings. They record function entry and
exit and the resolved call sites of the launch and all
three checkpoints. The time windows below are elapsed time
inside that instrumented checker, from the first observed
body entry to the final body return.

| Serial window | Range across three runs | Body entries |
|---|---:|---:|
| Before the current worker launch | 100.1–107.1 ms | 4,361 |
| Current launch to first adoption | 43.1–44.9 ms | 1,924 |
| Between first return and second adoption | 0.22–0.26 ms | 12 |
| Between second return and third adoption | 0.43–0.44 ms | 20 |
| After the third return | 15.1–15.2 ms | 680 |

The ordinary `check` subtree accounts for 66.7–70.2 ms
before launch. The `compile` subtree accounts for 39.6–41.5 ms
of the ordered work from launch to the first adoption. The
largest remaining subtree after the third return, dependency
CLI `process`, takes 9.4–9.7 ms. The windows are not
estimates of speedup.
[Serial timeline](serial-timeline.json) ·
[First trace](trace-1.tsv.gz) · [Second trace](trace-2.tsv.gz) ·
[Third trace](trace-3.tsv.gz).

Keep the verified stable-scope shortcut for the near term.
Its previous 1.3–1.4 ms phase saving required only a local
identity check. The directory adds packet work and has no
measured cold benefit.

The larger target is to move part of the ordered `compile`
predecessor into a worker scheduled alongside `check`.
Earlier lookahead on those two siblings found roughly
48 ms of overlap and 95 extra body entries in the early
worker. A useful next test would retain the current
checkpoint chain and validate worker results only where
the ordered predecessor would otherwise do the same check.
Publish ready shared callees by specialization key and
hold worker-local rows until ordered adoption. The 39.6–41.5 ms
predecessor subtree is the measured pool of work. Publication,
contention, and unresolved dependencies reduce the gain
available from it.
[Earlier sibling trace](../../../2026-11-30/parallel-typechecking/larger-sibling/README.md).

## Reproduce

Generate `scratch-v2.c` and the scratch runner from the
[previous experiment](../checker-join-arenas/README.md#reproduce).
Apply the directory and optional encoding-lane patches to
the C. Apply the runner patch to the preceding runner.

```sh
python3 "$experiment/directory.py" "$tmp/scratch-v2.c" "$tmp/directory.c"
python3 "$experiment/lane.py" "$tmp/directory.c" "$tmp/lane.c"
python3 "$experiment/runner.py" "$tmp/measure-scratch.py" "$tmp/measure.py"
for source in directory lane; do
    clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/$source.c" -lm -ldl -pthread \
        -o "$tmp/goosew-$source"
done
```

The generated C SHA-256 values begin with
`7b89ab26c359` and `e5cb0e6a45f0`. The binaries begin
with `9a37a2ccdb0b` and `ac4e31885711`. Keep the prior
frozen inputs, peer tokens, and guards. Use these comparisons
in place of its `--layout-variants` and scratch arena plan.

- Use `--directory-variants worker coordinator --phase-stats
  --profile-parts --rounds 9 --no-proof` on the first binary.
- Use `--directory-variants worker` on the lane binary and
  repeat the phase flags. Use `--rounds 25 --no-proof` in
  plain output mode for cold comparison and `--rounds 0`
  for the proof.
- Use the prior single-arm ordered audit with `--node-directory
  worker --three-audit-prepare`.

Run `analyze.py REPORT SUMMARY` with the raw report and its
adjacent compressed log.

To reproduce the serial trace, generate the diagnostic C
from `lane.c` with `timeline.py`. Compile it with the same
Clang flags. Run `capture-timeline.py COMPILER lane-cold.json
OUTPUT-DIRECTORY` pinned to CPUs 0–7. Pass the resulting
`timeline.tsv`, `timeline-phases.json`, and a summary path
to `timeline-summary.py`.
