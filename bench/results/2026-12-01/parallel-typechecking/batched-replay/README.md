# Replay 17 ready Blot2 checker bodies

The `complete` worker can bypass 17 bodies by installing
their live results from `prepare`. The two workers share
one arena and reuse the receiver staging buffer. Each body
becomes available at its own ordered boundary. A result that
arrives late takes the ordinary checker path.
[Single-body experiment](../body-replay/README.md) · [17-body install](install-v4.log.gz)

## Validate the batch

The recorder captures both workers at the 20 largest ready
and disjoint subtrees in the earlier traces. Its footprint
provides row positions, expected cursor counts, and
correspondences for references across the two ID spaces.
The live sender supplies every checked row and ownership
event used by the receiver. The footprint is specific to
the frozen workload and does not model every dependency
read made by the checker.

The replay now carries saved syntax, inherited type
updates, and typed references in checker scratch lists.
The two codec bodies have different absolute node IDs on
each side. Their cloned syntax keeps the same relative
positions. The receiver compares ordered fingerprints of
the external root chains before adopting their references. It rebuilds specialization links against its
current index and preserves unchanged namespace fields.

Two shadow runs on the selected set compare all 17 staged
results with the ordinary check. They match inherited
node writes, appended core and checker rows, new
specializations, nested events, and call sites. Three
of the original candidates are excluded. The profile exit
grows the token and name tables, one `push` crosses a
specialization hash resize, and `deinit` fails an external
root-chain guard.
[Replays and fallback reasons](stage-v4-summary.json) ·
[First shadow proof](stage-v4-2-summary.json) · [Second shadow proof](stage-v4-3-summary.json)

## Check final outputs and order

The 12 ordinary and pipeline output checks match the
frozen checked IR, Wasm, and warnings at 1, 4, and 8 jobs.
Five pipeline checks bypass all 17 bodies. The remaining
eight-job Wasm run bypasses 16 and checks the late `get`
locally. Each pipeline run accepts all three checkpoints.
[Proof matrix](proof-v4-summary.json) · [Output hashes](proof-v4.json)

The terminal ordered audit deliberately exits with SIGABRT
after comparing 1,607,143 node rows, 113,751 symbol rows,
specialization order, and 34 of 37 checker-state tables.
The three differences are the scratch row and the empty-index
tails already present in the previous checkpoint audit.
The second ordered audit covered all 17 bypasses. With replay
disabled, all 10,061 corpus output and diagnostic comparisons
match the previous compiler.
[Full ordered audit](audit-v4-3.log.gz) · [Ordinary equivalence](ordinary-equivalence.json)

## Measure cold compilation

The same compiler ran 23 rotating rounds at eight jobs
with direct Wasm64 `-O0` output and no build cache.
All 69 compiles matched Wasm and warning hashes.
The batch bypassed between 1 and 17 bodies per round,
with 17 at the median. Observed wall times include every
round and all late fallbacks.

| Arm | Wall median | Paired batch change | Batch wins | Resampled median interval |
| --- | ---: | ---: | ---: | ---: |
| Ordinary checker | 1,928.8 ms | +19.8 ms | 9/23 | −67.3 to +69.8 ms |
| Three-checkpoint pipeline | 1,918.4 ms | −5.0 ms | 12/23 | −26.3 to +47.3 ms |
| Pipeline with batched replay | 1,934.0 ms | | | |

On the receiving worker, the sum of the successfully
replayed bodies saved 1.46 ms at the paired median,
including their node guards. It excludes sender work and
time spent on failed guards. The interval for that local
saving was 0.20–1.75 ms, with 19 wins. The `get` codec
alone saved 0.35 ms at the median of its 16 hits.
`importExport` saved 0.21 ms in its 19 hits. Two bodies
had small median local regressions. The combined local
gain does not establish a cold wall-time speedup.
[Cold summary](cold-summary.json) · [Raw timings](cold.json) · [Trace](cold.log.gz)

## Size the remaining opportunity

In three separate profiling rounds, the coordinator spent
37.30 ms at the median across the three replay joins.
Node application accounted for 8.77 ms, ownership
reconciliation for 8.37 ms, and saved-syntax installation
for 4.59 ms. These are elapsed phase measurements,
including any waiting in each marked phase.
[Merge profile](merge-summary.json)

The current schedule exposes 7.30 ms of gross checker work
in disjoint subtrees with matching body order and allocation
counts. An offline deadline sweep on the same three profiles
raises the gross ceiling to 10.12 ms if `prepare` finishes
8 ms earlier and 13.87 ms if it finishes 16 ms earlier.
Even making every same-shape body available in advance caps
this particular overlap at 13.98 ms, before transfer or
installation. These are estimates from recorded intervals.
[Deadline sweep](lead-budget.json)

A smaller change would skip one of the repeated ownership
and node passes when the earlier join has already established
the relevant mapping. Their combined measured time is about
17 ms. The potential saving depends on how much of each pass
remains necessary at the next checkpoint. It can be tested
while keeping the current checker interface.
Larger gains need a wider division of work or a cheaper
checkpoint merge.
One architectural route is to represent each body’s
dependency reads and writes explicitly, then commit larger
subtrees that enter with different specialization sets.
The earlier profiles show that those cases are excluded
by the current same-order test.

## Reproduce

Generate `granule.c`, `candidate.c`, and the patched runner
from the [single-body reproduction](../body-replay/README.md#reproduce).
Keep its frozen inputs, shared parameters, and node-scope
argument. Set `experiment` to this directory and `tmp` to
scratch.

```sh
python3 "$experiment/batch-capture.py" "$tmp/granule.c" "$tmp/recorder.c"
tar -xzf "$experiment/footprint-records.tar.gz" -C "$tmp"
python3 "$experiment/batch-plans.py" "$experiment/../reverse-writes/write-metrics.py" \
  "$experiment/pairs.txt" "$tmp/full" "$tmp/batch-plans.h" "$tmp/plan-summary.json"
python3 "$experiment/batch-replay.py" "$tmp/candidate.c" "$tmp/batch-plans.h" "$tmp/batch-base.c"
python3 "$experiment/refine-batch.py" "$tmp/batch-base.c" "$tmp/batch-shape.c"
python3 "$experiment/verify-roots.py" "$tmp/batch-shape.c" "$tmp/batch.c"
patch -s -o "$tmp/batch-measure.py" "$tmp/replay-measure.py" "$experiment/runner.patch"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/recorder.c" -lm -ldl -pthread -o "$tmp/goosew-recorder"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/batch.c" -lm -ldl -pthread -o "$tmp/goosew-batch"
```

The generated source hashes start with `aa8f6a70b377` and
`3c099a8a40b9`. The Clang 23.1.5 binary hashes start with
`b0cf2e375715` and `6e26469f2d15`.

- With the recorder, use `--only install
  --reverse-write-trace PREFIX --batch-targets PAIRS`.
  It writes one binary delta per body and worker.
- With the candidate, use `--batch-select selected-v4.txt`
  and `--only install --reverse-replay stage --reverse-timing`
  for a shadow run. Use `--rounds 0 --reverse-replay install`
  for the proof matrix, or `--only install
  --reverse-replay install --three-audit-prepare` for the
  terminal audit. Leave out the selection to see why the
  two other compiled plans fall back.
- For cold timings, use `--batch-select selected-v4.txt
  --compare-replay --rounds 23 --no-proof`.
  Run `batch-evaluate.py cold OUTPUT REPORT` on the results.
  The same tool’s `stage` and `proof` modes summarize the
  corresponding validation captures. Add `--merge-profile`
  and use three rounds for the attribution run.
  `merge-summary.py TRACE OUTPUT` summarizes its phases.
- Run `lead-budget.py READER OUTPUT TRACE...` with
  `../body-replay/replay-candidates.py` and the three
  `frames-*.log.gz` captures in
  [the appended-row experiment](../reverse-body/README.md).
