# Installing the earlier Blot2 worker result

The earlier launch now installs the worker's larger `compile` result
at the ordered call and skips the coordinator's check. Blot2's
checked IR, direct Wasm64, and all four warnings match ordinary
checking at one, four, and eight driver jobs. One speculative
worker runs at each driver setting. The new launch overlaps
`check` and the intervening calls, including `lower`.
[Live verification](early-installed.json).

## Relocation and live state

The [previous nominal trace](../large-installation/README.md) identified
all duplicate specializations and left 619 node appends, 64 type
appends and 876 token appends unresolved. Recording lazy body parsing
and signature preparation as separate allocation intervals resolves
all the extra nodes and tokens, with three type aliases and one
symbol alias left to infer. Two equivalent stored type rows and a
builtin slot shared by the branches account for those four aliases.

Some AST fields have different meanings for different node kinds.
A checked enum pattern can store a variant node in its `symbol`
field, and a field access or record initializer can store a field
node there. Those ordinals can fall inside the numeric range of
symbol IDs. The relocation now distinguishes them, relocates
qualified-name token spans, and rebuilds the identifier index
from the canonical token order.

The earlier installer reconstructs 63 ordered calls to already
checked functions from the worker call trace. The independent
state comparison matches 84 arrays exactly. Eleven differences
are in cache or scratch arrays whose active ranges the verifier
checks. Persisted specialization bindings have the same parameters,
values, and literal flags. Some scratch list links stored with
those bindings differ. Variable flow tags now match the serial
capture after including signature preparation in the allocation
trace. The late projection continues to match all durable arrays.
[Earlier state](early-live-state.json),
[earlier allocation trace](early-allocation.json.gz),
[late allocation trace](late-allocation.json.gz), and
[late projection](late-projection.json).

## Cold compilation

Five alternating eight-job pairs used the same executable on frozen
Blot2, with no compiler cache and direct Wasm64 at `-O0` on CPUs 0–7.

| Mode | Median cold wall | Median checking |
|---|---:|---:|
| Ordinary | 1,358.6 ms | 239.0 ms |
| Install the earlier worker | 2,934.8 ms | 1,802.9 ms |

The paired cold increase was **1,583.3 ms**. The Python planner
took 1,385.0 ms at the median. Validating and applying the
22.46 MB patch took 7.9 ms. The measured installer still writes
three full images and an allocation trace.
[Run log](early-installed.log.gz).

## Native merge measurements

A separate native cursor pass consumes event pairs whose identities
were resolved by the reference planner. It assigns 26,938 duplicate
row aliases for the earlier window and 11,274 for the later window,
matching the reference planner exactly. The median range-assignment
cost for the earlier window was **0.227 ms** over 101 timed rounds.
Matching the identities themselves is outside that measurement.
[Cursor timings](cursor-timing.json).

A second C probe consumes the prepared ID maps and reconstructs all
1,341,126 node rows byte for byte. It includes conflict checks,
field-specific relocation and append placement. Times below are
medians of 15 timed rounds on a single pinned core. The predecessor
table is initialized before timing, and the serial table is used
to verify every result after timing.

| Node operation on the earlier window | Time |
|---|---:|
| Prepare the changed-field records for 189,782 rows | 9.94 ms |
| Scan the entire prefix and install changed rows and appends | 6.41 ms |
| Install from the recorded changed-row indices | 3.73 ms |
| Install from the packed changes and place the appends | 5.70 ms |

The packed node mutations are 8.38 MB. Appends and other tables
are outside that byte count. Packing starts with known dirty
rows and the baseline and worker images already in memory.
The native probes cover allocation ranges and node installation.
They leave identity matching and the rest of the tables to the
snapshot path. [Node timings](node-timing.json).

The earlier launch had a [30.9 ms packet lead](../owned-publication/README.md#packing-cost-on-blot2)
in a separate four-page tracking run. The next native integration
can send the allocation cursors and compact records to the ordered
join and use the measured routines where the planner now rescans
the snapshots. It still needs native matching of declaration and
binding identities, validation of the inferred aliases, and
installation of the remaining tables. Compiler-owned append ranges
could eventually avoid process and page-tracking costs as well.
That requires changing how checker tables are allocated. The
benchmarks here establish the earlier handoff and the native
component costs. A matched cold speedup remains unverified.

## Reproduction

Use the full-state [nominal ownership build](../large-installation/README.md#reproduction).
Run [materialize.py](materialize.py) in its scratch source directory.
Re-emit and link with the same Clang 23.1.5 flags and frozen inputs.
The trace binary digest starts with `d9790f01`. Build the installer
with the large-installation `install.py`. The installer digest
starts with `815dcd09`.

Apply [project-nodes.patch](project-nodes.patch) to the owned
publication `project-nodes.py` and [project-state.patch](project-state.patch)
to the large-installation planner. Copy [stored-aliases.py](stored-aliases.py)
beside the planner. Apply [verify-install.patch](verify-install.patch)
to the prior verification harness. Use the normal arguments and
`--pair 9603:9854:660668`. For the independent live state check, use
the earlier capture's ordinary image with the existing state verifier.
The [raw trace](early-trace.log.gz) drives the
[earlier offline projection](early-projection.json).

Build [nodes.c](nodes.c) and [cursors.c](cursors.c) with
`clang-23 -std=gnu11 -O2 -Wall -Wextra -Werror`. Use
[export-node-input.py](export-node-input.py) and
[export-owner-input.py](export-owner-input.py) with the corresponding
state images, updated planner and ownership trace.
Run the node probe with its packet, the separate serial node file,
and `15`. Run the cursor probe with its event file and `101`.
Pin each to CPU 0. Round zero warms the mapped inputs. The C probes
verify against their separate comparison data after timing.
