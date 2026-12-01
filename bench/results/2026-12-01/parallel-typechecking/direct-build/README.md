# Launch the Blot2 build body from the ordinary checker

The worker can now check and publish `build` directly from the ordinary
checker. No earlier workers have to install first. In nine matched rounds
at the earlier cut, the packet arrived a median **43.8 ms after demand**.
The worker checked 1,956 body entries where the ordered call checked 850.
The extra source-backed
entries all had origins already visited by the coordinator after launch.

## Run the worker from the ordinary checker

The worker forks at a selected call, with all earlier compiler rows in the
same ID space as the coordinator. It runs `build` in isolation and records
a body packet. The coordinator continues checking its ordinary call path.
A second process retains the original table image for packing. Both
processes exit after publication.

The first two launch cuts hit recursive calls back into active functions.
The worker now asks for completed effect and return-root summaries from the
coordinator functions that were active at the cut. For example, the
coordinator published 769 effects for function 1487327. Those two workers
then completed with zero diagnostics and published after checking 923 and
870 body entries. The ordered call checked 850.
[Backedges](cycle-cuts.json.gz) · [Receipt runs](rebound-late.json.gz).

The ordered call still runs and produces the final compiler state. A
projection probe attempted to map a worker packet to that state. Three cuts
exceeded the 50 ms packet wait. At cut 1350007 the plan finished and proposed
74,037 node appends, 1,429 type appends, and 415 specializations. Ordered
checking appended 73,102 nodes, 1,392 types, and 411 specializations.
A first audit run aborted while retiring events after the recording window.
The event-scope fix lets the coordinator complete with exact outputs.
[Rejected audit](first-plans.json.gz) · [Corrected projection](direct-plans.json.gz).

## Repeated timing

The unchanged control and two direct-launch modes use the same Clang
23.1.5 `-O2` executable, frozen inputs, and eight jobs. All 27 cold
compiles run direct Wasm64 `-O0` without `--cache-dir` on CPUs 0–7 of
an AMD Ryzen 7 7800X3D. Each round rotates which mode runs first. The
ordinary wall median is 1,796.4 ms. The two worker modes launch at
ordinary call 363316 with the same receipt routing.

| Median stage | Inherited mappings | Split worker mappings |
|---|---:|---:|
| Launch to ordered demand | 58.6 ms | 57.2 ms |
| Worker body check | 84.4 ms | 81.8 ms |
| Worker check complete to publication | 31.9 ms | 12.5 ms |
| Publication after demand | 62.2 ms | 43.8 ms |
| Publication after ordered finish | 35.8 ms | 17.6 ms |
| Cold wall change vs ordinary, paired | +73.9 ms | +76.6 ms |

Splitting transparent huge mappings moved publication 17.6 ms earlier at
the paired median. All nine split packets arrived after the ordered
check had finished. A separate discovery run published 19.6 ms early,
with a 127.1 ms launch window. The timing series includes the ordered
check for output verification.
[Timing and CPU pressure](quiet-direct.json.gz) · [Discovery sweep](search-clean.json.gz).

A second nine-round series compared the two cuts with split mappings in
both. Earlier cut 363316 arrived before demand in the three rounds
with launch windows of 123 to 141 ms. In the
other six its launch-to-demand window was at most 78.6 ms, and the packet
missed the ordered finish in all six. Its median arrival was 39.9 ms after
demand. Later cut 325635 checked only 870 entries, but had a 26.0 ms median
launch window and arrived 58.7 ms after demand. The paired cold changes
were +123.7 ms for the earlier cut and +35.4 ms for the later cut. This
series had a separate 1,969.4 ms ordinary wall median.
[Two-cut comparison](two-cuts.json.gz).

## Trace repeated checks

The coordinator entered 1,345 bodies between launch and demand. Matching
source path, offset, and node kind accounts for all 1,096 extra source-backed
worker entries in that interval. These are source-origin comparisons.
Multiple specializations can share an origin. The median time blocked on the
existing inherited receipt was below 0.01 ms in both timed modes.

The largest extra subtree was `backend/native_assets.goose:315` (`prepare`)
with 227 worker entries. The next two contributed 118 and 110 entries. A
receipt for the 110-entry `checkModule` subtree transported 736 effects and
reduced the worker total by 20. Other nested calls still ran.

The original `prepare` producer rejected its return roots. Allowing the
existing return-root codec for this selected function let it publish.
The consumer then rejected an effect rooted at a local from a specialization
of `native_assets.goose:73` (`copyDefinition`). Its source and owner key
were available in the receipt. The matching local had yet to be allocated in
the worker. The worker checked the whole subtree after the rejection.
[Frame counts](frame-duplicates.json.gz) · [Module receipt](peer-module.log.gz) ·
[Shape rejection](prepare-shape.log.gz) · [Effect-root rejection](prepare-roots.log.gz).

The [dependency replay](../dependency-closure/README.md) resolves these
locals and measures the worker's reduced body check.

## Verification

Both direct launch cuts produced the pinned checked IR, Wasm, and four
warnings at one, four, and eight jobs. All 12 matrix rows saw a packet and
zero worker diagnostics. The ordered check produced the compiler output.
The latest compiler's ordinary path matched 10,061 usual equivalence
cases against the prior split compiler.
[IR, eight jobs](output-ir-j8.json.gz) · [Wasm, eight jobs](output-wasm-j8.json.gz) ·
[Ordinary equivalence](ordinary-equivalence.json).

## Next experiments

The small experiment is to carry the durable rows for a finished nested
specialization alongside its summary so both the effect and its root can be
resolved. The first target is the `copyDefinition` instance above. This
requires extending the existing row codec and proving the dependency maps
before installing them. Even a complete `prepare` subtree would account
for 227 of 1,096 repeated source entries. Its time savings have yet to be
measured, and saving the entire subtree may leave a substantial part of
the 43.8 ms gap before demand.

The architectural experiment is to dispatch a body when the coordinator
can issue its required specialization requests and reuse those results in
both check paths. Workers would own temporary rows, with stable identities
for durable locals and ordered commits for effects and specialization IDs.
That removes repeated subtrees and can eliminate the inherited-page scan.
It requires separating the checker state that escapes a body and adding a
suspension and resume protocol at dependency boundaries. The measured late
publication and the missing local show which part of that protocol to test
first.

## Reproduce

Follow the [split mapping experiment](../scratch-handoff/README.md#reproduce)
to produce the split compiler C. Its SHA-256 starts with `52c3d06829ad`.
Use the frozen entry and standard library from that experiment. The
Blot2 copy is at `a6b0f154772d6f5bb9a9fd6561afc33006569140`.
Apply [direct.py](direct.py), [receipts.py](receipts.py), [events.py](events.py),
[ledger.py](ledger.py), [targets.py](targets.py), and [returns.py](returns.py)
in sequence to generate the variants. Compile a selected variant using
`clang-23 -D_GNU_SOURCE -std=gnu11 -O2` and link `-lm -ldl -pthread`.
The measurement records the exact executable digest in each series.

Run [measure.py](measure.py) under `taskset -c 0-7`, passing the compiler,
frozen Blot2 entry, frozen standard library, the
[pinned fixture module](../../../2026-11-30/parallel-typechecking/native-live-ownership/measure.py),
and a scratch JSON path. Use the events variant for the timing and add the
following arguments.

```text
--launch 363316 --compare-split --no-audit --rounds 9 --late-receipts
--inherited 1487327 --inherited 446287 --inherited 441229
--inherited 363250 --inherited 546931
```

For the second timing series use the targets variant. Replace
`--compare-split` with `--split --launch 325635` and keep nine rounds.

For the output matrix use the targets variant. Replace `--compare-split`
with `--split`, include `--launch 325635 --without-baseline`, and run one
round each with `--jobs 1`, `--jobs 4`, and `--jobs 8`, with and
without `--ir`.

For the origin trace use the targets variant and run a single cut at
363316 with `--split --trace-frames --no-audit --without-baseline
--late-receipts --inherited 363250`. Select alternate peer producers with
`--peer-function 96917` or `--peer-function 446287`. Use the returns
variant and `--peer-function 96917 --peer-return-roots 96917` to trace
the root rejection. Run [frames.py](frames.py) with the output summary
path. Pass the uncompressed trace JSON files in the order
`ledger-early`, `peer-prepare`, `peer-module`, `peer-both`, and
`direct-frames`.
