# Prepared call matching and qualified names

Parallel workers prepared exact matches for ordinary calls with one
non-generic target. A body worker could also resolve qualified names in
the read-only namespace tables and continue checking without asking the
coordinator to bind the name. These changes removed the second worker
dispatch on frozen Blot2 and kept seven completed bodies. The timed
builds showed no repeatable cold speedup.

## Call work on Blot2

The [ordinary checker trace](call-cost.json) recorded the successfully
selected calls and their exclusive argument, selection and conversion
and effect intervals. Its Wasm64 and four warnings matched the reference.
Costs are for one instrumented run. They describe whole phases, including
work the prototype could not displace.

| Call cohort | Calls | Arguments (ms) | Selection (ms) | Conversions and effects (ms) |
|---|---:|---:|---:|---:|
| All recorded successful selections | 69,057 | 26.24 | 59.49 | 32.17 |
| One prepared target, exact argument types | 39,622 | 12.70 | 10.90 | 14.55 |
| Same shape, target already checked at selection | 35,757 | 10.23 | 8.62 | 11.07 |
| Exact prepared extern target | 190 | 0.03 | 0.08 | 0.03 |

The [prototype](experiment.patch) used the existing native pool to
prepare signature recipes. The ordinary checker still resolved the
callee and typed arguments. It validated the recipe against the
actual types, argument shapes and current signature before using the
prepared choice. An already-checked target with an empty environment
and no need to resolve nonlocal exits could reuse its body, recording
the same edge in the ordinary checker. Exact scalar arguments whose
values could not be folded could skip repeated adaptation.

The [audit](audit.json) exercised 13,369 call choices and asserted they
agreed with ordinary selection. The ordinary choice itself took 0.94 ms
on that cohort. Preparation took 0.39 ms in the enabled run. The
enabled run reused the already-checked callee 10,361 times, elided 4,048
scalar argument adaptations and skipped 4,501 empty effect scans.

## Qualified call handoff

The other path resolved qualified names inside the existing body worker.
The coordinator still published each call in its normal order and
ordinary checking handled unsupported callees. Blot2 with the original
continuations had 19 suspensions, including 17 resolved by the
coordinator. Seven bodies were committed, three after the second
dispatch. With worker lookup, the two remaining suspended bodies fell
back to ordinary checking. The same seven bodies and seven qualified
call sites were committed in the first batch.

Full checked IR, Wasm64 and all four warnings matched across one, two
and eight jobs with [call recipes alone](blot.json) and with
[both paths](combined-blot.json). The [44 witness checks](witness.json)
covered ordered generic specializations, overloaded calls, callee
effects, nested arguments, deprecation warnings and missing-callee
errors, along with native C and Wasm64 output.

## Paired timing

[Eight measured rounds](paired.json) used one Clang 23.1.5 `-O2`
executable, the same frozen inputs, eight jobs pinned to logical CPUs
0–7, and direct Wasm64 `-O0`. The control used the original call
continuations and primitive widening.

| Mode | Median cold (ms) | Paired cold change (ms) | Paired checking change (ms) |
|---|---:|---:|---:|
| Control | 1,463.93 | 0.00 | 0.00 |
| Duplicate control | 1,484.43 | +25.61 | +0.36 |
| Prepared call matching | 1,484.85 | +37.66 | −0.65 |
| Worker qualified lookup | 1,497.06 | +46.59 | −0.81 |
| Both | 1,477.75 | +27.71 | −0.08 |

Checking time excludes lifetime analysis. Other builds were active on
the host. Paired lifetime differences were larger than the checking
differences. The prototype stayed as an archived patch after the
performance screen, with targeted equality checks and no full
qualification.

## Lexical state for the next body worker

A [separate trace](lexical-cost.json) priced ordinary value-name lookup.
It found 229,215 lookups and measured 11.12 ms in total, including
instrumentation. Simple locally owned names in original bodies accounted
for 162,237 lookups and 7.94 ms. A standalone lookup index can reach
only part of that cost. Resolving declaration identity in advance is
more useful for giving the ordinary body checker stable references in
a private arena.

The architectural path keeps that checker running across calls with
immutable bindings and explicit shared-state requests. It needs node,
scope, symbol and effect publication alongside the call match. A
worker can start with allocated local bindings and an already-checked
callee, then verify continuation after the coordinator changes a shared
fact. The 30 ms across the three phases for exact already-checked calls
is a workload measurement.

## Reproduction

Apply `experiment.patch` at `c49cb97` and emit native C with the
verified baseline using `-O2 --jobs 1`. Build with Clang 23.1.5 at
`-O2`. Run the [parent timing harness](../measure.py) with
`GOOSE_CHECK_WIDE_BODIES=1` and
`GOOSE_CHECK_CALL_CONTINUATIONS=1` in every arm. Set
`GOOSE_CHECK_PREPARED_CALLS=1` and
`GOOSE_CHECK_PREBIND_QUALIFIED=1` in the applicable arms.

To regenerate the call trace, apply
[trace-regions.py](../continuations/trace-regions.py) and
[trace-calls.py](trace-calls.py) in a scratch base, build with the same
flags, then set `GOOSE_CHECK_REGION_TRACE=1` for the frozen Blot2
compilation. [summarize-calls.py](summarize-calls.py) uses the compressed
[trace log](call-trace.log.gz), compiler executable and Wasm artifact.


The lexical trace uses [trace-lexical.py](trace-lexical.py) on the
unmodified base with `GOOSE_CHECK_LEXICAL_COST=1`.
[summarize-lexical.py](summarize-lexical.py) reads
[the raw log](lexical-trace.log.gz) and the corresponding executable
and Wasm module.
