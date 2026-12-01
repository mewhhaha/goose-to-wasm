# Replay a live Blot2 checker subtree

The `complete` worker can install `prepare`’s live result for
`canonicalModule` and return without running the checker for
that subtree. It replays 132 nested allocation events and 218
call sites, in addition to the checked rows. This experiment
uses the same pinned Blot2 and stdlib as the
[inherited-node transfer](../reverse-writes/README.md).

## Complete the replay

The sender captures the entry and exit bytes for selected
inherited rows, the appended checker arrays, and the ownership
tape. It publishes these with release ordering after checking.
The receiver uses the packet only if it is ready at entry, the
cursors match the frozen footprint, and the inherited row
guards and reference relocation pass. The footprint contains
row positions and counts. All row images and event order come
from the live sender.

The receiver rebuilds the type and specialization indexes in
its own order and anchors the first imported need frame to its
active caller. It preserves caller-live state on the stacks and
invalidates the two-entry effect lookup memo. The imported
effect lists belong to finished functions. The receiver can
read their recorded effects directly without adding their
obsolete entries to the active recording index.

In shadow mode, the staged checker tables, all 132 events,
and all 218 call sites match the ordinary subtree check.
In install mode, the receiver skips the check.
[Staged comparison](candidate-stage.log.gz)

## Repair the write footprint

The first install matched checked IR, Wasm, and warnings, but
the terminal checker audit found 14 differing scope rows.
The scope trace places the first divergence at body exit.
The launch tracker grants write access to four pages at once
and the experimental recorder had saved only the triggering
page. It missed `first_variable` updates on neighboring pages.

The corrected four-page recorder captures the same bytes as
an independent one-page run. It records 79 scope updates in
each worker, up from 65. After regenerating the footprint,
the bypass matches the prior ordered-state audit. That audit
compares 1,607,143 node rows, 113,751 symbol rows, ordered
specializations, and 34 of 37 state tables. It reproduces
the three existing scratch and empty-index differences and
then deliberately exits with SIGABRT.
[Initial audit](audit-1.log.gz) · [Scope trace](scope2-install.log.gz) ·
[Corrected recording](full-granule.log.gz) · [Final audit](candidate-audit.log.gz)

All 13 output checks passed, including an actual bypass for IR
and direct Wasm64 at each of 1, 4, and 8 jobs. One check at
four jobs took the ordinary path because the packet arrived
late. That output and its warnings also matched.
With replay disabled, all 10,061 corpus output and diagnostic
comparisons match the previous compiler.
[Output proof](candidate-proof.json) · [Four-job bypass](candidate-proof-extra.json) ·
[Ordinary equivalence](ordinary-equivalence.json)

## Measure cold direct Wasm64

The same Clang-built compiler ran 23 rotating rounds at
eight jobs on CPUs 0–7. Each arm used direct Wasm64 at
`-O0`, with no build cache or phase statistics. The replay
arm installed the body in all 23 rounds. All 69 runs
matched the expected Wasm and warning hashes.

| Arm | Wall median | Paired replay change | Replay wins | Resampled median interval |
| --- | ---: | ---: | ---: | ---: |
| Ordinary checker | 1,538.1 ms | +2.6 ms | 10/23 | −26.1 to +30.2 ms |
| Three-checkpoint pipeline | 1,556.1 ms | −22.8 ms | 14/23 | −40.9 to +17.4 ms |
| Pipeline with replay | 1,543.5 ms | | | |

On the receiving worker, the median body check took
2.07 ms and replay took 1.32 ms, including the inherited
node guard. The paired median saving was 0.71 ms, with a
resampled interval of 0.64–0.75 ms and 23 wins. Row
installation took about 0.68 ms, ahead of the subsequent
index and tape changes at about 0.04 ms. The second packet
arrived 0.46 ms earlier at the paired median, with a
−2.84 to +1.12 ms interval. Cold wall time still overlaps
both baselines.
[Cold summary](cold-summary.json) · [Raw timings](cold.json) · [Trace](cold.log.gz)

## Scale beyond one subtree

An offline scan of three earlier body profiles found 379
candidates that were ready in all three traces and had the
same matched body order and allocation counts. Accounting
for nesting leaves 150 disjoint candidates with 7.30 ms of
gross checker time, including 2.22 ms in `canonicalModule`.
This is an opportunity bound before guard and install work.
The largest remaining candidate is a packet codec `get`
specialization at 0.51 ms. The next is `copyParsed` at
0.25 ms. The footprint already filters out a larger enclosing
body where the two workers check callees in a different order.
[Candidate scan](compatible-bodies.json)

An incremental extension would batch compatible calls and
commit contiguous row ranges once. The additional gross time
available in these traces is about 5.08 ms. Much of it is
spread across small bodies, so a separate handoff for each
one can consume the saving.

A checker-wide design would emit dependency reads and writes
as a normal result of a body check, with stable references
and ordered specialization insertion. That would give the
scheduler room to try larger regions and validate their
inputs when adjoining workers reach those regions in a
different order. This experiment depends on the traced
footprint and leaves generalized dependency validation open.

## Reproduce

Generate `write.c`, `patch.c`, and the patched runner from the
[previous build](../reverse-writes/README.md#reproduce).
Keep its frozen inputs, shared flags, schedule, and
`--reverse-node-scope` file. Set `experiment` to this report
and `tmp` to scratch.

```sh
python3 "$experiment/granule-capture.py" "$tmp/write.c" "$tmp/granule.c"
gzip -dc "$experiment/full-granule.prepare.gz" > "$tmp/full.prepare"
gzip -dc "$experiment/full-granule.complete.gz" > "$tmp/full.complete"
python3 "$experiment/footprint.py" "$experiment/../reverse-writes/write-metrics.py" \
  "$tmp/full.prepare" "$tmp/full.complete" "$tmp/footprint.h"
python3 "$experiment/replay-transform.py" "$tmp/patch.c" "$experiment/replay.h" \
  "$tmp/footprint.h" "$tmp/footprint.c"
python3 "$experiment/extend-oracle.py" "$tmp/footprint.c" "$experiment/local-oracle.h" "$tmp/candidate.c"
patch -s -o "$tmp/replay-measure.py" "$tmp/write-measure.py" "$experiment/runner.patch"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/granule.c" -lm -ldl -pthread -o "$tmp/goosew-granule"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/candidate.c" -lm -ldl -pthread -o "$tmp/goosew-candidate"
```

The corrected recorder and candidate source hashes start
with `f0fb5d22d0a0` and `562d0b403224`. Their Clang 23.1.5
binary hashes start with `f08ac1b3545a` and `64d07c8226bd`.

- With the corrected recorder, use `--only install
  --reverse-write-trace PREFIX`. For the independent
  comparison use the previous recorder and `--granule 1`.
- On the candidate use `--only install --reverse-replay stage
  --reverse-timing` for the local comparison.
- Use `--rounds 0 --reverse-replay install` for the proof.
  If a packet misses its deadline, repeat that case using
  `--only install --only-jobs N --output-kind ir` or
  `--output-kind wasm`. Use `--only install --reverse-replay
  install --three-audit-prepare` for the terminal audit.
- Use `--compare-replay --rounds 23 --no-proof` for cold runs.
  Run `replay-metrics.py REPORT OUTPUT` on the results.
- To reproduce the earlier mismatch and its diagnostic
  trace, generate the footprint from the previous recorder’s
  four-page dumps. Apply `trace-scopes.py INPUT_C OUTPUT_C`
  after the oracle transform and use `--reverse-scope-trace
  hash` on the terminal audit.
- Run `replay-candidates.py OUTPUT TRACE...` using the
  three `frames-*.log.gz` captures in the
  [appended-row experiment](../reverse-body/README.md).
