# Measure the coordinator's page costs

The live installer still replaces 909 ordered body checks in Blot2's
`compile` closure. The coordinator spends much of that saving on private
writes after forking. The launch-to-demand span takes 77.7 ms in the serial
probe and 104.3 ms with the signal-tracked worker. Coordinator system time
rises from 4.2 to 25.8 ms in that span. The coordinator incurs 13,413 additional
minor faults before it reaches the join. The additional system time accounts
for about 22 ms of the 27 ms increase. Demand-span measurements exclude the
actual join. [Native installer](../native-state-installation/README.md).

## Kernel dirty tracking

The worker parks a child with the original pages, clears its own Linux
soft-dirty bits, and uses the kernel's dirty-page map to collect the
corresponding originals from that child. The result still contains
247,366 changed rows in a 20,473,134-byte packet. The trial matches 39
tables and the complete installed node table. Installation preserves
checked IR, Wasm64 and the four ordered warnings at one, four and eight jobs.

| Mode | Coordinator span | Coordinator minor faults | Worker check | Packet packing | Packet relative to demand | Paired cold wall vs ordinary |
|---|---:|---:|---:|---:|---:|---:|
| Ordinary | | | | | | 0 ms |
| Serial with span instrumentation | 77.71 ms | 3,584 | | | | −3.39 ms |
| Signal tracking | 104.35 ms | 16,997 | 58.19 ms | 16.35 ms | 24.42 ms early | +57.10 ms |
| Kernel dirty pages | 106.07 ms | 17,048 | 49.23 ms | 56.75 ms | 3.79 ms late | +23.89 ms |

Collecting the originals takes 32.13 ms of packing. The kernel marks
18,803 pages, and signal tracking saves 6,185 pages in this configuration.
Both paths find the same final changes. Moving the work out of the
checker speeds up the worker's body checks by 9 ms and delays the
packet by enough to miss demand. Host load changed during the runs and
the paired cold wall values have substantial spread.
[Seven rounds and output proof](soft-dirty.json.gz), [selected trace](soft-dirty.log.gz).

## Populate private pages in batches

The page plan compares the live prefix in independent captures at the
fork and before the ordered call. It finds 8,252 pages with changed
bytes. Pre-faulting the plan with `MADV_POPULATE_WRITE` tests whether
placing the private copy on one side of the fork lowers the
coordinator's cost. The selected subset covers 4,627 advised pages
of nodes. The wider runtime subset covers 8,853 advised pages in
the timed runs. The plan includes gaps of at most two pages and
omits tables with fewer than six changed pages.

| Mode | Population | Coordinator span | Coordinator system time | Coordinator minor faults | Packet relative to demand |
|---|---:|---:|---:|---:|---:|
| Serial with span instrumentation | | 78.47 ms | 5.77 ms | 3,329 | |
| Signal tracking | | 100.44 ms | 22.23 ms | 16,997 | 21.89 ms early |
| Worker populates nodes | 5.72 ms | 102.86 ms | 25.37 ms | 17,048 | 18.57 ms early |
| Worker populates wider plan | 10.86 ms | 105.68 ms | 24.20 ms | 16,792 | 13.62 ms early |
| Coordinator populates nodes | 5.95 ms | 103.22 ms | 26.59 ms | 17,049 | 26.52 ms early |
| Coordinator populates wider plan | 10.54 ms | 102.79 ms | 28.59 ms | 17,628 | 24.81 ms early |

All timed direct Wasm64 outputs and warnings match. The wider plan
also passes the 39-table and complete node comparisons, and matches
checked IR, Wasm64 and warnings at one, four and eight jobs on either
side of the fork. Pre-faulting fails to reduce the measured coordinator
span in both placements. The ordinary wall measurements varied from
1.44 to 1.73 s during this five-round series. Even the unchanged signal
control reported an apparent 39 ms paired speedup in this series, after
a 57 ms regression in the preceding series. The span and system-time
measurements give a more stable result here.
[Five rounds and output proof](populate.json.gz), [selected trace](populate.log.gz).

## Fork before the checking tables are built

The worker can also start before parsing or before checker construction.
It independently advances to the same ordered launch, then executes the
same closure and publishes its result. The coordinator and worker
share the packet and trace mappings from the earlier fork. Allocation
lengths and watched table shapes must agree when the coordinator accepts
the packet. The trial verifies the contents after relocation against the
ordinary checker.

| Mode | Coordinator span | Coordinator system time | Coordinator minor faults | Packet relative to demand | Paired cold wall vs ordinary |
|---|---:|---:|---:|---:|---:|
| Ordinary | | | | | 0 ms |
| Serial with span instrumentation | 76.16 ms | 6.35 ms | 3,585 | | +1.78 ms |
| Signal tracking with fork at launch | 100.75 ms | 23.69 ms | 16,997 | 23.30 ms early | +26.53 ms |
| Fork before parsing | 80.56 ms | 6.43 ms | 4,216 | 14.95 ms early | +16.25 ms |
| Fork before checking | 89.32 ms | 11.80 ms | 8,861 | 16.65 ms early | +30.67 ms |

Both earlier forks preserve the same 20.47 MB packet, all 39 compared
tables, and every row of the checked node table. Actual installation skips
the 909 serial body checks and retains identical checked IR, Wasm64, and
warnings at one, four and eight jobs. In the earlier-parser trial, the
redundant serial check took 34.56 ms. Its corresponding installation
performs about 11 ms of measured mapping, row, edge and index work before
continuing the compile. Forking before parsing recovers most of the
coordinator's post-fork system time and the packet still arrives early.
The full compile remains slower at the median. The earlier-parser variant
wins two of nine paired rounds with a median 16.25 ms increase.
[Cold rounds and output proof](split.json.gz), [selected trace](split.log.gz).

A separate two-arm comparison with phase statistics isolates the earlier
fork's benefit. Pure type checking took less time in all nine pairs,
with a **6.77 ms** median reduction. The coordinator's parse was
**13.73 ms** slower while the worker parsed the same sources. The median
paired increase across parsing and checking was **6.66 ms**. Lifetime
analysis took another **7.47 ms** in the paired median and varied
widely. Cold compilation was **17.55 ms** slower, with three wins in
nine rounds. Both arms emitted identical Wasm64 and warnings.
[Phase comparison](split-phase.json.gz), [selected trace](split-phase.log.gz).

## Limit contention during the duplicated parse

Changing the worker to one parser job shortens its derived
`Program.node_extra_direct` index at the same launch point. The shape
check rejects the packet and the serial fallback emits the identical
Wasm64 and warnings. With two parser jobs the measured layout agrees.
[Layout trace](parse-layout.txt).

The scheduling comparison leaves the logical job count alone. Pinning
the worker to four of the eight allowed cores cuts the additional parser
time from 15.18 ms to 5.41 ms in the paired medians. The worker reaches
its closure about 13 ms after the coordinator. The median packet lead
drops from 16.32 ms to 5.78 ms, and the pure-checking gain falls from
12.97 ms to 0.07 ms. Lowering the worker's priority leaves an additional
12.20 ms of parse time and reduces pure checking by 10.60 ms.
Both modes pass the table and full-node comparisons and preserve
checked IR, Wasm64, and warnings at one, four and eight jobs.
[Scheduling comparison](parse-scheduling.json.gz), [selected trace](parse-scheduling.log.gz).

In the repeat, the four-core result moves from an apparent **11.81 ms
cold improvement** to a **6.91 ms regression**. With a two-job worker
parser, the paired parse penalty is **3.84 ms** and the cold increase
is **6.84 ms**. Its packet arrives early in five of nine timed builds,
with a median lead of only 1.48 ms. The lower-priority mode's apparent
27.16 ms cold improvement came with a 6.28 ms increase through parsing
and checking. Wall times in that series varied by hundreds of milliseconds,
and the smaller phase improvements do not explain the cold result.
[Repeat and two-job proof](parse-final.json.gz), [selected trace](parse-final.log.gz).

The scheduling changes move work between parsing and the ordered
join. Sharing one parsed input would remove the duplicated parse
without reducing the worker's head start. The measured contention
cost is about 14 ms in the uncapped comparison. A shared input needs
a boundary that keeps parser rows immutable and gives each checker
private space for updates and appends. That is a larger change than
adjusting job counts. It could also support a bigger slice, where the
separate [ordered dependency experiment](../cycle-dependency/README.md)
found about 87 ms of serial work and an oversized publication packet.

## Reproduction

Use the frozen Blot2 source and standard library from the
[initial state installation run](../native-state-installation/README.md#reproduction).
Generate the C after [`widen.py`, `extend.py`, and `anchors.py`](../closure-sweep/README.md#reproduction)
and leave optional node anchors disabled. Apply [build.py](build.py) to its C
to add the span instrumentation and the kernel dirty-page mode. For the
population build, use [populate-build.py](populate-build.py) on that output
with the archived [page plan](page-plan.json). The plan can be regenerated with
[derive-page-plan.py](derive-page-plan.py), the [image reader](../ordered-publication/images.py),
and the early `fork` and `ordered-in` images and layout from the
[earlier capture](../early-installation/README.md#reproduction).
Apply [split-build.py](split-build.py) to the population C for the earlier
fork variants.

Compile each generated program with Clang 23.1.5 at
`-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread` on Linux. Run
[measure.py](measure.py) on CPUs 0–7 with the compiler, frozen entry, frozen
stdlib, [measurement helpers](../native-live-ownership/measure.py), and output
JSON. Timed runs use cold direct Wasm64 at `-O0 --jobs 8`. Use these options
for the separate comparisons.

- Kernel dirty tracking uses `--rounds 7`.
- Pre-faulting uses `--rounds 5 --modes ordinary serial-span signal worker-nodes worker-all parent-nodes parent-all --proof-mode worker-all --proof-mode parent-all`.
- Earlier forks use `--rounds 9 --modes ordinary serial-span signal split-parse split-check --proof-mode split-parse --proof-mode split-check`.
- The focused two-arm run uses `--rounds 9 --modes ordinary split-parse --phase-stats --no-proof`.
- Apply [parse-workers.py](parse-workers.py) to the earlier-fork C before linking for the scheduling tests. Run [check-parse-layout.sh](check-parse-layout.sh) with that compiler, the frozen entry, stdlib and a trace path to reproduce the one-job fallback and the two-job installation.
- The scheduling series uses `--rounds 7 --modes ordinary split-parse split-parse-c4 split-parse-n5 --phase-stats --proof-mode split-parse-c4 --proof-mode split-parse-n5`.
- The repeat uses `--rounds 9 --modes ordinary split-parse-c4 split-parse-j2 --phase-stats --proof-mode split-parse-j2`.
