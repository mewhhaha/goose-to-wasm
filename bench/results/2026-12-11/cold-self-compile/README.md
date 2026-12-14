# Cold self-compilation through wtime-aot

The standard compiler finished **1.06× faster** at the median of eight
paired cold runs. It finished first in seven pairs and saved a median
128 ms per pair. This leaves most of the 10× goal open. The same-run
baseline sets a 253 ms target. Compiling the guest module alone took
423 ms, before executing any Goose code.

One fresh process loads the Wasm64 compiler and builds all 48 source files
(1,426,478 syntax nodes) with `-O2`. Each timed run reads the same frozen
tree, runs the checks and writes all 9,887,347 output bytes. The harness
deletes the previous output and compares every byte with the native
reference outside the timer. Cold includes engine compilation, startup and
shutdown. No compiler daemon, watch mode, PGO, region profile, build cache,
precompiled code or reused instance is involved in the cold runs.
The OS file cache was left alone.

## Standard runner

| Full build or phase | Baseline median | Updated median | Median paired speedup |
|---|---:|---:|---:|
| Cold wall time | 2.535 s | 2.290 s | 1.06× |
| Cold CPU time, all threads | 6.161 s | 5.924 s | 1.02× |
| Cold engine compilation | 0.420 s | 0.423 s | 1.02× |
| Execution inside the cold engine | 2.048 s | 1.838 s | 1.06× |
| Lifetime phase inside that execution | 0.863 s | 0.711 s | 1.10× |
| Separate precompiled control | 1.964 s | 1.835 s | 1.06× |
| Native compiler, one job | 0.861 s | 0.871 s | 1.01× |
| Native compiler, eight jobs | 0.721 s | 0.656 s | 1.00× |

[All trials](results.json) rotate the four modes, reversing the build
order each round. Each speedup is the median of the eight individual
baseline/candidate ratios. The two time columns are independent medians.
Load on the shared machine fell from 24.9 to 9.8 during the run, so
comparing those columns alone exaggerates the improvement. The data show
no clear overall native speedup. Avoid comparisons to the absolute times in
[earlier measurements on a different input](../selfhost-wtime-aot/README.md).
The [preliminary controls](control.json) overlapped qualification and are
excluded from the table. The precompiled control only reuses engine machine
code. It still compiles the entire tree. Phase times are seconds,
`typecheck_s` excludes lifetimes and RSS is in KiB.

## What changed

Earlier guest samples attributed about 8% of time to the two relevant
functions together. Eliminating their redundant work looked worth a few
percent overall. Instrumentation on the frozen compiler found two causes.

* Shrinking an array searched all live local reference holders before
  checking scope. Class frames now keep their own holders in cell order.
  The original bitset search handles concrete frames that can share the
  scope. Visits fell from 4,067,948 to 379,107. The same 379,107 candidates
  survived visibility checks and the same 302,015 reached the alias test.
* Each walk deduplicated reference types, costing 18,186,780 comparisons
  across 134,961 walks. The checker now does that work when constructing
  each list. It keeps first-seen element order and preserves byte slice
  handling even when a byte reference appears first.

The candidate lifetime phase was faster in all eight cold pairs. The
remaining median cold guest costs include 711 ms for lifetimes, 632 ms for
Wasm emission, 265 ms for other checking, 148 ms for optimization and
68 ms for parsing. No one of those phases can close the gap by itself.

## Private workers

[Six separate cold pairs](parallel.json) used the
[private snapshot runner](../parallel-wasm-emission/README.md) for both
sides. These compare the previous compiler with one job against the
updated checker plus four emission workers. Timing fields are milliseconds.

| Cold metric | Previous compiler | Combined experiment | Paired speedup |
|---|---:|---:|---:|
| Wall | 2.265 s | 1.925 s | 1.17× |
| Wasm emission | 622 ms | 320 ms | 1.96× |
| CPU | 5.934 s | 6.128 s | 0.96× |
| Peak RSS | 1,035 MiB | 1,755 MiB | — |

The combined experiment won four of six wall-time pairs and all six
emission pairs. Median peak RSS increased by 721 MiB before rounding.
This variant depends on private compiler layout and a special host.
The standard runner keeps its existing behavior.

Could the same workers speed up lifetime validation? In three
[diagnostic compiles](waves.json) the four-job planner scheduled six
dependent waves of four buckets. We timed each bucket serially in Wasm.
The median sum was 510 ms. Taking just the slowest bucket in each wave
gives an optimistic 201 ms with perfect overlap and zero worker overhead.
Actual emission workers needed 43 ms at the median to start and copy
their inputs. Paying that six times would cost 258 ms before merging
results. Validation data sizes can differ, so this is a cost estimate,
not an observed parallel validation time.

## Other experiments and next steps

* [Binaryen 133](binaryen.json) reduced the baseline module from 9.89 to
  7.57 MB using `wasm-opt --all-features -O3`. We expanded compact imports
  to ordinary imports for this engine. In two reversed pairs, median engine
  compilation rose from 0.474 to 1.121 s. The first, incompatible module
  was rejected before execution. The offline optimizer's own time is
  excluded, making this an optimistic comparison.
* [Five host pairs](engines.json) tested Rust thin LTO and
  `-C target-cpu=native` on the same updated compiler during qualification.
  Median paired cold speedup was 1.006×. Neither experiment was adopted.
  The two diagnostic files use seconds and KiB.
* A small follow-up would reduce repeated local bookkeeping in
  `wb_reuse_body`. Its earlier 4.5% guest sample share suggests a low
  single-digit gain at most. A few days of work would need to preserve
  local numbering and relocation offsets.
* A larger redesign could keep immutable compiler inputs available across
  worker waves, with private mutable scratch and ordered merges. That
  requires a portable worker interface and validation of error ordering.
  Budget weeks for a prototype. The timing model above suggests up to
  roughly 0.31 s of validation savings in the diagnostic workload. Cold
  engine compilation would still require separate work. In a diagnostic
  run with `WTIME_AOT_TIMINGS=1`, SSA optimization and register allocation
  dominated worker CPU. The engine already used 16 workers.

## Checks and reproduction

[Qualification summary and matched logical fingerprints](checks.json)
cover the uncommitted checker change against
`755c04b45ef71cf2fd48ef229a01437f57a818ab`. Bootstrap reached a fixed
point without PGO. All 10,721 equivalence cases matched. Default
conformance passed 11,717 of 11,719 and memory64 passed 4,773 of 4,779,
with zero unexpected failures. All 54 native checks passed. Unit tests
ran 246 cases with seven skips. The six lifetime checkpoints matched
within each job count (one and eight), including frame 2,000 and final
validation. Both the new native executable and the new Wasm guest
rebuilt the updated module byte for byte.

Linux x86-64, Ryzen 7 7800X3D, Clang 23.1.5, Rust 1.99.1 and wtime
`58fac262e258579772f3b4535919c4a6e9f5e458`. The two Wasm digests are in
[results.json](results.json). Stock host SHA-256 was
`b7801867cc2f88138de0e1323dd2ef5b5a577cad61f17d16b4e1f7d5e6e0de71`.
The native baseline was built from `531b1a2`, which has identical compiler
sources to `755c04b`. Both guest compilers were built with that native
executable. The worker experiment uses the identical frozen source files
from `531b1a2` and checks its own module hashes.

At the commit introducing this report, run from the repository root with
the toolchains above. Each destination must be fresh. The second benchmark
builds the private Linux host and requires the standard Cargo target path.

```sh
export GOOSEW_DAEMON=0
unset CARGO_TARGET_DIR
dir=bench/results/2026-12-11/cold-self-compile
git worktree add --detach build/cold-reference 755c04b
(cd build/cold-reference && python3 scripts/bootstrap.py --verify)
base=build/cold-reference/build/bin/goosew
.venv/bin/python scripts/qualify.py --output-dir build/qualify-cold --baseline "$base" --since 755c04b --jobs 8
candidate=build/qualify-cold/bootstrap/bin/goosew
cargo +1.99.1 build --release --locked --manifest-path host/wtime-aot/Cargo.toml
host=host/wtime-aot/target/release/goose-wtime-aot
python3 "$dir/reproduce.py" "$base" "$candidate" "$host" build/cold-standard
python3 "$dir/reproduce.py" "$base" "$candidate" "$host" build/cold-workers --parallel
git worktree remove build/cold-reference
```

[The chart](large_codebases_compile.svg) uses only current full-build medians
alongside the separately labeled Dec 8 workloads. Regenerate it with
`python3 "$dir/plot.py"`.
