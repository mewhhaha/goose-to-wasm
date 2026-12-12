# One front end for a two-job Wasm build

[Build the optional compiler](../../../../selfhost/wasm-jobs/README.md) · [First run](results.json) · [Repeat](repeat.json) · [Run the comparison](measure.py) · [Output and diagnostic checks](checks.json)

The parent parses and type checks once. It passes the typed arrays to a Goose worker at launch, checks lifetimes and validates thread globals. The worker optimizes the program and emits Wasm. The parent joins the worker before writing the output. This is the same `--jobs` interface used by native builds. It can overlap two tasks. Native can also split individual stages across additional threads.

## Full rebuilds

Across eight rounds, the two-job build beat the original serial compiler in **8/8 rounds on wtime-aot** and **7/8 on V8**. The median paired speedups were **1.69×** and **1.25×** respectively. All 80 timed builds produced identical bytes. Native with eight jobs remained fastest.

| Engine and compiler | First run | Repeat | CPU time | Peak RSS |
| --- | ---: | ---: | ---: | ---: |
| wtime-aot, original | 9.020 s | 5.379 s | 7.81 s | 1,015 MiB |
| wtime-aot, earlier two jobs | 6.743 s | 3.603 s | 8.57 s | 1,623 MiB |
| wtime-aot, new one job | 7.998 s | 5.313 s | 7.86 s | 1,027 MiB |
| **wtime-aot, new two jobs** | **5.366 s** | **3.791 s** | **7.98 s** | **1,580 MiB** |
| V8, original | 8.556 s | 5.359 s | 6.35 s | 709 MiB |
| V8, earlier two jobs | 5.450 s | 3.591 s | 7.30 s | 1,616 MiB |
| V8, new one job | 8.844 s | 5.037 s | 6.40 s | 715 MiB |
| **V8, new two jobs** | **7.881 s** | **3.184 s** | **6.50 s** | **1,370 MiB** |
| Native, one job | 3.056 s | 1.973 s | 1.55 s | 396 MiB |
| Native, eight jobs | 2.376 s | 1.707 s | 2.00 s | 620 MiB |

Wall times are medians of four rounds per run. CPU time across all threads and peak resident memory are medians across eight rounds. For paired speedups we divide the comparison time by the new two-job time within each round and take the median of those ratios. Background work used an estimated 15.06 of 16 logical CPUs in the first run and 14.07 in the repeat at the median. Load varied even within rounds. These times describe a busy machine and should stay separate from the [reference self-build chart](../../../RESULTS.md#one-compiler-build).

Using the new compiler with one job as the control gives paired speedups of 1.48× on wtime-aot and 1.46× on V8. Compared with the earlier two-job compiler, doing the front end once reduced median CPU time and peak memory on both hosts. Wall time was less consistent. The new version won 5/8 rounds on wtime-aot (1.25× paired) and 4/8 on V8 (0.99×). The winner by median wall time changed between runs on both hosts.

For now, use one job where memory is tight. The second instance added about 565 MiB on wtime-aot and 661 MiB on V8 over the original compiler. A small follow-up would measure the automatic threshold on a range of program sizes to avoid launches that cost more than they save. Even eliminating the entire measured parent launch interval would save only about 36–42 ms at the median on this workload. Scaling beyond two jobs would require a larger change. Partitioning lifetime checks by function could shorten the longest stage, but each worker would need compact inputs and the compiler would have to merge diagnostics in source order. Copying the whole program per worker would quickly exhaust memory. These follow-ups are estimates.

## Why one launch packet

In the [first trial](queue-trials.json) we sent the arrays over individual queues and left lifetime checking to the worker. Large messages can exceed V8's shared queue capacity. When that happens the worker requests them through the coordinator on the parent event loop. The parent may still be busy compiling. On V8 the worker took 4.20 and 6.97 seconds to receive its inputs under heavy contention. We dropped this variant. The final design passes the arrays as arguments of `thread_spawn_contained`. The output is the only large queue message. The main instance owns all diagnostics and can repeat emission from its checked program if the worker needs a lifetime proof or fails.

We also [reversed the roles](direction.json) with a single launch packet in two V8 pairs. Emitting in the worker took 2.427 and 2.494 s. Checking lifetimes in the worker took 2.677 and 2.809 s. We kept emission in the worker so the parent also retains the checked program for fallback. This small experiment had less CPU contention than the main runs. The alternate guest SHA-256 was `6972845c750e442375ce90d155f6ff38344d579e28faf0a3255266952849f220`.

## How to read the comparison

Each run starts a fresh process, loads and compiles the guest if applicable, then builds the same frozen `selfhost/main.goose` tree at `-O2` and writes Wasm64. We remove the previous output before launch and compare every byte with the original 9,889,200-byte native reference after timing. There is no daemon, watch session, profile or build cache. File system caches can be warm.

The harness rotates the four hosted modes through every position in four rounds, alternating which engine goes first. The hosts advertise eight threads. The original guest runs with one job. The [earlier source-queue prototype](../goose-workers/README.md) runs with two jobs and repeats parsing and type checking. The new compiler runs with one job as a control and alternates `--jobs auto` and `--jobs 8` for the worker trials. The harness requires the worker path in each parallel trial. Native one-job and eight-job controls alternate at the end of each round.

Both hosts run on Linux x86-64 on a Ryzen 7 7800X3D. V8 uses Node 26.13.1. All three guests on V8 use the [same fixed region weights](../goose-workers/README.md#controls-and-verification) with a 16 GiB ceiling. The wtime-aot guests use equal-sized regions under a sparse 256 GiB ceiling. The native compiler, hosts and original guests match the December 12 reference tool hashes. The input revision is `0eed9a5485db7a77426656537a6be75a01aea4b2`.

## Reproduce

Use the [previous experiment's prerequisites](../goose-workers/README.md#reproduce) and a fresh `build/goose-workers` directory. From the repository root, run the commands below. The check script can use an engine cache for the small correctness cases. The benchmark always starts cold.

```sh
export GOOSEW_DAEMON=0
cc=build/bin/goosew
dir=bench/results/2026-12-12
jobs=selfhost/wasm-jobs
out=build/goose-workers
python3 "$dir/goose-workers/prepare.py" "$cc"
python3 "$jobs/build.py" --compiler "$cc" -o "$out/jobs.wasm"
python3 "$jobs/build.py" --compiler "$cc" --v8 -o "$out/vjobs.wasm"
for run in first repeat
do
  python3 "$dir/typed-workers/measure.py" "$cc" || exit 1
  cp "$out/typed-results.json" "$out/$run.json"
done
python3 "$jobs/check.py" "$cc" "$out/jobs.wasm" "$out/vjobs.wasm" "$out/checks.json"
```

The check script also builds the new worker-enabled compiler from its staged sources on both engines. This is a separate correctness check. The timed workload always uses the unmodified compiler sources.
