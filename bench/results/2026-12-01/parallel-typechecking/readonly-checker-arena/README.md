# Keep source pages mapped during a parallel Blot2 check

The early `compile` worker replaces 909 serial body checks and
47 specializations. The previous [shared-backing experiment](../shared-checker-image/README.md)
reduced staging by 5.66 ms and increased the coordinator prefix
by 14.08 ms. It remapped 130.62 MB, including tables the coordinator
continues writing. This follow-up selects quiet source and token
pages and preserves their coordinator mappings through the handoff.

## Share the read-only ranges

The plan uses the prior [combined access inventory](../compile-predecessor/inventory-matrix.log.gz)
covering checked IR and Wasm at one, four, and eight jobs. It
selects mostly contiguous blocks, each with at least one quarter
of its pages used by the worker and zero observed writes by
both threads. Eight extents totaling 45.09 MB receive shared
backing as the parser populates them.

The coordinator changes those extents to read-only at launch.
The worker and its immutable baseline can then map the backing
without copying its input. A coordinator store detaches only the
affected page into a writable private map, leaving the worker's
old bytes intact. The launch restores normal coordinator access
after the worker joins. The checker still stages all other live
pages with the guarded private checkout.
[Selected ranges](plan.txt) · [Plan summary](plan.json).

The smoke uses 36.26 MB of shared pages and copies 69.66 MB,
down from 105.92 MB in the earlier checkout. The coordinator
detaches zero pages in the normal run. The separate injected
store detaches one page and produces the same module and
warnings. The ordered trial matches 1,341,126 node rows and
all 39 state tables. All 12 ordinary and read-only outputs
match in the one-, four-, and eight-job matrix.
[Smoke](smoke.json) · [Guard and audit log](smoke.log.gz) · [Output proof](proof.json).

The performance screen also tries two independent runtime
changes. One reuses the native compiler pool for synchronous
copy blocks, avoiding shutdown and startup around the thread
launch. The other aligns the staging map and requests Linux
transparent huge pages. The huge-page marker confirms the
kernel accepted the advice, which does not establish how many
large pages the kernel supplied.

## Measure launch and handoff

The nine-round screen uses one executable, eight jobs, the frozen
Blot2 input, and direct Wasm64 `-O0` with no compiler cache. It
rotates the arms on CPUs 0–7 of a Ryzen 7 7800X3D. The host was
heavily loaded in the first part of the screen.

| Arm | Stage private worker | Coordinator prefix | Check or join after demand |
|---|---:|---:|---:|
| Ordinary | | 138.08 ms | 66.75 ms |
| Sparse thread | 43.34 ms | 235.07 ms | 40.60 ms |
| Read-only source and tokens | 28.62 ms | 201.03 ms | 30.19 ms |
| Read-only with native pool | 34.58 ms | 195.38 ms | 32.19 ms |
| Read-only with huge-page advice | 15.29 ms | 211.41 ms | 27.69 ms |
| Read-only with both | 19.23 ms | 188.64 ms | 28.59 ms |

Relative to the read-only arm, huge-page advice reduces
staging by 13.43 ms at the paired median. The combination
reduces staging by 9.38 ms and elapsed time through the return
by 14.69 ms. The latter interval spans −44.89 to +16.35 ms.
The ordinary comparison still adds 14.27 ms through return
at that paired median. The smaller staging interval is useful
for selecting a candidate, while the complete build needs a
separate comparison under lighter load.
[Phase runs](phases.json) · [Paired summary](phases-summary.json).

## Measure cold compilation

The cold series compares the two huge-page arms with ordinary
checking in one executable, with timing instrumentation disabled.
Each arm compiles 25 times at eight jobs, with rotated order,
frozen sources, no compiler cache, and direct Wasm64 emission.
All 50 worker runs install and produce the exact Wasm and warning
hashes. The coordinator reports zero detached pages throughout.

| Arm | Wall median | Paired median change | Resampled interval | Pairs won |
|---|---:|---:|---:|---:|
| Ordinary | 1,561.63 ms | | | |
| Huge-page advice | 1,564.17 ms | +9.34 ms | −10.27 to +28.64 ms | 11 of 25 |
| Huge-page advice and native pool | 1,573.92 ms | +19.45 ms | −7.67 to +31.88 ms | 8 of 25 |

Staging in the two worker arms now takes about 11.9 ms. They
finish about 12 ms before demand. The worker's shorter staging
interval remains a local gain. Neither arm establishes a cold
speedup. The same binary also matches checked IR, Wasm, and
warnings in the supplementary 18-run output matrix. With both
runtime options enabled, omitting a required node page still
rejects the worker and falls back to the exact ordinary build.
[Cold runs and proof](cold.json) · [Paired summary](cold-summary.json) ·
[Guard trace](guard.log.gz).

Read-only staging without the runtime changes is 14.59 ms
faster at the paired median over 17 cold rounds under more
host contention. It wins 10 pairs and the interval spans
−29.98 to +52.85 ms. The independent 35-round repeat has
wall medians of 2,827.05 ms ordinary and 2,813.18 ms read-only.
Its paired median is −13.83 ms, with 19 wins and an interval
of −62.64 to +41.45 ms. The host was quiet when the repeat
started and became busy during the run. Both series include
all their pairs. The repeat still leaves the cold gain uncertain.
[Read-only cold runs](readonly-cold.json) · [Paired summary](readonly-cold-summary.json) ·
[Independent repeat](readonly-repeat.json) · [Repeat summary](readonly-repeat-summary.json).

A separate 13-round instrumented control
runs the same file-backed input with ordinary checking and no
worker. That backing-only arm moves cold wall time by −54.71 ms
and pure checking by −6.35 ms, with intervals spanning both
directions. The control cannot isolate a cost from file backing
alone. A separate process map sample confirms the ordinary path
really maps all eight shared extents totaling 45.09 MB. Relative to
backing alone, the read-only thread saves 5.44 ms through the
ordered return at the paired median, with an interval of −18.72
to −0.21 ms. It adds 17.09 ms of coordinator system CPU during
the measured prefix. The cold difference against the same
control remains uncertain.
[Backing-only control](control.json) · [Control summary](control-summary.json) ·
[Mapping proof](control-mappings.json).

The tuned ordered audit also matches all 39 tables and the
1,341,126 checked node rows. With the worker flags disabled
there are zero differences in 10,061 corpus output and diagnostic
comparisons against the preceding executable.
[Ordered audit](audit.log.gz) · [Ordinary equivalence](ordinary-equivalence.json).

## Size the next change

A local improvement can reduce late ownership reconciliation,
which takes 9.35 ms at the median in the huge-page phase
arm. That is the measured ceiling for eliminating that phase
at this one join. Only the portions that depend exclusively on
immutable worker records can move ahead of demand. Canonical
ID and expansion checks still need the ordered coordinator state.

For a larger change, check the `run` subtrees once and publish
`initOpen` and `complete` independently as they return. The
[ready-group traces](../../../2026-11-30/parallel-typechecking/ready-groups/README.md)
have enough lead at launch 10092 for both groups if the results
reach the coordinator within 10 ms after each body and each
merge takes 10 ms. Replaying only the three largest named
groups from those five traces gives 33.7 ms at the median
after allowing for another 11.89 ms of staging. Using 18.45 ms
for publication reduces the estimate to 21.1 ms with the same
merge budget, and usually leaves `complete` as the only group.

The replay knows the recorded deadlines, keeps worker completion
times fixed, and advances subsequent demand after each adoption.
It estimates opportunity within the observed trace and excludes
changes in contention and allocation order. Treat its assumed
publication and merge costs as experimental thresholds. Earlier
launches achieved matching checked nodes but found effect-state
differences. The next correctness gate is the full ordered body
and effect audit at those early returns, with worker updates
carried in body-local storage.
[Handoff budget](next-window.json) · [Timing inputs](../../../2026-11-30/parallel-typechecking/ready-groups/measurements.json.gz).

## Reproduce

Generate `backed.c` and `measure-backed.py` as described in the
[shared-backing experiment](../shared-checker-image/README.md#reproduce).
Set `experiment` to this report directory and `tmp` to scratch.
Use Clang 23.1.5 with the same flags as before.

```sh
python3 "$experiment/plan.py" \
    "$experiment/../compile-predecessor/inventory-matrix.log.gz" "$tmp/plan.txt" "$tmp/plan.json"
python3 "$experiment/build.py" "$tmp/backed.c" "$tmp/readonly.c"
python3 "$experiment/tune.py" "$tmp/readonly.c" "$tmp/tuned.c"
python3 "$experiment/runner.py" "$tmp/measure-backed.py" "$tmp/measure.py"
for source in readonly tuned; do
    clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/$source.c" -lm -ldl -pthread \
        -o "$tmp/goosew-$source"
done
```

The C digests start with `39fdcb1fb2f0` and `da5113f7d6c9`.
The executable digests start with `3552122999a6` and `39a4541cacbb`.

Run `measure.py COMPILER REFERENCE REPORT` pinned to CPUs 0–7.
Use `relocation-directory/lane-cold.json` for the frozen input,
flags, and output hashes. Supply `--private-plan read-plan.txt`
from the private thread experiment and `--arena-plan plan.txt`
from this report.

- The smoke uses `goosew-readonly` and `--variants ordinary
  fast-sparse-checkout readonly-sparse-checkout
  trial-readonly-sparse-checkout write-readonly-sparse-checkout --profile`.
- The matrix uses `goosew-readonly` and `--variants ordinary
  readonly-sparse-checkout --proof --rounds 0`.
- The nine-round phase screen uses `goosew-tuned` and `--profile`.
  The arms are `ordinary fast-sparse-checkout readonly-sparse-checkout
  pool-readonly-sparse-checkout huge-readonly-sparse-checkout
  tuned-readonly-sparse-checkout` in that order.
- Use the private thread's `analyze.py` with the timing report,
  summary output, and `--compare fast-sparse-checkout --compare
  readonly-sparse-checkout` for the phase comparison.
- The cold series uses `goosew-tuned --rounds 25 --proof` with
  `--variants ordinary huge-readonly-sparse-checkout
  tuned-readonly-sparse-checkout`. Summarize with `--compare
  huge-readonly-sparse-checkout`.
- The guard injection uses `tuned-readonly-sparse-checkout` with
  `--allow-rejected` and `read-guard-only.txt` as the private plan.
- The tuned ordered audit runs
  `--variants trial-tuned-readonly-sparse-checkout --profile`.
- The read-only cold run uses `--variants ordinary
  readonly-sparse-checkout --rounds 17`. Use `--rounds 35` for the repeat.
  The instrumented control
  uses `--variants ordinary arena-control readonly-sparse-checkout
  --profile --rounds 13` and adds `--compare arena-control` when
  summarizing. For the mapping proof, compile the frozen input
  with `GOOSE_COMPILE_READONLY_ARENAS=1` and
  `GOOSE_NATIVE_LIVE_ARENAS` pointing to `plan.txt`, and sample
  `/proc/PID/maps` for mappings of `memfd:goose-checker-arenas`.
- Compare ordinary outputs with `tests/output_equivalence.py`,
  using `goosew-backed` as baseline and `goosew-tuned` as candidate
  at eight jobs.
- Run `next-window.py MEASUREMENTS OUTPUT` with the archived
  `ready-groups/measurements.json.gz` for the handoff budget.
