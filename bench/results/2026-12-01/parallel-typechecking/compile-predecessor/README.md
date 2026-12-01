# Move Blot2's early compile check onto its own worker

The worker checks Blot2's `compile` subtree while the coordinator
checks its earlier sibling `check`. The coordinator installs at the
ordinary call and displaces **909 body checks and 47 specializations**
from its serial path. The guarded variant reduces the join from 37.2
to 11.4 ms at the per-arm medians. The launch prefix grows from 83.1
to 103.0 ms. The two intervals combined improve by 6.7 ms at the
paired median in the phase comparison, with the resampled interval
spanning both directions.

This experiment tests a single earlier installation with the latest
native checkpoint machinery. The [three later checkpoints](../relocation-directory/README.md)
use a separate configuration. The older [native installer](../../../2026-11-30/parallel-typechecking/native-state-installation/README.md)
also displaced these calls and incurred a cold regression.
The [new serial timeline](../relocation-directory/serial-timeline.json)
placed roughly 40 ms of `compile` checking before the first of
the three later joins.

## Install from a guarded snapshot

The worker launches at the resolved `check` call 9603 and publishes
its `compile` rows for ordered demand at call 9854. The coordinator
uses live ownership matches and maps only the accepted worker rows.
It resolves and checks ordered expansion charges before applying state.
No result is loaded from a previous invocation.

Independent table encoders use the existing shared appended ranges.
Publishing populated index tails and rebuilding derived indexes cuts
packet records from **20.47 MB to 13.07 MB**. The latter count
excludes about 5.4 MB of file-backed append data. The ordinary
checker semantics and checked output determine acceptance.

The guarded snapshot uses measured worker reads and coordinator
writes to select inherited ranges. The first map used four-page
fault tracking with one-page read records and missed page 3327
of the effect-list table. Keeping complete tracking granules
allowed installation. The eight-job map still missed one token
page at one job. The final plan combines all six input inventories
for checked IR and Wasm at 1, 4 and 8 jobs. Both earlier guard
rejections fell back to identical ordinary output.
[First rejected map](missing-granule.log.gz) ·
[One-job rejection](missing-token-page.log.gz) ·
[Inventory matrix](inventory-matrix.json) · [Final plan](mirror-union.txt).

## Time the early handoff

The nine-round phase screen rotates the ordinary arm and four worker
arms at eight jobs. It uses one Clang 23.1.5 `-O2` binary, frozen
sources, no compiler cache, and direct Wasm64 `-O0` on CPUs 0–7
of a Ryzen 7 7800X3D. A cold compile ends after Wasm emission.
The phase run uses an eight-job launch plan and diagnostic timers.
The full-output proof and cold runs use the union plan.

| Arm | Prefix | Check or join after demand | Packet encoding | Paired elapsed change through demand and return |
|---|---:|---:|---:|---:|
| Ordinary checking | 83.11 ms | 37.19 ms | | |
| Earlier installer | 108.75 ms | 13.39 ms | 17.42 ms | +3.14 ms |
| Shared appends and table lanes | 107.42 ms | 13.04 ms | 11.23 ms | +1.37 ms |
| Sparse published indexes | 109.55 ms | 11.43 ms | 11.23 ms | +4.50 ms |
| Sparse indexes and guarded snapshot | 103.03 ms | 11.35 ms | 12.11 ms | −6.66 ms |

The guarded packet arrives a median 21.8 ms before demand in
this series. At the paired median, the guarded candidate saves
26.21 ms after demand and adds 20.54 ms to the prefix. The
interval for the combined elapsed change is −24.44 to +4.58 ms.
The phase-screen wall times include concurrent activity on the
host. [Phase data](phase-screen.json) ·
[Paired summary](phase-screen-summary.json).

## Isolate the launch penalty

A separate seven-round control keeps an idle worker alive until
the ordered demand. It takes the same launch snapshot and runs
the same ordinary predecessor. It releases the worker and runs
the original `compile` check at demand. The guarding plan for
these runs is the union plan.

| Arm, paired against ordinary | Prefix wall change | Prefix system CPU change |
|---|---:|---:|
| Hold the inherited snapshot | +28.45 ms | +30.14 ms |
| Check with the inherited snapshot | +26.47 ms | +24.51 ms |
| Hold the guarded snapshot | +17.78 ms | +14.90 ms |
| Check with the guarded snapshot | +18.99 ms | +15.25 ms |

All seven held samples are slower through the prefix, including
with the worker idle. This implicates retaining the forked
snapshot and the coordinator's subsequent writes. The idle
worker lives through demand, while the active worker often
exits earlier. The control does not apportion the cost of
retaining pages versus individual kernel operations.
[Control data](hold-phases.json) · [Paired summary](hold-summary.json).

## Measure cold compilation

The guarded installer wins 13 of the first 25 cold pairs. Its
paired median change is −8.01 ms, with a resampled interval
of −37.47 to +25.09 ms. The two per-arm wall medians are
1,560.37 ms ordinary and 1,561.31 ms guarded.
All 25 worker runs install the result and emit the exact Wasm
and warning hashes. [Cold data](cold.json) · [Cold summary](cold-summary.json).

A separate 25-round repeat wins 12 pairs, with a paired
median of +8.45 ms and an interval of −66.46 to +117.49 ms.
The host had higher and more variable load in the repeat.
All 25 installations reproduce the Wasm and warning hashes.
The two cold series do not establish a repeatable gain.
[Repeat data](cold-repeat.json) · [Repeat summary](cold-repeat-summary.json).

A separate smoke test reuses file-backed launch pages for
seven scratch ranges totaling 75.34 MB. Another tests five
ranges of durable node, type, and symbol data totaling
55.28 MB. Both install with exact outputs. Their measured
prefixes are 106.45 ms and 111.99 ms. These are individual
runs, so neither provides evidence of a repeatable gain.
[Scratch backing](backed-scratch-smoke.json) ·
[Durable backing](backed-durable-smoke.json).

## Verify correctness

All 18 matched output runs reproduce checked IR, Wasm, and the
four warnings at 1, 4 and 8 jobs. The guarded arm installs the
worker's result at all six of its proof points. The separate
ordered trial checks all 1,341,126 node rows and 39 state tables,
including ordered specializations. Each matches. The expansion
guard accepts 5,758 charged nodes at the ordered return during
the normal run. A separate limit of 5,757 rejects the worker
packet and reaches the ordinary diagnostic with the same status.
[Output proof](proof-union.json) · [Ordered audit](index-smoke.log.gz) ·
[Budget rejection](expansion-reject.json).

With experimental flags disabled, the encoder binary matches
all 10,061 usual output and diagnostic comparisons with the
prior executable. [Ordinary equivalence](ordinary-equivalence.json).

## Next experiment

The sparse packet and guarded plan are the best measured local
changes for this early call. They take the join down to roughly
11 ms and preserve the ordinary sequence. The idle control
places roughly 18 ms of prefix cost in the remaining guarded
launch, so smaller packet refinements have limited reach.

A larger experiment is to check the same early subtree in a
thread with private writable compiler regions and shared immutable
declarations. The native runtime already has thread-local region
tables. The earlier [exclusive checker lease](../../../2026-11-30/parallel-typechecking/persistent-checker/README.md)
checks on a thread but lends that thread the coordinator's entire
state. Start by rebasing a private copy of the active checker
headers and regions and comparing a worker packet to this
39-table audit. Concurrent execution needs a contract for any
mutable table that both threads can reach, and ordered publication
still needs to assign canonical IDs and validate the expansion ledger.
The remaining prefix penalty is the potential saving. Copying
worker tables and managing their ownership will cost some of it.

## Reproduce

Generate `lane.c` from the [prior experiment](../relocation-directory/README.md#reproduce).
Apply the three C transformations and use Clang 23.1.5 with
`-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.
Set `experiment` to this report directory and `tmp` to scratch.

```sh
python3 "$experiment/standalone.py" "$tmp/lane.c" "$tmp/standalone.c"
python3 "$experiment/indexes.py" "$tmp/standalone.c" "$tmp/indexes.c"
python3 "$experiment/hold.py" "$tmp/indexes.c" "$tmp/hold.c"
for source in standalone indexes hold; do
    clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/$source.c" -lm -ldl -pthread \
        -o "$tmp/goosew-$source"
done
```

C SHA-256 prefixes are `2576dfd6717a`, `28a99daaf916`,
and `1c4be08e8854`. Executable prefixes are `cd3afe94ecde`,
`718f048c97e7`, and `f8ac0278e579`.

Run `measure.py COMPILER REFERENCE REPORT` pinned to CPUs 0–7.
Use the prior report's `lane-cold.json` as `REFERENCE` to keep
its frozen paths, flags, and output hashes.

- The phase screen uses `goosew-indexes` with `--profile --rounds 9
  --variants ordinary unpatched shards indexes mirror-indexes
  --plan mirror-all.txt`.
- Generate the final plan with `replica-plan.py inventory-matrix.log.gz
  mirror-union.txt --additional-trace smoke.log.gz`. The first
  file is the `inventory` arm at `--proof --rounds 0` on
  `goosew-indexes`. The first eight-job smoke uses `goosew-standalone`
  with `--variants ordinary unpatched direct wide shards inventory trial
  --profile --rounds 1`.
- Use `--variants ordinary indexes mirror-indexes --proof --rounds 0
  --plan mirror-union.txt` for the output checks. Use `--variants
  trial-mirror --plan mirror-all.txt` for the ordered comparison.
- Run `guard.py COMPILER REFERENCE REPORT` using `goosew-indexes`
  for the expansion budget check.
- The cold series uses `goosew-indexes` with `--variants ordinary
  mirror-indexes --plan mirror-union.txt --rounds 25`.
- The idle control uses `goosew-hold` with `--variants ordinary
  hold hold-mirror indexes mirror-indexes --plan mirror-union.txt
  --profile --rounds 7`.
- For the file-backed probes add `--variants mirror-backed --profile
  --plan mirror-union.txt --arena-plan arena-scratch.txt` or use
  `arena-durable.txt`. The two arena plans filter the same inventory
  to table IDs 31, 34, 37, 49, 55, 57, 59 or to 4, 5, 10.
- Run `analyze.py REPORT SUMMARY` on each timed report.

The options activate the implementation only for the measured
early call pair on the frozen workload.
