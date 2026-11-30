# Publish a checked group from inside the Blot2 worker

The worker that starts `run` can now publish the completed `initOpen`
group at its own return. Two launch points match all **1,455,202**
node rows and **38** audited state tables against the corresponding
ordered check. The earlier of those two publishes during the
Blot2 compiler's `emitExport` overlap. The cold speedup remains open.

## Find a launch that preserves the ordered state

The [previous experiment](../ready-groups/README.md) found a serially
exact launch of `initOpen` at the start of `run`. Its publication
arrived about 42 ms late with shared appends. Earlier launches delivered
the output on time but differed in the effect state.

Thirteen launches for the standalone `initOpen` worker cover calls
inside `lower` and `compile`, plus several calls before `run`.
Four pass the complete state comparison. The earliest passing launch
is call node 663100, which calls `emitExport` inside `compile`.
Its packet arrives **0.9 ms before demand** in the trial.
The next earlier tested launch, at `buildWithAnalysis`, is 4.5 ms
early and has a state difference. Eleven additional launch trials
for the standalone `complete` worker still encounter state or
relocation differences. [InitOpen launch trials](launches-trial.json.gz) ·
[Complete launch trials](complete-launches-trial.json.gz)

Nine alternating cold rounds compare standalone `initOpen` on
the exact 663100 launch to the ordinary compiler using the same
executable. Both variants match checked IR, Wasm64 and warnings
at 1, 4 and 8 jobs. The copied packet adds **29.4 ms** cold
and **21.2 ms** to pure type checking at the paired medians.
The shared packet arrives a median of 0.8 ms early and adds
**64.4 ms** cold and **16.2 ms** to pure type checking in that series.
The wall samples vary with lifetime analysis and host load.
[Exact earlier launch cold runs](exact-cold.json.gz)

## Measure the time the coordinator spends

A separate seven-round comparison instruments the same launch and
demand in ordinary checking and in both standalone install modes.
These times describe the coordinator thread. The demand-to-return
interval includes checking the call in the serial probe and includes
relocation and installation in the parallel probe.

| Mode | Launch to demand | System time in that interval | Minor faults in that interval | Demand to return |
|---|---:|---:|---:|---:|
| Ordered call | 35.2 ms | 1.0 ms | 398 | 18.7 ms |
| Worker with copied packet | 52.9 ms | 16.0 ms | 8,051 | 20.1 ms |
| Worker with shared appends | 53.0 ms | 11.7 ms | 8,084 | 17.7 ms |

The shared install costs about the same as the call it displaces.
Before reaching it, the coordinator spends about 18 ms longer in the
measured interval and takes about 7,700 extra minor faults. Shortening
the worker's packet preparation alone has limited room at this
particular boundary. [Coordinator timing and cold runs](exact-span.json.gz)

## Capture the group at its return in the larger worker

The new worker starts `run` and stops as soon as the selected body
returns with a checked result. It immediately publishes a durable
packet with the allocation tape through that body. The parent imports
the packet at the actual ordered call. The worker stops before the
rest of `run` can mutate the rows backing the packet.

Initially the exit-work buffer grows for open ancestors and triggers
the complete-call guard. The checkpoint keeps the coordinator's active
exit buffer. Both sides then close their recorded ancestor allocation
ranges at the selected body's entry. The completed body and its
descendants keep their own ranges. Matching the partial ancestors
allows separately allocated syntax chains to keep their ordered IDs.
For counters such as expansion nodes, the installer imports just the
increase within the selected group and charges the preceding expansion
once.

| Worker launches `run` at | Selected group | Audited nodes | Audited checker tables | Remaining differences |
|---|---|---:|---:|---|
| 9721 | `initOpen` | 1,455,202 exact | 36 exact | Effects and effect lists |
| 663100 | `initOpen` | 1,455,202 exact | 38 exact | 0 |
| 10311 | `initOpen` | 1,455,202 exact | 38 exact | 0 |

The earlier exact checkpoint arrives 2.2 ms after demand in the
trial and the later one 46.5 ms after demand. Both trial builds
preserve the pinned Wasm64 and warning bytes.
The `complete` checkpoint matches 100 duplicate metadata rows by
their relocated node identity and all metadata fields. It then
has 272 extra projected nodes. The first divergent allocation
is a type argument in `equalStorageType` from before the
`initOpen` checkpoint. This places part of the mismatch in the
earlier group already checked by the coordinator.
[First divergent allocation](complete-diff.json.gz)
[Exit-work guard](guard.json.gz) · [Active ancestors](worker-active.json.gz) ·
[Prefix and expansion trials](worker-prefix.json.gz) ·
[Final checkpoint trials](worker-ordered.json.gz)

## Output checks and cold timing

Actual checkpoint installation at 663100 replaces 730 body
entries and preserves checked IR, warnings and Wasm64 at 1, 4
and 8 jobs. The independent ordered run records 341 additions
to the specialization table, and the checkpoint's corresponding
table matches byte for byte. [Displaced call audit](displaced.json.gz) Output checks run
independently of the reference that executes the body again.
[One job](proof-1-ir.json.gz) · [Four jobs](proof-4-ir.json.gz) ·
[Eight jobs](proof-8-ir.json.gz)

The physical page audit finds 6.40 MB of complete append pages in
nodes and 1.89 MB in syntax nodes where the worker and ordered IDs
each advance contiguously. None have the same page alignment after
relocation. Mapping unshifted worker pages into the ordered address
space would first need a table layout that can place those runs
independently. [Page layout audit](page-audit.json.gz)

Seven paired cold rounds compare the checkpoint, the standalone
worker and ordinary compilation under concurrent host load.
Every run matches the expected output and warnings. The checkpoint
packet arrives a median of 4.5 ms late, compared with a 0.5 ms lead
for the standalone shared packet. The checkpoint takes **37.9 ms**
more pure type checking and **89.5 ms** more cold wall time at the
paired medians against ordinary. The separate coordinator probes
attribute the stable part of the extra work to the prefix before
the join. [Paired checkpoint timings](worker-cold.json.gz)

The exact checkpoint gives the next smaller increment a concrete
target. Publishing the durable rows of a completed group while
retaining its ancestors makes subsequent groups reachable in the
same traversal. Completing the larger `complete` group still
requires resolving its different node allocation history.
A larger change can separate immutable checker input from worker
and coordinator row storage. That would remove part of the measured
18 ms prefix penalty and let the installer attach independently
placed ranges. The performance benefit needs a new matched run
on Blot2 after that layout exists.

## Carry earlier canonical identities forward

The next experiment saves the canonical row IDs only after the
first `initOpen` checkpoint passes its full state comparison.
A second run from the same launch uses those IDs as the prefix
of the `complete` checkpoint's map. The verifier still compares
every projected node and checker table against the ordered compiler.

Carrying the finished group removes the surplus node allocations.
All **1,546,751** checked node rows match. A first replay matches
37 checker tables and reports differing flow timestamps in
`variables`, binding work indices, and a flow-clock offset of
544. Those cursors must use the same canonical history as the
published nodes. [Earlier checkpoint map audit](carry-first.json.gz) ·
[Second checkpoint replay](carry-next.json.gz)


Including flow timestamps, variable identities, and binding work
indices makes the second replay exact. It matches all **39** audited
tables and the entire checked node array. The independent ordered
call records **1,313** body entries and **710** new specializations.
The second packet is still about 49 ms late in the diagnostic.
Each group runs in a separate process for this test. A live worker
still needs to carry the accepted map forward while publishing both
groups in one compile.
[First checkpoint with cursors](carry-flow-first.json.gz) ·
[Exact second checkpoint replay](carry-flow-next.json.gz)

Actual installation of the replayed `complete` result matches
checked IR, warnings and direct Wasm64 at 1, 4, and 8 jobs.
[One job](complete-1-ir.json.gz) · [Four jobs](complete-4-ir.json.gz) ·
[Eight jobs](complete-8-ir.json.gz)

## Reproduction

Use the frozen inputs and generate the optimized shared append C
from the [ready group experiment](../ready-groups/README.md#reproduction).
Generate successive scratch C files with [build.py](build.py),
[active.py](active.py), [prefix.py](prefix.py), [span.py](span.py)
and [ordered.py](ordered.py). For the page-layout probe, also apply
[attach.py](attach.py). Build with Clang 23.1.5 and
`-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.

Generate [the previous installation trial runner](../ready-groups/README.md#reproduction)
and apply [probe.py](probe.py) to it. Use the decompressed
[worker windows](worker-windows.json.gz) and
`--root 1038700 --declarations --scopes --rewrites --details --shared wide`.
Omit `--root` when using the [standalone initOpen windows](launches.json.gz)
or [standalone complete windows](complete-launches.json.gz).
Those original sweeps used `--dependencies group`.

Generate the timing runner from [time-install.py](../ready-groups/time-install.py)
with [time-span.py](time-span.py) and [time-worker.py](time-worker.py).
Use the [standalone initOpen windows](launches.json.gz), the
[measurement helpers](../native-live-ownership/measure.py),
and `--group initOpen --launch 663100 --brief --shared`.
Use `--checkpoint-root 1038700` for the worker checkpoint arm.
All measurements use CPUs 0–7 and the original direct Wasm64 flags.

Use `--attach audit` on the installation trial to reproduce the
page alignment measurements. The cold checkpoint comparison uses
`--attach on`. The audited layouts leave the copy path in effect.

For the carried-map test, apply [diagnose.py](diagnose.py) and
[carry.py](carry.py) after `ordered.py`. Run the probe at
`663100:1038202:1028193` with `--save-map` and a new scratch file.
Use `--load-map` with that file at `663100:1038347:1037136`.
Both runs start `--root 1038700` and use the same frozen input.

Apply [carry-flow.py](carry-flow.py) after `carry.py` to reproduce
the exact second checkpoint. Generate a fresh map with the resulting
compiler before loading it. For actual second checkpoint publication,
add `--install --jobs 1`, `--jobs 4`, or `--jobs 8` in the
corresponding run, optionally with `--ir`.
