# Next-wave compilation speedups: native overlap, speculative AOT, `opt7`, `safecheck7`, portable `overlap8`/`--slim`, and resident `-O2` daemon

This batch lands five verified compiler and build-pipeline speedups on branch `perf/next-wave` on top of [`v2026.6-3`](https://github.com/mewhhaha/goose-to-wasm/commit/7aee3552f5a8df6bd688a8f1d8ddd260a92499ac):

1. **Optimizer (`opt7`, `40010ea`):** Inline call templates, dead-branch/expression metadata skipping, and zero-shrink grow-only scratch reuse in `selfhost/optimizer.goose` (`-304.2 M` / `-26.9%` serial guest optimizer instructions).
2. **Type checking, validation & lifetime lookup (`963da39`, `8517e90`):** Direct O(1) scope-0 `CheckGlobalSlot` lookup, monotonic `p.any_linear_type` and `c.any_coro_fn`, cold-path outlining in `check_expression`, `u64` active-kind bitmask in `checker_validation.goose`, and DAG-safe `LifeStmtSym` sorted local-symbol indexing in `checker_lifetimes.goose` (`-70.9 M` type checking, `-26.9 M` lifetime checking).
3. **Native lifetime-backend overlap & speculative in-process `wtime-aot` (`ed65742`):** Native contained overlap worker (`gp_overlap_*` in `native/compiler_parallel.h`, `codegen_c.goose`, `codegen_c_split.goose`, `driver.goose`) runs `optimize_program` + `generate_wasm` (and speculative `goose_wtime_prepare_x64_opt` in `host/wtime-aot-ffi/src/lib.rs`) on `p.jobs - 1` pool threads concurrently with single-threaded `check_lifetimes_full`, hiding optimization, Wasm emission, and x64 AOT compilation behind lifetime checking while gating publication on exact proof completion (`emission_needs_proof`).
4. **Portable Wasm64 `overlap8` streaming worker & `--slim` build (`0884181`):** Serial Wasm-writer/codegen fast paths, deferred per-function bounds proving, slim `emit_checked` handoff, streaming compact-batch `Worker-1` (+ `Fin-0` at `--jobs >= 4`), and `--slim` Wasm-only builds in `selfhost/wasm-jobs/build.py` that omit the C backend, guide docs, and watch/daemon loops (`-20.6%` AOT guest size, `-26.0%` V8 guest size, `-760.5 M` `Emit-0` guest instructions at `--jobs 3`, `-1,038.1 M` at `--jobs 4`).
5. **Parallel lifetime validation tuning & resident `-O2` `--watch`/`--daemon` (`273bf62`):** Skip 6-wave cold `life_par_validate` (and discovery edge tracking) when `separate_shrinks` or watch capture is active (where warm `ClassCallCache` + `cross_disc_val` + `LifeStmtSym` makes serial validation faster with `-1.2B` fewer instructions and `-90 MiB` less RSS), and extend resident `--watch`/`--daemon` sessions to `-O1`/`-O2` (and `-O1`/`-O2 --check`) via cloned snapshot re-optimization (`driver_emit_cloned_opt`) keeping 100% SHA-256 bit-exact output.

## Headline comparison: `v2026.6-3` (PGO) vs `perf/next-wave` (PGO)

All compiler benchmarks rebuild the same frozen `selfhost/main.goose` source tree (`48` files, `2,934` functions) at `-O2 --wasm-memory64 --wasm-max-pages 4194304` to the exact `9,810,934`-byte Wasm64 output (SHA-256 `7b6e9c100c0cf634...`) and exact `16,343,176`-byte x64 ELF (`aot-x64`). Both native compilers are Clang-23 `-O2` single-unit PGO builds trained with the exact same 8 workloads (`scripts/train_bootstrap_profile.py`); pinned tools and digests are recorded in [`tools.json`](tools.json).

### 1. Native compiler (`native.json`, `aot.json` — 5 interleaved rounds, Clang-23 PGO vs PGO)

| Target / mode | Jobs | `v2026.6-3` PGO | `perf/next-wave` PGO | Wall delta | User insns (B) | Insns delta | Peak RSS (MiB) | Background CPUs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Direct Wasm64 (`-O2`)** | **8** | `492.1 ms` | **`376.4 ms`** | **`-23.5%` (`1.31×`)** | `6.511 → 4.772` | **`-26.7%`** | `588.9 → 590.4` | `6.7 / 5.8` |
| **Direct Wasm64 (`-O2`)** | **1** | `579.0 ms` | **`551.9 ms`** | **`-4.7%` (`1.05×`)** | `4.796 → 4.394` | **`-8.4%`** | `384.5 → 386.7` | `4.6 / 4.3` |
| **In-process `aot-x64` (`-O2`)** | **8** | `913.9 ms` | **`730.8 ms`** | **`-20.0%` (`1.25×`)** | `36.324 → 34.506` | **`-5.0%`** | `1,058.1 → 1,042.6` | `2.4 / 2.5` |
| **Check only (`--check -O2`)** | **8** | `371.9 ms` | **`316.9 ms`** | **`-14.8%` (`1.17×`)** | `3.699 → 2.358` | **`-36.3%`** | `429.2 → 339.5` | `7.3 / 5.1` |
| **Check only (`--check -O2`)** | **1** | `344.8 ms` | **`327.2 ms`** | **`-5.1%` (`1.05×`)** | `2.200 → 2.095` | **`-4.8%`** | `301.4 → 303.5` | `6.6 / 5.9` |
| **Native C codegen (`--target c`)** | **8** | `503.5 ms` | **`459.9 ms`** | **`-8.7%` (`1.09×`)** | `6.717 → 5.152` | **`-23.3%`** | `660.8 → 572.6` | `5.0 / 4.7` |

CPU time dropped alongside wall time across every multi-core mode: `wasm j=8` `1.12 s → 0.79 s` (`-29.5%`), `check j=8` `0.73 s → 0.41 s` (`-43.8%`), `c j=8` `1.06 s → 0.74 s` (`-30.2%`), and `aot-x64 j=8` `4.22 s → 3.80 s` (`-10.0%`).

### 2. Resident `--daemon` `-O2` & `--check -O2` (`watch_o2.json`, frozen `selfhost`, `--jobs 8`, 100% SHA-256 bit-exact)

| Mode (`--daemon -O2 --jobs 8`) | `v2026.6-3` PGO | `perf/next-wave` PGO | Speedup |
| --- | ---: | ---: | ---: |
| **Warm body edit (`-O2`, full 9.8 MB Wasm64)** | `292.8 ms` | **`94.2 ms`** | **`3.11×` (`-67.8%`)** |
| **Warm revert to baseline (`-O2`, full 9.8 MB Wasm64)** | `269.2 ms` | **`96.4 ms`** | **`2.79×` (`-64.2%`)** |
| **Zero-change repeat (`-O2`)** | `273.4 ms` | **`1.93 ms`** | **`141.7×` (`-99.3%`)** |
| **Warm body edit (`--check -O2`)** | `210.6 ms` | **`3.15 ms`** | **`66.9×` (`-98.5%`)** |
| **Warm revert (`--check -O2`)** | `219.9 ms` | **`2.36 ms`** | **`93.2×` (`-98.9%`)** |
| **Zero-change repeat (`--check -O2`)** | `201.6 ms` | **`1.85 ms`** | **`109.0×` (`-99.1%`)** |

### 3. Portable Wasm64 compiler (`portable.json` — 5 interleaved rounds, exact `9,810,934 B` output)

| Engine / build | Jobs | `v2026.6-3` | `perf/next-wave` (std) | `perf/next-wave` (`--slim`) | Delta (`--slim` vs `v2026.6-3`) |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Guest binary size (AOT)** | — | `6,041,787 B` | `6,298,239 B` | **`4,798,737 B`** | **`-20.6%` (`-1.24 MB`)** |
| **Guest binary size (V8)** | — | `8,148,146 B` | `8,467,146 B` | **`6,026,886 B`** | **`-26.0%` (`-2.12 MB`)** |
| **FastCompile (`aquick20`, cold)** | **3** | `654.1 ms` (`17.365 B`) | `635.9 ms` (`17.791 B`) | **`589.2 ms` (`16.210 B`)** | **`-9.9%` wall / `-6.7%` insns** |
| **FastCompile (`aquick20`, cold)** | **4** | — | — | **`588.2 ms` (`16.170 B`)** | **`-10.1%` wall / `-6.9%` insns** |
| **Regular `wtime-aot` (`stock20`, cold)** | **3** | `765.5 ms` (`22.251 B`) | `751.7 ms` (`22.972 B`) | **`700.1 ms` (`20.123 B`)** | **`-8.5%` wall / `-9.6%` insns** (`-11.4 MiB` RSS) |
| **Prepared `wtime-aot` (cached `.cwasm`)** | **3 → 4** | `496.6 ms` (`j=3`) | — | `498.2 ms` (`j=3`) / **`475.7 ms` (`j=4`)** | **`-4.2%` wall at `j=4`** |
| **Node.js V8 `v26.13.1` (cold)** | **3** | `1,106.0 ms` | — | **`1,085.0 ms`** | **`-1.9%` wall** |
| **Startup `--help` (FastCompile)** | **1** | `8.263 B` (`204 MiB`) | — | **`7.082 B` (`178 MiB`)** | **`-14.3%` insns / `-26 MiB` RSS** |
| **Startup `--help` (Regular)** | **1** | `13.902 B` (`330 MiB`) | — | **`11.744 B` (`283 MiB`)** | **`-15.5%` insns / `-47 MiB` RSS** |

### 4. Deterministic per-phase guest instructions (`stages.json`, `inst16`, millions of retired guest instructions)

| Phase (`M` guest instructions) | `v2026.6-3` (`j=1`) | `perf/next-wave` (`j=1`) | `v2026.6-3` (`j=3`) | `perf/next-wave` (`j=3`) | `perf/next-wave` (`j=4`) | Delta (`j=3` / `j=4`) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Parse | `550.7` | `550.7` | `550.7` | `550.7` | `550.7` | `0.0%` |
| Type checking (excl. lifetimes) | `1,285.1` | **`1,214.5`** | `1,290.3` | **`1,219.4`** | **`1,219.4`** | **`-5.5%` (`-70.9 M`)** |
| Lifetime checking | `2,356.1` | **`2,329.2`** | `2,356.1` | **`2,329.2`** | **`2,329.2`** | **`-1.1%` (`-26.9 M`)** |
| **Main critical path** | **`4,192.0`** | **`4,094.4`** | **`4,202.3`** | **`4,104.1`** | **`4,104.2`** | **`-2.3%` (`-98.2 M`)** |
| Worker optimization (`Emit-0`) | `1,129.4` | **`825.2`** | `1,129.4` | **`465.0`** | **`465.0`** | **`-58.8%` (`-664.4 M`)** |
| Worker Wasm emission (`Emit-0`) | `3,491.9` | **`3,431.9`** | `2,578.4` | **`2,482.3`** | **`2,204.7`** | **`-3.7%` / `-14.5%`** |
| **Total `Emit-0` (`opt + emit`)** | **`4,621.3`** | **`4,257.1`** | **`3,707.8`** | **`2,947.3`** | **`2,669.7`** | **`-20.5%` (`-760.5 M`) / `-28.0%` (`-1,038.1 M`)** |

### 5. Generated program runtime (`runtime.json`, `examples/*.goose`, `-O2 --wasm-memory64 --wasm-outline`)

All 8 standalone examples (`sorting`, `sudoku`, `life`, `sieve`, `maze`, `vm`, `tour`, `squares`) compile to **100% byte-identical** Wasm64 binaries with `0.00%` runtime instruction difference and identical stdout SHA-256 digests (`runtime.json`).

## Qualification

Full qualification evidence is archived in [`qualification.json`](qualification.json) and [`checks.json`](checks.json):

- **3-stage bootstrap fixed point (`scripts/bootstrap.py --verify`):** `fixed_point: true` (`gen2 == gen3` C SHA-256 `d079620ac66f2e69...`).
- **Plain upstream Goose `v2026.6 check`:** `goose check selfhost/main.goose --stdlib stdlib` exited `0` (`0` errors).
- **Conformance (`scripts/qualify.py`):**
  - Native + Wasm32: **`11,717 / 11,719`** passed (`2` known gaps, `0` unexpected).
  - Native split units (`--native-units 3`): **`6,940 / 6,940`** passed (`0` failures).
  - Direct Wasm64 (`--wasm-memory64`): **`4,773 / 4,779`** passed (`6` known gaps, `0` unexpected).
- **Native runtime checks (`native/tests/check.py`):** **`54 steps ok`**.
- **Output equivalence vs `v2026.6-3`:** **`10,719 / 10,721`** byte-identical (`100%` of non-selfhost programs; only `selfhost/main.goose` `native0`/`native2` differ due to the new `gp_overlap_*` C codegen intrinsics).
- **Unit & host suites:** All 26 `scripts/qualify.py` unit test suites passed (including `38/38` `tests.test_incremental_cache` with new `-O2` resident daemon coverage), `tests.test_native_c_codegen` + `tests.test_wasm_peephole` (`8/8`), `host/rust` (`10/10`) + `host/wtime-aot-ffi` (`cargo +1.99.1 test`), `selfhost/wasm-jobs/check.py` (all 14 cases + AOT and V8 self-build fixed point), and standalone `wasm-direct` (`0` thread/queue imports, `scripts/run_wasmtime.py -- --version` OK).
