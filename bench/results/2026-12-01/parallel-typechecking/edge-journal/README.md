# Reconstruct Blot2's dependency tables before the ordered check

The worker now supplies all 3,856 dependency edges in their ordered
positions at each of the three launch cuts. The late and intermediate
cuts also match the full effect and return-root list tables. The
coordinator still runs the ordered check and compares its result with
the prepared state.

## Replay call reuse in order

The [relocation audit](../relocation-origins/README.md) found 15 missing
dependency edges at the late cut after pairing duplicate rows. The
existing [installer](../../../2026-11-30/parallel-typechecking/large-installation/README.md)
already reconstructed this kind of edge for a different call boundary.
The direct worker now records the resolved calls in its packet using
the same hook. Each record gives the target, token, caller frame, and
the worker edge range for that call.

The planner drops edge rows whose checking frames already belong to
intervening coordinator work. It checks each remaining call against the
coordinator's state at demand. If the callee is already checked there
and the worker did not record the reuse edge, the planner inserts that
edge at the recorded call position. The whole operation is scoped to
an empty nonlocal need list on both sides.

| Launch cut | Recorded calls | Worker edges removed | Reuse edges inserted | Differing ordered edges |
|---|---:|---:|---:|---:|
| 325635 | 4,863 | 149 | 15 | 0 |
| 629077 | 5,074 | 334 | 42 | 0 |
| 363316 | 5,821 | 909 | 113 | 0 |

The removed count includes rows already paired by the allocation
planner. All three audits compare the actual row sequence after
relocation.
[Later audit](late-lists.log.gz) · [Intermediate audit](middle-lists.log.gz) ·
[Earlier audit](early-lists.log.gz).

## Stage the summary list headers

The planner groups the staged effect and return-root suffixes by
function. It validates their link order, updates the projected first
and last rows, and calculates any link from a previous tail. The
audit snapshots the prior tables so it can also compare untouched
headers and prior rows.

At the later and intermediate cuts, all **1,612,422 effect list
headers** and **1,607,193 return-root list headers** match the ordered
check. The prior effect and return-root rows match too. The earlier
cut still differs in 192 effect headers and 143 return-root headers,
along with a prior return-root row.
[Later list proof](late-lists.log.gz) · [Earlier list proof](early-lists.log.gz).

## Replay expression-root updates

The late and intermediate projections initially had two differing
expression-root links. Both concerned the same symbol. For the first
new root, the worker used launch-time head 19567 and the ordered check
used head 65331 from the coordinator's intervening work. A three-way
merge of final index cells rejected that overlap. The node index
alone still had four mismatched heads.
[Final-cell merge probe](late-root-index.log.gz).

The worker now records each root addition and each shared-head write.
The planner starts with the coordinator's root indexes at demand,
skips actions owned by already mapped checking frames, and replays
the remaining actions in order. A new root links to the current
projected head. A shared-head write uses the current projected source
head. The replay rejects duplicate roots, unexpected append order,
and incompatible sharing.

The replay fixes both links at the late and intermediate cuts. All
8,043 appended expression roots, 1,620,010 node-index cells, and
114,980 symbol-index cells match the ordered check. The later
Wasm and checked IR matrix at one, four, and eight jobs matches the
pinned output and diagnostics through the ordered path. The default
compiler passes all 10,061 usual equivalence cases.
[Later root proof](late-root-actions.log.gz) · [Intermediate root proof](middle-root-actions.log.gz) ·
[Wasm, eight jobs](late-wasm-j8.json.gz) · [IR, eight jobs](late-ir-j8.json.gz) ·
[Ordinary equivalence](ordinary-equivalence.json).

## Cold timing

Nine rotating rounds compare ordinary, direct, and direct with the
call journal enabled. The same Clang 23.1.5 `-O2` binary and frozen
Blot2 and stdlib emit direct Wasm64 `-O0` with eight jobs and no
compiler cache. The trials run on CPUs 0–7 of an AMD Ryzen 7 7800X3D.
Both direct arms wait for the worker and stage its result before
running the ordered check. Full list snapshots and the post-check
audit are disabled during timing.

On the later cut, the journal projects 3,856 dependency edges in
every round. Compared with the direct control, its paired median
time changes are +0.15 ms for planning, +0.40 ms for publication, and
+7.1 ms for full cold wall time. The packet arrives 40.8 ms after
demand at the median. Ordinary cold time is 1,634.9 ms, with a paired
difference of +79.3 ms for the direct journal arm. The ordered body
alone takes a median 23.9 ms.
[Matched runs](journal-timing.json.gz) · [Summary](journal-summary.json).

A separate nine-round series on the root-actions compiler enables
the call journal in both direct arms. Root replay adds 2.0 ms to
planning at the paired median. The packet arrives 41.8 ms after
demand with root replay, followed by 13.0 ms of planning. The root
replay arm remains 110.1 ms slower than ordinary cold compilation
at the paired median with the ordered check still enabled.
[Root timing](root-action-timing.json.gz) · [Root timing summary](root-action-summary.json).

The incremental step is to finish the installable projection and try
it in an isolated coordinator that continues compilation after the
call. The edge journal eliminates the need to rerun bodies to obtain
their call-edge ordering. The late launch still needs a shorter wait
before replacing a 24 ms ordered check can reduce cold wall time.

The [installation follow-up](../ordered-install/README.md) replaces the
ordered call with the staged worker result and compares the resulting
Blot2 IR, Wasm, diagnostics, and cold wall time.

An architectural change would have workers record durable table writes
during checking and publish them in dependency order. A coordinator
could then merge those operations as they become ready. This requires
an ownership model for shared checker tables and changes how the
current forked worker captures writes. It targets the wait and staging
costs visible in the matched timings.

## Reproduce

Generate the frames C and runner from the
[relocation experiment](../relocation-origins/README.md#reproduce).
Apply [journal.py](journal.py), [lists.py](lists.py),
[root-index.py](root-index.py), and [root-actions.py](root-actions.py)
in sequence and build the required variant with the same Clang
invocation. Apply [run.py](run.py) followed by [timing-run.py](timing-run.py)
to the runner.

Use the same frozen inputs and the later-cut flags from the relocation
experiment. Add `--direct-edge-journal --direct-list-audit` for the
dependency and summary-table audit. Use 629077 for the intermediate cut.
The earlier audit uses the 363316 launch and its peer and inherited
flags from the relocation experiment.

For timing, build the lists variant. Drop the audit flags
`--relocation-sets` and `--without-baseline`. Use
`--compare-direct-edge-journal --no-audit --rounds 9` in place of
`--direct-edge-journal --direct-list-audit`.
[summary.py](summary.py) reads the uncompressed timings.

For the final-cell merge probe, use the root-index variant and
`--root-index-audit`. Use the root-actions variant with
`--root-action-journal` for the ordered replay. The full replay
audit also enables `--direct-edge-journal --direct-list-audit`.

For the root timing, use the root-actions variant with
`--direct-edge-journal --compare-root-action-journal --no-audit --rounds 9`
and leave the list snapshots disabled.
