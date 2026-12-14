# Continue here

Standing rules are in [AGENTS.md](AGENTS.md).

## Where it stands (2026-12-14)

- **Latest release: `v2026.6-4` (Snapshot 93, [record](selfhost/results/2026-12-14/snapshot-93/README.md)):**
  - Consolidates PR #20 ([`next-wave`](bench/results/2026-12-14/next-wave/README.md)) and PR #21 ([`higher-concurrency`](bench/results/2026-12-14/higher-concurrency/README.md)): optimizer inline call templates, `CheckGlobalSlot` / `LifeStmtSym` / `u64` validation bitmask, resident `-O2` `--watch`/`--daemon` (`94.2 ms` warm edit / `1.93 ms` repeat), dual independent native thread pools (`g_cpools[2]`), 16-core `--jobs auto`, speculative overlap for `wasm-direct` / `--target c` (`1.17×–1.24×`) / `aot-x64` (`1.27×–1.30×` at `auto`) / `aot-aarch64`, deferred validation with zero-copy text/tokens (`-32 to -50 MiB` peak RSS), parallel `LifeBodyCol` prep fusion, and multi-worker work-stealing portable Wasm64 streaming emission (`--slim` `4.79 MB`).
  - Quiet `v2026.6-4` profiled self-build & 80-run reference benchmarks ([report](bench/results/2026-12-14/v2026.6-4/README.md)): **`0.269 s`** Direct Wasm64 (**`967×`** vs pinned `260.51 s` upstream Goose `v2026.6` + Clang), **`0.555 s`** native Linux x64 via in-process `wtime-aot` (**`470×`**), **`0.271 s`** native `--jobs auto` (`0.280 s` `j=8`), **`0.493 s`** cold FastCompile `--jobs auto` (`worker_join = 0.0 ms`), **`0.626 s`** regular `wtime-aot`, **`0.814 s`** V8, and **`0.421 s`** cached `wtime-aot` `--jobs auto`.
  - Qualified (`664.5 s`, `11,717 / 11,719` default conformance, `3,961 / 3,961` upstream `v2026.6` rows, `6,940 / 6,940` **100%** split-native, `4,773 / 4,779` memory64, `0` unexpected failures, `54` native checks ok, `254` unit tests ok, `8/8` `test_native_c_codegen` + `test_wasm_peephole`, `10/10` `host/rust` ok, `0` failed `wtime-aot-ffi`, plain upstream Goose `v2026.6 check` `rc=0`, verified profiled Clang 23 fixed-point seed + portable Wasm64 `goosew.wasm`).
- **Previous release: `v2026.6-3` (Snapshot 92, [record](selfhost/results/2026-12-14/snapshot-92/README.md)):**
  - Major compiler-speed and Direct Wasm codegen release: frontend/lexer/checker/lifetime/optimizer/emitter speedups (`221ce5d`..`233c2a2`), Direct Wasm lazy activation frames, dead `heap_mark` elimination, staged in-place `N_RECORD`, SROA `const T&` alias forwarding, bitmask range checks, and guarded `br_table` dispatch (`a979626`), plus optional parallel Wasm (`selfhost/wasm-jobs/`) and AOT (`selfhost/aot-jobs/`) compiler pipelines and opt-in `FastCompile` host (`host/wtime-aot/`).
  - Quiet self-build benchmarks ([`bf41a76`](bench/results/2026-12-13/frame-dispatch/README.md)): **`0.393 s`** Direct Wasm64 (**`664×`** vs `260.51 s` upstream Goose `v2026.6` + Clang), **`0.838 s`** native Linux x64 via `wtime-aot` v0.14.0 (**`311×`**), **`0.455 s`** native 8-job self-compile, **`0.628 s`** cold 3-job FastCompile (`240 ms` lifetime), **`0.719 s`** regular `wtime-aot`, **`0.898 s`** V8, and **`0.509 s`** prepared `wtime-aot`; standalone portable Wasm64 `goosew.wasm` shrank **`−19.8%`** (`12.39 → 9.94 MB`).
  - Qualified (`11,717 / 11,719` default conformance, `3,961 / 3,961` upstream `v2026.6` rows, `6,940 / 6,940` **100%** split-native, `4,773 / 4,779` memory64, `0` unexpected failures, `54` native checks ok, `253` unit tests ok, `8/8` `test_native_c_codegen` + `test_wasm_peephole`, `10/10` `host/rust` tests ok, plain upstream Goose `v2026.6 check` `rc=0`, verified profiled Clang 23 fixed-point seed + bit-exact portable Wasm64 `goosew.wasm`).
- **Previous release: `v2026.6-2` (Snapshot 91, [record](selfhost/results/2026-12-08/snapshot-91/README.md)):**
  - Automatic `SharedArrayBuffer` queue transport (`SabQueuePool` with `Atomics.wait`/`Atomics.waitAsync`, direct Wasm-memory ↔ SAB copies, fatal wakeups, and atomic FIFO spill-to-RPC) and bidirectional zero-copy `ArrayBuffer` transferables in Node (`scripts/run_wasm.mjs`) and browser (`host/web/threads.js`) on the exact same `.wasm` binaries (`queue_pipeline` 4t `123.0 → 70.2 ms` default / `82.6 ms` `--no-liftoff`; `host/web` `171.2 → 92.3 ms` default / `121.5 ms` `--no-liftoff`; `50k`-transfer steady state `439.8 → 122.3 ms`, ~`750k pkt/s`).
  - Updated docs (`README.md`, `host/web/README.md`, `docs/GUIDE.md`, `docs/TARGET.md`, `docs/FEATURES.md`) and documented upstream `GrowOnlyShrinkAt` bottleneck (`aardappel/goose#502`).
  - Qualified (`11,717 / 11,719` conformance, `4,773 / 4,779` memory64, `0` unexpected failures, `10,721` equivalence rows with `0` differing vs `v2026.6-1`, `54` native checks ok, `244` unit tests ok, `4/4` `test_native_c_codegen`, `8/8` `host/rust` tests ok, `36/36` `upstream/threads/*` across SAB/XFER/SPILL, plain upstream Goose `v2026.6 check` `rc=0`, verified profiled Clang 23 fixed-point seed + bit-exact portable Wasm64 `goosew.wasm`).
- **Earlier release: `v2026.6-1` (Snapshot 90, [record](selfhost/results/2026-12-08/snapshot-90/README.md)):**
  - Full upstream Goose **`v2026.6`** (`052dc6ff`) parity across Native C and Direct Wasm (`wasm32` & `--wasm-memory64`): §7.16 stackless coroutines (`coro fn`, `yield ... as`, `resume`/`result`, nested `coro fn` calls, debug `0xA5` scribbling, `coro` + `linear` / `slot_pool` / `thread_fn`), §5.5 `linear` types (`trusted fn`, `take`/`replace`, `holds_linear<T>`, local-array scope-exit check, linear `slot_pool`), §6.5 `const assert`, §3.3 checked `.index_of(r, msg)`, 64-bit limb ops (`mul_hi`/`mul_wide`/`add_carry`/`sub_borrow`), and frame-relative offset fixes.
  - Multi-instance Direct Wasm multithreading (`host/rust`, `host/wtime-aot`, `host/wtime`, Node, browser Web Workers + JSPI) and 4-pillar compilation-speed campaign (`--watch`/`--daemon`, faster cold lifetimes, `--c-split-dir`, `wtime-aot` caching).
  - Qualified (`11,717 / 11,719` conformance, `6,940 / 6,940` **100%** split-native, `3,961 / 3,961` upstream `v2026.6` rows, `4,773 / 4,779` memory64, `0` unexpected failures, `54` native checks ok, `241` unit tests ok, `8/8` `host/rust` tests ok, plain upstream Goose `v2026.6 check` `rc=0`, verified profiled Clang 23 fixed-point seed + portable Wasm64 `goosew.wasm`).
- **Earlier release: `v2026.5-4` (Snapshot 89, [record](selfhost/results/2026-12-07/snapshot-89/README.md)):**
  - Synced to upstream Goose **`v2026.5`** (`3fcfb2fd`): **`11,489 / 11,491`** conformance (`0` unexpected; only 2 documented frozen wasm32 rows), **`6,712 / 6,712`** (`100.00%`) 3-unit split-native conformance, **`4,773 / 4,779`** memory64 conformance (`0` unexpected), `54` native checks ok, and **`224`** unit tests ok.
  - **Compiler cleanup (`52318f3..7832a1e`, `−9,455` LOC / `−12.3%`) & macOS `G_ASM_SYM` fix:** Cut `selfhost/*.goose` from `76,738` to `67,283` LOC (removed dead `check_body`, concrete-frame lifetime mode, duplicate B+ trees/LICM/BCE/monomorphization/watch checker code; converted `Lifetimes` to `root struct`; O(1) stamps in `watch_chk_record_fn`; simplified native C lowering + portable `__USER_LABEL_PREFIX__` `G_ASM_SYM` wrapper for `extern fn`/`export fn`), shrinking the frozen fixed-point C seed by **`−19.0%`** (`42.86 → 34.71 MB`) and the profiled `goosew` binary by **`−8.3%`** (`7.61 → 6.97 MB`) while keeping plain upstream Goose `v2026.5 check` green (`rc=0`).
  - **`-O2` runtime parity (`0f2f1ad` + `63e6900`):** Heuristic inlining now ignores AST wrapper nodes while keeping explicit `inline fn` budgets exact, cutting `life` `-O2` by `43.4%` (`4.42 → 2.50 ms` native, `12.29 → 6.50 ms` Wasmtime) and bringing all 6 `-O2` native kernels within **`0.5%–6.7%`** of upstream Goose `v2026.5` (`sorting` `+1.2%`, `life` `+3.7%`, `mandelbrot` `+0.5%`), while zero-Clang `wtime-aot x64` beats both native Clang `-O2` builds on 4 of 6 kernels.
  - **`11,491 / 11,491` (`0` failures) `forced0` class-keyed lifetime parity (`1926dd6`):** Cleared all 42 remaining `LIFE_CONCRETE_FRAMES = 0` soundness & precision disagreements (`byteview`, non-local `return`, `root struct` components, recursive `index_of` / back-edge aliasing via O(1) `first_back_sig`, class-root holder field kills, `.isl`/`par_val` assumption serialization), verified with `scripts/qualify.py` and plain upstream Goose `v2026.5 check`.
- **Fresh `2026-12-07` pinned benchmarks ([report](bench/results/2026-12-07/v2026.5-benchmarks/README.md)):**
  - `selfhost@1926dd6` (`76,738` LOC) still passes plain upstream Goose **`v2026.5`** `check` (`rc=0`) and `build --cc clang -O2` (`rc=0`) end-to-end into a bit-exact native compiler.
  - End-to-end `-O2` self-compilation of `selfhost@1926dd6` (unprofiled `goosew`): **`0.55 s`** Direct Wasm64 (**`131×` faster**), **`1.09 s`** zero-Clang `wtime-aot x64` standalone native ELF (**`65.6×` faster native-to-native**), and **`8.51 s`** 8-unit split Clang 23 (`0.58 s` C emit + `7.93 s` Clang/link, **`8.4×` faster**) vs **`71.44 s`** upstream Goose `v2026.5` native Clang (`37.08 s` C emit + `~34.37 s` Clang, warm runtime).
  - Everyday `-O2` dev loop (8 examples, CPU 7): **`4.77 ms`** median Direct Wasm (**`18.9×` faster**) and **`14.96 ms`** median zero-Clang `wtime-aot x64` standalone native ELF (**`6.0×` faster native-to-native**) vs **`90.38 ms`** upstream Goose `v2026.5` native Clang.
  - Large codebases (`selfhost@1926dd6` `76.7k` LOC & frozen `squid-lang@c5f37457` `169.7k` LOC): **`67.3×`** (`0.55 s` vs `36.99 s`, both `rc=0`) and **`18.0×`** (`2.13 s` vs `38.29 s`, `rc=0` vs `rc=1`) faster single-core `wait4` CPU check vs upstream `v2026.5` with `1.9×–2.1×` less RAM; bit-exact resident `--watch` runs in **`115–119 ms`** on `selfhost` and **`366–372 ms`** on `169.7k`-LOC `squid-lang`; `squid-lang` emits Wasm64 `-O0` in **`1.97 s`**, C `-O0`/`-O2` in **`2.04 s` / `2.18 s`** (`--jobs 1 == --jobs 8` bit-exact), and builds 16u split Clang in **`3.35 s`** (`-O0`) / **`14.80 s`** (`-O2`).
- **Wasm hosts (`host/rust`, `host/wtime`, `host/wtime-aot`):**
  - Migrated to `squid-lang`'s current `env.squid_*` ABI (`squid_goose_main`, `squid_copy_flat`, `squid_open_regular_sized`, `squid_open_regular_nofollow_sized`, `squid_lstat_kind`, and `squid_emit_pool_*` / `squid_persist_*` single-process stubs).

## Next priorities

1. **Keep sibling checkouts (`../squid-lang`, `../wtime`, upstream Goose) strictly read-only** and measure frozen archived inputs.
2. **Track upstream Goose:** Monitor [aardappel/goose](https://github.com/aardappel/goose) for post-`v2026.6` language/stdlib changes and burn down open items in [docs/FEATURES.md](docs/FEATURES.md).
3. **Qualification & release gate:** Run `python3 scripts/qualify.py --output-dir build/qualify --jobs 8` (or `python3 scripts/bootstrap.py --verify`) before pushing compiler/runtime batches.

## Key commands

Always pass `< /dev/null` to compiler/host/test commands.

```sh
# Fast development compiler build (8 split units, unprofiled)
python3 scripts/bootstrap.py --build-dir build/dev --jobs 8 \
  --cache-dir build/qualify-cache/bootstrap < /dev/null

# Full qualification gate
python3 scripts/qualify.py --output-dir build/qualify --jobs 8 < /dev/null

# Unit tests & Rust host tests
python3 -m unittest discover -s tests < /dev/null
cargo test --manifest-path host/rust/Cargo.toml < /dev/null
```
