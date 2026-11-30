# Let the early Blot2 build reuse completed callees

The prospective third worker reduces its need-frame entries from
1,738 to 958 by reusing three ordered callee results alongside
`solveObligationsPublic`. The ordered check adds 850 entries.
The first two handoffs still install. The third worker stages a
packet for timing while the coordinator checks `build` itself.

The experiment uses the [same frozen Blot2 and stdlib inputs](../../../2026-11-30/parallel-typechecking/merge-cost/ordered-handoff/build-group/body-local/README.md)
as the exact at-demand lease. It uses Clang 23 `-O2` and direct
Wasm64 at `-O0` with eight compiler jobs for timing. The runner
pins CPUs 0–7 and uses no compiler cache or Wasm host.

## Reuse the emitter and two analysis passes

`emitInstance` accounted for 668 entries in the largest duplicated
subtree. The older packet accepts globals and formal arguments
as effect roots. The emitter also refers to a local owned by a
specialization of `some` and returns a nominal enum. The new
packet validates the signature, enum, and each effect before any
write. It resolves the local by its enclosing specialization,
source position, slot, flags and type. At launch 9854 the root
resolves to symbol 53349 on both sides. All 31 effects install in
the worker in producer order.
[Three launch probes](codec-9854.log.gz) ·
[548343](codec-548343.log.gz) · [663201](codec-663201.log.gz).

Seven rotating rounds compare the original solver exchange with
the extended exchange using the same executable. The worker's
median check goes from 97.4 to 59.5 ms. Median packet arrival
after ordered demand goes from 86.2 to 39.8 ms. The candidate
repeats 1,276 entries with zero worker diagnostics in all seven
rows. Background CPU contention varies across the series, and
the third worker is still running in parallel with the ordinary
check. The wall times do not establish a cold speedup.
[Paired measurements](paired-codec.json.gz).

The [worker frame origins](frame-summary.json.gz) match all 785
source-backed entries in the ordered group. The largest remaining
duplication comes from `buildWithAnalysis` and
`analyzeWithForkFlags`. The old codec rejects both. Reusing the
first through the extended codec installs 33 effects. The second
publishes four effects and an inferred void result. The receiver
sets void only on an otherwise matching function type with a
pending result, then reindexes it via the ordinary type helper.
Reusing both reduces the worker to 958 entries with zero diagnostics.
The 785 ordered entries still match by source origin. The
remaining extra source-backed subtrees have at most 15 entries
each. [Accepted effects](void-early-both.log.gz) ·
[Worker frame attribution](late-frame-summary.json.gz).

## Start during complete

An ordinary call inside the second worker provides a fork point.
A short-lived intermediary retains an immutable view of that cut
for the third worker's delta encoder while the second worker
continues. The launch requires the transferred root and checks
for temporary root scopes and active runtime transfers.

The earlier clean call 1015555 improves the packet's median lag
after ordered `build` ends from 18.8 to 8.3 ms with the emitter
receipt alone. Both arms still arrive after ordered demand in
all nine rotating rounds. The run without worker handoffs takes
1,693 ms at the median. With the earlier third worker the paired
cold change is +103.6 ms. These are speculative-path timings
with the ordinary ordered third check still enabled.
[Rotating comparison](paired-early-1015555.json.gz).

Launches 325635 and 326167 each produced two recursive-cycle
diagnostics in the third worker. Both backedges point to
specialization 1341655 at index 6 of the 16 inherited checker
frames. The ordered checker produces neither diagnostic. The
backedges are a dependency on unfinished work in `complete`.
[Earlier calls](call-training.log.gz) ·
[Early backedges](cycles-325635.log.gz) ·
[Later backedges](cycles-326167.log.gz).

A bounded wait for the specialization's completion receives its
message in 7.5 μs at launch 325635. It rejects the function
because it has an ordered return-root list. The specialization's
node, symbol and type all fall inside the exact shared cut. The
root list is the remaining shape check in this case.
[Completed specialization](resume-shape-325635.log.gz).

The first return-root experiment reaches effect serialization.
The active specialization has 769 ordered effects. The 4,096-word
packet stops just before the next effect at word 4,095. One trace
at the earliest launch also interleaves a worker diagnostic with
coordinator output. Its Wasm and the four usual warnings appear
in the raw output, and the harness correctly rejects the mixed
diagnostic stream. [Packet limit](resume-finals-325635.log.gz) ·
[Mixed trace](resume-finals-629077.log.gz).

An 8,192-word packet carries the full result. The receiver checks
that its one existing effect matches the start of the ordered
list, appends the remaining 768 effects and publishes both return
roots. This removes both false backedges at launches 325635 and
326167. Launch 629077 also accepts the receipt and still has two
other diagnostics. The packet at 325635 is 5.78 MB and finishes
11.2 ms ahead of ordered `build` in the first accepted sample.
[Earlier accepted launch](resume-prefix-325635.log.gz) ·
[Later accepted launch](resume-prefix-326167.log.gz) ·
[Remaining backedges](resume-prefix-629077.log.gz).

## Measure the four-receipt path

The same executable runs all three arms in nine rotating rounds.
Both third-worker arms reach 958 frames with zero diagnostics
on every round. All 27 cold compiles produce the pinned Wasm
and warnings.

| Third worker launch | Median third check | Packet bytes | Packet after ordered demand | Packet before ordered finish |
|---|---:|---:|---:|---:|
| After `complete` | 38.3 ms | 7.66 MB | 22.9 ms | 2.9 ms |
| Inside `complete` | 40.9 ms | 7.90 MB | 20.2 ms | 5.8 ms |

Both paths stage a packet ahead of ordered finish in all nine
rounds. The inside launch arrives 2.0 ms before demand in one
round. An installation that waits at demand would need to make
the packet canonical within the remaining lead. The coordinator
actually runs the third body in these timings. The baseline
median is 1,720 ms. The two speculative arms are +41.2 and
+49.9 ms relative to ordinary at the median of paired cold
differences. [Matched comparison](final-paired.json.gz).

The third worker's output stays provisional. The coordinator's
checked IR, Wasm, and diagnostics match at jobs 1, 4 and 8.
The trial runs also audit the previous two handoffs. With the new
flags disabled, the emitter binary matches its predecessor in all
10,061 usual output and diagnostic comparisons.
[Frozen proof](final-frozen-proof.json.gz) ·
[Ordinary-path equivalence](equivalence-summary.json).

## Repeat the earlier resumption

A second nine-round series compares all three worker launches
against ordinary checking in the same executable. All 36 output
rows pass. In all nine resumed rows the worker validates the
769 effects and two return roots, checks 980 entries and adds no
diagnostics. The packet reaches the coordinator 12.7 ms after
demand and 13.2 ms before ordered finish at the median. The
cleaner later cut at 1015555 leads ordered finish by 5.9 ms in
this series. The resumed mode adds 42.6 ms to cold wall time
at the paired median while both paths run. The ordinary median
is 1,645 ms. Median CPU pressure in each arm is below 2%.
[Matched resumption comparison](resumed-paired.json.gz).

The first attempt at the series interleaved a worker record with
a coordinator timing line. Writing each timing line and worker
diagnostic as one pipe record resolves the harness failure.
[Rejected trace](resumed-interleaved.log.gz).

The resumption matrix matches coordinator IR, Wasm and warnings
at one, four and eight jobs. The earlier packet still has the
same 785 source-backed frame origins as the ordered check and
122 extra entries with source origins. With experimental flags
disabled, the last executable matches all 10,061 usual output
and diagnostic comparisons.
[Resumption matrix](resumed-proof.json.gz) ·
[Resumed frame origins](resumed-frame-summary.json.gz) ·
[Final ordinary-path equivalence](resume-equivalence-summary.json).

## What still limits the speedup

The best repeatable lead is 13.2 ms. The exact ordered lease
applies its packet in 2.9 ms at the median. Applying an early
packet also requires ID translation. An installation as fast as
the exact lease could recover about 10 ms at the current cut.
The previous measured deficit from the first two handoffs was
15–17 ms at the paired median, so there is still a gap even at
that application cost. The next narrower experiment is to recover
the two remaining checks at the earlier 629077 cut and measure
the additional lead. Its backedges also reach inherited
declarations 446287 and 441229. Both are still active in the
copied checking stack. [Backedge trace](resumed-early-cycle.log.gz).

For a reusable design, workers need stable identities for
completed callees and private storage for their body changes.
The coordinator would compose the second worker's canonical ID
map with the third worker's inherited IDs. It would then validate
specialization, effect and return-root order before skipping the
ordinary check. Exact table comparisons on Blot2 and repeatable
cold gains are still required.

The [earlier-launch follow-up](../earlier-launch/README.md)
resumes through both of those declarations. It measures the
extra checking and retains the coordinator's map to translate
the third worker's packet.

## Reproduce

Build the generated C and runner from the
[at-demand lease](../../../2026-11-30/parallel-typechecking/merge-cost/ordered-handoff/build-group/body-local/README.md#reproduce).
Apply `codec.py` and `early.py` to the C, and `run.py` and
`early-run.py` to the runner. Compile with the same Clang
invocation. The backedge tracing binary also applies
`trace-cycles.py` to the C. The two additional receipts add
`late-receipts.py` after that. The inherited specialization
probe also applies `active-receipt.py`, `return-roots.py`, and
`effect-prefix.py` in order. The timed resumption run also applies
`atomic-trace.py`. Pass `--narrow-packet` to
`return-roots.py` to reproduce the 4,096-word limit.

Keep the common copied two-worker flags with
`--build-capture descendant --descendant-tails --exchange ready:1162775,1376974`.
Use `--compare-emitter-codec --no-proof --rounds 7 --plain-output`
for the emitter comparison. Add `--emitter-codec` for the
subsequent experiments. Use `--trace-build-calls --only install`
to record candidate boundaries and `--trace-build-cycles` with the
tracing binary at an early launch. For the clean earlier launch,
use `--compare-build-launch 1015555 --no-proof --rounds 9 --plain-output`.

With the additional receipts compiled in, use `--late-receipts`
and `--exchange ready:194799,1134708,1162775,1376974` to select
both analysis passes. Keep `--build-launch-call 1015555` for the
early solo probes. Repeat `--compare-build-launch 1015555`
with `--no-proof --rounds 9 --plain-output` for the four-receipt
timings. Use `--build-launch-call 1015555 --rounds 0 --plain-output`
for the output matrix. The separate `--build-frames` run uses
the earlier lease's `frame-summary.py TRACE REPORT`.

For the inherited specialization probe, add
`--inherited-receipt --return-root-receipt --build-launch-call 325635 --only install`
to the four-callee setup. Use the same flags without
`--return-root-receipt` to isolate the return-root shape check.

For the timed resumption comparison, select
`--compare-inherited-launch 325635 --compare-build-launch 1015555`
with `--no-proof --rounds 9 --plain-output`. The resumption arm
enables both inherited receipt flags and requires a successful
replay. Set `--rounds 0 --plain-output` with
`--compare-inherited-launch 325635` for the output matrix.
