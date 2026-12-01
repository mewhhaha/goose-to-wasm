# Publish sparse checker updates at the Blot2 join

The worker replaces 1,313 ordered checking frames in Blot2's
`complete` call. Publishing its result drops from 15.1 ms to 4.8 ms
at the medians in the plain CLI series. The new path still compiles
Blot2 more slowly than ordinary checking.

## Reduce the amount copied

The [previous installer](../demand-windows/README.md) stages whole
indexes before copying changed rows into the coordinator. The new
path retains the coordinator's unchanged prefix, stages its changed
rows and the relocated suffix separately, and publishes them after
the full result is ready. This also applies to the effect and return
list heads, the specialization-owner lists, and the node-extra
index. The effect lookup rebuild walks the compact values array to
find live list owners. The root indexes reuse the projection buffers.

For multiple jobs, the coordinator reserves the node, text, and token
arrays and sets their lengths. A helper copies their raw bytes while
the coordinator publishes disjoint tables. The coordinator joins the
helper before checking resumes. One job uses serial publication.

The shadow run checks 19 sparse tables and 23 other tables byte for
byte against the ordered checker. The effect hash layout differs and
both indexes contain the same 1,541 active keys. Specializations and
their owner links are in the same order. The expansion counter is
12,618, the flow clock is 334,362, and the format-symbol scan boundary
is 101,633 in each path. [Shadow audit](final-shadow.log.gz).

| Driver jobs | Direct Wasm64 | Checked IR |
|---:|---|---|
| 1 | [Matched](wasm-j1.json.gz) | [Matched](ir-j1.json.gz) |
| 4 | [Matched](wasm-j4.json.gz) | [Matched](ir-j4.json.gz) |
| 8 | [Matched](wasm-j8.json.gz) | [Matched](ir-j8.json.gz) |

Each row verifies worker installation, all four ordered warnings,
and zero time spent in the displaced serial body. The existing
`build` installer also matches outputs and replaces 850 frames.
With the experiment disabled, there are zero differences in
10,061 usual output and diagnostic comparisons against the previous
generated compiler. [Build control](build-control.json.gz) ·
[Ordinary equivalence](ordinary-equivalence.json).

## Measure the real compile

The timing series use the same frozen inputs as the
[previous Blot2 measurements](../demand-windows/README.md),
direct Wasm64 `-O0 --jobs 8`, no compiler cache, and CPUs 0–7
on a Ryzen 7 7800X3D. Each series rotates the arms using the
same Clang 23.1.5 `-O2` executable. Join entries are per-arm
medians. Cold changes are medians of within-round differences.
Other local builds were active during these measurements.

| Nine plain rounds at launch 9721 | ID plan | Row staging | Index staging | Publish | Cold median | Paired cold change vs ordinary |
|---|---:|---:|---:|---:|---:|---:|
| Ordinary | | | | | 1,649.9 ms | |
| Dense worker join | 27.5 ms | 14.4 ms | 9.1 ms | 15.1 ms | 1,746.3 ms | +86.0 ms |
| Sparse worker join | 22.2 ms | 8.8 ms | 5.4 ms | 4.8 ms | 1,753.2 ms | +117.2 ms |

Against the dense join, the paired median is 19.7 ms faster cold
with five wins in nine rounds. Neither worker path wins a pair
against ordinary in this series. The separate seven-round phase
series shows 21.2 ms less pure type checking than the dense join,
with cold and pure type checking still 94.2 ms and 43.8 ms slower,
respectively, than ordinary.

Moving to cut 548343 still installs correctly. The first run's
packet arrives 8.4 ms early. In seven paired phase rounds at that
cut the median packet instead arrives 7.2 ms after demand. Pure
type checking remains 39.3 ms slower than ordinary and cold time
is 69.6 ms slower. Core contention and the time from launch to
demand can change how much worker work overlaps.

[Plain CLI data](timing.json.gz) · [Phase data](timing-phases.json.gz) ·
[Alternate cut proof](earlier-install.json.gz) ·
[Alternate cut timing](earlier-timing.json.gz) · [Summary](summary.json).

## Compare the two-checkpoint design

A separate repeat uses the older
[two-checkpoint executable](../../../2026-11-30/parallel-typechecking/merge-cost/ordered-handoff/body-publication/README.md)
at cut 9854. This executable predates the sparse join above. It installs
2,043 ordered frames, produces the same Wasm and warnings, and wins
six of nine cold pairs against its ordinary arm. The paired median is
5.9 ms faster, with individual differences from 51.4 ms faster to
60.3 ms slower. The earlier 24-pair series at this cut was 17.2 ms
slower. The new repeat leaves the overall cold gain unresolved.
[Two-checkpoint reference](two-checkpoints-reference.json.gz).

The [launch mirror follow-up](../launch-mirror/README.md) audits
both checkpoints with the ordered root transfer enabled. It
finds root and effect differences in a repeat without that
transfer, despite matching final Wasm. Its timings use the
full checkpoint configuration.

The smaller next experiment is to trace the two-checkpoint worker's
late packets and move independently verifiable preparation out of
the ordered join. Previous timings give a budget of roughly 6–14 ms
of wait at each checkpoint. Some of that wait overlaps work that
still has to happen. The single-checkpoint path has about 22 ms of
remaining ID planning, and removing that entire phase would still
leave a pure-checking gap in the current measurements.

The architectural option is to check ready bodies in private
append arenas, assign canonical IDs once in demand order, and
resume dependent bodies when their requested specializations
are available. It could expand worker coverage and avoid fixing
up packed global tables after each call. It needs changes to the
checker allocator and suspended call state. The measured join
phases bound the savings from eliminating the existing handoff,
and the cold gain of that design remains to be measured.

## Reproduce

Generate the [demand-window C and runner](../demand-windows/README.md#reproduce),
including `isolate.py` in the C pipeline. The input C SHA-256 is
`8d09aefdb3c0a0a51365634febe8aaa20e025ff4c6b0c40c9740ab51095a9d1e`.
Apply `rows.py`, `lists.py`, `owners.py`, `extras.py`, and `publish.py`
to the C in that order. Compile with the same Clang invocation.
Apply this directory's [run.py](run.py) to the demand-window runner.

Use [check-complete.sh](../demand-windows/check-complete.sh) with the
compiler, runner, and output JSON. Append the following options.

- `--launch 9721 --inventory --parallel-stage --patchwise --without-baseline`
  for the shadow audit.
- `--launch 9721 --install --segments --compact --parallel-stage --patchwise`
  for the actual proof. Vary `--jobs` and add `--ir` for the matrix.
- `--launch 9721 --compare-patches --rounds 9` for plain timing.
  Use `--rounds 7 --phase-stats` for the phase comparison.
- `--launch 548343 --install --segments --compact --parallel-stage
  --patchwise --rounds 7 --phase-stats` for timing the alternate cut.

Use the prior two-checkpoint reproduction with `--launch 9854
--spec-prefix --body-publication --pack-split --plain-output
--no-proof --rounds 9` and the guarded hybrid plan to repeat its
separate reference.
