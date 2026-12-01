# Derive third-worker append IDs before the ordered check

The coordinator now proposes canonical append IDs for the
early Blot2 `build` result before running its ordered check.
At launch 629077 the planner coalesces 10,003 of 10,061 excess
nodes. Of 18,902 node IDs known from the ordered comparison,
16,758 agree with the proposed map. The ordered checker still
produces the authoritative program.

The input, direct Wasm64 `-O0` target, eight-job setting,
Clang 23 `-O2` and CPU affinity are the same as the
[earlier-launch experiment](../earlier-launch/README.md).
The two launches use the actual preceding `initOpen` and
`complete` installations. The new planner inherits their
canonical maps.

## Capture the allocation owners

The coordinator retains the two installed workers' ownership
records and records its own intervening work up to the
`build` demand. The descendant records exclusive allocations
in each checker event after its common cut. A receipt that
returns early also closes the checker event. The first run
omitted that close, so its worker allocation recording was
incomplete and the planner did not run.
[First rejected capture](plan-629077.log.gz).

Before the ordered check, the coordinator waits for the
published packet with a bounded wait. It matches events by
canonical function ID or an existing specialization key. It
proposes duplicate IDs when their exclusive allocation spans
have equal lengths. It then assigns the remaining IDs in
worker allocation order starting at the coordinator's current
cursor. The planner makes no writes to the checker tables.
Only after saving its prediction does the coordinator run the
ordered check and compare the predictions with the previous
anchor audit.

| Domain | Worker appended | Planned appended | Ordered appended | Anchored IDs that agree |
|---|---:|---:|---:|---:|
| Nodes | 83,163 | 73,160 | 73,102 | 16,758 / 18,902 |
| Types | 1,559 | 1,410 | 1,392 | 4 / 50 |
| Symbols | 6,718 | 6,155 | 6,131 | 855 / 2,091 |
| Scopes | 11,568 | 9,918 | 9,847 | 4,487 / 4,602 |
| Tokens | 840 | 548 | 548 | 136 / 136 |
| Specializations | 460 | 411 | 411 | See order audit |

Call 325635 produces the same planned and ordered node
counts as 629077. It also recovers 16,758 mapped node IDs,
with 2,146 disagreements. Enabling structural nominal keys
for both checks leaves the counts and agreement unchanged.
[Earlier plan](balanced-629077.log.gz) ·
[Later plan](balanced-325635.log.gz) ·
[Structural-key control](structural-629077.log.gz).

At 629077 the instrumented run waits 16.6 ms for the packet
and spends 2.4 ms planning. These are sample times for a
read-only audit. The prior 15.1 ms measured window between
packet arrival and ordered finish still has to cover
translation, validation and installation.

## Find the displaced nodes

The node IDs first diverge between worker rows 1,433,059
and 1,433,427. All remaining anchored node discrepancies
have the same offset of 58 IDs. All 58 rows come from the
worker's repeated `matchInner` check in Blot2's direct type
lowering. The coordinator has already checked that function,
and its earlier ownership records cover neighboring calls.
The two attempted matches for `match_` each cover one exclusive
node, and no separate completed `matchInner` event survived
in the records. The type and symbol domains have separate
shifts. [Offsets and row owners](locate-629077.log.gz) ·
[Enclosing checks](scope-629077.log.gz).

Matching fields in the coordinator's already checked nodes
supplies 56 direct aliases for the missing rows. Following
references between the new nodes supplies one more. The
remaining row is a detached type argument for the last
statement in `matchInner`. The two launches find the same
57 aliases even though their worker IDs differ.
[Earlier reuse](reuse-629077.log.gz) ·
[Later reuse](reuse-325635.log.gz).

The detached argument is outside the reference walk. Its
preceding allocation belongs to the same worker
event and already has a canonical ID. The next coordinator
row has the same fully translated contents, including the
type and source token. Reusing that row removes the last
offset. Both launches predict 73,102 node appends, exactly
matching the ordered count. The earlier cut verifies all
18,902 anchored IDs and the later cut verifies all 18,904.
[Earlier exact node plan](type-args-629077.log.gz) ·
[Later exact node plan](type-args-325635.log.gz).

This extension spends about 5.1 ms planning in the two
instrumented runs. It adds a walk over the packet and the
already checked body. The later-cut sample waits 12.9 ms
for the packet with that audit enabled.

## Verify specialization order and output

All 460 worker specialization keys at the earlier cut match
their proposed canonical positions, including 49 duplicates
that refer to existing coordinator rows. The later cut matches
430 keys, including 19 existing rows. Both predict the 411
new specializations in order. The proof uses the declaration
and bound types for each key. The type table, binding rows
and effect lists still need a separate exact projection.
[Earlier specialization comparison](reuse-629077.log.gz) ·
[Later specialization comparison](reuse-325635.log.gz).

The balanced planner's coordinator output matches the pinned
IR, Wasm and diagnostics at one, four and eight jobs. Its
ordinary path matches all 10,061 usual equivalence cases.
[Output proof](proof-balanced.json.gz) ·
[Ordinary-path equivalence](equivalence-summary.json).

The exact node projection and pinned output also agree in
the early arm at one, four and eight jobs. The matrix covers
both IR and Wasm with the plan constructed before the
coordinator's check. [Exact node plan matrix](proof-type-args.json.gz).

## Follow references into the other checker tables

Already paired nodes supply some additional aliases. At the
earlier launch this removes one excess type, six excess
symbols and 19 excess scopes. The append counts still exceed
the ordered result by 17 types, 18 symbols and 52 scopes.
The anchored ID agreement in those domains does not improve,
while the node and specialization results continue to match.
[Earlier reference trial](references-629077.log.gz) ·
[Later reference trial](references-325635.log.gz).

The remaining scopes belong to the same repeated function.
The planner groups the existing scopes by their function,
pairs its unclaimed scopes in allocation order and verifies
depth, namespace, parent, frame root and declaration shape.
That finds the remaining 52 at both cuts. Both plans now
predict 9,847 new scopes and match all 4,602 verified scope IDs.
[Earlier scope plan](scope-owners-629077.log.gz) ·
[Later scope plan](scope-owners-325635.log.gz).

The packet now records each table's offset once, with a direct
read for rows stored wholly in its tail file. In seven rotating
rounds, the full early planner takes 13.4 ms at the median with
sequential packet scans and 9.2 ms with the index. The median
within-round saving is 3.9 ms and all seven indexed timings are
faster within their pair. The indexed arm waits 15.5 ms at the
median for the worker and still runs the entire ordered check.
Its complete cold compile is 64.2 ms slower at the paired
median. All 28 output rows match. The indexed version also
repeats the node and scope ID checks with pinned IR, Wasm
and diagnostics at one, four and eight jobs.
[Indexed read comparison](paired-indexed.json.gz) ·
[Indexed output matrix](proof-indexed.json.gz).

## Installation remains the acceptance test

The planner covers the tested node, scope, token and
specialization positions. The type and symbol domains still
have independent shifts, and the proposed map must also
support every other table written by the third body. The
coordinator still runs that body in order in these audits.

A focused implementation can derive the remaining aliases
from interning keys and the already paired scopes. Exact
row comparison, including the rebuilt indexes, is needed
before using those aliases to install the result. The
latest full planner takes more of the installation window
than the first proposal did. The timing budget still
includes installation itself.

A broader implementation would record stable function-local
identities at allocation time and separate durable rows from
scratch rows. That would make repeated scopes and the
detached type argument explicit in the worker's result.
It requires changing the checker representation and the
ordered commit together. The measured allocation order and
the isolated 58-row shift supply checks for that change.

The [next experiment](../type-symbol-plan/README.md) finishes the type
and symbol maps and compares the staged append rows.

## Reproduce

Generate the C through `append-follow.py` and the runner
through `peer-run.py` from the
[earlier-launch experiment](../earlier-launch/README.md#reproduce).
Apply `journal.py` to the C and `run.py` to the runner.
Apply `locate.py`, `spec-order.py` and `scope.py` in order
for the detailed audit. Then apply `reuse.py` and
`type-args.py` for the node refinement. The remaining probes
apply `references.py`, `scope-owners.py` and
`table-offsets.py` in order. Compile with the same Clang
invocation.

Use the earlier launch's common copied-worker flags and
`--share-audit --audit-append-ids --plan-allocation`. The two
solo launch IDs are 629077 and 325635. Add
`--reuse-checked-nodes` for the node refinement and
`--reuse-referenced-rows --reuse-private-scopes` for the
scope plan. Use `--indexed-row-reads` with the last binary.

For the output matrix, replace the individual launch flags
with `--compare-extra-launch 629077 --rounds 0 --plain-output`.
For the row-reader comparison, use
`--compare-extra-launch 629077 --compare-indexed-row-reads --no-proof --rounds 7 --plain-output`.
The two early arms run the same planner with the same inputs.
The timing payload records wait and planning separately.
