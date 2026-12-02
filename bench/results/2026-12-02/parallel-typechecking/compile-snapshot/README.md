# Exclude coordinator-only pages from the Blot2 compile worker

Omitting 93 ranges from the worker's inherited image saves **8.07 ms
of coordinator system CPU** at the paired median. The worker still
installs the full `compile` result, replacing 909 ordered body checks.
Guarded omission brings the paired median of the separate cold series
within 0.81 ms of ordinary checking. A repeatable cold speedup remains
unproven. This is a frozen-input native prototype that uses the
[existing ordered installer](../lower-predecessors/README.md).

## Locate the conflicting pages

The trace starts when `effectHeaders` returns and ends at ordered
`compile` entry for the coordinator, and after packet publication for
the worker. It tracks complete pages inside live, region-owned tables.
The parent opens pages at first write and the child at first access.
The trace spends time on faults and includes the ordinary output and
specialization order checks. Its timings are separate from the phase
and cold runs.

Of 62,339 inherited table pages, the worker touches 13,701. The
coordinator writes 6,506, and 5,871 of those never enter the worker's
access set. In nodes alone, the coordinator writes 3,541 pages and the
worker never touches 3,422 of them. The 64 KiB grouping covers 5,277
coordinator writes, including 3,240 node pages and 557 effect-list
pages. The plan holds page ranges and live table geometry.
[Access trace](trace.log.gz) · [Grouping analysis](omit-16.json).

| Relative page group size | Omitted pages | Coordinator writes covered | Ranges |
| --- | ---: | ---: | ---: |
| 4 KiB | 29,335 | 5,871 | 211 |
| 16 KiB | 28,348 | 5,650 | 140 |
| 64 KiB | 25,696 | 5,277 | 93 |
| 2 MiB | 5,632 | 805 | 6 |

A broad 64 KiB plan also excludes untouched pages whose contiguous
ranges contain no recorded coordinator writes. It omits 37,456
pages across 299 ranges and covers the same 5,277 writes. The primary
performance screen uses the narrower 93-range plan.
[4 KiB](omit-1.json) · [16 KiB](omit-4.json) · [2 MiB](omit-512.json) ·
[Broad plan analysis](omit-all-16.json).

## Guard the omitted ranges

The coordinator marks the selected memory `MADV_DONTFORK` at launch,
then restores its advice immediately after fork. The child reserves
each hole as inaccessible before checking. The eight-job Wasm64 state
proof compares ordinary checking, the full image and the trimmed
image. Both worker arms install and reproduce Wasm, warnings and
raw specialization, binding and lookup tables. A deliberate read from
an omitted node page retires the worker before publication and
reproduces the same ordinary outputs and state.
[Output proof](proof.json) · [Guard rejection](reject.json).

## Measure the prefix separately

All measured variants use frozen Blot2 and stdlib, Clang 23.1.5 `-O2`,
CPUs 0–7 of a Ryzen 7 7800X3D, and direct `-O0` Wasm64 with eight jobs.
They use no compiler cache and no Wasm host. The instrumented screen
rotates five arms across nine rounds. Both active worker arms install
all nine results. The idle arms keep the inherited memory until ordered
`compile` entry and execute that check on the coordinator.

| Snapshot | Median coordinator prefix | Median prefix system CPU | Median prefix minor faults |
| --- | ---: | ---: | ---: |
| Ordinary | 59.39 ms | 2.61 ms | 2,032 |
| Idle worker, full | 82.79 ms | 23.71 ms | 13,392 |
| Idle worker, trimmed | 74.11 ms | 16.68 ms | 8,116 |
| Active worker, full | 83.77 ms | 23.60 ms | 13,348 |
| Active worker, trimmed | 77.08 ms | 14.93 ms | 7,864 |

Trimming saves the idle worker **8.13 ms** of prefix wall time with a
paired interval of −17.96 to −6.65 ms. It avoids 5,275 faults at the
paired median. With active workers, trimming saves 8.07 ms of
coordinator system CPU and 5,485 faults at the paired medians. The
system CPU interval is −11.36 to −2.15 ms. The active prefix still
adds 18.03 ms versus ordinary checking. Its pure-check change versus
ordinary is −2.10 ms at the paired median and the interval spans
−35.49 to +6.24 ms.
[Phase runs](phase.json) · [Paired analysis](phase-summary.json).

## Give the child fresh scratch backing

The second prototype selects complete native region pages between the
current allocation top and the prior high-water mark. The parent
marks those pages `MADV_WIPEONFORK` at launch, then restores its
previous fork behavior. The child keeps the native addresses and gets
private zero-filled pages when it touches these retired allocations.
Four ranges cover 53,886,976 bytes in the audited eight-job run. The
combined install preserves Wasm, warnings and raw ordered tables.
[Scratch implementation](retired-scratch.c) · [State proof](wipe-proof.json).

Both reduced worker images install and match the ordinary checked IR,
direct Wasm64, warnings and raw ordered tables at one, four and eight
jobs. The one-job runs have no eligible retired scratch pages. The
other runs freshen all four ranges. The install plans and omission
geometry are specific to each job count and output mode.
[Twelve installs](matrix.json) · [Omission plans](matrix-plans).

Fresh scratch backing avoids a further **1,676 coordinator prefix
faults** in the nine-round phase screen. The paired prefix wall
change versus the trimmed image is −2.85 ms, with a resampled
interval of −3.97 to +0.02 ms. Pure checking is 20.79 ms faster
than ordinary at the paired median and wins all nine comparisons.
The trimmed image alone is 16.46 ms faster in the same comparison.
These are phase measurements, which vary from the preceding series.
[Fresh backing phase runs](wipe-phase.json) · [Paired analysis](wipe-summary.json).

The 19-round cold series uses the same executable for all three
arms with phase and ordered-state timing disabled. All 57 outputs
and warnings match, and each worker arm installs all 19 results.

| Arm | Wall median | Paired change vs ordinary | Resampled interval | Wins |
| --- | ---: | ---: | ---: | ---: |
| Ordinary | 1,735.17 ms | | | |
| Trimmed image | 1,698.37 ms | +0.81 ms | −37.95 to +60.84 ms | 9/19 |
| Trimmed image and fresh scratch | 1,718.74 ms | +18.76 ms | −27.19 to +108.50 ms | 9/19 |

Wall medians and paired changes differ when load varies within the
series. Fresh scratch reduces faults and shows no additional cold
benefit in this series. The trimmed image is the more economical
starting point for combining worker results.
[Plain cold runs](wipe-cold.json).

## Adopt two independent workers

The second worker starts from the same inherited checker and checks the
earlier `lower` body while the first checks `compile`. The coordinator
adopts them in ordinary order and displaces **1,498 body entries**.
The paired workers use the checked-row transfer format and relocation
plans from the preceding experiments.
Both proof runs install both results and produce identical Wasm,
warnings and final specialization, binding and lookup tables. One
uses the full image and one omits pages outside the union of the two
worker read sets.
[Two workers](pair.py) · [Full image proof](pair-proof.json) ·
[Trimmed image proof](pair-trim-proof.json).

The union plan covers 3,199 coordinator writes versus 5,277 for the
single worker. Of the 6,506 coordinator writes, `lower` alone needs
2,138 pages and `compile` alone needs 75. Both workers touch another
560. The node table accounts for 1,289 of the `lower`-only pages.
[Lower trace](lower-trace.log.gz) · [Read-set union](omit-pair-16.json).

The two trimmed workers install all 18 results in nine phase rounds.
Relative to the single trimmed worker, the coordinator reaches
`compile` 12.02 ms earlier at the paired median, and its prefix
uses 2,308 more minor faults and 5.62 ms more system CPU. The median
`lower` install takes 5.09 ms. The median `compile` install takes
12.63 ms, including a 7.17 ms median wait. The single worker installs
`compile` in 5.88 ms at its median. The paired median pure-check
change from adding `lower` is −5.12 ms, with a resampled interval
of −16.16 to +25.76 ms.
[Phase runs](pair-phase.json) · [Paired analysis](pair-phase-summary.json).

All 51 outputs and warnings match in the first plain cold comparison.
Both worker checkpoints install in every paired run. The two-worker
arm is 7.18 ms faster at the paired median over 17 rounds. Its interval
spans −33.06 to +43.47 ms and it wins nine comparisons. The single-worker
arm is 1.22 ms faster at its paired median in the same series.
[Cold runs](pair-cold.json) · [Paired analysis](pair-summary.json).

A separate 31-round cold repeat has a paired median of **3.56 ms
faster** and an interval of −25.02 to +21.31 ms. All 31 worker runs
install both results and produce identical Wasm and warnings. Across
the two cold series the paired median is **5.37 ms faster**, with 25
wins in 48 comparisons. Resampling pairs within each series gives an
interval of **−18.93 to +21.31 ms**. The direction repeats at the
medians and the data still admit a cold slowdown.
[Repeat](pair-repeat.json) · [Repeat analysis](pair-repeat-summary.json) ·
[Combined analysis](combined-cold.json).

The two-arm runner at this commit places ordinary checking first in
every pair. The staggered launch follow-up corrects the ordering and
reruns the comparison with equal counts in each order.
[Balanced-repeat follow-up](../staggered-pair/README.md).

## Remaining opportunities

A short experiment can supply the 2,138 `lower`-only pages through
a private image for that worker and omit them from the inherited
image. Those pages total 8.35 MiB, before any rounding for contiguous
ranges. The relevant ceiling is the measured 5.62 ms rise in
coordinator system CPU. This approach trades a small staging copy
and extra mapping checks for fewer coordinator faults.
[Private page experiment](../projected-lower-pages/README.md).

In a standalone mapping test, a parent waits for a forked child to
exit and writes one byte per page across 64 MiB. A read/write
protection toggle adds 1.32 ms and leaves all 16,384 write faults.
`MADV_POPULATE_WRITE` takes 3.81 ms and the following writes take
0.28 ms, versus 9.43 ms for the unprepared writes. The resulting
5.34 ms saving is for the isolated mapping. Applying it to Blot2
would first require identifying later writes to pages that are
already private by ordered return.
[Mapping control](write-permissions.c) · [Eight rounds](write-permissions.tsv).

A larger change would leave parsed syntax and global inputs
immutable and keep mutable checking rows in worker-owned arenas.
This needs ordered specialization and effect publication across
body boundaries, but avoids both retaining and pruning a full
checker snapshot. The [body schedule replay](../body-schedule/README.md)
estimates up to 97 ms after a modeled 20 µs per completed-body
publication. That estimate assumes typed dependencies can be
validated without replaying the original checks.

## Reproduce

Start from `independent-fast.c` and the raw and sparse `effects:compile`
plans in the [preceding experiment](../lower-predecessors/README.md#reproduce).
Set `study` to this directory and `tmp` to scratch storage.

```sh
python3 "$study/build.py" "$tmp/independent-fast.c" "$tmp/snapshot.c"
python3 "$study/scratch.py" "$tmp/snapshot.c" "$tmp/wipe.c"
for stage in snapshot wipe; do
  clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/$stage.c" -lm -ldl -o "$tmp/goosew-$stage"
done
```

Use the [probe driver](../lower-body-batch/probe.py), frozen entry and
stdlib, and [frozen output hashes](../body-schedule/verification.json).
Set `GOOSE_LOWER_CONTINUE_COMPILE=1` for the whole `compile` packet.
Run `goosew-snapshot` with `ordinary install --state --trace` and
`--install-at effects --install-worker compile-track --plan RAW_DIR`.
Set `GOOSE_LOWER_COW_WINDOW=1` to measure the prefix and collect the
parent trace. Generate the 64 KiB plan from the installer trace.

```sh
python3 "$study/plan.py" "$tmp/omit-16.txt" "$tmp/omit-16.json" \
    "$tmp/train-1-install.log.gz" --granule 16
```

Set `GOOSE_LOWER_COW_PLAN` to that file for worker variants that omit
pages. The phase screen uses `ordinary effects:compile-idle
 effects:compile-idle-omit install:alternate install:fast --stats`
and `--install-at effects --install-worker compile-omit
 --alternate-worker compile --alternate effects COMPACT_DIR` with nine
rounds. Pass `--plan RAW_DIR --compact-plan COMPACT_DIR`.

Use `goosew-wipe` to compare fresh scratch. Keep the two plan arguments
and set `--alternate-worker compile-omit --install-worker
 compile-omit-wipe`. Run `ordinary install:alternate install:fast`.
Use nine rounds with `GOOSE_LOWER_COW_WINDOW=1` and `--stats` for the
phase run. Clear the variable and omit `--stats` for 19 plain rounds.
Use `summarize.py` for paired timing and checkpoint counts. The guard
proof sets `GOOSE_LOWER_COW_REJECT=1` and verifies `--state` without
requiring the intentionally rejected install.
[Compiler and plan hashes](versions.json).

For the state matrix repeat the capture, training and plan generation
with each `--jobs` value and `--ir` as appropriate. Run `goosew-wipe`
with `ordinary install:fast-wait --state --require 1 --wait-us 50000`
and the matching plans. Use both `compile-omit` and `compile-omit-wipe`
as installation workers.

Generate the two-worker executable by applying `pair.py` to `wipe.c`.
Place both `transfer.546908` and `transfer.660668` in each plan
directory. Capture the `lower` worker's pages with `compile-track-lower`
under the same options as `compile-track`. Generate the union plan
by passing both traces to `plan.py` with `--granule 16`.

For the two-worker comparisons set `GOOSE_LOWER_COW_PLAN` to the union
plan and use `ordinary install:alternate install:fast-wait` with
`--install-at effects --install-worker compile-pair-omit --wait-us 20000`.
Point both plan arguments at directories with two files. Set
`--alternate-worker compile-omit --alternate-snapshot-plan SINGLE_PLAN`
and `--alternate effects SINGLE_COMPACT_DIR` for the one-worker arm.
The order proof uses `--state --require 2` and a 50 ms wait budget.
The repeat uses `ordinary install:fast-wait` with the same union plan,
20 ms wait budget and 31 rounds. Use `repeat.py` with the two plain
cold reports to reproduce the combined interval.
