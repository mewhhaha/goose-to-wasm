# Stage canonical Blot2 append rows before the ordered check

The early third worker now predicts the complete new node, type and
symbol rows for Blot2's `build` body at both tested launch points.
The coordinator stages those rows before running its ordered check.
The ordered check remains responsible for the actual compiler state.

The runs use the same frozen Blot2 and stdlib inputs, Clang 23 `-O2`
build, copied-worker setup and CPU affinity as the
[allocation ownership experiment](../ownership-plan/README.md).
Cold timing uses `goosew` to emit direct Wasm64 at `-O0` with eight
jobs. The Wasm is written to disk.

## Finish the type and symbol allocation maps

The prior plan paired node IDs and scopes, but repeated type and
symbol allocations still shifted later IDs. The new planner reads
the worker's type and symbol append ranges through the packet index,
translates their references through the known maps, and matches
complete rows with unused coordinator rows. Each accepted alias can
make another type or symbol key available. The process stops when
neither table supplies another unique match.

This coalesces 17 types and 18 symbols at launch 629077, and 16 types
and 17 symbols at launch 325635. Both plans then predict the exact
ordered append counts and agree at every independently paired type
and symbol ID. [Earlier launch](rows-629077.log.gz) ·
[Later launch](rows-325635.log.gz).

| Domain | New rows predicted and observed | IDs checked independently |
|---|---:|---:|
| Node | 73,102 | 18,902 earlier, 18,904 later |
| Type | 1,392 | 50 at each launch |
| Symbol | 6,131 | 2,091 at each launch |
| Scope | 9,847 | 4,602 at each launch |
| Token | 548 | 136 at each launch |
| Specialization | 411 | 460 earlier, 430 later, including reused keys |

## Verify the staged payload

After assigning the append IDs, the planner reads each of the node,
type and symbol suffixes and relocates its rows into a separate
buffer in canonical order. This adds a check on the payload itself,
including rows outside the reference walk used to validate the IDs.
The audit excludes the symbol-name hash link, which the existing
coordinator install path rebuilds. All other bytes agree with the
ordered result in all 80,625 tested rows at each launch.
[Earlier payload](project-629077.log.gz) ·
[Later payload](project-325635.log.gz).

All 14 matrix rows reproduce pinned outputs and diagnostics. The
staged payload agrees in the 12 matrix rows that enable it, including
Wasm and checked IR at one, four and eight jobs.
[Output matrix](project-proof.json.gz).
The ordinary path also matches all 10,061 usual equivalence cases.
[Equivalence summary](equivalence-summary.json).

## Compare updates to inherited nodes

The worker also publishes the paused launch value of each inherited
node it modifies. The coordinator translates both rows and performs
a three-way merge against its state at demand. A field the worker
left alone retains the coordinator's value. A field both branches
changed to different values would reject the row.

| Launch | Inherited rows touched | Rows staged and matched | Failed reference translation |
|---|---:|---:|---:|
| 629077 | 41,402 | 29,364 | 12,038 |
| 325635 | 40,688 | 28,836 | 11,852 |

There are no conflicting fields in the rows that translate.
[Earlier merge](node-merge-629077.log.gz) ·
[Later merge](node-merge-325635.log.gz).

Relocating only fields the worker changed recovers 1,442 more
rows at the earlier launch and 1,420 at the later launch. All
30,806 earlier and 30,256 later staged patches match the ordered
rows. All remaining failures, 10,596 and 10,432 respectively,
come from `Node.scope`. The parser uses that word for namespace
tokens and the checker uses it for lexical scope IDs. The row
plan needs to distinguish those meanings in the launch image
and the worker result.
[Earlier changed-field merge](node-fields-629077.log.gz) ·
[Later changed-field merge](node-fields-325635.log.gz).

## Measure the available time

Seven rotating cold rounds compare the ID-only planner to the
planner with staging. Each arm still runs the ordered body after
planning. All 28 Wasm and diagnostic outputs match the pinned values.

| Eight-job early arm | Median wait | Median planning | Median ordered check | Median cold compile |
|---|---:|---:|---:|---:|
| ID plan | 10.8 ms | 12.3 ms | 25.0 ms | 1.828 s |
| ID plan and staged rows | 13.4 ms | 17.4 ms | 25.5 ms | 1.886 s |

Staging adds 5.1 ms to planning at the paired median and adds
1.5–6.3 ms in every pair. The staged arm is 146.8 ms slower per
compile at the paired median against ordinary serial type checking
with the same eight-job compiler invocation. Cold wall time includes
the first two worker handoffs and the third worker's audit. It
measures the experiment with both checks still present.
[Paired timing and hashes](project-timing.json.gz).

## Remaining work

A focused next change is to resolve the inherited scope references,
then stage the translated rows before demand and reuse the native
commit path for the remaining tables. Moving all
observed staging work off that path would save about 5 ms at the
measured median. Skipping the ordered body would remove about 25 ms
of work, with the wait, validation and installation still on the
path. Those are prospective upper bounds. The table maps and the
coordinator updates must agree before the worker can take over.

A larger alternative is to let workers retain function-local node
and symbol IDs and hand the coordinator only the ordered
specialization requests and published checked functions. It would
limit repeated global table walks and allow useful batches to begin
earlier. It requires changing which tables a checker body can
read and write, along with a deterministic merge for diagnostics and
specialization discovery. The current payload comparisons give a
reference for that redesign.

The [next experiment](../namespace-plan/README.md) finishes
inherited node translation and projects text and token interning.

## Reproduce

Generate the indexed planner through `table-offsets.py` and its
runner as described in the
[ownership experiment](../ownership-plan/README.md#reproduce).
Apply `rows.py` and `project.py` to the generated C in order.
Apply `run.py` and `project-run.py` to the runner in order.
Build with the same Clang invocation.

Use the earlier experiment's allocation flags, including
`--indexed-row-reads`, and add `--intern-type-symbols`. For solo
launches use `--only install --build-launch-call` followed by
`629077` or `325635`. Add `--project-rows` to stage the suffix.
For the matrix, use `--project-rows --compare-extra-launch 629077
--rounds 0 --plain-output` in place of the solo launch flags.
For paired timing, use `--compare-extra-launch 629077
--compare-project-rows --no-proof --rounds 7 --plain-output`.

For inherited-node patches, apply `prefix.py` and `prefix-run.py`
to the C and runner, then add `--project-prefix` to the solo
launches with `--project-rows`. Apply `prefix-fields.py` and
`prefix-fields-run.py` next and add `--prefix-changed-fields`
for the changed-field comparison.
