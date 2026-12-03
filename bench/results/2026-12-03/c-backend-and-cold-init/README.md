# Native C Backend Hotspots & Cold Startup Initializer (`2026-12-03`)

## Summary

Targeted `SIGPROF` and `clang-23 -ftime-trace` profiling of `v2026.4-15` on `146.7k`-LOC `squid-lang` surfaced four low-risk wins across the native C backend and startup initializer:

1. **SIMD byte search in `native/storage.h`:** Wired `g_find_any` and `g_find_pair` directly to `native/runtime/runtime_impl.h`'s existing `GS_API` SSE2/SSSE3 16-byte SIMD `gs_scan_any` and `gs_scan_pair` (replacing a scalar byte-by-byte loop used by `cc_next_unit_name`, `cc_scan_worker_helpers`, and any Goose program calling `std::find_any` / `std::find_pair`).
2. **Cycle-aware `cc_concrete` memoization & pre-warming (`selfhost/codegen_c_storage.goose`, `selfhost/codegen_c.goose`):** Added `cc_concrete_memo_walk` + `cc_warm_concrete_all(p)` at the entry of `generate_c` and `generate_c_header`, eliminating ~40,000 unmemoized recursive type-graph walks during `cc_emittable` and worker emission (~80 ms on `squid-lang`).
3. **O(emittable) indirect-call region edges & tighter `mark_located_functions` (`selfhost/codegen_c.goose`, `selfhost/model.goose`):** Replaced an O(`p.nodes.len`, 2.74M) indirect-call scan in `cc_call` with O(`f.layout.emittable.len`, 9.3k), and switched `mark_located_functions` to iterate `n.next` in-place and scan saved function IDs instead of re-walking all nodes.
4. **Cold non-optimized `g_initialize` (`GS_COLD_INIT` in `native/storage.h` + `selfhost/codegen_c.goose`):** Annotated `g_initialize` with `__attribute__((cold, optnone))` on Clang (`__attribute__((cold, optimize("O0")))` on GCC) so `-O2` builds do not burn seconds running GVN/SROA/InstCombine on a 25,000-line one-shot startup function.

## Environment & Pinned Inputs

| Item | Identity |
|---|---|
| Host | AMD Ryzen 7 7800X3D (8C/16T), Linux `7.3.5-2-cachyos`, `/usr/bin/clang-23` (`clang version 23.1.5`) |
| Baseline (`v2026.4-15`) | Matched unprofiled single-unit Clang-23 `-O2`, SHA-256 `ae9c6500…` (from `bootstrap/seed.c.gz`) |
| Candidate (Batch 1) | Qualified unprofiled single-unit Clang-23 `-O2`, `fixed_point: true` (`c_sha256: 4243d2fa6b31…`) |
| Workloads | `selfhost/main.goose` (`--target c -O2`), frozen `blot2-head-probe` (`79.0k` LOC, `--header -O2`), read-only `squid-lang` `a88faeda05b0` (`--header -O2`). Raw data: [`results.json`](results.json). |

> [!NOTE]
> The paired run experienced heavy background load on the shared host (`loadavg 18.80 → 40.09`, peaking at `41.73` during round 3 of `squid-O2-16u`). Both alternating paired medians and `-ftime-trace` on `u15` are recorded below.

## `goosew` C Emission (`backend_ns`, 5 alternating rounds, median)

All candidate C outputs verified **100% SHA-256 bit-identical** between `--jobs 1` and `--jobs 8`.

| Workload & threads | `backend_ns` (`v2026.4-15` → Batch 1) | `backend_ns` Δ | Wall (`v2026.4-15` → Batch 1) |
|---|---:|---:|---:|
| `selfhost --jobs 8` | `91.4 → 93.4 ms` | `+2.2%` | `590.4 → 629.1 ms` |
| `selfhost --jobs 1` | `200.6 → 171.9 ms` | **`−14.3%`** | `764.4 → 740.5 ms` (`−3.1%`) |
| `blot2-frozen --jobs 8` | `221.6 → 153.0 ms` | **`−31.0%`** | `1,955.5 → 1,886.4 ms` (`−3.5%`) |
| `blot2-frozen --jobs 1` | `396.5 → 301.9 ms` | **`−23.9%`** | `2,179.9 → 2,066.5 ms` (`−5.2%`) |
| `squid-lang --jobs 8` | `315.8 → 272.2 ms` | **`−13.8%`** | `2,851.3 → 2,883.9 ms` |
| `squid-lang --jobs 1` | `603.6 → 504.9 ms` | **`−16.4%`** | `3,586.7 → 3,650.8 ms` |

## Downstream `clang-23 -O2` Builds

| Configuration | Wall (`v2026.4-15` → Batch 1) | Wall Δ | Sum-unit CPU | CPU Δ |
|---|---:|---:|---:|---:|
| `blot2-O2-8u` (3 rounds) | `20.23 → 17.45 s` | **`−13.7%`** | `143.78 → 124.40 s` | **`−13.5%`** |
| `squid-O2-8u` (3 rounds) | `23.69 → 22.30 s` | **`−5.9%`** | `170.24 → 156.75 s` | **`−7.9%`** |
| `squid-O2-16u` (rounds 1–2 before `loadavg 41.7`) | `18.42 → 16.64 s` · `22.95 → 19.16 s` | `−9.7%` · `−16.5%` | `231.5 → 229.5 s` · `279.1 → 259.6 s` | — |
| `squid-u15` (`-ftime-trace`, `g_initialize` unit) | `12.63 → 10.12 s` | **`−19.8%`** (`−2.50 s`) | Optimizer `5.80 → 4.34 s` (`−25.3%`), CodeGen `5.24 → 4.13 s` (`−21.2%`) | `g_initialize` `PassManager` `1,623 → 129 ms` (`13×`) |

## Qualification (`scripts/qualify.py --jobs 8`, `2,146.8 s`)

- `bootstrap --verify`: exit `0`, `fixed_point: true` (`4243d2fa6b31…`)
- `conformance`: `10,790 / 10,801` (`0` unexpected)
- `conformance-native-units-3`: `6,015 / 6,022` (`0` unexpected)
- `conformance-memory64`: `4,771 / 4,779` (`0` unexpected)
- `native-checks`: `54 steps ok` (including ASan/UBSan sanitized tests)
- `equivalence` vs `v2026.4-15`: `0` non-native diffs (`native0`: `1,421`, `native2`: `1,421` from `GS_COLD_INIT` and `storage.h`)
- `unit-tests`: `217 / 217` OK (`skipped=2`)
