# Reduce ownership work at the Blot2 checker joins

Reuse the sorted event keys from accepted checkpoints, build
independent ID maps in parallel, and omit maps for scratch state
that the coordinator does not install. The combined experiment
reduces measured third-join ownership work from 5.5 to 1.8 ms.
It retains ordered specialization and exact checked output.

This continues the [three-checkpoint experiment](../three-checkpoints/README.md)
with frozen Blot2 and stdlib, on CPUs 0–7. Timings use a single
Clang 23.1.5 binary per comparison, direct Wasm64, `-O0`, and
`--jobs 8` without a build cache. The existing pinned root
prediction and targeted huge-page restoration stay enabled
in the first two comparisons.

## Join changes and verification

- The accepted `initOpen` and `complete` tapes keep their sorted
  ownership choices. Each new worker sorts its choices once before
  matching them against the coordinator and the retained tapes.
  Matching still declines ambiguous key groups.
- Each worker in the map builder owns a separate table domain.
  Maps for the largest append ranges start first. The coordinator
  joins the builders before relocating any rows. One compiler job
  continues to build maps on the coordinator.
- The compact arm leaves out integer and interval working maps and
  the raw need-edge map. Edge installation already rebuilds edges
  from frames. The arm leaves the diagnostic hash scan available
  under `--join-map-trace`.

All 19 retained domain digests agree at each join. The combined ordered
audit matches all node and symbol rows, including specialization order,
and 34 of 37 audited tables byte for byte. The remaining comparisons
report the two existing empty index tails and one scratch row.
[Reference audit](join-audit-base.log.gz) · [Combined audit](join-audit-all.log.gz)

## Phase screen

Seven rotating rounds with phase stats compare each change in the same
binary. The third-join total includes event matching, map construction
and diagnostic hashing. The packet can still arrive after this work.

| Join plan | Third-join total | Third-join matching | Third-join map construction |
| --- | ---: | ---: | ---: |
| Previous join | 5.49 ms | 1.75 ms | 3.30 ms |
| Reuse sorted choices | 4.49 ms | 0.68 ms | 3.29 ms |
| Parallel map domains | 3.44 ms | 1.79 ms | 1.13 ms |
| Omit scratch maps and hash scan | 4.61 ms | 1.69 ms | 2.93 ms |
| Combined | 1.80 ms | 0.69 ms | 1.01 ms |

The sum of the three per-join medians falls from 9.68 to 3.79 ms
with the combined changes. The worker packet still becomes ready
about 6 ms after the final call's demand at the combined median.
Some earlier mapping work had filled that interval while the packet
was being encoded.
[Phase screen](join-screen-summary.json) · [Timing trace](join-screen.log.gz)

## Cold checks

Nineteen plain rounds compared the prior join with parallel maps and
parallel index encoding, using the combined maps as a separate arm.
All 24 proof runs match checked IR, Wasm64 and warning hashes at
1, 4 and 8 jobs.

| Configuration | Paired cold change vs ordinary | Wins of 19 |
| --- | ---: | ---: |
| Previous join | −8.4 ms | 11 |
| Parallel maps and index encoding | −11.4 ms | 11 |
| Combined maps and index encoding | +9.4 ms | 8 |

The middle arm ranged from −24.5 to +22.2 ms under resampling
and was 35.0 ms faster at the paired median against the previous
join. The interval for that direct comparison still includes zero.
[Plain results and proof](join-plain-summary.json) · [Raw timings](join-plain.json.gz)

The 25-round repeat fixes parallel maps and index encoding and
compares live inputs with the workload-specific prediction.
Ordinary checking is the reference in both rows.

| Input | Paired cold change | Wins of 25 | Resampled median interval |
| --- | ---: | ---: | ---: |
| Live | +12.7 ms | 10 | −12.6 to +36.0 ms |
| Predicted | −5.2 ms | 13 | −27.1 to +34.8 ms |

All 18 additional proof rows match. The repeat is consistent with
a small predicted gain, and its range covers no gain or a regression.
The live path has a 21.4 ms median final packet delay in this series,
compared with 6.2 ms for the predicted path.
[Live repeat and proof](join-live-repeat-summary.json)

## Proceed with live root inputs

An append can check for duplicates against the available root list and
temporarily defer the unknown older tail. The experiment keeps the
row IDs reserved, verifies that pending additions are disjoint from
the arriving list, and links the tail at the first full-list read.
The actual first use in Blot2 body `1362494` needs the list before
any such addition. Both traces recorded zero pending additions.
Checked IR matches, and the wait remains on the critical path.
[Live wait](roots-wait.log.gz) · [Deferred additions](roots-defer.log.gz) · [Ordered audit](roots-defer-audit.log.gz)

## Work already checked by the complete worker

Three separate attribution traces measure elapsed body time with
nested body intervals subtracted. Of 1,559 bodies in the `prepare`
worker, 912 match a body in the installed `complete` tape. They
account for 52.8 ms of exclusive body time at the median. In each
trace, filtering to bodies whose `complete` check had already
returned before `prepare` entered the same body leaves a median
649 bodies and 33.1 ms. This is a ceiling for one form of reuse
before publishing, validating and applying the earlier results.

`options` in `revision_inputs.goose` is the largest repeat at
about 10.7 ms exclusive, but the prior worker finishes it about
12.3 ms after demand. Candidate work with usable deadlines
includes the `put` and `get` bodies in `project_packet_codecs.goose`
and `get` in `project_packet_contexts.goose`. The latter already
uses shared function ID `325700`. Its complete subtree took a
median 13.3 ms in `prepare`, and the earlier worker finished it a
median 2.9 ms before demand. These are elapsed times. The subtree
is a concrete candidate for testing the cost and validity of an
early callee result before extending reuse to generated specializations.
[Body timing and readiness](repeat-work-summary.json)

A narrow receipt for a ready callee could test whether its exact
read context and typed results carry into the consumer. It requires
an ordered fallback and enough state to validate its allocations
and effects. The larger change is to publish eligible typed bodies
as they finish, giving the consumer stable identities and explicit
dependency versions. That would address the roughly 33 ms measured
above and avoid needing to reconcile the whole branch at every call.

## Reproduce

Start with the exact `restore-seams.c` from the
[three-checkpoint reproduction](../three-checkpoints/README.md#reproduce),
SHA-256 beginning `ac79be15d781`, and its `restore-measure.py`.
Use `experiment` for this report directory and `tmp` for scratch.

```sh
python3 "$experiment/join.py" "$tmp/restore-seams.c" "$tmp/join.c"
python3 "$experiment/defer-adds.py" "$tmp/join.c" "$tmp/defer-adds.c"
python3 "$experiment/repeat-work.py" "$tmp/defer-adds.c" "$tmp/repeat-work.c"
patch -s -o "$tmp/join-measure.py" "$tmp/restore-measure.py" "$experiment/runner.patch"
patch -s -o "$tmp/deferred-measure.py" "$tmp/join-measure.py" "$experiment/deferred-runner.patch"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/defer-adds.c" -lm -ldl -pthread -o "$tmp/goosew"
```

From the frozen workload's `live-native` directory, use the same
`guarded.txt` as `guarded`. The uninstrumented repeat uses

```sh
bash launch-mirror/check.sh "$tmp/goosew" "$tmp/deferred-measure.py" "$tmp/repeat.json" \
    --launch 9854 --index-bounds --early-ownership --stream-call 1035240 \
    --stream-callee 1028544 --extra-alias --structural-keys --pooled-operation-keys \
    --capture-owner-spans --mapped-declarations --plain-output \
    --prepare-root-mode early --prepare-root-prefix --prepare-body-roots body-root-versions/bodies.txt \
    --prepare-copy-root --prepare-install --three-checkpoints --compose-capture-spans \
    --restore-prepare-pages seam --compare-selected-live \
    --dual-hybrid-plan "$guarded" --mirror-guards --mirror-pages --shard-mirror-copy --rounds 25
python3 "$experiment/analyze.py" "$tmp/repeat.json" "$tmp/repeat-summary.json"
```

- For the phase screen, build `join.c` and use `join-measure.py`.
  Replace the comparison with `--compare-joins --predict-prepare-prefix
  --rounds 7 --no-proof` and omit `--plain-output`.
- For the initial plain comparison, use
  `--compare-selected-joins --predict-prepare-prefix --rounds 19`.
- For the ordered third-join audit, substitute `--only install
  --three-audit-prepare --join-plan all --join-map-trace`, keeping
  `--predict-prepare-prefix` to match the first reference.
- For deferred additions, run `--only install --output-kind ir
  --join-plan all --defer-root-adds` with live inputs.
- For body attribution, build `repeat-work.c` and use `--only install
  --join-plan parallel --predict-prepare-prefix --index-encode
  --profile-overlap` in three isolated runs. Pass their compressed
  traces to `analyze-repeat-work.py`.
