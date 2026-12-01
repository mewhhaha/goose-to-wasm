# Reuse live Blot2 checker results across workers

The `prepare` worker now skips the typed subtrees for
`project_packet_contexts.put` and `get` when `complete` has published
their results. Together these subtrees accounted for about 23 ms of
elapsed work in [the earlier traces](../join-mapping/README.md).
The final packet arrived before its ordered call in 16 of 23 cold
rounds, compared with zero rounds without reuse. The change recovered
45.8 ms against the previous parallel pipeline at the paired median.
Cold builds with ordinary checking were still 10.2 ms faster at the
paired median, and resampling includes gains and regressions.

## What workers exchange

All three workers launch from the same live state. The first worker
(`initOpen`) ignores the callee channel. The second (`complete`) can
publish the result of an already checked stable function, and the third
(`prepare`) can consume it. The two selected functions already share
IDs across the workers. The existing transport checks the call
signature and accepts only supported effects and root dependencies.
On an unavailable or ineligible result the consumer continues checking
the callee itself. The ordered coordinator installs the earlier typed
rows before accepting the consumer's packet.

The experimental page guards initially rejected both receipt paths.
The new paths read symbol pages that the previous traces did not
touch. Three added symbol pages cover the observed paths. The original
guards and their observed rejection are preserved. Single-target runs
verify exact checked IR and all three checkpoint installs with either
receipt alone. [Original get rejection](route-get.log.gz) ·
[Original pair rejection](route-codecs.log.gz) ·
[Get proof](route-get-extended.log.gz) · [Put proof](put-only.log.gz)

The ordered audit compared 1,607,143 node rows and 113,751 symbol rows,
including specialization order. It matched 34 audited tables byte for
byte and reproduced the three known scratch or empty-index differences.
All 24 proof runs match checked IR, Wasm64 and the four warnings at
1, 4 and 8 jobs. Both receipts were applied in all 12 proof runs that
enabled them. Ordinary mode across the conformance and toolchain
corpus produced zero differences in 10,061 compiled outputs and
diagnostics against the previous generated compiler.
[Ordered audit](route-audit.log.gz) ·
[Ordinary-mode equivalence](ordinary-equivalence.json)

## Cold direct Wasm64 results

23 rotating rounds on CPUs 0–7, Clang 23.1.5, `-O0`, `--jobs 8`,
frozen Blot2 and stdlib, and no build cache or phase stats. All arms ran
the same binary. The pipeline uses live root inputs. The previous
pipeline uses parallel map construction and index encoding. The
combined join also reuses sorted choices and omits scratch maps and
the diagnostic hash scan.

| Arm | Wall median | Paired change vs ordinary | Wins of 23 | Resampled median interval |
| --- | ---: | ---: | ---: | ---: |
| Ordinary | 1,655 ms | | | |
| Previous parallel pipeline | 1,721 ms | +44.7 ms | 6 | +29.7 to +55.7 ms |
| Parallel pipeline with both receipts | 1,701 ms | +10.2 ms | 11 | −50.7 to +31.2 ms |
| Combined join with both receipts | 1,679 ms | +16.0 ms | 11 | −21.9 to +94.0 ms |

The paired change from the previous pipeline to the two
receipts is −45.8 ms with a resampled interval of −59.4 to −15.5 ms.
Every timed parallel run installed all three checkpoints. With both
receipts, median `prepare` worker time fell from 99.6 to 77.3 ms
and its packet fell from 8.56 to 6.84 MB. Packet readiness relative
to demand moved from 21.3 ms late to 2.7 ms early.
[Cold timings and proof](receipt-plain-summary.json) ·
[Raw timings](receipt-plain.json.gz) · [Raw trace](receipt-plain.log.gz)

A separate nine-round phase run put the pure-checking change at
−22.5 ms against the previous pipeline and −1.4 ms against ordinary
checking at the paired median. The latter resampled interval was
−12.6 to +9.8 ms. Lifetime analysis in that run varied by more than
the pure-checking change. All six sampled table sizes, resident
pages and huge-page counts matched at the final handoff after seam
restoration in a separate page probe. The get-only phase arm used the
plan derived from runs with both receipts and rejected its third
packet in every round. Use those rows as fallback evidence.
[Phase timings](receipt-phase-summary.json) · [Page probe](receipt-pages.log.gz)

## Root dependency timing

Three traced checked-IR runs measured the final `initOpen` root-list
write and its publication. The last write preceded publication by
9.0–9.5 µs, while `complete` waited 10.8–11.7 ms. The delay comes
before the list exists. In the same runs, `prepare` waited 8.3–18.7 ms
for the 38-row prefix from `complete`. At first demand, the producer
had written 15, 0 and 0 of those rows. The last write triggered
publication in each run. All three checkpoints installed and checked
IR matched in all three runs.
[Run 1](trace-init-root-1.log.gz) · [Run 2](trace-init-root-2.log.gz) ·
[Run 3](trace-init-root-3.log.gz)

A focused next experiment can trace which operations consume the
root lists and test whether a small independent slice can check
while the producer is still running. The observed waits bound what
this could save. Moving an already prompt publication has only
microseconds of headroom. The limited experiment would still use
workload-specific call and page choices.

The longer-term path is to publish eligible typed bodies with stable
specialization identities and dependency versions. The previous
profile found 649 ready repeated bodies covering 33 ms of exclusive
time before any publication costs. This estimate includes some work
now skipped by the two receipts. Reusing additional results across
specialization boundaries would require representing independently
allocated types, roots and effects and validating them at the ordered
join.

## Reproduce

Build `repeat-work.c` and `deferred-measure.py` from the exact inputs
in the [previous reproduction](../join-mapping/README.md#reproduce).
The source starts with SHA-256 `c29000428879`. Set `experiment` to
this directory and `tmp` to a scratch directory.

```sh
python3 "$experiment/route.py" "$tmp/repeat-work.c" "$tmp/route.c"
patch -s -o "$tmp/measure.py" "$tmp/deferred-measure.py" "$experiment/runner.patch"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/route.c" -lm -ldl -pthread -o "$tmp/goosew-route"
```

The route source SHA-256 starts with `5b5d6b8d74b2` and the measured
binary with `6d4fd1033efb`. From the frozen workload's `live-native`
directory, run

```sh
bash launch-mirror/check.sh "$tmp/goosew-route" "$tmp/measure.py" "$tmp/cold.json" \
    --launch 9854 --index-bounds --early-ownership --stream-call 1035240 \
    --stream-callee 1028544 --extra-alias --structural-keys --pooled-operation-keys \
    --capture-owner-spans --mapped-declarations --plain-output \
    --prepare-root-mode early --prepare-root-prefix --prepare-body-roots body-root-versions/bodies.txt \
    --prepare-copy-root --prepare-install --three-checkpoints --compose-capture-spans \
    --join-plan parallel --index-encode --restore-prepare-pages seam \
    --dual-hybrid-plan "$experiment/guarded.txt" --mirror-guards --mirror-pages --shard-mirror-copy \
    --compare-receipt-finalists --rounds 23
python3 "$experiment/analyze.py" "$tmp/cold.json" "$tmp/cold-summary.json"
```

For the phase screen use `guarded-both.txt`, omit `--plain-output`,
and select `--compare-codec-receipts --rounds 9 --no-proof`. For a
single-target proof use `--only install --output-kind ir
--require-sibling-application` and add `--sibling-peers 565106`
for `put` or `--sibling-peers 565615` for `get`.
The ordered audit uses `--only install --three-audit-prepare
--sibling-peers 565106,565615`.

Regenerate the two expanded guard plans using `extend-plan.py`.
Start with `../complete-prepare-continuation/guarded.txt`. Add
`route-access.log.gz` for `guarded-both.txt`, and both that trace
and `route-access-get.log.gz` for `guarded.txt`.

For the root dependency traces, apply `trace-init-root.py` to
`route.c` before compiling. Run the single-target proof command with
both tokens and add `--prepare-root-trace`.
