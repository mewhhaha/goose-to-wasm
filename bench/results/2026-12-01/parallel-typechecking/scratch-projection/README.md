# Replay Blot2 bodies with different scratch allocation counts

The receiver can skip Blot2's parse-packet `encode` and `decode`
checks using live results from the other worker. This expands the
[existing batch](../batched-replay/README.md) to 19 bodies and
retains the [shorter joins](../merge-replay/README.md).

## Find the boundary

The two workers execute 149 and 159 body entries inside `checkModule`.
The first divergence is in the CPU profiler call chain. The first
substantial asymmetric check is `diagnostic`, where one worker still
has to check the diagnostic list helper and its specializations. The
full `checkModule` capture reports 7,632 vs 6,581 appended nodes and
42 vs 36 specializations. Most of the reusable work already reaches
the receiver through the existing batch. Its six selected descendants
cover 2.93 ms at the median of three archived traces, including
2.22 ms in `canonicalModule`. This leaves a median 1.97 ms from the
4.85 ms enclosing check before transfer or validation.
[Call paths](module-path.json) · [Full footprint](module-footprint.json)

The next two ready bodies with matching nested checker order, `encode`
and `decode`, differ in integer scratch allocation counts. They change
310 rows to 302 and 619 rows to 586. The two workers agree on every
other event cursor after removing the identified scratch rows. This
covers all 29 and 37 events, including the enclosing events.
[Scratch plans](plan.json) · [Independent event proof](event-proof.json)

## Project the live receipt

The two plans retain ordered indices into the sender's live scratch
rows. The receiver follows each link through any removed entries,
relocates the surviving references, and adjusts every nested event
cursor by the number of retained rows below that position. The
receiver's semantic allocation order still comes from the existing
body replay.

The capture also exposes one builtin-symbol cache update, interval
scratch links, and asymmetric writes to inherited flow stamps.
The installer relocates the cache key's symbol ID and the interval
links. It reconstructs the receiver-only flow stamp from its entry
clock after guarding the existing value. The initial `decode` attempt
found 43 unhandled references to a shared parser namespace token.
The corrected projection retains that guarded field when a qualified
name changes kind and the scope slot itself stays the same.
[Initial rejected `decode`](decode-reject.log.gz)

The shadow run checks all 19 receipts against the ordinary bodies.
For the new pair it matches 418 and 709 inherited node rows, all
staged table appends, 28 and 36 nested events, 40 and 66 call sites,
and six and eight ordered specializations. In the install run both
new bodies return without executing their ordinary checks.
[Shadow proof](stage-v2-summary.json) · [Actual install](install-v2.log.gz)

The inputs and recorded layouts are specific to the frozen workload.
They identify corresponding rows and the relative flow stamp. The
appended checker data comes from the live worker packet.

## Verify installed output

All 24 checked IR and Wasm64 comparisons matched the expected
outputs and warnings at 1, 4, and 8 jobs. Each of the six expanded
pipeline checks bypassed all 19 bodies.

The terminal audit compared ordered specializations and all
1,607,143 node rows and 113,751 symbol rows, with no differences.
Thirty-four of 37 checker-state tables matched byte for byte. The
same scratch row and two index tails differed as in the
[prior terminal audit](../merge-replay/audit.log.gz). The audit installed
all 19 receipts and deliberately exited with SIGABRT after comparison.
With experimental flags disabled, the output-equivalence suite
compared 10,061 corpus outputs and diagnostics with zero differences.
[Proof matrix](proof-summary.json) · [Ordered audit](audit.log.gz) ·
[Ordinary equivalence](ordinary-equivalence.json)

## Measure the frozen build

Twenty-five rotating rounds use the same Clang 23.1.5 binary on CPUs
0–7 of the Ryzen 7 7800X3D, at eight jobs with direct Wasm64 `-O0`
and a fresh compiler process. All 100 cold runs matched the expected
Wasm and warnings. Both newly projected receipts installed in every
candidate round.

| Receiver body | Ordinary check median | Replay median | Paired replay change | Resampled median interval |
| --- | ---: | ---: | ---: | ---: |
| `encode` | 0.273 ms | 0.195 ms | −0.076 ms | −0.093 to −0.068 ms |
| `decode` | 0.590 ms | 0.424 ms | −0.197 ms | −0.209 to −0.148 ms |

Replay includes the receiver's inherited node guards. These local
measurements exclude the sender's checking and publication work.

| Arm | Cold wall median |
| --- | ---: |
| Ordinary checker | 1,531.2 ms |
| Three checkpoints with shorter joins | 1,539.5 ms |
| Shorter joins and 17 receipts | 1,545.9 ms |
| Shorter joins and up to 19 receipts | 1,561.2 ms |

The new selection was 23.9 ms slower at the paired median versus
ordinary (resampled interval −4.1 to +34.9 ms, 8 wins in 25).
Against the previous selection it was 23.9 ms slower at the paired
median (−20.8 to +53.4 ms, 9 wins in 25). The full-build measurements
show no repeatable speedup.
[Cold summary](cold-summary.json) · [Raw timings](cold.json) · [Trace](cold.log.gz)

Seven additional rounds enabled phase stats. Pure checking
(`typecheck_ns` minus `lifetime_ns`) fell by 4.81 ms at the paired
median against ordinary checking (−14.46 to −2.07 ms, 6 wins in 7).
Compared with the 17-body selection, the paired change was −0.59 ms
(−1.82 to +7.89 ms). This measures the checker phase in the
instrumented runs.
[Phase summary](phases-summary.json) · [Phase trace](phases.log.gz)

## Where to spend the next experiment

The incremental change costs one scratch projection at each matching
boundary and displaces about 0.27 ms of receiver work across this
pair. The deadline sweep places the total newly eligible same-order
work at about 0.9 ms before validation and transfer at current lead
times. Broadening scratch projection alone has limited reach.

A larger experiment is to release bodies by stable specialization
key with a record of the dependencies each body actually read. That
would allow the receiver to reuse the overlapping work of a larger
check even when each worker checks different nested bodies. The
additional cost is tracking the dependencies, admitting only work
that is ready, and reconstructing allocations at the ordered boundary.
The earlier sweep estimates 17–26 ms of gross disjoint work if such
a projection is possible and publication moves 8–16 ms earlier.
[Deadline sweep](../merge-replay/replay-room.json)

## Reproduce

Use the [shorter-join compiler and runner](../merge-replay/README.md#reproduce)
and the same frozen inputs, launch settings and scratch paths.
Set `experiment` to this directory and `tmp` to a scratch directory.

```sh
tar -xzf "$experiment/footprints.tar.gz" -C "$tmp"
python3 "$experiment/scratch-plans.py" "$experiment/../batched-replay/batch-plans.py" \
    "$experiment/../reverse-writes/write-metrics.py" "$tmp/event" "$tmp/scratch.h" "$tmp/plan.json"
python3 "$experiment/project-scratch.py" "$tmp/merge-replay.c" \
    "$tmp/scratch.h" "$tmp/projection.c"
python3 "$experiment/scratch-runner.py" "$tmp/merge-measure.py" "$tmp/scratch-measure.py"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/projection.c" -lm -ldl -pthread -o "$tmp/goosew-scratch"
```

The generated source SHA-256 begins with `0b384c3a63a1`; the Clang
23.1.5 binary begins with `cf97cde1faa2`. Use the 19-body selection
with `--replay-merge combined --only install --reverse-replay stage
--reverse-timing` for the shadow comparison. Change `stage` to
`install` for the actual bypass. For cold runs use `--replay-merge
combined --compare-replay --compare-scratch select-19.txt --batch-select
../batched-replay/selected-v4.txt --rounds 25 --no-proof`.
Add `--phase-stats` and use seven rounds for the checker phase
profile. For the output proof replace `--rounds 25 --no-proof` with
`--rounds 0`. Run the terminal audit with the same setup as the actual
bypass and add `--join-map-trace --three-audit-prepare`.

Run `analyze.py ../batched-replay/batch-evaluate.py MODE REPORT SUMMARY`
with `stage`, `cold`, or `proof` to validate the logged results.

For fresh events, apply `trace-events.py` to the [batched recorder](../batched-replay/README.md#reproduce)
and use the two body IDs in `select-2.txt` as sender/receiver pairs with
`--only install --reverse-write-trace PREFIX --batch-targets PAIRS`.
Run `verify-cursors.py PLAN TRACE OUTPUT` on the event trace.
