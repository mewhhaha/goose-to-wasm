# Check Blot2's final prepare call when the coordinator reaches it

The final `prepare` check takes about 22–23 ms when the coordinator
starts at the ordinary call. Canceling the late worker and checking
immediately leaves cold Blot2 67.86 ms slower than ordinary checking
at the paired median. Preparing the first two packets early still
leaves a 41.58 ms gap. Both variants are confined to the experiment
harness. [Cold rounds](matched-cold.json) · [Paired analysis](cold-summary.json).

## Measure which completed bodies are ready at demand

The existing [three-body replay](../ordered-body-replay/README.md)
sends results from the coordinator into the `prepare` worker.
This trace measures the reverse direction. Both of the earlier
checkpoints install normally. At the final call, the coordinator
enters ordinary checking while the worker is still running. Once
the check returns, the experiment collects both event sequences.
The [output proof](demand-2.json) matches the direct Wasm64 and
four warnings of the reference.

Match inherited function IDs and source tokens for generated
specializations, then require a unique match of the nested event
shape and the node, type, token, and specialization allocation
counts. Count disjoint coordinator bodies that could see a completed
worker result at entry. The more conservative estimate advances
the subsequent coordinator deadline by each preceding saving.

| Trace measure | Representative matched output |
| --- | ---: |
| Coordinator time in `prepare` | 22.12 ms |
| Coordinator checked bodies | 610 |
| Completed worker bodies | 1,783 |
| Unique matching shapes | 383 |
| Ready matching bodies, gross time displaced | 11.94 ms |
| Ready matching bodies, deadlines advanced | 10.33 ms |
| Largest eligible body, `canonical` | 0.89 ms |

This is a timing estimate for this shape-matched cohort, before
validating reads, publishing receipts or relocating results. The
shape comparison alone cannot establish semantic equivalence.
The first diagnostic reached the same count of unique matches
and put the gross time at 12.17 ms. It completed the `prepare`
check, then aborted while retiring its surrounding ownership
events. The corrected trace records the outstanding events before
leaving the recording window. [Matching script](analyze.py) ·
[Readiness data](readiness.json) · [Corrected trace](demand-2.log.gz) ·
[Initial trace](initial-trace.log.gz).

## Compare cancellation and page preparation

The cancellation arm reaps the `prepare` worker at ordered demand
and checks that body with the coordinator. It still installs the
existing `initOpen` and `complete` results. The page preparation
arm uses the [two-checkpoint helper](../early-adoption/README.md)
to prefault input and destination pages after each of those two
packets is sealed. The final `prepare` packet uses its own append
file and follows the original installation path.

All 65 timed runs use the same Clang 23.1.5 `-O2` binary, frozen
Blot2 and stdlib, and direct Wasm64 `-O0 --jobs 8` on CPUs 0–7 of
the Ryzen 7 7800X3D. A new compiler process emits Wasm in every
run. Compiler cache and Wasm runtime are outside the measurement.
All runs match the Wasm and warning hashes. CPU pressure varies
within this series, so the intervals reflect the observed
round-to-round variation on this host.

| Arm | Wall median | Paired change vs ordinary | 95% resampled median interval | Faster rounds |
| --- | ---: | ---: | ---: | ---: |
| Ordinary checker | 1,661.88 ms | | | |
| All three checkpoints | 1,775.57 ms | +59.24 ms | −9.87 to +121.85 ms | 4/13 |
| Early page preparation | 1,789.49 ms | +41.58 ms | −6.37 to +94.30 ms | 5/13 |
| Check final `prepare` on demand | 1,778.00 ms | +67.86 ms | +26.59 to +107.50 ms | 2/13 |
| Early page preparation and check on demand | 1,829.30 ms | +94.86 ms | +7.20 to +180.35 ms | 3/13 |

[Raw timings](matched-cold.json) · [Cold trace](matched-cold.log.gz) ·
[Paired comparisons](cold-summary.json).

## Attribute the join time

Seven separate profiled rounds include checker phase statistics
and the worker installers' measured join stages. Preparing the
first two packets reduces their combined join time by 2.94 ms
at the paired median, with six wins and a resampled interval
from −3.20 to −0.79 ms. Across the whole checker phase excluding
lifetime analysis, the paired change against the same three
checkpoints is −0.96 ms, with a −19.93 to +7.40 ms interval.
The final join took 36–44 ms at the two per-arm medians. These
profiles ran under greater CPU pressure than the plain series.
[Profiled runs](phases.json) · [Phase analysis](phase-summary.json).

The incremental change cuts about 3 ms from the early joins.
Reusing more bodies in the last ordered call would have at most
22–23 ms of serial checking to displace at this boundary. The
shape-matched set offers about half of that before any transfer
cost. These small changes cannot explain the full measured gap.

The larger experiment would separate immutable syntax and
declarations from checker output so eligible workers can keep
local state across call boundaries. The coordinator would resolve
specializations and apply caller effects in the existing order.
Start with a body that contains several expensive regions between
calls and verify its checked prefix can be installed and resumed
across one unresolved call before widening the cohort. The
[previous region profile](../../../2026-11-30/parallel-typechecking/continuations/README.md#remaining-serial-cost)
measured 129 ms in body expressions and arguments across the
full checker. That is a pool of potentially movable work. The
cost of retaining the local state and guarding its semantic
inputs still needs to be measured.

## Verify the worker-count matrix

The five modes pass all 30 comparisons with 1, 4, and 8 jobs.
Each mode emits identical checked IR and direct Wasm64 and
reproduces all four warnings. The proof checks the first two
installations in every worker arm, all three installations in
the full pipeline, and a completed ordered check after
cancellation. At four and eight jobs it also checks that the
page preparation arms use both helpers.
[Output proof](matrix.json) · [Proof trace](matrix.log.gz).

## Reproduce

Generate `guarded-replay.c` and `replay-measure.py` using the
[ordered body replay reproduction](../ordered-body-replay/README.md#reproduce).
The guarded replay C SHA-256 begins `98782f6a181f`. Apply these
transforms and build with the same compiler.

```sh
python3 "$experiment/trace.py" "$tmp/guarded-replay.c" "$tmp/demand.c"
python3 "$experiment/prefault.py" "$tmp/demand.c" "$tmp/prefault.c"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
  "$tmp/prefault.c" -lm -ldl -o "$tmp/goosew-demand"
patch -s -o "$tmp/demand-measure.py" "$tmp/replay-measure.py" "$experiment/runner.patch"
```

With the same common flags and three-body selections on launch
9721, add `--only install --prepare-at-demand` to trace the two
live event sequences. Pass the resulting `.log.gz` to
`analyze.py`. For the cold comparison use
`--rounds 13 --compare-prepare-at-demand --compare-adoption both --no-proof`.
For the output matrix use the same comparison options with
`--rounds 0` and proof enabled.
For join attribution use `--rounds 7 --compare-adoption both
--no-proof --phase-stats --merge-profile`. Run `summarize.py`
on the resulting JSON, adding `--trace` with its gzip log for
the join timings.
