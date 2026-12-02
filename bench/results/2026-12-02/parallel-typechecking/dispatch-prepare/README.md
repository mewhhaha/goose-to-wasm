# Try a fourth ordered checker result inside Blot2 dispatch

The early schedule now delivers both completed declaration summaries
to the workers for `complete` and `prepare`. The fourth worker
finishes its check and produces a packet. Its specialization order
still diverges, so the guarded coordinator keeps the three existing
installs and checks `prepare` in order.

## Size the uncovered work

The earlier whole-`dispatch` survey measured 92–95 ms of serial work.
Reattributing three [recorded serial timelines](../../../2026-12-01/parallel-typechecking/relocation-directory/README.md#locate-serial-work-worth-moving)
gives an 85.58 ms median in that set, including the two subtrees
already installed in the current schedule. The function names come
from a fresh ordinary build with the same Wasm and warning digests.
Elapsed times are inclusive. `prepare` and `buildPrepared` are already
included in `build`.

| Serial subtree | Median time | Added specialization rows | Lead from call 635492 |
| --- | ---: | ---: | ---: |
| `dispatch` | 85.58 ms | 1,476 | 71.02 ms |
| `initOpen` | 19.47 ms | 341 | 71.30 ms |
| `complete` | 41.27 ms | 710 | 90.62 ms |
| `build` | 20.98 ms | 411 | 135.59 ms |
| `prepare` | 16.87 ms | 314 | 135.82 ms |
| `buildPrepared` | 3.47 ms | 87 | 152.76 ms |

The outer body contributes 0.55 ms exclusive at the median. Almost
all of the remaining checking is under `build`. The 16.87 ms for
`prepare` is the gross saving before launch and adoption costs for
the additional packet.
[Serial sizing](serial-sizing.json) · [Full tree](tree-sizing.json.gz) ·
[Attribution script](tree.py).

## Forward the two late declarations

The four-result trial retains the early `compile` worker and starts
the other three at `validateModuleBodies` (call 635492). With the
existing one-shot semaphores, the `complete` worker consumes both
shared receipts. The `prepare` worker waits up to one second on each, then
reopens the still-active ancestors 324154 and 323879 in its launch
image. Its generated recursive-cycle diagnostics cause rejection.
The ordinary checker still emits the expected Wasm and warnings.
[Original trial](four-early.log.gz).

The new path keeps a separate semaphore and receipt for each consumer.
The coordinator builds each ordered summary once and copies it before
either worker can change its own assigned IDs. The two workers resolve
their own declarations and the coordinator validates the corresponding
symbol and effect aliases at each ordered join. The `prepare` worker
imports 620 and 622 effect rows and 200 and 233 return-root rows. Both
spurious recursive-cycle diagnostics disappear.
[Receipt generator](frontier.py) · [First routed trial](routed.log.gz).

The first routed trial aborts during projection. Its copy hook still
compares the consumer to a function ID captured at a later launch,
so it records zero copies. Applying the existing source-token hook
finds both copies. The existing prepublication guards then reject a
different mismatch. The ordinary `prepare` return contains 3,327
specializations, and the worker projects 3,355 from 3,013 live at
entry. Of the 342 unmapped specialization rows, 14 have one prior
match by template and relocated binding triples. The diagnostic
leaves those aliases untouched. The ordered shadow verifies the
28-row gap and finds 33 differing state tables, including the
specialization and symbol tables.
[Guarded result](guarded.log.gz) · [Diagnostic shadow](ordered-shadow.log.gz).

## Verify and bound the cost

The guarded rejection preserves checked IR, Wasm, and warning bytes
at 1, 4, and 8 jobs. Each of the six runs installs `compile`,
`initOpen`, and `complete` and declines the fourth packet before the
live node table changes. A separate control matrix with the same
binary and the existing prepared image passes all six installed
checks and both later ordered audits. The ordinary path also matches
all 10,061 corpus output and diagnostic comparisons with the preceding
compiler.
[Proof summary](proof.json) · [Control matrix](three-proof.json) ·
[Ordinary equivalence](ordinary-equivalence.json).

The guarded eight-job diagnostic reaches the `prepare` packet about
44 ms after demand. Checking takes 167 ms and encoding takes 16 ms
in that run. The two guarded builds use the frozen Blot2 and stdlib,
Clang 23.1.5 `-O2`, and CPUs 0–7 of the Ryzen 7 7800X3D. They emit
uncached direct Wasm64 `-O0` or checked IR through the same compiler.
The preparation trial inherits the dense later snapshot, whereas the
three-install proof uses the prepared snapshot. These are diagnostic
observations. The fourth result never installs, so there is no
four-install cold comparison.

The smaller change is to resolve the 14 candidate specialization
aliases and compare complete rows before publication. This addresses
at most half the count gap and leaves the packet's lateness. A larger
change would let the worker request results for individual nested
checks and resume from a body-local state. The earlier three-body
replay saved about 11 ms of worker checking. Even that measured
saving would leave the current packet late, so the new boundary would
need to cut repeated work on a wider part of the closure. The cost of
resuming without copying a whole packet remains unmeasured.
[Earlier replay](../../../2026-12-01/parallel-typechecking/ordered-body-replay/README.md).
The [receipt follow-up](../prepare-reuse/README.md) measures ready
repeated work at the early cut and tests several bodies after the
root-seeding boundary.

## Reproduce

Build the [node publication compiler](../ordered-node-spans/README.md#reproduce).
Generate the routing and guard variants from its `publish.c`. Set
`previous` to the [earlier prepare experiment](../../../2026-12-01/parallel-typechecking/earlier-prepare/README.md#reproduce),
`probe` to this report, and `tmp` to scratch storage.

```sh
python3 "$probe/frontier.py" "$tmp/publish.c" "$tmp/frontier.c"
python3 "$previous/instrument.py" "$tmp/frontier.c" "$tmp/token.c" --by-token
python3 "$previous/order.py" "$tmp/token.c" "$tmp/guarded.c"
for source in frontier guarded; do
    clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
        "$tmp/$source.c" -lm -ldl -o "$tmp/goosew-$source"
done
```

The generated C source digests begin with `7804482e28d6` and
`c9fb99b4d60b`. The two executable digests begin with
`08f6f9d4bcdf` and `28bbde22cf4b`.

Use the combined launch configuration and frozen inputs from the
[node publication experiment](../ordered-node-spans/README.md#reproduce).
The [four-result runner](run.sh) adds the established `prepare` roots,
copy and span flags. It uses the common early cut 635492. Copy the
script next to the generated binaries. Its scratch directory pointers
come from the earlier combined experiments.

- Set `GOOSE_DISPATCH_PREPARE_FRONTIER=1` for the extra receipt.
  Use `--only install --plain-output`.
- Set `GOOSE_DISPATCH_BINARY=goosew-guarded` for safe rejection.
  Repeat with `--output-kind wasm|ir --only-jobs 1|4|8`.
- Use `GOOSE_PREPARE_SPEC_TRACE=1` for the specialization key census.
  Add `--three-audit-prepare` for the ordered shadow.
- Set `GOOSE_DISPATCH_PAIR_ONLY=1` with `--rounds 0 --plain-output`
  for the three-install control matrix.
- To regenerate the sizing, run the ordinary build with
  `--wasm-stats` and pass the JSON plus the three published trace
  files to `tree.py`. The trace files are in the linked serial report.
