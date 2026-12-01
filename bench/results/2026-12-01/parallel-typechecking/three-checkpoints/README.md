# Install the live complete and prepare checkpoints

A common launch now starts workers for `initOpen`, `complete` and
`prepare`. The same `complete` worker supplies the two live root
versions and publishes its own checker packet. The coordinator can
install all three checkpoints in order. Composing the captured
closure's allocation spans restores exact checked IR and preserves
specialization order. A workload-specific guarded prediction reduces
third-packet delay to about 6 ms. With targeted page restoration, the predicted path is
6.1 ms slower at the paired median of the final cold repeat.

## Coordinator and workers

The earlier [live-input trial](../prepare-live-inputs/README.md)
ran `complete` in order and also ran a donor solely to publish two
root versions. This trial retains a packet, an allocation tape and an
append-file layout for each independent worker. The `prepare` worker
still waits for the full input at its first dependent read. The
coordinator forwards accepted expansion charges across both joins
and uses the allocation maps of the first two checkpoints to compose
the third worker's IDs.

In the private-append diagnostic, an expansion-ledger mismatch
rejected the third packet. The compiler then ran `prepare` in order
and produced the reference checked IR and warning hashes with the
first two groups installed. Forwarding the absent charges made
the third packet installable and isolated the remaining difference
to that join.
[Serial fallback IR](serial-fallback-ir.json.gz) · [Fallback trace](serial-fallback-ir.log.gz)

## Initial results

All arms use one compiler binary, frozen Blot2 and stdlib,
Clang 23.1.5, CPUs 0–7, `--jobs 8 -O0`, and uncached direct Wasm64.
The arms rotate each round. The controls retain the original prepared
input values or the duplicate live donor from the previous trial.
Positive deadline values mean the coordinator reached the call before
the packet was ready.

| Configuration | Cold median | Paired change vs. ordinary | `complete` packet vs. demand | `prepare` packet vs. demand |
| --- | ---: | ---: | ---: | ---: |
| Ordinary checker | 1,430.6 ms | — | — | — |
| Two installs, frozen inputs | 1,467.9 ms | +35.0 ms | — | −14.9 ms |
| Two installs, live duplicate donor | 1,454.9 ms | +14.3 ms | — | −4.6 ms |
| Three installs, live inputs | 1,464.1 ms | +30.1 ms | +8.1 ms | +21.0 ms |

The three-install arm won 3 of 13 cold pairs against ordinary.
Resampling the paired median yields +22.0 to +42.9 ms. Relative to the
duplicate donor, the paired cold delta was +5.1 ms, and the interval
spans −10.5 to +27.7 ms. The `prepare` packet missed the new deadline in
all 13 pairs. Seven further phase runs recorded +10.1 ms of paired
pure-check overhead and +29.7 ms of cold wall time against ordinary.
[Cold pairs](summary.json) · [Raw timings](paired.json.gz) · [Phase results](phased-summary.json)

Wasm64 and warnings match at 1, 4 and 8 jobs after all three installs.
Each of those three job counts produced the same alternate checked
IR hash. At the third join the ordered audit found 232 extra nodes,
nine extra types, twelve extra scopes, 748 extra effects, and 28
differing audited tables. The expansion charges and both transferred
root versions match through installation.
[Output proof](summary.json) · [Ordered audit](audit.log.gz)

## Diagnose the third merge

The initial node, symbol and specialization aliases have the same
counts and hashes as the exact two-install path. The triple path has
11 more initial type aliases. Checking all 989 proposed type pairs,
including a known builtin, against fully relocated row contents
found 989 matches. Pruning changed no aliases. Removing the
complete-worker span aliases let structural type interning recover
the same final type mapping count, and the audit reported the
same 17,878 differing node rows. Both type variants preserve that same first divergence.
[Type check](type-original.log.gz) · [Pruned type check](type-pruned.log.gz) · [Structural type check](type-structural.log.gz)

The exact two-install path recovers the allocations of worker closure
`1379439` by finding the corresponding closure `1491297` in the
coordinator tape. The three-install path already resolves the closure
identity through its capture tree. Its follow-on span search never
consults the installed `complete` tape. The missing closure span includes
241 nodes, nine types, and 748 effects. Those counts point to a shared
cause of much of the observed divergence.

## Compose the captured closure's allocation spans

Map the closure's canonical function ID back through the installed
`complete` map and look for the matching preparation and body events.
Compose the exclusive spans for the identity the capture tree has
already established. The two events for the closure have worker-local
ID `1345627` in `complete`. This recovers the missing span, including its
241 node rows and 748 effects.

The ordered audit now matches all 1,607,143 nodes and 113,751 symbols,
with the same final lengths and ordering for specializations and roots
as the ordered compiler. Of 37 audited tables, 34 match byte for byte.
Two differ by empty index tails, and one differs in a scratch flow row.
The `prepare` audit records 610 serial body checks replaced by the third
install. The predecessor tape also contains 1,440 fewer body check
entries than in the live duplicate-donor comparison.
[Corrected ordered audit](capture-audit.log.gz)

A new 13-round comparison verifies both corrected triple arms against
ordinary and the two-install controls. All 30 proof runs matched the
reference IR, Wasm64 and warning hashes at 1, 4 and 8 jobs.

| Corrected configuration | Cold median | Paired change vs. ordinary | `prepare` encode | `prepare` packet vs. demand |
| --- | ---: | ---: | ---: | ---: |
| Ordinary checker | 1,505.5 ms | — | — | — |
| Three installs | 1,530.0 ms | +40.1 ms | 9.5 ms | +21.1 ms |
| Three installs, parallel index encoding | 1,491.8 ms | +31.8 ms | 7.2 ms | +20.6 ms |

The index-encoding arm's separately calculated absolute median is
lower than the ordinary median. The paired median within rounds is
slower, and the arm won 3 of 13 cold pairs. It missed the `prepare`
deadline in every pair.
[Corrected pairs and proof](corrected-summary.json) · [Raw timings](corrected.json.gz)

## Start before the live prefix arrives

The remaining `complete` input wait offers an upper bound on the
benefit of delivering the root list sooner. For this frozen workload,
the worker can use the previously measured list as a prediction at the
first read. It validates the full list and order from the active donor
before publishing anything. The coordinator retains its ordered replay
check. Swapping the final two predicted roots caused the worker to exit
before publishing. The compiler installed the first two checkpoints,
checked `prepare` in order, and matched IR and warnings.
[Prediction hit](predicted-hit.json.gz) · [Prediction rejection](predicted-miss.log.gz)

| Configuration | Paired cold change vs. ordinary | `prepare` packet vs. demand |
| --- | ---: | ---: |
| Three installs, wait for live input | +17.9 ms | +21.2 ms |
| Three installs, predicted input | −4.3 ms | +6.5 ms |
| Parallel index encoding, wait for live input | +13.5 ms | +21.1 ms |
| Parallel index encoding, predicted input | +2.6 ms | +6.1 ms |

In these 11 rotating rounds, prediction reduced median `prepare` work
from 90.5 to 75.7 ms. The predicted arm won 6 of 11 cold pairs against
ordinary, and the resampled median spans −45.4 to +34.1 ms. The predicted
packet still missed demand in all 11 pairs. The table measures a
workload-specific seed checked against live input.
[Prediction comparison](predicted-summary.json) · [Raw timings](predicted.json.gz)

A focused 25-pair repeat compared the predicted arm directly with
ordinary. Ordinary and predicted medians were 1,476.8 and 1,482.1 ms.
The predicted arm was 18.5 ms slower at the paired median, won 7 of 25
pairs, and had a resampling interval from +1.7 to +34.4 ms. Its final
packet was 6.4 ms late. All 12 proof runs matched IR, Wasm64 and
warnings at 1, 4 and 8 jobs.
[Focused repeat and proof](predicted-repeat-summary.json) · [Raw repeat](predicted-repeat.json.gz)

## Find the downstream cost

Seven pairs with phase and join timings put pure checking 5.1 ms
faster at the paired median, with five wins. The interval spans
−8.8 to +3.1 ms. Lifetime analysis was 22.0 ms slower at the paired
median, with one win and an interval from +0.8 to +58.4 ms. This
series was collected separately from the plain cold runs. The third
join spent a median 6.1 ms receiving and mapping ownership and only
0.06 ms in the subsequent packet handoff. Its node phase took
3.0 ms. Earlier packing would therefore recover little of the
remaining critical path in the predicted arm.
[Phase summary](predicted-phases-summary.json) · [Join trace](predicted-phases.log.gz)

A page comparison after the same ordered `prepare` boundary found
equal table sizes and resident bytes for the six sampled tables.
Each worker-installed table had 2 MiB less transparent huge-page
coverage, for a 12 MiB deficit. This observation motivates testing
page restoration directly. The `smaps` scan adds work, so its cold
timings are attribution only.
[Matched page trace](predicted-page-matched.log.gz)

Both restoration modes recovered exactly 2 MiB in each sampled
table in the same-process page probe. The targeted mode collapsed
six windows in 2.06 ms. The full mode visited 84 windows in 1.82 ms
in that one run, including windows that already had huge pages.
Both log the collapsed windows and run after the third worker exits.
[Page restoration probe](restore-page-probe.log.gz)

In nine matched phase rounds, targeted restoration was 37.1 ms
faster at the paired cold median and 30.8 ms faster in lifetime
analysis against the unrestored predicted path. Both resampling
intervals include zero. Full restoration added 11.4 ms at the paired
cold median against the same path. This series includes large
round-to-round wall changes.
[Restoration phase summary](restore-phases-summary.json) · [Raw phases](restore-phases.json.gz)

The separate 25-round plain repeat tested the live-input path and the
predicted path with targeted restoration. Its paired cold medians were
+35.3 ms and +6.1 ms against ordinary. Each arm won 10 of 25 pairs. The
predicted arm's interval spans −25.1 to +23.6 ms. All 18 output proof
runs match the checked IR, Wasm64 and warning hashes across 1, 4 and 8 jobs.
[Restored cold repeat and proof](restore-plain-summary.json) · [Raw repeat](restore-plain.json.gz)

## Performance implications

The first practical target is the work the coordinator still does at
each install. The third join spends about 6 ms receiving and matching
ownership and another 3 ms in the node phase. Reusing the earlier
canonical mapping for already-resolved spans could remove some of
that work. This is a smaller change than repartitioning the checker.
Its ceiling at the measured third join is about 9 ms, with some
mapping and ordered application still required.

A larger approach is to separate specialization decisions from the
body work behind them. Establish the canonical IDs on the ordered
path, issue narrower body work against those IDs, and commit its
effects at the call's dependency boundary. This requires changing the
checker state it publishes and proving which mutations remain ordered.
It can remove repeated body checking and the full-table reconciliation
that this trial carries across each checkpoint. The current evidence
establishes exact three-checkpoint installation. A repeatable cold
speedup remains the performance gate.

## Reproduce

Use the frozen inputs and inherited launch plan from the
[live-input trial](../prepare-live-inputs/README.md#reproduce).
Keep the C generated by its `defer.py`, SHA-256 beginning
`ebdc3653d1b8`, and the patched receipt runner. The commands below
use `experiment` for this directory and `tmp` for the scratch
directory with those files.

```sh
python3 "$experiment/triple.py" "$tmp/defer.c" "$tmp/triple.c"
python3 "$experiment/type-composition.py" "$tmp/triple.c" "$tmp/types.c"
python3 "$experiment/capture-composition.py" "$tmp/types.c" "$tmp/capture.c"
python3 "$experiment/predict-prefix.py" "$tmp/capture.c" "$tmp/predict.c"
patch -s -o "$tmp/three-measure.py" "$tmp/receipt-measure.py" "$experiment/runner.patch"
patch -s -o "$tmp/capture-measure.py" "$tmp/three-measure.py" "$experiment/capture-runner.patch"
patch -s -o "$tmp/prediction-measure.py" "$tmp/capture-measure.py" "$experiment/prediction-runner.patch"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/predict.c" -lm -ldl -pthread -o "$tmp/goosew"
```

From the frozen workload's `live-native` directory, set `guarded`
to the same `guarded.txt` as in the live-input trial. Run the
prediction comparison with the flags below.

```sh
bash launch-mirror/check.sh "$tmp/goosew" "$tmp/prediction-measure.py" "$tmp/predicted.json" \
    --launch 9854 --index-bounds --early-ownership --stream-call 1035240 \
    --stream-callee 1028544 --extra-alias --structural-keys --pooled-operation-keys \
    --capture-owner-spans --mapped-declarations --plain-output \
    --prepare-root-mode early --prepare-root-prefix --prepare-body-roots body-root-versions/bodies.txt \
    --prepare-copy-root --prepare-install --compose-capture-spans \
    --compare-three --compare-three-index --compare-prefix-prediction \
    --dual-hybrid-plan "$guarded" --mirror-guards --mirror-pages --shard-mirror-copy \
    --rounds 11 --no-proof
python3 "$experiment/analyze.py" "$tmp/predicted.json" "$tmp/predicted-summary.json"
```

- For the corrected three-checkpoint comparison, build `capture.c`
  and use `capture-measure.py`. Drop `--compare-prefix-prediction`
  and `--no-proof` and use `--rounds 13`.
- For the initial comparison, build `triple.c` and use
  `three-measure.py`. Keep `--compare-three` and omit the other
  `--compare-*` switches, `--compose-capture-spans` and `--no-proof`. Use 13 rounds.
- For the ordered third-join audit, substitute `--only install
  --three-checkpoints --three-audit-prepare --type-audit` for the
  timing and comparison switches. The diagnostic stops after
  comparing the projected tables with ordered checking.
- For the prediction-miss proof, substitute `--only install
  --three-checkpoints --predict-prepare-prefix --prediction-miss
  --output-kind ir` for the timing and comparison switches.
- For the page-restoration trials, apply `restore-seams.py` to
  `predict.c` and `restore-runner.patch` to
  `prediction-measure.py`. Build the resulting C and use the new
  runner. For the plain 25-round repeat, replace the three
  `--compare-*` switches with `--three-checkpoints
  --compare-restored-inputs` and drop `--no-proof`. For phase
  timings, use `--three-checkpoints --predict-prepare-prefix
  --compare-seams --rounds 9 --no-proof` and drop `--plain-output`.
  Add `--data-pages --serial-spans` and use one round for the
  same-boundary page snapshot.
