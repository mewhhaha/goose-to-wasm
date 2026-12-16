# Parallel builds and portable compiler capacity, December 16

## Scope and method

The timed builds use the same frozen source tree, standard library and embedded native headers from [Snapshot 94](https://github.com/mewhhaha/goose-to-wasm/tree/ece5e605af51f5d449adff33f1401d9ba17daad1). Both drivers are unprofiled split C builds produced with the Snapshot 94 compiler and Clang 23.1.5 on a Ryzen 7 7800X3D. Each round alternated which driver ran first. The daemon was off. The host was heavily loaded, so treat small wall-time changes as inconclusive. The [opening chart](../../../../README.md) uses earlier, lighter-load measurements on different inputs.

## Clang scheduling

The old driver launched up to 16 Clang processes, then waited for all of them before starting the next batch. In a [diagnostic trace](pilots.json) of the compiler build, the 62 source files took 26.12 s from first launch to last completion. Summing individual durations and dividing by 16 gives 10.74 s, an optimistic lower bound with those durations. A simple simulation based on file size estimated 15.99 s. The prototype finished in 17.22 s. The tracing wrapper failed while recording the baseline link, after all compiles had finished. The comparison below uses fresh, unwrapped builds.

The new driver schedules only cache misses, largest first, assigning each to the worker with the fewest bytes so far. The workers run independent command lists. Linking still follows the manifest. A failure prevents both linking and cache publication. A shared queue might balance unusually expensive small files better, but would require another process scheduler or a platform-specific launcher.

| Median self-build | Old batches | Independent workers | Faster pairs |
| --- | ---: | ---: | ---: |
| `-O2`, runtime cached | 65.67 s | 45.35 s | 3/4 |
| `-O0`, runtime cached | 9.86 s | 8.66 s | 4/4 |
| `-O2`, all objects cached | 3.39 s | 3.64 s | 0/4 |
| `-O0`, all objects cached | 3.15 s | 3.15 s | 1/4 |

[Four rounds](clang.json) cover the default Linux `--target c --run --cc clang-23` path through printing usage and exiting. Only the runtime object was primed. Each immediate repeat reused all the objects but had to relink. We checked the binary hash on the repeat and ran each rebuilt compiler on the frozen inputs outside the timer. All builds at the same optimization level produced identical executables.

The 30.9% lower `-O2` median came with 3.4% more CPU time. In the first pair the candidate took 49.07 s against 43.17 s. Other workloads used an estimated 13.46 logical CPUs during candidate builds and 14.30 during baseline builds, so the data cannot isolate a precise scheduling gain. The cached path has no Clang work to schedule. In [12 additional pairs](warm.json) sharing one fully primed object cache, `-O2` medians were 2.64 s before and 2.50 s after (7/12 faster). All object timestamps were unchanged and the linked binaries were identical. The initial warm regression did not repeat consistently.

## Checking and emitting Wasm

Two full-tree walks for defer diagnostics accounted for about 9% of main-thread samples in a 15-run `--check` profile. The checker now skips the call graph when no long-distance return can seed it. The lifetime pass skips searching a function for defers if every result position has fixed size. Tuple positions are checked separately.

| Frozen self-build | Before | After | User instructions before → after | Faster pairs |
| --- | ---: | ---: | ---: | ---: |
| Check | 821 ms | 799 ms | 3.04 → 2.85 billion | 4/8 |
| Direct Wasm64, one job | 1,560 ms | 1,347 ms | 5.65 → 5.46 billion | 7/8 |
| Direct Wasm64, auto | 919 ms | 885 ms | 6.03 → 5.84 billion | 4/8 |

[Eight rounds](frontend.json) measured fresh processes. Instruction counts exclude kernel work. The strongest evidence is the 6.2% reduction in check instructions and the single-job improvement. Parallel wall time varied with contention.

## File scheduling

Workers used to take every Nth source. They now claim the next file from the existing atomic counter, keeping ownership through installation. The compiler still assigns identifiers and source ranges in serial traversal order. The goal is to reduce sensitivity to import order.

[Two controls](imports.py) each have 32 imports, four with 4,000 functions each and the others with ten. We timed source loading and parsing through `--dump` with eight workers over [32 alternating pairs per order](imports.json). Times include startup and writing the same small root module.

| Large module positions | Round robin | Shared queue |
| --- | ---: | ---: |
| 0, 8, 16, 24 | 99.30 ms | 71.90 ms |
| 0, 9, 18, 27 | 65.77 ms | 68.91 ms |

Across both orders the 90th percentile fell from 133.6 to 90.2 ms. Median CPU time rose from 42.08 to 46.29 ms. The queue helps uneven work and costs a little when files already balance. On [48 pairs loading the compiler itself](parse.json), medians were 149.69 and 154.75 ms, with a queue win in 22 pairs. Earlier [pilots](pilots.json) favored the queue on that workload. There is no consistent self-parse speedup.

## Wasm64 data regions

[The capacity sweep](regions.json) built the candidate source with the native Snapshot 94 compiler. The portable compiler then compiled Snapshot 94. Node 26.13.1 rejected a 256 GiB maximum and its 16 GiB equal-share layout exhausted region 273. Across 1,002 regions, equal division left about 17 MB apiece, while region 274 ultimately needed over 104 MB.

The training build used Wasmtime 50.0.1 with a 256 GiB virtual limit to collect high-water marks. Using these measurements with the existing region allocator let Node rebuild the same module at **4, 2 and 1 GiB**. All three outputs matched the native SHA-256. These are linear memory limits, not process RSS or speed measurements.

The [optional builder](../../../../scripts/build_profiled_wasm.py) trains from the current checkout, verifies a full self-build in Node without instrumentation and publishes the local file only on success. Its default 2 GiB leaves headroom over the smallest successful run. All [eight examples](examples.json) outside the training set also matched native emission. Other workloads may exhaust different regions. The release layout stays unchanged.

## Reproduction

Use the same Snapshot 94 native compiler to build both drivers. In a checkout of each revision, run the following with a separate empty temporary directory for each build. The generated compiler prints usage and exits with status 2 because it received no arguments.

```sh
mkdir -p build
GOOSEW_DAEMON=0 /path/to/snapshot94/bin/goosew selfhost/main.goose --stdlib stdlib \
  --target c -O2 --cc clang-23 --jobs 12 -o build/driver --run
```

From the candidate checkout, with Linux x86-64 instruction counters available, run the comparisons. Use `ece5e60` and `b7082e2` for the end-to-end drivers, and `475ef7b` and `6b6dce7` for the parser-only experiment. The import benchmark uses the same standard library as the two revisions. The capacity experiment needs Node and the Python requirements.

```sh
d=bench/results/2026-12-16/throughput
python3 "$d/compare.py" "$BASE_DRIVER" "$NEW_DRIVER" build/frontend.json --modes load check 1 auto --rounds 8
python3 "$d/compare.py" "$BASE_DRIVER" "$NEW_DRIVER" build/clang.json --modes clang2 clang0 --rounds 4
python3 "$d/warm.py" "$BASE_DRIVER" "$NEW_DRIVER" >build/warm.json
python3 "$d/compare.py" "$CHECKER_DRIVER" "$QUEUE_DRIVER" build/parse.json --modes load --rounds 48
python3 "$d/imports.py" "$CHECKER_DRIVER" "$QUEUE_DRIVER" >build/imports.json
.venv/bin/python "$d/regions.py" "$SNAPSHOT94" >build/regions.json
```

[Pilot data](pilots.json) keeps the exploratory comparisons separate. `base`, `defer`, `queue` and `lanes` add the checker, parser and Clang changes cumulatively. Each parser trial records wall and CPU milliseconds. The first parser series used all cores, the second CPUs 2–7. The driver pilot adds parse, typecheck, lifetime, optimization and emission milliseconds where available. Those phases overlap. Trace rows give the filename, source bytes, start and end seconds relative to the first compile.
