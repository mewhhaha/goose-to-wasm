# A full Goose self-compile on wtime-aot

One fresh process compiles the entire compiler to optimized Wasm64, including
reading sources, checking all functions, lifetime analysis and writing the
9,882,104-byte result. The input is fixed at
`5a2a724b26623f37cc843054326919ba4a284ff6` for both compilers. It covers
48 files and 1,426,263 syntax nodes. No daemon, watch session, source cache,
PGO, region profile or batch reuse.

## Results

Each row gives the two median times and the median of the six individual
baseline/candidate ratios. The ratios compare neighboring trials so they
can differ from the ratio of the two medians. Modes rotate between pairs
to spread out the effect of changes in load.

| One full build | Baseline | Updated | Paired speedup |
|---|---:|---:|---:|
| wtime-aot cold | 3.067 s | 3.043 s | 1.01× |
| wtime-aot precompiled | 2.550 s | 2.433 s | 1.07× |
| Guest execution with precompiled module | 2.511 s | 2.395 s | 1.07× |
| Lifetime phase inside that guest | 1.099 s | 1.009 s | 1.10× |
| wtime-aot cold with `--fast` | 5.906 s | 5.481 s | 1.09× |
| Native compiler, 1 job | 1.262 s | 1.236 s | 1.01× |
| Native compiler, 8 jobs | 0.914 s | 0.886 s | 1.03× |

Peak RSS for a precompiled self-build fell from
554 to 531 MiB.
Median peak RSS for cold builds was 1,019 MiB. The engine took 0.549 s
to compile the updated module from scratch and 0.023 s
to load precompiled code. With `--fast` these cold builds spent
0.413 s compiling and 5.010 s in the guest,
compared with 2.409 s in the normal cold guest.

[Raw paired trials](results.json) alternate which compiler runs first.
All times are seconds. Wall time includes process startup, engine work and
output. `guest_s` is the host timer around the compiler's entry point.
`engine_compile_s` includes module loading on a precompiled run.
`typecheck_s` excludes `lifetime_s`. RSS is the Linux peak in KiB.
Phase medians need not sum to elapsed time. The machine was shared with
other builds. Small differences in wall time should be treated cautiously.

The [initial run](initial.json) overlapped bootstrap and qualification.
Across six precompiled pairs the median wall time went from 2.380 to
2.241 s and lifetime analysis from 1.068 to 0.941 s. Four cold pairs went
from 3.563 to 3.441 s. The table above uses the final rotating run after qualification.

In the [grouped follow-up](grouped.json) after qualification, load changed
between modes. Median wall times for the updated compiler were 3.06 s
precompiled and 2.99 s cold. This reversal prompted the rotating schedule
above. Use `--grouped` to repeat the earlier schedule. Across all three
runs the updated precompiled build was faster in 16 of 20 pairs (median
ratio 1.07×) and the cold build in 11 of 16 (1.02×). The lifetime phase
improved in 19 of 20 precompiled pairs. The eight-job native result was
noisier, with 8 wins in 12 pairs and pooled medians of 0.897 s before
and 0.907 s after. There is no clear eight-job wall-time gain.

## What changed

* The runner previously limited each instance to 16 GiB. A full self-compile
  exhausted an individual fixed region even with a 64 GiB module. Allowing
  256 GiB of sparse virtual address space in both the module and runner
  made the workload possible. Both sides use this identical configuration.
  The default host limit remains 16 GiB. Eagerly committing the entire
  256 GiB failed. Node 26.13.1 rejected the 4,194,304-page module at its
  262,144-page limit. This configuration is specific to capable memory64 hosts.
* In 772 samples from three diagnostic wtime-aot runs, `life_fresh` accounted
  for 5.1% and `life_record_global_shrink` for 1.6%. That suggested a
  single-digit percentage opportunity. The checker now reuses the list of
  value-bearing breaks collected during preparation. It builds that list on
  demand in contexts without a prepared list. A hash index finds duplicate
  global shrink checks while retaining the original diagnostic order.
* No other single function dominated. The next samples included
  `wb_reuse_body` (4.5%), `life_held_into` (4.1%) and `life_shrink_array`
  (3.8%). Building the compiler with `-O0` slowed a trial. `-O1` gave similar
  guest time to `-O2` in a single trial. `--wasm-bundled-host` produced
  identical bytes. All measured trials use the same `-O2` Goose settings.

A [separate engine check](engines.json) ran the same candidate module
against the same frozen input with both engines precompiled. The four
alternating pairs used `RAYON_NUM_THREADS=2` and compared entry-point time
only. wtime-aot (`wt`) took 3.66 s at the median and Wasmtime 50.0.1 via
`scripts/run_wasmtime.py` (`wm`) took 5.07 s. All outputs matched. Load varied
substantially during qualification. wtime-aot finished first in all four
pairs, so switching to Cranelift showed no evidence of a shortcut to 10×.

## Distance to 10×

The precompiled guest would have to complete the job in
0.251 s to reach 10×. Cold engine compilation
alone exceeded the cold target of 0.307 s.
The next low-effort experiment is to reduce repeated local-variable
bookkeeping in `wb_reuse_body`. Its sample share puts the likely gain in
single digits, even if most of that work disappears. Reusing the wrong
local can change Wasm execution, so byte comparison matters.

The larger opportunity is to separate the immutable inputs to function
emission from mutable compiler state. The [compiler pool](../../../../selfhost/parallel.goose)
uses serial dispatch in Wasm. Native emission went from 0.247 s with one
job to 0.075 s with eight. If the hosted backend achieved that same
ratio, it would save roughly 0.51 s of its 0.74 s.
This is an estimate. It needs a new worker protocol and deterministic
assembly of function bodies and relocations. Copying the full syntax tree
into every private Wasm instance could erase the saving.

Even eliminating the 1.01 s lifetime phase and 0.74 s backend
entirely would leave about 0.65 s at these median timings.
Reaching 10× on fresh builds requires changes across the frontend, lifetime
analysis, code generation and cold engine startup.

## Correctness

The harness compares every result byte for byte with the frozen compiler.
Both native compilers produced the updated compiler with SHA-256
`bb54592cd8eab5ae1cc0bdd5833dfc126f1510a1352330b17b64304f9008fb74`.
Two successive wtime-aot self-compiles on the **updated** sources reproduced
all 9,887,347 bytes. The old and new hosted compilers also produced identical
Wasm and identical execution output for `examples/maze.goose` and
`examples/sorting.goose`.

[Logical lifetime fingerprints](fingerprints.txt) matched at all six
checkpoints on the frozen compiler, including 2,000 frames, discovery and
validation. Separate instrumented copies used the
[logical fingerprint helper](../../2026-11-17/lifetime-compact-reads/tools/logicalfp.py)
with the current pass boundaries and one native job.

Qualification passed with `scripts/qualify.py --since 5a2a724 --jobs 8`
and the previous native compiler as `--baseline`. Native bootstrap reached
a C fixed point. There were zero differences in 10,721 comparisons,
54 successful native checks, 11,717/11,719 default and 4,773/4,779
memory64 cases with only known gaps. The unit suite ran 246 tests with
13 skips. All six wtime-aot host tests passed, including memory growth at
the configured limit and invalid limit values.

## Reproduce

Linux 7.3.8-1-cachyos, Ryzen 7 7800X3D, Clang 23.1.5, Rust 1.99.1, wtime
`58fac262e258579772f3b4535919c4a6e9f5e458`. Use a checkout of this change
and a clean checkout of the baseline. Both bootstrap toolchain manifests
reported `profile_used=false`. The protocol uses the same runner on both
sides, including the higher memory limit. Precompiled runs reuse only the
machine code of the compiler. Cold runs compile the module on every launch.

```sh
base=5a2a724b26623f37cc843054326919ba4a284ff6
work="$PWD/build/self-measure"
mkdir -p "$work/frozen"
git archive "$base" 'selfhost/*.goose' stdlib native | tar -x -C "$work/frozen"
git worktree add --detach "$work/previous" "$base"
(cd "$work/previous" && python3 scripts/bootstrap.py --verify --build-dir "$work/base")
python3 scripts/bootstrap.py --verify --build-dir "$work/current"
cargo +1.99.1 build --release --locked --manifest-path host/wtime-aot/Cargo.toml
python3 bench/results/2026-12-11/selfhost-wtime-aot/measure.py \
  "$work/base/bin/goosew" "$work/current/bin/goosew" \
  host/wtime-aot/target/release/goose-wtime-aot "$work"
git worktree remove "$work/previous"
```

The driver writes `$work/results.json`. See the [host example](../../../../host/wtime-aot/README.md#rebuild-the-compiler-inside-wtime-aot)
for a single self-compile. [plot.py](plot.py) reads the recorded results and
the [Dec 8 campaign](../../2026-12-08/compile-speed-campaign/README.md) to
regenerate the combined large-build chart.
