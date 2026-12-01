# Publish the earlier Blot2 build packet

The earlier third-worker launch can now finish without checker
diagnostics. The coordinator can read its packet and translate
IDs that were already present at the launch. The coordinator
still runs the ordered `build` check. Installing the early result
also requires a translation for IDs allocated during the check.

This is the same frozen Blot2 compiler workload, stdlib,
Clang 23 `-O2` and direct Wasm64 `-O0` compile as the
[previous resumption experiment](../emitter-handoff/README.md).
The timed runs use eight jobs on CPUs 0–7 and no compiler cache.

## Complete the two outstanding dependencies

At call 629077 the copied checker stack still contains three
declarations that the worker will call. The previous codec
handled 1341655. Separate slots now publish and verify the
ordinary results for 446287 and 441229 as well. A slot only
participates if that declaration was active at the common cut.

446287 reuses 736 ordered effects. The first 441229 trial
rejects a return root that refers to a local binding. Its result
has 225 return roots, including five locals. These local
symbols and their owning functions already exist on both sides
of the cut. The receiver checks the type, owner, slot, source
token and flags before reusing them. It installs all 162 effects
and 225 return roots with the ordinary helpers. All three
receipts succeed and the early worker produces no diagnostics.
[First two receipts](peers-629077.log.gz) ·
[All three receipts](local-return-629077.log.gz).

The earlier worker adds 1,041 need-frame entries compared
with 850 in order. All 785 source-backed entries of the
ordered check occur in the same relative order in the worker.
The worker also adds 181 source-backed entries. The largest
remaining duplicated subtree accounts for 15 entries.
[Frame trace](frames-peers.log.gz) ·
[Frame attribution](frames-peers-summary.json.gz).

## Measure the available installation window

Both series rotate the ordinary path and three worker
launches with a single executable per series. Each series has
36 passing cold builds. The first series shares the machine
with another compile. The quiet series sees median CPU
pressure below 1% in every arm. It repeats the same workload
with the share-audit hooks compiled in and disabled.

| Quiet series | Third worker starts before demand | Packet after demand | Packet before ordered finish | Paired cold change |
|---|---:|---:|---:|---:|
| After `complete` | 24.9 ms | 21.8 ms | 3.2 ms | +61.4 ms |
| Call 325635 | 46.1 ms | 11.8 ms | 12.3 ms | +64.6 ms |
| Call 629077 | 59.6 ms | 10.8 ms | 15.1 ms | +63.8 ms |

The ordinary path takes 1,477 ms at the quiet median. The
earlier launch starts 13.5 ms sooner than call 325635 and spends
12.4 ms longer checking. The median packet arrives 1.1 ms
sooner relative to demand. None of the quiet packets arrive
before demand. All nine of the earliest packets arrive before
the ordered check finishes. These wall times include both
checks of the third body.
[Quiet comparison](paired-quiet.json.gz) ·
[Separate reference series](paired-peers.json.gz).

The earlier launch passes the coordinator IR, Wasm and
warnings matrix at one, four and eight jobs. The matrix
requires all three receipts and a clean worker result.
[Output proof](proof-peers.json.gz).

## Retain the completed worker's ID map

The coordinator allocates the packet and the tail file before
the workers fork. The third worker publishes the record
buffer and the file-backed tails with one release store.
The coordinator verifies record bounds, range order, lengths
and tail backing, and reads the packet after the ordinary
check in these audit runs.

At launch 629077 the coordinator reads 5.96 MB of records plus
17.13 MB of file-backed tails. Its retained map covers all
1,353,134 node IDs present at the common cut, including 47,057
whose canonical IDs differ. It also covers all 2,166 inherited
specializations, including 337 translated IDs. The packet
updates 41,402 inherited node rows. All their destination slots
are known. Among them, the 2,720 rows that reference only
inherited IDs agree byte for byte with the ordered check
after relocation. Another 38,682 rows require IDs outside
the inherited prefix. Call 325635 verifies 2,647 rows under
the same restriction. [Earlier audit](rebase-629077.log.gz) ·
[Later audit](rebase-325635.log.gz).

## Compare newly allocated nodes against the ordered result

For this audit, the ordered check supplies expected IDs. Each
inherited node slot acts as a possible anchor. When its scalar
fields and inherited references agree, paired fields can propose
a one-to-one translation for an appended node, type, symbol,
scope or token. This extends the count of exact inherited
node rows from 2,720 to 33,413 at launch 629077. The remaining
7,989 still contain unresolved references.

The auditor also follows the new node references into the
actual packet and file-backed tails. It expands 4,648 direct
node anchors to 18,902 proposed pairs. Of those, 18,894 new
node rows match the ordered result byte for byte after
translation and eight have unresolved references. None of the
tested domains has a conflicting pair or an adjacent reversal
in the resulting allocation order. The worker appends 83,163
nodes while the ordered checker appends 73,102. The proposed
pairs cover 18,902 of the 73,102 ordered appends.
[Direct anchors](append-629077.log.gz) ·
[Reachable append rows](follow-629077.log.gz) ·
[Later-cut control](follow-325635.log.gz).

This comparison still uses the ordered result. It tests the
representation and order of mapped rows and gives the next
publication trial a reference. It leaves branches and unmapped
rows outside the comparison. With experimental flags disabled,
the shared-packet compiler matches all 10,061 ordinary-path
output and diagnostic cases. [Equivalence](equivalence-summary.json).

## Timing and relocation limits

The next incremental experiment is to journal ownership of the
third worker's allocations and match checks that the coordinator
already finished. The measured 15.1 ms window is the upper
bound before accounting for that work and actual installation.
Earlier launches alone buy only about a millisecond in the
current comparison.

A more substantial change would give new rows stable
function-local identities as they are created. An ordered
coordinator could then reserve canonical IDs once and translate
new references directly. That requires redesigning allocation
and specialization publication together. The measured ordering
of 18,902 anchored nodes makes duplicate removal and ordered
allocation a concrete design to test. Exact state equivalence
and a cold speedup still require an actual installation.

The [allocation planning follow-up](../ownership-plan/README.md)
builds a proposed map from the ownership records before running
the ordered check. It recovers the node IDs and specialization
order verified by this oracle.

## Reproduce

Generate the C and runner from the
[previous resumption experiment](../emitter-handoff/README.md#reproduce),
including its atomic trace. Apply `peer-slots.py`,
`local-return.py`, and `share.py` in order to the C, and
`peer-run.py` to the runner. The append oracle also applies
`append-probe.py`, then `append-follow.py` to follow references
into the tail rows. Compile with the same Clang invocation.

Use the same copied two-worker flags and
`--build-capture descendant --descendant-tails --emitter-codec --late-receipts`
with `--exchange ready:194799,1134708,1162775,1376974`.
Use `--compare-inherited-launch 325635 --compare-extra-launch 629077`
with `--no-proof --rounds 9 --plain-output` for the timings.
Use `--compare-extra-launch 629077 --rounds 0 --plain-output`
for the output matrix. The comparison mode validates the
expected set of accepted receipts.

For a solo earlier launch, add
`--only install --extra-inherited --inherited-receipt --return-root-receipt --build-launch-call 629077`.
Use `--share-audit --compare-inherited-nodes` with the shared
packet build, or `--share-audit --audit-append-ids` with the
append-oracle build. Run `--build-frames` separately to capture
the sequence of need-frame origins.
