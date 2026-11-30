# Share one parse across the Blot2 checker handoff

The worker and coordinator now use a single parse with private copies
of mutable arenas at the fork. Four copied arenas hold 70.71 MB,
including 66.54 MB of nodes and a 4.16 MB derived node-extra index.
The worker moves its copies to the inherited virtual addresses.
This preserves the compiler's existing array references and region
metadata. Text, tokens and other untouched input remain shared by the
ordinary fork mapping. [Region inventory](inventory.txt).

All timed compiles here use the frozen Blot2 entry and standard library,
the direct Wasm64 backend, \`-O0 --jobs 8\`, no compiler cache, and CPUs
0–7. Each series compares modes within the same rotating round
using the same Clang 23.1.5 \`-O2\` compiler executable.

## Give each checker private mutable arenas

A reference with phase timings puts the plain after-parse fork at
**+24.13 ms in pure checking** and **+47.14 ms in cold wall time**.
Moving the fork before parsing gives a 3.93 ms pure-checking reduction
and adds 9.04 ms through parsing and checking together. This is a
separate seven-round series.
[Reference phases](reference-phase.json.gz), [selected trace](reference-phase.log.gz).

| After-parse mode | Coordinator minor faults from launch to demand | Copy before fork | Paired pure checking | Paired cold wall |
|---|---:|---:|---:|---:|
| Ordinary | | | 0 ms | 0 ms |
| Serial span probe | 3,584 | | −0.15 ms | +11.90 ms |
| Plain fork | 8,861 | | +24.40 ms | +51.79 ms |
| Private node arena | 6,260 | 5.49 ms | +7.18 ms | +25.51 ms |
| Private mutable arenas | 5,949 | 6.26 ms | +9.58 ms | +12.29 ms |

The private layouts both pass the 39-table comparison and reproduce
all 1,341,126 checked node rows. Actual installation replaces 909
serial body checks and preserves checked IR, Wasm64 and warnings at
one, four and eight jobs. Specialization rows remain in serial order.
[Private arena timings and proof](private.json.gz), [selected trace](private.log.gz).

## Share more of the checker prefix

Two additional fork locations share declaration registration or share
all setup through global initializers. Both continue independently to
the same ordered call. Instrumenting from the start of checking to
the launch distinguishes work before the handoff from the existing
launch-to-demand span.

| Fork mode | Coordinator to launch | Coordinator from launch to demand | Paired pure checking |
|---|---:|---:|---:|
| Serial span probe | 41.59 ms | 81.66 ms | +1.76 ms |
| After parse, private arenas | 56.25 ms | 89.35 ms | +13.37 ms |
| After declarations | 60.53 ms | 93.61 ms | +25.76 ms |
| After declarations, private arenas | 56.51 ms | 92.14 ms | +12.60 ms |
| After globals | 46.56 ms | 99.48 ms | +14.72 ms |
| After globals, private arenas | 54.81 ms | 91.31 ms | +15.08 ms |

The parser pool shutdown takes 1.5–1.6 ms. A fork after globals shares
more setup, but its coordinator now incurs additional faults until
demand. Moving private copies before that fork restores part of that
span and costs 10.58 ms upfront. All timed Wasm64 and warning hashes
agree. The after-parse private result's paired cold median changes from
+12.29 ms in the preceding series to −10.12 ms under changing host load.
Its pure-checking time increases in both series.
[Staged fork timings](staged.json.gz), [selected trace](staged.log.gz).

## Copy inside the worker

The worker copies from its own fork snapshot while the coordinator
starts checking. After copying each arena, or each 2 MiB segment, it
replaces its inherited mapping with the copy. The coordinator keeps
ordinary copy-on-write semantics for pages it reaches before the
worker drops them.

| Fork and copy mode | Worker copy | Packet lead at demand | Paired pure checking | Paired cold wall |
|---|---:|---:|---:|---:|
| After parse, copy before fork | | 12.14 ms | +7.02 ms | +33.22 ms |
| After parse, worker copies arenas | 8.24 ms | 20.85 ms | +20.29 ms | +62.59 ms |
| After parse, worker copies in 2 MiB segments | 8.10 ms | 21.11 ms | +11.64 ms | +88.70 ms |
| After globals, worker copies arenas | 13.36 ms | 10.42 ms | −3.30 ms | +16.63 ms |

The after-globals mode is the first shared-parse variant in this
series to reduce pure checking. The cold time remains higher at the
paired median. All three worker-copy modes verify the 39 tables and
all checked node rows and preserve checked IR, Wasm64 and warnings at
one, four and eight jobs.
[Worker copy timings and proof](async.json.gz), [selected trace](async.log.gz).

## Measure the pages used by the coordinator

A separate serial probe compares the selected arena pages with their
beginning-of-phase bytes at launch and at demand. The probe counts
pages with changed contents. A store that restores the original
bytes can leave a page unchanged by this test. The probe preserves
the ordinary Wasm64 hash and is excluded from all timings.

| Starting point | Full arena extent | Pages with changed contents at launch | Pages with changed contents at demand |
|---|---:|---:|---:|
| After parse | 70.71 MB | 31.28 MB | 43.21 MB |
| After globals | 87.23 MB | 3.72 MB | 25.07 MB |

Merging ranges separated by at most eight pages gives an after-globals
copy plan of 27.77 MB across 94 ranges. The plan is a performance hint
derived from frozen Blot2. The normal fork remains responsible for pages
outside its ranges.
[After-parse data](profile-check.json.gz), [after-globals data](profile-globals.json.gz).

## Copy only the selected ranges

| After-globals copy | Bytes | Copy time | Coordinator minor faults from launch to demand | Paired pure checking | Paired cold wall |
|---|---:|---:|---:|---:|---:|
| Full, in the worker | 87.23 MB | 11.66 ms | 9,770 | +10.11 ms | +42.02 ms |
| Selective, before fork | 27.77 MB | 8.78 ms | 8,812 | +15.38 ms | +12.99 ms |
| Selective, in the worker | 27.77 MB | 10.40 ms | 12,821 | +13.18 ms | +9.03 ms |

The selective worker moves 94 ranges instead of nine whole arenas.
Preparing and replacing the smaller mappings still takes 10.40 ms.
The coordinator incurs about 3,000 more minor faults in the
launch-to-demand span than with the whole-arena worker. Both selective
modes match all compared state tables and node rows and produce
identical checked IR, Wasm64, and warnings at one, four and eight jobs.
[Selective copy timings and proof](selective.json.gz), [selected trace](selective.log.gz).

## Time the ordered call and its continuation

The serial probe checks the ordered callee through the existing check
function and resumes at the same boundary. It measures through the
return of that call. The installed probe measures through result
acceptance, relocation, installation, and worker cleanup. A second
timer measures the checker suffix before lifetime analysis begins.

| Mode | Prefix to launch | Launch to demand | Ordered call or install | Remaining checking |
|---|---:|---:|---:|---:|
| Serial span probe | 36.75 ms | 77.13 ms | 35.38 ms | 97.43 ms |
| After globals, whole-arena worker | 42.75 ms | 91.73 ms | 18.89 ms | 101.85 ms |
| After globals, selective worker | 44.92 ms | 102.61 ms | 20.24 ms | 103.67 ms |

Comparing with the instrumented serial call within each round, the
whole-arena worker saves **16.14 ms at the join**. Before the join the
paired median increases are **6.99 ms in the prefix** and **14.59 ms
from launch to demand**. The suffix increases by 3.04 ms. The whole-arena
cold compile is 15.88 ms slower at the paired median against the ordinary
control. The timed outputs and warnings agree in all seven rounds.
[Join and continuation timings](join-span.json.gz), [selected trace](join-span.log.gz).

Improving the join alone has a measured ceiling of about 19 ms on
this closure. The current installer still has to relocate canonical
IDs and update ordered tables within that time. The memory-placement
variants leave the coordinator paying more before the join than the
parallel check saves there. A checker with immutable input rows and
private updates and appends would need to remove that coordinator
cost and preserve ordered installation. It also opens a larger
opportunity on the 3,030-body closure, where the
[previous run](../cycle-dependency/README.md) spent about 87 ms in the
ordered serial check and produced a much larger packet. The reachable
savings on that closure still need an installation and a cold benchmark.

## Reproduction

Use the frozen Blot2 entry and standard library from the
[native state installation](../native-state-installation/README.md#reproduction).
Generate the previous [parser scheduling C](../coordinator-page-cost/README.md#reproduction).
Apply [private-prefix.py](private-prefix.py), [staged-fork.py](staged-fork.py),
and [worker-copy.py](worker-copy.py) in order to separate scratch outputs.
Apply [measure-private.py](measure-private.py) to the
[preceding harness](../coordinator-page-cost/measure.py) to generate the runner.
Compile each timed C candidate with Clang 23.1.5
`-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.
Run the runner with the compiler, frozen entry, frozen stdlib,
[measurement utilities](../native-live-ownership/measure.py) and output JSON.
Use `taskset -c 0-7` and `--rounds 7 --phase-stats`.

- The previous parser scheduling C uses `--modes ordinary split-parse split-check signal --no-proof`.
- The private-prefix C uses `--modes ordinary serial-span split-check split-check-pnodes split-check-pmutable --proof-mode split-check-pnodes --proof-mode split-check-pmutable`.
- The staged-fork C uses `--modes ordinary serial-span split-check-pmutable split-decls split-decls-pmutable split-globals split-globals-pmutable --no-proof`.
- The worker-copy C uses `--modes ordinary serial-span split-check-pmutable split-check-pasync split-check-pchunk split-globals-pasync --proof-mode split-check-pasync --proof-mode split-check-pchunk --proof-mode split-globals-pasync`.
- Generate the profile C independently with [profile.py](profile.py) and compile it at `-O0`. On the same frozen input and direct Wasm64 flags, use `GOOSE_NATIVE_PRIVATE_PROFILE=check` or `globals` with `GOOSE_DELTA_CALLS=0 GOOSE_NATIVE_MEASURE_SPAN=9603:9854`. Capture stderr and run [profile-summary.py](profile-summary.py). Verify the emitted Wasm64 digest starts with `07cec808` in each profile.
- Apply [selective-copy.py](selective-copy.py) to the worker-copy C with the decompressed [after-globals profile](profile-globals.json.gz) and `--gap 8`. Use `--modes ordinary serial-span split-globals-pasync split-globals-pselect split-globals-pselectw --proof-mode split-globals-pselect --proof-mode split-globals-pselectw`.
- Apply [join-span.py](join-span.py) to the selective C. Use `--modes ordinary serial-span split-globals-pasync split-globals-pselectw --join-profile --no-proof`.
