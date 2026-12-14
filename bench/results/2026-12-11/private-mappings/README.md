# Private worker mappings for cold Wasm64 self-compilation

Four emission workers became ready in **2.93 ms** instead of **85.5 ms**.
The parent stopped sending 167,104,279 bytes of input to each worker.
Sampled peak physical memory fell by **660 MiB**. This did not give a
consistent full-build speedup over the copying implementation. All changes
here are isolated to the benchmark.

## What ran

One new Linux x86-64 process reads the compiler module, compiles it with
wtime-aot, instantiates it, then uses it to rebuild the complete Goose
compiler at `-O2`. This includes parsing, type and lifetime checking,
optimization, Wasm emission, file output and process teardown. No PGO,
per-program region profile, precompiled machine code, watch session,
daemon, incremental compilation or batch reuse. File system caches were
left alone. The driver deletes the output before each trial and compares
all 9,889,200 bytes with a native-built reference outside the timer.

[Six rounds](results.json) rotate the seven cases and reverse adjacent
rounds. Each speedup is the median of the six within-round stock/case
wall time ratios. The other columns are independent medians in seconds.
Load averages at round start ranged from 40.5 to 55.4 on a 16-thread
machine. Even the stock compiler ranged from 4.80 to 7.68 s. Use the
matched controls for comparisons, and treat small differences cautiously.

| Compiler and host | Wall | Engine | Lifetime | Wasm emission | CPU | Speedup | Wins vs stock |
|---|---:|---:|---:|---:|---:|---:|---:|
| Stock | 5.963 | 1.181 | 1.876 | 1.440 | 7.324 | 1.00× | — |
| Copy inputs, 4 workers | 5.235 | 1.353 | 1.730 | 0.596 | 7.687 | 1.12× | 5/6 |
| Private mappings, 4 | 7.323 | 1.339 | 2.833 | 1.015 | 7.690 | 0.77× | 2/6 |
| Also parallel validation, 4 | 6.539 | 1.590 | 2.702 | 0.981 | 8.403 | 0.87× | 2/6 |
| Private mappings, 8 | 6.205 | 1.414 | 2.156 | 0.824 | 7.645 | 0.95× | 2/6 |
| Also parallel validation, 8 | 6.343 | 1.594 | 2.413 | 0.682 | 8.615 | 0.97× | 2/6 |
| Private mappings, 8, fewer engine optimizations | 5.916 | 1.509 | 2.116 | 0.634 | 7.217 | 1.07× | 4/6 |

### Back-to-back check

The fastest new candidate in that comparison used eight workers for
emission, serial validation and fewer engine optimizations. We compared
it directly with stock in [eight more pairs](paired.json), reversing the
order each time. It won **five of eight**, with a median paired speedup of
**1.26×**. Individual ratios ranged from 0.53× to 1.69×. Independent wall
medians were 4.121 s for stock and 3.913 s for the candidate. Median paired
CPU speedup was 1.05×. Emission sped up 2.77× at the paired median and
won seven pairs. Engine startup won five pairs. The spread between runs
does not support a reliable 26% improvement for general use.

The 10× goal on that baseline is 412 ms. Median candidate engine
compilation alone took 826 ms, and the guest still spent 1.500 s in
lifetime analysis. No change to worker setup alone can reach the target.

A low-effort follow-up would test whether retaining a small number of
large worker allocations between validation waves reduces CPU costs.
The third wave was the slowest at four workers (257 ms median). Even a
25% reduction there would save only about 64 ms and could increase peak
memory. A longer project would replace full per-worker validation state
with compact read-only function summaries and ordered deltas. That
could address a larger part of the lifetime phase, at the cost of a new
compiler interface and proof that results and diagnostics stay identical.
Both estimates are prospective. The engine would still need a separate
reduction in compilation work.

## What the mapping changes

The [earlier worker prototype](../parallel-wasm-emission/README.md)
copied live region prefixes and footers. Here the parent linear memory
uses a sparse Linux `memfd`. Each fresh worker gets a private mapping of
that file, at the same offsets in its own address space. The parent stays
suspended. Dropping private pages dirtied by the worker's data segments
reveals the parent's current bytes. The worker starts with a copy of the
mutable globals. Page faults bring in data as needed, and stores create
private copies. Workers return their used result prefixes. The parent
applies them in bucket order only after all worker stores have gone away.
The Wasm instances have separate memories. This design adds no shared
Goose heap and changes no language rules.

Ready time is the slowest worker's elapsed time from dispatch until it
can call the guest. The old timer used whole milliseconds. The new one
uses microseconds. The **29× setup ratio** excludes subsequent page faults,
work, transfers and merging. Those costs count toward wall time.
[Separate memory samples](memory.json) read `smaps_rollup` at roughly
20 ms intervals, one run per case. Proportional set size (PSS) divides
shared pages among mappings, while RSS can count them repeatedly.
Sampling can miss a short peak.

| Case | Sampled peak PSS |
|---|---:|
| Stock | 996 MiB |
| Copy inputs, 4 | 1,765 MiB |
| Private mappings, 4 | 1,104 MiB |
| Private mappings, 8 | 1,109 MiB |
| Private mappings and parallel validation, 4 | 1,111 MiB |

Validation needs dependency information during discovery. Enabling
workers only at the final dispatch gave an incomplete schedule and was
discarded. The measured version records dependencies, runs all six
ordered waves and transfers both the result counts and valid prefixes
of partially filled buckets. Each wave starts new stores. Parallel
validation increased CPU time. The [negative check](check.py) inserted
a live slice invalidation into a temporary copy of the compiler. After
six waves, exit status, stdout and the diagnostic matched stock exactly,
apart from the separately captured worker timing lines.

## Other trials and limits

* [Process workers](fork-screen.json) initially hit Linux memory
  commitment limits on the sparse 256 GiB reservation. Using
  `MAP_NORESERVE` on a scratch runner let them run. Starting processes
  for each round still took tens of milliseconds even with file backing.
  The threaded implementation avoids those repeated forks.
* [Engine screening](engine-screen.json) used the same compiler input,
  with two opposing orders during high load. It included the pinned
  engine with private mappings, the lighter loop pass group, jemalloc
  5.4.0, gperftools 2.19.3 and an independent stock-host build against
  wtime `dd42e745d32f1d63ec9139d58401c9d80f8826b3`. These are exploratory
  runs. The seven-way comparison uses the system allocator throughout.
* The `lean8` control omits a group of optional late x64 transformations
  including loop rotation and vectorization in the engine's SSA optimizer.
  It retains engine validation and memory checks. The Goose compiler
  still produces the same fully optimized result. The change did not
  reliably reduce engine wall time in the six rounds.
* This prototype depends on Linux, the private compiler ABI, specific
  function ordering and twelve mutable globals. It accepts only three
  pinned guest images. The worker adapter exposes internal exports in
  the experimental images. The output being compared has no such edits.
  The reproduction runner additionally rejects module lists to keep one
  parent per process. Its binary digest therefore differs from the
  original seven-way runner. No public host, seed or release defaults
  changed.

## Reproduce

The frozen input and compiler sources are
`0eed9a5485db7a77426656537a6be75a01aea4b2`. The unprofiled native
compiler was built with Clang 23.1.5. The host uses Rust 1.99.1 and
wtime `58fac262e258579772f3b4535919c4a6e9f5e458` on a Ryzen 7 7800X3D.
[Guest SHA-256 checks](guest.py) cover all three compilers. Both the
copying and mapping hosts use the same emission module. The build
script archives its own copy of wtime and leaves the Cargo checkout
and sibling repositories unchanged.

From the repository root, with Python 3.12 or later and a fresh
`build/private-mappings` directory, use the commands below.

```sh
export GOOSEW_DAEMON=0
dir=bench/results/2026-12-11/private-mappings
git worktree add --detach build/mapping-baseline 0eed9a5
(cd build/mapping-baseline && python3 scripts/bootstrap.py --verify)
python3 "$dir/build.py" build/mapping-baseline/build/bin/goosew
python3 "$dir/check.py"
python3 "$dir/measure.py"
python3 "$dir/paired.py"
python3 "$dir/memory.py"
python3 "$dir/summary.py" build/private-mappings/results.json
git worktree remove build/mapping-baseline
```

The timing scripts write under `build/private-mappings`. Run them
sequentially. `summary.py` without arguments reads the archived results.
