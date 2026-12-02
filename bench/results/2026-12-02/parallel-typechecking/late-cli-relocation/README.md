# Project the Blot2 CLI worker's checked state into ordered IDs

The shadow comparison reproduces all 29,085 appended node rows, all
22,050 ordered edits to existing node rows, and all 83 new
specializations with their ordered indexes. It also reproduces all
14,329 new effect rows and the four warning payloads. The coordinator
still executes the CLI check and supplies the final output.
[Shadow evidence](cli-relocation-j8-summary.json) · [Output proof](proof.json).

## Find the corresponding allocations

The [dependency receipt experiment](../late-cli-initopen/README.md) put
the worker about 4 ms ahead of demand at the median. At CLI entry the
worker and coordinator have different allocation positions. This
experiment captures their actual checker arrays and allocation events
on either side of the same specialization call. It also saves the
accepted `prepare` packet's ID maps before the coordinator releases
them. The analysis uses the ordered run to discover and check the
allocation alignment.
[Capture generator](export.py) · [Capture hooks](export.c) · [Projection](project.py).

All 90 new worker specialization keys have unique ordered matches.
Seven match earlier ordered instances, including the `load` and
`schema` declarations, four `alloc` instances, and one `deinit`
instance. Before CLI entry the coordinator had already checked
the matching functions for all 16 worker-only event subtrees.
The remaining 492 events align within their enclosing bodies.

Preserving the allocation segments around the excluded subtrees
pairs all 29,085 appended node rows. Dropping each entire interval
between paired events would instead leave 2,414 ordered rows
unpaired. The accepted `prepare` map resolves imports with inherited
IDs. The last two unresolved node references point to tuple
types produced in worker-only specializations. Matching the return
signature and element types against the accepted instances resolves
both references.

The parser can store namespace tokens in a node's scope field before
checking. The node verifier recognizes a common token outside both
scope arrays when it guards an inherited row. It also finds 587
worker writes that point to private allocations of the already
checked subtrees. Keeping the ordered entry rows for those writes
matches the ordered exit. A further 147 worker writes translate to
values already present in the ordered entry rows.
[Node comparison](nodes.py).

## Compare the other checker tables

| Appended table | Exact after translation | Ordered rows |
| --- | ---: | ---: |
| Types | 336 | 336 |
| Symbols | 2,297 | 2,356 |
| Specializations, with rebuilt indexes | 83 | 83 |
| Bindings | 99 | 99 |
| Need frames | 320 | 321 |
| Need edges | 2,638 | 2,772 |
| Effects | 14,329 | 14,329 |
| Return roots | 802 | 802 |
| Variables | 1,986 | 1,986 |

The specialization projection adds the 83 new rows in ordered
positions and computes the chain links from the coordinator's entry
indexes. The resulting 3,497 specialization rows, declaration heads
and tails, and hash buckets all match. Two effect spans include 45
worker rows for functions already checked at ordered entry. Those
rows came from the `validate` and `compileWithStaged` receipts.
Removing them from the projection recovers the ordered effect lists'
append order.

The 59 symbol mismatches consist of 58 name-chain links and one
owner ID. The first need frame needs the coordinator's incoming
path. Another 134 need edges sit in 17 spans whose lengths differ.
Whether the remaining checker tables can be reconstructed from
the worker result needs further comparison. These differences prevent
using this shadow result as a live install.
[Table comparison and index replay](tables.py).

## Verify both paths and bound the payoff

Independent captures at one, four, and eight jobs give identical
shadow results. The actual one-job checked IR and four- and
eight-job direct Wasm64 outputs match their pinned hashes and warning
bytes. All three builds install the original four checkpoints. The
capture writes full snapshots and its elapsed times are excluded
from performance comparisons. There is no new end-to-end speed result.
[One job](cli-relocation-j1-summary.json) · [Four jobs](cli-relocation-j4-summary.json) ·
[Eight jobs](cli-relocation-j8-summary.json).

The smaller follow-up is to replay the name and need indexes from
the live entry state, then test a staged install at this boundary
with fallback. The prior 11.85 ms ordered body cost bounds the
gross cold saving here below 1% before transfer or install. The
prior 3.96 ms worker lead bounds preparation before demand in
the median case. A larger design would give worker rows stable
identities at allocation and replay contextual needs against the
coordinator's path. It would take changes to checker storage and
scheduling, but would let the same work cover more bodies without
discovering a separate interval mapping for each. Its cold effect
is unmeasured.

## Reproduce

Use the [receipt experiment](../late-cli-initopen/README.md#reproduce)
to generate `late-cli-initopen.c` and the matching runner. Keep its
inputs, worker schedule, and affinity.

```sh
python3 "$probe/export.py" "$tmp/late-cli-initopen.c" "$probe/export.c" "$tmp/late-cli-relocation-maps.c"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/late-cli-relocation-maps.c" -lm -ldl -o "$tmp/goosew-dispatch-late-cli-relocation-maps"
```

The generated C hash begins `79ffb8ef12c6` and the executable begins
`12290915efed`. Add `GOOSE_FIRST_CLI_EXPORT=PREFIX` to the receipt
experiment's single-arm proof command and use this executable.
Capture `ir` at one job and `wasm` at four and eight jobs. Name the
reports `cli-relocation-jJOBS.json`. Each diagnostic capture takes
about 1.4 GB of temporary space for its snapshots. Run
`python3 "$probe/project.py" PREFIX > cli-relocation-jJOBS-summary.json`
and `python3 "$probe/verify.py" DIRECTORY` on the artifacts.
