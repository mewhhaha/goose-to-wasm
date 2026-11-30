# Installing the larger Blot2 worker result

The coordinator installed the late worker's `compile` result and
skipped its own check at the ordered call boundary. On frozen Blot2,
checked IR, direct Wasm64, and all four warnings matched ordinary
checking at one, four, and eight driver jobs. The prototype uses
one speculative worker at every driver job setting. It is scoped to
the late `lower` and `compile` pair.

## Checking the installed state

The planner uses three inputs from the current invocation. It reads
the state at launch, the worker's result, and the coordinator's state
at demand. It also reads the trace of their allocations and resolved
calls. It does not consult an earlier result. The verification harness
requires an installation record and checks that no ordinary callee
trace or output image was produced during the installation.

The join discards rows owned by a duplicated body and reconstructs 44
edges for calls that reused a completed callee in serial order. Eight
edges belonged to bodies already checked by the predecessor and sit
outside the matched allocation ranges. Their frame identities identify
them as duplicates. That produces the exact ordered need-edge list.
The scope, type, token, identifier index, symbol, specialization, and
provenance tables also match the independent serial capture byte for byte.

The live comparison matched 83 arrays exactly. Eleven differences
are in reset caches or retained scratch arrays, whose active prefixes
the verifier checks. Variable flow stamps and unused binding-list links
also differ. Rebased birth stamps for new variables follow all existing
marks, retain their order, and do not exceed the installed flow clock.
The checker resumes the ordinary driver after installation. The
[result matrix](live-verification.json) compares the entire checked IR
and emitted module. [Live state comparison](live-state.json).

## Cold compilation

Five alternating pairs used the same native executable, no cache, and
direct Wasm64 at `-O0 --jobs 8` on CPUs 0–7.

| Mode | Median cold wall | Median checking |
|---|---:|---:|
| Ordinary | 1,365.0 ms | 240.2 ms |
| Install worker result | 2,569.0 ms | 1,433.7 ms |

The median paired cold regression was **1,204.5 ms**. The patch is
22.46 MB. The median planner time was 932.9 ms and validating and
applying the patch took 7.9 ms. The planner operates on three full
state images and constructs the patch in Python. In a separate
[profile](planner-profile.txt), projection took 501 ms and
serializing the patch took 321 ms. These timings include the
snapshot-based proof path. [Run log](live-verification.log.gz).

The measured live installer cost is small enough to fit the earlier
window's measured overlap. A native planner for the compact dirty
records could remove the snapshot reads and the Python table scans.
It would still need exact provisional-to-ordered ID maps and a
matched timed adoption run. The later window already missed its
deadline during [packing alone](../owned-publication/README.md#packing-cost-on-blot2).

Matching binding types structurally left all 14 unclassified
specialization rows in the earlier window. An exact key lookup in
the coordinator's demand image found a distinct counterpart for
each row, including the original generic parameter declaration IDs.
The function-only trace omitted nominal layouts. Recording those
allocations separately matches all 14 and closes the specialization
count gap. The earlier window still has 619 unmatched node appends,
64 type appends, and 876 token appends. Its live installation remains
unverified. [Structural binding probe](early-structural.json.gz),
[nominal locator](earlier-nominals.json), and
[nominal allocation result](nominal-ownership.json.gz).

A compiler storage change can assign append ranges to the checker
operation that creates them and capture prefix writes directly. That
could remove the process and page-fault costs along with the
full-table scans, at the cost of changing how the checker stores
state. Neither path has a verified cold speedup yet.

## Reproduction

Start with the [owned publication build](../owned-publication/README.md).
Apply [trace-state.py](trace-state.py) in its scratch source directory
after the ownership instrumentation. Re-emit native C, then regenerate
the layouts and lookahead wrapper as before. The trace binary digest
starts with `9d99bf3f`. Copy `capture.c` and `adopt.c` from the
[ordered publication scratch build](../ordered-publication/README.md),
run [install.py](install.py), and compile the resulting
`install-compiler.c` with Clang 23.1.5 at `-O2` and the earlier
link flags. The installed probe's digest starts with `ea3d853a`.

Copy the `project-nodes.py`, `project-tables.py`,
`analyze-ownership.py`, and `capture-rows.py` dependencies from the
owned-publication reproduction. Apply [cursors.patch](cursors.patch)
to `analyze-ownership.py`. Put [project-state.py](project-state.py)
next to them. Run [verify-install.py](verify-install.py) with the
frozen source, stdlib, build layout and the earlier ordered-publication
Python helpers as `--prior`. Supply the larger sibling
`measure-many.py` as `--probe`. Use NumPy 2.5.5.

For the separate live state comparison, retain the capture directory
for an eight-job installed run with `GOOSE_RELOCATION_VERIFY=1`.
Pass that directory to [verify-state.py](verify-state.py) with the
independent `ordered-out.bin` from the
[late capture](../larger-sibling/README.md#reproduction).
The [trace](trace.log.gz) and [projection comparison](projection-v5.json)
record the offline run against the same independent reference.
[structural-bindings.py](structural-bindings.py) transforms a fresh copy
of the prior ownership script for the earlier-window test.
[locate-nominals.py](locate-nominals.py) uses that version and the
earlier ownership trace and state images.

For the nominal trace, extend the full-state scratch build with
[nominal.py](nominal.py) and apply the structural binding transform
to its ownership analyzer. Re-emit and link using the same flags.
The binary digest starts with `ea83db79`. Use the earlier call pair
`9603:9854:660668` and run [audit-cursors.py](audit-cursors.py)
with the resulting analyzer path, this planner path, and the early
capture. The [ownership log](nominal-ownership.log.gz) contains
the records used by that analysis.
