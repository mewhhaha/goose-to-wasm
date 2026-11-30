# Live allocation matching on Blot2

The lookahead worker and ordered checker now record allocation intervals in
native memory. The join derives declaration, specialization and synthetic
operator identities from the two live checker states. It matches unique
identities and pairs their exclusive allocation ranges in 22 ID domains.
The compiler builds the maps directly from live state.

The earlier launch before `check` matches 236 allocation events and 26,938
row aliases. The later launch after `check` matches 68 events and 11,274
aliases. The test compares the event counts and per-domain alias counts and
fingerprints against the [independent snapshot planner](../early-installation/README.md#native-merge-measurements).
The combined mode also encodes the worker's changed rows and appends into a
shared packet and waits for it at the ordered call.

The join still invokes the ordered checker to produce the result. The
experiment measures the handoff, with installation still on the
[separate snapshot path](../early-installation/README.md). The combined packet runs reproduced the ordinary Wasm64 bytes and four
warnings at one, four and eight driver jobs for both launch windows. The
IR dump matched at the same job counts with live ownership enabled. The
packet encoder rejects an unexpected table append under `--dump-ir`, so
the IR runs use live ownership alone.

## Cold compilation

Five alternating rounds at eight jobs use one Clang 23.1.5 `-O2` executable
and the same frozen Blot2 entry, standard library and direct Wasm64 flags.
There is no compiler cache. All runs are pinned to CPUs 0–7. Wall time
includes the serial check held in place for verification. The unchanged
ordinary compiler invocation is repeated in each block.

| Window and mode | Median cold wall | Paired change vs ordinary | Packet ready relative to demand |
|---|---:|---:|---:|
| Early ordinary | 1,394.7 ms | | |
| Early fork shadow | 1,408.3 ms | +7.2 ms | |
| Early live allocation map | 1,433.0 ms | +47.4 ms | |
| Early map and packet | 1,414.6 ms | +25.8 ms | 22.6 ms early |
| Early text trace | 1,476.3 ms | +93.1 ms | |
| Late ordinary | 1,381.4 ms | | |
| Late map and packet | 1,453.3 ms | +82.5 ms | 51.9 ms late |

The early packet is 20.44 MB and takes a median 14.9 ms to encode. The
ordered checker takes 0.65 ms to form its keys, 0.94 ms to match both
branches, and 0.84 ms to construct the alias map. These are measured
stage times. The full wall results have enough spread to change the
ranking of the fork and ownership controls.

The repeated early serial check takes 35.4 ms in the combined run.
Subtracting the repeated check separately in every pair leaves an
estimated **9.6 ms** for the remaining installer to break even. That
estimate holds the rest of the measured run fixed. The late launch still
trails ordinary checking by an estimated 42.1 ms after the same subtraction.

The incremental step is to install the early packet with the live aliases
and time that path directly. The [prepared node merge](../early-installation/README.md#native-merge-measurements)
already takes 5.7 ms, leaving a few milliseconds for the remaining
tables at this estimate. A longer-term design would give each worker
private append storage and journal its prefix writes as it checks. That
requires changing how the checker allocates rows and mediates shared
calls. It could remove the dirty-page sweep and lower the cost per
handoff enough to publish multiple larger bodies.

[Timings and fingerprints](live-native.json) and [selected raw timings](live-native.log.gz).

## Dirty-page granularity

A separate four-round sweep compared page groups of 4, 16, and 64.
Every setting produced the same Wasm, warnings and aliases. Larger groups
handled fewer page faults and captured more unchanged pages. The four-page
setting had the smallest paired wall penalty.

| Pages per fault | Faults | Pages captured | Packet encoding | Paired wall change | Paired change minus repeated check |
|---:|---:|---:|---:|---:|---:|
| 4 | 1,562 | 6,185 | 15.2 ms | +27.8 ms | −7.9 ms |
| 16 | 526 | 8,041 | 16.2 ms | +49.5 ms | +12.0 ms |
| 64 | 218 | 12,425 | 20.4 ms | +39.4 ms | +3.5 ms |

[Separate sweep](granules.json).

## Reproduction

Build the earlier ownership-instrumented `lookahead-compiler.c` and
`layout.h` using the [earlier installation sources](../early-installation/README.md#reproduction).
Run [build.py](build.py) with those paths and a generated output path.
Apply [combined-packet.patch](combined-packet.patch) to the owned
publication [packet-only.py](../owned-publication/packet-only.py) in scratch.
Run the patched script with the generated output as `--larger-c` and the
[compact publication](../owned-publication/README.md#reproduction) scratch
directory as `--publication`. Use the specified `--output` as the C input
to `clang-23 -std=gnu11 -O2`, linking `-lm -ldl -pthread`.

Run [measure.py](measure.py) pinned to CPUs 0–7 with the compiled binary,
frozen Blot2 entry, frozen standard library, directory containing the two
`.events` files, and the output JSON path. Use `--packet --text` for the
five-mode alternating measurement. The `.events` files come from the
earlier independent cursor inputs. They are consulted only by the Python
test driver. The compiler reads the frozen sources and produces live
allocation maps on its own.

Run [granules.py](granules.py) with the same five arguments and CPU
affinity to reproduce the page-group sweep.
