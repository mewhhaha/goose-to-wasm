# Check the second Blot2 group in its own worker

A second worker now checks `complete` from the same launch snapshot
as the `initOpen` worker. The second packet moves from **53.7 ms late**
to **5.9 ms early** at the actual ordered join. Combining the workers'
allocation maps preserves checked nodes and specialization order.
Separate installation runs reproduce the pinned checked IR, Wasm64,
and four diagnostics at `--jobs 1`, `4`, and `8`. Versioned root
inputs now reproduce the ordered lists and effect summaries at the
second join on the frozen workload.

## Match independently recorded allocations

The [streamed experiment](../streamed-checkpoints/README.md)
checked both groups in one worker. That allowed the second packet to
inherit the first worker's allocation IDs unchanged. Even its better
launches still delivered the second packet well after demand.

The two-worker prototype gives each child separate packet mappings,
ownership tapes, pipes, and shared append files. The first worker
exits after publishing `initOpen`. The second directly checks
`complete`, so its tape lacks the ordered caller's earlier
`initOpen` events. The [first trial](trial-663100.log.gz) rejects a
binding where the worker and the installed prefix have separately
allocated the same generated type. Using the direct call's merge
without a synthetic open checkpoint still encounters the collision.
[Direct trial](direct-audit-second-663100.log.gz).

To detect this overlap, the installer retains the first worker's
completed tape, semantic specialization keys, and accepted map. At
the second join it matches uniquely identified events against the
coordinator first and the earlier worker second. Both sides of the
second match expose their own allocations with nested child ranges
excluded. The earlier worker's raw ID maps to an already installed
ordered ID. A match is accepted only when the spans have the same
size and the composed assignments fit the existing one-to-one map.

The second join finds 181 overlapping events for launch 663100,
and 218 at both previously validated earlier starts. It now matches
all **1,546,751** node rows and **33 of 40** checker tables. In the
audit the coordinator installs the first result before running the
ordinary second check. The specialization and need-frame tables
agree. [Audit](composed-audit-second-663100.log.gz).

## Cold comparison

Nine rounds rotate three arms of the same Clang 23.1.5 `-O2`
executable pinned to CPUs 0–7. The frozen workload compiles to
direct Wasm64 at `-O0 --jobs 8` with no compiler cache. Both worker
arms install the packet at each join. Cold deltas are medians of
within-round differences. Pure checking excludes lifetime analysis.

| Mode | Median cold wall | Paired cold change | Paired pure checking change | Second packet relative to demand |
|---|---:|---:|---:|---:|
| Ordinary | 1,607.8 ms | — | — | — |
| One worker, two checkpoints | 1,764.5 ms | +92.5 ms | +78.1 ms | 53.7 ms late |
| Two independent workers | 1,666.6 ms | +28.0 ms | +17.1 ms | 5.9 ms early |

The diagnostic two-worker arm wins three cold pairs and one pure
checking pair. The second packet takes 10.0 ms to pack, down from
17.7 ms for the cumulative packet. The coordinator needs another
22.1 ms from second demand through installation. [Timing data](composed-paired.json.gz) ·
[Output matrix](composed-output.json.gz).

## Trace the remaining semantic differences

The root and effect tables use ordered IDs and linked lists. A
diagnostic build compares the reachable lists by their ordered
contents, ignoring storage IDs. There are no cycles or invalid
links. The independent projection differs in 226 node-root lists,
7 symbol-root lists, 8 effect lists, and 4 return-root lists.
The single-worker control agrees on every list. The four return
owners each miss the same four roots. A separate set of extra
node-root entries includes three roots in `Project.deinit`.
[Two-worker report](dependencies-dual.json.gz) ·
[Single-worker control](dependencies-stream.json.gz).

The affected reference returns include `Snapshot.state`,
`Snapshot.options`, and the two `cause` wrappers.
`Snapshot.state` indexes the global `states` array. The first
worker adds its four roots during `revision_inputs::init`,
which `initOpen` calls to build the options owner. At launch
the roots are absent. An isolated `complete` check adds them
later in its own `init` traversal. `projects` is also empty at
launch and gains three roots in that traversal.
[Source locations](locations-dual.json) · [Publication trace](frontier.log.gz).

## Send a root list before its first consumer

In the traced run, the `initOpen` worker checked
`revision_inputs::init` and made the four roots available
16.1 ms after launch. The `complete` worker entered
`Snapshot.state` about 3 ms later. A pipe now publishes the stable
root and kind values at the producer's return. The consumer waits
before its body, keeps its own row IDs, and the installer verifies
the same list at the ordered join before mapping those IDs.
The first diagnostic receives the list in about 14 µs. Every
symbol-root and return-root list now agrees.
[Timeline](shared-root-timeline.log.gz) · [Handoff](shared-root-audit.log.gz) ·
[List comparison](dependencies-root-input.json.gz).

Some duplicate checks need an earlier context. In the first worker,
`Project.deinit` completes while `projects` still has no roots.
The `complete` worker calls it after adding three roots. Similarly,
`Snapshot.deinit` and `Snapshot.valid` are already checked by the
time `initOpen` adds the four `states` roots. The second worker can
use the first worker's verified empty list within those duplicate
bodies, then restore its newer list after the return. This makes the
effect tables exact. It leaves two node-root differences, both inside
the duplicate check of the `init` producer itself.
[Scope trial](shared-scope-valid.log.gz) · [Remaining lists](dependencies-root-scope-valid.json.gz).

Repeating the producer under the same earlier view restores those
last two lists. The ordered result already owns the repeated
construction's four rows. The composed map coalesces the forwarded
and recreated copies after comparing their values, kinds, and
relocated tails. The second audit compares all checked nodes and
37 checker tables byte for byte. It compares all 173,153 populated
root lists in order and verifies that every link goes to an earlier
valid row. Both implementations have 68,273 root rows. The root
storage IDs may differ. The checker reads these tables through their
lists, and the audit also compares the effect, return-root, and
specialization tables byte for byte.
[Repeated-producer collision](shared-scope-final.log.gz) ·
[Coalesced audit](shared-scope-coalesced.log.gz).

## Repeat the cold comparison with exact root inputs

All 42 timed and verification rows pass. The separate output matrix
checks Wasm64, ordered diagnostics and checked IR at one, four, and
eight jobs. The mixed audit installs the first packet before auditing
the second. The earlier launches 9854 and 662865 also pass that audit.
[Main comparison and output checks](coalesced-paired.json.gz) ·
[9854 audit](coalesced-9854.log.gz) · [662865 audit](coalesced-662865.log.gz).

| Mode | Median cold wall | Paired cold change | Paired pure checking change | Second packet relative to demand |
|---|---:|---:|---:|---:|
| Ordinary | 1,746.9 ms | — | — | — |
| One worker, two checkpoints | 1,902.1 ms | +145.5 ms | +88.8 ms | 54.0 ms late |
| Two workers with ordered root inputs | 1,829.5 ms | +38.9 ms | +24.1 ms | 7.1 ms early |

The second worker wins two of nine wall pairs and zero checking pairs.
The root receiver takes 15 µs at the median. The coordinator spends
21.7 ms at the second join. The first join spends 9.4 ms updating
indexes after materializing checker rows.
[Verified timing trace](coalesced-paired.log.gz).

A focused next change is to measure each first-join index and keep
the verified prefix in place when the worker only adds rows. The
entire measured index phase bounds that saving to about 9 ms. To close
the remaining gap, a larger change can share immutable checker input
and allocate writable rows privately from the start. The coordinator
uses 33.5 ms of system time from launch to second demand, including
the first handoff. An earlier separate probe traced about 18 ms of
extra coordinator elapsed time to its forked prefix. Those figures
identify where to measure the new layout. [Earlier fork comparison](../worker-checkpoint/README.md#measure-the-time-the-coordinator-spends).

## Reproduce

Generate the native C through [the streamed experiment](../streamed-checkpoints/README.md#reproduce),
including its `binding-tag.py` step. Apply [build.py](build.py) to add
the two children and [compose.py](compose.py) to combine their IDs.
Build the resulting C using Clang 23.1.5
`-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.
Generate the runner by applying [run.py](run.py) to
[the previous runner](../streamed-checkpoints/run.py), and pass the
same five positional paths as in that experiment, on CPUs 0–7.
Use these options for the comparison before root replay.

```sh
--rounds 9 --freeze --compare-dual --launch 663100 --no-proof
```

For the final build, apply [root-input.py](root-input.py),
[root-scope.py](root-scope.py), [dump.py](dump.py), and
[root-audit.py](root-audit.py) to the composed C in order.
The named IDs in the options are pinned to this workload.
The benchmark and proofs use these options.

```sh
--rounds 9 --freeze --compare-dual --root-input 9276:1020802:1020760 \
  --root-scope 4817:362578,9276:1021135,9276:1020712,9276:1020802 --root-audit
```

To dump lists for a diagnostic comparison, build after `dump.py`,
use an existing empty directory with `--dump-dependencies`, and run
the mixed audit with `--only audit-second --dual --freeze`.
Use [dependencies.py](dependencies.py) on that directory and
[locations.py](locations.py) on the list comparison plus the
pinned checked IR. Add [frontier.py](frontier.py) to the composed C
for the timing trace with `--frontier 4817,9276` and
`--frontier-functions 362578,1020760,1020779,1020802,1020854,1020982,1021135,1028193,1037136`.
The initial list and timeline diagnostics were built at `-O1`.
