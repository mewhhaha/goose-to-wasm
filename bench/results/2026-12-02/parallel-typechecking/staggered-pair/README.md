# Start the Blot2 compile worker before effectHeaders checks

The coordinator starts the `compile` worker at `effectHeaders` entry
and starts `lower` at its return. Both workers still install in ordinary
order and bypass 1,498 ordered body entries. The early worker checks
six more bodies than the previous `compile` worker and adds the same
60 specializations. Ordinary `compile` adds 47. The relocation plan
maps those additional allocations against the actual ordered state.
[Untrimmed state proof](proof-untrimmed.json) · [Trimmed state proof](proof-trimmed.json).

## Use the earlier input

The [ordered region traces](../body-schedule/README.md) measure
10.19–10.94 ms between `effectHeaders` entry and return. The previous
pair starts both workers after the return. The staggered pair forks
`compile` before checking `effectHeaders` and forks `lower` after it.
Both result buffers are configured before the first fork and remain
separate. Each worker uses the ordinary checking function and keeps a
separate checker's allocations. The coordinator validates every
install at its original call. A late or rejected result leaves the
ordinary check available.
[Measured window](launch-window.json) · [Launch implementation](build.py).

In three observer rounds, the earlier worker finishes 34.10–37.78 ms
before ordinary `compile` demand. The simultaneous workers finish
15.18–20.71 ms before demand in the same comparison. These traces
leave ordinary body checking in place and precede encoding and
installation. The early packet transfers 18.36 MB of actual worker
bytes and writes 23.34 MB to the ordered checker. These volumes are
approximately the same as the previous `compile` plan.
[Observer runs](observe.json) · [Transfer geometry](layout.json).

## Keep separate inherited page plans

The early `compile` trace touches 12,901 of 60,701 inherited table
pages. Its plan omits 24,976 pages, covering 6,077 coordinator writes
in that trace. The later `lower` plan omits 29,456 pages, covering
3,332 writes. Each fork applies its own plan and restores the
coordinator's fork advice immediately afterward. A range absent in
one worker can remain accessible in the other. The coordinator may
still share pages with the earlier worker when the later fork occurs.
Both worker images reserve omitted ranges as inaccessible.
[Early access trace](early-trace.log.gz) · [Early plan analysis](early-access.json) ·
[Later plan analysis](late-access.json).

Two separate eight-job Wasm64 proofs install both results with
identical Wasm, warnings and raw specialization, binding and lookup
tables. The trimmed proof uses both page plans and the untrimmed
proof isolates the schedule and earlier checker state.

The trimmed pair also installs both results for checked IR and
direct Wasm64 at one, four and eight jobs. All six configurations
match ordinary output, warnings and ordered tables. Omitting node
page 10322 from the early `compile` image trips its read guard.
`lower` still installs and ordinary `compile` produces identical
results. With the experiment disabled, 10,061 corpus comparisons
match the previous executable.
[Twelve installs](matrix.json) · [Early guard rejection](reject.json) ·
[Ordinary equivalence](ordinary-equivalence.json).

## Measure the install window

Nine rotating rounds use one Clang 23.1.5 `-O2` executable, frozen
Blot2 and stdlib inputs, CPUs 0–7 of an AMD Ryzen 7 7800X3D, and direct
`-O0` Wasm64 with eight jobs. There is no compiler cache or Wasm host.
Both worker arms use the same 20 ms wait budget. All 27 outputs and
warnings match and both arms install both results nine times.

| Cost | Simultaneous workers | Staggered workers |
| --- | ---: | ---: |
| Median `lower` install | 5.07 ms | 2.78 ms |
| Median `compile` install | 13.12 ms | 5.08 ms |
| Median prefix through `compile` entry | 73.08 ms | 75.45 ms |
| Paired pure check change vs ordinary | −19.15 ms | −24.08 ms |

The staggered `compile` packet is ready at every install. Its median
lead after checking the ordered preimage is 10.22 ms. Staggering saves
7.24 ms of pure checking at the paired median compared with simultaneous
workers, with a resampled interval of −13.77 to −1.13 ms. The interval
against ordinary checking is −35.12 to −18.05 ms. The coordinator makes
1,431 more prefix faults than with simultaneous workers at the paired
median. Timing the prefix from `effectHeaders` entry includes both forks
and uses the same boundary across all three arms.
[Phase runs](phase.json) · [Paired phase analysis](phase-summary.json).

## Cold builds and trial order

All 21 staggered and 21 simultaneous trials in the three-arm cold
series install both results with identical Wasm and warnings. The
median staggered `compile` install remains 5.05 ms with no wait.
The paired staggered change is +3.99 ms against ordinary checking,
with an interval of −22.46 to +19.55 ms. Against the simultaneous
pair it is −5.76 ms, with an interval of −18.74 to +13.30 ms.
[Three-arm cold runs](cold.json) · [Paired analysis](summary.json).

The original two-arm rotation happened to put ordinary checking first
in every pair. The runner now reverses complete rotation cycles. The
35-run fixed-order repeat remains available as a separate observation.
It has a paired median of −10.79 ms and an interval of −24.53 to +3.82 ms.
[Fixed-order repeat](repeat.json) · [Fixed-order analysis](repeat-summary.json).

The corrected repeat has ordinary first in 16 pairs and the staggered
workers first in 16. The paired median is **9.90 ms faster** across
32 rounds and the interval is −30.92 to +18.44 ms. Both plan results
install in every worker trial and all outputs match. Combining this
repeat with the three-arm comparison gives a paired median of
**8.60 ms faster over 53 pairs**, with an interval of **−21.94 to
+10.99 ms**. The first cold series and the corrected repeat still
admit a cold slowdown, despite the repeatable pure-check gain.
[Balanced repeat](balanced.json) · [Balanced analysis](balanced-summary.json) ·
[Combined cold analysis](balanced-combined.json).

## Restore huge pages before lifetime analysis

The staggered checker leaves just **58 MiB** of node rows backed by
huge pages at the lifetime handoff in two layout checks, compared
with **98 MiB** in ordinary checking. The existing handoff can use
`MADV_COLLAPSE` on live node, type, symbol and node-extra input pages.
In the matched layout proof it restores the nodes, types and symbols
to the ordinary huge-page totals. Wasm, warnings and ordered tables
match and both worker checkpoints install.
[Initial layout](life-layout.json) · [Restored layout proof](life-restore-proof.json).

Eleven profiling rounds run ordinary, staggered, and staggered with
restoration. All 44 worker results install and all 33 outputs match.
The uncorrected staggered phase adds 3,656 coordinator faults during
lifetime analysis at the paired median versus ordinary. Restoration
avoids 763 of those faults at the paired median and takes 4.45 ms
at the arm median. It reduces coordinator lifetime user CPU by 18.54
ms at the paired median, with an interval of −59.74 to +0.84 ms.
Including the restoration cost, lifetime wall time changes by
−9.95 ms versus staggered without restoration, with an interval of
−27.15 to +9.74 ms.
[Lifetime phase runs](life-phase.json) · [Paired lifetime analysis](life-analysis.json).

In 32 balanced cold pairs, restoration and staggered checking
together take **18.43 ms longer** at the paired median than
ordinary checking. The interval spans −14.39 to +92.49 ms.
Host load rises over the series. Both worker results install in
all 32 trials and the 64 Wasm outputs and warnings match. This
series leaves the staggered checker without restoration as the
reference for follow-up work.
[Cold restoration run](restore-cold.json) · [Paired analysis](restore-cold-summary.json).

## Remaining opportunities

Starting `compile` earlier removes the wait seen in the
[private-page experiment](../projected-lower-pages/README.md). Further
work on its arrival time has less room. A smaller follow-up can keep
the node ranges on whole huge-page boundaries when applying
`MADV_DONTFORK`. This may preserve ordinary layout through the
handoff and avoid some of the 4.45 ms reclamation cost. It also leaves
more coordinator-written pages shared with the workers. A matched
phase test would quantify the lost prefix savings and the page
coverage preserved at lifetime entry.
[Whole-window follow-up](../whole-node-pages/README.md).

The larger storage change would let more workers share immutable
syntax and declaration inputs directly. Keeping local typed rows and
specialization requests out of the coordinator's writable tables could
reduce the system cost of running these two checks and admit larger
batches. That requires an ordered effect and specialization protocol.
The [schedule replay](../body-schedule/README.md) estimates 97 ms after
its modeled publication charge, with dependency validation assumed.

## Reproduce

Generate `pair-omit.c` and the simultaneous worker plans from
[the snapshot experiment](../compile-snapshot/README.md#reproduce).
Set `study` to this directory and `tmp` to scratch storage.

```sh
python3 "$study/build.py" "$tmp/pair-omit.c" "$tmp/stagger.c"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
  "$tmp/stagger.c" -lm -ldl -o "$tmp/goosew-stagger"
```

Run the [ordinary probe driver](../lower-body-batch/probe.py) with the
frozen entry, library and expected hashes. Set
`GOOSE_LOWER_CONTINUE_COMPILE=1` for the whole `compile` checkpoint.
Use `effects:compile-stagger` for the observer and for collecting
the two before/after captures. Use `compile-stagger-track` as the
install worker on the raw plans with `GOOSE_LOWER_COW_WINDOW=1` to
collect the early access trace. Use `compile-track-lower` to collect
the later worker's trace. Pass each trace to the
[page plan generator](../compile-snapshot/plan.py) with `--granule 16`.
The [matrix runner](matrix.sh) reproduces these steps for checked IR
and direct Wasm64 at one, four and eight jobs.

Use `ordinary install:alternate install:fast-wait` with
`--install-at effects --install-worker compile-stagger-omit` and both
staggered packet plans. Set `GOOSE_LOWER_STAGGER_PLAN` to the early
page plan and `GOOSE_LOWER_COW_PLAN` to the later plan. Set
`--alternate-worker compile-pair-omit --alternate-snapshot-plan UNION`
and `--alternate effects SIMULTANEOUS_COMPACT_DIR`. Use
`--alternate-wait --wait-us 20000`. Set `GOOSE_LOWER_COW_WINDOW=1`
and use `--stats` for the nine-round phase comparison. Clear that
variable and omit `--stats` for 21 three-arm cold rounds or the
32-round balanced two-arm repeat.

To profile lifetime, keep the same packet and page plans in both
worker arms. Use `--alternate-worker compile-stagger-omit` and point
`--alternate effects` to the staggered plan. Set
`GOOSE_POSTCHECK_PROFILE=1` and `--alternate-promote inputs`. Add
`GOOSE_POSTCHECK_LAYOUT=1` only for the separate geometry proof.
Run `lifetime.py` on the instrumented result to summarize the
coordinator counters and include restoration cost.
Use `ordinary install:alternate`, 32 rounds, and the same promotion
option for the plain restoration comparison. Clear
`GOOSE_POSTCHECK_PROFILE` and omit `--stats` for that run.
[Tool and plan hashes](versions.json).
