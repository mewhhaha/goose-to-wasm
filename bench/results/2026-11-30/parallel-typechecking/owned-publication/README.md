# Compact transfer and ordered row ownership

An independent late-window projection reproduced every serial
`Program.nodes` row and the full specialization sequence for the
larger Blot2 `compile` closure. It generated the projection from
the state at launch, the worker result, the state at demand, and
allocation traces for the two branches. The ordinary output image
was used to check the result. Live publication still uses the
previous smaller `collectBatch` witness.

## Relocating the larger result

The [allocation trace](late-ownership.log.gz) records append cursors
around checked bodies, specialization clones and synthesized
operation declarations. A caller's allocation ranges exclude
nested calls. The worker and predecessor share ordinary source
declarations, two specialization instances and seven generated
operation functions. The generated operations match by operator
and operand types, with stable declarations for nominal types.

Matching those allocations accounts for all 1,753 excess node rows,
237 excess token rows and two excess specialization rows in the late
window. Adding type, symbol and scope anchors from matching nodes
resolves the remaining ID aliases. The projection starts from the
coordinator's existing rows, discards worker-local duplicates, and
assigns the remaining rows in their worker allocation order. It
renames 257 generated identifiers with the ordered node IDs,
rehashes their text and rebuilds the symbol and specialization links.

| Projected table | Rows matching serial | Total rows |
|---|---:|---:|
| Nodes | 1,341,126 | 1,341,126 |
| Types | 32,056 | 32,056 |
| Tokens | 1,766,584 | 1,766,584 |
| Symbols | 92,210 | 92,210 |
| Scopes | 83,580 | 83,580 |
| Specializations | 1,876 | 1,876 |

Program text and the scope name table also match byte for byte.
[Node comparison](node-projection.json) and [table comparison](table-projection.json).

The projection still differs in variable flow-clock fields and
binding scratch links. Other checker tables and scalar state have
yet to be projected. The
[earlier-window trace](early-ownership.json.gz) leaves 836 excess
node rows and 14 excess specialization rows after the same ownership
screen. A larger launch window requires matching more generated rows
and specialization bindings.

## Packing cost on Blot2

Recording the changed node fields works in the live small-pair
installer. It sends the field mask and the old and new values for
only the changed fields. A changed `aux` field also carries the
worker's node kind when that kind was unchanged. The usual conflict
checks still run before publication. It preserves the checked IR,
Wasm64 and warnings at one and eight jobs. The independent
[state comparison](compact-state-check.json) matches all durable
arrays and scalars.

The [nine-pair trial](compact.json.gz) measured 4.64 MB with field
masks and 4.82 MB with whole rows. Packing took 2.80 and 2.84 ms
respectively. The compact path was still 33.6 ms slower than the
ordinary compiler at the paired median. [Trial log](compact.log.gz).

A separate [five-round trial](packet-comparison.json.gz) captures the
larger packet while the coordinator performs its ordinary check.
Using the saved page directly for a row contained within it cuts
early packing from 21.42 to 15.60 ms. That packet is 20.44 MB with
field masks and 37.10 MB with whole rows. Four-page protection
reduced recorded faults from 5,201 to 1,562. The packet was ready
30.94 ms before demand in that configuration. With the late window
and one-page protection, the compact packet was ready 75.51 ms
after demand, longer than the 51.41 ms ordinary callee check in
those runs. The timed compiler uses direct Wasm64 at `-O0 --jobs 8`,
no cache, and CPUs 0–7. Timed arms use the same binary. The host had
background CPU activity around the trial, and the shadow runs
also do the serial check. These measurements characterize the
handoff, with cold speedup still unverified. [Packet log](packet-comparison.log.gz).

An incremental change can use the exact late-window projection to
build the remaining flow and lookup tables and validate real
installation. The measured late-window packet cost already exceeds
its available overlap, so that window is a correctness witness.
A bid for speed needs the earlier window or a storage change. The
earlier window has enough overlap to cover the measured packing,
but its remaining row aliases must be resolved and the installer
charged to the same cold run. A longer-term approach would assign
private append ranges to the body that creates them and record
prefix writes directly, avoiding page faults and redundant copies.
That requires changes to checker storage and publication.

## Reproduction

For compact small-pair publication, start with the
[native publication sources](../native-publication/README.md), and
run [compact.py](compact.py) before generating the compiler C.
Apply [compare-encoding.patch](compare-encoding.patch) to the prior
`verify-native.py` and pass `--pairs 9 --compare-encoding`.
Use the same Clang 23.1.5 `-O2` host build and frozen Blot2 input.
Executable SHA-256 starts with `048e87d4`.

Apply [direct-page.py](direct-page.py) to that scratch `sparse.c`.
Run [packet-only.py](packet-only.py) with the
[larger sibling](../larger-sibling/README.md) source-site C as
`--larger-c`, and compile `packet-compiler.c` with the same flags.
Run [measure-packets.py](measure-packets.py) with that build's
`layout.h` and the larger-sibling `measure-many.py` as `--probe`.
The measured binary's digest starts with `723779ee`.

For row ownership, add [ownership.py](ownership.py) and
[owner.c](owner.c) to the source-site scratch build. Run the script
after applying that build's checker and lookahead hooks, then re-emit,
regenerate layouts, and rebuild. The executable digest starts with
`7a250a12`. Use `GOOSE_OWNER_TRACE=1 GOOSE_DELTA_CALLS=0`
and `GOOSE_LEASE_LOOKAHEAD=9721:9854:660668` for the late trace
or `9603:9854:660668` for the early trace. Use the frozen Wasm64
command as in the source-site experiment.

Pass the uncompressed trace and the four matching images from the
[later sibling capture](../larger-sibling/README.md#reproduction)
to [analyze-ownership.py](analyze-ownership.py),
[project-nodes.py](project-nodes.py) and
[project-tables.py](project-tables.py). These use NumPy 2.5.5 and the
[ordered publication Python helpers](../ordered-publication/README.md#reproduction).
Put the earlier [capture-rows.py](../larger-sibling/capture-rows.py)
next to `project-tables.py` to supply token layout and generated name
encoding. The full images stay in scratch storage.
