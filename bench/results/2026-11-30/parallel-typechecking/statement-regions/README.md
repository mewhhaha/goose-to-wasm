# Parallel checking across statement boundaries

Checking later statements in the same worker dispatch increased publication to
618 regions on frozen Blot2. The serial checker spent only 0.183 ms on those
statements. Preparing and publishing the results took 3.40 ms. The change
produced no repeatable cold speedup, so the implementation is archived as a
[patch](experiment.patch) against `d2075f2`.

## What the workers checked

A worker scanned a prepared body once and kept completed statements in a
private relocation slice. It rolled back each unsupported statement and
continued at the next one. Later statements could use a scalar local declared
by an earlier call or write. Before publishing a statement, the serial checker
verified the local's identity, type, assignment and flow facts. Ordinary
checking still handled calls, writes and specialization in their original
order. The dispatcher processed entire body windows, with no jobs per statement.

Of 3,632 candidate bodies, workers captured 661 regions in 454 bodies.
The coordinator published 618 regions containing 1,568 checked nodes. The
[audit run](audit.json) checked the same subset in the serial checker and
measured its original cost. Timings below are medians of six rounds. Elapsed
phase times and captured counts come from the stats-enabled runs.

| Measurement | Time |
|---|---:|
| Original serial checking for the adopted regions | 0.183 ms |
| Building the batch and running the workers | 2.995 ms |
| Validating and publishing | 0.407 ms |

The [paired cold run](paired.json) used seven measured rounds with the stats
counters disabled. All arms used the same Clang 23.1.5 `-O2` executable and
frozen inputs, eight jobs pinned to logical CPUs 0–7, and direct Wasm64 `-O0`.

| Mode | Median cold (ms) | Paired cold delta (ms) | Paired checking delta (ms) |
|---|---:|---:|---:|
| Control | 1,533.83 | 0.00 | 0.00 |
| Duplicate control | 1,575.53 | +21.20 | −0.87 |
| Statement regions | 1,529.66 | −9.76 | +1.57 |

The individual cold changes ranged from −34.47 to +45.93 ms, and lifetime
analysis varied between arms. The checking delta excludes lifetime analysis.

[Blot2's complete checked IR, Wasm64 and four warnings](blot.json) matched at
1, 2 and 8 jobs. [Targeted witnesses](witness.json) also matched checked IR,
native C, Wasm64 and diagnostics around late statements, overloads, generic
specializations, mutable effects, shadowing, deprecated calls and errors.
The patch did not proceed to full qualification after the performance screen.

## Reproduction

Apply `experiment.patch` to `d2075f2`. Emit the candidate from the verified
`d2075f2` compiler as native C with `-O2 --jobs 1` and compile it with
`clang-23 -std=gnu11 -O2 compiler.c -lm -ldl -pthread`. Use the pinned inputs
and flags from the [parent experiment](../README.md). Run [audit.py](audit.py),
[blot.py](blot.py) and [witness.py](witness.py) with the candidate executable.
For [measure.py](../measure.py), set `GOOSE_CHECK_WIDE_BODIES=1` in all wrapper
arms and `GOOSE_CHECK_BODY_REGIONS=1` in the candidate arm. Leave
`GOOSE_CHECK_BATCH_STATS` and the other checker toggles unset.
