# Install a worker-checked Blot2 closure

The coordinator installs the worker's result for body 1034809 at
call 1038519 and continues without rechecking the closure. The later launch replaces
850 ordered checking frames. The installed result reproduces the
pinned checked IR, Wasm, and four diagnostics at one, four, and
eight jobs. Cold wall time still exceeds the ordinary compiler.

## Complete the state projection

The [edge journal](../edge-journal/README.md) recovered dependency
edges and roots. A before-and-after inventory at the call boundary
found additional durable writes to types, scopes, variables, syntax,
and their indexes. The worker now retains complete old and new rows
for selected prefix writes. The coordinator relocates and merges
their changed fields against its state at demand. It also maps
flow-clock stamps using the existing ownership spans.

The projection reconstructs the name, type, specialization, extra
node, and effect indexes. It preserves the exact specialization row
order and recomputes hashes in the coordinator's ID space. The
effect hash table compacts tombstones and stale keys for checked
functions. Its physical buckets differ and all 1,960 live keys
agree. The shadow comparison also matches the expansion budget
counter (15,748), flow clock (367,901), and every byte of the other
40 staged Wasm tables. The IR shadow adds 2,676 exact retained token
column rows.

The installer requires a complete node projection, the two ordered
journals, a balanced expansion ledger, and coverage for every
worker-written table. The worker verifies that its call restores
the active scalars and scratch stack prefixes it inherited. Unknown
writes cause the coordinator to run the ordinary check. The first
IR install attempt exercised that rejection by encountering the
then-unstaged token column table.

[Wasm state audit](verified-shadow-wasm.log.gz) ·
[IR state audit](verified-shadow-ir.log.gz) ·
[Intermediate cut audit](middle-shadow.log.gz) ·
[Initial IR fallback](initial-ir-rejection.log.gz).

## Verify execution after installation

The output checks require the install marker and zero ordered-body
time, with otherwise ordinary compilation after the call. Wasm and
IR are compared byte for byte, using their pinned SHA-256 digests.
Diagnostics are compared independently after removing trace lines.

| Jobs | Direct Wasm64 `-O0` | Checked IR |
|---:|---|---|
| 1 | [Matched](segments-wasm-j1.json.gz) | [Matched](segments-ir-j1.json.gz) |
| 4 | [Matched](segments-wasm-j4.json.gz) | [Matched](segments-ir-j4.json.gz) |
| 8 | [Matched](segments-wasm-j8.json.gz) | [Matched](segments-ir-j8.json.gz) |

The intermediate launch at 629077 also installs and matches the
eight-job Wasm and diagnostics. The later benchmark uses launch 325635.
[Intermediate install](middle-segments.json.gz).

With the experiment disabled, the generated compiler matches its
parent on all 10,061 usual equivalence cases.
[Ordinary equivalence](ordinary-equivalence.json).

## Cold timing

Use the same compiler binary within each series, Clang 23.1.5
`-O2`, frozen Blot2 and stdlib inputs, an AMD Ryzen 7 7800X3D on CPUs
0–7, and direct Wasm64 `-O0` at eight jobs without a compiler cache.
Report medians and paired wall-time changes against each series'
ordinary arm.

The full publisher copied about 342 MiB of staged tables. Matching
the destination and copying only the changed blocks, node patches,
and appended ranges cut actual writes to 21.2 MiB. In nine rotating
rounds, the sparse publisher took 14.5 ms, down from 51.8 ms for the
full publisher, and cold wall time was 162.4 ms above the matched
ordinary arm. Both publishers replaced the same 850 frames.

[Matched sparse-publication runs](sparse-timing.json.gz) ·
[Summary](sparse-summary.json) ·
[Earlier full-publication runs](full-timing.json.gz).

The next variant reads node patches and text and token suffixes
directly during index construction. It avoids materializing about
156 MiB of unchanged prefixes. In a separate nine-round series,
row staging drops from 43.9 to 19.4 ms and index construction drops
from 24.8 to 18.8 ms. The paired cold improvement against the sparse
publisher is 43.9 ms. The median wall times are 1,790.4 ms ordinary
and 1,922.8 ms with segmented staging, with the paired cold
difference still +148.1 ms. The worker packet becomes ready 52.2 ms
after demand, before approximately 22 ms of allocation planning,
38 ms of staging and index construction, and 15 ms of publication.
The ordered body takes about 25 ms in the full-publication control.

[Matched segmented runs](segments-timing.json.gz) ·
[Summary](segments-summary.json).

The incremental scheduling experiment is to choose a larger
independent ordered span and publish a bounded packet before demand.
The two usable cuts here replace the same 850 frames. In the
intermediate shadow sample the worker checks 923 frames rather than
870 at the later cut and its packet arrives later. A different cut
needs to reduce repeated checking as well as widen the overlap.

A longer-term design can assign specialization identities to workers
before entering their bodies and suspend on unresolved calls. Workers
could write relocatable rows in their own arenas and publish them in
ordered groups, avoiding packet discovery and full indexed copies.
This requires changes to allocation, checker state ownership, and
dependency scheduling. It targets the wait and merge costs that
remain after the byte-identical install.

The [earlier completion experiment](../demand-windows/README.md)
uses this installer to replace a larger ordered closure with a
packet that can finish before demand.

## Reproduce

Generate the root-actions compiler and runner from the
[edge-journal experiment](../edge-journal/README.md#reproduce).
Apply these generators to the compiler C in order, passing the
previous output and a new output to each.

```text
inventory.py
prefix.py
projection.py
indexes.py
install.py
columns.py
sparse-install.py
verify-install.py
segments.py
```

Build with `clang-23 -D_GNU_SOURCE -std=gnu11 -O2 SOURCE -o COMPILER -lm -ldl -pthread`.
Use [run.py](run.py) on the runner from the edge-journal experiment.
[run-frozen.sh](run-frozen.sh) invokes that runner with the later
launch from the same directory as the earlier runs. It accepts a
runner, compiler, and result path followed by extra flags.

Run a shadow audit with `--prefix --inventory --without-baseline`.
Run an actual install with `--prefix --install --sparse --no-audit`.
Add `--segments`, `--ir` or change `--jobs` for the matrix. Use
`--prefix --compare-sparse --no-audit --rounds 9` for the matched
sparse-publication series. [summary.py](summary.py) reads its JSON
or compressed JSON.

To reproduce the sparse-publication binary, omit `segments.py`.
For the earlier full publisher, stop after `install.py` and add
`-gline-tables-only` to the Clang command. For the matched segmented
series use `--prefix --compare-segments --no-audit --rounds 9`.
Set `GOOSE_DIRECT_TEST_LAUNCH=629077` with the frozen runner to select
the intermediate cut.
