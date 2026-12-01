# Replay three already checked bodies in the Blot2 prepare worker

The coordinator publishes completed checks for `allBindings`,
`taggedExpression`, and `uniqueness.check`. The eager `prepare`
worker imports those results at its own ordered calls. Across the
three imports it skips 832 nested checker events and carries
3,656 call sites and 74 specialization rows. All three checkpoint
joins still install on frozen Blot2.
[Output proof](three-bodies-proof.json) · [Ordered audit](three-bodies-audit.log.gz).

## Capture and replay the ordered results

The [earlier launch traces](../prepare-specialization-tree/README.md)
showed the coordinator's copies were ready well before receiver
demand. The capture records the same body in both checker images.
Its plan contains row positions and allocation boundaries. The live
coordinator produces the checked rows, append data, call sites,
and expansion charges during each run. At the receiver, staging
checks preimages, relocates the typed fields and verifies the
shape before applying any rows. The emitter retains the original
checker order.

The capture found 4,100 inherited node writes for `allBindings`,
18,174 for `taggedExpression` and 25,087 for `uniqueness.check`.
Every recorded node preimage matched across images. The larger
bodies also extend the text, token and name tables. The current
experiment uses the captured footprint and guarded input for this
Blot2 revision. Generalizing it requires a dependency-read contract
as well as write validation.
[Footprints](footprints.tar.gz) · [Replay plans](plan-live.json).

## Resolve the larger receipts

- **Write buffer.** The original 8,192-row prediction buffer handled
  `allBindings`. The first larger shadow faulted at the start of
  `taggedExpression`. The replay now checks each plan against a
  capacity that covers the measured largest body.
  [First live trace](live-stage.log.gz).
- **Generated names.** In `taggedExpression`, the first complete
  staging run found discrepancies in text, tokens and two symbol
  links. Operation names encode the node number at their declaration.
  The receiver regenerates the base-26 suffix for its ID space,
  hashes the new spelling and builds the links against its own name
  table. The actual install uses the checker's identifier interning.
  [Original mismatch](token-stage.log.gz) · [Repaired shadow](synthetic-stage.log.gz).
- **Specialization growth.** `uniqueness.check` adds 46
  specializations. The receiver crosses the 4,096-bucket limit and
  grows to 8,192. Twenty-eight binding hashes differ between the
  captured images because they include IDs. The replay hashes in
  the receiver's space and rebuilds the open bucket chains and
  per-declaration owners in order. The full shadow comparison
  matches all 46 rows, 490 nested events, 1,855 call sites and
  25,087 existing node results.
  [Specialization shadow](spec-resize-stage.log.gz).

The three-body terminal audit matches 1,607,143 node rows, 113,751
symbols and the ordered specializations. It reproduces one scratch
row difference and two unused index tails. At one, four and eight
jobs, each candidate builds both exact checked IR and exact
direct Wasm64 and emits the same four warnings. The proof requires
all three body replays as well as all three checkpoint installations.
[Worker-count matrix](three-bodies-proof.json) ·
[Terminal audit](three-bodies-audit.log.gz).

## Cold Blot2

Both series rotate three modes of one Clang 23.1.5 `-O2` binary
per series. The reference checks in order. A second mode uses
launch 9721 with its three checkpoints and checks the selected
bodies in the worker. The third uses the same launch and replays
them. The runs use frozen Blot2 and stdlib, CPUs 0–7 of the
Ryzen 7 7800X3D, direct Wasm64 `-O0 --jobs 8` and no compiler cache
or Wasm runtime.

In the 11-round `allBindings` screen, replay saves **1.20 ms**
in the worker at the paired median, including validation and
application. Ten pairs improve, and the resampled interval is
−2.49 to −0.31 ms. Measured sender node capture and publication
takes 0.37 ms at the median. The paired wall change is −35.27 ms
against the same launch and +49.73 ms against ordinary checking.
Both wall intervals span zero. All 33 runs match the output and
warning hashes.
[Single-body cold results](all-bindings-cold.json) · [Summary](summary.json).

In the 15-round three-body screen, replay cuts the worker's
selected bodies from 22.56 to 12.13 ms at the per-arm medians.
The paired reduction is **10.28 ms**, with an interval of
−11.64 to −9.33 ms and 15 of 15 improvements. The `prepare`
packet arrives 9.30 ms sooner relative to demand at the paired
median. The three-body replay's paired cold wall change is
−16.44 ms against the same launch and +70.41 ms against
ordinary checking. Every result and warning hash matches across
all 45 runs. The series includes substantial host load variation.
[Three-body cold results](three-bodies-cold.json) ·
[Paired analysis](three-bodies-summary.json).

Seven separate phase rounds put replay's pure checking 4.25 ms
faster at the paired median than the same launch. Against
ordinary checking, pure checking is 23.18 ms slower and lifetime
analysis is 48.26 ms slower. The replay still waits for the full
`prepare` packet and pays the existing joins.
[Phase attribution](three-bodies-phases.json).

The guarded build checks the allocation cursors before capturing
a receipt and leaves published receipts immutable. Its six
output checks and terminal audit match. Seven further matched
rounds reproduce the worker saving at **10.85 ms** and move the
packet 10.88 ms forward at the paired medians. The same-launch
cold difference is −1.97 ms, with a −32.96 to +8.93 ms interval.
The guarded run is **55.47 ms slower** than ordinary checking at
the paired median.
[Guarded output proof](guarded-proof.json) · [Guarded audit](guarded-audit.log.gz) ·
[Matched repeat](guarded-summary.json).

With replay disabled, the first install build, three-body build
and final guarded build each match all 10,061 corpus output and
diagnostic comparisons against the preceding compiler.
[First equivalence](early-equivalence.json) ·
[Three-body equivalence](ordinary-equivalence.json) ·
[Guarded equivalence](guarded-equivalence.json).

The smaller optimization is to relocate stable append ranges
before the receiving body asks for them. The producer's receipts
are ready tens of milliseconds early. A helper could do work
that depends only on the guarded receiver allocation boundary
while the receiver checks other bodies. This moves staging work
off the demand path and still requires live checks for the prefix
it reads. The existing worker replay cost of about 12 ms bounds
the saving across the three bodies.

The broader change is to publish and install typed body results
as the ordered checker consumes them. That gives the three
checkpoint joins a way to reuse validated allocations and permits
more independent body work without repeated prefix checks.
It requires recording semantic reads and preserving the receiver's
specialization and root order. The current trace establishes
subtree replay and its cost on the real workload. It leaves the
full cold speedup unproven.

## Reproduce

Generate `cohort.c` and its runner from the
[earlier specialization tree experiment](../prepare-specialization-tree/README.md#reproduce).
The input C SHA-256 begins `16736c3a42df7edb`. Set `experiment`
to this directory, `results` to its parent, and `tmp` to scratch.
Build each C variant using Clang 23.1.5 with
`-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.

```sh
tar -xzf "$experiment/footprints.tar.gz" -C "$tmp"
for fn in 539876 524690 549756; do
  ln -s "$tmp/rows.$fn.ordered" "$tmp/rows.$fn.prepare"
  ln -s "$tmp/rows.$fn.worker" "$tmp/rows.$fn.complete"
done
python3 "$experiment/plan.py" "$results/batched-replay/batch-plans.py" \
  "$results/reverse-writes/write-metrics.py" "$experiment/pairs.txt" \
  "$tmp/rows" "$tmp/plan-live.h" "$tmp/plan-live.json"
python3 "$experiment/live.py" "$tmp/cohort.c" "$tmp/plan-live.h" "$tmp/live.c"
python3 "$experiment/large.py" "$tmp/live.c" "$tmp/large.c"
python3 "$experiment/token-copy.py" "$tmp/large.c" "$tmp/token-copy.c"
python3 "$experiment/synthetic.py" "$tmp/token-copy.c" "$tmp/synthetic.c"
python3 "$experiment/spec-resize.py" "$tmp/synthetic.c" "$tmp/spec-resize.c"
python3 "$experiment/spec-install.py" "$tmp/spec-resize.c" "$tmp/spec-install.c"
python3 "$experiment/receipt-guard.py" "$tmp/spec-install.c" "$tmp/guarded-replay.c"
patch -s -o "$tmp/replay-measure.py" "$tmp/measure-cohort.py" "$experiment/runner.patch"
```

Use the earlier experiment's common flags, frozen inputs and
launch 9721. Set `GOOSE_COMPOSE_PREPARE_INSTANCES=1`,
`GOOSE_COMPOSE_SORT_TREE=1` and `GOOSE_COMPOSE_PREPARE_INSTALL=1`.
For the two larger installs also set `GOOSE_ORDERED_REPLAY_TAGGED=1`
and `GOOSE_ORDERED_REPLAY_UNIQUENESS=1`.

- To regenerate the captures, apply `capture.py` to `cohort.c`
  with the earlier `reverse-writes/write-trace.py` and
  `body-replay/granule-capture.py` as its last two arguments.
  Run its executable at 9721 with `--only install`, setting
  `GOOSE_ORDERED_REPLAY_FN` to the function ID and
  `GOOSE_ORDERED_REPLAY_CAPTURE="$tmp/rows.$fn"`.
- For shadow comparisons use `--ordered-replay stage --only install`.
  Use the executable from the corresponding transform to reproduce
  the first overflow, name mismatch and specialization growth traces.
- For the three-body proof use `--batch-select "$experiment/three-bodies.txt"
  --require-ordered-replay 539876 --require-ordered-replay 524690
  --require-ordered-replay 549756 --ordered-replay install --rounds 0`.
  Use `--only install --three-audit-prepare --type-audit` for the
  terminal comparison, which exits after auditing the projection.
- For the 15-round cold series use `spec-install.c`. Substitute
  `--compare-ordered-replay --index-encode --restore-prepare-pages seam
  --rounds 15 --no-proof` for the install mode and proof rounds.
  For phase timings use seven rounds and add `--phase-stats
  --profile-parts --serial-spans`. For the earlier single-body
  series use `large.c`, the `all-bindings.txt` selection, its one
  required function and 11 rounds.

- For the guarded repeat, build `guarded-replay.c` and use the same
  cold switches with seven rounds. Its C SHA-256 begins
  `98782f6a181fb3d2`. Run `analyze.py guarded-cold` alongside the
  JSON and log. Use the same binary for the guarded output matrix
  and audit.
