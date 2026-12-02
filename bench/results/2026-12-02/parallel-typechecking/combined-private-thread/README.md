# Use a private thread for the first of three Blot2 checker workers

The private `compile` thread can run concurrently with the two
later Blot2 workers. The combined build still replaces the three
ordered calls that account for 2,952 body checks. The new launch
uses the prepared checkout and routes generated checker callbacks
through the first worker's thread-local state. The coordinator and
the two forked workers keep their existing ownership and publication
rules.
[Thread callbacks](thread-hooks.c) · [Combined generator](../combined-compile/build.py).

## Verify the three installs

Six installs at one, four, and eight jobs produce the exact checked IR,
Wasm, and warnings. Separate trials at each job count compare the
ordered states after both later calls. An all-ordered trial verifies
40 tables at `compile`, 39 at `initOpen`, and 37 at `complete`.
The private checkout copies 52.02 MB in the eight-job Wasm
configuration. Its proof records require the thread to have used
the prepared views and returned successfully.
[Output proof](proof.json) · [Ordered audits](three-audits.log.gz).

A guarded rejection removes page 10322 from the worker's node
table. The checkout reports the missing page and returns to the
serial `compile` call. Both later results still install and produce
the exact module and warnings.
[Rejection trace](thread-guard.log.gz).

## Compare threads with the first fork

All timing series use the frozen inputs from the
[combined experiment](../combined-compile/README.md), Clang 23.1.5,
and CPUs 0–7 of a Ryzen 7 7800X3D. Cold builds at eight jobs
compile directly to Wasm64 `-O0` without a compiler cache or Wasm
host. The workers use the same guarded payload from the combined
experiment. Each timing arm checks both Wasm and warnings and
requires all the requested installations.

In a nine-round rotating comparison, moving the first check to
a thread adds 4.37 ms to its ordered join at the paired median.
The packet is the same size, 13.08 MB at each median. The thread
uses its own encoder, which takes 28.52 ms at the median compared
with 11.68 ms for the fork's sharded encoder. Both packets still
arrive early. The time from the pair's launch through completion
is 11.22 ms longer with the thread at the paired median.
[Phase comparison](thread-phase.json) · [Paired analysis](thread-phase-summary.json).

## Exclude the checkout mappings and stagger preparation

The checkout can mark its mappings with `MADV_DONTFORK` because
the two later workers only read snapshots of the ordered
coordinator. The eight-job arm excludes about 140 GB of virtual
address space including reserved guard gaps. Its copied input
remains 52.02 MB. The separate preparation switch starts the
later pair's file preparation at the first launch, after parsing,
so it does less concurrent memory work during parsing.
[Launch switches](launch.py).

A new nine-round screen rotates both switches and their
combination. Excluding the maps saves 4.58 ms between the pair
launch and the second return compared with the unmodified
thread at the paired median. Deferring the preparation improves
parsing by 5.62 ms. With both switches, the interval through
the second return improves by 4.32 ms and parsing by 5.84 ms.
The paired whole pure-check change is −3.38 ms and its resampled
interval spans −13.88 to +5.80 ms.
[Layout runs](layout-phase.json) · [Paired analysis](layout-phase-summary.json).

Deferring preparation with the first worker still a fork improves
parsing by 4.96 ms at the paired median and adds 10.73 ms to
pure checking. Its wall change is +13.58 ms at that median,
with a resampled interval of −29.02 to +75.84 ms.
[Fork deferral](fork-defer-phase.json) · [Paired analysis](fork-defer-phase-summary.json).

## Measure the selected thread layout cold

The cold comparison rotates ordinary checking, the three forks,
and the private thread with both layout switches for 25 rounds.
All 75 outputs and diagnostics match.

| First worker | Wall median | Paired change vs ordinary | Resampled interval |
| --- | ---: | ---: | ---: |
| Ordinary | 1,564.75 ms | | |
| Fork | 1,573.16 ms | +10.39 ms | −3.67 to +26.43 ms |
| Private thread | 1,591.06 ms | +15.51 ms | −8.81 to +32.95 ms |

Both experimental arms install all three packets in every round.
The thread wins nine of 25 comparisons against ordinary checking.
The optimized layout passes the prepared output matrix, and the
binary with workers disabled matches the previous compiler on
10,061 corpus output and diagnostic comparisons.
[Cold runs](layout-cold.json) · [Paired analysis](layout-cold-summary.json) ·
[Ordinary equivalence](ordinary-equivalence.json).

## Encode the private packet in four table lanes

The sharded encoder gives each lane read-only access to the
first worker's table headers and guard state. Lanes keep their
own cursors in the existing packet format. A guard failure in
any lane waits for all the encoding threads to finish before the
private checkout rejects the packet. The tag and index-tail
helpers stay serial inside the private worker.
[Shard implementation](shards.py) · [First ordered audit](shards-smoke.log.gz).

Across nine paired phase runs, encoding drops from 26.10 ms to
17.58 ms at the arm medians. The paired change is −9.85 ms,
with a resampled interval from −12.35 to −8.23 ms. The first
packet arrives 11.59 ms earlier at the paired median. The elapsed
time through `complete` changes by +0.86 ms at the paired median,
with a resampled interval from −4.43 to +3.10 ms. The encoding
work finishes before the ordered join in both arms.
[Sharded phase runs](shards-phase.json) · [Paired analysis](shards-phase-summary.json).

The sharded configuration passes the prepared output matrix at
one, four, and eight jobs. An optimized fault-injection build
rejects lane 2, falls back to serial `compile`, and accepts both
later packets. Its Wasm and warnings match ordinary checking.
An initial unoptimized fault build exhausted the native call stack
before reaching the injected guard.
With worker launches disabled the sharded executable also matches
all 10,061 corpus output and diagnostic comparisons.
[Output proof](proof.json) · [Lane rejection](shards-reject.log.gz) ·
[Unoptimized probe](shards-reject-o0.log.gz) ·
[Sharded executable equivalence](shards-equivalence.json).

A separate cold run alternates ordinary checking and the sharded
schedule for 25 rounds. All 50 outputs match and the three installs
succeed in every parallel run. The ordinary and sharded wall medians
are 1,604.05 and 1,598.45 ms. The median of the paired differences
is **+3.22 ms** for the sharded schedule, with a resampled interval
from −8.79 to +18.16 ms and 11 sharded wins. The two cold series
have different ordinary medians, so the layout screen above remains
the direct comparison between the unsharded thread and fork.
[Sharded cold runs](shards-cold.json) · [Paired analysis](shards-cold-summary.json).

## Where the schedule still spends time

The fork remains the reference for another join experiment. In
this screen its `compile` packet is ready 46 ms before demand, and
the ordered join takes 10.61 ms at the median. Moving independent
packet validation and index preparation into that lead time is a
small experiment with an upper bound of roughly 11 ms for this
checkpoint. The coordinator would still assign canonical IDs and
apply writes in order. The
[first fork follow-up](../combined-worker-image/README.md) measured how
much that saves and tested moving snapshot work inside the child.

A larger change would give each worker access to immutable checker
input and keep only its writable rows private. The thread path
copies 52.02 MB of input and returns a 13.08 MB packet for the first
checkpoint alone. Smaller overlays could reduce memory traffic at
launch and installation. This would require separating body-local
writes from global specialization requests and verifying their
ordered replay. The current measurements give sizes and timings for
that work, with no measured speedup yet for the overlay design.

## Reproduce

Build the projected first-worker source from
[the prepared compile experiment](../prepared-compile/README.md#reproduce).
Build the early pair source and its runner as in
[the combined experiment](../combined-compile/README.md#reproduce).
Set `probe` to this report, `combined` to the combined report,
and `tmp` to scratch storage.

```sh
python3 "$combined/discover.py" "$tmp/projected.c" "$tmp/names.txt"
python3 "$combined/build.py" "$tmp/projected.c" "$tmp/declarations.c" \
    "$tmp/names.txt" "$tmp/thread.c" --thread-hooks "$probe/thread-hooks.c"
python3 "$combined/predict.py" "$tmp/thread.c" "$tmp/thread-predict.c"
python3 "$probe/launch.py" "$tmp/thread-predict.c" "$tmp/thread-isolate.c"
python3 "$probe/shards.py" "$tmp/thread-isolate.c" "$tmp/thread-shards.c"
python3 "$probe/runner.py" "$tmp/measure-combined.py" "$tmp/measure-thread.py"
for source in thread-predict thread-isolate thread-shards; do
    clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
        "$tmp/$source.c" -lm -ldl -o "$tmp/goosew-$source"
done
```

The generated C digests begin with `d387d2dea127`,
`57cb8e6c1bc5`, and `7724c9bb2f36`. The binaries begin with
`453e1450b266`, `1e1f20b2a8b5`, and `95b1b48409b5`. Use the combined report's environment and
the two existing guarded mirror plans. Enable
`GOOSE_EARLY_PAYLOAD_PREDICT=1`. Set `--thread-plan` to
the [private read plan](../../../2026-12-01/parallel-typechecking/private-checker-thread/read-plan.txt).
Use the prepared compile report's `touched-{kind}-{jobs}.txt`
and `projected/layout-{kind}-{jobs}.txt` for `--thread-projection`
and `--thread-layout`.

- With the base binary use `--compare-thread --rounds 9 --no-proof
  --profile-parts --serial-spans --prefix-trace` for the phase comparison.
- With the layout binary use `--compare-thread-layout` or
  `--compare-fork-prime` and keep those phase flags.
- Use `--private-first --only trial` and `--private-first --only install`
  with each job count and output kind for the base proof. Set
  `GOOSE_FIRST_NATIVE_STATE=trial` to audit all three joins.
- Run the guarded layout proof with `--private-first --isolate-first
  --defer-pair-prime --rounds 0 --plain-output`.
- For missing-page rejection use the [rejection projection](touched-guard.txt)
  and [layout](layout-guard.txt) and add `--expect-checkout-reject
  --only install --plain-output`.
- Use `--compare-thread-cold --rounds 25 --no-proof --plain-output`
  for the cold series. Summarize the raw data with
  [summarize.py](../combined-compile/summarize.py).
- Use `--compare-thread-shards` with the phase flags for sharded
  publication. Combine `--private-first --isolate-first
  --defer-pair-prime --thread-shards` with `--rounds 0 --plain-output`
  for the proof or `--rounds 25 --no-proof --plain-output` for the
  cold comparison.
- To reproduce the lane rejection, add `--reject-lane 2` when
  generating the sharded C, compile with `-O2`, and add
  `--expect-checkout-reject --only install --plain-output` to the
  sharded runner flags.
