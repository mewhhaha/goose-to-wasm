# Shorten the three Blot2 replay joins

Three changes reduce the measured coordinator merge time by
**5.4 ms** at the paired median over seven rounds. This builds on
the [17-body replay](../batched-replay/README.md).

- The worker publishes sorted event indices before signaling that its
  ownership tape is ready. The coordinator reconstructs the keys and
  keeps the sorted choices of accepted checkpoints for later joins.
  Matching still declines ambiguous key groups and preserves their
  original comparison order.
- The coordinator reserves the saved-syntax destination and applies
  its packet alongside the other tables. It joins the writer before
  publishing projected state. Installations with fewer than four jobs
  and trial projections keep the synchronous path.
- The rewrite matcher decodes offsets from the row mask and looks up
  coordinator rows only for a link to a still-unmapped node in the
  worker suffix. It retains the kind, token, alias, and conflict checks.
  The three baseline joins in the screen scan about 145,000 inherited
  node mutations and find no rewrite aliases.

## Measure the joins

The screen rotates seven arms in the same Clang 23.1.5 binary on CPUs
0–7, with frozen Blot2 and stdlib, direct Wasm64 `-O0 --jobs 8`, and
no build cache. All 49 runs match the frozen Wasm and warning hashes.

| Change to the replay pipeline | Paired total merge time | Paired target phase |
| --- | ---: | --- |
| Publish and reuse sorted choices | −2.07 ms | Matching −1.82 ms |
| Install saved syntax concurrently | −1.28 ms | Coordinator syntax −3.17 ms |
| Selectively scan rewrite records | −2.57 ms | Node planning −0.46 ms |
| All three | **−5.41 ms** | Matching −1.82 ms, syntax −3.18 ms, node planning −0.65 ms |

The combined median across joins was 33.76 ms, down from 37.83 ms.
The paired interval was −7.97 to −2.94 ms, with six wins in seven rounds.
The worker sorts its choices in about 0.91 ms total. Coordinator wait
at the join of the writer threads increases by 0.28 ms at the paired
median. The syntax interval also contains a small, shared merge step
for binding work.
[Screen summary](screen-summary.json) · [Raw timings](screen.json) · [Trace](screen.log.gz)


## Measure cold compilation

Twenty-five more rounds rotate the same binary without phase stats
or the merge profiler. Direct Wasm64 `-O0` output and warnings match
in all 100 runs.

| Arm | Wall median | Paired change vs ordinary | Wins of 25 | Resampled median interval |
| --- | ---: | ---: | ---: | ---: |
| Ordinary checker | 1,500.6 ms | | | |
| Three-checkpoint pipeline | 1,505.1 ms | −0.7 ms | 13 | −16.6 to +21.3 ms |
| Pipeline with batched replay | 1,497.1 ms | −2.9 ms | 14 | −20.9 to +18.5 ms |
| Batched replay with shorter joins | 1,499.2 ms | −11.0 ms | 13 | −42.5 to +12.0 ms |

The shorter-join arm changes cold wall time by +2.0 ms at the paired
median against batched replay alone, with an interval of −17.8 to
+18.4 ms. Its median is faster than ordinary under within-round
pairing. The interval still includes a regression, so the trial does
not establish a repeatable cold speedup.
[Cold summary](cold-summary.json) · [Raw timings](cold.json) · [Trace](cold.log.gz)

The batched-replay baseline saw two late packets in 425 requests.
The shorter-join arm saw 20, all in the first eight rounds. Relative
to receiver demand, packets had 0.79 ms less lead at the paired
median, with a resampled interval of −1.28 to +0.20 ms. Late packets
take the ordinary checker path. The shift is a reason to compare
producer and consumer timing together when testing further merge work.
[Publication and demand](leads.json)

## Validate ordered output

All 24 ordinary and experimental checks match frozen checked IR,
Wasm, and warnings at 1, 4, and 8 jobs. Five combined checks install
all 17 body receipts. One four-job Wasm check falls back for one late
body. Every pipeline check installs all three checkpoints.

The combined terminal audit installs all 17 body receipts before
comparing the last join in trial mode. The comparison covers all
1,607,143 node rows, 113,751 symbol rows, and ordered specializations.
Thirty-four of 37 audited checker-state tables match byte for byte. The same scratch row and two
empty index tails differ as in the baseline. This audit deliberately
exits with SIGABRT after the comparison.

The selective packet reader matched field offsets and record boundaries
for all 65,536 masks, including the two annotation bits. With the
experimental flags disabled, the new binary matches the prior one on
all 10,061 corpus output and diagnostic comparisons.
[Output proof](proof-summary.json) · [Ordered audit](audit.log.gz) ·
[Ordinary equivalence](ordinary-equivalence.json)

## Wider replay

The archived body traces measure how much more checking could move
if the sender and receiver no longer needed the same allocation counts
and body order. Each figure is the sum of disjoint receiver intervals
selected from three matching traces, before any transfer or validation.
The strongest relaxation matches the outer body identity and permits
different nested calls. It supplies a ceiling for investigation.

| Hypothetical earlier publication | Same order and counts | Same order, different counts allowed | Any matched outer body |
| ---: | ---: | ---: | ---: |
| 0 ms | 7.30 ms | 8.22 ms | 12.07 ms |
| 8 ms | 10.12 ms | 12.57 ms | 16.99 ms |
| 16 ms | 13.87 ms | 20.06 ms | 25.69 ms |

Allowing different counts with the same body order exposes about
0.9 ms of additional work at today's observed deadlines. Two ready
codec bodies, `decode` and `encode`, differ only in integer scratch
allocations. They are a small test for removing scratch state from
the replay contract. The largest newly eligible body, `checkModule`,
has 4.85 ms of receiver work at the median, but the peers check 149
and 159 bodies within it. Its shortest observed lead is 0.78 ms.
Handling that case requires validating the available nested results
and reconstructing missing allocations at the ordered boundary. A
larger design would make the specialization keys and dependency
reads part of the receipt, so the matcher can reuse a body across
different nested call patterns.
[Deadline and shape analysis](replay-room.json)

## Reproduce

Use the [batched replay's frozen inputs and commands](../batched-replay/README.md#reproduce).
Generate its source as `batch.c` (SHA-256 starts with `3c099a8a40b9`)
and save its patched runner as `batch-measure.py`. Set `experiment` to
this report directory and `tmp` to scratch.

```sh
python3 "$experiment/merge.py" "$tmp/batch.c" "$tmp/merge.c"
python3 "$experiment/scan.py" "$tmp/merge.c" "$tmp/merge-replay.c"
python3 "$experiment/runner.py" "$tmp/batch-measure.py" "$tmp/merge-measure.py"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/merge-replay.c" -lm -ldl -pthread -o "$tmp/goosew-merge"
python3 "$experiment/check-rewrite-fields.py" "$tmp/merge-replay.c"
```

The generated source SHA-256 begins with `4207bace9641` and the
Clang 23.1.5 binary with `d4298fb94191`. Substitute the new binary
and runner in the batch command, keeping the same selection and
worker launch flags.

- Phase screen: `--compare-replay --compare-merge choices syntax scan
  combined --rounds 7 --no-proof --merge-profile`
- Cold comparison: `--compare-replay --compare-merge combined
  --rounds 25 --no-proof`
- Proof matrix: `--compare-replay --compare-merge combined --rounds 0`
- Terminal audit: `--only install --reverse-replay install
  --replay-merge combined --join-map-trace --three-audit-prepare`

For each captured JSON report, run `analyze.py ../batched-replay/batch-evaluate.py
MODE REPORT SUMMARY` with `profile`, `cold`, or `proof` as the mode.
Run `leads.py ../batched-replay/batch-evaluate.py cold.log.gz leads.json`
to compare sender publication and receiver demand. Run `replay-room.py
../body-replay/replay-candidates.py OUT ../reverse-body/frames-*.log.gz`
for the earlier deadline and shape analysis.
