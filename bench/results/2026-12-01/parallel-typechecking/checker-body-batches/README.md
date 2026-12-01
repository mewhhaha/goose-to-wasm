# Launch Blot2 checker batches after their dependencies

Launching the same 20-body batch at the later checker boundary
reduces median worker time from **184.44 ms to 36.25 ms**. Eight
results reach ordered demand with matching allocation counts in
every later run, up from one at entry. The later launch also installs
live results for `describe` and `validate`. Both installs succeed in
all nine candidate timing rounds. Cold wall time still spans gains
and losses. [Matched launch comparison](matched-later-target.json) ·
[Live installs](install-paired.json).

## Measure the available work

A buffered trace captures calls to the native checker after matching
function-entry guards. It records allocation cursors and elapsed time
for each rooted subtree. Each of three runs records 9,717 events and
matches emitted Wasm and the four ordinary warnings. The first run
has substantially greater host contention. The trace flushes before
the native runtime exits.

The selection considers bodies present at `mainEntry` that have one
traced entry and emit no diagnostics. It sums the outermost disjoint
eligible subtrees in ordinary demand order.

| Required allocation behavior | Disjoint subtrees | Median total across three runs |
| --- | ---: | ---: |
| No new specializations | 1,612 | 133.01 ms |
| No new specializations or types | 1,614 | 54.87 ms |
| No new specializations, types or effects | 775 | 13.94 ms |

These are ceilings before accounting for dependency reads, worker
schedule and result installation. The categories choose different
outermost subtrees, so a tighter rule can expose more child bodies.
[Profile](profile.json) · [Disjoint groups](opportunity.json).

## Compare launch boundaries on live checks

The worker checks the selected inherited function IDs directly in one
private checker. It keeps its completed checks and allocations across
bodies. The coordinator independently checks the original program and
produces the output in these launch experiments. Each side records
duration and changes to specializations, types, effects, nodes,
symbols, diagnostics and warnings. It also compares the result's
function type ID and flags. These comparisons screen candidates for
stronger checked-state proof.

The largest group selected using only specialization counts adds
1,403 specializations when run at `mainEntry`. The ordered bodies
add zero. Only three of the 20 worker bodies finish early with
matching counts, covering 2.62 ms of ordinary checking. Applying the
stricter type and effect rules before launch still leaves just
2.31–4.58 ms of early work with matching counts in the first runs.
[Direct checks](direct-summary.json).

One trace locates the first extra specialization in
`letStatementBody`. The early worker allocates a specialization of
original declaration 3950 from `named`. The serial checker reaches
that declaration from `parseLengthLiteral` first. Launching the same
body just after `parseLengthLiteral` returns removes that first
allocation and cuts the worker's new specializations from 623 to
324 in both runs. The first remaining allocation is for declaration
579608. The later worker still arrives roughly 10.7 ms after demand.
This body needs more of the preceding checker work before it can
move. [Producer-cut comparison](producer-summary.json) ·
[Allocation trace](producer-cut.log.gz) · [Function names](names.json).

The 20-body batch under `zig_project_server_loop.goose`'s `run`
starts after `processSingle`. The later image carries 1,877 existing
specializations. The `mainEntry` image carries 515. A three-round
comparison uses the same batch, demand target and executable at both
cuts. The later worker has zero diagnostics in all rounds. Its eight
early results with matching counts cover **7.58 ms** of ordered
checking at the median. Starting the same batch at the earliest cut
leaves one such result and produces one worker diagnostic per round.
The coordinator output and ordered specialization audit match in all
12 runs. [Paired launch detail](matched-later-summary.json).

Replaying only the eight screened bodies at the later cut leaves six
matching early results across two rounds, covering 5.96–6.49 ms.
Reversing the same eight leaves four, covering 1.54–1.56 ms. The two
bodies `describe` and `validate` have usable lead in the demand-order
batch. Some of the eight depend on work done by other bodies in the
original twenty. [Filtered and reversed runs](filtered-summary.json).

## Install two later bodies

The transfer reuses the established capture and ordered guards. In
`describe`, 1,791,151 bytes come from the live worker and its captured
relocation, including 1,731,016 bytes copied unchanged. Another
46,724 bytes come from the ordered capture. In `validate`, these
amounts are 521,461, 500,825 and 768 bytes. Both plans are for the
frozen Blot2 inputs and the captured parser and output mode. The
IR and Wasm64 matrix installs both bodies at 1, 4 and 8 jobs. All
18 processes match the reference output and warnings. Each worker
arm matches its serial observer's specialization, binding and head
audit. [One-job IR](install-ir-1.json) · [Four-job IR](install-ir-4.json) ·
[Eight-job Wasm](install-wasm-8.json) · [Matrix plans](matrix-plans.json) ·
[Paired write captures](captures-wasm-8.tar.gz).

The timing series rotates ordinary checking, an observer with no
worker, a worker with ordinary checking at demand, and the same
batch stopped after both receipts are published. All 36 processes
emit matching Wasm64 and warnings. Every instrumented arm matches
the observer's full specialization, binding and head audit. The
candidate installs both bodies in all nine rounds.

The cold paired median is **42.50 ms slower** than the ordinary
compiler, with a resampled interval of −227.47 to +659.05 ms. This
series sees substantial host contention. Through worker reap, the
candidate adds 11.13 ms of coordinator system CPU and 18.29 ms of
wall time at the paired medians against the no-worker observer. The
two call boundaries themselves save 0.83 ms and 0.36 ms at their
paired medians against that observer. Installation spends median
2.58 ms and 0.28 ms on `describe` and `validate`, respectively.
Two bodies leave most of the fork overhead uncovered.
[Timing summary](install-summary.json).

The incremental scheduler change is to launch from a completed
producer boundary and retain demand order within the batch. The
matched launch series measures its reduction in duplicate work. The
saving available for the screened batch is on the order of 8 ms
before transfer and overlaps less work at later cuts. A larger
scheduler needs explicit dependencies on completed specializations,
types and effects. Workers can suspend when a required producer is
still live and share immutable inputs, then resume after ordered
publication. That moves the launch cost away from one full checker
image per boundary and could expose more of the measured 133 ms.
The traces count allocation changes and narrow down likely producers.
A general scheduler needs actual dependency identities and versioned
reads to validate them.

## Reproduce

Build `tree.c` with the [continuation trace](../check-engine-continuation/README.md#reproduce)
and `node-copy.c` with the [node-page experiment](../check-engine-node-pages/README.md#reproduce).
Generate `prelude.c` and apply the existing write recorder as shown in
the [effect experiment](../check-engine-effect-frontier/README.md#reproduce).
Set `$probe` to this report and `$tmp` to scratch storage.

```sh
python3 "$probe/profile.py" "$tmp/tree.c" "$tmp/profile-build.c"
python3 "$probe/batch.py" "$tmp/node-copy.c" "$tmp/batch-build.c"
python3 "$probe/specializations.py" "$tmp/batch-build.c" "$tmp/dependency-build.c"
python3 "$probe/batch-receipts.py" "$tmp/batch-build.c" "$tmp/receipts-build.c"
python3 "$probe/capture-batch.py" "$tmp/capture-base.c" "$tmp/capture-batch.c"
for stage in profile-build batch-build dependency-build receipts-build capture-batch; do
  clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/$stage.c" -lm -ldl -o "$tmp/goosew-$stage"
done
patch -s -o "$tmp/measure-view.py" "$tmp/measure-copy.py" "$probe/../check-engine-node-view/runner.patch"
patch -s -o "$tmp/measure-batch.py" "$tmp/measure-view.py" "$probe/runner.patch"
```

The C hash prefixes in that order are `349d7a2b685e`, `dbe31b282a12`,
`576826231fb7`, `2353f1913241`, and `86cdc9ef588e`. The profile and
batch runners take the compiler, single frozen entry, frozen stdlib,
and report path. Use CPUs 0–7 of the Ryzen 7 7800X3D. The timings
use Clang 23.1.5 `-O2` for the compiler, direct Wasm64 `-O0 --jobs 8`
for the workload, and fresh processes without compiler cache or Wasm
execution.

- Run `measure-profile.py` with the profile binary. Pass its gzip
  log to `batches.py`, optionally with the entry cut ID. Use
  `select-batches.py` to generate the demand-order target list.
- Pass `GOOSE_ENGINE_BATCH_FILE` with the target list to the batch
  runner. The same-list comparison uses `later-1038700.txt`,
  `--target 1038700 --cut o1038700 --cut 177 --cut 1038700
  --audit-specializations --phase-stats --observe --rounds 3`.
- To reproduce the first changed specialization, use the dependency
  binary with `GOOSE_ENGINE_BATCH_SPECS=1` and `producer-body.txt`.
  Select `--target 226773 --cut o177 --cut 177 --cut r578845`.
  `batch-results.py` summarizes the direct worker and ordered body
  measurements from one or more compressed logs.
- Extract the paired captures or run the recorder with
  `GOOSE_ENGINE_LANE=1038700:1038700`, `GOOSE_ENGINE_LANE_TRACE=1`,
  `GOOSE_ENGINE_BATCH_FILE` pointing to `late-stable.txt`, and set
  `GOOSE_ENGINE_LANE_CAPTURE` and `GOOSE_ENGINE_LANE_CAPTURE_BODY`
  for each selected body. Pass the capture to the preceding
  `plan.py` to produce `transfer.969825` and `transfer.1005099`.
  Keep their hashes in a `transfer` manifest alongside the two plans.
- Use the receipt binary with `GOOSE_ENGINE_BATCH_RECEIPTS=1`, the
  same list, `--transfer-plan <manifest> --target 1038700 --cut
  o1038700 --cut 1038700 --cut q1038700 --phase-stats --observe
  --audit-specializations --rounds 9`. Pass the timing JSON to
  `paired.py`. For the matrix use `--cut o1038700 --cut i1038700
  --audit-specializations` with the matching captures and output mode.
