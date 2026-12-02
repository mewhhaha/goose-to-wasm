# Check Blot2 member requirements from the first worker's snapshot

The full `validateMemberRequirements` body finishes 25–28 ms after
ordered demand when checked from the existing first worker's snapshot.
Three bodies inside it finish 7.6–11.3 ms before their own demand at the
median. Their ordered specialization keys match in the sampled traces,
and those three bodies account for about 8 ms of ordered checking.
The experiment leaves their work on the coordinator and establishes
no cold speedup.

The [ordered trace](../ordered-alias-scans/remaining-bodies.json) put
28.61 ms of checking inside `validateMemberRequirements`, with demand
28.18 ms after the first launch. That made it a larger target than the
joins. This probe forks one observer from inside the existing compile
worker after it has set up its inherited views. The observer checks
against its own copy of the checker before that worker binds shared
append tables. The compile worker publishes its normal result before
reaping the observer. The coordinator consumes the same four results
as in the [prepared node mirror experiment](../prepared-node-mirror/README.md).
[Probe](observe.c) · [Generator](build.py) · [Runner](runner.py).

## Large cuts repeat earlier checking

Five rotating rounds compare the existing four-packet path with four
observers from the same dense first-worker snapshot. Each run invokes
the same Clang 23.1.5 `-O2` executable on CPUs 0–7 of the Ryzen 7
7800X3D and compiles frozen Blot2 and stdlib to direct Wasm64
`-O0 --jobs 8` with no compiler cache. All 25 builds install four
results and match Wasm and warning hashes.

| Observer's work | Observer median | Finish after ordered demand | Specializations added inside `validateMemberRequirements` |
| --- | ---: | ---: | ---: |
| `validateMemberRequirements` | 64.01 ms | 25.07 ms | 611 |
| `annotationBody` then `validateMemberRequirements` | 64.30 ms | 26.37 ms | 359 |
| `effectHeaders` then `validateMemberRequirements` | 66.45 ms | 27.87 ms | 353 |
| Three selected bodies in their ordered sequence | 66.69 ms | First body 10.27 ms late | |

Ordered checking adds 322 specializations inside
`validateMemberRequirements`. The two explicit preludes reduce later
specialization work, but both create more specializations than their
ordered counterparts. The first call in the direct three-body sequence,
`inferScheduledGlobal`, pulls in a large dependency frontier. It adds
1,707 check frames and 611 specializations where the ordered call adds
38 frames and 13 specializations. The previous call context matters
even for a small requested body.

The nested fork itself takes 0.76–0.97 ms at the mode medians.
The original compile packet gives up 2.0–10.7 ms of its lead at the
paired medians and still arrives early. Paired cold wall changes
range from −15.33 ms to +37.50 ms across modes. All modes do the
original ordered checks and wall readings vary across rounds.
[Timing runs](shared-member-timing.json) · [Trace](shared-member-timing.log.gz).

## Three bodies have useful lead in context

Across each of the three enclosing-body strategies, all 15 timings
for each selected body finish before that body's demand. The table
gives the range of medians across the three strategies.

| Body | Ordered checking | Ready before demand | Appended specialization keys |
| --- | ---: | ---: | ---: |
| `inferScheduledGlobal` | 1.64–1.73 ms | 9.43–11.30 ms | 13 |
| `lambdaExpression` | 3.56–3.82 ms | 7.79–9.38 ms | 9 |
| `providerBlock` | 2.17–2.23 ms | 7.59–10.90 ms | 24 |

Separate one-run traces for each dense mode compare declaration kind
and token, binding count, and the raw checker binding hash for every
appended specialization in order. All 46 projected keys match for
each enclosing-body strategy. The direct three-body run also matches
the keys for its last two bodies, but adds four extra frames inside
`lambdaExpression`. These checks cover specialization key order.
A result installer still needs to verify reads and compare or relocate
the other checked rows and effects.
[Key samples and timings](summary.json) ·
[Direct key trace](shared-member-keys-dense-direct.log.gz) ·
[Three-body key trace](shared-member-keys-dense-leaves.log.gz).

Four smoke runs reuse the ordinary sparse first-worker mirror. Every
observer hits a different omitted node page on table 4 and exits
through its guard. The original packets, Wasm bytes and warnings
match across these smokes and the four dense key traces.
[Sparse direct](shared-member-sparse-direct.json) ·
[Sparse annotation](shared-member-sparse-annotation.json) ·
[Sparse headers](shared-member-sparse-headers.json) ·
[Sparse three-body](shared-member-keys-sparse-leaves.json).

## Extend the sparse mirror

A dense census guards the original table ranges and records each
page the direct observer touches. It observes 10,360 pages in the
tracked tables, of which 5,587 are absent from the first mirror's
keep ranges. Aligning the accesses adds 7,125 pages to the plan.
A guarded run with the extended plan reaches all three selected
bodies and reproduces all 46 specialization keys. The census uses
page faults for coverage and its timings are excluded from the
performance comparison.
[Access census](shared-member-page-census.log.gz) ·
[Page counts](member-mirror.json) · [Extended plan](member-mirror.txt) ·
[Key trace](shared-member-extended-keys.log.gz).

Seven alternating rounds compare the extended mirror and direct
observer with the original sparse mirror and no observer. The
extended path copies 26.75 MiB more at the paired median and adds
3.33 ms to first-mirror staging. Pure checking increases by 5.85 ms
at the paired median. Cold wall time changes by −0.82 ms at the paired
median, with individual differences from −42.08 to +132.48 ms.
All 14 runs install the existing four packets and match Wasm and
warnings.

| Body | Ready before demand | Arrived before demand |
| --- | ---: | ---: |
| `inferScheduledGlobal` | 2.91 ms | 7 of 7 |
| `lambdaExpression` | −1.55 ms | 2 of 7 |
| `providerBlock` | −1.79 ms | 2 of 7 |

The only consistently early body accounts for about 1.7 ms of ordered
checking, below the 3.33 ms of extra staging. Porting the previous
[three-body installer](../../../2026-12-01/parallel-typechecking/check-engine-worker-install/README.md)
to this mirror would add relocation and guard work. An incremental
alternative is to publish the prerequisite effects from the existing
ordered traversal and use a later cut for individual bodies. The
budget for that cut is a few milliseconds, so the first test is
whether it leaves enough lead for a live result to arrive and install.
[Sparse timing series](shared-member-extended-timing.json) ·
[Trace](shared-member-extended-timing.log.gz).

The larger opportunity is to pass workers the semantic inputs that
the ordered traversal discovers, including resolved callees, captures
and specialization keys, and let them resume statement ranges using
local allocation IDs. The coordinator can commit results in order
after validating those inputs. That needs explicit suspension states
for effectful calls and a relocation contract for results. The payoff
to measure is whether those states let several large bodies check
independently without the roughly 64 ms of front-loaded work measured
here.

## Reproduce

Generate `prepared-view.c` and `measure-prepared-view.py` from the
[prepared node mirror](../prepared-node-mirror/README.md#reproduce).
Use commit `b81c23c` for the first timing and key series.

```sh
python3 "$probe/build.py" "$tmp/prepared-view.c" "$probe/observe.c" "$tmp/shared-member-keys.c"
python3 "$probe/runner.py" "$tmp/measure-prepared-view.py" "$tmp/measure-shared-member.py"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/shared-member-keys.c" -lm -ldl -o "$tmp/goosew-dispatch-shared-member-keys"
```

The generated C hash begins `2bed54091be6` and the executable hash
begins `ecbe34022bec`. Use the prepared mirror's inputs, launcher,
node-only plan and comparison flags. Add `--compare-node-image huge
--compare-member-observers --member-dense --phase-stats --rounds 5
--no-proof` for the rotating runs.

For one mode, use `--only install --pack-split --only-jobs 8
--output-kind wasm --stream-snapshot file --pair-image huge` with
the same node-only plan and `GOOSE_FIRST_MEMBER_PROBE` set to
`direct`, `annotation`, `headers`, or `leaves`. Keep
`--member-dense` for dense runs and set `GOOSE_FIRST_MEMBER_KEYS=1`
for specialization key traces. Run `summarize.py` on the JSON reports
beside their compressed traces.

For the census and extended-mirror series, generate the binary from
the current `observe.c` and the runner from the current `runner.py`.
The generated C hash begins `587f952c7a06` and the executable hash
begins `0a300e0feb64`.

- Run the dense direct smoke with `GOOSE_FIRST_MEMBER_CENSUS` pointing
  to the original [worker mirror](../private-node-links/worker-mirror.txt).
- Run `extend-plan.py ORIGINAL_PLAN CENSUS_LOG NEW_PLAN` to recreate
  the extended mirror.
- For the key check, use the direct smoke with
  `--member-mirror NEW_PLAN` in place of `--member-dense`.
- For the timing series, use the original rotating command with
  `--compare-member-mirror --member-mirror NEW_PLAN --rounds 7` in place
  of `--compare-member-observers --member-dense --rounds 5`.
