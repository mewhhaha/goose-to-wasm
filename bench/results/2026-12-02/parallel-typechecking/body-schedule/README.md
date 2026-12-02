# Price call-by-call scheduling on frozen Blot2

Giving workers every available body prefix and still sending every call
through the ordered checker saves **15.6 ms** in an eight-job replay with
free handoffs. The replay has 167,954 handoffs. Its break-even budget is
about **93 ns per crossing**, or 186 ns for a request and its return. A
two-thread test on separate physical cores takes 203 ns per round trip
to transfer two integers and return their sum. That leaves no room for
checker bookkeeping on this schedule.
[Replay data](replay.json) · [Channel measurements](mailbox.json).

## What the compilation trace shows

Three fresh direct Wasm64 builds record the same 344,685 exclusive regions
across 7,876 body entries. The trace marks parent and child body entry and
return, whether a body has a prepared header before ordinary function
demand, and the calls whose selection and conversion open no new body and
append no types, specializations, effects, or diagnostics. These lengths
do not detect all reads and in-place writes. A completed callee is another
prerequisite for admitting a call in the replay.

The measured regions total 254–268 ms across captures. They include body
checking before late validation and exclude lifetime analysis. All three
traced Wasm64 outputs and their four warnings match the frozen reference.
A separate full checked IR dump matches the reference as well.
[Verification and pins](verification.json) · [Trace 1](trace-1.tsv.gz) ·
[Trace 2](trace-2.tsv.gz) · [Trace 3](trace-3.tsv.gz).

## How much ordering affects overlap

The replay preserves the observed order within each body and makes a caller
wait for each nested body check. It uses one coordinator and seven workers.
Early workers can start from the 3,660 already prepared function headers,
while other bodies wait for ordinary demand. The coordinator remains in
observed order. The demand-only control reproduces each serial trace exactly
with free handoffs.

| Scheduling policy | Crossings or publications | Saved with free handoffs | Saved with a charge |
| --- | ---: | ---: | ---: |
| Early bodies, all calls ordered | 167,954 | 15.6 ms | −18.0 ms at 200 ns per crossing |
| Also keep settled single-target calls with no conversion indicated local | 77,886 | 21.5 ms | 6.0 ms at 200 ns per crossing |
| Also keep other settled calls with no new rows local | 58,516 | 25.7 ms | 14.0 ms at 200 ns per crossing |
| Apply the preceding policy to selected prepared bodies only | 4,198 | 8.2 ms | 4.0 ms at 1 µs per crossing |
| Check in private body arenas and publish whole results | 7,876 | 220.4 ms | 97.0 ms at 20 µs per publication |

Savings are medians of differences from each capture's own serial total.
Negative savings are slower. Selecting prepared bodies uses trace timing
to retain about 425 functions with at least 40 µs of local work and 5 µs
per modeled transition. A compiler would need a way to select them before
checking. The whole-body policy is substantially more optimistic. It
removes the per-call coordinator dependency, consumes private callee
results, and leaves publication in observed body completion order. This
assumes a future implementation can represent unobserved shared state
dependencies and replay canonical allocations in order inside those
publications. It charges for delivery on top of measured body work, and
omits scratch creation, cache contention, failed speculation, and global
read validation. Its 97 ms is a simulated opportunity.
[Replay algorithm](schedule.py).

On the channel benchmark, batching 16 requests costs 234 ns per round
trip across physical cores, or 14.7 ns per request. A single exchange
between sibling threads costs 87 ns. The siblings share execution
resources, and the 16-request figure depends on all 16 requests being
ready at the same time. Neither measurement includes checker work.
[Channel source](mailbox.c) · [Raw timings](mailbox.json).

## Implications for the checker

A smaller experiment can let a private checker run through calls to
settled callees whose types and effects it can validate, and admit only
workers with long local runs. Its scope is on the order of 4–8 ms in the
replay, before validation and installation. Examples worth screening
include `ownBytes` and `checkEngineBody`, which each have about 0.8–1.0 ms of
worker-side regions in the second trace, excluding nested bodies. The old
operand-only preparation could not claim those full regions.
[Operand experiment](../call-operands/README.md).

The larger design should keep checking, allocation, and effect discovery
in a body-local arena and exchange typed dependencies rather than suspend
at every call. It needs a canonical publication log of local type and
specialization keys, with ordered ID assignment and invalidation when a
read changes. Workers can run multiple bodies while a dependency is
outstanding. Start with one batch of prepared functions with reused
callee summaries, then allow one typed specialization request across an
ordered boundary and compare its checked rows against the ordinary
checker. The successful archived four-body experiment already displaced
real work but had enough copying and verification cost to obscure cold
gains. This replay explains why adding a synchronous call round trip
inside each body is unlikely to improve that result.
[Four live bodies and cold series](../post-check-handoff/README.md).

The [lower-body follow-up](../lower-body-batch/README.md) installs
four results from one worker and measures the cost of moving their
full checker rows at ordered demand.

## Reproduce

Copy the top-level `selfhost` sources at `3092c7c` into scratch storage,
with `native` and `bootstrap` alongside them for embedded files. Run
[instrument.py](instrument.py) from the scratch root. Emit the compiler
to C using the executable identified in [verification.json](verification.json)
with `--target native -O2 --jobs 1` and the repository stdlib. Build the C
with Clang 23.1.5 using
`-std=gnu11 -O2 -Wno-parentheses-equality -pthread -lm -ldl`.

Run the instrumented compiler with `GOOSE_CHECK_REGION_TRACE=1` and
`taskset -c 0-7`. Use the frozen entry and standard library paths and
flags in the verification report. Collect the stderr lines starting with
`CHECK_REGION`, `CHECK_MARK` and `CHECK_READY_CALL` in original order and
compress with `gzip -n`. The remaining lines are compiler warnings.

```sh
python3 "$study/schedule.py" "$tmp/replay.json" "$study"/trace-{1,2,3}.tsv.gz
clang-23 -std=c11 -O2 -Wall -Wextra -Werror -pthread "$study/mailbox.c" -o "$tmp/mailbox"
python3 "$study/run-mailbox.py" "$tmp/mailbox" "$tmp/mailbox.json"
```
