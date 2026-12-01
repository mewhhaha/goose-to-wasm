# Start Blot2's `complete` check independently at launch 9721

Starting both checks from the same guarded launch image moves
`complete` from **38.0 ms late to 13.4 ms early**. The installation
window ends **44.7 ms sooner** at the paired median than with one
worker checking both bodies. The two installations still replace
2,043 ordered body checks. The independent schedule takes 13.8 ms
longer at the paired cold median before page repair. Repeated cold
timings of the repaired variant are reported below.
[Streamed reference](../stream-adoption/README.md).

## Pass the roots at the actual call boundaries

The `initOpen` worker receives the single `dependency_payload`
root from the coordinator and checks the repeated producer under
its original empty view. It publishes the separate four-row
`states` list to the `complete` worker at `revision_inputs.init`
return. The second worker verifies each required earlier scope
and uses the list before entering `Snapshot.state`. Both workers
run ordinary checker code in separate writable mappings. Their
lookup and publication protocols retain the existing allocation
maps, specialization order, and ordered expansion accounting.

The first audit verifies all 39 tables and 1,455,202 checked
nodes. The second verifies 37 tables and 1,546,751 checked nodes
as well as the ordered root lists. An independent walk over the
second projection finds exact contents and order for all 151,575
node-root lists, 21,578 symbol-root lists, 4,872 effect lists and
1,066 return-root lists. The four forwarded rows and their
repeated allocations coalesce into the ordered root table. Raw
root storage IDs may differ.
[Initial audit](dual-first.log.gz) · [List comparison](ordered-lists.json).

## Guard both workers' pages

The streamed plan omits token-table page 13,623, which the separate
`complete` body reads. It passes `initOpen` and rejects `complete`
before applying any part of the second result. The ordinary
fallback produces the exact module and warnings. The independent
plan covers both worker stages across one, four, and eight jobs,
in both checked IR and Wasm runs. Switching the streamed arm to
that plan also exposes an omitted page in its return-root-list
table. The apples-to-apples scheduler comparison uses the union
of the streamed and independent inventories.
[First token-page rejection](file-first.log.gz) · [Installed-first fallback](dual-second-fallback.json) ·
[Page inventories](dual-inventory.log.gz) · [Independent plan](dual-pages.txt) ·
[Union plan](union-pages.txt).

The full guarded matrix passes the two ordered audits, including
an audit of `complete` after installing the first result. Each
actual install reproduces the pinned checked IR, Wasm, and four
warnings at one, four, and eight jobs. The compact-index variant
passes the same matrix. At an expansion limit of 12,617, only
`initOpen` installs. The second result is over budget and falls
back to ordinary checking, with the same error status and
byte-identical compiler diagnostics as ordinary mode.
[Guarded matrix](dual-guarded-proof.json) · [Compact-index matrix](index-proof.json) ·
[Expansion rejection](budget-boundary.log.gz) · [Diagnostic comparison](budget-check.json).
The candidate with its worker flags disabled matches the preceding
compiler in all 10,061 usual output and diagnostic comparisons.
[Ordinary equivalence](ordinary-equivalence.json).

## Compare the schedules

All series on this page use frozen Blot2 and stdlib inputs,
Clang 23.1.5 `-O2`, and direct Wasm64 `-O0 --jobs 8` on CPUs 0–7
of the Ryzen 7 7800X3D. Cold timing includes emission and uses no
compiler cache or Wasm runtime. Each series rotates the arms of
one executable. Each arm installs both its worker checkpoints in
all its timed runs and matches the Wasm and warning hashes, except
the explicitly rejected first plan comparison.

| Nine-round union-plan comparison | Window through `complete` return | Median `complete` readiness | Paired wall change vs ordinary |
|---|---:|---:|---:|
| Ordinary | 115.66 ms | | |
| Streamed worker | 153.74 ms | 37.96 ms late | +57.78 ms |
| Independent workers | 110.61 ms | 13.40 ms early | +35.80 ms |

Against the streamed worker, the independent pair reduces the
window by 44.68 ms, with a resampled interval of −47.51 to
−38.49 ms. It beats ordinary checking by 4.59 ms through the
same window in seven of nine pairs. The interval spans −11.52
to +0.77 ms. The full compile varies more. For example, lifetime
analysis is 35.15 ms slower at the paired median against ordinary
in this run and 0.29 ms faster in the publication screen below.
[Matched runs](union-phases.json) · [Phase summary](union-phases-summary.json) ·
[Initial comparison and guard rejection](paired-phases.log.gz).

Seven-round screens also compare earlier ownership publication,
compact index tails, concurrent index encoding, and alternate
snapshot plans. Compact indexes and cached bounds save 4.11 ms
through the second return compared with the independent control
at the paired median in the publication screen. The threaded
encoder and the earlier ownership and body publication paths
save little through that window. Requiring at least 256 writes
per snapshot window reduces the copied pages from 15,548 to
12,628 and saves 1.34 ms of staging at the per-arm medians.
The downstream window grows 3.90 ms at the paired median against
the full plan.
[Publication screen](publish-phases-summary.json) · [Plan screen](plan-phases-summary.json).

## Cold direct Wasm64

The 25-round repeat omits `--wasm-stats` for all three arms.
All 75 outputs match, and all 50 worker runs install both
results. Each arm's wall median and its within-round median
change answer different questions when host load varies.

| Cold arm | Wall median | Paired change vs ordinary | Wins of 25 | Resampled median interval |
|---|---:|---:|---:|---:|
| Ordinary | 1,581.57 ms | | | |
| Independent workers | 1,565.87 ms | +13.80 ms | 10 | −14.02 to +35.24 ms |
| Independent workers with compact indexes | 1,612.64 ms | +18.43 ms | 12 | −33.13 to +32.35 ms |

A repeatable cold speedup remains unproven. The full independent
candidate reaches the second join with `complete` already ready
by 13.55 ms at the median in this repeat. Its remaining median
join was about 15 ms in the union-plan profile.
[Cold runs](cold.json) · [Paired summary](cold-summary.json).

The compact indexes offer a small local saving. In the cold
repeat their measured checker window saves 2.26 ms relative to
the dense independent candidate, with an interval of −6.28 to
+0.23 ms. The main coordinator path still spends about 8.5 ms
preparing the guarded image and incurs roughly 13 ms more system
CPU through the second demand than ordinary checking in the
union series. Shortening that setup and join is more promising
than making an already-ready packet arrive earlier.

A larger change can share the immutable declaration and syntax
storage directly from construction and keep independent body
writes and allocations in private arenas. This would let both
workers skip the guarded image copy and avoid faulting pages
that the coordinator mutates. The existing read-only experiment
shares part of this input for one worker. Extending it to the
pair still needs explicit root versions and ordered adoption of
specializations and typed rows. The setup and system CPU times
above bound separate parts of the opportunity and do not predict
cold performance. [Read-only arena experiment](../readonly-checker-arena/README.md).

## Restore the coordinator's huge pages after both workers exit

At the return from `complete`, each of six measured tables
has 2 MiB less anonymous huge-page coverage than the ordinary
compiler. This is consistent across the five mapping pairs.
The tables hold nodes, types, symbols, saved syntax, effect-list
heads, and return-root heads. Either restoring the six launch
boundaries or collapsing all eligible windows in the six tables
returns the measured huge-page totals to the ordinary levels.
[Mapping control](page-trace.log.gz).

Nine rotating rounds compare both restore modes with ordinary
checking and the independent compiler using unmodified mappings.
Restoring six boundaries takes 1.23 ms at the median. Restoring
all 80 windows takes 1.36 ms. Compared with the independent
control, full restore changes lifetime analysis by −33.10 ms
at the paired median, with a resampled interval from −61.35
to +88.19 ms. The two restore modes produce the same measured
mapping totals and their timing intervals remain wide.
[Restore screen](restore-phases.json) · [Paired summary](restore-phases-summary.json) ·
[Boundary restore proof](restore-proof.json).

Both full restore output audits and the six installation
checks pass. Two plain cold series measure a paired change
of −7.49 ms and +0.89 ms, respectively. Across all 50 pairs,
full restore wins 27 and gives a median of **−2.78 ms**, with
a series-stratified interval of **−12.00 to +12.49 ms**.
All parallel runs install both checkpoints and match the pinned
Wasm64 and warnings. Restoring mapping coverage has no verified
cold gain at this scale.
[Full restore proof](restore-full-proof.json) · [First cold series](restore-cold.json) ·
[Independent repeat](restore-repeat.json) · [Combined summary](restore-combined-summary.json).

## Reproduce

Generate `stream-snapshot.c` and `measure-adoption.py` from
[the preceding experiment](../stream-adoption/README.md#reproduce).
Set `experiment` to this directory and `tmp` to scratch.

```sh
python3 "$experiment/independent.py" "$tmp/stream-snapshot.c" "$tmp/independent.c"
python3 "$experiment/dual-runner.py" "$tmp/measure-adoption.py" "$tmp/measure-independent.py"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/independent.c" -lm -ldl -pthread \
  -o "$tmp/goosew-independent"
```

The C SHA-256 starts with `58e72eda9aa8` and the executable with
`3d49a332d1ac`. Run the new runner with the same shared options,
frozen inputs, utility module, and affinity as the preceding
experiment. Add the independent-worker options below. Use
`--compare-dual` in place of `--dual` to compare with the
streamed candidate under the same union plan.

```sh
--dual --expansion-ledger --root-audit --root-input 9276:1020802:1020760 \
  --root-scope 4817:362578,9276:1021135,9276:1020712,9276:1020802
```

- Use `--only trial --dump-dependencies DIR --plain-output` for
  the inherited-image audit and run the previous
  [list comparison](../../../2026-11-30/parallel-typechecking/independent-checkpoints/dependencies.py)
  on `DIR`.
- Collect pages with `--stream-inventory --rounds 0 --plain-output`.
  Run `plan.py TRACE PLAN ../compile-predecessor/replica-plan.py`.
  Add `--streamed-trace ../stream-adoption/inventory-checked.log.gz`
  for the union plan or `--write-threshold 128` or `256` for the
  narrower independent plans.
- Add `--stream-snapshot file --stream-plan PLAN --first-join writers`
  to use the guarded configuration. At the old streamed plan,
  `--only install --expect-second-guard-reject --plain-output`
  exercises the guarded fallback after the first result.
- Use the union plan with `--compare-dual --profile-parts
  --serial-spans --prefix-trace --rounds 9 --no-proof` for the
  matched schedule screen.
- The independent plan publication screen adds `--compare-index-bounds
  --compare-index-encode --compare-early-ownership --compare-body-publication
  --profile-parts --serial-spans --rounds 7 --no-proof`. The
  snapshot screen adds `--compare-stream-plan hot-128.txt
  --compare-stream-plan hot-256.txt --profile-parts --serial-spans
  --prefix-trace --rounds 7 --no-proof`.
- The independent plan cold series adds `--compare-index-bounds
  --plain-output --rounds 25 --no-proof`. Use `--rounds 0
  --plain-output` for the proof, and add `--index-bounds` to that
  command for the compact-index proof.
- Use `--expansion-limit 12617 --plain-output --rounds 1 --no-proof`
  for the failure comparison and run `check-budget.py REPORT PROOF`.
  Summarize successful timing series with
  [phase-summary.py](../stream-adoption/phase-summary.py).

To test mapping repair, apply `restore.py` to `independent.c`
and `restore-runner.py` to `measure-independent.py`. Use the
same compiler flags for `restore.c`. Its SHA-256 begins with
`c501ebdc7f97` and the executable with `0a898e798fa7`.
Use the independent page plan. The mapping control uses
`--data-pages --phase-stats --serial-spans --rounds 5 --no-proof`.
Add `--compare-terminal-restore --data-pages --profile-parts
--serial-spans --rounds 9 --no-proof` for the restore screen.
Use `--restore-prepare-pages seam --plain-output --rounds 0`
for the six-boundary output proof.

Use `--restore-prepare-pages full --plain-output --rounds 0`
for the full restore proof. Replace `--rounds 0` with `--rounds 25
--no-proof` for each plain repeat. Use the existing
[series-stratified summary](../body-index-publish/repeat-summary.py)
with gzip-compressed copies of the two cold reports.
