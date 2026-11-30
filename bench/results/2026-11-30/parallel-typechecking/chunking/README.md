# Checker chunking on cold Blot2

Changing the size or weight of the existing buckets had little effect. The
member-site pass takes about 1.7 ms in workers. Whole-body speculation takes
about 31 µs. The original grouping is already within about 0.12 ms of the
ideal bound computed from the observed bucket durations. The worker passes
cover only a small fraction of the checker.

## Worker scheduling

The pool dynamically claims contiguous batches of rows. The experiment
changes the number and boundaries of those rows. The weighted layout
balances estimated AST span, using reserved node capacity for whole
bodies. The serial control runs just these two passes on one participant
while the rest of the compile still uses eight jobs.

| Layout | Member buckets | Member planning (ms) | Member dispatch (ms) | Body buckets | Body planning (ms) | Body dispatch (µs) |
|---|---:|---:|---:|---:|---:|---:|
| Existing | 32 | 1.839 | 1.706 | 32 | 0.444 | 31.3 |
| Coarse | 8 | 1.832 | 1.790 | 8 | 0.441 | 32.8 |
| Fine | 128 | 1.833 | 1.668 | 110 | 0.475 | 34.0 |
| Weighted | 32 | 1.908 | 1.701 | 32 | 0.510 | 31.9 |
| Serial control | 32 | 1.813 | 4.708 | 32 | 0.466 | 58.0 |

The table uses medians from seven profiled rounds after one warmup. Planning
covers selection, allocation, and row construction before dispatch. The
ideal estimates apply a bound of the larger of the longest bucket and
total bucket time divided by participants. They hold measured bucket costs
fixed and omit synchronization. The default ideal was 1.597 ms for members
and 18.4 µs for bodies. A faster handoff could help the two passes by
tenths of a millisecond. The absolute ceiling from eliminating both worker
intervals is 1.74 ms. [Summary](summary.json) · [Raw profile](profile.json.gz)

The [untraced sweep](timings.json) compared the same probe executable for
ten paired cold rounds after one warmup. The reference median was 1,370 ms
wall, including 240 ms of ordinary checking and 1,019 ms of lifetime
analysis. Deltas below are medians of per-round differences.

| Layout | Cold wall delta (ms) | Type-check delta (ms) |
|---|---:|---:|
| Coarse | +4.28 | -0.26 |
| Fine | +6.47 | -0.09 |
| Weighted | -4.20 | +1.52 |
| Serial control | +3.65 | +2.93 |

The weighted layout's small cold wall reduction came with 1.52 ms more
time in ordinary checking. The result does not establish a speedup.
All 55 runs emitted identical Wasm and warning bytes. The default, fine,
and weighted builds also matched the frozen reference on checked IR,
native C, diagnostic order, and the Fibonacci Wasm produced by the Blot2
guest through `goose-wtime-aot`. [Verification results](verification.json)

## Where the work stops

The member pass scans 636,966 nodes and proposes 16,743 resolutions.
The checker uses 14,584 results after validating the receiver. It still
visits every one of those expressions to perform ordinary checking.
Extra lookup latency was a small part of the cost of those bodies.

The body pass visits 505 expressions over 110 admitted bodies. Workers
reject 103 bodies. Of those, 40 stop before writing any tentative node.
The rejected bodies write a total of 111 tentative nodes that get rolled
back. Seven bodies finish worker checking and four commit. These counts
are identical across all five layouts.

| Innermost rejected expression | Bodies | Example boundary |
|---|---:|---|
| Binary operation | 42 | `ulebLen` compares a `u64` parameter with a literal. The worker only accepts `i64`, `bool`, and `f64` operands here. |
| Call | 26 | `inferenceBudget` calls a qualified function. The worker only binds a simple name with a single eligible callee. |
| Block | 18 | The `equal` overloads in `support/structural.goose` use tail expressions. The worker requires explicit returns. |
| Name | 8 | `relaxedSimdEnabled` reads a global. The worker binding path accepts its own initialized locals and parameters. |
| Integer literal | 7 | `boolByte` returns `1` as `u8`. The worker initially checks a bare integer as `i64` and requires an exact result type. |
| Cast or assignment | 2 | The worker restricts casts and stores to its scalar subset. |

These are first rejected expression kinds. They can contain multiple
unsupported behaviors, so the counts do not predict how many would commit
after adding one operation.

## What to change

The lowest-effort experiments are already measured. More, fewer, or weighted
buckets change member dispatch by roughly 0.12 ms among parallel layouts. Adding one
of the missing scalar cases might make a few more of the 110 bodies eligible
for installation. Even a worker that handled all 110 would leave the great
majority of Blot2's bodies on the coordinator.

A larger experiment should checkpoint a checkable region, such as a
straight-line block with known local types, at a call or control-flow
boundary. A worker can retain its completed typed changes and its local
state there. The coordinator should handle unresolved overload selection,
specialization, and caller-visible effects in the existing order, then
resume the worker with the resolved call. The first slice can use a real
Blot2 call that currently triggers fallback and compare checked IR,
specialization order, warnings, and output bytes at one and eight jobs.
Measure serial work displaced and coordinator time as well as total wall
time. This requires a resumable checker and relocatable typed output.
The previous [architecture estimate](../README.md#full-body-checking) puts
an ideal upper bound of 224 ms on the measured body work. It is a separate
estimate and excludes the cost of creating and resuming continuations.

## Reproduction

The probe uses the same frozen Blot2 source, scratch adaptation, standard
library and direct Wasm64 flags as [the original experiment](../README.md).
Run [instrument.py](instrument.py) in a scratch copy of `c7bfda7`. Emit
`selfhost/main.goose` as native C at `-O2 --jobs 1`, then compile the C
with Clang 23.1.5 at `-O2` without PGO. The artifact hashes in the raw
data identify the binary and inputs.

Run [profile_chunks.py](profile_chunks.py) with the resulting compiler,
the frozen entry point and its stdlib. It verifies the runtime actually
used the requested bucket counts. For timing without tracing, use the
[parent benchmark harness](../measure.py) with wrappers setting
`GOOSE_CHECK_PARALLEL_FIELDS=sites`, `GOOSE_CHECK_WIDE_BODIES=1` and
`GOOSE_CHUNK_LAYOUT` to `default`, `coarse`, `fine` or `weighted`.
For the serial arm, use the default layout and add `GOOSE_CHUNK_SERIAL=1`.
Leave `GOOSE_CHUNK_PROFILE` and `GOOSE_CHECK_BATCH_STATS` unset.
