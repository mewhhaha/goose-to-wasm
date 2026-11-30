# Checker continuations at a qualified call

The experimental worker can suspend at an unresolved qualified call,
preserve already checked statements, and resume while preserving the
existing call publication order. It commits
three resumed bodies on the frozen Blot2 workload and keeps Wasm64,
checked IR, and warnings byte-identical across worker counts. This
advances the continuation design
from the [chunking experiment](../chunking/README.md). It remains opt-in
through `GOOSE_CHECK_CALL_CONTINUATIONS=1`.

## Implementation and results

The first worker dispatch checks function bodies in exclusive syntax
windows. If a qualified call needs binding, the worker rolls back the
open statement and keeps its earlier relocations, events, active locals,
and control state. The coordinator uses the ordinary namespace lookup to
bind qualified names. A second dispatch reconstructs the retained scratch
state from the relocations and restarts at the open statement. Calls
still publish through the existing dependency walk and depth-first event
replay. A prepared scalar extern can now be handled at its call event
by the ordinary serial checker. The worker accepts exactly typed integer
arguments and bitwise operations needed to reach the Blot2 scalar call
chain. An unavailable callee, ambiguous call, or unsupported expression
returns the body to ordinary checking.

The first [statement-only prototype](statement-only.patch) intercepted
direct qualified calls in root statements. It suspended 13 Blot2 bodies,
all before retaining a checked node. The version that suspends inside
nested expressions found 19 calls and captured 28 checked nodes before
the open statements. The early callee filter showed that all 28 nodes
belonged to requests for unavailable callees.

| Frozen Blot2 at eight jobs | Suspended | Resolved for resumption | Captured nodes | Retained after binding | Resumed bodies committed |
|---|---:|---:|---:|---:|---:|
| Immediate statement values | 13 | 13 | 0 | 0 | 0 |
| Nested calls, early callee filter | 19 | 6 | 28 | 0 | 0 |
| Prepared scalar externs and exactly typed bitwise operands | 19 | 17 | 28 | 28 | 3 |

The early-filter variant completed two resumed checks, with four total
committed bodies. The scalar extern variant completed seven resumed
checks and committed three of them, raising the total to seven bodies. Each tested mode emitted identical direct
Wasm64, full checked IR, and the same four warnings at one, two and eight
jobs. [Statement-only checks](statement-only-blot.json) · [Nested prefilter checks](region-blot.json) · [Early-filter checks](final-blot.json) · [Scalar extern checks](scalar-extern-blot.json)

The witness contains 76 candidate bodies that cross qualified calls, four
of which are reached by the program. Those four committed after
resumption. The resumed worker reused 1,292 checked prefix nodes across
the candidates. In the nested case, an ordinary call precedes the
suspension in the open statement, so its partially written call event is
rolled back and replayed. Ordered effectful, overloaded, deprecated, and
missing-call cases check the ordinary fallback. Generic instantiations in
the same program guard the publication sequence. The [44 comparisons](witness.json)
cover checked IR, native C, Wasm64, warnings, and errors at one, two and
eight jobs. The [same checks](scalar-extern-witness.json) passed with
prepared scalar externs enabled.

## Cold timing

For the [variant before enabling prepared externs](qualified-only.patch),
twelve alternating paired rounds on the [same frozen input](../README.md#reproduction-and-correctness)
compared the opt-in path with the same executable's ordinary body batch
mode. Both used primitive signature widening. Member-site work was
disabled. The timing ends with direct Wasm64 compiler emission.

| Mode | Median wall (ms) | Median ordinary checking (ms) |
|---|---:|---:|
| Continuations off | 1,531.3 | 248.9 |
| Continuations on | 1,504.1 | 249.8 |

The paired wall delta was −6.91 ms and the paired ordinary checking
delta was +3.69 ms. The lifetime phase moved by −16.54 ms between paired
samples. The run establishes no repeatable cold gain from this change.
[Raw timings](final-timings.json)

The first scalar extern run paired 12 rounds under host contention.
Ordinary checking changed by −5.28 ms paired and cold wall by +2.98 ms.
Individual wall differences ranged from −253 to +793 ms. These samples
cannot establish a performance gain. [Raw timings](scalar-extern-timings.json)

The nine-round repeat included a second copy of the exact same control.
The duplicate control differed by +34.04 ms paired in cold wall time and
−7.93 ms in ordinary checking. The enabled mode differed from the first
control by +4.65 ms cold and −11.27 ms in ordinary checking. The machine
also had other CPU-heavy jobs during that run. The repeated control
bounds the interpretation of the apparent checking reduction and there
is no repeatable cold improvement. [Repeat with duplicate control](scalar-extern-aa.json)

## Remaining serial cost

The [exclusive trace](region-cost.json) times the current serial checker
and ends an interval when entering a call, entering a nested function,
or moving to the next part of a call. The instrumented build emitted
identical Wasm64 and warnings. The table reports medians from three
samples. The measured checker phase includes additional setup and
instrumentation work. These are time categories and do not prove that
any given interval can execute independently.

| Region | Total (ms) | Median interval (µs) | 95th percentile (µs) |
|---|---:|---:|---:|
| Body expressions between calls | 93.76 | 0.48 | 3.48 |
| Call receivers and arguments | 35.60 | 0.20 | 1.24 |
| Overload resolution and specialization | 70.84 | 0.21 | 2.50 |
| Default handling, conversions, and effects | 33.72 | 0.26 | 0.94 |

The body and argument phases together account for 129 ms. Only about
16 ms of that work falls in individual intervals of at least 50 µs.
Grouping by body raises the 50 µs cohort to about 63 ms across 470
functions. This favors workers that retain body state across multiple
regions and share a dispatch. One pool job per expression interval would
add substantial handoff overhead. Keeping call resolution and effects
serial, perfect eight-way execution of the 129 ms cohort could save at
most about 113 ms before scheduling and data movement. This is an
estimate of the opportunity, not a measured speedup.

The trace records one representative round as [raw intervals](trace-round-2.tsv.gz)
with function node, interval node, phase ID, and nanoseconds. The
[trace source](trace-regions.py) and [runner](measure-regions.py) reproduce
all three rounds.

[Full qualification](qualification.json) reached a compiler fixed point,
passed 10,790 of 10,801 standard rows and 4,771 of 4,779 memory64 rows
with zero unexpected failures, and compared 10,061 outputs with zero
differences. All 54 native checks passed. Of 199 unit tests, 198 passed
and one optional AOT test skipped.

## Reproduction

Build the experimental sources with `scripts/bootstrap.py --verify` or
emit `selfhost/main.goose` as native C at `-O2 --jobs 1` and use Clang
23.1.5 at `-O2`. Use the pinned inputs and flags from the parent experiment.
The [Blot2 comparison](blot.py) and [witness generator](witness.py) use
`GOOSE_CHECK_WIDE_BODIES=1` and exercise the continuation toggle. The
[parent timing harness](../measure.py) accepts two wrappers setting the
same environment except for `GOOSE_CHECK_CALL_CONTINUATIONS`; leave
`GOOSE_CHECK_BATCH_STATS` unset for timed runs.

## Remaining work

Prepared scalar externs make the retained prefix observable in real
functions. The 28 captured nodes put a tight bound on the work displaced
by this batch. Extending the same whitelist one operation at a time
offers little leverage against the full checking phase.

To reach larger bodies, publish a verified prefix at the coordinator's
normal checking boundary and let the existing checker execute a call
that needs specialization or effects. A continuation after that call
needs the resulting binding and flow state. The coordinator must retain
normal scope, symbol, and specialization order. It also needs a fallback
at the next unopened statement when a speculative assumption fails.
