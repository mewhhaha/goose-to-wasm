# Demand-Driven Native C Preamble Pruning (`2026-12-03`)

## Summary

The native C backend (`selfhost/codegen_c.goose`, `selfhost/codegen_c_images.goose`) previously emitted per-type `static` helper families (`g_load_*`, `g_store_*`, `g_init_*`, `g_map_*`, `g_clone_*`, `g_equal_*`, `g_print_*`, `g_nested_*`, `g_publish_*`, `g_publish_channels_*`, `g_physical_skip_*`, `g_physical_load_*`, `g_self_skip_*`, `g_self_end_*`, `g_image_*`, `g_image_check_*`) eagerly for every reachable type. On large programs like `squid-lang`, over `90%` of those helpers were unreferenced dead code — yet every split translation unit re-parsed and typechecked all `37–42 MB` of dead C preamble before Clang discarded it.

This batch replaces eager preamble emission with a **15-kind demand-driven emit-and-scan transitive closure**:

1. `cc_emit_typedefs` emits only type definitions up front; `cc_image_prelude` emits the small shared image runtime prelude.
2. Emitted function bodies are scanned **in parallel inside `gp_cgen_range`** while hot in L1 cache using `byte_set_pair(..., set_g, 5, byte_set("_tdrfgnalski"))` (offset `+5`, zero false matches on `g_base`, `g_ptr`, `g_ref`, `g_address`, `g_offset`, `g_result`, `g_return`, `g_v*`, `g_t*`, `g_s*`, `g_fn*`) and deduplicated per worker into `bucket.helpers`.
3. The main thread seeds `need` from `mid_out`, `global_images_out`, worker `bucket.helpers` (plus any rare `helpers_overflow` or retry slices), and `tail_out`, populates the worklist in **canonical ascending `(id, kind)` order** for mathematical `--jobs` determinism, and expands transitive helper dependencies directly into `out`.
4. Worker `bucket.bytes` are bulk-appended into `out` **once** (zero extra `body_out` copy), followed by `cc_number_units`.

## Environment & Pinned Inputs

| Item | Identity |
|---|---|
| Host | AMD Ryzen 7 7800X3D (8C/16T), Linux `7.3.5-2-cachyos` (`x86_64`) |
| C compiler | `/usr/bin/clang-23` (`clang version 23.1.5`) |
| Baseline (`v2026.4-14`, `f7c526d`) | Matched unprofiled single-unit Clang-23 `-O2`, SHA-256 `f2336578a3fc1c78…` |
| Candidate (qualified v2) | Matched unprofiled single-unit Clang-23 `-O2`, SHA-256 `0e50ff0a62de3541…` (`fixed_point: true`, stage 2 = stage 3 = `63cc85baaca6abcc…`) |
| Workload 1 — `selfhost` | `selfhost/main.goose` (`71,446` LOC, `--target c -O2 --stdlib stdlib`) |
| Workload 2 — `blot2-frozen` | `build/blot2-head-probe/compiler-goose/src/main.goose` (`78,954` LOC, `--header -O2 --stdlib stdlib`) |
| Workload 3 — `squid-lang-head` | `/home/mewhhaha/src/squid-lang/compiler-goose/src/main.goose` (read-only commit `f8160a1184cc`, `146,688` LOC, `--header -O2 --stdlib stdlib`) |
| Protocol | 5 alternating A/B & B/A rounds for `goosew` C emission; 3 alternating rounds for downstream `clang-23` builds (`loadavg` `4.77` start → `10.50` end during 16-unit Clang rounds). Raw data: [`results.json`](results.json). |

## Emitted C Size & Preamble Reduction

Preamble size is measured as all bytes/lines before the first `#if G_LOCAL(` function link block (runtime headers + typedefs + all per-type helpers). All three candidate C outputs are **100% SHA-256 bit-identical** between `--jobs 1` and `--jobs 8`.

| Workload | Total C (`v2026.4-14` → cand) | Total Δ | Preamble (`v2026.4-14` → cand) | Preamble Δ | Preamble lines |
|---|---:|---:|---:|---:|---:|
| `selfhost` (`71.4k` LOC) | `48.83 → 39.23 MB` | **`−19.7%`** (`−9.60 MB`) | `10.37 → 0.77 MB` | **`−92.6%`** | `206,451 → 16,360` |
| `blot2-frozen` (`79.0k` LOC) | `102.78 → 67.59 MB` | **`−34.2%`** (`−35.19 MB`) | `37.16 → 1.96 MB` | **`−94.7%`** | `736,317 → 41,079` |
| `squid-lang-head` (`146.7k` LOC) | `134.33 → 93.95 MB` | **`−30.1%`** (`−40.38 MB`) | `42.42 → 2.04 MB` | **`−95.2%`** | `839,855 → 43,421` |

## `goosew` C Emission Timings (5 alternating rounds, median)

| Workload & threads | Wall (`v2026.4-14` → cand) | Wall Δ | `backend_ns` (`v2026.4-14` → cand) | `backend_ns` Δ |
|---|---:|---:|---:|---:|
| `selfhost --jobs 8` | `532.7 → 515.0 ms` | **`−3.3%`** | `83.6 → 81.3 ms` | **`−2.8%`** |
| `selfhost --jobs 1` | `648.1 → 663.2 ms` | `+2.3%` | `164.9 → 175.9 ms` | `+6.7%` |
| `blot2-frozen --jobs 8` | `1,720.6 → 1,704.1 ms` | **`−1.0%`** | `222.8 → 192.7 ms` | **`−13.5%`** |
| `blot2-frozen --jobs 1` | `1,960.7 → 1,894.5 ms` | **`−3.4%`** | `379.3 → 355.1 ms` | **`−6.4%`** |
| `squid-lang-head --jobs 8` | `2,517.4 → 2,331.9 ms` | **`−7.4%`** | `291.1 → 269.0 ms` | **`−7.6%`** |
| `squid-lang-head --jobs 1` | `2,700.9 → 2,648.3 ms` | **`−1.9%`** | `493.2 → 493.9 ms` | `+0.1%` |

## Downstream `clang-23` Build Speedups (3 alternating rounds, median)

Compiled with `-std=gnu11 -D_GNU_SOURCE <opt> -pthread -Wno-parentheses-equality -c` (split builds add `-DG_UNIT=u -DG_UNITS=N` in parallel across `N` workers). All **49** compiled `.o` units across all six configurations (`232.8 MB` total `.text`) were verified **100% bit-identical in `.text` machine code** (`objcopy --only-section=.text`) between `v2026.4-14` and candidate.

| Build configuration | Wall (`v2026.4-14` → cand) | Wall Δ | Sum-unit CPU (`v2026.4-14` → cand) | CPU Δ | `.text` parity |
|---|---:|---:|---:|---:|---|
| `selfhost-O2-1u` | `47.73 → 47.46 s` | `−0.6%` | `47.73 → 47.46 s` | `−0.6%` | `1/1` bit-identical (`6.47 MB`) |
| `selfhost-O2-8u` | `9.25 → 8.05 s` | **`−13.0%`** | `61.12 → 52.10 s` | **`−14.8%`** | `8/8` bit-identical (`6.32 MB`) |
| `blot2-O2-8u` | `15.57 → 13.53 s` | **`−13.1%`** | `114.17 → 97.55 s` | **`−14.6%`** | `8/8` bit-identical (`7.72 MB`) |
| `squid-O2-8u` | `22.42 → 17.39 s` | **`−22.4%`** | `165.46 → 126.47 s` | **`−23.6%`** | `8/8` bit-identical (`10.58 MB`) |
| `squid-O2-16u` | `23.38 → 15.19 s` | **`−35.0%`** | `321.97 → 197.43 s` | **`−38.7%`** | `16/16` bit-identical (`10.66 MB`) |
| `squid-O0-8u` | `15.03 → 11.48 s` | **`−23.6%`** | `101.76 → 73.10 s` | **`−28.2%`** | `8/8` bit-identical (`191.06 MB`) |

## Preserved Intermediate Design (v1 → v2)

The initial v1 prototype (`a13dded1…`) achieved identical preamble reductions and downstream Clang speedups, but regressed `goosew`'s own `--jobs 8` `backend_ns` by `+11.6%` to `+22.0%` (`selfhost` `92.0 → 106.5 ms`, `blot2-frozen` `207.3 → 231.3 ms`, `squid-lang-head` `266.9 → 325.8 ms`) for two measured reasons:

1. `byte_set_pair` at offset `+4` (`"aoliptucbys"`) matched `'s'` in `g_base` on nearly every C function call, returning from `g_find_pair` into Goose code millions of times single-threaded on cold 90 MB `body_out`.
2. Merging `bucket.bytes` into `body_out` and then copying `body_out` into `out` added an extra 90 MB allocation and `memcpy`.

Switching `byte_set_pair` to offset `+5` (`"_tdrfgnalski"`), running worker-side helper scanning inside `gp_cgen_range` while `bytes` is L1-resident, and bulk-copying `bucket.bytes` once directly into `out` eliminated both overheads and turned `backend_ns` into a `−2.8%` to `−13.5%` net win across all `--jobs 8` workloads.

## Qualification (`scripts/qualify.py --jobs 8`)

Passed in `1,362.9 s` against baseline `v2026.4-14`:

- `bootstrap --verify`: exit `0` (`98.0 s`), `fixed_point: true` (`63cc85baaca6abcc…`)
- `conformance`: exit `0`, `10,790 / 10,801` (`0` unexpected)
- `conformance-native-units-3`: exit `0`, `6,015 / 6,022` (`0` unexpected)
- `conformance-memory64`: exit `0`, `4,771 / 4,779` (`0` unexpected)
- `native-checks`: exit `0`, `54 steps ok`
- `equivalence` vs `v2026.4-14`: `0` non-native diffs (`check`: `0`, `wasm2`: `0`; `1,421` `native0` + `1,421` `native2` diffs solely from pruned dead C preamble; total equivalence time `36.218 → 34.988 s`)
- `unit-tests`: exit `0`, `217 / 217` OK (skipped=2), including three new regression tests in `tests/test_native_units.py` covering unused helper pruning, adversarial string literals, transitive/indirect/image helper demands, and `>= 32`-function `parallel_emit` bit-identity.
