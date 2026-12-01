# Reuse keyed Blot2 specializations across checker workers

The `prepare` worker can use live results from `complete` for generic
codec bodies whose local function IDs differ. It checks the specialization
binding and signature before translating the effect receipt into its own IDs.
The earlier coordinator checkpoint already owns the donor's full typed bodies.
This extends the [19-body replay](../scratch-projection/README.md), which
exchanges selected whole results in the opposite direction.

## Find reusable work inside the decoder

Current traces show that both workers spend about 12 ms in the context
packet decoder `get` (function 325700). Its full receipt reaches the
second worker 8.8–11.9 ms after demand in the three traces. Within that body,
the donor finishes 166 matching nested checks before receiver demand in
all three runs. A maximum disjoint set accounts for **5.27 ms** of gross
receiver work, before transfer or validation. Restricting it to the same
function IDs in both workers leaves **0.83 ms**.
[Current decoder traces and matching intervals](get-window.json)

The large `runProjectChecks` capture allocates 350 and 316 specializations
and appends 35,108 and 31,916 nodes on the two paths. Moving its closing
receipt across workers needs a wider change to the allocation and read
contract. The decoder's repeated generic subcalls provide an earlier
boundary where the ordered checkpoint can supply each completed body.
[Large-group footprint](large-footprints.json)

## Route live sibling receipts

The route looks up the current specialization and matches the original
declaration, bound types, signature, and token using the existing structural
type identity. The receiver requests a completed effect receipt without
waiting and applies it with the checker’s existing importer. The result
translation uses the receiver's formal slots and types. Globals keep the
existing shared-prefix guard. The original effect, frame, and diagnostic
checks apply.

The first run found 63 producer and 66 consumer specializations with valid
binding keys and unresolved return types at entry. The accepted variant
allows that entry shape when the donor actually finishes with a void result.
The next staging run projected 62 completed receipts and left the ordinary
checks active. The first unguarded install reused 16 new bodies and installed
all three checkpoints with the reference output.
[Initial result-type rejection](keyed-stage.log.gz) ·
[Staging](keyed-stage-v2.log.gz) · [Inherited-page install](keyed-inherited.log.gz)

## Keep the worker's inherited type and symbol pages

Skipping a specialization changes which later pages a worker touches. Three
access inventories added two symbol pages to the original guarded plan,
which was enough for one smoke run. In a separate 25-round cold series the
final checkpoint still fell back in 15 keyed runs. All 75 compiles retained
the reference output and warning hashes. Six diagnosis runs found guard
faults on type pages 900, 932, and 1226 and symbol page 176.
[Rejected cold comparison](rejected-cold.json.gz) · [Fault trace](guard-holes.log.gz)

The revised plan retains the whole inherited type and symbol ranges and
uses the previous plan for other tables. Both timing arms use it.
[Revised plan](guarded-full-types-symbols.txt)

## Verify ordered output

All 18 Blot2 comparisons matched the expected Wasm64, checked IR, and
warnings at 1, 4, and 8 jobs. Each candidate comparison accepted all
three checkpoints. The six keyed runs reused 1–32 bodies with
different sender and receiver function IDs.
[Proof summary](full-proof-summary.json) · [Proof trace](full-proof.log.gz)

The terminal audit reused 13 keyed bodies. All 1,607,143 node rows,
113,751 symbol rows, and ordered specialization rows matched the
serial state. Thirty-four of 37 checker-state tables matched byte
for byte. The same scratch row and unused index tails differed as in
the [previous audit](../scratch-projection/audit.log.gz). The audit
deliberately exits with SIGABRT after recording the comparison.
With experimental flags disabled, all 10,061 corpus outputs and
diagnostics matched the previous compiler.
[Ordered audit](final-audit.log.gz) · [Ordinary equivalence](ordinary-equivalence.json)

This opt-in experiment selects five declaration tokens on frozen
Blot2. A specialization key describes its binding and signature.
General use would also require checking the body's dependency reads.

## Measure cold Blot2

Twenty-five rotating rounds ran on the Ryzen 7 7800X3D, pinned to
CPUs 0–7. All three arms used the same Clang 23.1.5 executable at
eight jobs. Each compiler invocation emitted direct Wasm64 at
`-O0` with a fresh process and no build cache. All 75 runs matched
the Wasm and warning hashes, and both experimental arms accepted all
three checkpoints. The keyed arm reused a median of 13 new bodies
per build (0–27 across all rounds).

| Arm | Cold wall median |
| --- | ---: |
| Ordinary checker | 1,492.5 ms |
| Three checkpoints with the previous replay | 1,503.2 ms |
| Previous replay plus keyed sibling receipts | 1,490.6 ms |

| Keyed arm compared with the previous replay | Paired median change | 95% resampled median interval | Faster rounds |
| --- | ---: | ---: | ---: |
| `prepare` worker check | −3.22 ms | −4.10 to −2.42 ms | 22/25 |
| `prepare` result arrival relative to join demand | −2.10 ms | −2.79 to −0.86 ms | 20/25 |
| Cold wall | −24.49 ms | −51.15 to +7.45 ms | 16/25 |

Against ordinary checking, the keyed arm's paired wall change was
−2.67 ms (−35.60 to +18.75 ms, 13 of 25 faster). The experiment
shows repeatable local savings. Total cold speedup remains unproven.
[Cold summary](final-cold-summary.json) · [Raw timings](final-cold.json) ·
[Trace](final-cold.log.gz)

Seven additional phase rounds recorded the decoder itself. Keyed
receipts cut its receiver time by 2.15 ms at the paired median
(−2.93 to −0.77 ms, 7 of 7 faster). Pure checking across the entire
compilation changed by +2.38 ms versus the matched replay baseline
(−0.84 to +7.64 ms). This instrumented series does not establish a
pure checker gain.
[Phase summary](final-phases-summary.json) · [Phase trace](final-phases.log.gz)

## Which work to move next

The smallest follow-up is to start the producer earlier within its
packet decode. Advancing publication by 1.5 ms in the recorded
schedule raises the gross eligible receiver work from 5.27 to 9.76 ms.
That is an upper bound before receipt and join costs. It is worth
testing only if the producer can move earlier without delaying other
work on the critical path.

A broader split would give workers independent body allocations and
record reads of signatures, specializations, and checker state. The
coordinator would reopen only invalidated work and assign final IDs
in serial checker order. The current traces spend 25.3–29.3 ms in
the producer's `runProjectChecks` and 12.9–13.9 ms in the receiver's.
Those are inclusive intervals and contain the decoder measured
above. The next architectural test can measure which dependencies
actually block moving an earlier group within that body. It requires
more checker work and has scope to displace a larger part of the
serial check, while preserving the ordered output contract.

## Reproduce

Use the [shorter joins and 19-receipt compiler](../scratch-projection/README.md#reproduce)
with the same frozen inputs and launch flags. Set `experiment` to this
report directory and `tmp` to scratch.

```sh
python3 "$experiment/keyed-sibling.py" "$tmp/projection.c" "$tmp/keyed.c"
python3 "$experiment/keyed-runner.py" "$tmp/scratch-measure.py" "$tmp/keyed-measure.py"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/keyed.c" -lm -ldl -pthread -o "$tmp/goosew-keyed"
```

The generated source SHA-256 begins with `5cbc44019079` and the Clang
23.1.5 binary with `737fa52f1595`. From the frozen workload's
`live-native` directory, use

```sh
bash launch-mirror/check.sh "$tmp/goosew-keyed" "$tmp/keyed-measure.py" "$tmp/cold.json" \
    --launch 9854 --index-bounds --early-ownership --stream-call 1035240 \
    --stream-callee 1028544 --extra-alias --structural-keys --pooled-operation-keys \
    --capture-owner-spans --mapped-declarations --plain-output \
    --prepare-root-mode early --prepare-root-prefix --prepare-body-roots body-root-versions/bodies.txt \
    --prepare-copy-root --prepare-install --three-checkpoints --compose-capture-spans \
    --join-plan parallel --index-encode --restore-prepare-pages seam \
    --mirror-guards --mirror-pages --shard-mirror-copy --sibling-peers 565106,565615 \
    --early-copy-specialization "$(cat "$experiment/../root-producer-prelude/copy-producer.txt")" \
    --early-prefix-plan "$experiment/../root-producer-prelude/prefix-producers.txt" \
    --early-prefix-input --complete-pack shards \
    --reverse-node-scope "$experiment/../reverse-writes/patch-scope.txt" \
    --dual-hybrid-plan "$experiment/guarded-full-types-symbols.txt" --instance-aliases \
    --replay-merge combined --compare-replay \
    --compare-scratch "$experiment/../scratch-projection/select-19.txt" \
    --batch-select "$experiment/../batched-replay/selected-v4.txt" \
    --compare-sibling-bodies --sibling-body-tokens 777728,777868,777967,825882,849479 \
    --sibling-body-mode install --rounds 25 --no-proof
```

For output verification, replace `--rounds 25 --no-proof` with
`--rounds 0`. For phase sampling use `--rounds 7 --no-proof
--phase-stats --reverse-body-trace`. To audit ordered state, use the
same guard plan, alias and sibling-body options and replace the
comparison options with `--only install --replay-merge combined
--reverse-replay install --batch-select ../scratch-projection/select-19.txt
--three-audit-prepare`.

Run `analyze.py ../batched-replay/batch-evaluate.py REPORT SUMMARY` on
the cold, phase or output report with its adjacent compressed log. Run
`get-window.py ../body-replay/replay-candidates.py OUT current-*.log.gz`
to regenerate the decoder deadline sweep. To capture the larger roots,
use the [event recorder](../scratch-projection/README.md#reproduce) and
`--reverse-write-trace PREFIX --batch-targets roots.txt`.
