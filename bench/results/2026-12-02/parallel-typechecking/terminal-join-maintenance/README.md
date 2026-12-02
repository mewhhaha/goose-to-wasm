# Overlap page recovery at the terminal Blot2 join

With fast predecessor receipts, the fourth packet usually arrives around
the call to `prepare`. In three instrumented rounds the median join took
14.34 ms. Ownership reconciliation accounted for 2.90 ms, node projection
setup for 3.00 ms, packet close for 0.82 ms, and large-page recovery for
2.63 ms. These are medians of separate stages from the same three runs.
[Initial phase runs](cli-join-remove-phase.json) · [Trace](cli-join-remove-phase.log.gz).

## Move recovery off the join's serial path

The ordered installer applies all typed rows as before. After applying the
last packet, it captures the same six eligible two-MiB extents as the
synchronous path. A helper can start collapsing three extents while the
coordinator disposes of the packet and ownership records. The coordinator
collapses the remaining three extents and joins the helper before resuming
checking. A second mode distributes the calls over three helpers. With one
job the existing synchronous path runs. If a helper cannot launch, the
coordinator performs its calls before returning.

The combination adds the existing early ownership matching step. That step
uses sealed worker records. The rest of the matcher still uses the actual
ordered state. The first screen also requested the existing asynchronous
packet disposal mode for the combination, but the trace recorded no such
disposals in this schedule. The follow-up leaves that option off.
[Recovery implementation](seam.c) · [Generator](build.py) · [Runner](runner.py).

## Phase results

Five rotating rounds used the frozen Blot2 and stdlib inputs, Clang 23.1.5
`-O2`, CPUs 0–7 of the Ryzen 7 7800X3D, and direct Wasm64 at `-O0` with
eight compiler jobs and no cache. All 35 outputs match the pinned Wasm
and warnings. All 25 parallel builds install all four worker results.
Every attempted seam collapse succeeds.

| Mode | Terminal join median | Paired terminal join vs synchronous | Paired pure check vs ordinary | Paired wall vs ordinary |
| --- | ---: | ---: | ---: | ---: |
| Synchronous recovery | 12.39 ms | — | −10.13 ms | +27.75 ms |
| Skip recovery | 12.40 ms | −1.01 ms | −6.30 ms | +32.72 ms |
| One helper | 12.53 ms | −0.34 ms | −12.99 ms | +26.24 ms |
| Three helpers | 13.30 ms | +0.17 ms | −9.33 ms | +12.90 ms |
| One helper and early matching | 12.51 ms | −1.56 ms | −14.93 ms | −14.08 ms |

Pure checking excludes lifetime analysis. Early matching runs four times
in the five combination runs. The median ownership phase changes from
2.96 ms to 1.99 ms. Recovery alone saves little at this boundary. In the
one-helper arm, the coordinator spends a median 0.84 ms at the final
recovery step after about 3.03 ms of overlap. Skipping recovery adds
12.37 ms to lifetime analysis at the paired median against synchronous
recovery, with a wide interval.
[Five-round screen](terminal-maintenance-phase.json) · [Trace](terminal-maintenance-phase.log.gz).

## Cold repeat and output checks

Seventeen further rounds run without phase statistics. All 68 builds match
the Wasm and warning hashes, and all 34 parallel builds install all four
worker results. Both ordinary arms use the ordered checker. One runs the
candidate executable with its workers disabled, and the other runs the
preceding executable.

| Mode | Wall median | Paired wall change vs same executable, ordinary | Wins of 17 |
| --- | ---: | ---: | ---: |
| Ordinary | 1,607.44 ms | — | — |
| Previous ordinary executable | 1,640.03 ms | +23.87 ms | 2 |
| Synchronous recovery | 1,618.00 ms | +5.74 ms | 7 |
| One helper and early matching | 1,634.57 ms | +34.52 ms | 3 |

The combination cuts the terminal join by 1.50 ms against synchronous
recovery at the paired median, with a 95% resampled interval of 0.65 to
2.54 ms saved. Its cold wall change against the same executable's ordinary
checker is +12.08 to +50.34 ms. The two ordinary executables differ by
23.87 ms at the paired median, so the cross-executable comparison cannot
attribute the difference to parallel checking. The within-executable
comparison rejects the combination as a cold speedup.
[Cold timings](terminal-maintenance-cold.json) · [Trace](terminal-maintenance-cold.log.gz).

All 18 additional comparisons across 1, 4, and 8 jobs match the pinned
checked IR or direct Wasm64 and warning hashes. Every parallel comparison
installs all four results. At one job the combination restores its pages
on the coordinator. At four and eight jobs it starts and joins the helper.
[Output matrix](terminal-maintenance-proof.json) · [Trace](terminal-maintenance-proof.log.gz).

## Separate early matching from recovery

Seven more phase rounds compare early matching alone with the combination.
All 28 builds preserve Wasm and warnings; all 21 parallel builds install
all four packets. Early matching alone runs in all seven rounds. It
reduces ownership reconciliation by 0.83 ms at the paired median, with a
resampled interval of 0.78 to 0.97 ms saved. Its whole-check change against
the synchronous worker arm is −1.18 ms, with a range from −2.11 to +3.31 ms
in the resampling interval. Adding a recovery helper brings no repeatable
full-check gain in this screen either.
[Matching comparison](terminal-maintenance-choices.json) · [Paired analysis](summary.json).

Keep the synchronous recovery schedule as the comparison arm. The isolated
early matching change removes less than a millisecond of ordered work.
The next larger opportunity is to separate type and specialization
dependencies from body writes. The prior `validateMemberRequirements`
trace puts roughly 29 ms in that subtree. The smallest viable port would
retain checked rows in a worker while the coordinator supplies the first
required specialization in order. It needs a dependency and effect read
check and a way to publish local IDs at demand. The 29 ms is gross serial
work and the speedup of that representation remains unmeasured.
[Body timings](../ordered-alias-scans/remaining-bodies.json) · [First missing dependencies](../ordered-member-cut/README.md#identify-the-first-divergence).

## Reproduce

Use the [previous experiment](../late-cli-predecessors/README.md#reproduce)
to generate `final.c` and `measure-ready.py`. Keep its frozen inputs,
launch wrapper, node plan, affinity, and baseline executable. Set
`probe` to this directory and `tmp` to scratch.

```sh
python3 "$probe/build.py" "$tmp/final.c" "$tmp/maintenance.c"
python3 "$probe/runner.py" "$tmp/measure-ready.py" "$tmp/measure-maintenance.py"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/maintenance.c" -lm -ldl -o "$tmp/goosew-dispatch-maintenance"
```

The generated C digest is `1b82ed5aa48f659944d9d99edc0100efe244852c49e5d0bc3cc4ef453768bfa4`.
The measured executable digest is `77d1602a8df98150a942c5a7575ab899f4b6372d8fe0c6313a3c16bc0be67980`.
Use the prior stable transfer options with `--cli-predecessors
--compare-terminal-maintenance --member-dense --pair-image huge`.
For the phase screen, use `--phase-stats --profile-parts --rounds 5
--no-proof`. For the plain cold repeat, use `--terminal-maintenance-candidates
combined --rounds 17 --no-proof`, omitting phase flags. Both series use
`--reference-compiler` with the preceding executable. Run `summarize.py`
with the JSON paths and their adjacent compressed traces. For the output
matrix use `--terminal-maintenance-candidates combined --rounds 0` with
no `--no-proof`. For the isolated matching comparison use
`--terminal-maintenance-candidates choices combined --phase-stats
--profile-parts --rounds 7 --no-proof`, omitting the previous executable.
