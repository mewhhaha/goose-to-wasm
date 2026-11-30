# Record node writes directly in the parallel checker

The worker now records an original node row on its first write. It
publishes the resulting changes in row order and keeps the existing
representation for new rows. The coordinator has an independent
private view for its own writes. It can keep the original node storage
frozen until the worker exits, then return the private updates to the
canonical addresses before installing the worker's result.

## Verify the writes against the page tracker

The first audit stopped at row 785. A hardware watchpoint identified
a flag update through a generic integer store. Adding the necessary
scalar hooks recovered that write. In the final probe, the hooks apply
to 350 scalar reads and writes whose references derive from 64-byte
array elements. The generated checker still handles typed node loads
and stores directly. The runtime checks whether a reference belongs
to the active node array.

The audit compares the journal's original row with the page
tracker's original bytes for every changed node. It records 189,865
first writes and all 189,782 changed rows. The coordinator's audit
write-protects its original node prefix while its private view is
active. Both at the ordered launch and after the global initializers,
the combined audit verifies all 39 tables and 1,341,126 checked node
rows, including ordered specializations. The actual timed installation
skips all 909 serial body checks and preserves checked IR, Wasm64,
and warnings at one, four and eight jobs.
[First miss](audit.txt), [watchpoint trace](missed-write.log.gz),
[after-globals proof](early-audit.txt).

## Compare cold Blot2 builds

Seven alternating rounds use the same compiler and the frozen Blot2
entry and standard library, on CPUs 0–7. Timed arms emit direct Wasm64
at \`-O0 --jobs 8\` without the compiler cache. The join probe measures
worker result installation and cleanup, or the actual ordered call
in the instrumented serial control.

| Mode | Coordinator launch to demand | Coordinator minor faults | Join | Paired pure checking vs ordinary | Paired cold wall vs ordinary |
|---|---:|---:|---:|---:|---:|
| Serial span probe | 81.19 ms | 3,586 | 36.96 ms | −0.12 ms | −17.51 ms |
| Page tracking | 105.83 ms | 16,999 | 19.22 ms | +16.24 ms | +17.78 ms |
| Worker node journal | 106.13 ms | 16,998 | 18.87 ms | +13.68 ms | +21.86 ms |
| Private coordinator nodes | 111.59 ms | 12,262 | 21.32 ms | +21.87 ms | +15.53 ms |
| Private nodes and worker journal | 111.01 ms | 12,262 | 21.23 ms | +20.32 ms | +15.22 ms |
| Private nodes from globals and worker journal | 103.49 ms | 9,499 | 21.54 ms | +17.37 ms | +8.12 ms |

The worker journal reduces signal faults from 1,562 to 611 and the
saved page count from 6,185 to 2,384. It produces the same
20,473,134-byte packet. Median packing drops from 16.12 to 15.56 ms,
and the worker check rises from 60.75 to 61.64 ms. The packet
still arrives ahead of demand.

The coordinator's private view avoids about 4,700 minor faults at
the same launch. Writing private pages and translating node reads
increase the coordinator's wall time before demand. Returning its
4,726 modified pages to canonical addresses takes about 2.1 ms.
Beginning the private view after globals reduces the measured
system cost further and covers 5,281 pages. Cold builds remain
slower at the paired median.
[Paired results and output proof](compare.json.gz), [selected trace](compare.log.gz).

## Inventory the other mutable tables

An independent serial capture from after global initializers finds
7,694 original pages with changed contents by demand. The node
array accounts for 5,123. The next three tables are the checker's
nonnegative facts at 697 pages, the program's node-extra lookup at
593, and the checker's root-node lookup at 382. This is a count of
pages with changed bytes. Stores that restore the original bytes
can also cause copy-on-write.
[Table inventory](page-inventory.json), [captured ranges](profile.json.gz).

## Use a page-address lookup for reads

An optional directory maps a logical node address to its original or
private page. It replaces the check for whether a page has been copied
in the main read path. A nine-round comparison tests both private
views beginning after globals on the same executable. The directory
saves 2.08 ms from launch to demand and 1.39 ms in pure checking at
the paired medians against the existing private view. The installed
path still takes 11.26 ms longer than ordinary cold compilation at
the paired median. The exact node and 39-table trial passes. Actual
installation matches checked IR, Wasm64, and warnings at one, four and
eight jobs.
[Lookup results and proof](directory.json.gz), [selected trace](directory.log.gz).

The direct journal removes most worker tracking faults and creates a
way to publish completed node writes without reconstructing them from
pages. Its measured effect on the 909-body closure is small. The
coordinator's direct reads and private copies consume the kernel
savings in these implementations. Extending the same lookup to the
three next-largest tables would cover at most another 1,672 changed
pages on this input, before accounting for its own lookup overhead.

A larger next step can use immutable syntax and compact private
checker state addressed by node ID. This would avoid copying whole
node pages and remove raw pointer translation from the checking loop.
The [larger ordered closure](../cycle-dependency/README.md) also has
room for a journal that publishes completed checks before demand.
It has about 87 ms of measured serial work to displace. That remains
an estimate of available work, with ordered installation and cold
speedup still to verify.

## Reproduction

Start from the join-span C in the
[shared parsed input experiment](../shared-parsed-input/README.md#reproduction).
Apply [build.py](build.py), [overlay.py](overlay.py),
[narrow-scalars.py](narrow-scalars.py), and [early-overlay.py](early-overlay.py)
in order, with each output in scratch. Apply [directory.py](directory.py)
to the final C for the page-address lookup comparison. For all timed
builds use Clang 23.1.5 `-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.

Use [measure-writes.py](measure-writes.py) on the generated
[shared parsed input harness](../shared-parsed-input/README.md#reproduction).
Run the resulting runner on CPUs 0–7 with the compiler, frozen Blot2
entry, frozen stdlib, [measurement utilities](../native-live-ownership/measure.py),
and output path. Use `--phase-stats --join-profile` and these conditions.

- The main comparison uses `--rounds 7 --modes ordinary serial-span signal signal+journal signal+overlay signal+overlay+journal split-globals+overlay+early+journal --proof-mode signal+overlay+journal --proof-mode split-globals+overlay+early+journal`.
- The lookup comparison uses `--rounds 9 --modes ordinary serial-span split-globals+overlay+early+journal split-globals+overlay+early+journal+dir --proof-mode split-globals+overlay+early+journal+dir`.

Use [run-audit.sh](run-audit.sh) with the compiler, entry, stdlib,
scratch output prefix, and `audit`. For the coordinator audit add
`GOOSE_NATIVE_NODE_OVERLAY=audit`. To start after globals also pass
`GOOSE_NATIVE_NODE_OVERLAY_EARLY=1 GOOSE_NATIVE_SPLIT_PREFIX=globals`.
Build with `--direct-only` before applying subsequent scripts to
reproduce the missing scalar store. The [GDB command file](missed-write.gdb)
watches that row in a compiler built from the direct-only output.

Apply [profile-all.py](profile-all.py) to the earlier
[serial profile C](../shared-parsed-input/README.md#reproduction)
and compile with `-O0`. Use its after-globals profile command and
[profile-summary.py](../shared-parsed-input/profile-summary.py)
to regenerate the parsed and checker table ranges. The inventory
labels follow the order of the generated `delta_model` and
`delta_checker` array descriptors.
