# Parallel Wasm emission inside wtime-aot

Four workers reduced the median full build from **2.47 s to 2.17 s** with
the compiler precompiled, and from **3.46 s to 3.15 s** cold. Wasm
backend work ran about 1.9× faster. Precompiled peak RSS grew by 729 MiB
and total CPU time increased. Keep this as an experiment while exploring
cheaper input sharing. A 10× gain would require a 0.25 s precompiled build.
Even free emission would leave roughly 1.73 s of other work.

## One full self-compile

The stock compiler and the prototype each compile the frozen `531b1a2`
selfhost and stdlib to Wasm64 at `-O2`. Each trial starts a fresh process
and reads the whole program. Both pass `--jobs 4`. Stock Wasm dispatch is
serial. The prototype uses four private Wasm instances only during
function emission. Both run in the same benchmark host with a 256 GiB
virtual limit per instance. No profile, compilation daemon, watch state
or cached compiler output is involved. Precompiled runs reuse the AOT
machine code for the compiler. Cold runs include building that machine code.

| Measurement | Stock | Four workers | Paired speedup |
|---|---:|---:|---:|
| Cold full build | 3.464 s | 3.146 s | 1.11× |
| Precompiled full build | 2.465 s | 2.171 s | 1.13× |
| Guest execution, precompiled | 2.429 s | 2.133 s | 1.13× |
| Wasm backend, precompiled | 733 ms | 404 ms | 1.87× |
| Total CPU, precompiled | 2.343 s | 2.692 s | 0.89× |
| Peak RSS, precompiled | 540 MiB | 1,269 MiB | |
| Peak RSS, cold | 1,022 MiB | 1,760 MiB | |

Parallel emission was faster in all twelve pairs. Total wall time improved
in all six precompiled pairs and five of six cold pairs. The cold timings
include variable engine startup. Each worker received 167 MB. They returned
16.3 MB in total. With the compiler precompiled, the last worker finished
copying by 55 ms at the median, and the parent finished merging at 275 ms.

Six pairs per mode alternate which compiler goes first. Times are medians,
and speedups are medians of the six within-pair ratios. Other builds ran on
the machine. The paired comparisons are more useful than comparing times
against [the earlier run on a different revision](../selfhost-wtime-aot/README.md).
[Raw measurements](results.json) include wall and CPU time, Linux peak RSS,
emission time, guest and engine time, plus elapsed time to the last worker
copy and to the final merge. `merged_ms` includes the worker computation.

## How it works

The native compiler already groups functions by estimated work. The
[guest adapter](dispatch.goose.in) reuses the same batches. The parent
stops at dispatch, after preparing the tables and output slots. The
[host](batch.rs) starts a new store and instance per worker, copies the
activation stack, mutable globals and live prefixes of fixed regions, and
preserves the small control records at the ends of the regions. The
workers write only to their own linear memories. Each returns the used
parts of six arrays containing results, bodies, calls, requests, payload
and relocations. The parent merges in source order before the usual
packing and fixups.

This is a **benchmark-only build**. The [builder](prepare.py) instruments a
copy of the pinned source and links the internal Wasm calling convention
directly into the experiment. The context pointer and SIMD slice are
private implementation details. The script checks exact module hashes
before building a runner that accepts only those images. There are no
changes to the standard compiler, public Goose ABI or shipped host.

## What moved the time

These separate precompiled controls have three trials each. Load varied
sharply during the sweep. The table shows memory costs and where time went
within each control. It cannot establish an optimal worker count.

| Control | Median backend | Median peak RSS |
|---|---:|---:|
| Instrumented guest, serial | 989 ms | 540 MiB |
| Four workers, repeated pushes and full live copy | 1070 ms | 2,626 MiB |
| Four workers, bulk resize and full live copy | 685 ms | 2,927 MiB |
| Two workers, sparse copy | 712 ms | 947 MiB |
| Four workers, sparse copy | 685 ms | 1,268 MiB |
| Six workers, sparse copy | 787 ms | 1,595 MiB |
| Eight workers, sparse copy | 540 ms | 1,916 MiB |

The first attempt reserved the buffers by pushing each element. Bulk
resizing removed most of that overhead. The second change skipped large
zero-filled spans in fresh memory and used ordinary pages for sparse
regions, requesting huge pages only for large contiguous ranges. On this
Linux machine transparent huge pages were set to `always`. Touching one
footer per region otherwise committed far more memory than the payload.
Page hints and zero skipping are measured together in the controls.

The small follow-up would be to rebalance the current two buckets per
worker. It can recover at most the difference between average and slowest
worker time and adds scheduling overhead. The larger change is to provide
a versioned snapshot of compiler inputs, with immutable pages backed once
and private output and scratch regions per worker. Avoiding three extra
copies would save around 500 MB of payload at four workers. Even eliminating
the entire copy interval would save at most about 55 ms on the precompiled
median. This is primarily a memory opportunity. It would require explicit
runtime support for the snapshot lifetime and worker isolation.

## Reproduce

Linux x86-64, 4 KiB pages, kernel 7.3.8-1-cachyos, Ryzen 7 7800X3D,
Rust 1.99.1 and wtime `58fac262e258579772f3b4535919c4a6e9f5e458`.
The unprofiled Clang 23.1.5 bootstrap compiler had SHA-256
`55bb58753f06ef535df01e0f13b0e4c5261c20b6c91b3d2de5824a0d4aa603c1`.
The experimental runner had SHA-256
`6444f849140ad3d8a4ebda7f6cd449f5822ac96e12781106ac9e4b86246812f8`.

From the repository root with this experiment present, use a fresh build
directory and a native compiler from the pinned revision. The commands
below build it and run the complete experiment.

```sh
dir=bench/results/2026-12-11/parallel-wasm-emission
git worktree add --detach build/emit-baseline 531b1a26a47e98f61d08b20aa75145921a8c2e20
(cd build/emit-baseline && python3 scripts/bootstrap.py --verify)
python3 "$dir/prepare.py" build/emit-baseline/build/bin/goosew
python3 "$dir/measure.py"
git worktree remove build/emit-baseline
```

[measure.py](measure.py) writes `build/parallel-emission/results.json`.
All 48 runs matched, including three warmups. Each run compares the entire output with the 9,887,347-byte native-built
reference. It also checks the worker count on every parallel run.
The measurement covers this one compiler workload. General programs,
watch-mode invalidation, diagnostics on errors, and other engines would
need independent qualification before enabling this in normal builds.
