# Transfer typed rows from prepare to complete

On frozen Blot2, the `prepare` worker published 351,498 bytes of
checker output for `canonicalModule` in 0.17 ms at the median.
The packet was available 2.90–7.90 ms before `complete` entered
that function in three runs. At entry, `complete` read the
published packet and predicted its own specialization links from
its live indexes. It still ran the ordinary check as an oracle.
No body was skipped.

## Find a body with the same allocation order

The preceding overlap trace found 11.49 ms of exclusive checking
in 462 bodies that `prepare` had already checked when `complete`
entered them. `checkModuleBody` was the largest single ready
frame at 3.75 ms including callees.
[Earlier overlap trace](../complete-packet/body-latency-summary.json)

Three fresh traces show why copying the enclosing frame would
require reordering its result. Both checks produced the same
signature and all 736 effects in the same order. The three
sampled root lists also matched at entry. The allocation order
diverged inside `diagnostic`, where only `prepare` needed to check
a specialization of `none`. In the whole frame `complete` appended
6,069 nodes and 27 specializations and `prepare` appended 7,120
nodes and 33 specializations. Of 126 body entries in the
`complete` subtree, 125 had counterparts in `prepare` and 120 had
equal inclusive allocation counts.

`canonicalModule` was the largest of the equal-size subtrees.
It took 1.98–2.22 ms including callees in the three original
traces, and the sender finished 3.75–4.59 ms before the receiver
entered it. The source is `project_check_owners.goose:42`.
[Frame comparison](frame-summary.json) · [Trace 1](frames-1.log.gz) ·
[Trace 2](frames-2.log.gz) · [Trace 3](frames-3.log.gz)

## Compare the live transfer

The producer appends the captured tables to one shared slot and
publishes the timestamp with release ordering. The consumer reads
it with acquire ordering and never waits. Relative relocation
keeps references into the common prefix and translates references
within the captured append ranges. The audit counts any reference
outside those two sets and also compares IDs in coordinator order
using the existing join maps.

| Appended table | Rows | Exact after relative relocation |
| --- | ---: | ---: |
| Nodes | 3,716 | 3,716 |
| Types | 36 | 36 |
| Symbols | 364 | 364 |
| Specializations | 18 | 11 |
| Bindings | 18 | 18 |
| Roots | 1,517 | 1,517 |
| Effects | 576 | 576 |
| Return roots | 470 | 470 |

Every captured row mapped to the same coordinator ID in all
three runs. The seven specialization mismatches came from
the hash-chain link. The packet carries the specialization
identities in append order. The receiver computes their links
using its live bucket heads and declaration tails before the
body starts. These predictions matched all 18 new rows
byte for byte at body exit in all three runs. The bounded
probe declines prediction if the index would have to grow.
[Transfer summary](typed-summary.json) · [Trace 1](transfer-1.log.gz) ·
[Trace 2](transfer-2.log.gz) · [Trace 3](transfer-3.log.gz)

## Verify and bound the potential saving

All 12 output checks match the frozen checked IR, direct Wasm64
and warning hashes across ordinary and pipeline modes at 1, 4
and 8 jobs. Every pipeline run installed all three checkpoints.
The terminal audit intentionally exits with SIGABRT after
checking 1,607,143 node rows, 113,751 symbol rows, ordered
specializations, and 34 of 37 state tables. It reproduced the
three known scratch and index differences from the previous
audit. With the probe disabled, the candidate also matches the
prior compiler on all 10,061 corpus output and diagnostic
comparisons.
[Output proof](proof.json) · [Terminal audit](audit.log.gz) ·
[Ordinary equivalence](ordinary-equivalence.json)

A first guarded install could reuse this subtree's payload plus
its writes to existing rows. It would also have to cover the
remaining scope, variable, need-path and scratch state, along
with any index changes, and validate the reads that make reuse
safe. The observed 1.98–2.22 ms body time is the gross ceiling
for this subtree before publication, validation and install.
The proof run contains no speed measurement.

A larger redesign would give checked body results stable IDs
for semantic dependencies and use an ordered commit for their
specializations. That would also address bodies such as
`checkModuleBody`, whose nested check order depends on work
completed earlier. It needs checker-wide dependency tracking and
invalidation. The 11.49 ms of ready work is a measured opportunity
on the current worker schedule. The redesign's savings and the
effect on cold wall time remain unmeasured.

## Reproduce

Generate `ranges.c` and `range-measure.py` from the exact
[previous build](../complete-packet/README.md#reproduce).
Keep the same frozen inputs and common flags as its body
attribution run, including table sharding. Set `experiment`
to this report's directory and `tmp` to scratch.

```sh
python3 "$experiment/trace-body-state.py" "$tmp/ranges.c" "$tmp/trace.c"
python3 "$experiment/typed-payload.py" "$tmp/trace.c" "$tmp/typed.c"
patch -s -o "$tmp/measure.py" "$tmp/range-measure.py" "$experiment/runner.patch"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/trace.c" -lm -ldl -pthread -o "$tmp/goosew-trace"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/typed.c" -lm -ldl -pthread -o "$tmp/goosew-typed-next"
```

The generated source hashes start with `17c3e90ff036` and
`f18b83d4356d`. With Clang 23.1.5 the binary hashes start
with `f29a539f2d33` and `f01222940595`.

- Run the shared flags on `goosew-trace` with
  `--only install --reverse-body-trace`. Summarize three runs
  with `compare.py OUTPUT TRACE...`.
- Run the same flags on `goosew-typed-next` with
  `--only install --reverse-typed-rows`. Summarize three runs
  with `typed-metrics.py OUTPUT REPORT...`.
- Replace `--only install` with `--rounds 0` for the
  output proof. Use `--only install --three-audit-prepare`
  for the terminal audit.
