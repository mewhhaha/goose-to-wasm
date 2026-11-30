# Publish worker-checked prefixes in the ordinary checker

Workers checked and published **107 prefixes containing 327 nodes** in
frozen Blot2. Ordinary checking continued at the first unsupported
statement. This mode ran without requiring the remaining body or callees
to be eligible for a worker. Blot2's full checked IR, Wasm64, and four
warnings matched at one, two, and eight jobs. The experiment did not
produce a repeatable cold speedup.

## Publication boundary

`GOOSE_CHECK_BODY_PREFIXES=1` admits prepared, ordinary bodies even
when the complete signature falls outside the whole-body worker's
subset. Workers use the existing speculative checker until a statement
fails. The next unsupported statement can include an arbitrary call.
The worker rolls back that open statement and the coordinator captures
the typed fields and allocation events for its completed prefix.
Before ordinary checking starts, the coordinator restores the original
syntax so specialization and any fallback see the expected input.

When the ordinary checker enters the function's body and predeclares
its local symbols, it verifies the retained prefix against that entry
point. Publication replays scopes, uses the ordinary declaration
routine to create public local bindings, and allocates return records
in order. Speculative type IDs and argument effects for the suffix stay
under the ordinary checker. Calls and writes end the worker prefix,
and comparisons that may emit a warning stay on the serial path.

## Cost and coverage

| Quantity on frozen Blot2 | Result |
|---|---:|
| Prepared body candidates | 3,632 |
| Captured prefixes | 115 |
| Published prefixes | 107 |
| Published nodes | 327 |
| Serial time of the 107 prefixes | 0.057 ms |
| Worker setup, dispatch, and capture | 1.178 ms |
| Coordinator lookup and publication | 0.204 ms |

The [cost audit](audit.json) uses the same admission and publication
checks. In audit mode, the ordinary checker executes each proposed
prefix and times the interval up to the first untouched statement.
The table uses medians of six traced rounds after one warmup. Same
Wasm64 and warning hashes were required for the control, audit, and
publish modes. The measured serial work is too small to pay for the
current preparation and publication.

The [coverage join](coverage.json) matches worker function IDs to the
[serial trace](../continuations/region-cost.json). Of 7,876 traced
bodies, 2,986 were in the 3,632-candidate set. They accounted for
54.23 ms of body and argument checking, from 129.37 ms in the
representative trace. All work in the 107 bodies with published prefixes
amounted to 1.65 ms. Specialized bodies accounted for 32.55 ms and
fell outside the initial batch. These are traced costs of complete
bodies and their argument regions. The 0.057 ms audit is the measured
portion actually replaced by prefix publication. [Raw coverage](coverage.log.gz)

## Cold timing and verification

In the first [nine-round comparison](timings.json), the paired wall
time changed by −0.69 ms and ordinary checking by +1.73 ms. An exact
duplicate of the disabled control differed by −3.25 ms wall and
−1.18 ms ordinary checking. The speed difference was within control
variation. All runs used the same frozen direct Wasm64 workload at
`-O0 --jobs 8`.

The [repeat on the fixed-point compiler](final-timings.json) paired
nine rounds. Enabling prefixes changed wall time by −1.88 ms and
ordinary checking by +1.48 ms. The duplicate disabled control differed
by −7.06 ms wall and +1.08 ms ordinary checking. Median cold wall time
was about 1.39 seconds across the three arms. The repeat gives no
evidence of a cold speedup.

The [prefix witness generator](witness.py) checks publication and
fallback at one, two and eight jobs. Cases include nested calls, a
callee with a global effect, deprecated and missing names, overloaded
functions, generic specialization order, implicit returns, and
predeclared locals, and an integer-range warning. The [56 witness comparisons](witness.json)
and [frozen Blot2 comparisons](blot.json) used the fixed-point compiler
from final qualification. The [continuation regression](continuation-regression.json)
also checks the earlier resumable call path under its own option.

The initial qualification found that prefix mode displaced the
complete-body mode used for typed entries in the watch cache.
[Failing watch check](watch-failure.txt) · [Initial qualification](qualification-before-watch-fix.json)
The experiment now applies to cold invocations. Watch sessions use the
existing complete-body path. [Final qualification](qualification.json)
reached a fixed point, passed the standard and memory64 conformance
gates with zero unexpected failures, passed all 54 native checks, and
found zero differences in 10,061 output comparisons. The unit suite
passed 198 tests with one optional AOT skip.

## Reproduction and next step

The [Blot2 comparison](blot.py), [cost audit](audit.py), and parent
[timing runner](../measure.py) use the same frozen input and stdlib from
the [original experiment](../README.md). Set `GOOSE_CHECK_WIDE_BODIES=1`
for both benchmark arms. Set `GOOSE_CHECK_BODY_PREFIXES=1` in the enabled
arm. The audit also uses `GOOSE_CHECK_BODY_PREFIXES=audit`, which checks
candidates and times the existing serial checker at their boundaries.
Enable `GOOSE_CHECK_BATCH_STATS=1` for audit counters and unset it for
wall timing. The [coverage instrumentation](instrument-coverage.py)
runs in a scratch copy and the [join](join-coverage.py) takes its stderr,
Wasm output, and the earlier traced intervals.

The short-term publication result shows that lexical and allocation
state can cross this boundary while the ordinary checker keeps effect
and diagnostic order. Retaining more prefixes alone has limited reach.
A larger implementation needs multiple regions per body with the live
types from the ordinary checker, including after calls and in newly
specialized bodies. The next useful benchmark is the checking time
covered by those regions after accounting for preparation and ordered
publication. The first prefix of each function covers too little work.
