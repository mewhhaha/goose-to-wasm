# Install Blot2 nodes from the live worker packet

The ordered join now reconstructs all 1,341,126 nodes directly from the
worker's compact packet and the predecessor's live state. The trial image
matches the serial check byte for byte at one, four, and eight driver
jobs for both launch windows. The serial check still supplies the actual
compiler output. Direct Wasm64 and all four warnings match the frozen
ordinary build in every run.

The early join changed 189,782 existing rows and placed 35,049 appends.
The worker records the three cases in which a field's declared name
cannot identify its ID domain. The `symbol` field can name a variant or
field node, `integer` can hold a qualified token span, and `aux` can
contain a type or node ID. The join validates conflicting writes field
by field. It resolves the one shared builtin symbol and its type by
builtin slot, then finds two more type aliases by comparing relocated
type rows. The late join uses its event-based maps as recorded.

## Timing

Five alternating eight-job rounds use the same Clang 23.1.5 `-O2`
executable, frozen Blot2 sources, direct Wasm64 at `-O0`, four-page
tracking, and CPUs 0–7. Table times are medians in milliseconds.

| Early window | Ordinary | Packet | Trial node installation |
|---|---:|---:|---:|
| Cold wall | 1,388.8 | 1,431.0 | 1,452.6 |
| Paired wall change | | +42.3 | +62.1 |
| Repeated serial check | | 35.5 | 35.0 |
| Alias refinement | | | 0.64 |
| Install prefix and appends | | | 2.99 |
| Validation copy and comparison | | | 15.56 + 4.55 |

The early packet arrived a median 22.1 ms before demand with trial
installation enabled. The late packet arrived 51.4 ms after demand.
[Matched runs](node-merge.json) and [selected trace](node-merge.log.gz).

A separate five-round early-window run records compiler phase timings.
The fork shadow evaluates the same worker closure and repeats the
authoritative serial check. The packet mode adds allocation tracing,
packet preparation, and the native join. `Pure check` subtracts
lifetime analysis from the compiler's reported checking interval.

| Early mode | Paired cold wall change | Paired pure-check change | Paired lifetime change |
|---|---:|---:|---:|
| Fork shadow | +38.3 ms | +25.4 ms | +8.4 ms |
| Packet | +43.0 ms | +38.7 ms | −0.5 ms |
| Trial node installation | +74.0 ms | +60.6 ms | +11.0 ms |

In these runs the real packet path costs more than the approximately
35 ms serial check it would replace. Subtracting the repeated serial
check and the validation copy and comparison within each trial pair
leaves estimated regressions of 6.8 ms and 18.9 ms across the two
runs. The figures are arithmetic estimates. In-place installation
and a cold speedup remain to be measured.
[Phase runs](checker-cost.json) and [selected trace](checker-cost.log.gz).

A near-term route is to use the installed node projection with the
native row relocator already tested on the smaller witness, and write
those changes into the coordinator's existing regions. That removes
the validation copy and covers the state required to skip the call.
The phase measurements show a larger gap in handoff cost. Using private
append regions and recording the worker's writes as they happen could
remove the page sweep and reduce the amount of memory both checkers
touch concurrently. That needs changes below this packet encoder,
including shared requests for specialization and effects.

## Linux huge-page control

The test host enables transparent huge pages. Eight paired rounds also
disabled them in each compiler process while leaving the system policy
in place. Disabling them raised the ordinary median from 1,375.5 to
1,568.6 ms. The packet's paired pure-check penalty was 39.5 ms with the
default policy and 38.7 ms with huge pages off. Both settings retained
about 24 ms of packet lead. Keep the default for subsequent comparisons.
[Pressure test](hugepages.json).

## Reproduction

Build the [live ownership packet C](../native-live-ownership/README.md#reproduction).
Pass its C source and a new output path to [assemble.py](assemble.py).
Compile with `clang-23 -std=gnu11 -O2` and link `-lm -ldl -pthread`.
Use the resulting binary as the first argument to [measure-merge.py](measure-merge.py),
followed by the frozen Blot2 entry, standard library, previous
[measure.py](../native-live-ownership/measure.py), directory containing
the independent allocation event files, and output JSON path. Pin the
run to CPUs 0–7. Add `--phases --early-only` for the separate phase run.
The allocation event files are read by the test driver for comparison.
The actual node projection reads the live program and the worker packet.

The archived sources were rebuilt and repeated across both windows and
all three job counts. [Reproduction result](reproduced.json).
Build [thp-exec.c](thp-exec.c) for the Linux policy control, then run
[thp.py](thp.py) with the wrapper, compiler, entry, standard library,
prior measurement utilities and output path.
