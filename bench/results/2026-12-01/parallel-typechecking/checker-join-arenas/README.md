# Reduce Blot2's snapshot and scope join work

The current three-checkpoint checker can start the early helper from
the guarded worker image. It can also retain scope-name hashes for
stable tokens and borrow the file-backed scratch windows instead
of copying them at launch. All experiments use the same frozen
Blot2 and standard library as the
[early body check](../early-group-checks/README.md).

## Isolate the helper

The earlier held-process control added 6–7 ms through the first
checkpoint when an extra process kept the launch snapshot alive.
The isolated variant stages the regular guarded worker image
first. The helper maps those windows in its private address space.
It then publishes its three root inputs and checks `collectBatch`
using the same validation at the ordered join.

The initial run mapped the helper's image in 1.91 ms and
installed all three checkpoints, with the expected Wasm and
warnings. The runner originally counted only the three checking
workers' guard markers. The updated runner expects the helper's
fourth marker when it sees the helper-image record.

All 28 comparisons in a seven-round screen preserved the output
and expected checkpoints. Relative to the early check using
the inherited snapshot, the isolated helper's paired change
through the first join was inconclusive. The `collectBatch`
receipt still arrived a median 29.9 ms before its demand.
The screen ran during heavy host contention, with individual
cold timings over 3 seconds. Its cold deltas leave the
isolation gain unresolved.
[Isolation screen](mirror-screen-summary.json) · [Raw timings](mirror-screen.json)

## Minimize scope-name relocation

The three joins spend about 3.1 ms in scope rows in the phase
screen. The ordinary relocation checks the name of each local
in a scope's four-entry name cache. When the packet has no
inherited token mutations, a token from the shared prefix has
the same spelling hash and intern column. The shortcut reads
the symbol's name token and skips the redundant token lookup
and rewrite. The shortcut bounds its fast symbol lookup by
the first worker-side change to a symbol's name token. Tokens
outside the certified prefix still take the existing path.

A separate scope writer performs only byte updates in the
reserved scope table. It starts after token and symbol
publication. The coordinator joins the writer before updating
the scope counts or rebuilding indexes. Both variants keep
the conflict and relocation checks.

All 35 scoped profiling runs matched the Wasm and warnings.
The paired results below compare with the current keyed-replay
path. Scope time includes its thread launch and any wait.

| Scope change | Coordinator scope time | Total time across the joins |
| --- | ---: | ---: |
| Stable names | −1.31 ms | +0.48 ms |
| Separate writer | −2.80 ms | −0.67 ms |
| Both | −3.04 ms | +1.74 ms |

Every variant cuts the measured scope interval in all seven
pairs. The total join intervals all cross zero. The final
comparison uses the stable-name path to avoid adding another
thread for this amount of work.
[Scope timings](scopes-screen-summary.json) · [Scope trace](scopes-screen.log.gz)

## Compare fully backed and scratch-backed windows

The current plan covers ten arrays. The additional allocator slots
come from the live slot trace and the generated checker initializer.
The fully backed variant shares an immutable read view for each
worker while retaining a private writable mapping in every
process. On the first run it eliminated the launch copy and
borrowed 14 ranges totaling 182.5 MB. All three checkpoints
installed with matching hashes. The runner originally expected
a copy marker even on the no-copy path. The correction validates
the borrow marker in that mode.
[Slot trace](current-arena-slots.log.gz) · [Fully backed smoke](backed-smoke.log.gz)

The seven-round instrumentation screen sees a 0.22 ms median
snapshot setup on the fully backed replay path, compared with
11.48 ms on the copied path. Time through the first join
changes from 92.58 to 86.01 ms at the per-arm medians.
The fully backed replay has higher median lifetime-analysis
time and a higher cold median than either control in that
series. Concurrent host work varies across the runs, so
these rows do not attribute the entire lifetime difference
to the mapping change. They support testing a narrower
layout that retains the durable tables' existing mappings.
[Full backing screen](layout-screen-summary.json) · [Phase trace](layout-screen.log.gz)

The partial variant borrows only seven checker scratch tables.
Nodes, types, and symbols keep the copied-worker configuration.
Each borrowed range retains its immutable backing for change
tracking and requires no extra guard view. Overlapping readers
use the same snapshot bytes as before. The first run borrowed
nine ranges totaling 92.9 MB and copied 10,182 pages, down from
15,106 in the guarded replay plan.
[Partial backing smoke](scratch-smoke.log.gz) · [Scratch allocation plan](scratch-only.txt)

## Remeasure cold Blot2

The final comparison rotates four modes of the same Clang
23.1.5 executable at eight jobs and on CPUs 0–7 of an AMD Ryzen
7 7800X3D. A fresh process emits direct Wasm64 at `-O0` with
no compiler cache. All 100 runs match the Wasm and warning hashes.
The three replay modes install all three checkpoints in every
round. The scratch-backed mode also uses the stable-scope shortcut.

| Mode | Cold median | Snapshot setup median |
| --- | ---: | ---: |
| Ordinary checker | 1,746.4 ms | |
| Keyed replay | 1,748.2 ms | 9.76 ms |
| Keyed replay with stable scope names | 1,753.3 ms | 10.10 ms |
| Stable scope names and backed scratch | 1,769.6 ms | 6.89 ms |

Scratch backing saves 3.00 ms of setup versus the same checker
with stable scope names and copied windows (95% resampled median
interval −3.73 to −2.21 ms). Time through the first join changes
by −2.57 ms (−9.92 to +1.71 ms). Against ordinary checking, the
paired cold change is +27.32 ms (−17.73 to +97.42 ms, 10 wins
in 25). It is +27.25 ms against the current keyed-replay
baseline (−8.30 to +92.81 ms). This series does not establish
a cold speedup.
[Cold summary](scratch-cold-summary.json) · [Raw timings](scratch-cold.json)

In the separate seven-round phase series, stable names save
1.43 ms of scope time at the paired median versus keyed replay.
With both modes using stable names, scratch backing adds 2.54 ms
over the three joins (interval +0.30 to +4.62 ms). The
nonnegative-fact rows and specialization index each add
roughly 0.5 ms. Pure checking changes by −1.03 ms versus the
copied stable-scope path (−3.47 to +18.16 ms).

A separate mapping trace records the same anonymous huge-page
totals as copied replay for the live node, type, symbol,
and saved syntax tables after the final join. The two
file-backed effect and return-root list tables each have
8 MiB of anonymous huge pages at that boundary, compared with
28 MiB in the copied stable-scope path. This shows where the
layout differs in that sample. It does not isolate a causal
effect on lifetime analysis.
[Phase summary](scratch-phases-summary.json) · [Mapping trace](scratch-pages.log.gz)

## Verify ordered state

All 24 Wasm64 and checked IR comparisons match the reference
at 1, 4 and 8 jobs. Each candidate uses its intended mapping
and installs all three checkpoints. The scratch-backed
terminal audit replays all 19 selected bodies and compares
1,607,143 node rows, 113,751 symbol rows, ordered specializations,
and 37 checker-state tables. The node, symbol, and specialization
rows match. Thirty-four of the 37 additional tables match byte
for byte. The previous scratch flow row and two unused index
tails account for the differences. With the opt-in flags
disabled, all 10,061 usual output and diagnostic comparisons
match the preceding executable.
[Output proof](scratch-proof-summary.json) · [Ordered audit](scratch-audit.log.gz) ·
[Ordinary equivalence](ordinary-equivalence.json)

## Where to move work next

The stable-scope shortcut is a small, verified reduction in
join work. Extending it to other tables requires checking
the particular identity and prefix invariants of those rows.
Its measured scope benefit is roughly 1.3–1.4 ms across all three
joins. The window savings from scratch backing largely return
as coordinator work at adoption.

A larger experiment is to reserve and record owner-local
allocation spans at the first two call boundaries. Workers
could publish relocation plans for their own spans while the
coordinator checks independent bodies. The join would still
resolve and validate references whose owners overlap. This
requires separating allocation records from the current shared
arena images and proving exact canonical specialization and
diagnostic order. Current phase traces put around 33 ms in
all three joins. That is a ceiling for savings from removing
ordered join work in this configuration.

## Reproduce

Use the [early-group C and runner](../early-group-checks/README.md#reproduce)
and the same frozen inputs and launch flags. The input C SHA-256
begins with `9019363abafa`. Set `experiment` to this report
directory and `tmp` to scratch.

```sh
python3 "$experiment/isolate-helper.py" "$tmp/accept.c" "$tmp/isolate.c"
python3 "$experiment/scopes.py" "$tmp/isolate.c" "$tmp/scopes.c"
python3 "$experiment/../arena-backing/slots.py" "$tmp/scopes.c" "$tmp/scout.c"
python3 "$experiment/back-arenas.py" "$tmp/scout.c" "$tmp/backed.c"
python3 "$experiment/borrow-scratch.py" "$tmp/backed.c" "$tmp/scratch.c"
for source in isolate scout backed scratch; do
    clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/$source.c" -lm -ldl -pthread \
        -o "$tmp/goosew-$source"
done
```

The generated source hashes for those four binaries begin with
`41720ec0c8e4`, `746a3cb3a810`, `b42a5c3875a7`, and
`64c5929f2f74`. The final Clang 23.1.5 binary begins with
`92b772a694b8`.

```sh
python3 "$experiment/isolated-runner.py" "$tmp/group-measure.py" "$tmp/mirror-measure.py"
python3 "$experiment/scopes-runner.py" "$tmp/mirror-measure.py" "$tmp/scopes-measure.py"
python3 "$experiment/layout-runner.py" "$tmp/scopes-measure.py" "$tmp/layout-measure.py"
python3 "$experiment/scratch-runner.py" "$tmp/layout-measure.py" "$tmp/scratch-measure.py"
```

Add the comparison options below to the
[early-group timing command](../early-group-checks/README.md#reproduce)
with the corresponding compiler and runner. Keep the listed guard
plan, 19-body replay selection, and sibling tokens.

- Use the isolate compiler and mirror runner with
  `--compare-isolated-group --rounds 7 --no-proof --phase-stats --merge-profile`
  for the helper screen.
- Use the scout compiler and scopes runner with
  `--scope-variants stable writer both --rounds 7 --no-proof --phase-stats --merge-profile`
  for the scope screen.
- Use the backed compiler and layout runner with
  `--layout-variants backed isolated isolated-backed combined --rounds 7
  --no-proof --phase-stats --merge-profile` for the layout screen.
- Use the scratch compiler and scratch runner with
  `--layout-variants stable scratch-stable --scratch-arena-plan PATH`.
  Set `PATH` to `scratch-only.txt` in this report. Use
  `--rounds 25 --no-proof` for cold, `--rounds 0` for the proof
  matrix, and `--rounds 7 --no-proof --phase-stats --merge-profile`
  for separately instrumented timing. Add `--data-pages` and use
  one round for the separate mapping trace.
- For the terminal audit, use the same scratch compiler and guard
  plan. Keep the prior `--only install --reverse-replay install`
  command with the 19-receipt set, and add `--arena --arena-plan PATH
  --expect-arena-copy --three-audit-prepare`. Set
  `GOOSE_JOIN_BORROW_SCRATCH=1` and `GOOSE_JOIN_STABLE_SCOPE_NAMES=1`
  in the environment. This audit deliberately aborts after recording
  the comparison.
- Apply `../arena-backing/slots-run.py` to the corresponding runner
  to reproduce the allocator slot scout with `--only install`.

Run `analyze.py ../batched-replay/batch-evaluate.py REPORT SUMMARY`
on each comparison with its adjacent compressed log.
For the final cold and phase summaries, also pass
`--baseline install-replay-scratch-keyed-scopes-stable`.
