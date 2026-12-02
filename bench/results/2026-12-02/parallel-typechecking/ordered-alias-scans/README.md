# Reduce ordered install work for four Blot2 workers

The [prepared node mirror](../prepared-node-mirror/README.md) left
the four-worker compiler 5.37 ms behind the ordered compiler at the
paired cold median. Its phase trace spends 11.39 ms in node projection
setup, 10.30 ms accepting ownership, and 3.08 ms applying nonnegative
facts in the coordinator across the four installs. The first join
also spends 2.60 ms applying scope rows. Some of these phases already
overlap with worker threads. Their total is an upper bound on the
work these changes could remove from the critical path.

## Measure alias scanning and scope publication

The alias census separates the work that builds the canonical ID maps.
Declaration, scope, and rewritten-node alias passes consume 4.13 ms
at the median across the four joins. They inspect compact node mutation
records. Knowing the recorded field mask and the canonical map's live
length can rule out a mutation before loading its ordered node.

The initial variant checks the packet field first and passes survivors
through the existing decoder. It adds 1.42 ms across the alias passes
at the paired median, with a resampled interval of 1.17 to 1.51 ms
slower. The extra pass over surviving fields costs more than skipping
the irrelevant coordinator reads saves. The scope-writer arm uses the
existing helper for the first join. It reduces serial scope publication
from 2.63 ms to about 0.02 ms in the scope row timing. The helper is
joined before scope counting. The full pure-check change is +0.15 ms,
with an interval of −1.01 to +3.38 ms against the same-binary worker
control. All 35 outputs and warnings match and all 28 parallel runs
install all four results.
[Profile generator](scan.py) · [First census](ordered-scope-census.json) · [Trace](ordered-scope-census.log.gz).

## Decode once and give the existing writer another table

The revised decoder reads the changed symbol or scope at its offset
within each compact record. It obtains the node kind and token from
the same record when present. It still runs the original declaration
and lexical-scope checks and visits candidate records in their original
order. The rewrite pass uses the existing selective link reader.

The nonnegative-facts table only reads finalized alias maps and writes
its own indexed rows. The coordinator reserves its destination before
the concurrent writer starts. The writer applies those rows using the
existing installer, and the same join ensures completion before the
published checker state can be read.
[Single-pass decoder](decode.py) · [Facts writer](facts.py) · [Runner](runner.py).

In seven rounds with the second executable, all 42 outputs match
and all 35 worker builds install four packets. The field-specific
decoder still adds 1.03 ms to the alias passes at the paired median,
with an interval of 0.88 to 1.22 ms slower. The scope writer saves
1.03 ms at the first join in all seven pairs. The facts writer moves
2.94 ms of table application off the coordinator, and the first
join is 1.10 ms shorter at the paired median. The facts writer's
first-join interval spans −1.46 to +0.12 ms. Its change over the
whole pure-check phase is +1.04 ms with an interval spanning both
directions. The helper work and waits matter more than the removed
serial table timings alone.
[Second census](ordered-join-writers-census.json) · [Trace](ordered-join-writers-census.log.gz).

## Cold direct Wasm64

A separate series rotates five modes in one Clang 23.1.5 `-O2`
binary over 25 rounds. It compiles the frozen workload to direct
Wasm64 at `-O0 --jobs 8` on CPUs 0–7 of the Ryzen 7 7800X3D.
All 125 builds match the pinned output and diagnostics. All 100
worker builds install four results.

| Mode | Wall median | Paired wall change vs ordered | Paired compilation join change vs prepared image |
| --- | ---: | ---: | ---: |
| Ordered | 1,499.83 ms | | |
| Prepared image | 1,509.92 ms | +5.06 ms | |
| First scope writer | 1,512.56 ms | +6.76 ms | −1.30 ms |
| Facts writer | 1,507.17 ms | +12.42 ms | −0.85 ms |
| Both writers | 1,514.80 ms | +14.92 ms | −1.45 ms |

Both writers together save 1.72 ms across the three explicitly
timed joins at the paired median, with an interval of 0.96 to
2.51 ms saved. Their change in cold wall time against the prepared
image is −0.12 ms with an interval of −15.53 to +11.59 ms.
Against the ordered build they are 14.92 ms slower with an interval
of 7.90 to 22.34 ms. The prepared-image control remains the
closest arm to ordered cold time at the paired median.
[Cold readings](ordered-join-writers-cold.json) · [Cold trace](ordered-join-writers-cold.log.gz) · [Timing summary](summary.json).

Each writer mode also matches checked IR, Wasm, and warnings at
1, 4 and 8 jobs. Each ordered shadow matches all 1,607,143 node rows,
113,751 symbols, and 3,327 specializations. The two recorded shadow
differences remain the prior scratch tag and unused index tail.
[Proof summary](output-proof.json) · [Combined shadow](ordered-writers-shadow.log.gz).

The scope writer is a small, isolated scheduling change. It saves
1.30 ms at the first join in the cold series and leaves the cold
gain unproven. The larger route is to use the first worker launch
to check an independent subgroup inside the remaining ordered
`validateMemberRequirements` work. Its whole subtree takes 28.61 ms
at the median of the recorded ordered traces and starts 28.18 ms
after the first worker's launch. The separate-fork body
installer already demonstrated a 5.70 ms pure-check reduction
against its own worker control, while its inherited-state cost
kept it slower than ordinary checking. A shared launch could
avoid paying that fork cost twice. The subgroup must arrive
before its own demand, preserve recursive effects and ordered
specialization IDs, and leave the existing first packet ready.
The prior worker's 32–35 ms repeated `annotation` prelude already
exceeds that ordered lead in two recorded traces, so the launch
needs a smaller prerequisite or a receipt for its effects.
Any cold gain from the new
schedule remains an estimate.
[Prior body installation](../../../2026-12-01/parallel-typechecking/check-engine-worker-install/README.md) · [Prelude measurements](../../../2026-12-01/parallel-typechecking/check-engine-effect-frontier/README.md) · [Remaining work timings](remaining-bodies.json).

## Reproduce

Generate `prepared-view.c` and `measure-prepared-view.py` from the
[prepared node mirror](../prepared-node-mirror/README.md#reproduce).
Set `probe` to this report and `tmp` to scratch.

```sh
python3 "$probe/scan.py" "$tmp/prepared-view.c" "$tmp/ordered-alias-scans.c"
python3 "$probe/facts.py" "$tmp/ordered-alias-scans.c" "$tmp/ordered-alias-facts.c"
python3 "$probe/decode.py" "$tmp/ordered-alias-facts.c" "$tmp/ordered-join-writers.c"
python3 "$probe/runner.py" "$tmp/measure-prepared-view.py" "$tmp/measure-alias-scans.py"
for source in ordered-alias-scans ordered-join-writers; do
    clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
        "$tmp/$source.c" -lm -ldl -o "$tmp/goosew-$source"
done
```

The generated C digests begin with `30969a73b7e8` and
`cc948d0c717b`. The binaries begin with `ac368e1d26f9` and
`ec766235b9e5`. Use the same frozen inputs, cohorts, node-only plan
and launcher as the prepared node mirror. The prepared-image
comparison uses `--compare-node-image huge`.

- With the first executable use `--compare-first-scope screen` for
  `ordered-scope-census`. With the second use
  `--compare-join-writers screen` for `ordered-join-writers-census`.
  Collect both with `--profile-map-census --phase-stats --serial-spans
  --profile-parts --rounds 7`.
- Use the second executable with `--compare-join-writers cold
  --rounds 25` for the cold series. The decoder stays disabled in
  this series. The runner compares the scope writer, facts writer,
  and both together with the existing prepared image and the
  ordered checker.
- For the output and shadow proof, use the prepared node mirror's
  proof arguments with `--profile-parts`. Enable
  `GOOSE_FIRST_JOIN_SCOPE_WRITER=1 GOOSE_FIRST_JOIN_STABLE_SCOPE_NAMES=1`
  for the scope mode and
  `GOOSE_JOIN_FACTS_WRITER=1 GOOSE_FIRST_JOIN_FACTS_WRITER=1`
  for the facts mode. The combined mode uses all four settings.
  Use the eight-job Wasm flags and `--three-audit-prepare` for each shadow.
  Pass the prepared mirror verifier, raw report directory, and
  `scope facts writers` to [proof.py](proof.py).
- Pass the raw JSON reports to `summary.py PAIRED_HELPER
  PREPARED_MIRROR_SUMMARY REPORT ...` using the
  [paired helper](../../../2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py)
  and the [prepared mirror verifier](../prepared-node-mirror/summary.py).
- Pass the three [recorded serial traces](../../../2026-12-01/parallel-typechecking/relocation-directory/README.md#locate-serial-work-worth-moving)
  to [sizing.py](sizing.py) to regenerate the remaining body timings.
