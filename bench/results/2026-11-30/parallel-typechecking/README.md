# Parallel type-checking experiment

The member-resolution workers supplied 14,584 results on frozen Blot2. The
serial checker accepted those results after checking the actual receiver layout
and token. The additional pass did not reduce cold compile time. The branch
exposes the implementation as an experiment. Use `GOOSE_CHECK_PARALLEL_FIELDS=index`
or `GOOSE_CHECK_PARALLEL_FIELDS=sites` to enable field preparation. Use
`GOOSE_CHECK_WIDE_BODIES=1` independently to broaden whole-body admission.
Set `--jobs 8` and `GOOSE_CHECK_BATCH_STATS=1` to see the counts on stderr.

## Admission and design

The [admission probe](admission.patch) inspected the existing transactional body
checker. On Blot2, 3,632 of 10,234 top-level functions passed the structural
predicate. Of those, 20 passed the signature predicate. Self-hosting had 1,040
structural candidates and 63 signature candidates. The batch requires 64. There
were no diagnostics or optional globals at this point in either workload.
[Raw counts](admission.txt).

Astra 6.2 proposed starting with immutable data that applies inside otherwise
effectful bodies. Once nominal layouts are complete, workers build hash tables
in disjoint slices. The checker reuses the field identity and declaration
ordinal when binding named record literals and checking members or method
collisions. The second pass scans disjoint body windows for member expressions
rooted in explicitly typed parameters. Token and receiver-layout validation at
the actual use handles shadowing, dereferences, narrowing, and other changes to
the receiver. The serial checker still evaluates each expression and publishes
its effects and diagnostics in the usual order.

## Cold Blot2 measurements

Each entry is a median of within-round candidate minus control differences, in
milliseconds. These are direct Wasm64 compiles at `-O0 --jobs 8`, without
`--cache-dir`. Time in type checking excludes lifetime analysis. Each round
alternates execution order among three configurations and verifies ordered
diagnostics and output bytes. The first round warms filesystem pages and is
excluded. The samples were collected on an AMD Ryzen 7 7800X3D.

| Experiment | Control | Rounds | Cold wall | Type checking | CPU |
|---|---|---:|---:|---:|---:|
| [Nominal field index](field-ab.json) | Same binary, index off | 9 | +9.65 | −4.16 | −10.26 |
| [Member-site precheck](sites-ab.json) | Same binary, index only | 9 | −0.70 | +4.96 | +9.34 |
| [Single-overload call signatures](signature-ab.json) | Same binary, index only | 11 | −0.33 | +0.68 | −2.80 |
| [Sealed layout fast path](sealed-ab.json) | Same binary, index off | 11 | +10.48 | −5.07 | +11.85 |

The four independent reference series ranged from 1.39 to 1.54 s cold, with
240–258 ms in type checking and 1.04–1.15 s in lifetime analysis. The index
and sealed-layout variants changed pure checking by −3.20 and −5.91 ms
respectively against the separately emitted frozen reference. Their paired
cold deltas against that reference were −0.25 and +4.46 ms. The duplicate
control in the member-site series had a −15.65 ms cold delta. There is no
repeatable end-to-end speedup here.

The [final single-binary comparison](combined-ab.json) tested the merged
experiment against its default mode with all toggles unset. Each arm had
12 timed rounds. The default median was 1,466.4 ms.

| Mode | Median cold wall (ms) | Paired cold wall (ms) | Paired type checking (ms) | Paired lifetime (ms) |
|---|---:|---:|---:|---:|
| Default | 1,466.4 | +0.0 | +0.0 | +0.0 |
| Member sites | 1,463.1 | +6.4 | +0.2 | +4.9 |
| Wider body admission | 1,474.8 | -11.3 | +0.2 | -11.2 |
| Both | 1,481.5 | -11.2 | +3.4 | -13.6 |

The combined mode added 3.4 ms to type checking. The paired cold reduction
came from variation in lifetime analysis, and the combined median wall
time was higher than the default median. The modes remain opt-in.

The index has 194 layouts and 9,664 slots on this input. The member pass
proposed 16,743 results and the checker consumed 14,584.

The initial widened-body prototype inadvertently excluded booleans. After
retaining the original scalar types and adding the broader primitive range
and prevalidated value parameters, Blot2 had 110 eligible functions. Of those,
seven were prechecked and four committed. Self-hosting had 82 eligible
functions, of which nine prechecked and all nine committed. Most bodies
still needed operations or dependencies outside the worker's supported
subset. The patch and proof for the corrected probe are available alongside
the [admission counts](widened-admission.json) and [verification](widened-body-checks.json).

## Reproduction and correctness

The compiler source base is `ed9b9cd`. The reference was built from its
tracked bootstrap C with Clang 23.1.5, `-O2`, without profile use. Experiments
were emitted as native C at `-O2 --jobs 1` by `v2026.4-12` (SHA-256
`f9471d68e8b8cbf4146f009dfb0dd2eaf1f86b8f0e7ac1a05540d50ca65972e2`) and
compiled with the same Clang flags. Executable hashes and all samples are
recorded alongside the measurements. The archived patches are independent and
apply to the base using `git apply --unidiff-zero`. The original measurement
toggles are `GOOSE_CHECK_NO_FIELD_INDEX=1` for the field and sealed controls,
`GOOSE_CHECK_FIELD_SITES=1` for the member-site arm, and
`GOOSE_CHECK_NO_CALL_SHAPES=1` for the signature control.

Blot2 was archived at `98f277f2e0cdb61844197cff8050daa5b10a2bfe`.
The accepted copy uses the [grow-only scratch adaptation](../../../../docs/FEATURES.md#blot2-compatibility)
in the reflection sort. All candidates used the same archived input and
compiler stdlib from `v2026.4-9`. The worktree hashes are in the timing JSON.
[measure.py](measure.py) takes the frozen entry point, tree and stdlib paths
and explicit compiler paths. Each toggle arm can be run through a wrapper
that sets the corresponding environment variable.

The [prototype checks](prototype-checks.json) compared Wasm64 and native C
at 1, 2 and 8 jobs, and checked IR at 8 jobs, on padded structs, defaults,
a generic call, nested members and shadowed receivers. The checks also compared
missing-field and field-as-method diagnostics. Across the six builds, patched
Blot2 produced identical Wasm and four warnings. The original Blot2 copy was
rejected with the same grow-shrink diagnostic. The resulting Wasm was then
fed to the pinned `goose-wtime-aot` build to compile Fibonacci. All produced
the same Fibonacci Wasm. The [combined-build checks](combined-checks.json)
repeat those comparisons with each mode and with both enabled. They also
compare all of Blot2's checked IR at one and eight jobs. The four digests
matched. [Verification harness](verify.py).

[Full qualification](qualification.json) passed with both modes enabled.
The compiler reached a bootstrap fixed point. Standard conformance passed
10,790 of 10,801 rows and memory64 passed 4,771 of 4,779, with zero unexpected
failures or newly passing known gaps. All 54 native checks passed. The unit
suite passed 198 tests with one optional AOT tool skipped. Equivalence found
zero differences in 10,061 comparisons against the frozen reference.

## Full body checking

A production whole-body pipeline needs a bigger boundary than a read-only
member or call hint. Worker continuations must keep their typed changes and
relocatable IDs private. A single coordinator needs to publish them in demand
order and perform specialization and recursive effect updates at the same
points as the serial checker. A worker should suspend at an unresolved call,
with defaults, overload trials, flow, and diagnostics accounted for in the
continuation. A first vertical slice can start with a resolved call, suspend
and resume its caller, and prove equality of specialization order, IR and
diagnostics before adding general overloads.

The earlier measured body graph estimated at most 224 ms of eight-worker
savings under ideal scheduling. That is an upper bound for the measured
256 ms body workload. Real coordination, copying, and serial work reduce the
gain. The continuation scheduler was designed and remains unimplemented.

The [chunking follow-up](chunking/README.md) measured coarse, fine, and
weighted buckets. The current worker passes have about 0.12 ms of
scheduling headroom at their measured bucket costs.

The [continuation follow-up](continuations/README.md) preserved completed
statements across nested qualified calls and committed three resumed
Blot2 bodies. The same follow-up measured the remaining serial regions.

The [prefix publication experiment](prefix-publication/README.md) used
worker results before unsupported calls in 107 real Blot2 bodies. Its
measured serial coverage was too small for a cold speedup.

The [statement-region experiment](statement-regions/README.md) continued
checking after unsupported statements. Blot2 adopted 618 regions and saved
only 0.18 ms of serial checking before paying for preparation and publication.
The implementation was archived after the paired cold runs showed no speedup.

The [table-growth trace](state-cost/README.md) measures which slices of the
ordinary checker would need worker-local allocations and ordered publication.

The [private match storage experiment](match-arenas/README.md) reused the
ordinary checker in a worker and verified scope, symbol and node relocation
after a generic call. It measured a small Blot2 cohort and traced the cost of
forcing a worker to yield at every call.

The [prepared call experiment](prepared-calls/README.md) measured the
already-checked callee cohort, reused 13,369 prepared choices and removed
the second dispatch on Blot2. The paired cold runs showed no speedup.

The [private checker experiment](private-checker/README.md) ran the ordinary
checker in Linux workers and resumed from an ordered Blot2 call. That
continuation reproduced the checked IR and Wasm64. Grouping workers by file
or call closure did not improve the worker phase over round robin.

The [ordered call publication experiment](call-publication/README.md)
installed results from five private workers at successive call boundaries
and skipped their serial callee checks. The checks were output-equivalent.
Forking and transferring the state increased cold compile time.

The [persistent checker experiment](persistent-checker/README.md) removed
state copies from ordered handoffs and measured early sibling checks.
It also verified reclaiming most of the integer and binding work rows
before a caller resumes.

The [callee exchange experiment](callee-exchange/README.md) publishes
a completed dependency to an overlapping checker and reuses its effects.
It identifies three type IDs that still need remapping before the early
caller can be published.

The [ordered publication experiment](ordered-publication/README.md)
installs the overlapping worker's typed result at the ordered demand
and skips the coordinator check. Checker state and emitted outputs
matched. Full snapshot capture and planning added substantial overhead.

The [native publication experiment](native-publication/README.md)
replaced the snapshots and planner with a changed-row journal and native
relocation. It reproduced the checked output and still increased Blot2's
cold wall time. The coordinator reached the call before the worker could
finish checking and preparing the result.

The [larger sibling experiment](larger-sibling/README.md) starts Blot2's
`compile` check early and reuses completed dependencies across different
signature IDs. It found all 47 ordered specializations in the worker in
the same relative order and identified 11 generated tokens that need
per-site relocation. The coordinator still checks that larger closure.

The [ownership and compact transfer experiment](owned-publication/README.md)
reconstructs the larger worker's ordered node and specialization tables
from branch allocations. It measures the compact packet on the larger
window. The full larger result has yet to be installed.

The [larger live installation](large-installation/README.md) skips the
coordinator's `compile` body check and matches checked IR, Wasm64,
and warnings at one, four and eight jobs. The snapshot planner
dominates its cold regression.

The [earlier live installation](early-installation/README.md) preserves
the same outputs while starting the larger worker before `check`.
It also times native range assignment and packed node installation
with prepared identity maps.

The [live allocation matching experiment](native-live-ownership/README.md)
builds the alias maps from native checker state as the worker publishes
its compact packet. It measures the time left at the earlier ordered
call and retains the ordinary check as the output reference.

The [live node installation trial](live-node-installation/README.md)
reconstructs the entire checked node table directly from the live maps
and compact packet. It compares the table with ordered checking at
three job counts and measures the cost of the trial and its validation.

The [native checker installation](native-state-installation/README.md)
extends the node handoff to the durable checker state and skips 909
body checks in the ordered call. Checked IR, Wasm64, and warnings match
at one, four, and eight jobs. Incremental index updates reduce the join
cost. The paired cold runs still favor ordinary checking.

The [call-boundary sweep](closure-sweep/README.md) verifies native
installation for two more closures and traces why the 3,030-body
`run` closure falls back. A streaming page-copy variant was slower
in the paired comparison.

The [ordered dependency experiment](cycle-dependency/README.md)
lets the larger `run` worker resume through its recursion boundary.
An adaptive group reuses 47 earlier results and removes 604 worker
body checks. The resulting packet still arrives after the ordered
checker would finish, and the native installer finds a symbol conflict.

The [coordinator page-cost experiment](coordinator-page-cost/README.md)
measures the cost of its private writes after a fork. An earlier fork
restores the coordinator's serial system time and reduces pure checking
by 6.8 ms in a paired phase run. Concurrent parsing costs 13.7 ms and
leaves cold compilation slower.

The [shared parsed input experiment](shared-parsed-input/README.md)
gives the two checkers private copies of mutable arenas and consumes
one parse. Installation saves 16 ms at the ordered call in paired
phase timings. The coordinator spends about 22 ms more before demand,
and cold compilation still needs a repeatable speedup.

The [direct node writes experiment](direct-node-writes/README.md)
replaces worker page tracking for existing nodes with a row journal
and lets the coordinator keep its node writes private. The installation
matches the ordered checker. Eliminating thousands of faults has not
yet produced a repeatable cold speedup.


The [packed node and shared append experiments](node-indexed-updates/README.md)
reduce the ordered checker's private copies and let workers put new
rows directly in shared storage. The 909-body installation still
matches the ordered checker at one, four, and eight jobs. A paired
repeat remains slower cold. The larger `run` proof advances past
jump targets, declarations, and several generated child conflicts.

The [ready body group experiment](ready-groups/README.md) measures
which parts of `run` finish before their individual ordered calls.
The earliest launch has about 91 ms of such work in the concurrent
trace. Two inner calls install with matching checked IR, Wasm64, and warnings
at one, four, and eight jobs. Their effect state still differs from
the ordered checker, and the paired cold timings remain slower.

The [worker checkpoint experiment](worker-checkpoint/README.md)
publishes the result of `initOpen` from inside the `run` worker.
Two launches preserve every audited table and checked node.
Replaying the accepted identities also yields an exact `complete`
checkpoint. The original standalone call is about as cheap as the shared
installation at the join. Coordinator page faults add about 18 ms
before demand, and the cold speedup remains open.

The [streamed checkpoint experiment](streamed-checkpoints/README.md)
installs `initOpen` and `complete` from one worker in one compile,
displacing 2,043 serial body entries with matching ordered state.
Sharing the first packet's append data reduces packing time. The
second packet still arrives 51.1 ms after demand in paired cold runs.

The [independent checkpoint experiment](independent-checkpoints/README.md)
runs `complete` beside `initOpen` on a second worker. Matching earlier
allocations and supplying ordered root inputs preserve the checked
state on frozen Blot2. Separating the workers removes the late second
packet from the critical path in the first two-worker comparison.

The [coordinator merge experiments](merge-cost/README.md) check the
three prerequisites in the completing worker and install `complete`
with matching ordered state. Two helpers cut packet placement from
about 23 ms to 16 ms. Background page preparation and huge-page
restoration narrow the fork costs. The final variant remains 12.5 ms
slower cold at the paired median in the 15-round repeat.
