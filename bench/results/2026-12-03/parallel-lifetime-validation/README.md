# Multi-Core Parallel Cold Lifetime Validation (`2026-12-03`)

## Summary

Cold lifetime checking (`check_lifetimes`) previously parallelized only `life_prepare_bodies` (`gp_life_range`), leaving both fixed-point discovery and post-discovery validation single-threaded. Serial profiling of cold validation showed `96–98%` of validation time (`182–209 ms` on `selfhost`, `349–431 ms` on frozen `blot2`, `469–553 ms` on frozen `squid-lang`) lives inside class-keyed frame evaluations (`life_class_eval`), with bottom-up SCC heights `h=0..23` (`selfhost`) and `h=0..30` (`blot2`/`squid`, below the single monolithic `recordPattern`/`arrayPattern` SCC at `h=31`) offering `63–94%` of validation work in parallelizable waves.

This change adds bottom-up multi-core parallel cold lifetime validation (`life_par_validate`, dispatched via `gp_life_val_dispatch -> gp_life_val_range`) across [`selfhost/checker_lifetimes.goose`](../../../selfhost/checker_lifetimes.goose), [`selfhost/codegen_c.goose`](../../../selfhost/codegen_c.goose), [`selfhost/optimizer.goose`](../../../selfhost/optimizer.goose), and [`selfhost/model.goose`](../../../selfhost/model.goose):

1. **Bottom-up SCC wave planner & monolithic-SCC cutoff (`life_par_build_scc_plan`):** Runs iterative Tarjan SCC over the discovery class-to-class call graph (`par_e_*`, guarded by `p.jobs > 1`), computes per-height SCC weights from `disc_work`, stops parallel waves before monolithic serial SCC bottlenecks (`h_max_scc * 100 >= tot_w * 8 && h_max_scc * 2 > h_w`) and thin top coordinator hubs (`h_f < jobs`), and partitions the remaining heights into `6` equal-weight bottom-up waves.
2. **Giant-SCC peel-off + contiguous DFS wave bucketing (`life_par_build_wave_buckets`):** Peels off individual giant SCCs (`scc_w * rem_b >= rem_w`) into dedicated buckets so they never overstuff a prefix bucket, then partitions remaining SCCs in reverse-topological DFS order (preserving wave-internal call-tree locality and evaluating callees before callers within each bucket).
3. **Exact-context workers with lazy ancestor resolution (`life_par_val_worker`, `life_par_val_run_bucket`, `life_par_ensure_parent_map`):**
   - Workers share `const Program&` and zero-copy read-only `ctx.reads`/`ctx.read_heads`/`ctx.span_slots` tables, use 2-level chunked direct-indexed `sr_dir`/`sr_pool` and `ss_dir`/`ss_pool` (`1,024`-entry lazy chunks instead of dense `ctx.roots.len`/`ctx.sets.len` fills) and `O(1)` 2-level `vis_dir`/`vis_pool`, and register `gp_life_val_dispatch` in `opt_is_parallel_hook` so Goose `-O2` lowers it to `g_cpool_run`.
   - Each task root starts with its exact `first_call_sig` (`rmbase`) and lightweight 1-level stub parent; any deeper validation-only query (`q=0..7`) hitting `map_base < 0` on an ancestor stub lazily maps the ancestor's `first_call_sig` in strict LIFO scope inside `life_class_query` / `life_class_query_roots` and caches the answer in `assume_slots`, eliminating false worker grow-shrink/alias errors and `mq` misses (`0` across all three workloads).
   - Inside workers, `life_kill_field` on frame-0 global roots is skipped while preserving emitted `kind == 7` replay effects (strictly more conservative for shrink checks), and `life_par_val_globs_settled` checks `live_refs`/`live_contents` equality without rejecting globals whose struct fields were killed — raising clean merge coverage to **`99.0%`** (`3,375/3,410`) on `selfhost`, **`97.0%`** (`11,374/11,725`) on `blot2`, and **`95.4%`** (`13,418/14,062`) on `squid-lang`, with `gs_fail = 0`.
4. **Deterministic merge & exact-diagnostic fallback (`life_par_val_merge`, `check_lifetimes`):** Clean worker frames are exported into right-sized flat per-bucket buffers and merged on the main thread in deterministic bucket/frame order; any program that hits a validation error after parallel merging (`par_val_merged > 0 && l.val_errors.len > 0`) returns code `3` and re-runs serial validation so error messages, call stacks, and deduplication order match `--jobs 1` byte-for-byte.
5. **Regression coverage:** Added `test_parallel_lifetime_validation_determinism_and_diagnostics` in [`tests/test_cli_outputs.py`](../../../tests/test_cli_outputs.py) crossing `LIFE_CONCRETE_FRAMES` (`256`) and `class_list >= 128` (`166` class frames across 3 parallel waves, 2-function SCCs, global field kills, and multi-level slice/grow-shrink queries), asserting `--jobs 1 == 4 == 8` byte-identical outputs on `wasm-direct` and `native`, plus byte-identical stderr diagnostics on invalid shrink and grow-shrink store programs.

## Environment & Pinned Inputs

| Item | Identity |
|---|---|
| Host | AMD Ryzen 7 7800X3D (8C/16T, 96 MiB L3), Linux `7.3.5-2-cachyos`, `/usr/bin/clang-23` (`clang version 23.1.5`) |
| Baseline (Batch 2, unprofiled) | Commit `fad69e2db021` built unprofiled single-TU `clang-23 -std=gnu11 -O2` (Goose `-O2`), binary SHA-256 `74e9539cc5fa…` |
| Candidate (Batch 3, unprofiled) | Qualified `goosew` (`fixed_point: true`, `profile_used: false`, Stage 2/3 C SHA-256 `e9afaf6ac30a…`, binary SHA-256 `e474df37c7f7…`) |
| Workloads | Frozen `squid-lang` `fa79b606dc85` (`146.7k` LOC), frozen `blot2-head-probe` (`79.0k` LOC), `selfhost/main.goose` (`71.4k` LOC). 5 alternating paired rounds each on idle host (`0.0%–10.6%` system CPU busy). Raw data: [`results.json`](results.json). |

## Results: Matched Unprofiled Paired Benchmarks (5 Alternating Rounds)

All `squid-lang`, `blot2-head-probe`, and `selfhost` Wasm64 outputs were **100% SHA-256 bit-identical** between baseline and candidate, and `--jobs 1 == --jobs 8` on every workload.

| Workload | Baseline Wall | Candidate Wall | Wall Δ | Baseline `lifetime_ns` | Candidate `lifetime_ns` | Lifetime Δ | SHA-256 |
|---|---:|---:|---:|---:|---:|---:|---|
| **`selfhost` native `-O0 --jobs 8`** | `500.8 ms` | **`469.3 ms`** | **`−6.3%` (`−31.5 ms`)** | `302.4 ms` | **`255.3 ms`** | **`−15.6%` (`−47.1 ms`)** | `j1 == j8` |
| **`selfhost` wasm-memory64 `-O0 --jobs 8`** | `479.1 ms` | **`446.6 ms`** | **`−6.8%` (`−32.5 ms`)** | `296.8 ms` | **`258.3 ms`** | **`−13.0%` (`−38.5 ms`)** | Bit-exact |
| **`blot2` native `-O0 --jobs 8`** | `1,483.5 ms` | **`1,431.4 ms`** | **`−3.5%` (`−52.1 ms`)** | `1,008.2 ms` | **`954.1 ms`** | **`−5.4%` (`−54.1 ms`)** | Bit-exact |
| **`squid` native `-O0 --jobs 8`** | `2,051.8 ms` | **`2,029.7 ms`** | **`−1.1%` (`−22.1 ms`)** | `1,389.3 ms` | **`1,359.5 ms`** | **`−2.1%` (`−29.8 ms`)** | Bit-exact |
| `selfhost` native `-O0 --jobs 1` | `576.7 ms` | `581.3 ms` | `+0.8%` (`+4.6 ms`) | `307.6 ms` | `313.4 ms` | `+1.9%` (`+5.8 ms`) | `j1 == j8` |
| `blot2` native `-O0 --jobs 1` | `1,612.8 ms` | `1,642.7 ms` | `+1.8%` (`+29.9 ms`) | `1,013.1 ms` | `1,038.2 ms` | `+2.5%` (`+25.1 ms`) | Bit-exact |
| `squid` native `-O0 --jobs 1` | `2,300.5 ms` | `2,331.7 ms` | `+1.4%` (`+31.2 ms`) | `1,440.4 ms` | `1,472.0 ms` | `+2.2%` (`+31.6 ms`) | Bit-exact |
| `blot2` `--watch --jobs 8` (prime / 3 body edits med) | `993.3` / `954.1 ms` | **`959.4` / `919.0 ms`** | **`−3.4%` / `−3.7%`** (`lifetime_ns`) | — | — | — | Bit-exact |

> [!NOTE]
> On `squid-lang` and `blot2`, cold lifetime time is dominated by single-threaded discovery (`~67%` of `lifetime_ns`) plus the monolithic `h=31` SCC (`recordPattern`/`arrayPattern`, `~150–172` mutually recursive frames) and top coordinator hubs (`h=32..65`). Parallel validation runs before optimization and removes `~25–35%` of the validation sub-phase on `blot2`/`squid` and `~33–40%` on `selfhost` (where `99.0%` of class frames merge cleanly), yielding `−13.0%` to `−15.6%` `lifetime_ns` (`−6.3%` to `−6.8%` wall) on `selfhost` and `−2.1%` to `−5.4%` `lifetime_ns` (`−1.1%` to `−3.5%` wall) on `blot2`/`squid`.

## Preserved Rejected Experiments

1. **Pre-Pass-1 speculative pre-solving (`sim-goosew`):** Pre-solving class frames before discovery Pass 1 ran without settled argument/global summaries, causing high invalidation rates and net slowdown.
2. **`v1`/`v2` full-ancestor hydration & unfiltered Wave-2 hub overlap:** Hydrating full ancestor call chains per bucket and placing monolithic top-height SCCs (`h=31` `recordPattern`/`arrayPattern`) in parallel waves caused redundant cross-bucket re-evaluation and `65–86 ms` stragglers inside wave barriers.
3. **`v3` zero-`rmbase` prototype:** Dropping `first_call_sig` (`rmbase`) on task roots caused `9,160` validation-only query misses (`q=4/5/3/7`), producing false shrink/grow-shrink errors and mass tainting.
4. **`t10` small-chunk LPT bin-packing (`chunk_cap = wave_w / 32`):** Shattering wave-internal DFS subtrees into tiny `1/32` chunks and LPT-scattering them across buckets doubled duplicate in-wave evaluations (`squid` W3 `481 → 991` evals, `22 → 41 ms`; `blot2` W3 `824 → 1,526` evals, `38 → 52 ms`). Replaced by giant-SCC peel-off plus contiguous DFS prefix-cut.
5. **`v8` `dep_callees` SCC edge-source switch:** Sourcing the SCC graph from `l.dep_callees` dropped transitive `class -> concrete -> class` edges (concrete frames pop `dep_callee_stack` on return), collapsing SCC heights and burning `+315` to `+377 ms` extra CPU on `squid` and `+177 ms` on `selfhost`. Reverted to `life_par_add_edge(l, l.island, target)`.

## Qualification (`scripts/qualify.py --jobs 8`, `2,201.3 s`)

- `bootstrap --verify`: exit `0`, `fixed_point: true`, `profile_used: false` (`c_sha256: e9afaf6ac30a…`)
- `conformance`: `10,790 / 10,801` (`0` unexpected, `11` open known gaps)
- `conformance-native-units-3`: `6,015 / 6,022` (`0` unexpected, `7` open known gaps)
- `conformance-memory64`: `4,771 / 4,779` (`0` unexpected, `8` open known gaps)
- `native-checks`: `54 steps ok` (`43.8 s`)
- `equivalence` vs `v2026.4-15`: `10,061` compared, **`0` non-native diffs** (`2,842` expected `native0`/`native2` C runtime diffs from Batch 1 & Batch 2)
- `unit-tests`: all passed (`474.1 s`, including `test_parallel_lifetime_validation_determinism_and_diagnostics`)
