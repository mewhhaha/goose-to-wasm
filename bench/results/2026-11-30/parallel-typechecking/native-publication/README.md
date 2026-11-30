# Native publication of the overlapping Blot2 check

The coordinator adopts the 242 body entries and 195 specializations
from the overlapping `collectBatch` check without writing snapshots or
running a planner. The same ordered installer runs at one and eight
compiler jobs. This Linux scratch build still targets one frozen pair
of Blot2 sibling calls.

## Recording and installing the result

The worker protects the live prefixes of the checked tables at fork.
A first write saves the old page and makes it writable. At the end of
checking, the worker emits old and new rows for actual changes plus
the appended rows into shared memory. There are 3,576 changed rows
and 4,820,417 bytes per publication. A byte on a pipe lets the
coordinator start relocation while the worker exits.

At the normal call to `collectBatch`, the coordinator checks the old
values, applies relocated fields and appends rows after the predecessor's
normal changes. It merges three duplicate types, reuses 437 effects from
`ParallelJob.deinit`, rebuilds the lookup indexes and recovers an edge
for the reused dependency. It then skips its own `collectBatch` check.

Checked IR, direct Wasm64 and all four warnings match the ordinary path
with one and eight compiler jobs. The [state comparison](state-check.json)
compares the native result with a separate ordinary check. It found
85 of 95 tables identical. The other ten contain caches or inactive
scratch rows. Active prefixes and all non-scratch scalars matched. The
images are emitted only with explicit verification enabled. See the
[earlier proof](../ordered-publication/README.md) for the relocation rules.

## Timing

The tests use frozen Blot2, eight jobs and direct Wasm64 at `-O0`.
They use fresh processes, no compiler cache and CPUs 0–7. Each pair
compares the same Clang 23.1.5 `-O2` compiler with native publication
off and on. The reference for
[the previous snapshot experiment](../ordered-publication/README.md#cost)
is a separate build.

The [first native version](baseline-publication.json) added a median
39.9 ms wall time over 15 pairs, down from 1.40 s in the earlier
snapshot experiment. At the ordered call the coordinator still waited
11.60 ms for the worker and spent another 2.70 ms relocating rows and
0.82 ms rebuilding indexes.

A six-round [protection sweep](sweep.json) found that making four pages
writable at once reduced the number of faults from 531 to 307, but
increased packing time from 2.89 to 3.72 ms. There was essentially no
change in wait at demand. Granules of 16 and 64 pages required even more
packing and increased the wait. Signaling at packet completion instead
of waiting for process exit reduced the coordinator wait by about 2 ms
at a granule of one page. All configurations produced the same file
and warnings.

The [15-pair follow-up](tuned.json) used one-page tracking and signaled
as soon as the packet was complete.

| Metric | Ordinary median | Publication median | Median paired change |
|---|---:|---:|---:|
| Cold wall | 1,450.3 ms | 1,483.5 ms | +28.5 ms |
| Type checking excluding lifetime | 244.2 ms | 262.3 ms | +18.2 ms |
| Lifetime analysis | 1,086.3 ms | 1,096.2 ms | +4.9 ms |

Cold compilation was faster in one pair out of 15. At demand the
coordinator waited 9.94 ms at the median. Relocation and indexing took
2.89 and 0.83 ms. The worker spent 18.24 ms checking and 2.82 ms
packing. Sending the packet early shortened the join, and the
regression remained. [Raw log](tuned.log.gz).

A [nine-pair control](jobs1.json) with one driver job still added
26.4 ms wall time and 11.3 ms checking time at the median. The probe
launches its own worker in both job settings. Launch-to-protection time
fell from 2.98 to 1.34 ms, and the wait at demand was still about
10 ms. [Raw log](jobs1.log.gz).

## Where to look next

A focused next test is the larger `check` and `compile` sibling pair
from the [lookahead trace](../persistent-checker/README.md).
It had about 48 ms of measured overlap and 95 additional body entries
when started early. Resolving those extra dependencies requires more
work than the single-callee exchange here, and buys a much larger
window for amortizing the handoff. Even eliminating the 9.94 ms wait in
this experiment would leave roughly 8 ms of the measured checking
regression if the other costs stayed fixed.

For a wider path, persistent workers can put new rows in private arenas
and record pre-existing row changes directly. The coordinator can still
assign final IDs in demand order. This requires adapting checker reads
and writes to the private tables and publishing completed callee results
across workers. It could eliminate process startup, dirty-page scans,
and duplicate dependency checking across multiple sibling closures.
The measured relocation cost on this pair gives a starting point for
the join budget.

The [first dependency trace](larger-sibling.json) for that larger pair
reaches stdlib `hash(u32) -> u64` about 5 ms before the producer
publishes it. The existing receiver rejects the packet because its
local signature has a different type ID (23,551 vs. 23,703).
The producer's packet has the same declaration and primitive
parameter type, an explicit primitive result and zero effects.
A signature comparison based on ordered function identity and
parameter and result descriptors can handle this case. The existing
receiver also assumes `void` and needs to accept the explicit result.
The replay falls back to normal checking, with unchanged Wasm, IR
and warnings at both job settings. [Raw log](larger-sibling.log.gz).

## Reproduction

Produce `lookahead-compiler.c` and `layout.h` as described in the
[callee-exchange experiment](../callee-exchange/README.md). Copy
[native.py](native.py), [sparse.c](sparse.c), [merge.c](merge.c) and
[the optional verification capture hook](../ordered-publication/capture.c)
into the scratch directory. Run `python3 native.py path/to/selfhost`
using the `selfhost` declarations of the same compiler source at
`17d404e`. Build with
`clang-23 -std=gnu11 -O2 native-compiler.c -lm -ldl -pthread -o goosew`.

Run [verify-native.py](verify-native.py) under `taskset -c 0-7`,
passing `--compiler`, `--entry`, `--stdlib` and `--out` on the
[frozen sources](../README.md). Use `--sweep --pairs 6` for the
granule and worker exit comparisons. Add
`--jobs 1 --pairs 9 --skip-output-checks` to reproduce the one-job
series. To build the initial version, apply
[native-to-initial.patch](native-to-initial.patch) with `patch -p1` in
the scratch directory before generating C. It does not need the
observation hook. The logs for the
[initial](baseline-publication.log.gz) and [sweep](sweep.log.gz)
runs contain compiler warnings and handoff timings. For the state
comparison, use the ordinary reference capture from the
[ordered publication verification](../ordered-publication/README.md#reproduction).
Create `verified/adopt`, pass it as `--capture` to this benchmark, and
run the earlier `verify-state.py` against `verified` with the same
`layout.h`. The benchmark excludes the capture round from its medians.

The host was a Ryzen 7 7800X3D running Linux 7.3.5-2-cachyos with
transparent huge pages set to `always`. The generated
`lookahead-compiler.c` and `layout.h` had SHA-256 digests
`acde7b5160f364c74ac2d881541424402eb28b689011c05f85543263cd3a9591`
and `38eef44f89f3a4d83725a14c50ef15d588d0f5972f0156a9a9462700daaca574`.

For the larger dependency trace, run the earlier
[exchange harness](../callee-exchange/measure-exchange.py) on its own
compiler with `--pair 9603:9854:660668 --dependency 6101 --runs 0`.
The archived JSON keeps the first 16 body tokens and the counts of
additional visits. The full sequences are in the raw log.
