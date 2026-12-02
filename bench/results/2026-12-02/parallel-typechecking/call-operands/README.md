# Prepare call operands with shared declarations

Workers prepared 51,890 parameter and member-path operands on frozen Blot2. The
ordered checker used 46,290 of the plans at four and eight jobs. Checked IR,
direct Wasm64 and the four ordinary warnings matched the pinned outputs.
Type checking did not get faster in the paired trials. Both implementations
are archived as patches.

## What workers can move

The workers use the existing disjoint body ranges. They read signatures and
laid-out nominal types to prepare parameter references and member chains in
call receivers and arguments. At the call site, the ordinary checker validates
the current binding, type, initialization and narrowing before replaying the
checked fields. It allocates implicit dereferences in ordinary order and owns
overload selection, specialization, defaults, diagnostics and effects. All
unsupported or rejected shapes use ordinary argument checking.

Joining the earlier exclusive call trace to the checked IR finds 33,397 calls
with at least one parameter or parameter-member argument in original function
bodies. Those calls spend **19.81 ms** checking receivers and arguments. This
counts the whole phase, including operands the worker cannot handle. Calls
with a member path account for 5.29 ms. The full argument phase across all
87,950 traced calls is 35.60 ms.
[Trace census](census.json).

The first prototype zeroes an eight-byte plan per syntax node in the
coordinator. The second can reserve the table and let the workers zero
disjoint regions as they prepare them. In one eight-job Wasm proof per
variant, preparation went from 4.14 to 3.31 ms. Recipe validation and ordered
mutation still cost time on every accepted site.
[Initial patch](initial.patch) · [Parallel initialization patch](parallel-clear.patch).

## Correctness

Both ten-row output matrices compare Wasm and full checked IR at one, four
and eight jobs, with worker execution at four and eight. Both 18-row
witness sets compare Wasm64, native C and checked IR or the expected error.
Local shadowing is covered with valid and invalid code, including sites where
the parameter-based recipe must fall back. The two combination runs keep
107 private prefixes or seven private continuation bodies, including three
resumed after a call. Both combinations match the pinned Wasm and diagnostic
hashes. The rejected prototypes were screened with these focused comparisons.
[Initial output matrix](proof.json) · [Parallel initialization matrix](proof-parallel.json) ·
[Initial witnesses](witness.json) · [Parallel initialization witnesses](witness-parallel.json) ·
[Combination runs](combined-proof.json).

## Timing

All timing arms compile frozen Blot2 directly to Wasm64 at `-O0` with eight
jobs and no compiler cache. Nothing runs through wtime. Each series uses
one executable, rotates the arms, and repeats an identical ordinary run as
a control. The phase series uses Wasm stats. The cold series omits them.
Every emitted module and warning stream matches. Entries are paired median
changes from the ordinary arm. The intervals resample paired differences.

| Candidate | Measured pairs | Pure checking change | Cold wall change |
| --- | ---: | ---: | ---: |
| Initial plans with coordinator initialization | 9 phase, 17 cold | +1.08 ms [−12.52, +33.37] | −7.09 ms [−46.57, +63.20] |
| Duplicate ordinary run in the initial series | 9 phase, 17 cold | +2.11 ms [−11.27, +14.14] | −5.84 ms [−58.98, +28.97] |
| Initial mode in the second executable | 9 phase, 13 cold | +0.04 ms [−19.71, +30.03] | +83.88 ms [−1.74, +179.04] |
| Plans with worker initialization | 9 phase, 13 cold | +4.32 ms [+0.61, +41.76] | +43.78 ms [+20.73, +91.88] |
| Duplicate ordinary run in the second series | 9 phase, 13 cold | +6.52 ms [−22.52, +20.59] | +67.72 ms [−88.49, +119.46] |

The ordinary cold medians were 1,805 ms and 1,884 ms. The host showed
substantial contention, including variation in the lifetime phase. The
pure-check phase shows no net reduction and the cold series disagree on the
direction of the initial mode's effect.
[Initial phases](phase.json) · [Initial cold runs](cold.json) ·
[Second phases](phase-parallel.json) · [Second cold runs](cold-parallel.json) ·
[Paired analysis](summary.json).

## Size the remaining call work

The same trace records **70.84 ms** in exclusive callee selection and setup.
Calls with a resolved specialized target account for **35.75 ms**. Among
these, calls repeating a final target and final argument node kinds, types
and coercions account for **14.16 ms**. The first occurrence is identified
by the first selection interval in the trace. Equal final shapes are an
upper-bound screen for possible reuse. They can come from different live
candidate sets, explicit generic arguments, literal values and caller
state. The candidate must prove those input facts before it can skip
inference.

A small next experiment can count repeated input facts immediately before
generic inference, and audit whether a saved result is reusable after the
first ordered specialization. Its savings ceiling is the observed time in
that cohort before key construction and validation. Earlier single-target
ordinary call recipes saved under a millisecond of paired checking time.
[Prepared call matching](../../../2026-11-30/parallel-typechecking/prepared-calls/README.md).

To reach more than that cohort, the ordinary body checker would need to
stay in a private arena across calls, suspending only when it needs a new
specialization, an effect, or another ordered fact. The coordinator would
publish the canonical IDs while workers continue checking ready bodies.
That requires making body-owned types, symbols, and flow state relocatable
and avoiding the full-program copies used in earlier experiments. Its
potential savings include work between calls, which these measurements do
not price.
[Earlier private body publication](../private-body-results/README.md) ·
[Whole-program snapshot costs](../combined-worker-image/README.md).

The [schedule replay](../body-schedule/README.md) measures the body and
call order and prices a synchronous request at each call against
whole-body publication.

## Reproduce

Apply either patch independently at `afdc1f1`. Emit native C with the
preceding compiler (executable hash prefix `0c4006c376a6`).
Use `selfhost/main.goose --stdlib stdlib --target native -O2 --jobs 1`
and Clang 23.1.5 with
`-std=gnu11 -O2 -Wno-parentheses-equality -pthread -lm -ldl`.
The generated C hash prefixes are `5fe1befc7274` and `17a39c19eaf9`.
The executable hash prefixes are `a3d1f71daa77` and `c6e1c2b3f974`.
The timing JSON records launcher hashes. The launchers exec the same
underlying executable for all arms in a given series.

Use the [frozen inputs](../../../2026-11-30/parallel-typechecking/README.md)
at the recorded paths to preserve diagnostic hashes. Run the
[parent timing harness](../../../2026-11-30/parallel-typechecking/measure.py)
on CPUs 0–7 of the Ryzen 7 7800X3D. Set `GOOSE_CHECK_CALL_OPERANDS=1` for the
coordinator initialization arm and `GOOSE_CHECK_CALL_OPERANDS=parallel`
for worker initialization. Clear the variable for both ordinary arms.
Pass `--no-stats` for the cold series. The proof and witness scripts accept
`--mode parallel` for worker initialization. The census uses the current
`selfhost/model.goose`, pinned checked IR and the
[earlier compressed interval trace](../../../2026-11-30/parallel-typechecking/continuations/trace-round-2.tsv.gz).
