# Measure ready body groups inside the Blot2 checker

The larger `run` worker finishes after the compiler first needs its
result. Many of its inner bodies are complete before the ordered
checker reaches them. At the earliest launch, ten disjoint groups
cover a median **91.0 ms** of checking in the concurrent trace.
The traced compiler still checks every body on the ordered path.

## Completion and demand

The worker writes a completion record to a shared slot when it
returns from a body with a declaration present at launch. The ordered
checker reads that slot on entry. An acquire load confirms that the
completion was already published. Separate comparisons use the full
semantic keys for specializations after each check. These keys establish
a timing candidate and leave typed state verification to the installer.

Five rounds per launch rotate the ordinary compiler, instrumented
ordered control, and concurrent tracer. All use one Clang 23.1.5
`-O2` compiler, frozen Blot2 and stdlib, and direct Wasm64 at
`-O0 --jobs 8` on CPUs 0–7 of an AMD Ryzen 7 7800X3D. Every run
matches the frozen warning and output hashes. An extra checked IR
run at each launch also matches.
[Measurements](measurements.json.gz) · [Selected per-body traces](selected-frames.log.gz)

| Launch node | Ordered call | Worker root relative to demand | Ready groups after demand | Time in ready groups |
|---:|---|---:|---:|---:|
| 10092 | `run` | 57.6 ms late | 10 | 91.0 ms |
| 9854 | `run` | 76.4 ms late | 89 | 90.6 ms |
| 9721 | `run` | 74.2 ms late | 21 | 93.9 ms |
| 9603 | `compile` | 46.0 ms early | 1 | 37.8 ms |

A group requires at least 0.1 ms of measured lead and is counted
once with its descendants. The instrumented single-checker control
takes 82.3 ms at the earliest `run` boundary. The concurrent trace
includes contention. During a simulated nonblocking replay, each
adopted group moves subsequent demand earlier. The
median estimated savings at that launch are **67.7 ms** at 1 ms per
group and **56.4 ms** at 5 ms per group. This model holds worker
completion times fixed and assumes each adopted group can supply the
correct state at that cost. It measures room for a streaming installer.

Three calls account for most of the opportunity. In the instrumented
single-checker control, `initOpen`, `complete`, and `build` took
about 80 ms combined in the first round. The corresponding bodies
have median durations of 22.2, 43.0, and 22.4 ms in the early concurrent
trace. [Function locations](functions.json)

## Install at the inner boundaries

The three calls generate nine trial windows from the observed call
sites and three available launches. Each is a separate diagnostic
compile. The original installer rejects every case because demand
now occurs with three tracked ancestor bodies still active.
The trial can seal the completed events for matching while leaving
the compiler's active frames in place. A nested match for generated
child rows checks the reachable row fields and rolls back its tentative
aliases on failure. This also advances the four earlier `run`
trials, with one reaching the checker-table merge.
[Original rejection](window-trial.json.gz) ·
[Completed event match](ancestors-trial.json.gz) ·
[Nested row matches](nested-trial.json.gz)

Two additional collisions come from values assigned by the first
ordered use. The trial keeps the first writable-use token when both
branches recorded one and no literal or nonnegative dependency exists
on either side. It also pairs equivalent builtin wrappers for slots
that both branches appended. Reparenting the imported root to the
live caller and matching the normal type-index growth policy remove
three more mismatches in the later `initOpen` trial.
[First-write trials](first-writes-trial.json.gz) ·
[Caller and type-index trials](reparent-trial.json.gz)

At the 9721 launch, `initOpen` and `complete` now match all
**1,455,202** and **1,546,751** checked node rows, respectively.
`initOpen` matches 35 audited checker tables, with three differences
in variables, effects, and effect lists. `complete` matches 32
tables, with seven differences including roots and effects.
The `initOpen` effect audit finds 66,150 tuples in common,
137 present in the projection alone, and six present in the
ordinary check alone. The six share the same root. This difference
survives relocation and calls for validating the worker's effect
inputs at the relevant body boundary.
[Effect tuples](effect-audit-trial.json.gz)


## Cold installation and output

The first actual installs end after publishing the worker result
because the instrumentation still has saved exit events for the
three ancestor checks. Retiring those events lets the ordered
compiler finish. With that fix, both calls install and then match
the pinned checked IR, warnings, and direct Wasm64 at 1, 4 and 8 jobs.
The independent table audit above still flags their effect state.
[Saved exit failure](install-backtrace.log.gz) ·
[Full cold and output checks](cold-installed.json.gz)

Nine paired cold rounds use the same optimized executable for
all three arms. Both workers deliver the packet before the
ordered call, at medians of 17.3 ms and 16.6 ms early.
The projection spends about 10 ms rebuilding or extending the
checker tables for either call.

| Worker call | Paired cold wall change | Paired pure typecheck change | Cold wins |
|---|---:|---:|---:|
| `initOpen` | +39.9 ms | +26.9 ms | 1 / 9 |
| `complete` | +49.9 ms | +14.8 ms | 1 / 9 |

A seven-round follow-up on `complete` compares shorter logging,
shorter logging plus direct shared appends, and the original logging,
using identical flags for the ordinary arm. Direct appends put 15.85 MB
in shared pages and reduce median packing time from 15.4 to 8.9 ms.
The paired pure typecheck difference between the two short-log arms
is a 3.3 ms reduction. Relative to the ordinary compiler, the variant
with shared appends still adds **35.1 ms cold** and **11.0 ms** to
pure type checking. The short logs alone show no gain. All 43
timings and outputs in that comparison pass their checks.
[Shared append and logging comparison](cold-brief.json.gz)

## A launch that preserves the audited state

Launching `initOpen` at the start of `run` matches all 1,455,202 node
rows and **38 audited state tables** with zero differences. That launch
uses a later checker snapshot and preserves the live caller links.
Its worker's packet reaches the
installer 43.1 ms after demand in the diagnostic trial. Later launches
for `complete` and `build` still encounter relocation or state
disagreements. [Later launch trials](inner-trial.json.gz)

Seven matched rounds of the exact `initOpen` window reproduced
the IR, warnings, and Wasm64 at 1, 4, and 8 jobs for both installed
variants. With shared appends, the worker packet arrives a median
42.3 ms late and the cold build takes **52.5 ms longer** than the
ordinary compiler. The copied packet adds 67.9 ms cold.
[Exact-state window cold comparison](cold-exact.json.gz)



The later `initOpen` launch gives a verified state reference for
testing which exact caller context needs to be supplied sooner.
The early worker already delivers its packet before demand. Its
handoff and duplicate memory work still leave the cold build slower.
Publishing validated dependency results from one traversal would let
the ordered checker consume useful groups before a larger closure
finishes, with smaller and more targeted merges. The 67.7 ms replay
estimate gives the scale of the scheduling opportunity and assumes
those changes make each merge cost about 1 ms.

## Reproduction

Generate [the ordered dependency profile C](../cycle-dependency/README.md#reproduction).
Apply [build.py](build.py) and compile with Clang 23.1.5
`-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.
Run [measure.py](measure.py) with `--rounds 5 --ordinary`, the compiler,
the frozen entry and stdlib, the [measurement helpers](../native-live-ownership/measure.py),
the decompressed [adaptive plan](../cycle-dependency/adaptive.json.gz),
and an output JSON path. Pin the runner to CPUs 0–7.
[Archive.py](archive.py) selects the traces retained here.

Use [selection.py](selection.py) with the full measurement JSON
and the adaptive plan to build the trial windows. Generate
[the prior shared state relocator](../node-indexed-updates/README.md#reproduction)
through `member-scope.py`. Build each diagnostic at `-O0` after
applying [nested.py](nested.py), [open-ancestors.py](open-ancestors.py),
[first-writes.py](first-writes.py), and [reparent.py](reparent.py)
in succession. Generate the larger trial runner using the earlier
[runner adapter](../node-indexed-updates/measure-declarations.py).
Pass it the selection JSON and `--declarations --scopes --rewrites
--details`. For the effect audit, apply [effect-audit.py](effect-audit.py)
after `reparent.py` and use `--only 9721:1038202:1028193`.


For actual publication, apply [resume-closing.py](resume-closing.py)
after `reparent.py` and build at `-O2`. Run
[time-install.py](time-install.py) with the selected windows and
`--rounds 9` to repeat the cold and output checks. Use
[try-install.py](try-install.py) on the trial runner for individual
checks with `--install`, optionally adding `--ir`.

Apply [brief.py](brief.py) followed by
[shared-appends.py](../node-indexed-updates/shared-appends.py) for the
shared append comparison. Run `time-install.py --rounds 7 --group
complete --brief --shared --verbose-control`. Use the decompressed
[later windows](inner-windows.json.gz) with the trial runner for the
later launch comparison.

Time the exact `initOpen` window with those later windows and
`time-install.py --rounds 7 --group initOpen --launch 10311 --brief
--shared`.
