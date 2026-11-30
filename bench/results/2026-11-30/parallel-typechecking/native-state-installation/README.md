# Install the Blot2 worker's checker state in place

The native installer now replaces the ordered serial call to Blot2's
`compile` closure. The fixture ran **909 body checks and 47 new
specializations** on the serial path. [Serial call trace](serial-closure.txt). The early worker checks 1,004
bodies, and the installer retains the predecessor's canonical IDs and
specialization order. The trial compares every byte of the node table
and 39 installed tables in the early window or 38 in the late window.
These tables include the specializations, bindings, need frames
and edges, and variables and their flow clocks. The effect hash table
is rebuilt from active effects. Its slot placement and inactive
entries differ from the serial scratch cache.

The actual installation operates in the coordinator's existing regions.
It skips the second check and continues through the downstream compiler.
At one, four, and eight jobs, checked IR, direct Wasm64, and the four
warnings are byte-identical to the frozen ordinary build for both
windows. The worker packet also carries token column records when
`--dump-ir` is active, so checked IR runs exercise the actual installer.

[Baseline runs](installed.json) and [selected trace](installed.log.gz).

## Cold compilation

Seven alternating rounds run one Clang 23.1.5 `-O2` executable on the
frozen Blot2 source and standard library at eight jobs. The output is
direct Wasm64 at `-O0`, without a compiler cache, pinned to CPUs 0–7.
Each paired change uses the ordinary run in the same round.

| Mode | Median cold wall | Paired change | Packet relative to demand |
|---|---:|---:|---:|
| Ordinary | 1,363.0 ms | | |
| Early in-place installation | 1,392.2 ms | +23.7 ms | 22.8 ms early |
| Late in-place installation | 1,431.7 ms | +64.9 ms | 53.4 ms late |

In the early window the install spends about 1.2 ms on the remaining
alias maps and edge restoration, 2.9 ms on node updates and appends,
5.9 ms on the remaining rows, and 5.9 ms rebuilding their indexes.
The duration excludes identity matching and packing measured separately
in the [live handoff](../native-live-ownership/README.md).

## Extend the existing indexes

The second experiment extends the name, specialization, and node extra
indexes when their existing keys and capacity permit it. It also derives
live effect keys from the active checking stack. An old type key
changes in this window and triggers a full type-index rebuild. The
optimized trial still matched all 39 early tables. The actual optimized
installation preserved checked IR, Wasm64, and warnings across all
three job counts. The slow construction remains available as a control.

| Mode | Median wall | Paired change vs ordinary | Index step |
|---|---:|---:|---:|
| Ordinary | 1,361.5 ms | | |
| Early with full index rebuilds | 1,398.5 ms | +29.8 ms | 5.99 ms |
| Early with incremental indexes | 1,381.8 ms | +31.3 ms | 0.52 ms |

These are a separate nine-round alternating comparison. Comparing the two
installers within each round, the median early wall reduction was 21.8 ms.
The wall samples vary enough that the two comparisons against ordinary
checking rank the installers differently. The isolated index timings show
a repeatable reduction, and the whole compilation still takes longer than
ordinary checking in the paired median.
[Incremental runs](incremental.json) and [selected trace](incremental.log.gz).

## Read allocation cursors directly

A third seven-round crossover lets the native frame hook read the
22 allocation cursors directly from the current array headers.
The alias map fingerprints match across the two trace modes. The
direct trace also preserves checked IR, Wasm64, and warnings across
all three job counts. It leaves the paired cold regression against
ordinary checking at **26.2 ms**, compared with **25.7 ms** for the
existing trace with incremental indexes. Pairing the trace modes
against each other gives a 12.0 ms reduction in this run. The median
relative to ordinary checking leaves the cold speedup unverified.
[Trace comparison](direct.json) and [selected trace](direct.log.gz).

The short-term implementation supports a useful measurement that was
previously indirect. The early worker removes 909 serial bodies, and the
measured join still spends most of its remaining budget on moving memory
and updating indexed rows. An architecture with private append regions
and writes recorded during checking could remove the process and page
tracking work. To amortize coordination across more serial work, it would
also need shared requests for specializations and effects so a larger
worker can reuse dependencies before the ordered join. This remains an
architectural estimate.

## Reproduction

Build the generated C for the [live node projection](../live-node-installation/README.md#reproduction).
Pass it and a new output path to [build-state.py](build-state.py).
Compile with `clang-23 -std=gnu11 -O2 -lm -ldl -pthread`.
Use [measure-state.py](measure-state.py) with the compiler, frozen
Blot2 entry, standard library, [measurement helpers](../native-live-ownership/measure.py),
and an output path. Pin the run to CPUs 0–7.

For the incremental version, copy the builder and its four C inputs to
scratch and run [incremental.py](incremental.py) beside them before
generating the C. Run the measurement with `--fast --rounds 9`.

To measure the direct trace, apply [direct-trace.py](direct-trace.py)
to the generated incremental C, compile it with the same options, and
run the harness with `--fast --direct --rounds 7`.
